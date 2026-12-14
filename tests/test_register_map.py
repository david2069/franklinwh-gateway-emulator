import pytest
"""The register layout must match the real aGate scan (AGATE_FULL_SCAN_2026-05-14)."""

import struct

import pytest
from conftest import RawClient, make_gateway
from franklinwh_emulator.device import ILLEGAL_ADDRESS

# (model id, address of its ID register, L) from the scan, minus the 40000 display offset.
SCANNED_CHAIN = [
    (1, 2, 66), (701, 70, 153), (702, 225, 50), (703, 277, 17), (704, 296, 65),
    (705, 363, 67), (706, 432, 31), (707, 465, 105), (708, 572, 105), (709, 679, 135),
    (710, 816, 135), (711, 953, 32), (712, 987, 44), (713, 1033, 7), (714, 1042, 43),
    (715, 1087, 7), (502, 1096, 28),
]


def test_chain_matches_scan(client):
    assert client.read(0, 2) == [0x5375, 0x6E53]
    for mid, addr, length in SCANNED_CHAIN:
        assert client.read(addr, 2) == [mid, length], mid
    assert client.read(1126, 2) == [0xFFFF, 0]


def test_documented_point_addresses(gateway):
    img = gateway.device.image
    assert img.ref(704, "WSetEna").address == 318        # quirks doc: M704.WSetEna (318)
    assert img.ref(715, "ControllerHb").address == 1092  # quirks doc: read addr 1092
    assert img.ref(715, "LocRemCtl").address == 1089


def test_base_40000_is_illegal_by_default(client):
    assert client.read(40000, 2) == ("exc", ILLEGAL_ADDRESS)
    assert client.read(2000, 1) == ("exc", ILLEGAL_ADDRESS)


def test_base_alias(clock):
    from conftest import RawClient, make_gateway
    gw = make_gateway(clock, seed=1, quirks={"base_aliases": [40000]})
    with gw:
        c = RawClient(*gw.address)
        assert c.read(40000, 4) == c.read(0, 4)
        c.close()


def test_uid_agnostic(gateway):
    from conftest import RawClient
    for unit in (1, 2, 126, 247):
        c = RawClient(*gateway.address, unit=unit)
        assert c.read(0, 4) == [0x5375, 0x6E53, 1, 66]
        c.close()


def test_extension_and_hires_ranges(client, gateway):
    ext = client.read(15500, 14)
    assert ext[7] == 2                                  # Self-Consumption
    assert ext[8] == ext[9] == 20                       # 15509 mirrors 15508
    assert ext[6] % 100 == 0                            # 15506 coarse load
    hires = client.read(16000, 3)
    assert abs(hires[0] - ext[6]) <= 50
    assert client.read(15020, 1) == [13600]             # WHRtg mirror
    # 15514-15516 exist on the reference aGate and read 0 (2026-10-14, 897 samples, charging;
    # franklinwh-gateway-emulator#3). On V10 (this fixture) 15517+ was never read, so the map
    # ends after 15516; V12 reads further (#160, below).
    assert client.read(15514, 3) == [0, 0, 0]
    assert len(client.read(15500, 17)) == 17
    assert client.read(15517, 1) == ("exc", ILLEGAL_ADDRESS)


def test_v12_extension_reads_to_15599(clock):
    """V12: 15514-15599 read 0 without exceptions (firmware_quirks ext_unpopulated_ranges,
    10-register sweep, 2026-10-20; #160). Writes there stay unmeasured: exception 2."""
    gw = make_gateway(clock, profile="agate-v12r02b60d00-candidate")
    for a in range(15514, 15600, 10):
        n = min(10, 15600 - a)
        assert gw.device.read(a, n) == [0] * n, a
    assert len(gw.device.read(15500, 100)) == 100
    assert gw.device.read(15600, 1) == ILLEGAL_ADDRESS
    assert gw.device.read(15595, 6) == ILLEGAL_ADDRESS
    assert gw.device.write(15517, [1]) == ILLEGAL_ADDRESS


