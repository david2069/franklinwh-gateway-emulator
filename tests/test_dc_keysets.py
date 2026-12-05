"""#402: Direct Connect replies against the library's recorded key sets.

franklinwh-direct-connect-api >= 0.8.0 ships ``data/keysets.json``: per firmware and cmdType,
the reply keys, each key's kind and the opt/result/reason codes the reference aGate returned.
Every profile whose Direct Connect firmware has key sets must serve those keys with those
kinds, or be listed below as not served. The file is the library's; this test only reads it.
"""

import pytest
from franklinwh_direct_connect_api import protocol
from franklinwh_direct_connect_api.synthetic import MODE_IDS

from conftest import make_gateway
from franklinwh_emulator.profiles import DC_FIRMWARE, PROFILES

keysets = pytest.importorskip("franklinwh_direct_connect_api.keysets")

# Request bodies where the default {"opt": 0} is not what the recording sent.
REQUESTS = {
    (1725, "read"): {"opt": 1},
    (1727, "write"): {"opt": 3, "current_id": MODE_IDS["Self-Consumption"]},
    (1723, "write"): {"opt": 1, "offgridSet": 0, "offgridSoc": 20},
    **{(c, "read"): {"opt": 0, "id": 1} for c in (1703, 1705, 1833, 1835)},   # per aPower
    (1109, "read"): {"wifi_ScanTime": 0},                                   # the app's request
}
# Recorded but not served (reason:4, docs/DIRECT_CONNECT.md "Not covered", #393).
NOT_SERVED = {1103, 1115, 1121, 1123, 1203, 1401, 1801, 1827}
# Recorded writes this test does not send: 1409 needs the whole smart-circuit block, which the
# recording holds as key names only (the write matrix, #402 phase 3).
WRITES_NOT_SENT = {1409}


def kind(v):
    return ("bool" if isinstance(v, bool) else "number" if isinstance(v, (int, float)) else
            "string" if isinstance(v, str) else "list" if isinstance(v, list) else
            "object" if isinstance(v, dict) else "null")


def recorded(fw):
    """(cmd, exchange, entry) for every recorded exchange of ``fw``."""
    cmds = keysets.load()["firmware"][fw]["cmds"]
    return [(int(c), ex, e) for c, by in cmds.items() for ex, e in by.items()]


def aGate_profiles():
    return [name for name in PROFILES if name != "spec"]      # spec has no Direct Connect


def cases():
    """(profile, dc_firmware override): every aGate profile, plus each DC_FIRMWARE entry no
    profile runs yet, on the V12 profile."""
    used = {PROFILES[n].dc_firmware for n in aGate_profiles()}
    return ([(n, None) for n in aGate_profiles()] +
            [("agate-v12r02b60d00-candidate", fw) for fw in DC_FIRMWARE if fw not in used])


def ask(gw, cmd, data):
    """One request through the server's reply path (it echoes opt), decoded."""
    frame = protocol.decode_frame(protocol.encode_frame(cmd, gw.dc.equip_no, data))
    raw = gw.dc._reply(frame)
    return None if raw is None else protocol.decode_frame(raw).data_area


def test_every_dc_firmware_has_key_sets():
    """A firmware with no key sets would be checked against nothing."""
    assert set(DC_FIRMWARE) <= set(keysets.firmwares())


@pytest.mark.parametrize("profile, dc_firmware", cases())
def test_replies_match_the_recorded_key_sets(profile, dc_firmware):
    quirks = {"dc_firmware": dc_firmware} if dc_firmware else {}
    gw = make_gateway(None, seed=7, profile=profile, quirks=quirks)
    fw, handlers = gw.profile.dc_firmware, gw.dc.payloads.handlers
    assert fw == (dc_firmware or PROFILES[profile].dc_firmware)
    problems, unserved = [], set()
    for cmd, ex, entry in recorded(fw):
        if cmd not in handlers:
            unserved.add(cmd)
            continue
        if ex == "write" and cmd in WRITES_NOT_SENT:
            continue
        reply = ask(gw, cmd, REQUESTS.get((cmd, ex), {"opt": 0})) or {}
        want = entry["keys"]
        optional = set(entry.get("keys_not_always_present") or ())
        missing = set(want) - set(reply) - optional
        extra = set(reply) - set(want)
        kinds = {k: (want[k], kind(reply[k])) for k in want
                 if k in reply and want[k] not in ("mixed", kind(reply[k]))}
        codes = {k: reply.get(k) for k, seen in (entry.get("codes") or {}).items()
                 if reply.get(k) not in seen}
        if missing or extra or kinds or codes:
            problems.append(f"{cmd} {ex}: missing {sorted(missing)} extra {sorted(extra)} "
                            f"kinds {kinds} codes {codes}")
    assert not problems, "\n".join(problems)
    assert unserved <= NOT_SERVED, f"recorded on {fw} but not served: {sorted(unserved - NOT_SERVED)}"

