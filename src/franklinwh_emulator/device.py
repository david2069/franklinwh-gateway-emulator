"""The aGate's Modbus register space, bound to a :class:`~franklinwh_emulator.site.Site`.

Three regions are served (PDU addresses):

* the SunSpec chain at 0..1127 (plus any profile ``base_aliases``),
* FranklinWH extension registers 15000–15516 (15500–15513 documented, 15000–15043
  undocumented diagnostics, 15514–15516 present on the reference aGate and read 0), and
* the undocumented 16000–16499 block (16000 = high-resolution home load), and
* on V12 profiles, the undocumented 17000–17099 block with the 17022–17027 battery dispatch
  (franklinwh-modbus #157, ``registers/franklinwh_17000.json``; one site, V12R02B60D00).

Anything else raises ILLEGAL DATA ADDRESS, as 40000+ does on a real aGate. Writes
are decoded to SunSpec points and given the profile's semantics: some drive the
site (M704 VPP control), some are accepted and silently discarded (including 15507–15509,
as on the aGate), the rest are stored as written.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass

from .profiles import Profile
from .site import INV_FAULT, MODE_BACKUP, MODE_TOU, Site, Snapshot
from .sunspec import SunSpecImage, _walk, load_baseline

AU_A_CODES = ("as4777-au-a", "ausgrid")

ILLEGAL_FUNCTION = 1
ILLEGAL_ADDRESS = 2
ILLEGAL_VALUE = 3

EXT_START, EXT_END = 15000, 15517          # exclusive end; 15514-15516 read 0 (#3)
# Reads may go further: Profile.ext_read_end (V12: to 15599, all 0, #160). Writes stop at EXT_END.
HIRES_START, HIRES_END = 16000, 16500
B17_START, B17_END = 17000, 17100
B17_CONTROL = range(17022, 17028)       # DispEna, DispMod, DispW, DispTmOut (2), DispSoC

# 17000-17099 values that don't move on the reference aGate (franklinwh-modbus
# registers/franklinwh_17000.json, 2026-11-17/18); ratings and live points are set in refresh.
_B17_STATIC = {
    17016: 1000, 17017: 0xFFFF, 17018: 0xFFFF,          # GUESS: a limit / no-timeout shape
    17029: 0xFFFF, 17030: 0xFFFF,                       # GUESS: no timeout
    17033: 2200, 17034: -3000 & 0xFFFF, 17035: 90, 17036: 80,   # UNKNOWN: fixed settings
}

# 15000–15043 as dumped from a live aGate (FRANKLINWH_EXTENSIONS_MANIFEST.md); live
# mirrors are overwritten on every refresh.
_DIAG_STATIC = {
    15007: 257, 15011: 583, 15012: 0xFFFF, 15013: 0xEC7A, 15015: 61, 15016: 2,
    15018: 0xFFFF, 15019: 0xFFFF, 15021: 1, 15022: 5581, 15024: 0xC331, 15026: 1,
    15029: 70, 15030: 30761, 15033: 22, 15034: 22637, 15035: 268, 15040: 0xFFF7,
    15043: 1,
}

_M702_SETTINGS = {"WMax", "WMaxOvrExt", "WOvrExtPF", "WMaxUndExt", "WUndExtPF", "VAMax",
                  "VarMaxInj", "VarMaxAbs", "WChaRteMax", "WDisChaRteMax", "VAChaRteMax",
                  "VADisChaRteMax", "VNom", "VMax", "VMin", "AMax", "PFOvrExt", "PFUndExt",
                  "IntIslandCat"}


def _q(value: float, step: int) -> int:
    return int(round(value / step) * step) if step > 1 else int(round(value))


def _u16(v: int) -> int:
    return int(v) & 0xFFFF


@dataclass
class WriteResult:
    exception: int | None = None


class AGateDevice:
    def __init__(self, site: Site, profile: Profile, *, serial: str):
        self.site = site
        self.profile = profile
        self.serial = serial
        self.image = SunSpecImage(load_baseline(profile.baseline))
        self.ext = [0] * (max(EXT_END, profile.ext_read_end) - EXT_START)
        self.hires = [0] * (HIRES_END - HIRES_START)
        self.b17 = [0] * (B17_END - B17_START)
        for a, v in _B17_STATIC.items():
            self.b17[a - B17_START] = v
        for a, v in {**_DIAG_STATIC, **dict(profile.ext_static)}.items():
            self.ext[a - EXT_START] = v
        self.lock = threading.RLock()
        self.write_log: list[tuple[int, list[int], str]] = []   # (addr, values, outcome)
        # Test rules: SunSpec writes refused with an exception, see :meth:`reject_writes`.
        self.write_rejects: list[dict] = []
        img = self.image
        img.set(1, "SN", serial)
        img.set(1, "Vr", profile.firmware)
        img.set(1, "Md", profile.model_name)
        if profile.manufacturer is not None:
            img.set(1, "Mn", profile.manufacturer)
        # Says it's an emulator (#106): Opt is free text ("Option Name" on the real aGate).
        from . import __version__
        img.set(1, "Opt", f"Emulator {__version__}"[:16])
        img.set(701, "ACType", site.config.ac_type)
        if profile.m702_wmaxrtg is not None:
            img.set(702, "WMaxRtg", profile.m702_wmaxrtg)
        img.set(713, "WHRtg", min(0xFFFF, int(site.rated_capacity_wh)))
        # 703 enter-service settings from the grid code. The AU firmware reports volts
        # (V_SF -1) in ESVHi/ESVLo despite the SunSpec %VRef unit; keep that convention.
        code = site.grid
        es_lo, es_hi = code.es_volts()
        img.set(703, "ESVHi", int(round(es_hi * 10)))
        img.set(703, "ESVLo", int(round(es_lo * 10)))
        img.set(703, "ESHzHi", int(round(code.es_hz[1] * 100)))
        img.set(703, "ESHzLo", int(round(code.es_hz[0] * 100)))
        img.set(703, "ESDlyTms", int(code.es_delay_s))
        img.set(703, "ESRmpTms", int(code.es_ramp_s))
        # 704–712 curve groups are the reference aGate's (Australia A, scanned 2026-10-07).
        # For other grid codes there is no real scan to copy, so they read unimplemented
        # rather than invented.
        if code.name not in AU_A_CODES:
            for mid in (705, 706, 707, 708, 709, 710, 711, 712):
                for path, point in _walk(img.models[mid]):
                    if "[" in path and not path.endswith(("ActPt", "ReadOnly")):
                        point.value = None

    # -- addressing -------------------------------------------------------------
    def _sunspec_offset(self, address: int, count: int) -> int | None:
        """Map an address in the chain (base 0 or an alias) to base 0, else None."""
        for base in (0, *self.profile.base_aliases):
            a = address - base
            if 0 <= a and a + count <= self.image.end:
                return a
        return None

    def echo_address(self, address: int, count: int) -> int:
        """The address a successful write's reply carries: the request's, or base 0 when the
        profile answers alias-base writes that way (``write_echo_base0``)."""
        if self.profile.write_echo_base0:
            a = self._sunspec_offset(address, count)
            if a is not None:
                return a
        return address

    # -- reads ------------------------------------------------------------------
    def read(self, address: int, count: int) -> list[int] | int:
        with self.lock:
            snap = self.site.step()
            self.refresh(snap)
            a = self._sunspec_offset(address, count)
            if a is not None:
                return self.image.read(a, count)
            if EXT_START <= address and address + count <= self.profile.ext_read_end:
                return self.ext[address - EXT_START:address - EXT_START + count]
            if HIRES_START <= address and address + count <= HIRES_END:
                return self.hires[address - HIRES_START:address - HIRES_START + count]
            if self.profile.block_17000 and B17_START <= address and address + count <= B17_END:
                return self.b17[address - B17_START:address - B17_START + count]
            return ILLEGAL_ADDRESS

    def refresh(self, s: Snapshot) -> None:
        """Copy live site state into the register image."""
        p, img, site = self.profile, self.image, self.site
        legs = site.phases
        grid = int(round(s.grid_w))
        unused = None if p.unused_phase_registers == "unimplemented" else 0
        v = {ph: st.v_ln for ph, st in s.phases.items()}
        v_ln10 = int(round(s.v_ln * 10))

        # Grid / inverter state. DERMode: bit 0 following, bit 1 forming, bit 2 PV clipped.
        img.set(701, "St", 0 if s.inverter_state in (6, 7) else 1)
        img.set(701, "InvSt", s.inverter_state)
        img.set(701, "ConnSt", 1 if s.grid_connected else 0)
        img.set(701, "Alrm", s.alarms)
        der_mode = 1 if s.grid_connected else 2
        if s.solar_clipped_w > 1:
            der_mode |= 4
        img.set(701, "DERMode", der_mode)
        # The reference aGate leaves ThrotPct unimplemented (scan 2026-10-07).
        img.set(701, "ThrotPct", None if p.throtpct_unimplemented else s.throttle_pct)
        img.set(714, "PrtAlrms", s.dc_alarms)

        # Per-leg points; legs not wired read 0 (as on the single-phase scan) or
        # unimplemented, per profile.
        total_a10 = 0
        for ph in ("L1", "L2", "L3"):
            st = s.phases.get(ph)
            if st is None:
                for name in ("W", "VA", "Var", "PF", "A", "V", "TotWhInj", "TotWhAbs"):
                    img.set(701, f"{name}{ph}", unused)
                continue
            w, q = int(round(st.grid_w)), int(round(st.var))
            va = math.hypot(w, q)
            a10 = int(round(va / st.v_ln * 10)) if st.v_ln > 1 else 0
            total_a10 += a10
            img.set(701, f"W{ph}", w)
            img.set(701, f"VA{ph}", int(round(va)))
            img.set(701, f"Var{ph}", q)
            img.set(701, f"PF{ph}", int(round(w / va * 1000)) if va else 0)
            img.set(701, f"A{ph}", a10)
            img.set(701, f"V{ph}", int(round(st.v_ln * 10)))
            img.set(701, f"TotWhInj{ph}", int(st.export_wh))
            img.set(701, f"TotWhAbs{ph}", int(st.import_wh))
        pairs = [("L1", "L2"), ("L2", "L3"), ("L3", "L1")]
        ll = {f"V{a}{b}": int(round(site.v_ll(a, b, v) * 10))
              for a, b in pairs if a in s.phases and b in s.phases}
        if len(legs) == 1:
            # The single-phase aGate reports its L-N voltage as VL1L2 and LLV.
            ll = {"VL1L2": v_ln10}
        for name in ("VL1L2", "VL2L3", "VL3L1"):
            img.set(701, name, ll.get(name, unused))
        q = int(round(s.var))
        va = math.hypot(grid, q)
        img.set(701, "W", grid)
        img.set(701, "VA", int(round(va)))
        img.set(701, "Var", q)
        img.set(701, "PF", int(round(grid / va * 1000)) if va else 0)
        img.set(701, "A", total_a10)
        img.set(701, "LLV", int(round(sum(ll.values()) / len(ll))))
        img.set(701, "LNV", v_ln10)
        img.set(701, "Hz", int(round(s.hz * 1000)))
        img.set(701, "TotWhInj", int(s.grid_export_wh))
        img.set(701, "TotWhAbs", int(s.grid_import_wh))
        img.set(701, "TmpAmb", int(round(s.ambient_c * 10)))
        img.set(701, "TmpCab", int(round(s.cabinet_c * 10)))

        r = site.remote
        img.set(704, "WSetEna", int(r.enabled))
        img.set(704, "WSetMod", r.mode)
        img.set(704, "WSet", r.watts if p.wset_positive_charge else -r.watts)
        pct = r.pct_hw if p.wsetpct_positive_discharge else -r.pct_hw
        img.set(704, "WSetPct", int(round(pct * 10)))
        img.set(704, "WSetRvrt", r.revert_watts if p.wset_positive_charge else -r.revert_watts)
        rpct = r.revert_pct_hw if p.wsetpct_positive_discharge else -r.revert_pct_hw
        img.set(704, "WSetPctRvrt", int(round(rpct * 10)))
        img.set(704, "WSetEnaRvrt", int(r.revert_enabled))
        img.set(704, "WSetRvrtTms", r.revert_s)
        img.set(704, "WSetRvrtRem", r.remaining(s.ts))

        # Real exports: 99 % of 30 days of 10 s samples sit on whole percent and 100 W steps.
        soc10 = int(round(s.soc)) * 10 if p.soc_whole_percent else int(round(s.soc * 10))
        img.set(713, "SoC", soc10)
        img.set(713, "WHAvail", min(0xFFFF, int(s.soc / 100 * site.rated_capacity_wh)))
        img.set(713, "SoH", int(round(site.soh * 10)))     # from age and throughput (#115)
        if not p.m713_sta_zero:
            # 713.Sta enum is not modelled by FranklinWH; report 1 (OK) when spec.
            img.set(713, "Sta", 1)

        batt = _q(s.battery_w, p.quantize_w)
        img.set(714, "DCW", batt)
        if not p.m714_port_zero:
            img.set(714, "Prt[0].DCW", batt)
        img.set(714, "DCWhInj", int(s.batt_discharge_wh))
        img.set(714, "DCWhAbs", int(s.batt_charge_wh))
        if not p.m714_port_zero:
            img.set(714, "Prt[0].DCWhInj", int(s.batt_discharge_wh))
            img.set(714, "Prt[0].DCWhAbs", int(s.batt_charge_wh))
        if not p.m714_dca_zero:
            img.set(714, "DCA", int(round(batt / 400)))
            img.set(714, "Prt[0].DCV", 400)

        if p.locremctl_fixed_local:
            img.set(715, "LocRemCtl", 1)
        else:
            img.set(715, "LocRemCtl", 0 if r.enabled else 1)

        solar_q = _q(s.solar_w, p.quantize_w)
        img.set(502, "OutPw", solar_q)
        img.set(502, "OutWh", int(s.pv_wh) & 0xFFFFFFFF)

        e = self.ext
        pv_wh = int(s.pv_wh) & 0xFFFFFFFF
        tou = site.self_reserve if p.tou_reserve_mirrors_self else site.tou_reserve
        batt_w = int(round(s.battery_w)) & 0xFFFFFFFF
        for addr, val in {
            15502: solar_q,
            15503: _q(s.pv_by_input.get("proximal", 0), p.quantize_w),
            15504: _q(s.pv_by_input.get("remote1", 0), p.quantize_w),
            15505: _q(s.pv_by_input.get("remote2", 0), p.quantize_w),
            15506: _q(s.load_w, p.home_load_15506_step or p.quantize_w),
            15507: site.native_mode, 15508: site.self_reserve, 15509: tou,
            15510: pv_wh >> 16, 15511: pv_wh & 0xFFFF,
            15512: pv_wh >> 16, 15513: pv_wh & 0xFFFF,
            15017: int(round(s.ambient_c)), 15020: min(0xFFFF, int(site.rated_capacity_wh)),
            15025: v_ln10, 15036: img.get(713, "SoH") or 0,
            # Mapped from the 2026-10-07 reference scan (franklinwh-modbus#18): exact matches
            # within one scan, so live here rather than static.
            15011: int(round(s.load_w)),                  # candidate: = 16000 home load
            15024: int(round(s.hz * 1000)),               # grid frequency, mHz
            15029: (int(s.grid_export_wh) >> 16) & 0xFFFF, 15030: int(s.grid_export_wh) & 0xFFFF,
            15033: (int(s.grid_import_wh) >> 16) & 0xFFFF, 15034: int(s.grid_import_wh) & 0xFFFF,
            # Solar-side power at ~1 W: closes 15040 + 701.W + 15013 - 16000 on the reference
            # aGate (RMS 5 W, 2026-10-14, charging; #2). Not 701.PF. AC vs DC side unknown.
            15040: int(round(s.solar_w)),
            # Live on the reference aGate (#4; 2026-10-12 cross-check and 2026-10-14 run):
            15003: solar_q,                                         # = 15502 = 502.OutPw
            15012: (batt_w >> 16) & 0xFFFF, 15013: batt_w & 0xFFFF,  # battery W, + discharge
            15022: max(-32768, min(32767, int(round(s.grid_w)))),   # grid W, + import
            15035: int(round(s.soc * 10)),                          # SoC x 10
        }.items():
            e[addr - EXT_START] = _u16(val)
        if p.islanded_15016 is not None:
            e[15016 - EXT_START] = p.islanded_15016 if not s.grid_connected else _DIAG_STATIC[15016]
        self.hires[0] = _u16(int(round(s.load_w)))
        if p.reserve_16001 == "active":
            r16001 = {MODE_BACKUP: 100, MODE_TOU: site.tou_reserve}.get(site.native_mode,
                                                                       site.self_reserve)
        else:
            r16001 = site.self_reserve
        self.hires[1] = _u16(r16001)
        if p.block_17000:
            self._refresh_17000(s, solar_q, v_ln10, ll.get("VL1L2", v_ln10), r16001)
        # 16002: the reference read 20 with both reserves at 5 % and TOU at 15 %; 20 is
        # 1406 BBBackupSoc (candidate, franklinwh-modbus#18), not the TOU reserve.
        self.hires[2] = _u16(20)

    def _refresh_17000(self, s: Snapshot, solar_q: int, v_ln10: int, apower_v10: int,
                       reserve: float) -> None:
        """17000-17099 from the site, per franklinwh-modbus registers/franklinwh_17000.json
        (one site, one aPower). Its status for each point is in the comments."""
        from .dc_payloads import _cell_mv
        site, img, d = self.site, self.image, self.site.dispatch
        batt = int(round(s.battery_w))
        rating = int(round(site.apower_w))
        units = max(1, site.config.apower_units)
        moving = abs(batt) > 50
        status = (3 if s.inverter_state == INV_FAULT else 1 if batt < -50   # 3 = error: plausible
                  else 2 if batt > 50 else 0)
        for addr, val in {
            17000: rating,                                 # CONSISTENT: = M702 WMaxRtg
            17001: units, 17028: units,                    # GUESS: aPower count (1 seen)
            17002: batt, 17010: batt,                      # CONFIRMED: = M714 DCW, + discharge
            17003: solar_q,                                # CONFIRMED: = 15502 PV W
            17005: apower_v10, 17011: apower_v10,          # CONSISTENT: aPower AC V
            17008: int(round(s.hz * 100)),                 # CONSISTENT: Hz at the aPower
            17009: 3 if moving else 7,                     # GUESS: 3 running, 7 idle
            17012: int(round(_cell_mv(s.soc) * 16 / 100)),  # CONSISTENT: DC V (as DC 1404)
            17013: int(round(s.soc * 10)),                 # CONFIRMED: SoC, 0.1 %
            17014: status,                                 # CONFIRMED: 0/1/2 (3 error)
            **self._dispatch_regs(),
            17031: rating, 17032: rating,                  # GUESS: two limits
            17044: min(0xFFFF, int(site.rated_capacity_wh)),   # CONSISTENT: = M713 WHRtg
            17045: rating, 17046: rating, 17049: rating, 17050: rating,   # CONSISTENT
            17053: img.get(701, "W") or 0,                 # CONFIRMED: = M701 W
            17054: img.get(701, "Var") or 0, 17062: img.get(701, "Var") or 0,   # CONFIRMED
            17055: img.get(701, "VL1") or v_ln10,          # CONFIRMED: = M701 VL1
            17058: int(round(s.hz * 100)),                 # CONFIRMED: = M701 Hz, 0.01 Hz
            17059: img.get(701, "WL1") or 0,               # CONFIRMED: = M701 WL1
            17065: int(round(reserve * 10)),               # CONSISTENT: active reserve, 0.1 % (= 16001 x 10)
        }.items():
            self.b17[addr - B17_START] = _u16(val)
        # 17004 (UNKNOWN: always negative on the reference) isn't modelled; it reads 0.
        if d.active():
            self.ext[15016 - EXT_START] = 6                # 6 while the dispatch is on (#157)
        elif self.profile.islanded_15016 is None:
            self.ext[15016 - EXT_START] = dict(self.profile.ext_static).get(15016, _DIAG_STATIC[15016])

    # -- writes -----------------------------------------------------------------
    def write(self, address: int, values: list[int]) -> int | None:
        """Apply a write; return a Modbus exception code or None."""
        with self.lock:
            self.site.step()
            a = self._sunspec_offset(address, len(values))
            if a is not None:
                return self._write_sunspec(address, a, values)
            if EXT_START <= address and address + len(values) <= EXT_END:
                for i, v in enumerate(values):
                    self._write_ext(address + i, v)
                return None
            if HIRES_START <= address and address + len(values) <= HIRES_END:
                self.write_log.append((address, list(values), "discarded"))
                return None
            if self.profile.block_17000 and B17_START <= address and address + len(values) <= B17_END:
                self._write_17000(address, values)
                return None
            return ILLEGAL_ADDRESS

    def _write_ext(self, address: int, value: int) -> None:
        # Acknowledged and never applied, 15507–15509 included (franklinwh-modbus
        # firmware_quirks ext_15507_15509_writes). Mode and reserves change from the test side.
        self.write_log.append((address, [value], "discarded"))

    def _dispatch_regs(self) -> dict[int, int]:
        d = self.site.dispatch
        return {17022: int(d.enabled), 17023: d.mode, 17024: d.watts,
                17025: d.timeout_s >> 16, 17026: d.timeout_s & 0xFFFF, 17027: d.soc10}

    def _write_17000(self, address: int, values: list[int]) -> None:
        """17022-17027 are stored and drive the site's dispatch; the rest of the block is
        read-only and discarded, as other read-only writes on this firmware are (plausible)."""
        b, d = self.b17, self.site.dispatch
        for addr, val in self._dispatch_regs().items():   # the current state, then the write
            b[addr - B17_START] = val
        for i, v in enumerate(values):
            if address + i in B17_CONTROL:
                b[address + i - B17_START] = int(v) & 0xFFFF
        new = {"enabled": b[17022 - B17_START] == 1, "mode": b[17023 - B17_START],
               "watts": b[17024 - B17_START],
               "timeout_s": (b[17025 - B17_START] << 16) | b[17026 - B17_START],
               "soc10": b[17027 - B17_START]}
        changes = {k: v for k, v in new.items() if getattr(d, k) != v}
        if changes:
            self.site.update_dispatch(**changes)
        control = [a for a in range(address, address + len(values)) if a in B17_CONTROL]
        self.write_log.append((address, list(values), "applied" if len(control) == len(values)
                               else "discarded" if not control else "partly applied"))

    REJECT_KEYS = {"model", "point", "abs_gt", "gt", "lt", "code"}

    def reject_writes(self, model: int, point: str, *, abs_gt: int | None = None,
                      gt: int | None = None, lt: int | None = None, code: int = ILLEGAL_VALUE) -> None:
        """Refuse writes to ``model``.``point`` with exception ``code``: every write, or only
        raw values with ``|v| > abs_gt``, ``v > gt`` or ``v < lt``."""
        try:
            self.image.ref(int(model), point)
        except KeyError:
            raise ValueError(f"no point {model}.{point}") from None
        self.write_rejects.append({"model": int(model), "point": point, "abs_gt": abs_gt,
                                   "gt": gt, "lt": lt, "code": int(code)})

    def _rejected(self, mid: int, name: str, raw) -> int | None:
        p = self.profile
        if (mid, name) == (704, "WSetPct") and p.wsetpct_max_abs_raw is not None \
                and raw is not None and abs(raw) > p.wsetpct_max_abs_raw:
            return ILLEGAL_VALUE
        if p.refuse_charge and (mid, name) in ((704, "WSet"), (704, "WSetPct")) \
                and raw is not None and raw < 0:
            return ILLEGAL_VALUE
        for r in self.write_rejects:
            if (r["model"], r["point"]) != (mid, name):
                continue
            limits = [k for k in ("abs_gt", "gt", "lt") if r.get(k) is not None]
            if not limits or raw is not None and (
                    (r.get("abs_gt") is not None and abs(raw) > r["abs_gt"])
                    or (r.get("gt") is not None and raw > r["gt"])
                    or (r.get("lt") is not None and raw < r["lt"])):
                return r["code"]
        return None

    def _write_sunspec(self, address: int, offset: int, values: list[int]) -> int | None:
        p, site = self.profile, self.site
        if p.write_bases is not None and address - offset not in p.write_bases:
            return ILLEGAL_ADDRESS
        decoded = self.image.decode_write(offset, values)
        for ref, raw in decoded:
            exc = self._rejected(ref.model_id, ref.path, raw)
            if exc:
                return exc
        if p.readonly_write == "exception":
            for ref, _ in decoded:
                if ref.point.pdef.get("access", "R") != "RW":
                    return ILLEGAL_ADDRESS
        remote: dict = {}
        outcomes = []
        for ref, raw in decoded:
            mid, name = ref.model_id, ref.path
            access = ref.point.pdef.get("access", "R")
            outcome = "applied"
            if access != "RW":
                outcome = "discarded"
            elif mid == 704 and name == "WSetEna":
                remote["enabled"] = bool(raw)
            elif mid == 704 and name == "WSetMod":
                remote["mode"] = int(raw or 0)
            elif mid == 704 and name == "WSet":
                w = int(raw or 0)
                remote["watts"] = w if p.wset_positive_charge else -w
            elif mid == 704 and name == "WSetPct":
                pct = (raw or 0) / 10.0
                remote["pct_hw"] = pct if p.wsetpct_positive_discharge else -pct
            elif mid == 704 and name == "WSetRvrt":
                w = int(raw or 0)
                remote["revert_watts"] = w if p.wset_positive_charge else -w
            elif mid == 704 and name == "WSetPctRvrt":
                pct = (raw or 0) / 10.0
                remote["revert_pct_hw"] = pct if p.wsetpct_positive_discharge else -pct
            elif mid == 704 and name == "WSetEnaRvrt":
                remote["revert_enabled"] = bool(raw)
            elif mid == 704 and name == "WSetRvrtTms":
                remote["revert_s"] = int(raw or 0)
            elif mid == 704 and name == "WMaxLimPctEna" and p.discard_wmaxlimpct_ena:
                outcome = "discarded"
            elif mid == 704 and name == "VarSetEna" and p.discard_varset_ena:
                outcome = "discarded"
            elif mid == 715 and name == "AlarmReset":
                if raw:
                    site.reset_alarms()
                ref.point.value = raw
            elif mid == 715 and name == "ControllerHb" and p.discard_controller_hb:
                outcome = "discarded"
            elif mid == 715 and name == "LocRemCtl" and p.locremctl_fixed_local:
                outcome = "discarded"
            elif mid == 702 and name in _M702_SETTINGS and p.discard_m702_settings:
                outcome = "discarded"
            else:
                ref.point.value = raw                     # sticky setting
            outcomes.append(f"{mid}.{name}={raw}:{outcome}")
        if remote:
            remote["revert_effective"] = p.reversion_effective
            remote["revert_inverted"] = p.reversion_inverted
            site.update_remote(**remote)
        self.write_log.append((address, list(values), ", ".join(outcomes) or "no points"))
        return None
