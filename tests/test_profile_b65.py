"""#410: the agate-v12r02b65d00-candidate profile. franklinwh-modbus 0.16.1 measures, on
V12R02B65D00 (one site): M704 WSet charge refused with exception 3, discharge accepted
(franklinwh-modbus#92), 16001 the active reserve,
M713 SoC in whole percent; its 17000 map lists charge and discharge as tested."""

from conftest import RawClient, make_gateway
from franklinwh_emulator.profiles import DEFAULT_PROFILE, PROFILES

B65 = "agate-v12r02b65d00-candidate"
WSETENA, WSETMOD, WSET = 318, 319, 320


def test_identifies_as_b65(clock):
    gw = make_gateway(clock, profile=B65)
    assert gw.device.image.get(1, "Vr") == "V12R02B65D00"
    assert gw.dc.payloads.handlers[1101]({"opt": 0})["IBG_VER"] == "V12R02B65D00_261113"


def test_measured_behaviour(clock):
    gw = make_gateway(clock, profile=B65, site={"initial_soc": 60, "self_reserve": 5,
                                                 "tou_reserve": 15})
    with gw:
        c = RawClient(*gw.address)
        assert c.write(WSET, [0xFFFF, 0x10000 - 1000]) == ("exc", 3)   # WSet -1000 W (charge)
        for mode, want in ((2, 5), (3, 15), (1, 100)):
            gw.site.set_native_mode(mode)
            assert c.read(16001, 1) == [want], mode
        assert c.read(17000, 1) == [5000]                              # the 17000 block is there
        c.close()
    assert PROFILES[B65].soc_whole_percent


def test_default_since_franklinwh_modbus_0_16_0():
    """Owner, 2026-12-04: the default switches at franklinwh-modbus 0.16.0 final, not the beta."""
    assert DEFAULT_PROFILE == B65


def test_m704_discharge_works(clock):
    """franklinwh-modbus 0.16.1 m704_wset_sign: WSet +1000 discharged at 999-1003 W on
    V12R02B65D00 (2026-12-04, two clients, franklinwh-modbus#92)."""
    gw = make_gateway(clock, profile=B65, site={"initial_soc": 60})
    gw.site.solar_override_w = gw.site.load_override_w = 0
    with gw:
        c = RawClient(*gw.address)
        assert c.write(WSETMOD, 1) == "ok"
        assert c.write(WSET, [0, 1000]) == "ok"
        assert c.write(WSETENA, 1) == "ok"
        clock.advance(1)
        assert gw.site.step().battery_w > 900                        # + = discharge
        c.close()
