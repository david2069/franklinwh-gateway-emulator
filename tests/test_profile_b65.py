"""#410: the agate-v12r02b65d00-candidate profile. franklinwh-modbus 0.16.0b2 measures, on
V12R02B65D00 (one site): M704 WSet charge refused with exception 3, 16001 the active reserve,
M713 SoC in whole percent; its 17000 map lists charge and discharge as tested."""

from conftest import RawClient, make_gateway
from franklinwh_emulator.profiles import DEFAULT_PROFILE, PROFILES

B65 = "agate-v12r02b65d00-candidate"
WSET = 320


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


def test_not_the_default_until_franklinwh_modbus_0_16_0():
    """Owner, 2026-12-04: the default switches at franklinwh-modbus 0.16.0 final, not the beta."""
    assert DEFAULT_PROFILE == "agate-v12r02b60d00-candidate"