def test_nameplate(client, gateway):
    regs = client.read(4, 16)
    mn = b"".join(r.to_bytes(2, "big") for r in regs).rstrip(b"\0").decode()
    assert mn == "FranklinWH Technologies Co., Ltd"
    sn_regs = client.read(52, 16)
    sn = b"".join(r.to_bytes(2, "big") for r in sn_regs).rstrip(b"\0").decode()
    assert sn == gateway.serial and len(sn) == 20


def test_faithful_profile_quantises_soc_and_battery_power():
    """30 days of reference exports: 713.SoC on whole percent, 714.DCW on 100 W steps."""
    from franklinwh_emulator.clock import ManualClock
    from franklinwh_emulator.gateway import Gateway, GatewayConfig
    from franklinwh_emulator.site import SiteConfig
    for profile, exact in (("agate-v10r01b04d00", False), ("spec", True)):
        gw = Gateway(GatewayConfig(setup="in-service", seed=7, profile=profile,
                                   site=SiteConfig(seed=7, initial_soc=55.37)),
                     clock=ManualClock(1_767_225_600 + 2 * 3600))
        soc = gw.device.read(1037, 1)[0]
        dcw = gw.device.read(1048, 1)[0]
        dcw = dcw - 0x10000 if dcw & 0x8000 else dcw
        if exact:
            assert soc == round(gw.site.soc * 10)
        else:
            assert soc % 10 == 0 and dcw % 100 == 0


def _decode_image(gw):
    """Every point of the emulator's SunSpec chain, as {model id: {path: value}}."""
    from franklinwh_emulator.sunspec import _walk
    gw.device.read(0, 2)                                   # refresh from the site
    return {str(mid): {p: pt.value for p, pt in _walk(model)}
            for mid, model in gw.device.image.models.items()}


def test_faithful_profile_matches_reference_scan_static_points():
    """589 static points (live values and the serial removed) from a read-only scan of the
    reference aGate on 2026-10-07, including the 705–712 curve groups the May scan missed."""
    import json
    import pathlib
    from franklinwh_emulator.gateway import Gateway, GatewayConfig
    ref = json.loads((pathlib.Path(__file__).parent / "data"
                      / "reference_scan_static_2026-10-07.json").read_text())
    gw = Gateway(GatewayConfig(setup="in-service", seed=7, profile="agate-v10r01b04d00"))   # the scan's firmware
    assert [[m, gw.device.image.model_addr[m], gw.device.image.models[m].model_len]
            for m in gw.device.image.models] == ref["layout"]
    emu = _decode_image(gw)
    diffs = [(mid, p, v, emu[mid].get(p)) for mid, pts in ref["points"].items()
             for p, v in pts.items() if emu[mid].get(p) != v]
    # Model 1 Opt says "Emulator <version>" on purpose (#106); the aGate reads "Option Name".
    assert diffs == [("1", "Opt", "Option Name", emu["1"]["Opt"])]


def test_curves_unimplemented_for_non_au_grid_codes():
    from franklinwh_emulator.gateway import Gateway, GatewayConfig
    from franklinwh_emulator.site import SiteConfig
    au = _decode_image(Gateway(GatewayConfig(setup="in-service", seed=7)))
    assert au["705"]["Crv[0].Pt[0].V"] == 20700 and au["706"]["Crv[0].RspTms"] == 1
    us = _decode_image(Gateway(GatewayConfig(setup="in-service", seed=7, site=SiteConfig(seed=7, ac_type=1))))
    assert us["705"]["Crv[0].Pt[0].V"] is None and us["711"]["Ctl[0].DbOf"] is None


def test_714_port_block_and_throtpct_per_profile():
    from franklinwh_emulator.gateway import Gateway, GatewayConfig
    real = _decode_image(Gateway(GatewayConfig(setup="in-service", seed=7)))
    assert real["714"]["Prt[0].DCW"] == 0 and real["714"]["Prt[0].IDStr"] == "ID_String"
    assert real["701"]["ThrotPct"] is None
    spec = _decode_image(Gateway(GatewayConfig(setup="in-service", seed=7, profile="spec")))
    assert spec["714"]["Prt[0].DCW"] == spec["714"]["DCW"] and spec["701"]["ThrotPct"] == 0


