"""#388: registers 17000-17099 and the 17022-17027 battery dispatch on the V12 profile
(franklinwh-modbus #157, registers/franklinwh_17000.json: one site, V12R02B60D00)."""

import struct

import pytest
from conftest import RawClient, make_gateway
from franklinwh_emulator.site import MODE_BACKUP, MODE_SELF, MODE_TOU

V12 = "agate-v12r02b60d00-candidate"
WSETENA, WSETMOD, WSET = 318, 319, 320
DCW = 1048                                       # 714.DCW
EN, MOD, W, TMO, SOC = 17022, 17023, 17024, 17025, 17027
NO_TIMEOUT = [0xFFFF, 0xFFFF]


def s16(v):
    return struct.unpack(">h", struct.pack(">H", v))[0]


def r1(c, addr):
    return c.read(addr, 1)[0]


@pytest.fixture
def v12(clock):
    gw = make_gateway(clock, profile=V12, site={"initial_soc": 60})
    gw.site.solar_override_w = gw.site.load_override_w = 0
    with gw:
        c = RawClient(*gw.address)
        yield gw, c
        c.close()


def dispatch(c, mode, watts, soc10, timeout=NO_TIMEOUT):
    """The write order franklinwh-modbus #157 uses: timeout, target, power, mode, enable."""
    assert c.write(TMO, timeout) == "ok"
    for addr, v in ((SOC, soc10), (W, watts), (MOD, mode), (EN, 1)):
        assert c.write(addr, v) == "ok"


def m704_discharge(c, watts):
    """M704 WSet in watts (V12 accepts WSetPct only up to raw 100)."""
    assert c.write(WSETMOD, 1) == "ok"
    assert c.write(WSET, [0, watts]) == "ok"
    assert c.write(WSETENA, 1) == "ok"


@pytest.mark.parametrize("profile", ["agate-v10r01b04d00", "spec"])
def test_other_profiles_have_no_17000_block(clock, profile):
    gw = make_gateway(clock, profile=profile)
    with gw:
        c = RawClient(*gw.address)
        assert c.read(17000, 1) == ("exc", 2)
        assert c.write(EN, 1) == ("exc", 2)
        c.close()


def test_block_reads_at_rest(v12):
    gw, c = v12
    block = c.read(17000, 100)
    assert len(block) == 100
    at = {a: block[a - 17000] for a in range(17000, 17100)}
    assert at[17000] == 5000 and at[17044] == 13600            # rating, capacity (1 aPower)
    assert [at[a] for a in (EN, MOD, W, TMO, TMO + 1, SOC)] == [0, 0, 0, 0xFFFF, 0xFFFF, 200]
    assert (at[17016], at[17033], s16(at[17034]), at[17035], at[17036]) == (1000, 2200, -3000, 90, 80)
    assert at[17001] == at[17028] == 1
    assert at[17065] == 200                                    # active reserve 20 %, 0.1 %
    assert all(at[a] == 0 for a in range(17066, 17100))
    assert c.read(17099, 2) == ("exc", 2)                      # the block ends at 17099


@pytest.mark.parametrize("mode, reserve", [(MODE_SELF, 5), (MODE_TOU, 15), (MODE_BACKUP, 100)])
def test_17065_is_the_active_reserve(v12, clock, mode, reserve):
    """franklinwh-modbus #168: ActResvPct, the active mode's reserve in 0.1 % (= 16001 x 10;
    50 in Self-Consumption, 130 in SED on V12R02B65D00, one site)."""
    gw, c = v12
    gw.site.self_reserve, gw.site.tou_reserve = 5, 15
    gw.site.set_native_mode(mode)
    clock.advance(1)
    assert r1(c, 16001) == reserve and r1(c, 17065) == reserve * 10


def test_live_points_follow_the_site(v12, clock):
    gw, c = v12
    m704_discharge(c, 1500)
    clock.advance(1)
    assert s16(r1(c, 17010)) == s16(r1(c, 17002)) == round(gw.site.step().battery_w) == 1500
    assert r1(c, 17014) == 2 and r1(c, 17009) == 3
    assert r1(c, 17013) == round(gw.site.soc * 10)
    assert r1(c, 17003) == r1(c, 15502)
    assert s16(r1(c, 17053)) == s16(r1(c, 80))                 # = M701 W


