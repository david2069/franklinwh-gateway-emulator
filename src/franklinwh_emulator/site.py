"""Stateful, closed-loop model of one FranklinWH site (aGate + aPowers + PV + home + grid).

Unlike the time-of-day curves it descends from (franklinwh-direct-connect-api's
``SyntheticSite`` and the Modbus Bridge's ``synthetic_points``), the battery here is
*integrated*: commanded power moves SoC, SoC limits power, and lifetime energy
counters only ever grow. That is what makes Modbus control testable — a VPP charge
at 3 kW raises SoC and pulls from the grid until it hits 100 %.

The grid is modelled per phase. The utility can fail (black-out, or loss of one
phase), sag or swell (brown-out, over-voltage) or drift in frequency. The aGate's
protection follows the site's grid code (:mod:`.gridcodes`): it opens the grid relay
when any connected phase leaves a trip stage for that stage's delay, applies
frequency-watt and volt-watt responses while connected, and recloses once the grid
has been back inside the enter-service window for the reconnect delay. While
islanded the battery forms the grid: it carries the house down to the off-grid floor,
sheds load it cannot carry and curtails PV it cannot absorb. None of this has been
observed over Modbus on a real aGate during an outage, so the islanded register
picture follows SunSpec semantics (see README).

Phase layouts (``ac_type`` is SunSpec 701.ACType):
    0 single phase      L1 (or whichever single leg ``phases`` names)
    1 split phase       L1 + L2, 180° apart (US 120/240 V)
    2 three phase       L1 + L2 + L3, 120° apart; ``phases: [L1, L2]`` = two-phase supply

Sign conventions (internal, and matching the aGate's M714.DCW):
    battery_w  > 0  discharging (power out of the battery)
    battery_w  < 0  charging
    grid_w     > 0  importing
    solar_w, load_w >= 0     (solar_w after curtailment, load_w as served)
    load = solar + grid + battery   (exact balance, also per phase)

Solar and load curves are ported from ``SyntheticSite`` (half-sine solar bell 06–20 h,
breakfast/dinner load gaussians) and are deterministic for a seed and timestamp.
"""

from __future__ import annotations

import math
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field, fields
from typing import Any
from datetime import datetime, timedelta, tzinfo
from datetime import timezone as dt_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .clock import Clock, SystemClock
from .csip import CsipClient
from .gridcodes import GridCode, default_grid_code, get_grid_code, interpolate
from .generator import Generator
from .replay import Replay, ReplayConfig
from .loads import DEFAULT_CIRCUITS, Circuit, Component, Context, LoadModel
from .weather import Weather, WeatherConfig, sun_position
from . import models, thermal, tou
from .components import CALIBRATION_SOH
from .utility import Service, Utility as UtilityRules, trip_seconds

# Off-grid full-battery PV cut-off, North American models (PV Curtailment White Paper, #178).
PV_CUTOFF_HZ = 62.2
PV_RESUME_SOC = 97.0
# Off-grid Freq/Watt droop, North American models (same paper): output falls from 60 Hz + dbOF
# by kOF (5 % of nominal = 3 Hz for full curtailment, 33.33 % of rated PV per Hz), and the aGate
# moves its frequency at most 0.2 Hz/s.
DROOP_DB_HZ = 0.036
DROOP_K = 0.05
DROOP_RAMP_HZ_S = 0.2
# Off-grid PV relay rules (same paper): inverters that don't follow IEEE 1547-2018 don't droop,
# so the aGate opens their relay instead; and it opens the PV relays when PV exceeds the
# aPowers' charging capacity, whatever the frequency (here: a surplus more than droop can
# remove before 62.2 Hz). How long a relay stays open is not
# documented: 300 s here (IEEE 1547's default reconnect delay), so a lasting surplus toggles it.
PV_RELAY_HOLD_S = 300.0
PEL_REASON = "export limit (PEL)"
# aGate busbar (FranklinWH PCS Technical Brief, North America): aPower discharge + grid + solar
# at most 280 A (grid + solar while charging). Over it the aGate opens the PV relay (#123, #180).
AGATE_BUSBAR_A = 280.0
BUSBAR_REASON = "aGate busbar 280 A"
VA_PER_APOWER = 5_800           # 702.VAMaxRtg (S rated for volt-var)
# Battery losses against the SoC scale, fitted on 30 days of the reference aGate (one aPower,
# 10 s samples, Sep–Oct 2026; docs/CALIBRATION.md): discharging 12.45 kWh moves SoC by 100 %,
# charging 14.0 kWh does, and SoC falls a further ~0.53 %/h (~72 W, inverter/BMS overhead)
# while discharging. A full or idle battery holds. The per-band data suggest a 95–100 % taper
# (22.6 kWh/100 %), but modelling it made replays worse: it is the display holding 99 %.
# ``taper_above``/``taper_efficiency`` remain available for experiments. ``full_snap_soc``:
# all 30 arrivals at 100 % in the export jump the last 1–4 % within one 10 s sample while
# charging at 2–5 kW (median from 98 %): the BMS declaring full, not energy.
BATTERY_PRESETS = {
    "agate-measured": {"charge_efficiency": 0.971, "discharge_efficiency": 0.915,
                       "standby_w": 72.0, "taper_above": 100.0, "taper_efficiency": 1.0,
                       "full_snap_soc": 98.0},
    "ideal": {"charge_efficiency": 1.0, "discharge_efficiency": 1.0,
              "standby_w": 0.0, "taper_above": 100.0, "taper_efficiency": 1.0,
              "full_snap_soc": 100.0},
    "legacy": {"charge_efficiency": 0.95, "discharge_efficiency": 1.0,
               "standby_w": 0.0, "taper_above": 100.0, "taper_efficiency": 1.0,
               "full_snap_soc": 100.0},
}
MAX_STEP_S = 60.0               # integrate long gaps in sub-steps
FINE_STEP_S = 0.1               # ...but finely while a trip or reconnect timer runs
RESP_STEP_S = 0.5               # ...and in half seconds while a grid response is settling

# Native operating modes (extension register 15507). Each read on V12R02B60D00 with the app
# in that mode (2026-10-21, one site; franklinwh-modbus#75). No other value has been read.
MODE_BACKUP, MODE_SELF, MODE_TOU = 1, 2, 3
MODE_NAMES = {MODE_BACKUP: "Emergency Backup", MODE_SELF: "Self-Consumption", MODE_TOU: "TOU"}

PHASES = ("L1", "L2", "L3")
# Phase angles (degrees) and the legs each SunSpec ACType may use by default.
AC_LAYOUTS = {
    0: {"angles": {"L1": 0.0, "L2": -120.0, "L3": 120.0}, "default": ("L1",), "max": 1},
    1: {"angles": {"L1": 0.0, "L2": 180.0, "L3": 0.0}, "default": ("L1", "L2"), "max": 2},
    2: {"angles": {"L1": 0.0, "L2": -120.0, "L3": 120.0}, "default": PHASES, "max": 3},
}

# 701.Alrm bits (SunSpec DERMeasureAC).
ALARMS = {
    "GROUND_FAULT": 0, "DC_OVER_VOLT": 1, "AC_DISCONNECT": 2, "DC_DISCONNECT": 3,
    "GRID_DISCONNECT": 4, "CABINET_OPEN": 5, "MANUAL_SHUTDOWN": 6, "OVER_TEMP": 7,
    "OVER_FREQUENCY": 8, "UNDER_FREQUENCY": 9, "AC_OVER_VOLT": 10, "AC_UNDER_VOLT": 11,
    "BLOWN_STRING_FUSE": 12, "UNDER_TEMP": 13, "MEMORY_LOSS": 14, "HW_TEST_FAILURE": 15,
    "MANUFACTURER_ALRM": 16,
}
# Alarms that stop the inverter (battery power forced to 0, InvSt = FAULT).
TRIPPING_ALARMS = {"GROUND_FAULT", "DC_OVER_VOLT", "MANUAL_SHUTDOWN", "OVER_TEMP",
                   "HW_TEST_FAILURE"}

# 701.InvSt
INV_OFF, INV_RUNNING, INV_THROTTLED, INV_FAULT, INV_STANDBY = 0, 3, 4, 6, 7
# Cloud/Direct Connect run_status vocabulary (1301 power_flow).
RUN_STANDBY, RUN_CHARGING, RUN_DISCHARGING = 0, 1, 2
RUN_OFFGRID_STANDBY, RUN_OFFGRID_CHARGING, RUN_OFFGRID_DISCHARGING = 5, 6, 7
# 8 = Debug Mode and 9 = VPP mode (franklinwh-cloud RUN_STATUS). Neither is emulated yet.
RUN_DEBUG, RUN_VPP = 8, 9
RUN_NAMES = {RUN_STANDBY: "Standby", RUN_CHARGING: "Charging", RUN_DISCHARGING: "Discharging",
             RUN_OFFGRID_STANDBY: "Off-grid standby", RUN_OFFGRID_CHARGING: "Off-grid charging",
             RUN_OFFGRID_DISCHARGING: "Off-grid discharging"}
INV_NAMES = {INV_OFF: "Off", INV_RUNNING: "Running", INV_THROTTLED: "Throttled",
             INV_FAULT: "Fault", INV_STANDBY: "Standby"}   # SunSpec 701.InvSt names

PV_INPUTS = ("proximal", "remote1", "remote2")   # 15503, 15504, 15505
_TRIP_REASON = {"v_lo": "under-voltage", "v_hi": "over-voltage",
                "hz_lo": "under-frequency", "hz_hi": "over-frequency"}


@dataclass
class Location:
    latitude: float | None = None
    longitude: float | None = None
    timezone: str | None = None
    postcode: str = ""
    name: str = ""
    # For grouping in the UI only (#86); the model doesn't use them.
    country: str = ""                   # ISO 3166-1 alpha-2, e.g. AU, US
    state: str = ""                     # state or province, e.g. NSW
    city: str = ""                      # suburb or city
    site_id: str = ""

    @classmethod
    def from_dict(cls, d: dict | None) -> "Location":
        d = dict(d or {})
        unknown = sorted(set(d) - {f.name for f in fields(cls)})
        if unknown:
            raise ValueError(f"location: unknown keys {unknown}; known {[f.name for f in fields(cls)]}")
        loc = cls(**d)
        if loc.country and not (len(loc.country) == 2 and loc.country.isalpha() and loc.country.isupper()):
            raise ValueError(f"location.country {loc.country!r}: an ISO 3166-1 alpha-2 code, e.g. AU, US")
        if loc.timezone is not None:
            try:
                ZoneInfo(loc.timezone)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError(f"unknown IANA timezone {loc.timezone!r} "
                                 "(e.g. Australia/Sydney, America/Los_Angeles)") from None
        if loc.latitude is not None and not -90 <= loc.latitude <= 90:
            raise ValueError(f"latitude {loc.latitude} out of range")
        if loc.longitude is not None and not -180 <= loc.longitude <= 180:
            raise ValueError(f"longitude {loc.longitude} out of range")
        if (loc.latitude is None) != (loc.longitude is None):
            raise ValueError("location needs both latitude and longitude, or neither")
        return loc


# PV temperature loss (#109). Typical crystalline-silicon values, plausible not measured. The
# 0.85 system efficiency already includes the loss of a typical warm day, so the change is
# relative to a 45 °C cell: hotter panels give less, cooler ones a little more.
PV_TEMPERATURE = {"temp_coeff": -0.004, "noct": 45.0, "ref_cell_c": 45.0}


def pv_cell_c(ambient_c: float, poa_w_m2: float, noct: float) -> float:
    """Cell temperature from the NOCT model: NOCT is the cell temperature at 800 W/m², 20 °C."""
    return ambient_c + max(0.0, poa_w_m2) / 800.0 * (noct - 20.0)


# Lifetime counters (Wh) read from the reference aGate's scan of 2026-10-07.
REFERENCE_COUNTERS = {"grid_import_wh": 1_463_431, "grid_export_wh": 4_614_656, "pv_wh": 12_959_408,
                      "batt_discharge_wh": 6_344_500, "batt_charge_wh": 6_478_740}