def test_15040_is_the_solar_term(client, gateway):
    # Reference aGate, 2026-10-14 (franklinwh-gateway-emulator#2): 15040 closes the home-load
    # balance 15040 + 701.W + 15013 - 16000 at RMS 5 W, so it is the solar-side power at ~1 W,
    # not 701.PF. Here it is the site's own solar power.
    raw = client.read(15040, 1)[0]
    value = raw - 0x10000 if raw >= 0x8000 else raw
    solar = gateway.site._last.solar_w
    assert solar > 100                                  # midday: a real check, not 0 == 0
    assert value == round(solar)


def _s16(v):
    return v - 0x10000 if v >= 0x8000 else v


@pytest.mark.parametrize("case", ["charging", "discharging"])
def test_live_diagnostic_registers(client, gateway, case):
    # Reference aGate (franklinwh-gateway-emulator#4): 15003 = solar in 100 W steps,
    # 15012:15013 = battery W (+ discharge), 15022 = grid W (+ import), 15035 = SoC x 10;
    # and 15040 + 701.W + 15013 - 16000 closes at RMS 5 W (2026-10-14).
    site = gateway.site
    if case == "discharging":
        site.solar_override_w, site.load_override_w = 0, 2000
    regs = client.read(15000, 44)
    snap = site._last
    hires = client.read(16000, 1)[0]
    batt = (regs[12] << 16 | regs[13])
    batt = batt - (1 << 32) if batt >= 1 << 31 else batt
    assert (batt < 0) == (case == "charging") and abs(batt) > 100
    assert batt == round(snap.battery_w)
    assert regs[3] == client.read(15502, 1)[0] and regs[3] % 100 == 0
    assert _s16(regs[22]) == round(snap.grid_w)
    assert regs[35] == round(snap.soc * 10)
    w701 = gateway.device.image.get(701, "W")
    assert abs(_s16(regs[40]) + w701 + batt - hires) <= 3


def test_v12_candidate_mirrors_at_40000(clock):
    gw = make_gateway(clock, seed=1, profile="agate-v12r02b60d00-candidate")
    with gw:
        c = RawClient(*gw.address)
        assert c.read(40000, 2) == [0x5375, 0x6E53]           # "SunS", as the 2026-10-20 re-scan
        assert c.read(50000, 2) == ("exc", ILLEGAL_ADDRESS)
        c.close()


def test_addressing_switch_and_write_bases(clock):
    gw = make_gateway(clock, seed=1, profile="agate-v10r01b04d00")    # no 40000 mirror to start
    wsetena = gw.device.image.ref(704, "WSetEna").address
    with gw:
        c = RawClient(*gw.address)
        assert c.read(40000, 1) == ("exc", ILLEGAL_ADDRESS)
        gw.set_addressing(base_aliases=[40000], write_bases=[0])
        assert c.read(40000, 2) == [0x5375, 0x6E53]
        assert c.write(40000 + wsetena, 1) == ("exc", ILLEGAL_ADDRESS)   # mirror refuses writes
        assert gw.site.remote.enabled is False
        assert c.write(wsetena, 1) == "ok"
        assert gw.site.remote.enabled is True                           # base 0 accepts
        gw.set_addressing(write_bases=None)
        assert c.write(40000 + wsetena, 0) == "ok"
        assert gw.site.remote.enabled is False
        gw.set_addressing(base_aliases=[])
        assert c.read(40000, 1) == ("exc", ILLEGAL_ADDRESS)
        c.close()
    with pytest.raises(ValueError):
        gw.set_addressing(bogus=True)


@pytest.mark.parametrize("profile,echo_base0", [("agate-v12r02b60d00-candidate", True),
                                                ("agate-v12r02b65d00-candidate", True),
                                                ("agate-v10r01b04d00", False)])
def test_mirror_write_reply_address(clock, profile, echo_base0):
    """#76: V12R02B60D00 answers a write to the 40000 mirror with the base-0 address
    (firmware_quirks pdu_40000_write_response_address: 40319 -> 319); V12R02B65D00 too,
    measured in franklinwh-modbus 0.20.0 (40318 -> 318, #434). Base-0 writes, and profiles
    without the quirk, echo the request."""
    gw = make_gateway(clock, seed=1, profile=profile)
    wsetena = gw.device.image.ref(704, "WSetEna").address
    with gw:
        gw.set_addressing(base_aliases=[40000])
        c = RawClient(*gw.address)
        fc6 = c._call(struct.pack(">BHH", 6, 40000 + wsetena, 1))
        fc16 = c._call(struct.pack(">BHHBH", 16, 40000 + wsetena, 1, 2, 0))
        base0 = c._call(struct.pack(">BHH", 6, wsetena, 1))
        c.close()
    want = wsetena if echo_base0 else 40000 + wsetena
    assert fc6 == struct.pack(">BHH", 6, want, 1)
    assert fc16 == struct.pack(">BHH", 16, want, 1)
    assert base0 == struct.pack(">BHH", 6, wsetena, 1)


