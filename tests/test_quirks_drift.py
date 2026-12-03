"""Profiles may assert only what franklinwh-modbus firmware_quirks.json records as documented or
measured for their firmware (franklinwh-modbus#91/#118, read at the pinned version). "Reported"
behaviour stays opt-in. Settings with no measurement are listed in QUIRK_ASSUMED with a reason."""

import pytest
from franklinwh_modbus.firmware_quirks import load_firmware_quirks, quirks_for

from franklinwh_emulator.profiles import ALWAYS, PROFILES, QUIRK_ASSUMED, QUIRK_BASIS

ACTIONABLE = {"documented", "measured"}
FAITHFUL = sorted(n for n in PROFILES if n.startswith("agate-"))


def _asserts(profile, field):
    neutral, _ = QUIRK_BASIS[field]
    return neutral is ALWAYS or getattr(profile, field) != neutral


def test_basis_ids_exist_in_the_file():
    known = set(load_firmware_quirks()["behaviours"])
    missing = {b for _, ids in QUIRK_BASIS.values() for b in ids} - known
    assert not missing


def _unbacked(name, p, quirks, honour_assumed=True):
    """(field, behaviour) pairs the profile asserts with no documented or measured observation."""
    out = []
    for field in QUIRK_BASIS:
        if not _asserts(p, field) or (honour_assumed and (name, field) in QUIRK_ASSUMED):
            continue
        for bid in QUIRK_BASIS[field][1]:
            if not any(o["status"] in ACTIONABLE for o in quirks.get(bid, [])):
                out.append((field, bid))
    return out


@pytest.mark.parametrize("name", FAITHFUL)
def test_profile_asserts_only_documented_or_measured(name):
    p = PROFILES[name]
    quirks = quirks_for(p.firmware)
    assert quirks is not None, f"{p.firmware} is not in firmware_quirks.json"
    assert _unbacked(name, p, quirks) == []


def test_assumptions_are_still_unmeasured():
    """An assumption must go once the file measures it, so the profile follows the file. A
    setting backed by several behaviours stays assumed until all of them are measured."""
    stale = []
    for (name, field), _why in QUIRK_ASSUMED.items():
        p = PROFILES[name]
        missing = _unbacked(name, p, quirks_for(p.firmware) or {}, honour_assumed=False)
        if not any(f == field for f, _ in missing):
            stale.append((name, field))
    assert stale == []


def test_drift_check_catches_a_reported_only_setting():
    """Break check: a setting whose behaviour has only "reported" observations fails the rule.
    The file's own 15016 entries can't serve: since franklinwh-modbus 0.16.0b2 it records
    measured 15016 values on V12R02B60D00, though 1 = islanded is still only reported."""
    from dataclasses import replace
    name = "agate-v12r02b60d00-candidate"
    bad = replace(PROFILES[name], islanded_15016=1)
    quirks = dict(quirks_for(bad.firmware))
    quirks["ext_15016_status"] = [{"firmware": bad.firmware, "value": "1", "status": "reported"}]
    assert ("islanded_15016", "ext_15016_status") in _unbacked(name, bad, quirks)