@dataclass
class SiteConfig:
    seed: int = 0
    apower_units: int = 1
    ac_type: int = 0
    # Legs wired to the aGate (and populated in 701's per-phase points). None → the
    # ac_type default. e.g. ac_type 2 with ["L1", "L2"] = two-phase supply.
    phases: list[str] | None = None
    # Share of home load / of aGate generation (PV + battery) on each leg. None → even.
    load_split: dict[str, float] | None = None
    gen_split: dict[str, float] | None = None
    # Grid code (gridcodes.GRID_CODES); None → from ac_type (split = IEEE, else AU).
    grid_code: str | None = None
    grid_overrides: dict = field(default_factory=dict)
    # Where the site is: {"latitude", "longitude", "timezone" (IANA, e.g. Australia/Sydney —
    # DST-aware), "postcode", "name"}. Weather inherits the coordinates; Direct Connect 1202
    # reports them. Timezone precedence: location.timezone > tz_offset_hours > host local.
    location: dict | None = None
    tz_offset_hours: float | None = None   # fixed UTC offset (no DST); None → host's local time
    # Grouped site (#241): the fleet's `groups:` entry this aGate shares a grid connection with,
    # and that group's seed for the sky (clouds, synthetic weather, ambient), so every aGate
    # at the site sees the same weather. Set by the fleet; None = a site of its own.
    group: str | None = None
    sky_seed: int | None = None
    native_mode: int = MODE_SELF
    self_reserve: int = 20
    tou_reserve: int = 20
    initial_soc: float | None = None       # None → derived from seed
    solar_peak_w: float | None = None      # None → derived from seed
    home_base_w: float | None = None       # None → derived from seed
    # Solar resource: {"model": "bell"|"synthetic"|"open-meteo", "latitude", "longitude",
    # "kwp", "tilt", "azimuth", "sky", ...} — see weather.py. None = the original bell.
    weather: dict | None = None
    # Timed or seeded-random darker skies on top of the weather (#270): a list of
    # {sky, for, at, every, times} or {sky, for, chance, per: day} — see weather_events.py.
    weather_events: list | None = None
    # House load: a preset name ("sydney-family"), a list of components, or
    # {"preset", "add", "remove", "set"} — see loads.py. None = the original curve.
    loads: Any = None
    # Replay recorded solar/load (bridge metrics CSV export or SQLite): a path, or
    # {"source", "use": [solar, load, ambient], "align": day|absolute, "loop", ...} — replay.py.
    replay: Any = None
    # Smart circuits: {1: {"name": "...", "on": true, "soc_low_cutoff": 0}, ...}; all on by default.
    circuits: dict | None = None
    # Share of the solar curve on each PV input (aGate built-in vs aPbox remote).
    pv_inputs: dict[str, float] = field(default_factory=lambda: {"proximal": 1.0})
    # PV inputs whose inverters don't follow IEEE 1547-2018 (no Freq/Watt droop): off-grid, a
    # North American aGate opens their relay instead (#178).
    pv_non_1547: list[str] = field(default_factory=list)
    offgrid_floor_soc: float = 5.0         # islanded discharge floor (1723 offgridSoc)
    # TOU mode: the schedule (franklinwh-cloud block format, tou.py) and prices per tariff
    # period ({waveType: {buy, sell}}, display only). None → tou.DEFAULT_SCHEDULE; [] → no
    # TOU plan (#368): TOU mode then self-consumes (tou.site_plan).
    tou_schedule: list | None = None
    tou_rates: dict | None = None
    # Forced solar (pv solar_w) can't exceed what the solar model gives now (0 at night, #56).
    # False: the forced value is used as given; for lab tests where PV is an input.
    cap_forced_solar: bool = True
    # PV output falls as the panels heat up (#109): {"temp_coeff" (per °C), "noct" (°C),
    # "ref_cell_c" (°C)}; false turns it off. None = PV_TEMPERATURE.
    pv_temperature: dict | bool | None = None
    # PV model (#112): {model: builtin|pvlib, transposition, temperature_model, wind_m_s}.
    pv: dict | None = None
    # Where the aGate/aPower is installed (#110): {"indoor": heated|unheated|uninsulated} or
    # {"outdoor": {"sun": morning|afternoon|all-day|shade, "cover": none|roof|enclosure}}.
    # None = the original cabinet estimate (ambient + 8 °C + 1 °C per kW).
    install: dict | None = None
    # Battery temperature limits, heater/fan and automatic OVER_TEMP (#111): overrides of
    # thermal.BATTERY_THERMAL; false = off. None = on when `install` is set.
    battery_temperature: dict | bool | None = None
    # The grid operator's rules and the main breaker (#123), see utility.py. The fleet file also
    # accepts `dnsp:` (AU) or `lines_company:` (NZ) for `utility:`.
    utility: dict | None = None
    service: dict | None = None
    # The grid code's export limit is the connection-agreement limit. Whether the aGate
    # itself enforces it is a separate question: on the reference Ausgrid site it does
    # not (local 1903 grid_feed_max = -1, cloud notControlExportSolar = true), so the
    # default only *tracks* breaches. CSIP-AUS opModExpLimW is always enforced.
    export_limit_enforced: bool = False
    # Battery losses: a preset name (agate-measured, ideal, legacy) or {"preset",
    # "charge_efficiency", "discharge_efficiency", "standby_w" (per aPower), "taper_above",
    # "taper_efficiency", "full_snap_soc"}.
    battery: Any = "agate-measured"
    # Generator on the aGate's generator input: {"installed": true, "rated_w": 7000, ...} plus
    # any Direct Connect 1901 field (genStartElec, genCloseElec, startDelTime, charge1..3,
    # oilmano*, manuSw) and hardware facts (crank_s, warmup_s, cooldown_s, min_run_s,
    # fuel_l). None = the reference site: feature off, nothing fitted. See generator.py.
    generator: dict | None = None
    # V2L (#287): an EV on a smart circuit supplying the home off-grid through the generator
    # input: {circuit, ev_kwh, ev_soc, max_w, min_soc, enabled}. Needs the smart circuits and
    # the generator module. None = no V2L. See v2l.py.
    v2l: dict | None = None
    # Hardware models (#180): {agate: code|SKU|name, apower: …}; None → the region's defaults.
    # The aPower model sets capacity and power per unit (models.py).
    model: dict | None = None
    # Accessory modules fitted (#189): {smart_circuits, generator_module, apbox}, each true or
    # false; left out = fitted. None = all fitted.
    accessories: dict | None = None
    # PCS Permanent Derate (#185): the installer's cap on each aPower's charge and discharge,
    # on- and off-grid (FranklinWH Commissioning Guide, MAC 1 & aPower 2 & aPower S, p. 24).
    # Above the unit's rating it has no effect. None = not derated.
    pcs_derate_w: float | None = None
    # Region-locked power ratings (#113): "settable" (default) or "locked". FranklinWH removed
    # the user's power-rating setting in some US areas (owner's statement); which regions, and
    # what a client sees, are not evidenced, so it is a setting, never derived from the region.
    power_limits: str = "settable"
    # aPower S DC PV on its MPPT inputs (#180): {rated_w, export: true}. The app's MPPT page:
    # "DC PV connected to MPPT", "Solar Rated Power", "Allow DC PV export to the grid"
    # (Commissioning Guide p. 22). None = no DC PV.
    dc_pv: dict | None = None
    # Component age and warranty (#115): {agate, apower, pv_inverter, pv_panels}, each
    # {installed, warranty_years, ...}; installed defaults to the commissioned date.
    components: dict | None = None
    # Starting values for the lifetime counters (Wh). None → the reference scan's
    # (REFERENCE_COUNTERS); a factory gateway sets them to 0 (gateway.py).
    grid_import_wh: float | None = None
    grid_export_wh: float | None = None
    pv_wh: float | None = None
    batt_discharge_wh: float | None = None
    batt_charge_wh: float | None = None


def _battery_model(spec: Any) -> dict:
    if spec is None:
        spec = "agate-measured"
    if isinstance(spec, str):
        spec = {"preset": spec}
    spec = dict(spec)
    name = spec.pop("preset", "agate-measured")
    if name not in BATTERY_PRESETS:
        raise ValueError(f"battery preset {name!r}: choose from {sorted(BATTERY_PRESETS)}")
    model = {**BATTERY_PRESETS[name], **spec}
    bad = set(model) - set(BATTERY_PRESETS["ideal"])
    if bad:
        raise ValueError(f"battery: unknown {sorted(bad)}")
    for k in ("charge_efficiency", "discharge_efficiency", "taper_efficiency"):
        if not 0 < model[k] <= 1:
            raise ValueError(f"battery.{k} must be in (0, 1]")
    return model


@dataclass
class RemoteControl:
    """M704 remote control: a FORCE while ``enabled`` (a WSet/WSetPct setpoint from a Modbus
    client). ``pct_hw`` uses the hardware sign (positive = discharge)."""
    enabled: bool = False
    mode: int = 0                 # WSetMod: 0 = percent (WSetPct), 1 = watts (WSet)
    watts: int = 0                # WSet, positive = charge
    pct_hw: float = 0.0           # WSetPct in percent, positive = discharge
    revert_enabled: bool = True   # WSetEnaRvrt
    revert_s: int = 60            # WSetRvrtTms
    revert_deadline: float | None = None
    revert_effective: bool = False  # hardware reversion actually releases control
    revert_inverted: bool = False   # V12: the reversion value applies during the countdown (#159)
    revert_watts: int = 0           # WSetRvrt, positive = charge (as ``watts``)
    revert_pct_hw: float = 0.0      # WSetPctRvrt, positive = discharge (as ``pct_hw``)

    def remaining(self, now: float) -> int:
        if self.revert_deadline is None:
            return 0
        return max(0, int(math.ceil(self.revert_deadline - now)))


@dataclass
class BatteryDispatch:
    """Battery dispatch through registers 17022-17027 (V12; franklinwh-modbus #157, one site):
    while ``enabled``, ``mode`` 1 charges and 2 discharges at ``watts`` until the SoC reaches
    ``soc10`` (0.1 %); 3 holds the battery at 0 W."""
    enabled: bool = False           # DispEna
    mode: int = 0                   # DispMod: 0 not set, 1 charge, 2 discharge, 3 standby
    watts: int = 0                  # DispW, magnitude
    timeout_s: int = 0xFFFFFFFF     # DispTmOut; 0xFFFFFFFF = none
    soc10: int = 200                # DispSoC, 0.1 %
    deadline: float | None = None

    def active(self) -> bool:
        return self.enabled and self.mode in (1, 2, 3)


@dataclass
class Utility:
    """What the utility supplies at the meter, per leg — the knobs for grid scenarios."""
    available: dict[str, bool]    # False on every leg = black-out; on one = phase loss
    v_pu: dict[str, float]        # per unit of the grid code's nominal L-N voltage
    hz: float


@dataclass
class PhaseState:
    v_ln: float = 0.0
    grid_w: float = 0.0
    load_w: float = 0.0
    gen_w: float = 0.0             # aGate output on this leg (PV + battery)
    var: float = 0.0               # reactive power on this leg, + = supplying
    import_wh: float = 0.0
    export_wh: float = 0.0


@dataclass
class Snapshot:
    ts: float
    solar_w: float
    load_w: float
    battery_w: float
    grid_w: float
    soc: float
    native_mode: int
    remote: bool
    ambient_c: float
    cabinet_c: float
    grid_import_wh: float
    grid_export_wh: float
    pv_wh: float
    batt_discharge_wh: float
    batt_charge_wh: float
    # grid & inverter state
    grid_connected: bool = True        # grid relay closed
    offgrid_requested: bool = False
    trip_reason: str | None = None
    trip_stage: str | None = None
    v_ln: float = 0.0                  # mean of connected legs, measured at the aGate
    hz: float = 0.0
    phases: dict = field(default_factory=dict)   # leg -> PhaseState (connected legs only)
    solar_available_w: float = 0.0
    solar_clipped_w: float = 0.0
    load_shed_w: float = 0.0
    pv_by_input: dict = field(default_factory=dict)
    inverter_state: int = INV_RUNNING
    run_status: int = RUN_STANDBY
    alarms: int = 0                    # 701.Alrm bitfield
    dc_alarms: int = 0                 # 714.PrtAlrms bitfield
    throttle_pct: int = 0
    var: float = 0.0                   # volt-var reactive power, + = supplying
    export_limit_w: float | None = None          # limit being enforced right now
    declared_export_limit_w: float | None = None  # connection-agreement limit
    export_over_limit_w: float = 0.0              # export above the declared limit
    der_connected: bool = True                    # CSIP opModConnect/opModEnergize
    csip_source: str = "none"                     # none | event | default | comms-loss-default
    loads: dict = field(default_factory=dict)     # served W per load component
    circuit_w: dict = field(default_factory=dict) # served W per smart circuit
    circuits_shed: bool = False                   # islanded: smart circuits dropped
    generator_w: float = 0.0                      # generator output into the house/battery
    v2l_w: float = 0.0                            # V2L: the EV supplying the house (#287)
    gen_state: int = 0                            # genStat: 0 off, 1 running, 2 cooldown, 3 fault
    gen_relay_closed: bool = False


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _even_split(phases: tuple[str, ...], shares: dict[str, float] | None) -> dict[str, float]:
    if not shares:
        return {ph: 1.0 / len(phases) for ph in phases}
    bad = set(shares) - set(phases)
    if bad:
        raise ValueError(f"split names legs {sorted(bad)} that are not connected {phases}")
    total = sum(shares.values()) or 1.0
    return {ph: shares.get(ph, 0.0) / total for ph in phases}


@dataclass
class _CircuitLoad:
    """Watts set on a smart circuit at runtime (#279), as the model sees a component."""
    circuit: int
    leg: str | None = None
    type: str = "circuit"