@pytest.mark.parametrize("profile", ["agate-v12r02b60d00-candidate", "agate-v12r02b65d00-candidate"])
def test_17000_write_reply_is_unshifted(clock, profile):
    """#434: the base-0 echo applies only to the 40000 mirror. A 17022 (DispEna) write is
    answered with 17022 on both V12 firmwares, as franklinwh-modbus#192 measured on B65D00."""
    gw = make_gateway(clock, seed=1, profile=profile)
    with gw:
        gw.set_addressing(base_aliases=[40000])
        c = RawClient(*gw.address)
        fc6 = c._call(struct.pack(">BHH", 6, 17022, 0))
        fc16 = c._call(struct.pack(">BHHBH", 16, 17022, 1, 2, 0))
        c.close()
    assert fc6 == struct.pack(">BHH", 6, 17022, 0)
    assert fc16 == struct.pack(">BHH", 16, 17022, 1)

def test_force_via_wset_over_modbus(clock):
    """#91: a client's WSet (WSetMod 1) force is reported as FORCE via WSet with its direction."""
    from franklinwh_emulator.control import gateway_state
    gw = make_gateway(clock, seed=1)
    img = gw.device.image
    with gw:
        c = RawClient(*gw.address)
        assert c.write(img.ref(704, "WSetMod").address, 1) == "ok"
        assert c.write(img.ref(704, "WSet").address, [0, 1500]) == "ok"       # int32, + = discharge
        assert c.write(img.ref(704, "WSetEna").address, 1) == "ok"
        f = gateway_state(gw)["force"]
        c.close()
    assert (f["direction"], f["via"]) == ("discharge", "WSet")


def test_model1_says_emulator(clock):
    """#106: Model 1 Opt names the emulator and its version; Mn/Md/Vr stay as on the aGate."""
    from franklinwh_emulator import __version__
    gw = make_gateway(clock, seed=7)
    im = gw.device.image
    assert im.get(1, "Opt") == f"Emulator {__version__}"[:16]          # Opt holds 16 characters
    assert (im.get(1, "Md"), im.get(1, "Vr")) == ("aGate X", gw.profile.firmware)
    assert im.get(1, "SN").startswith("MOCK")


def test_v12_static_values_are_v12s(clock):
    """#161: V12R02B60D00 read on 2026-10-20 (franklinwh-modbus SUNSPEC_SNAPSHOT): M1 Mn
    "FranklinWH", 15018 = 15019 = 5000, 15500 PVUse 1, 15501 0. V10 keeps its dump."""
    from conftest import make_gateway
    for profile, mn, r15018, r15500 in (("agate-v12r02b60d00-candidate", "FranklinWH", 5000, 1),
                                        ("agate-v10r01b04d00", "FranklinWH Technologies Co., Ltd", 0xFFFF, 0)):
        gw = make_gateway(clock, profile=profile)
        d = gw.device
        assert d.image.get(1, "Mn") == mn, profile
        assert d.read(15018, 2) == [r15018, r15018], profile
        assert d.read(15500, 2) == [r15500, 0], profile


@pytest.mark.parametrize("profile, want", [("agate-v10r01b04d00", 300),
                                           ("agate-v12r02b60d00-candidate", 257),
                                           ("agate-v12r02b65d00-candidate", 257)])
def test_15506_home_load_resolution(clock, profile, want):
    """#417: 15506 is about 1 W on V12R02B60D00 (franklinwh-modbus ext_15506_home_load,
    2026-11-03); 100 W steps on V10R01B04D00."""
    gw = make_gateway(clock, profile=profile)
    gw.site.load_override_w = 257
    assert gw.device.read(15506, 1) == [want]