def test_charge_stops_at_the_target_soc(v12, clock):
    gw, c = v12
    dispatch(c, 1, 1000, 950)
    clock.advance(1)
    assert s16(r1(c, 17010)) == -1000 and s16(r1(c, DCW)) == -1000
    assert (r1(c, 17014), r1(c, 17009), r1(c, 15016)) == (1, 3, 6)
    assert gw.site.force_status() == {"direction": "charge", "via": "17000", "target_w": -1000}
    for _ in range(24):
        clock.advance(1800)
        gw.site.step()
    assert gw.site.soc == pytest.approx(95.0, abs=0.01)
    assert s16(r1(c, 17010)) == 0
    assert (r1(c, EN), r1(c, 17014), r1(c, 17009), r1(c, 15016)) == (1, 0, 7, 6)


def test_discharge_stops_at_the_target_soc(clock):
    gw = make_gateway(clock, profile=V12, site={"initial_soc": 99})
    gw.site.solar_override_w = gw.site.load_override_w = 0
    with gw:
        c = RawClient(*gw.address)
        dispatch(c, 2, 5000, 950)
        clock.advance(1)
        assert s16(r1(c, 17010)) == 5000
        for _ in range(8):
            clock.advance(900)
            gw.site.step()
        assert gw.site.soc == pytest.approx(95.0, abs=0.01)
        assert s16(r1(c, 17010)) == 0
        c.close()


def test_release_and_standby(v12, clock):
    gw, c = v12
    gw.site.load_override_w = 800                              # self-consumption would discharge
    dispatch(c, 3, 0, 200)
    clock.advance(1)
    assert s16(r1(c, 17010)) == 0 and r1(c, 15016) == 6        # standby holds the battery
    c.write(EN, 0)
    clock.advance(1)
    assert s16(r1(c, 17010)) == 800 and r1(c, 15016) == 2      # back to the native mode
    assert gw.site.force_status() is None


def test_timeout_releases_the_dispatch(v12, clock):
    gw, c = v12
    dispatch(c, 1, 1000, 1000, timeout=[0, 600])
    clock.advance(599)
    assert r1(c, EN) == 1 and s16(r1(c, 17010)) == -1000
    clock.advance(2)
    assert r1(c, EN) == 0 and s16(r1(c, 17010)) == 0
    # Measured (franklinwh-modbus #157): the other settings keep their values, no countdown.
    assert c.read(MOD, 5) == [1, 1000, 0, 600, 1000]


def test_m704_wins_over_the_dispatch(v12, clock):
    gw, c = v12
    dispatch(c, 3, 0, 200)                                     # 17000 standby
    m704_discharge(c, 2500)
    clock.advance(1)
    assert s16(r1(c, 17010)) == 2500
    assert gw.site.force_status()["via"] == "WSet"


def test_read_only_writes_are_discarded(v12, clock):
    gw, c = v12
    assert c.write(17010, 1234) == "ok"
    assert c.write(17020, [7, 7, 1, 3]) == "ok"                # 17020-21 read-only, 22-23 control
    clock.advance(1)
    assert c.read(17020, 4) == [0, 0, 1, 3]
    assert s16(r1(c, 17010)) == 0                              # standby, no load or solar
    assert gw.device.write_log[-1][2] == "partly applied"


def test_control_registers_match_the_library_map():
    """The library's map (franklinwh-modbus >= 0.16, #157) names the same read/write registers."""
    maps = pytest.importorskip("franklinwh_modbus.register_maps")
    from franklinwh_emulator.device import B17_CONTROL
    rw = set()
    for p in maps.load_register_map()["points"]:
        if "W" in p["access"]:
            rw.update(range(p["addr"], p["addr"] + p["size"]))
    assert rw == set(B17_CONTROL)