class Site:
    """One site. Thread-safe: protocol frontends call in from their own threads."""

    def __init__(self, config: SiteConfig | None = None, clock: Clock | None = None):
        self.config = cfg = config or SiteConfig()
        self.clock = clock or SystemClock()
        self.lock = threading.RLock()
        self.events = None                 # the gateway's EventLog (#140), set after backfill
        rng = random.Random(cfg.seed)
        self.sky_seed = cfg.seed if cfg.sky_seed is None else int(cfg.sky_seed)
        self.solar_peak_w = (cfg.solar_peak_w if cfg.solar_peak_w is not None
                             else 3500 + 2500 * rng.random())   # 0 = no solar (#238)
        self.home_base_w = cfg.home_base_w or (400 + 400 * rng.random())
        default_soc = 25 + 20 * rng.random()
        self.battery_model = _battery_model(cfg.battery)
        self.generator = Generator(cfg.generator)
        self.gen_wh = 0.0
        self._islanded_since: float | None = None
        # aPowers switched off at their physical switch (set_apower). They add no power; the
        # one combined SoC and capacity stay as they were (per-aPower SoC isn't modelled).
        self.install = thermal.Install.from_dict(cfg.install)
        self._ambient_lag: dict[str, float] | None = None     # 1 h / 8 h smoothed outside air
        self.cabinet_state_c: float | None = None            # integrated cabinet temperature
        bt = cfg.battery_temperature
        if bt is False or (bt is None and self.install is None):
            self.batt_temp = None
        else:
            given = dict(bt or {}) if bt is not True else {}
            bad = set(given) - set(thermal.BATTERY_THERMAL)
            if bad:
                raise ValueError(f"battery_temperature: unknown keys {sorted(bad)}; "
                                 f"known {sorted(thermal.BATTERY_THERMAL)}")
            self.batt_temp = {**thermal.BATTERY_THERMAL, **{k: float(v) for k, v in given.items()}}
        self.over_temp_auto = False                           # OVER_TEMP raised by the model
        self.utility_rules = UtilityRules.from_dict(cfg.utility)
        self.service = Service.from_dict(cfg.service)
        self.breaker_progress = 0.0                          # 0..1 towards a main-breaker trip
        self.main_breaker_open = False
        self.import_clipped_w = 0.0                          # import held back by the limits now
        if cfg.pv_temperature is False:
            self.pv_temp = None
        else:
            given = dict(cfg.pv_temperature or {})
            bad = set(given) - set(PV_TEMPERATURE)
            if bad:
                raise ValueError(f"pv_temperature: unknown keys {sorted(bad)}; known {sorted(PV_TEMPERATURE)}")
            self.pv_temp = {**PV_TEMPERATURE, **{k: float(v) for k, v in given.items()}}
        self.apower_off: set[int] = set()
        # Debug Mode (DC 1821 enable): the battery stops while grid-connected (candidate, #101).
        self.battery_held = False

        if cfg.ac_type not in AC_LAYOUTS:
            raise ValueError(f"ac_type must be 0, 1 or 2, not {cfg.ac_type!r}")
        layout = AC_LAYOUTS[cfg.ac_type]
        self.phase_angles = layout["angles"]
        self.phases: tuple[str, ...] = tuple(cfg.phases or layout["default"])
        if not self.phases or set(self.phases) - set(PHASES) or len(set(self.phases)) != len(self.phases):
            raise ValueError(f"phases must be distinct legs from {PHASES}, not {cfg.phases!r}")
        if len(self.phases) > layout["max"]:
            raise ValueError(f"ac_type {cfg.ac_type} allows at most {layout['max']} legs")
        if cfg.ac_type == 1 and set(self.phases) - {"L1", "L2"}:
            raise ValueError("split phase uses L1 and L2")
        self.load_split = _even_split(self.phases, cfg.load_split)
        self.gen_split = _even_split(self.phases, cfg.gen_split)

        self.grid: GridCode = get_grid_code(cfg.grid_code or default_grid_code(cfg.ac_type),
                                            **dict(cfg.grid_overrides))
        if cfg.ac_type == 0 and self.grid.nominal_v_ln < 200:      # #153: 60 V half-legs
            raise ValueError(f"ac_type 0 (single phase) with grid code {self.grid.name} "
                             f"({self.grid.nominal_v_ln:g} V line-to-neutral, North American split "
                             "phase) is not a real supply; use ac_type 1 (split phase, 120/240 V)")
        bad = set(cfg.pv_inputs) - set(PV_INPUTS)
        if bad:
            raise ValueError(f"unknown PV inputs {sorted(bad)}; choose from {PV_INPUTS}")

        self.soc = cfg.initial_soc if cfg.initial_soc is not None else default_soc
        # Off-grid full-battery PV cut-off (North America, #178): set at 100 %, cleared below 97 %.
        self.pv_cutoff = False
        bad = set(cfg.pv_non_1547) - set(PV_INPUTS)
        if bad:
            raise ValueError(f"pv_non_1547: unknown PV inputs {sorted(bad)}; choose from {PV_INPUTS}")
        # PV relays the aGate opened itself (#178): {input: (reason, since)}.
        self.pv_auto_open: dict[str, tuple[str, float]] = {}
        self.droop_hz: float | None = None        # formed frequency while drooping PV (#178)
        if cfg.native_mode not in MODE_NAMES:
            raise ValueError(f"native_mode must be one of {sorted(MODE_NAMES)}")
        self.native_mode = cfg.native_mode
        self.self_reserve = cfg.self_reserve
        self.tou_reserve = cfg.tou_reserve
        self.remote = RemoteControl()
        self.dispatch = BatteryDispatch()
        # Grid-response dynamics (gridcodes.ResponseTiming): lagged values of each function,
        # the dead-time history, the frequency backlash, the enter-service ramp and the soft
        # export-limit curtailment.
        self._resp: dict[str, float] | None = None
        self._resp_hist: deque = deque()
        self._f_over: float | None = None
        self._f_under: float | None = None
        self._es_ramp_from: float | None = None
        self._exp_cut = 0.0
        self._exp_need = 0.0
        self.export_breach_since: float | None = None   # enforced limit exceeded (> 50 W) since
        self._out_batt = 0.0                     # last actual battery W and PV fraction, so a
        self._out_gen = 1.0                      # tightening response lags from the output
        self.solar_override_w: float | None = None
        self.load_override_w: float | None = None
        self.circuit_load_w: dict[int, float] = {}    # watts set on a smart circuit at runtime (#279)
        self.ambient_override_c: float | None = None
        self.location = Location.from_dict(cfg.location)
        # Hardware models (#180): the aPower model sets capacity and power per unit.
        listed = (cfg.model or {}).get("apower")
        if isinstance(listed, (list, tuple)):          # mixed models: the list sets the units
            if cfg.apower_units not in (1, len(listed)):
                raise ValueError(f"apower_units {cfg.apower_units} but model.apower lists "
                                 f"{len(listed)} aPowers")
            cfg.apower_units = len(listed)
        self.model = models.resolve(cfg.model, country=self.location.country or "",
                                    hz=self.grid.nominal_hz, units=max(1, cfg.apower_units))
        units = self.model.units if self.model.mixed else (self.model.apower,) * max(1, cfg.apower_units)
        self.unit_models = units                     # aPower n is unit_models[n - 1]
        self.apower_w = sum(u.kw for u in units) * 1000 / len(units)   # per aPower (mean if mixed)
        self.rated_capacity_wh = sum(u.kwh for u in units) * 1000
        self.dc_pv = self._dc_pv_config(cfg.dc_pv, units)
        self.capacity_wh = self.rated_capacity_wh    # usable: scaled by SoH (_age, #115)
        from .components import Components
        self.components = Components(cfg.components, self.model.apower)
        self.soh = CALIBRATION_SOH
        self._soh_day: str | None = None
        self._pv_age = 1.0
        if cfg.pcs_derate_w is not None and float(cfg.pcs_derate_w) <= 0:
            raise ValueError("pcs_derate_w: the derated power per aPower in W (> 0), or null")
        self.pcs_derate_w = None if cfg.pcs_derate_w is None else float(cfg.pcs_derate_w)
        if cfg.power_limits not in ("settable", "locked"):
            raise ValueError(f"power_limits must be settable or locked, not {cfg.power_limits!r}")
        self.rate_w = self._rate_on()
        if self.location.timezone:
            self.tz: tzinfo | None = ZoneInfo(self.location.timezone)
        elif cfg.tz_offset_hours is not None:
            self.tz = dt_timezone(timedelta(hours=float(cfg.tz_offset_hours)))
        else:
            self.tz = None                                    # the host's local zone
        self.loads = LoadModel(cfg.loads, seed=cfg.seed, legs=self.phases) if cfg.loads else None
        self.accessories = models.accessories(cfg.accessories)
        if self.generator.hw.installed and not self.accessories["generator_module"]:
            raise ValueError("generator: installed, but accessories.generator_module is false")
        remote = sorted(set(cfg.pv_inputs) & {"remote1", "remote2"})
        if remote and not self.accessories["apbox"]:
            raise ValueError(f"pv_inputs {remote}: remote PV inputs need an aPbox "
                             "(accessories.apbox is false)")
        max_a = self.model.agate.gen_module_max_a      # #189: AU Generator Module, 80 A
        if max_a:
            self.generator.max_w = max_a * self.grid.nominal_v_ln
            try:
                self.generator.check_rating(self.generator.rated_w)
            except ValueError as e:
                raise ValueError(f"{e} ({max_a} A at {self.grid.nominal_v_ln:g} V, "
                                 f"{self.model.agate.name})") from None
        # Smart circuits per aGate model (#189): AU 1–2, North America 1–3; none without the module.
        k = self.model.agate.smart_circuits if self.accessories["smart_circuits"] else 0
        self.circuits: dict[int, Circuit] = {n: Circuit(DEFAULT_CIRCUITS[n]) for n in range(1, k + 1)}
        self.circuit_range = f"1–{k}" if k else "none (accessories.smart_circuits is false)"
        from .v2l import V2L
        self.v2l = V2L.from_dict(cfg.v2l)
        if self.v2l is not None:
            if not (self.accessories["smart_circuits"] and self.accessories["generator_module"]):
                raise ValueError("v2l: needs the smart circuits and the generator module "
                                 "(accessories.smart_circuits and generator_module)")
            if self.v2l.circuit not in self.circuits:
                raise ValueError(f"v2l: circuit {self.v2l.circuit}: {self.model.agate.name} has "
                                 f"smart circuits {self.circuit_range}")
        for n, c in (cfg.circuits or {}).items():
            n = int(n)
            if n not in self.circuits:
                raise ValueError(f"circuit {n}: {self.model.agate.name} has smart circuits {self.circuit_range}")
            for k, v in c.items():
                if not hasattr(self.circuits[n], k):
                    raise ValueError(f"circuit {n}: unknown field {k!r}")
                setattr(self.circuits[n], k, v)
        for comp in (self.loads.components if self.loads else []):
            if comp.circuit is not None and comp.circuit not in self.circuits:
                raise ValueError(f"{comp.name}: circuit {comp.circuit}: {self.model.agate.name} has "
                                 f"smart circuits {self.circuit_range}")
        self.replay = None
        if cfg.replay:
            rcfg = ReplayConfig.from_dict(cfg.replay)
            rcfg.apower_units = max(1, cfg.apower_units)
            self.replay = Replay(rcfg, local_midnight=self.local_midnight)
        from .pvmodel import from_config as _pv_model
        self.pvlib = _pv_model(cfg.pv)                       # None = the built-in PV model (#112)
        wdict = dict(cfg.weather or {})
        if self.location.latitude is not None:              # weather inherits the location
            wdict.setdefault("latitude", self.location.latitude)
            wdict.setdefault("longitude", self.location.longitude)
        self._build_weather(wdict)
        from .weather_events import WeatherEvents
        self.weather_events = WeatherEvents(cfg.weather_events, seed=self.sky_seed,
                                            start=self.clock.now(), local_midnight=self.local_midnight)

        # Grid, relays, alarms.
        self.utility = self._healthy_utility()
        self.grid_relay_closed = True
        self.offgrid_requested = False
        self.trip_reason: str | None = None
        self.trip_stage: str | None = None
        self.relay_events: list[dict] = []
        self._stage_since: dict[str, float] = {}
        self._normal_since: float | None = None
        window = self.grid.sustained_ov[1] if self.grid.sustained_ov else 0.0
        self._v_hist: deque[tuple[float, float]] = deque([(window, self.grid.typical_v_pu)])
        self.pv_relays = {name: True for name in PV_INPUTS}
        self.forced_alarms: dict[str, bool] = {}     # name -> latched (cleared by reset)
        self.dc_alarms = 0

        # Export compliance and the CSIP-AUS client.
        self.serial = ""                   # set by the owning Gateway (for the LFDI)
        self.export_limit_enforced = cfg.export_limit_enforced
        self.tou_schedule = tou.site_plan(cfg.tou_schedule)
        self.tou_rates = tou.parse_rates(cfg.tou_rates)
        self.export_breach_s = 0.0
        self.export_breach_wh = 0.0
        self.csip = CsipClient()

        self.load_wh = 0.0
        # Daily totals (Direct Connect 1301 kwh_*) and quarter-hour history (1303),
        # both on the site's local calendar. Today's totals start when the site does.
        self.history: dict[str, list[dict[str, float]]] = {}
        self._day_key: str | None = None
        self._day_base: dict[str, float] = {}

        start = {k: REFERENCE_COUNTERS[k] if getattr(cfg, k) is None else float(getattr(cfg, k))
                 for k in REFERENCE_COUNTERS}
        self.grid_import_wh = start["grid_import_wh"]
        self.grid_export_wh = start["grid_export_wh"]
        self.pv_wh = start["pv_wh"]
        self.batt_discharge_wh = start["batt_discharge_wh"]
        self.batt_charge_wh = start["batt_charge_wh"]
        n = len(self.phases)
        self.phase_import_wh = {ph: self.grid_import_wh / n for ph in self.phases}
        self.phase_export_wh = {ph: self.grid_export_wh / n for ph in self.phases}

        self._t = self.clock.now()
        if self.replay is not None:
            self.replay.start(self._t)
        self._age(self._t, force=True)
        self._roll_day(self._t)
        self._last = self._instant(self._t)

    def time_travel(self, seconds: float | None) -> None:
        """The time machine (#116): move the site's clock ``seconds`` ahead without simulating
        the time between (components age: SoH and PV follow the new date; SoC, counters and
        settings stay as they are). ``None`` returns to the real time. History starts a new day
        at the destination."""
        from .clock import OffsetClock
        with self.lock:
            self.step()
            if seconds is None:
                if isinstance(self.clock, OffsetClock):
                    self.clock = self.clock.base
            else:
                if float(seconds) <= 0:
                    raise ValueError("time-machine: only forward; reset: true returns to now")
                if not isinstance(self.clock, OffsetClock):
                    self.clock = OffsetClock(self.clock)
                self.clock.offset += float(seconds)
            self._t = self.clock.now()
            self._age(self._t, force=True)
            self._roll_day(self._t)
            self._last = self._instant(self._t)

    @property
    def time_travelled_s(self) -> float:
        from .clock import OffsetClock
        return self.clock.offset if isinstance(self.clock, OffsetClock) else 0.0

    SNAPSHOT_VERSION = 1
    _SNAP_COUNTERS = ("grid_import_wh", "grid_export_wh", "pv_wh", "batt_discharge_wh",
                      "batt_charge_wh", "gen_wh", "load_wh")

    def snapshot(self) -> dict:
        """The site's running state (#88): clock, SoC, counters, today's base, the quarter-hour
        history, circuit and generator energy, appliance (EV) sessions, the sky and the
        cabinet temperature. JSON/YAML-safe; :meth:`restore_snapshot` puts it back."""
        with self.lock:
            self.step()
            comps = self.loads.components if self.loads else []
            return {
                "version": self.SNAPSHOT_VERSION, "ts": self._t,
                "local_time": self.local_datetime(self._t).isoformat(timespec="seconds"),
                "timezone": self.timezone_name, "soc": self.soc,
                "counters": {k: getattr(self, k) for k in self._SNAP_COUNTERS},
                "phase_import_wh": dict(self.phase_import_wh),
                "phase_export_wh": dict(self.phase_export_wh),
                "day_key": self._day_key, "day_base": dict(self._day_base),
                "history": {d: [dict(h) for h in slots] for d, slots in self.history.items()},
                "circuit_wh": {n: c.energy_wh for n, c in self.circuits.items()},
                "generator": {"energy_wh": self.generator.energy_wh, "fuel_l": self.generator.fuel_l,
                              "starts": self.generator.starts},
                "appliances": {c.name: dict(c.state) for c in comps if getattr(c, "state", None)},
                "sky": None if self.weather is None else self.weather.cfg.sky,
                "cabinet_c": self.cabinet_state_c, "ambient_lag": self._ambient_lag,
            }

    def restore_snapshot(self, snap: dict) -> None:
        """Put a :meth:`snapshot` back. A manual or scaled clock is moved to its time, so the
        run continues from there; the real clock can't move, so the site resumes now with
        the saved state (the gap is not simulated)."""
        from .clock import ManualClock, ScaledClock
        import time as _time
        if snap.get("version") != self.SNAPSHOT_VERSION:
            raise ValueError(f"snapshot version {snap.get('version')!r}; this emulator reads "
                             f"{self.SNAPSHOT_VERSION}")
        with self.lock:
            if isinstance(self.clock, ManualClock):
                self.clock.set(float(snap["ts"]))
            elif isinstance(self.clock, ScaledClock):
                self.clock._sim0, self.clock._real0 = float(snap["ts"]), _time.time()
            self.soc = float(snap["soc"])
            for k, v in snap["counters"].items():
                setattr(self, k, float(v))
            self.phase_import_wh.update(snap.get("phase_import_wh") or {})
            self.phase_export_wh.update(snap.get("phase_export_wh") or {})
            self.history = {d: [dict(h) for h in slots] for d, slots in snap["history"].items()}
            self._day_key, self._day_base = snap.get("day_key"), dict(snap.get("day_base") or {})
            for n, wh in (snap.get("circuit_wh") or {}).items():
                if int(n) in self.circuits:
                    self.circuits[int(n)].energy_wh = float(wh)
            g = snap.get("generator") or {}
            self.generator.energy_wh = float(g.get("energy_wh", 0.0))
            self.generator.fuel_l = g.get("fuel_l")
            self.generator.starts = int(g.get("starts", 0))
            for c in (self.loads.components if self.loads else []):
                if c.name in (snap.get("appliances") or {}):
                    c.state = dict(snap["appliances"][c.name])
            if snap.get("sky") and self.weather is not None:
                self.weather.cfg.sky = snap["sky"]
            self.cabinet_state_c = snap.get("cabinet_c")
            self._ambient_lag = snap.get("ambient_lag")
            self._t = self.clock.now()
            self._roll_day(self._t)
            self._last = self._instant(self._t)

    def backfill(self, days: float, step_s: float = 60.0) -> None:
        """Run the model over the ``days`` before now, as if the site had been running: the
        quarter-hour history, today's totals and the lifetime counters advance together. The
        configured state (SoC, counters) is the state at the start of that period."""
        from .clock import ManualClock
        real = self.clock
        end = real.now()
        sim = ManualClock(end - days * 86400.0)
        with self.lock:
            self.clock = sim
            self._t = sim.now()
            self._day_key = None
            self.history.clear()
            if self.replay is not None:
                self.replay.start(self._t)
            self._roll_day(self._t)
            self._last = self._instant(self._t)
        while sim.now() < end:
            sim.advance(min(step_s, end - sim.now()))
            self.step()
        with self.lock:
            self.clock = real

    def _healthy_utility(self) -> Utility:
        g = self.grid
        return Utility(available={ph: True for ph in self.phases},
                       v_pu={ph: g.typical_v_pu for ph in self.phases}, hz=g.typical_hz)

    # -- time ------------------------------------------------------------------
    def local_datetime(self, ts: float) -> datetime:
        """Wall-clock time at the site (DST-aware with an IANA timezone)."""
        if self.tz is None:
            return datetime.fromtimestamp(ts).astimezone()
        return datetime.fromtimestamp(ts, self.tz)

    def local_midnight(self, ts: float) -> float:
        d = self.local_datetime(ts)
        return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    def local_time(self, ts: float) -> time.struct_time:
        return self.local_datetime(ts).timetuple()

    def local_date(self, ts: float) -> str:
        return self.local_datetime(ts).strftime("%Y-%m-%d")

    def utc_offset_hours(self, ts: float) -> float:
        return self.local_datetime(ts).utcoffset().total_seconds() / 3600

    def is_dst(self, ts: float) -> bool:
        return bool(self.local_datetime(ts).dst())

    @property
    def timezone_name(self) -> str:
        if self.location.timezone:
            return self.location.timezone
        if self.config.tz_offset_hours is not None:
            return f"UTC{float(self.config.tz_offset_hours):+g}"
        return ""

    def _counters(self) -> dict[str, float]:
        return {"kwh_uti_in": self.grid_import_wh, "kwh_uti_out": self.grid_export_wh,
                "kwh_sun": self.pv_wh, "kwh_gen": self.gen_wh, "kwh_fhp_di": self.batt_discharge_wh,
                "kwh_fhp_chg": self.batt_charge_wh, "kwh_load": self.load_wh}

    def today_kwh(self) -> dict[str, float]:
        """Energy since local midnight (or since the site started, on its first day)."""
        with self.lock:
            now = self._counters()
            base = self._day_base or now
            return {k: (now[k] - base[k]) / 1000.0 for k in now}

    def _roll_day(self, ts: float) -> str:
        key = self.local_date(ts)
        if key != self._day_key:
            self._day_key = key
            self._day_base = self._counters()
            self.history.setdefault(key, [])
            for old in sorted(self.history)[:-106]:      # ~105-day window, like the aGate
                del self.history[old]
        return key

    def _record_history(self, ts: float, dt: float, snap: "Snapshot") -> None:
        key = self._roll_day(ts)
        lt = self.local_time(ts)
        slot = min(95, (lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec) // 900)
        slots = self.history[key]
        while len(slots) <= slot:
            slots.append({"s": 0.0, "uti": 0.0, "fhp": 0.0, "load": 0.0, "gen": 0.0})
        h = slots[slot]
        h["s"] += dt
        h["uti"] += snap.grid_w * dt
        h["fhp"] += snap.battery_w * dt
        h["load"] += snap.load_w * dt
        h["gen"] = h.get("gen", 0.0) + snap.generator_w * dt
        h["v2l"] = h.get("v2l", 0.0) + snap.v2l_w * dt        # the cloud's energy history (#301)
        h["soc"] = h.get("soc", 0.0) + snap.soc * dt

    def local_hour(self, ts: float) -> float:
        d = self.local_datetime(ts)
        return d.hour + d.minute / 60 + (d.second + d.microsecond / 1e6) / 3600

    # -- environment curves (ported from SyntheticSite) -------------------------
    def solar_w(self, ts: float) -> float:
        """PV output: the solar model's, or a forced value capped at it, since forced solar
        cannot exceed what the sun gives at this place and time (0 at night; #56)."""
        model = self.solar_model_w(ts)
        if self.solar_override_w is not None:
            forced = max(0.0, self.solar_override_w)
            return min(forced, model) if self.config.cap_forced_solar else forced
        return model

    def _build_weather(self, wdict: dict) -> None:
        wcfg = WeatherConfig.from_dict(wdict)
        self.weather = None if wcfg.model == "bell" else Weather(
            wcfg, seed=self.sky_seed, kwp=self.solar_peak_w / 1000.0 / wcfg.efficiency)
        if self.weather is not None:                         # #268: say when Open-Meteo falls back
            self.weather.on_fallback = lambda text: (getattr(self, "events", None) is not None
                                                     and self.events.add("weather", text))
            if self.pvlib is not None:
                self.weather.clear_sky = self.pvlib.clear_sky_poa

    def set_weather_model(self, model: str | None, latitude: float | None = None,
                          longitude: float | None = None) -> None:
        """Change the weather model now (#278). Coordinates: these, else the current weather's,
        else the site's location. They are the weather's only: the site's time zone and its
        location stay as configured."""
        with self.lock:
            cur = self.weather.cfg if self.weather is not None else None
            wdict = {k: v for k, v in (self.config.weather or {}).items() if k not in ("model", "latitude", "longitude")}
            if cur is not None:
                wdict.update(sky=cur.sky, flicker=cur.flicker)
            lat = latitude if latitude is not None else (cur.latitude if cur else self.location.latitude)
            lon = longitude if longitude is not None else (cur.longitude if cur else self.location.longitude)
            if (latitude is None) != (longitude is None):
                raise ValueError("weather: give latitude and longitude together")
            if latitude is not None and not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError("weather: latitude is -90..90 and longitude -180..180")
            if model is None:
                model = cur.model if cur else ("open-meteo" if latitude is not None else "bell")
            if lat is not None and model != "bell":
                wdict.update(latitude=lat, longitude=lon)
                if latitude is not None:
                    wdict.pop("azimuth", None)                # re-derive north/south facing
            if model in ("synthetic", "open-meteo") and lat is None:
                raise ValueError(f"weather: model {model} needs a place: give latitude and longitude "
                                 "(this gateway has no location)")
            wdict["model"] = model
            self._build_weather(wdict)

    def solar_model_w(self, ts: float) -> float:
        """What the solar model gives now: replayed data (as measured), or the weather model or
        the bell curve, each with the panel-temperature loss (#109)."""
        if self.replay is not None:
            v = self.replay.solar_w(ts)
            if v is not None:
                return v
        poa, base = self._solar_poa_w(ts)
        wx = self.weather_events.factor(ts)                  # #270: a scheduled darker sky
        return base * wx * self.pv_temperature_factor(ts, poa * wx)[1] * self._pv_age

    def _solar_poa_w(self, ts: float) -> tuple[float, float]:
        """(irradiance on the array W/m², PV output before the temperature loss W)."""
        if self.weather is not None:
            poa = self.weather.poa(ts)
            return poa, max(0.0, poa / 1000.0 * self.weather.kwp * self.weather.cfg.efficiency * 1000.0)
        hour = self.local_hour(ts)
        factor = max(0.0, math.sin((hour - 6.0) * math.pi / 14.0)) if 6.0 <= hour <= 20.0 else 0.0
        cloud = 0.88 + 0.12 * math.sin(ts / 15.0 + self.sky_seed * 0.7)
        base = max(0.0, self.solar_peak_w * factor ** 1.3 * cloud)
        return base / self.solar_peak_w * 1000.0 if self.solar_peak_w else 0.0, base   # peak ≈ 1000 W/m²

    def _age(self, ts: float, force: bool = False) -> None:
        """Once a local day (#115): aPower SoH from age and throughput, and the usable
        capacity with it. Capacity scales against the SoH the loss model was calibrated at, so
        the reference site at that age is unchanged."""
        today = self.local_date(ts)
        if today == self._soh_day and not force:
            return
        self._soh_day = today
        units = max(1, self.config.apower_units)
        self.soh = self.components.apower_soh(today, self.batt_discharge_wh / units)
        self.capacity_wh = self.rated_capacity_wh * self.soh / CALIBRATION_SOH
        self._pv_age = self.components.pv_factor(today)

    def pv_temperature_factor(self, ts: float, poa: float | None = None) -> tuple[float | None, float]:
        """(cell °C, output factor). (None, 1.0) when turned off or in the dark."""
        t = self.pv_temp
        if t is None:
            return None, 1.0
        if poa is None:
            poa = self._solar_poa_w(ts)[0]
        if poa <= 0:
            return None, 1.0
        cell = (self.pvlib.cell_c(poa, self.ambient_c(ts)) if self.pvlib is not None
                else pv_cell_c(self.ambient_c(ts), poa, t["noct"]))
        return cell, max(0.0, 1.0 + t["temp_coeff"] * (cell - t["ref_cell_c"]))

    def load_w(self, ts: float) -> float:
        if self.load_override_w is not None:
            return max(0.0, self.load_override_w)
        hour = self.local_hour(ts)
        morning = 900 * math.exp(-((hour - 8.0) ** 2) / 1.5)
        evening = 1400 * math.exp(-((hour - 19.0) ** 2) / 3.5)
        jitter = 1.0 + 0.04 * math.sin(ts / 4.0 + self.config.seed * 1.3)
        return max(0.0, (self.home_base_w + morning + evening) * jitter)

    def pv_relays_closed(self) -> dict[str, bool]:
        """Each PV relay as it is: closed unless opened by request or by the aGate (#178)."""
        return {n: self.pv_relays[n] and n not in self.pv_auto_open for n in PV_INPUTS}

    def _pv_inputs(self, ts: float) -> dict[str, float]:
        """Solar available on each PV input, after its relay."""
        total = self.solar_w(ts)
        shares = self.config.pv_inputs
        norm = sum(shares.values()) or 1.0
        closed = self.pv_relays_closed()
        return {name: (total * shares.get(name, 0.0) / norm if closed[name] else 0.0)
                for name in PV_INPUTS}

    def _pv_relay_rules(self, snap: "Snapshot", ts: float) -> None:
        """North America off-grid (#178): on a surplus, open the relays of inputs whose
        inverters don't follow IEEE 1547 (they can't droop); open every producing input when
        the surplus is more than droop can take away (the formed frequency tops out at
        62.2 Hz). On the grid (#180): open every producing input when PV is curtailed to hold
        the PCS export limit (PEL), which the battery could not absorb (FranklinWH PCS
        Technical Brief: "cut off the PV system by opening the PV relay"; reclose interval not
        given). Each closes again after PV_RELAY_HOLD_S, and on a change between on- and
        off-grid. Elsewhere they stay closed."""
        if self.model.region != models.NA or snap.hz <= 0:
            self.pv_auto_open.clear()
            return
        for n, (why, since) in list(self.pv_auto_open.items()):
            if ts - since >= PV_RELAY_HOLD_S or (why in (PEL_REASON, BUSBAR_REASON)) != snap.grid_connected:
                del self.pv_auto_open[n]
        shares = self.config.pv_inputs
        producing = [n for n in PV_INPUTS if shares.get(n, 0) > 0
                     and self.pv_relays[n] and n not in self.pv_auto_open]
        if snap.grid_connected and self.busbar_a(snap) > AGATE_BUSBAR_A:
            for n in producing:
                self.pv_auto_open[n] = (BUSBAR_REASON, ts)
            return
        if snap.solar_clipped_w <= 1 or self.pv_cutoff:
            return
        if snap.grid_connected:
            pel = self.pcs_export_limit()
            if pel is not None and snap.export_limit_w == pel:
                for n in producing:
                    self.pv_auto_open[n] = (PEL_REASON, ts)
            return
        g = self.grid
        rated = max(self.solar_peak_w, snap.solar_available_w)
        drooping = sum(shares.get(n, 0) for n in producing if n not in self.config.pv_non_1547)
        reach = (PV_CUTOFF_HZ - g.nominal_hz - DROOP_DB_HZ) / (DROOP_K * g.nominal_hz)
        if snap.solar_clipped_w > reach * rated * drooping / (sum(shares.values()) or 1.0):
            for n in producing:
                self.pv_auto_open[n] = ("above charge capacity", ts)
        else:
            for n in producing:
                if n in self.config.pv_non_1547:
                    self.pv_auto_open[n] = ("not IEEE 1547", ts)

    # -- grid ----------------------------------------------------------------------
    def busbar_a(self, snap: "Snapshot") -> float:
        """Current through the aGate busbar, per leg: aPower discharge + grid import + solar
        (PCS Technical Brief's sum; grid + solar while charging)."""
        v = self.grid.nominal_v_ln * len(self.phases)
        return (max(0.0, snap.battery_w) + max(0.0, snap.grid_w) + snap.solar_w) / v if v else 0.0

    def _droop(self, clipped_w: float, solar_avail_w: float, dt: float) -> float:
        """North America off-grid: the frequency the aGate forms so IEEE 1547 inverters droop
        away ``clipped_w`` (Freq/Watt against rated PV), ramped at 0.2 Hz/s. PV is still
        balanced at once; only the frequency shows the ramp. Elsewhere: nominal."""
        g = self.grid
        if self.model.region != models.NA:
            return g.nominal_hz
        if clipped_w > 1 and solar_avail_w > 0:
            frac = min(1.0, clipped_w / max(self.solar_peak_w, solar_avail_w))
            target = min(PV_CUTOFF_HZ, g.nominal_hz + DROOP_DB_HZ + frac * DROOP_K * g.nominal_hz)
        else:
            target = g.nominal_hz
        cur = g.nominal_hz if self.droop_hz is None else self.droop_hz
        step = DROOP_RAMP_HZ_S * max(dt, 0.0)
        cur = target if abs(target - cur) <= step else cur + step * (1 if target > cur else -1)
        self.droop_hz = None if cur == g.nominal_hz else cur
        return cur

    def nominal_v_ln(self) -> float:
        return self.grid.nominal_v_ln

    def v_ll(self, a: str, b: str, v: dict[str, float]) -> float:
        """Line-to-line magnitude from two L-N phasors."""
        va, vb = v.get(a, 0.0), v.get(b, 0.0)
        theta = math.radians(self.phase_angles[a] - self.phase_angles[b])
        return math.sqrt(max(0.0, va * va + vb * vb - 2 * va * vb * math.cos(theta)))

    def _all_up(self) -> bool:
        return all(self.utility.available.values())

    def _v_extremes(self) -> tuple[float, float]:
        vs = [self.utility.v_pu[ph] for ph in self.phases if self.utility.available[ph]]
        return (min(vs), max(vs)) if vs else (0.0, 0.0)

    def _stage_active(self, kind: str, threshold: float) -> bool:
        lo, hi = self._v_extremes()
        hz = self.utility.hz
        return {"v_lo": lo < threshold, "v_hi": hi > threshold,
                "hz_lo": hz < threshold, "hz_hi": hz > threshold}[kind]

    def _in_es_window(self) -> bool:
        if not self._all_up() or self.main_breaker_open:
            return False
        g = self.grid
        lo, hi = self._v_extremes()
        return (g.es_v_pu[0] <= lo and hi <= g.es_v_pu[1]
                and g.es_hz[0] <= self.utility.hz <= g.es_hz[1])

    def _v_average(self) -> float:
        total = sum(dt for dt, _ in self._v_hist) or 1.0
        return sum(dt * v for dt, v in self._v_hist) / total

    def _record_voltage(self, dt: float) -> None:
        if not self.grid.sustained_ov or dt <= 0:
            return
        window = self.grid.sustained_ov[1]
        self._v_hist.append((dt, self._v_extremes()[1] if self._all_up() else 0.0))
        excess = sum(d for d, _ in self._v_hist) - window
        while excess > 1e-9:
            d, v = self._v_hist[0]
            if d <= excess:
                self._v_hist.popleft()
                excess -= d
            else:
                self._v_hist[0] = (d - excess, v)
                break

    def _timers_running(self) -> bool:
        return bool(self._stage_since) or self._normal_since is not None

    def _open_relay(self, reason: str, stage: str | None, ts: float) -> None:
        if self.grid_relay_closed:
            self._islanded_since = ts
            self.relay_events.append({"ts": ts, "event": "open", "reason": reason,
                                      "stage": stage})
        self.grid_relay_closed = False
        self.trip_reason, self.trip_stage = reason, stage
        self._stage_since.clear()
        self._normal_since = None

    def _protect(self, ts: float) -> None:
        """Open/close the grid relay per the grid code."""
        g = self.grid
        if self.offgrid_requested:
            if self.grid_relay_closed or self.trip_reason != "requested":
                self._open_relay("requested", None, ts)
            return
        if self.grid_relay_closed:
            if self.main_breaker_open:
                self._open_relay("main-breaker", None, ts)
                return
            up = self.utility.available
            if not any(up.values()):
                self._open_relay("outage", None, ts)
                return
            if not all(up.values()):
                lost = ",".join(ph for ph in self.phases if not up[ph])
                self._open_relay("phase-loss", lost, ts)
                return
            for st in g.trips:
                if self._stage_active(st.kind, st.threshold):
                    since = self._stage_since.setdefault(st.name, ts)
                    if ts - since >= st.delay_s - 1e-9:
                        self._open_relay(_TRIP_REASON[st.kind], st.name, ts)
                        return
                else:
                    self._stage_since.pop(st.name, None)
            if g.sustained_ov and self._v_average() > g.sustained_ov[0]:
                self._open_relay("over-voltage", "sustained", ts)
        else:
            if not self._in_es_window():
                self._normal_since = None
                return
            if self._normal_since is None:
                self._normal_since = ts
            if ts - self._normal_since >= g.es_delay_s - 1e-9:
                self.relay_events.append({"ts": ts, "event": "close", "reason": None,
                                          "stage": None, "normal_for": ts - self._normal_since})
                self.grid_relay_closed = True
                self._islanded_since = None
                self.trip_reason = self.trip_stage = None
                self._normal_since = None
                if g.response is not None and g.es_ramp_s > 0:
                    self._es_ramp_from = ts               # 703 ESRmpTms ramp from zero

    # -- grid-support responses ----------------------------------------------------------
    def _response_targets(self) -> dict[str, float]:
        """Instantaneous grid-support targets, from the curves. Over- and under-frequency
        responses see the frequency through a backlash of ``hysteresis_hz`` (a response is
        released only once the frequency has come back by that much)."""
        g, rated = self.grid, float(self.rate_w)
        f = self.utility.hz
        hyst = g.response.hysteresis_hz if g.response else 0.0
        if self._f_over is None or f >= self._f_over or f < self._f_over - hyst:
            self._f_over = f if (self._f_over is None or f >= self._f_over) else f + hyst
        if self._f_under is None or f <= self._f_under or f > self._f_under + hyst:
            self._f_under = f if (self._f_under is None or f <= self._f_under) else f - hyst
        fo, fu = self._f_over, self._f_under
        t = {"fw_hi": rated, "fw_lo": -rated, "vw_hi": rated, "vw_lo": -rated,
             "gen_fw": 1.0, "gen_vw": 1.0, "var": 0.0}
        fw = g.freq_watt
        if fw:
            if fo > fw.f_ulco:
                if fo < fw.f_transition:
                    t["fw_hi"] = rated * (1.0 - (fo - fw.f_ulco) / (fw.f_transition - fw.f_ulco))
                else:
                    t["fw_hi"] = -rated * min(1.0, (fo - fw.f_transition)
                                              / (fw.f_pmin - fw.f_transition))
                t["gen_fw"] = _clamp01(1.0 - (fo - fw.f_ulco) / (fw.f_pmin - fw.f_ulco))
            if fu < fw.f_llco:
                if fu > fw.f_stop_ch:
                    t["fw_lo"] = -rated * (1.0 - (fw.f_llco - fu) / (fw.f_llco - fw.f_stop_ch))
                else:
                    t["fw_lo"] = rated * min(1.0, (fw.f_stop_ch - fu) / (fw.f_stop_ch - fw.f_pmax))
        v_lo, v_hi = self._v_extremes()
        if g.volt_watt:
            t["vw_hi"] = rated * interpolate(g.volt_watt, v_hi)
            t["gen_vw"] = interpolate(g.volt_watt, v_hi)
        if g.volt_watt_charge:
            t["vw_lo"] = -rated * interpolate(g.volt_watt_charge, v_lo)
        if g.volt_var:
            vs = [self.utility.v_pu[ph] for ph in self.phases]
            t["var"] = interpolate(g.volt_var, sum(vs) / len(vs)) * self.s_rated_va()
        return t

    _RESP_GROUP = {"fw_hi": "freq", "fw_lo": "freq", "gen_fw": "freq",
                   "vw_hi": "volt", "vw_lo": "volt", "gen_vw": "volt", "var": "var"}

    def _update_responses(self, dt: float, end: float) -> None:
        """Advance the response dynamics over ``[self._t, end]`` with the grid as it is now."""
        timing = self.grid.response
        targets = self._response_targets()
        if timing is None or self._resp is None:
            self._resp = dict(targets)
            self._resp_hist.clear()
            self._resp_hist.append((self._t, targets))
            return
        self._resp_hist.append((self._t, targets))
        cutoff = end - timing.start_s
        while len(self._resp_hist) > 1 and self._resp_hist[1][0] <= cutoff + 1e-9:
            self._resp_hist.popleft()
        delayed = self._resp_hist[0][1] if self._resp_hist[0][0] <= cutoff + 1e-9 else None
        if delayed is not None and dt > 0:
            # Responses are timed on the *output* (AS/NZS 4777.2): a tightening cap starts
            # from what is actually being delivered, not from the rating.
            r = self._resp
            if delayed["fw_hi"] < r["fw_hi"]:
                r["fw_hi"] = min(r["fw_hi"], max(self._out_batt, delayed["fw_hi"]))
            if delayed["vw_hi"] < r["vw_hi"]:
                r["vw_hi"] = min(r["vw_hi"], max(self._out_batt, delayed["vw_hi"]))
            if delayed["fw_lo"] > r["fw_lo"]:
                r["fw_lo"] = max(r["fw_lo"], min(self._out_batt, delayed["fw_lo"]))
            if delayed["vw_lo"] > r["vw_lo"]:
                r["vw_lo"] = max(r["vw_lo"], min(self._out_batt, delayed["vw_lo"]))
            for g in ("gen_fw", "gen_vw"):
                if delayed[g] < r[g]:
                    r[g] = min(r[g], max(self._out_gen, delayed[g]))
            k = -math.log(1.0 - timing.settle_frac)
            taus = {"freq": timing.freq_settle_s / k, "volt": timing.volt_settle_s / k,
                    "var": timing.var_settle_s / k}
            for key, tgt in delayed.items():
                tau = taus[self._RESP_GROUP[key]]
                a = math.exp(-dt / tau) if tau > 0 else 0.0
                self._resp[key] = tgt + (self._resp[key] - tgt) * a
        if dt > 0:
            tau = timing.export_settle_s / -math.log(1.0 - timing.settle_frac)
            a = math.exp(-dt / tau) if tau > 0 else 0.0
            self._exp_cut = self._exp_need + (self._exp_cut - self._exp_need) * a
        if self._es_ramp_from is not None and end - self._es_ramp_from >= self.grid.es_ramp_s:
            self._es_ramp_from = None

    def _responses_settling(self) -> bool:
        if self.grid.response is None or self._resp is None:
            return False
        if self._es_ramp_from is not None or abs(self._exp_cut - self._exp_need) > 1.0:
            return True
        targets = self._response_targets()
        if any(h[1] != targets for h in self._resp_hist):
            return True                               # a change still inside the dead time
        return any(abs(self._resp[k] - v) > (0.002 if k.startswith("gen") else 1.0)
                   for k, v in targets.items())

    def _es_ramp(self, ts: float) -> float:
        """Enter-service ramp factor after a reconnect (1.0 when not ramping)."""
        if self._es_ramp_from is None:
            return 1.0
        return _clamp01((ts - self._es_ramp_from) / self.grid.es_ramp_s)

    def _applied(self) -> dict[str, float]:
        return self._resp if self._resp is not None else self._response_targets()

    def _storage_window(self, ts: float | None = None) -> tuple[float, float]:
        """(highest, lowest) battery power the grid code allows right now.

        Frequency-watt can cap discharge (and beyond f_transition force charging) or cap
        charging (and beyond f_stop_ch force discharging); volt-watt caps discharge at
        high voltage and charging at low voltage. Lagged per the grid code's response
        timing; discharge also follows the enter-service ramp after a reconnect.
        """
        r = self._applied()
        hi = min(r["fw_hi"], r["vw_hi"]) if r["fw_hi"] > 0 else r["fw_hi"]
        lo = max(r["fw_lo"], r["vw_lo"]) if r["fw_lo"] < 0 else r["fw_lo"]
        if hi > 0:
            hi = min(hi, self.rate_w * self._es_ramp(self._t if ts is None else ts))
        return hi, lo

    def _generation_factor(self, ts: float | None = None) -> float:
        """PV output cap from over-frequency, volt-watt and the enter-service ramp."""
        r = self._applied()
        return min(r["gen_fw"], r["gen_vw"], self._es_ramp(self._t if ts is None else ts))

    def s_rated_va(self) -> float:
        return VA_PER_APOWER * self.apower_units_on()

    def _reactive_var(self) -> float:
        """Volt-var: reactive power (+ supplying) from the mean connected-leg voltage, lagged."""
        if not self.grid.volt_var:
            return 0.0
        return self._applied()["var"]

    # -- control ------------------------------------------------------------------
    def set_tou_schedule(self, blocks: list | None = None, rates: dict | None = None) -> None:
        """Replace the TOU schedule (None = the default, [] = no plan, False = keep it) and/or
        the rates. Doesn't change the mode."""
        schedule = tou.site_plan(blocks) if blocks is not False else None
        parsed_rates = tou.parse_rates(rates) if rates is not None else None
        with self.lock:
            self.step()
            if schedule is not None:
                self.tou_schedule = schedule
            if parsed_rates is not None:
                self.tou_rates = parsed_rates

    def tou_now(self, ts: float) -> dict:
        """The schedule, the rates and the active block with its time left. No plan (#368): an
        empty schedule and ``active`` None."""
        lt = self.local_datetime(ts)
        minute = lt.hour * 60 + lt.minute + lt.second / 60.0
        b = tou.block_at(self.tou_schedule, minute)
        if b is None:
            return {"schedule": [], "rates": {str(k): v for k, v in self.tou_rates.items()},
                    "active": None}
        active = {**tou.public(b), "remaining_min": round(b["_end"] - minute, 1),
                  "rates": self.tou_rates.get(b["waveType"])}
        return {"schedule": [tou.public(x) for x in self.tou_schedule],
                "rates": {str(k): v for k, v in self.tou_rates.items()}, "active": active}

    def active_reserve(self) -> float:
        if self.native_mode == MODE_TOU:
            return float(self.tou_reserve)
        if self.native_mode == MODE_BACKUP:
            return 100.0
        return float(self.self_reserve)

    def force_status(self) -> dict | None:
        """The M704 force or the 17000 dispatch, if one is on: direction from the requested
        battery power."""
        r = self.remote
        if r.enabled:
            t = self._remote_target()
            via = "WSet" if r.mode == 1 else "WSetPct"
        elif self.dispatch.active():
            t, via = self._dispatch_target(), "17000"
        else:
            return None
        direction = "discharge" if t > 0 else "charge" if t < 0 else "standby"
        return {"direction": direction, "via": via, "target_w": round(t)}

    def vpp_active(self) -> bool:
        """Remote battery control is on: an M704 force, or the 17000 dispatch (the app shows
        "VPP Mode" for it, reference aGate 2026-12-03, franklinwh-modbus #157)."""
        return self.remote.enabled or self.dispatch.active()

    def _dispatch_target(self) -> float:
        """Requested battery power (internal sign, + = discharge) under the 17000 dispatch: the
        battery stopped at DispSoC both ways on the reference aGate (franklinwh-modbus #157)."""
        d = self.dispatch
        target = d.soc10 / 10.0
        if d.mode == 1 and self.soc < target:
            return -float(d.watts)
        if d.mode == 2 and self.soc > target:
            return float(d.watts)
        return 0.0

    def _remote_target(self) -> float:
        """Requested battery power (internal sign) while M704 control is enabled."""
        r = self.remote
        reverting = (r.revert_inverted and r.revert_enabled and r.revert_deadline is not None
                     and self._t < r.revert_deadline)  # V12: the reversion value, until expiry
        if r.mode == 1:
            return -float(r.revert_watts if reverting else r.watts)   # WSet: positive = charge
        # WSetPct is a percentage of the 5 kW *rating* (M702 does not scale with
        # aPower count); values beyond ±100 % saturate at the rating.
        pct = max(-100.0, min(100.0, r.revert_pct_hw if reverting else r.pct_hw))
        return pct / 100.0 * self.apower_w

    def _native_target(self, solar: float, load: float, hour: float) -> float:
        net = load - solar                             # >0 deficit, <0 surplus
        mode = self.native_mode
        if mode == MODE_BACKUP:                        # fill to 100 % from solar and grid (#138)
            return -float(self.rate_w)                 # at the rating; never discharge
        if mode == MODE_TOU:                           # the schedule's block decides (tou.py)
            block = tou.block_at(self.tou_schedule, hour * 60.0)
            if block is not None:
                return tou.target_w(block["dispatchId"], net, self.rate_w)
            # No TOU plan (#368): self-consumption, as an all-day gap (gaps run SELF). Plausible,
            # not verified: what an aGate in TOU mode without a tariff does isn't documented.
        return net                                     # self-consumption

    @staticmethod
    def _dc_pv_config(d: dict | None, units) -> dict | None:
        """Check ``dc_pv`` against the aPower S units: up to 15 kW of DC PV each (datasheet
        MPPT limit, catalogued in models.py)."""
        if d is None:
            return None
        d = dict(d)
        bad = set(d) - {"rated_w", "export"}
        if bad:
            raise ValueError(f"dc_pv: unknown keys {sorted(bad)}; known ['export', 'rated_w']")
        hybrids = [u for u in units if u.mppt_count]
        if not hybrids:
            raise ValueError("dc_pv: needs an aPower S (the only aPower with MPPT inputs)")
        limit = sum((u.mppt_max_kw or 0) * 1000 for u in hybrids)
        rated = float(d.get("rated_w", 0))
        if not 0 < rated <= limit:
            raise ValueError(f"dc_pv.rated_w: 0 < rated_w <= {limit:g} W "
                             f"({len(hybrids)} aPower S × their MPPT limit)")
        return {"rated_w": rated, "export": bool(d.get("export", True)),
                "inverter_w": sum(u.kw * 1000 for u in hybrids)}

    def _dc_pv_w(self, ts: float) -> float:
        """DC PV available now: the site's solar shape (weather, temperature, age) at dc_pv's
        rating."""
        if self.dc_pv is None or not self.solar_peak_w:
            return 0.0
        return self.solar_model_w(ts) / self.solar_peak_w * self.dc_pv["rated_w"]

    def _dc_pv_caps(self, pv: dict, load: float, max_dis: float, max_chg: float,
                    islanded: bool) -> tuple[float, float]:
        """The aPower S inverter carries DC PV and battery discharge together: DC PV beyond
        what the inverter and the battery's charging can take is curtailed, and discharge gives
        way to the DC PV. Without export, DC PV only serves the house and the battery.
        Returns (DC PV curtailed W, max discharge W). Plausible, from the datasheet ratings."""
        dc = pv.get("mppt", 0.0)
        if not dc:
            return 0.0, max_dis
        inv = self.dc_pv["inverter_w"]
        allowed = inv + max_chg
        if not self.dc_pv["export"] and not islanded:
            ac_pv = sum(v for k, v in pv.items() if k != "mppt")
            allowed = min(allowed, max(0.0, load - ac_pv) + max_chg)
        cut = max(0.0, dc - allowed)
        pv["mppt"] = dc - cut
        return cut, max(0.0, min(max_dis, inv - pv["mppt"]))

    def _unit_w(self) -> float:
        """One aPower's power after the installer's derate (the mean, with mixed models)."""
        return self.apower_w if self.pcs_derate_w is None else min(self.apower_w, self.pcs_derate_w)

    def _units_on(self) -> list:
        return [m for n, m in enumerate(self.unit_models, 1) if n not in self.apower_off]

    def _rate_on(self) -> float:
        """Discharge power of the aPowers switched on, each after the derate (#180, #185)."""
        cap = float("inf") if self.pcs_derate_w is None else self.pcs_derate_w
        return sum(min(m.kw * 1000, cap) for m in self._units_on())

    def _limits(self, floor: float, dt: float, ceiling: float = 100.0) -> tuple[float, float]:
        """(max discharge W, max charge W) given rate, SoC, floor, ceiling and step length."""
        max_dis = float(self.rate_w)
        cap = float("inf") if self.pcs_derate_w is None else self.pcs_derate_w
        max_chg = sum(min(m.charge_w, cap) for m in self._units_on())   # aPower 2: 8 kW of 10
        if dt > 0:
            hours = dt / 3600
            bm = self.battery_model
            max_dis = min(max_dis, max(0.0, (self.soc - floor) / 100 * self.capacity_wh)
                          * bm["discharge_efficiency"] / hours)
            max_chg = min(max_chg, max(0.0, (ceiling - self.soc) / 100 * self.capacity_wh)
                          / hours / min(bm["charge_efficiency"], bm["taper_efficiency"]))
        else:
            if self.soc <= floor:
                max_dis = 0.0
            if self.soc >= ceiling:
                max_chg = 0.0
        fd, fc = self.battery_temperature_factors()
        return max_dis * fd, max_chg * fc

    # -- battery temperature (#111) --------------------------------------------------------------
    def battery_temp_c(self) -> float:
        """The battery's temperature, taken as the cabinet's now."""
        if self.cabinet_state_c is not None:
            return self.cabinet_state_c
        return self._cabinet_c(self._t, self.ambient_c(self._t), self._out_batt)

    def battery_temperature_factors(self) -> tuple[float, float]:
        """(discharge, charge) power factors from the battery temperature; (1, 1) when off."""
        if self.batt_temp is None:
            return 1.0, 1.0
        return thermal.battery_factors(self.battery_temp_c(), self.batt_temp)

    def _over_temp(self) -> None:
        """Raise OVER_TEMP at over_temp_c and clear it at over_temp_clear_c, when the model raised
        it; one set by hand is left alone."""
        p = self.batt_temp
        if p is None:
            return
        t = self.battery_temp_c()
        if t >= p["over_temp_c"] and "OVER_TEMP" not in self.forced_alarms:
            self.forced_alarms["OVER_TEMP"] = False
            self.over_temp_auto = True
        elif self.over_temp_auto and t <= p["over_temp_clear_c"]:
            self.forced_alarms.pop("OVER_TEMP", None)
            self.over_temp_auto = False

    # -- alarms ------------------------------------------------------------------
    def _alarm_bits(self, islanded: bool) -> int:
        bits = 0
        for name in self.forced_alarms:
            bits |= 1 << ALARMS[name]
        if islanded and self.trip_reason != "requested":
            bits |= 1 << ALARMS["GRID_DISCONNECT"]
        if any(self.utility.available.values()):
            for st in self.grid.trips:
                if self._stage_active(st.kind, st.threshold):
                    bits |= 1 << ALARMS[{"v_lo": "AC_UNDER_VOLT", "v_hi": "AC_OVER_VOLT",
                                         "hz_lo": "UNDER_FREQUENCY",
                                         "hz_hi": "OVER_FREQUENCY"}[st.kind]]
        return bits

    def inverter_faulted(self) -> bool:
        return any(name in TRIPPING_ALARMS for name in self.forced_alarms)

    def ambient_c(self, ts: float) -> float:
        if self.ambient_override_c is not None:
            return self.ambient_override_c
        if self.replay is not None:
            v = self.replay.ambient_c(ts)
            if v is not None:
                return v
        measured = self.weather.ambient_c(ts) if self.weather is not None else None
        if measured is not None:
            return measured
        hour = self.local_hour(ts)
        sun = max(0.0, math.sin((hour - 6.0) * math.pi / 14.0)) if 6.0 <= hour <= 20.0 else 0.0
        return 18.0 + (self.sky_seed % 8) + 4.0 * sun

    def _load_breakdown(self, ts: float, solar_avail: float, islanded: bool,
                        ambient: float) -> tuple[dict[str, float], dict[str, Component | None]]:
        """Demand per component (W) and the component objects (None for the legacy curve).
        Switched-off smart circuits, and circuits below their islanded SoC cutoff, demand 0."""
        if self.load_override_w is not None:              # the house forced; heater/fan still draw
            out, comps = {"override": max(0.0, self.load_override_w)}, {"override": None}
            self._add_circuit_loads(out, comps, islanded)
            self._add_battery_aux(out, comps)
            return out, comps
        if self.replay is not None:
            v = self.replay.load_w(ts)
            if v is not None:
                return {"recorded": v}, {"recorded": None}
        if self.loads is None:
            out, comps = {"house": self.load_w(ts)}, {"house": None}
            self._add_circuit_loads(out, comps, islanded)
            self._add_battery_aux(out, comps)
            return out, comps
        ctx = Context(ts, self.local_datetime(ts), ambient, 0.0)
        out: dict[str, float] = {}
        comps: dict[str, Component | None] = {}

        def allowed(c: Component) -> bool:
            if c.circuit is None:
                return True
            if (self.v2l is not None and self.v2l.circuit == c.circuit
                    and self.v2l.available_w(islanded, self.generator.relay_closed) > 0):
                return False                                  # the port is a V2L source now (#287)
            circ = self.circuits[c.circuit]
            if not circ.on:
                return False
            return not (islanded and circ.soc_low_cutoff and self.soc < circ.soc_low_cutoff)

        for c in self.loads.components:
            if c.type != "ev":
                out[c.name] = c.demand(ctx, self.loads.seed) if allowed(c) else 0.0
                comps[c.name] = c
        ctx.surplus_w = solar_avail - sum(out.values())
        for c in self.loads.components:
            if c.type == "ev":
                out[c.name] = c.demand(ctx, self.loads.seed) if allowed(c) else 0.0
                comps[c.name] = c
        self._add_circuit_loads(out, comps, islanded)
        self._add_battery_aux(out, comps)
        return out, comps

    def _v2l_w(self, net_w: float, islanded: bool, max_charge_w: float = 0.0) -> float:
        """V2L's share (#287): the house's shortfall after solar and the generator (``net_w``,
        negative = surplus), off-grid, up to its limit; with ``charge_apower`` (#289) also the
        aPower's remaining charge headroom. Nothing while the generator runs on the same input."""
        if self.v2l is None:
            return 0.0
        cap = self.v2l.available_w(islanded, self.generator.relay_closed)
        want = max(0.0, net_w)
        if self.v2l.charge_apower:
            want += max(0.0, max_charge_w - max(0.0, -net_w))
        return min(cap, want)

    def _add_circuit_loads(self, out: dict, comps: dict, islanded: bool) -> None:
        """Watts set on a smart circuit (#279): they replace its appliances' demand, and obey the
        circuit's switch and islanded SoC cutoff like any load on it."""
        for n, w in self.circuit_load_w.items():
            for name, c in comps.items():
                if c is not None and c.circuit == n:
                    out[name] = 0.0
            circ = self.circuits[n]
            ok = circ.on and not (islanded and circ.soc_low_cutoff and self.soc < circ.soc_low_cutoff)
            out[f"circuit {n}"] = w if ok else 0.0
            comps[f"circuit {n}"] = _CircuitLoad(n)

    def _add_battery_aux(self, out: dict, comps: dict) -> None:
        """The battery heater and fan draw like house loads (#111)."""
        if self.batt_temp is None:
            return
        for name, w in thermal.aux_load_w(self.battery_temp_c(), self.batt_temp,
                                          self.apower_units_on()).items():
            out[name] = w
            comps[name] = None

    # -- integration ---------------------------------------------------------------
    def _instant(self, ts: float, dt: float = 0.0) -> Snapshot:
        hour = self.local_hour(ts)
        pv = self._pv_inputs(ts)
        if self.dc_pv is not None:
            pv["mppt"] = self._dc_pv_w(ts)           # aPower S DC PV (#180)
        solar_avail = sum(pv.values())
        islanded = not self.grid_relay_closed
        ambient = self.ambient_c(ts)
        demand, comps = self._load_breakdown(ts, solar_avail, islanded, ambient)
        load = sum(demand.values())
        circuits_shed = False
        faulted = self.inverter_faulted()
        g = self.grid
        clipped = shed = var = 0.0
        v2l_w = 0.0                                  # V2L supplies off-grid only (#287)
        throttle = 0
        ctl: dict = {}
        source = "none"
        enforced_limit = None
        der_on = True

        if not islanded:
            self.droop_hz = None
        if islanded:
            # The battery forms the grid: it must balance the house on its own.
            max_dis, max_chg = self._limits(self.config.offgrid_floor_soc, dt)
            if faulted:
                max_dis = max_chg = 0.0
            dc_cut, max_dis = self._dc_pv_caps(pv, load, max_dis, max_chg, True)
            solar_avail -= dc_cut
            # North America: with the battery full the aGate raises its frequency to 62.2 Hz and
            # AC PV stops entirely until SoC is below 97 % (FranklinWH PV Curtailment White
            # Paper). Elsewhere PV is only clipped to what the house and battery take.
            # aPower S DC PV is the aPower's own, not frequency-curtailed: it stays (#180).
            pv_in = pv.get("mppt", 0.0) if self.pv_cutoff else solar_avail
            gen_w = self.generator.output_w(load - pv_in, max_chg)
            v2l_w = self._v2l_w(load - pv_in - gen_w, islanded, max_chg)
            net = load - pv_in - gen_w - v2l_w
            on_circuits = [n for n, c in comps.items() if c is not None and c.circuit and demand[n] > 0]
            if net > max_dis and on_circuits:
                # Short of power off-grid: the aGate sheds smart circuits first.
                for n in on_circuits:
                    demand[n] = 0.0
                circuits_shed = True
                load = sum(demand.values())
                gen_w = self.generator.output_w(load - pv_in, max_chg)
                v2l_w = self._v2l_w(load - pv_in - gen_w, islanded, max_chg)
                net = load - pv_in - gen_w - v2l_w
            clipped = solar_avail - pv_in
            if net >= 0:
                batt = min(net, max_dis)
                shed = net - batt
            else:
                batt = -min(-net, max_chg)
                clipped += -net + batt                   # surplus the battery can't take
            solar = solar_avail - clipped
            served = load - shed
            grid = 0.0
            dark = served <= 0 and load > 0 and gen_w <= 0 and v2l_w <= 0
            if faulted and gen_w <= 0 and v2l_w <= 0 or dark:
                # Nothing forms the grid: the house is dark and PV inverters drop out.
                v_legs = {ph: 0.0 for ph in self.phases}
                hz = 0.0
                inv = INV_FAULT if faulted else INV_STANDBY
                solar, clipped, shed, served, batt = 0.0, solar_avail, load, 0.0, 0.0
                gen_w = v2l_w = 0.0
            else:
                v_legs = {ph: g.nominal_v_ln for ph in self.phases}
                hz = PV_CUTOFF_HZ if self.pv_cutoff else self._droop(clipped, solar_avail, dt)
                inv = INV_RUNNING
            if batt < -50:
                run = RUN_OFFGRID_CHARGING
            elif batt > 50:
                run = RUN_OFFGRID_DISCHARGING
            else:
                run = RUN_OFFGRID_STANDBY
            load = served
        else:
            gen_w = 0.0                             # never paralleled with the grid
            floor = self.active_reserve()           # under VPP control too
            ceiling = 100.0
            dispatching = not self.remote.enabled and self.dispatch.active()
            if dispatching:                         # stop on DispSoC, not past it
                d_soc = self.dispatch.soc10 / 10.0
                if self.dispatch.mode == 2:
                    floor = max(floor, d_soc)
                elif self.dispatch.mode == 1:
                    ceiling = min(ceiling, d_soc)
            max_dis, max_chg = self._limits(floor, dt, ceiling)
            if faulted or self.battery_held:
                max_dis = max_chg = 0.0
            dc_cut, max_dis = self._dc_pv_caps(pv, load, max_dis, max_chg, False)
            solar_avail -= dc_cut
            replayed = dispatch = None
            if self.replay is not None:
                replayed = self.replay.battery_w(ts)
                dispatch = self.replay.dispatch_w(ts)
            if self.remote.enabled:
                target = self._remote_target()   # M704 wins over 17000 (seen in October, #157)
            elif dispatching:
                target = self._dispatch_target()
            elif replayed is not None:
                target = replayed                     # recorded battery power (use: battery)
            elif dispatch is not None:
                target = dispatch                     # inferred dispatch command (use: dispatch)
            else:
                target = self._native_target(solar_avail, load, hour)
            # Grid support per the grid code: frequency-watt and volt-watt bound the
            # battery, PV follows its own over-frequency/volt-watt curtailment, then the
            # export limit trims battery discharge first and PV second.
            hi, lo = self._storage_window(ts)
            batt = max(lo, min(hi, target))
            batt = max(-max_chg, min(max_dis, batt))      # SoC limits win
            solar = solar_avail * self._generation_factor(ts)
            # CSIP-AUS controls from the utility server (or its default).
            ctl, source = self.csip.effective(ts)
            if ctl.get("opModConnect") is False or ctl.get("opModEnergize") is False:
                der_on = False
                batt, solar = 0.0, 0.0
            else:
                lim = ctl.get("opModGenLimW")
                if lim is not None and solar + max(0.0, batt) > lim:
                    excess = solar + max(0.0, batt) - lim
                    cut = min(excess, max(0.0, batt))
                    batt -= cut
                    solar -= min(excess - cut, solar)
                lim = ctl.get("opModLoadLimW")
                if lim is not None and -batt > lim:
                    batt = -lim
            grid = load - solar - batt
            lim = ctl.get("opModImpLimW")
            if lim is not None and grid > lim and batt < 0:
                batt = min(0.0, batt + (grid - lim))      # stop charging from the grid
                grid = load - solar - batt
            batt, grid = self._connection_rules(load, solar, batt, grid, max_dis, hi)
            enforced_limit = self._enforced_export_limit(ctl)
            need = max(0.0, -grid - enforced_limit) if enforced_limit is not None else 0.0
            if dt > 0:
                self._exp_need = need                 # the lagged curtailment chases this
            if need > 0:
                # A soft limit is met within export_settle_s, not instantly.
                excess = need if self.grid.response is None else min(need, self._exp_cut)
                cut = min(excess, max(0.0, batt))
                batt -= cut
                solar -= min(excess - cut, solar)
                grid = load - solar - batt
            clipped = solar_avail - solar
            if solar_avail > 0 and clipped > 1e-6:
                throttle = int(round(clipped / solar_avail * 100))
            responding = bool(throttle) or hi < self.rate_w or lo > -self.rate_w
            var = 0.0 if faulted else self._reactive_var()
            v_legs = {ph: self.utility.v_pu[ph] * g.nominal_v_ln for ph in self.phases}
            hz = self.utility.hz
            inv = INV_FAULT if faulted else (INV_THROTTLED if responding else INV_RUNNING)
            if batt < -50:
                run = RUN_CHARGING
            elif batt > 50:
                run = RUN_DISCHARGING
            else:
                run = RUN_STANDBY

        # Per-phase picture: house load and aGate output split across the legs. Islanded,
        # nothing flows to the grid on any leg, so each leg's output follows its load.
        gen = solar + batt
        total_demand = sum(demand.values())
        frac = (load / total_demand) if total_demand > 0 else 0.0     # served share
        served = {n: w * frac for n, w in demand.items()}
        leg_load = {ph: 0.0 for ph in self.phases}
        for n, w in served.items():
            c = comps.get(n)
            if c is not None and c.leg:
                leg_load[c.leg] += w
            else:
                for ph in self.phases:
                    leg_load[ph] += w * self.load_split[ph]
        phases = {}
        for ph in self.phases:
            pl = leg_load[ph]
            pg = pl if islanded else gen * self.gen_split[ph]
            phases[ph] = PhaseState(v_ln=v_legs[ph], grid_w=pl - pg, load_w=pl, gen_w=pg,
                                    var=var * self.gen_split[ph],
                                    import_wh=self.phase_import_wh[ph],
                                    export_wh=self.phase_export_wh[ph])

        declared = g.export_limit_w(len(self.phases))
        over = max(0.0, -grid - declared) if declared is not None else 0.0
        scale = (solar / solar_avail) if solar_avail > 0 else 0.0
        circuit_w = {n: 0.0 for n in self.circuits}
        for name, w in served.items():
            c = comps.get(name)
            if c is not None and c.circuit:
                circuit_w[c.circuit] += w
        return Snapshot(
            ts=ts, solar_w=solar, load_w=load, battery_w=batt, grid_w=grid,
            soc=self.soc, native_mode=self.native_mode, remote=self.remote.enabled,
            ambient_c=ambient, cabinet_c=self._cabinet_c(ts, ambient, batt),
            grid_import_wh=self.grid_import_wh, grid_export_wh=self.grid_export_wh,
            pv_wh=self.pv_wh, batt_discharge_wh=self.batt_discharge_wh,
            batt_charge_wh=self.batt_charge_wh,
            grid_connected=not islanded, offgrid_requested=self.offgrid_requested,
            trip_reason=self.trip_reason, trip_stage=self.trip_stage,
            v_ln=sum(v_legs.values()) / len(v_legs), hz=hz, phases=phases,
            solar_available_w=solar_avail + dc_cut, solar_clipped_w=clipped + dc_cut, load_shed_w=shed,
            pv_by_input={k: v * scale for k, v in pv.items()},
            inverter_state=inv, run_status=run,
            alarms=self._alarm_bits(islanded), dc_alarms=self.dc_alarms,
            throttle_pct=throttle, var=var,
            export_limit_w=enforced_limit, declared_export_limit_w=declared,
            export_over_limit_w=over, der_connected=der_on, csip_source=source,
            loads={n: round(w, 1) for n, w in served.items()}, circuit_w=circuit_w,
            circuits_shed=circuits_shed, generator_w=gen_w, v2l_w=v2l_w,
            gen_state=self.generator.state, gen_relay_closed=self.generator.relay_closed,
        )

    def battery_export(self) -> bool:
        """May the battery export? The PCS setting if given, else the model's factory setting:
        North American models ship in ESS Import-Only Mode, "factory preset" (FranklinWH PCS
        Technical Brief, 2024-04-07); AU/NZ models export (no such document; unchanged)."""
        u = self.utility_rules
        if u is not None and u.battery_export is not None:
            return bool(u.battery_export)
        return self.model.region != models.NA

    def import_cap_w(self) -> float | None:
        """Grid import the site holds itself to: the operator's limit and the main breaker."""
        caps = []
        u = self.utility_rules
        if u is not None and u.import_limit_w is not None:
            caps.append(float(u.import_limit_w))
        if self.service is not None:
            caps.append(self.service.rating_w(self.grid.nominal_v_ln, len(self.phases)))
        return min(caps) if caps else None

    def _connection_rules(self, load: float, solar: float, batt: float, grid: float,
                          max_dis: float, hi: float) -> tuple[float, float]:
        """No battery export, then the import cap: stop grid charging first, then discharge
        (within the battery's limits) to hold it. Returns (battery W, grid W)."""
        if not self.battery_export() and batt > 0 and grid < 0:
            batt -= min(batt, -grid)                     # the battery serves the home only
            grid = load - solar - batt
        u = self.utility_rules
        if u is not None and batt < 0 and grid > 0:      # charging partly from the grid
            from_grid = min(-batt, grid)
            allowed = 0.0 if not u.grid_charge else (
                from_grid if u.grid_charge_max_w is None else min(from_grid, float(u.grid_charge_max_w)))
            batt += from_grid - allowed                  # Grid charge / Max charge power (PCS)
            grid = load - solar - batt
        self.import_clipped_w = 0.0
        cap = self.import_cap_w()
        if cap is not None and grid > cap:
            excess = grid - cap
            if batt < 0:
                d = min(-batt, excess)
                batt += d
                excess -= d
            room = min(max_dis, hi) - batt
            if excess > 0 and room > 0:
                batt += min(room, excess)
            new_grid = load - solar - batt
            self.import_clipped_w = grid - new_grid
            grid = new_grid
        return batt, grid

    def _advance_breaker(self, dt: float, snap: "Snapshot") -> None:
        """Integrate the main breaker's inverse-time trip on grid import. Each pole trips on its
        own leg's import against main_breaker_a (#240): the most loaded leg leads."""
        if self.service is None or self.main_breaker_open or dt <= 0:
            return
        pole_w = self.service.rating_w(self.grid.nominal_v_ln, 1)
        legs = snap.phases.values() if snap.phases else ()
        worst = max((max(0.0, leg.grid_w) for leg in legs),
                    default=max(0.0, snap.grid_w) / max(1, len(self.phases)))
        t = trip_seconds(worst / pole_w) if pole_w > 0 else None
        if t is None:
            self.breaker_progress = max(0.0, self.breaker_progress - dt / 600.0)   # cools down
            return
        self.breaker_progress = 1.0 if t == 0 else min(1.0, self.breaker_progress + dt / t)
        if self.breaker_progress >= 1.0:
            self.main_breaker_open = True

    def reset_main_breaker(self) -> None:
        """Close the main breaker again; the relay recloses after the enter-service delay."""
        with self.lock:
            self.step()
            self.main_breaker_open = False
            self.breaker_progress = 0.0

    def set_pcs_derate(self, w: float | None) -> None:
        """PCS Permanent Derate at run time (#185); None = not derated."""
        if w is not None and float(w) <= 0:
            raise ValueError("pcs_derate_w: the derated power per aPower in W (> 0), or null")
        with self.lock:
            self.step()
            self.pcs_derate_w = None if w is None else float(w)
            self.rate_w = self._rate_on()

    def set_utility(self, d: dict | None) -> None:
        with self.lock:
            self.step()
            self.utility_rules = UtilityRules.from_dict(d)

    def pcs_export_limit(self) -> float | None:
        """The PCS export limit (PEL), W: the utility rules' limit; else, on North American
        models, the 120 % busbar rule's (service.busbar_a; #123, #180); None = none."""
        if self.utility_rules is not None:
            ul = self.utility_rules.export_limit(len(self.phases))
            if ul is not None:
                return ul
        if self.service is not None and self.model.region == models.NA:
            a = self.service.pel_a()
            if a is not None:
                return a * self.grid.nominal_v_ln * len(self.phases)
        return None

    def _enforced_export_limit(self, ctl: dict) -> float | None:
        limits = []
        declared = self.grid.export_limit_w(len(self.phases))
        if self.export_limit_enforced and declared is not None:
            limits.append(declared)
        pel = self.pcs_export_limit()                 # PCS settings: enforced
        if pel is not None:
            limits.append(pel)
        if ctl.get("opModExpLimW") is not None:
            limits.append(ctl["opModExpLimW"])
        return min(limits) if limits else None

    # -- cabinet temperature (#110) -------------------------------------------------------------
    def surroundings_c(self, ts: float, ambient: float | None = None) -> float | None:
        """The temperature around the cabinet for its placement; None without ``install``."""
        inst = self.install
        if inst is None:
            return None
        ambient = self.ambient_c(ts) if ambient is None else ambient
        lagged = self._ambient_lag or {"1h": ambient, "8h": ambient}
        elev = az = poa = None
        loc = self.location
        if loc.latitude is not None and loc.longitude is not None:
            zenith, az = sun_position(ts, loc.latitude, loc.longitude)
            elev = 90.0 - zenith
        if self.weather is not None:
            poa = self.weather.poa(ts)
        return thermal.surroundings_c(inst, ambient, lagged, thermal.sun_on_cabinet(inst, elev, az, poa))

    def _cabinet_c(self, ts: float, ambient: float, battery_w: float) -> float:
        if self.install is None:
            return ambient + 8.0 + abs(battery_w) / 1000.0
        if self.cabinet_state_c is not None:
            return self.cabinet_state_c
        return self.surroundings_c(ts, ambient) + self.install.self_heat_c_per_kw * abs(battery_w) / 1000.0

    def _advance_cabinet(self, ts: float, dt: float, snap: "Snapshot") -> None:
        amb = snap.ambient_c
        if self._ambient_lag is None:
            self._ambient_lag = {"1h": amb, "8h": amb}
        else:
            self._ambient_lag = {"1h": thermal.lag(self._ambient_lag["1h"], amb, dt, 1.0),
                                 "8h": thermal.lag(self._ambient_lag["8h"], amb, dt, 8.0)}
        target = (self.surroundings_c(ts, amb)
                  + self.install.self_heat_c_per_kw * abs(snap.battery_w) / 1000.0)
        now = self.cabinet_state_c if self.cabinet_state_c is not None else target
        self.cabinet_state_c = thermal.lag(now, target, dt, self.install.cabinet_lag_h)

    def _advance(self, dt: float, end: float | None = None) -> None:
        self._protect(self._t)
        ts = self._t + dt if end is None else end
        self._update_responses(dt, ts)
        islanded = not self.grid_relay_closed
        self.generator.update(ts, dt, self.local_datetime(ts), islanded,
                              (ts - self._islanded_since) if islanded and self._islanded_since
                              is not None else 0.0, self.soc)
        if self.replay is not None:
            state = self.replay.state(self._t)        # recorded mode/reserves (use: mode)
            if state:
                self.native_mode = state["native_mode"]
                self.self_reserve = state.get("self_reserve", self.self_reserve)
                self.tou_reserve = state.get("tou_reserve", self.tou_reserve)
        snap = self._instant(ts, dt)
        if self.install is not None:
            self._advance_cabinet(ts, dt, snap)
        self._over_temp()
        self._advance_breaker(dt, snap)
        hours = dt / 3600
        bm = self.battery_model
        if snap.battery_w > 0:
            self.batt_discharge_wh += snap.battery_w * hours
            self.soc -= (snap.battery_w / bm["discharge_efficiency"] * hours
                         / self.capacity_wh * 100)
        elif snap.battery_w < 0:
            self.batt_charge_wh += -snap.battery_w * hours
            eff = bm["charge_efficiency"] if self.soc < bm["taper_above"] else bm["taper_efficiency"]
            self.soc += -snap.battery_w * eff * hours / self.capacity_wh * 100
            if self.soc >= bm["full_snap_soc"]:
                self.soc = 100.0                       # BMS declares full
        # Overhead (inverter, BMS) drawn from the cells while discharging. Charging or idle,
        # PV or grid covers it: the reference aGate holds 100 % for hours with DCW 0. It
        # never takes SoC below the active floor.
        drain = bm["standby_w"] * self.apower_units_on() * hours / self.capacity_wh * 100
        if drain and snap.battery_w > 0:
            floor = self.config.offgrid_floor_soc if not snap.grid_connected else self.active_reserve()
            self.soc = max(min(self.soc, floor), self.soc - drain)
        self._out_batt = snap.battery_w
        self._out_gen = (snap.solar_w / snap.solar_available_w
                         if snap.solar_available_w > 1.0 else 1.0)
        lim = snap.export_limit_w
        if lim is not None and -snap.grid_w > lim + 50.0:
            if self.export_breach_since is None:
                self.export_breach_since = ts
        else:
            self.export_breach_since = None
        # Following a recorded dispatch: the real BMS recalibrates to 100 % at the top of
        # charge (seen as a jump from ~96 %), so re-anchor when the recording reports full.
        if self.replay is not None and "battery" in self.replay.cfg.use and self.soc >= 90.0:
            rec = self.replay.sample(ts)
            if rec and rec.get("soc") is not None and rec["soc"] >= 99.5:
                self.soc = 100.0
        self.soc = max(0.0, min(100.0, self.soc))
        self._pv_relay_rules(snap, ts)              # against the cut-off this step ran with
        if snap.grid_connected or self.model.region != models.NA:
            self.pv_cutoff = False
        elif self.soc >= 99.95:
            self.pv_cutoff = True
        elif self.soc < PV_RESUME_SOC:
            self.pv_cutoff = False
        # Per-leg metering: totals are the sums of each leg's import and export.
        for ph, st in snap.phases.items():
            if st.grid_w > 0:
                self.phase_import_wh[ph] += st.grid_w * hours
                self.grid_import_wh += st.grid_w * hours
            else:
                self.phase_export_wh[ph] += -st.grid_w * hours
                self.grid_export_wh += -st.grid_w * hours
        self.pv_wh += snap.solar_w * hours
        self.gen_wh += snap.generator_w * hours
        self.generator.burn(snap.generator_w, dt)
        if self.v2l is not None:
            self.v2l.commit(snap.v2l_w, dt)
        self.load_wh += snap.load_w * hours
        for n, w in snap.circuit_w.items():
            self.circuits[n].energy_wh += w * hours
        if self.loads is not None:
            ctx = Context(ts, self.local_datetime(ts), snap.ambient_c, 0.0)
            for c in self.loads.components:
                c.commit(ctx, snap.loads.get(c.name, 0.0), dt)
        self._record_history(ts - dt / 2, dt, snap)
        if snap.export_over_limit_w > 0.5:
            self.export_breach_s += dt
            self.export_breach_wh += snap.export_over_limit_w * hours
        self._record_voltage(dt)
        self._t = ts
        self._expire_reversion(ts)
        self._expire_dispatch(ts)

    def _expire_reversion(self, ts: float) -> None:
        r = self.remote
        if r.revert_deadline is not None and ts >= r.revert_deadline:
            r.revert_deadline = None
            if r.revert_effective:
                r.enabled = False

    def _expire_dispatch(self, ts: float) -> None:
        # Measured (V12R02B60D00, one site, #157): on expiry DispEna goes 1 -> 0 and the dispatch
        # stops; DispMod/DispW/DispTmOut/DispSoC keep their values (DispTmOut doesn't count down).
        d = self.dispatch
        if d.deadline is not None and ts >= d.deadline:
            d.deadline = None
            d.enabled = False

    def step(self) -> Snapshot:
        """Advance to the clock's now and return the current state."""
        with self.lock:
            now = self.clock.now()
            self._age(now)
            while now - self._t > 1e-9:
                self.csip.tick(self._t)
                self._protect(self._t)
                limit = (FINE_STEP_S if self._timers_running()
                         else RESP_STEP_S if self._responses_settling() else MAX_STEP_S)
                remaining = now - self._t
                if remaining <= limit:
                    self._advance(remaining, end=now)     # land exactly on `now`
                else:
                    self._advance(limit)
            self.csip.tick(self._t)
            self._protect(self._t)
            self._last = self._instant(self._t)
            if self.events is not None:
                self.events.watch(self, self._last)
            return self._last

    # -- control entry points (protocol frontends and the control API) ------------
    def set_native_mode(self, mode: int) -> None:
        if int(mode) not in MODE_NAMES:
            raise ValueError(f"mode must be one of {sorted(MODE_NAMES)}")
        with self.lock:
            self.step()
            self.native_mode = int(mode)

    def set_reserves(self, self_reserve: int | None = None, tou_reserve: int | None = None) -> None:
        with self.lock:
            self.step()
            if self_reserve is not None:
                self.self_reserve = int(self_reserve)
            if tou_reserve is not None:
                self.tou_reserve = int(tou_reserve)

    def update_remote(self, **changes) -> None:
        """Apply M704 changes; (re)arms the reversion countdown on enable."""
        with self.lock:
            self.step()
            r = self.remote
            was_enabled = r.enabled
            for k, v in changes.items():
                setattr(r, k, v)
            if r.revert_inverted:                      # V12: the countdown starts on the write
                if "revert_s" in changes:
                    r.revert_deadline = (self._t + r.revert_s) if r.revert_s > 0 else None
                return
            if r.enabled and (not was_enabled or "revert_s" in changes):
                r.revert_deadline = (self._t + r.revert_s) if (r.revert_enabled and r.revert_s > 0) else None
            if not r.enabled:
                r.revert_deadline = None

    def update_dispatch(self, **changes) -> None:
        """Apply 17022-17027 changes; enabling (or a new timeout while enabled) starts the
        DispTmOut countdown."""
        with self.lock:
            self.step()
            d = self.dispatch
            was_enabled = d.enabled
            for k, v in changes.items():
                setattr(d, k, v)
            if d.enabled and (not was_enabled or "timeout_s" in changes):
                d.deadline = None if d.timeout_s == 0xFFFFFFFF else self._t + d.timeout_s
            if not d.enabled:
                d.deadline = None

    def set_grid(self, *, available: bool | None = None, v_pu: float | None = None,
                 voltage: float | None = None, hz: float | None = None,
                 hz_offset: float | None = None, phase: str | None = None) -> None:
        """Change what the utility supplies, on one leg (``phase``) or all of them.

        ``voltage`` is volts line-to-neutral, ``v_pu`` per unit of the grid code's
        nominal; ``hz`` is absolute, ``hz_offset`` relative to nominal. Frequency is
        common to all legs.
        """
        with self.lock:
            self.step()
            u = self.utility
            if phase is not None and phase not in self.phases:
                raise ValueError(f"phase {phase!r} is not connected; legs are {self.phases}")
            legs = [phase] if phase else list(self.phases)
            for ph in legs:
                if available is not None:
                    u.available[ph] = bool(available)
                if v_pu is not None:
                    u.v_pu[ph] = float(v_pu)
                if voltage is not None:
                    u.v_pu[ph] = float(voltage) / self.grid.nominal_v_ln
            if hz is not None:
                u.hz = float(hz)
            if hz_offset is not None:
                u.hz = self.grid.nominal_hz + float(hz_offset)
            self.step()

    def restore_grid(self) -> None:
        """Healthy utility again; the relay recloses after the enter-service delay."""
        with self.lock:
            self.step()
            self.utility = self._healthy_utility()
            self.step()

    def request_offgrid(self, on: bool) -> None:
        """User-initiated islanding (Direct Connect 1723 offgridSet)."""
        with self.lock:
            self.step()
            self.offgrid_requested = bool(on)
            if not on and self.trip_reason == "requested":
                self.trip_reason = None
                self.grid_relay_closed = self._in_es_window()
                if self.grid_relay_closed:
                    self.relay_events.append({"ts": self._t, "event": "close",
                                              "reason": "requested", "stage": None,
                                              "normal_for": None})
            self.step()

    def set_pv_relay(self, name: str, closed: bool) -> None:
        if name not in PV_INPUTS:
            raise ValueError(f"unknown PV input {name!r}; choose from {PV_INPUTS}")
        with self.lock:
            self.step()
            self.pv_relays[name] = bool(closed)

    def force_alarm(self, name: str, *, latched: bool = True) -> None:
        """Raise a 701.Alrm bit. Latched alarms clear on AlarmReset (715); others
        persist until :meth:`clear_alarm`. Tripping alarms stop the inverter."""
        if name not in ALARMS:
            raise ValueError(f"unknown alarm {name!r}; choose from {sorted(ALARMS)}")
        with self.lock:
            self.step()
            self.forced_alarms[name] = latched

    def clear_alarm(self, name: str | None = None) -> None:
        with self.lock:
            self.step()
            if name is None:
                self.forced_alarms.clear()
                self.dc_alarms = 0
            else:
                self.forced_alarms.pop(name, None)

    def reset_alarms(self) -> None:
        """What a 715.AlarmReset write does: clear latched alarms."""
        with self.lock:
            self.step()
            self.forced_alarms = {n: l for n, l in self.forced_alarms.items() if not l}
            self.dc_alarms = 0

    # -- export limit & CSIP-AUS (the control API plays the utility server) -----------
    def set_export_limit_enforced(self, on: bool) -> None:
        with self.lock:
            self.step()
            self.export_limit_enforced = bool(on)

    def configure_csip(self, *, enabled: bool | None = None, uri: str | None = None,
                       pin: str | None = None) -> None:
        """What a Direct Connect 1205 der_comms write does to the 2030.5 client."""
        with self.lock:
            self.step()
            self.csip.configure(self._t, enabled=enabled, uri=uri, pin=pin, serial=self.serial)

    def set_csip_server(self, up: bool) -> None:
        with self.lock:
            self.step()
            self.csip.set_server(self._t, up)

    def post_csip_control(self, controls: dict, duration_s: float | None = None) -> str:
        """The utility posts a DERControl event; returns its mRID."""
        with self.lock:
            self.step()
            return self.csip.post(self._t, controls, duration_s).mrid

    def set_csip_default(self, controls: dict) -> None:
        from .csip import validate
        with self.lock:
            self.step()
            self.csip.default = validate(controls)

    def clear_csip_events(self) -> None:
        with self.lock:
            self.step()
            self.csip.events.clear()

    # -- loads & smart circuits --------------------------------------------------------
    def apower_units_on(self) -> int:
        return max(1, self.config.apower_units) - len(self.apower_off)

    def set_apower(self, n: int, on: bool) -> None:
        """Switch aPower ``n`` on or off as its physical switch does (System User Manual: one per
        unit). Off: it adds no charge or discharge power. What Direct Connect or Modbus report
        for an off unit isn't measured, so their device lists don't change."""
        units = max(1, self.config.apower_units)
        if not 1 <= n <= units:
            raise ValueError(f"aPower {n}: this site has aPower 1–{units}")
        with self.lock:
            self.step()
            (self.apower_off.discard if on else self.apower_off.add)(n)
            self.rate_w = self._rate_on()

    def set_circuit(self, n: int, on: bool | None = None, w: float | None | str = "keep") -> None:
        """Switch a circuit and/or set its load: ``w`` watts (#279), None = back to its appliances."""
        with self.lock:
            self.step()
            if n not in self.circuits:
                raise ValueError(f"{self.model.agate.name} has smart circuits {self.circuit_range}")
            if on is not None:
                self.circuits[n].on = bool(on)
            if w is None:
                self.circuit_load_w.pop(n, None)
            elif w != "keep":
                if float(w) < 0:
                    raise ValueError("circuit: w is 0 or more watts (null or auto hands it back)")
                self.circuit_load_w[n] = float(w)

    def force_appliance(self, name: str, state: bool | None) -> None:
        """True = run now, False = off, None = back to its own schedule."""
        if self.loads is None:
            raise ValueError("this gateway has no appliances: add `loads:` to its fleet entry "
                             "(e.g. `loads: sydney-family`) and restart")
        with self.lock:
            self.step()
            try:
                self.loads.by_name(name).forced = state
            except KeyError:
                raise ValueError(f"no appliance {name!r}; this gateway has "
                                 f"{[c.name for c in self.loads.components]}") from None
