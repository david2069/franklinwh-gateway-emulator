"""Generate the Compatibility Matrix pages (#415).

Each page lists every command an API library catalogues and what the emulator does with it, per
firmware. Statuses come from the emulator's handlers, the library's recordings and the
conformance tests, so the page cannot drift from the code: ``--check`` (run by
tests/test_compat_matrix.py) fails when the committed page differs from a fresh build.

    .venv/bin/python scripts/compat_matrix.py           # rewrite docs/compatibility/*.md
    .venv/bin/python scripts/compat_matrix.py --check   # exit 1 if a page is out of date
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from franklinwh_direct_connect_api import catalog, keysets, protocol  # noqa: E402

import franklinwh_emulator  # noqa: E402
from conftest import make_gateway  # noqa: E402
from franklinwh_emulator.profiles import DC_FIRMWARE, PROFILES  # noqa: E402
from test_dc_keysets import WRITES_NOT_SENT  # noqa: E402

OUT = ROOT / "docs" / "compatibility"
EMU = "https://github.com/david2069/franklinwh-gateway-emulator"
DC = "https://github.com/david2069/franklinwh-direct-connect-api"
HEADER = "> Generated "          # the one line --check ignores: date and versions

FULL, PARTIAL, TODO, NOT_FEASIBLE, OUT_OF_SCOPE = (
    "Full", "Partial", "Not implemented (feasible)", "Not feasible", "Out of scope")
STATUSES = (FULL, PARTIAL, TODO, NOT_FEASIBLE, OUT_OF_SCOPE)


def emu_issue(n: int) -> str:
    return f"[#{n}]({EMU}/issues/{n})"


def dc_issue(n: int) -> str:
    return f"[api#{n}]({DC}/issues/{n})"


# Hand-kept: statuses no code can derive (not feasible, out of scope) and issue links. Every
# other status is computed.
DC_READ_NOTES: dict[int, dict] = {
    1205: {"note": f"On V12R02B65D00 a 1205 read got no reply and the aGate was unreachable for "
                   f"about 2 minutes; cause not established {dc_issue(73)}"},
}
DC_UNSERVED_ISSUE = emu_issue(393)
RULE_6 = f"[CLAUDE.md rule 6]({EMU}/blob/main/CLAUDE.md#critical-rules)"
# Conformance results per firmware: the retained run and the issue that added the firmware.
DC_RESULTS = {
    "V12R02B30D06_260304": ("2026-12-03_402_dc_keyset_drift_test.txt", 402),
    "V12R02B60D00_260924": ("2026-12-03_402_dc_keyset_drift_test.txt", 402),
    "V12R02B65D00_261113": ("2026-12-04_410_dc_b65d00.txt", 410),
}
DC_WRITE_NOTES: dict[tuple[int, int], dict] = {
    (1823, 1): {"status": OUT_OF_SCOPE,
                "note": f"maintenance command (app powerOn); never written on hardware ({RULE_6}), "
                        "so there is no recording to copy"},
    (1825, 1): {"status": OUT_OF_SCOPE,
                "note": f"maintenance command (app chargeDevice); never written on hardware "
                        f"({RULE_6}), so there is no recording to copy"},
    (1409, 1): {"note": f"recorded on V12R02B30D06 but not sent by the test: it needs the whole "
                        f"smart-circuit block ({emu_issue(402)} phase 3)"},
    (1111, 1): {"note": f"library 0.10.0 `set_wifi`: re-sending the stored network was accepted "
                        f"on V12R02B65D00; joining another network is not measured, so the "
                        f"emulator only stores it {DC_UNSERVED_ISSUE}"},
}


def _gateway(fw: str):
    """A gateway serving Direct Connect firmware ``fw``: the profile that runs it, else the V12
    profile with an override (as tests/test_dc_keysets.py does)."""
    for name, p in PROFILES.items():
        if p.dc_firmware == fw:
            return name, make_gateway(None, seed=7, profile=name)
    name = "agate-v12r02b65d00-candidate"
    return name, make_gateway(None, seed=7, profile=name, quirks={"dc_firmware": fw})


def _ask(gw, cmd: int, data: dict):
    frame = protocol.decode_frame(protocol.encode_frame(cmd, gw.dc.equip_no, data))
    raw = gw.dc._reply(frame)
    return None if raw is None else protocol.decode_frame(raw).data_area


def _writes() -> list[tuple[str, int, int]]:
    """(name, cmd, opt) for every write the library catalogues, once per (cmd, opt)."""
    rows, seen = [], set()
    for table in (catalog.WRITES, catalog.UNVERIFIED_WRITES, catalog.DISCARDED_WRITES):
        for name, w in table.items():
            if (w["cmd"], w["opt"]) not in seen:
                seen.add((w["cmd"], w["opt"]))
                rows.append((name, w["cmd"], w["opt"]))
    for cmd in sorted(catalog.UNCONFIRMED | catalog.MAINTENANCE):
        if (cmd, 1) not in seen:
            seen.add((cmd, 1))
            rows.append((catalog.CATALOG[cmd].name, cmd, 1))
    return sorted(rows, key=lambda r: (r[1], r[2]))


def _pct(n: int, m: int) -> str:
    return f"{n} of {m} ({round(100 * n / m)} %)"


def build_dc() -> str:
    data = keysets.load()["firmware"]
    firmwares = sorted(DC_FIRMWARE)
    gws = {fw: _gateway(fw) for fw in firmwares}
    reads, writes = {}, {}
    for fw, (_, gw) in gws.items():
        cmds = data.get(fw, {}).get("cmds", {})
        served = set(gw.dc.payloads.handlers)
        for cmd in catalog.CATALOG:
            if cmd not in served:
                st = DC_READ_NOTES.get(cmd, {}).get("status", TODO)
            else:
                st = FULL if "read" in cmds.get(str(cmd), {}) else PARTIAL
            reads[cmd, fw] = st
        for _, cmd, opt in _writes():
            st = DC_WRITE_NOTES.get((cmd, opt), {}).get("status")
            if st is None:
                reply = _ask(gw, cmd, {"opt": opt}) if cmd in served else None
                if cmd not in served or (reply or {}).get("reason") == 4:
                    st = TODO
                elif "write" in cmds.get(str(cmd), {}) and cmd not in WRITES_NOT_SENT:
                    st = FULL
                else:
                    st = PARTIAL
            writes[cmd, opt, fw] = st

    short = {fw: fw.split("_")[0] for fw in firmwares}
    today = dt.date.today().isoformat()
    lib = version("franklinwh-direct-connect-api")
    out = [
        "# Compatibility Matrix: Direct Connect",
        "",
        f"{HEADER}{today} by `scripts/compat_matrix.py` · emulator {franklinwh_emulator.__version__}"
        f" · [franklinwh-direct-connect-api]({DC}) {lib}",
        "",
        "Every cmdType the Direct Connect library catalogues, and what the emulator does with it on "
        "each firmware it emulates. The emulator **conforms to the documented API** where a row "
        "says Full: its reply has the keys, key kinds and opt/result/reason codes the library "
        "recorded on the reference aGate for that firmware. It is not a certification, and one "
        "site's recording is what that site returned, not a specification. Statuses are defined "
        "in the [overview](index.md).",
        "",
        "## Firmware and recordings",
        "",
        "| Firmware | Emulator profile | Library recordings | Emulator conformance run |",
        "|---|---|---|---|",
    ]
    for fw in firmwares:
        recs = "; ".join(f"{r['date']}: {r['kind']}" for r in data.get(fw, {}).get("recordings", []))
        res, issue = DC_RESULTS.get(fw, (None, None))
        run = (f"[`{res}`]({EMU}/blob/main/tests/results/{res}) ({emu_issue(issue)})"
               if res else "none")
        out.append(f"| {fw} | `{gws[fw][0]}` | {recs or 'none'} | {run} |")

    out += ["", "## Summary", "",
            "| Firmware | Reads: " + " | Reads: ".join(STATUSES[:3]) + " | Writes: Full | Writes: Partial | Writes: Not implemented (feasible) |",
            "|---|" + "---|" * 6]
    m, mw = len(catalog.CATALOG), len(_writes())
    for fw in firmwares:
        cnt = [sum(reads[c, fw] == s for c in catalog.CATALOG) for s in STATUSES[:3]]
        wcnt = [sum(writes[c, o, fw] == s for _, c, o in _writes()) for s in (FULL, PARTIAL, TODO)]
        out.append(f"| {short[fw]} | " + " | ".join(_pct(n, m) for n in cnt) + " | "
                   + " | ".join(_pct(n, mw) for n in wcnt) + " |")
    for s in STATUSES[3:]:
        nr = sum(v == s for v in reads.values()) // len(firmwares)
        nw = sum(v == s for v in writes.values()) // len(firmwares)
        out += ["", f"{s}: {nr} reads, {nw} writes (the same on every firmware)."]

    out += ["", "## Reads", "",
            "| cmdType | Name | Family | " + " | ".join(short[fw] for fw in firmwares) + " | Notes |",
            "|---|---|---|" + "---|" * (len(firmwares) + 1)]
    for cmd in sorted(catalog.CATALOG):
        info = catalog.CATALOG[cmd]
        notes = DC_READ_NOTES.get(cmd, {}).get("note", "")
        if any(reads[cmd, fw] == TODO for fw in firmwares):
            notes = "; ".join(x for x in (notes, f"served as `reason:4` {DC_UNSERVED_ISSUE}") if x)
        out.append(f"| {cmd} | `{info.name}` | {catalog.family(cmd)} | "
                   + " | ".join(reads[cmd, fw] for fw in firmwares) + f" | {notes} |")

    out += ["", "## Writes", "",
            "| cmdType | opt | Library name | " + " | ".join(short[fw] for fw in firmwares) + " | Notes |",
            "|---|---|---|" + "---|" * (len(firmwares) + 1)]
    for name, cmd, opt in _writes():
        out.append(f"| {cmd} | {opt} | `{name}` | "
                   + " | ".join(writes[cmd, opt, fw] for fw in firmwares)
                   + f" | {DC_WRITE_NOTES.get((cmd, opt), {}).get('note', '')} |")

    out += ["", "## How each status is decided", "",
            f"- **Full (read):** the emulator serves the cmdType and the library recorded its reply "
            f"on that firmware; [`tests/test_dc_keysets.py`]({EMU}/blob/main/tests/test_dc_keysets.py) "
            f"checks keys, kinds and codes on every pull request ([CI]({EMU}/actions/workflows/test.yml)).",
            "- **Partial (read):** served, but the library has no recording on that firmware to check "
            "it against.",
            "- **Full (write):** the library recorded the write on that firmware and the test sends it.",
            "- **Partial (write):** the emulator handles the opt (it does not answer `reason:4`); no "
            "recording on that firmware to check the reply against.",
            "- **Not implemented (feasible):** answers `reason:4`, the aGate's reply for an "
            "unsupported cmdType.",
            "- **Not feasible / Out of scope:** set by hand in `scripts/compat_matrix.py`, with the "
            "reason.",
            "",
            "## Sources",
            "",
            f"- Catalogue: [`catalog.py`]({DC}/blob/v{lib}/franklinwh_direct_connect_api/catalog.py) "
            f"(v{lib}); recordings: [`data/keysets.json`]({DC}/blob/v{lib}/franklinwh_direct_connect_api/data/keysets.json); "
            f"[changelog]({DC}/blob/main/CHANGELOG.md); [issues]({DC}/issues).",
            f"- Emulator: [`dc_payloads.py`]({EMU}/blob/main/src/franklinwh_emulator/dc_payloads.py); "
            f"[Direct Connect reference](../DIRECT_CONNECT.md); test results in "
            f"[`tests/results/`]({EMU}/tree/main/tests/results); [issues]({EMU}/issues).",
            ""]
    return "\n".join(out)


MB = "https://github.com/david2069/franklinwh-modbus"


def mb_issue(n: int) -> str:
    return f"[modbus#{n}]({MB}/issues/{n})"


# Behaviours the emulator handles with a profile flag that the quirks drift test does not map
# (QUIRK_BASIS covers the rest).
MB_FLAGS = {
    "m701_throttle_points": "throtpct_unimplemented",
    "m702_wmax_write": "discard_m702_settings",
    "m713_soc_resolution": "soc_whole_percent",
    "m714_dca": "m714_dca_zero",
    "m714_port_block": "m714_port_zero",
    "m715_controller_heartbeat": "discard_controller_hb",
}
# Behaviours handled without a flag, with where.
MB_NOTES = {
    "alarm_points_quiet": "alarm and status points follow SunSpec semantics on grid events, a "
                          "documented decision ([What is emulated](../emulated.md))",
    "m701_mnalrminfo": "served from the V10R01B04D00 scan baseline",
    "m714_dcv_tmp": "served from the site model",
    "ext_15507_15509_writes": "writes acknowledged and discarded (device.py)",
    "ext_15507_mode_values": "15507 serves the site's native mode (1/2/3)",
}
# Behaviours of the 17000 block: not on a firmware whose profile doesn't serve the block
# (17000 exists only from V12 onwards, owner 2026-12-14; #427).
MB_17000_BEHAVIOURS = {"disp_battery_dispatch"}
# Known mismatches: (behaviour, firmware) -> note.
MB_MISMATCH: dict[tuple[str, str], str] = {}
# 17000 points whose measured behaviour a test checks.
MB_17000_TESTED = {**{a: "test_block_17000.py" for a in range(17022, 17028)},
                   17065: "test_block_17000.py"}
EVIDENCE_ORDER = ("documented", "measured", "inferred", "reported")


def _served(gw, addrs) -> bool:
    return all(not isinstance(gw.device.read(a, 1), int) for a in addrs)


def _addrs(bid: str) -> list[int]:
    import re
    m = re.match(r"ext_(\d{5})(?:_(\d{5}))?", bid)
    if not m:
        return []
    lo, hi = int(m[1]), int(m[2] or m[1])
    return list(range(lo, hi + 1))


def build_modbus() -> str:
    import json

    import franklinwh_modbus
    from franklinwh_emulator.profiles import ALWAYS, QUIRK_ASSUMED, QUIRK_BASIS

    pkg = Path(franklinwh_modbus.__file__).parent
    behaviours = json.loads((pkg / "firmware_quirks.json").read_text())["behaviours"]
    block = json.loads((pkg / "registers" / "franklinwh_17000.json").read_text())
    lib = version("franklinwh-modbus")
    profiles = {p.firmware: n for n, p in PROFILES.items() if n.startswith("agate-")}
    firmwares = sorted(profiles)
    gws = {fw: make_gateway(None, seed=7, profile=profiles[fw]) for fw in firmwares}
    basis = {b: f for f, (_, ids) in QUIRK_BASIS.items() for b in ids}

    def evidence(bid, fw):
        seen = {o["status"] for o in behaviours[bid]["observations"] if o["firmware"] == fw}
        return next((s for s in EVIDENCE_ORDER if s in seen), None)

    def status(bid, fw):
        name, p, gw, ev = profiles[fw], PROFILES[profiles[fw]], gws[fw], evidence(bid, fw)
        if bid in MB_17000_BEHAVIOURS and not p.block_17000:
            return "—", "no 17000 block on this firmware"
        if bid in basis:
            field = basis[bid]
            neutral = QUIRK_BASIS[field][0]
            if (name, field) in QUIRK_ASSUMED:
                return PARTIAL, f"`{field}` assumed: {QUIRK_ASSUMED[name, field]}"
            if neutral is ALWAYS or getattr(p, field) != neutral:
                if ev in ("documented", "measured"):
                    return FULL, f"`{field}`"
                return PARTIAL, f"`{field}`, library evidence {ev or 'none'}"
            return PARTIAL, f"`{field}` at its default ({neutral!r})"
        if bid in MB_FLAGS:
            return PARTIAL, f"profile flag `{MB_FLAGS[bid]}` = {getattr(p, MB_FLAGS[bid])!r}"
        if bid in MB_NOTES:
            return PARTIAL, MB_NOTES[bid]
        addrs = _addrs(bid)
        if addrs and _served(gw, addrs):
            return PARTIAL, "served"
        return (TODO, "exception 2") if ev else ("—", "")

    out = [
        "# Compatibility Matrix: Modbus TCP",
        "",
        f"{HEADER}{dt.date.today().isoformat()} by `scripts/compat_matrix.py` · emulator "
        f"{franklinwh_emulator.__version__} · [franklinwh-modbus]({MB}) {lib}",
        "",
        "The aGate's Modbus TCP server (port 502) as franklinwh-modbus records it: every behaviour "
        "in its `firmware_quirks.json` (SunSpec model quirks and the extension registers) and every "
        "point of its 17000–17099 map, with the emulator's status on each firmware it emulates. "
        "Each cell gives the status and, after the dot, the library's best evidence on that "
        "firmware. Full means the emulator models it with a profile setting that "
        "[`tests/test_quirks_drift.py`]"
        f"({EMU}/blob/main/tests/test_quirks_drift.py) ties to a measured or documented "
        "observation, or (17000 block) a test checks the measured behaviour. One site's "
        "measurement is what that site returned, not a FranklinWH specification; this is not a "
        "certification. Statuses are defined in the [overview](index.md).",
        "",
        "## Firmware",
        "",
        "| Firmware | Emulator profile |",
        "|---|---|",
        *(f"| {fw} | `{profiles[fw]}` |" for fw in firmwares),
        "",
    ]

    cells = {(b, fw): status(b, fw) for b in behaviours for fw in firmwares}
    pts = block["points"]

    def pstatus(pt, fw):
        if not _served(gws[fw], range(pt["addr"], pt["addr"] + pt["size"])):
            return (TODO if fw in pt["firmware"] else "—")
        if pt["addr"] in MB_17000_TESTED and pt["status"] == "TESTED" and fw in pt["firmware"]:
            return FULL
        return PARTIAL

    pcells = {(pt["addr"], fw): pstatus(pt, fw) for pt in pts for fw in firmwares}
    out += ["## Summary", "",
            "| Firmware | Behaviours: Full | Partial | Not implemented (feasible) | 17000 points: Full "
            "| Partial | Not implemented (feasible) |",
            "|---|" + "---|" * 6]
    for fw in firmwares:
        b = [sum(cells[k, fw][0] == s for k in behaviours) for s in (FULL, PARTIAL, TODO)]
        q = [sum(pcells[pt["addr"], fw] == s for pt in pts) for s in (FULL, PARTIAL, TODO)]
        out.append(f"| {fw} | " + " | ".join(_pct(n, len(behaviours)) for n in b) + " | "
                   + " | ".join(_pct(n, len(pts)) for n in q) + " |")
    out += ["", "A dash means the library records nothing on that firmware and the emulator does "
            "not serve it.", ""]

    out += ["## Behaviours (firmware_quirks.json)", "",
            "| Behaviour | Point | " + " | ".join(firmwares) + " | How the emulator handles it |",
            "|---|---|" + "---|" * (len(firmwares) + 1)]
    for bid in sorted(behaviours):
        row, notes = [], {}
        for fw in firmwares:
            st, note = cells[bid, fw]
            ev = evidence(bid, fw)
            row.append(st + (f" · {ev}" if ev else ""))
            notes[fw] = "; ".join(x for x in (note, MB_MISMATCH.get((bid, fw), "")) if x)
        if len(set(notes.values())) == 1:
            how = [next(iter(notes.values()))]
        else:
            how = [f"{fw}: {n}" for fw, n in notes.items() if n]
        point = behaviours[bid]["point"].replace("|", "/")
        out.append(f"| `{bid}` | {point} | " + " | ".join(row) + f" | {'; '.join(how)} |")

    out += ["", "## 17000–17099 block (franklinwh_17000.json)", "",
            "| Address | Name | Library status | Library firmware | "
            + " | ".join(firmwares) + " | Test |",
            "|---|---|---|---|" + "---|" * (len(firmwares) + 1)]
    for pt in pts:
        t = MB_17000_TESTED.get(pt["addr"])
        test = f"[`{t}`]({EMU}/blob/main/tests/{t})" if t else ""
        out.append(f"| {pt['addr']} | `{pt['name']}` | {pt['status']} | "
                   f"{', '.join(pt['firmware'])} | "
                   + " | ".join(pcells[pt["addr"], fw] for fw in firmwares) + f" | {test} |")

    out += ["", "## Sources", "",
            f"- [`firmware_quirks.json`]({MB}/blob/v{lib}/franklinwh_modbus/firmware_quirks.json) "
            f"and [`registers/franklinwh_17000.json`]({MB}/blob/v{lib}/franklinwh_modbus/registers/franklinwh_17000.json) "
            f"(v{lib}); [changelog]({MB}/blob/main/CHANGELOG.md); [issues]({MB}/issues); the 17000 "
            f"registers: {mb_issue(157)}.",
            f"- Emulator: [`profiles.py`]({EMU}/blob/main/src/franklinwh_emulator/profiles.py) "
            f"(`QUIRK_BASIS`, `QUIRK_ASSUMED`), [`device.py`]({EMU}/blob/main/src/franklinwh_emulator/device.py); "
            f"[What is emulated](../emulated.md); test results in "
            f"[`tests/results/`]({EMU}/tree/main/tests/results); [issues]({EMU}/issues).",
            ""]
    return "\n".join(out)


CL = "https://github.com/david2069/franklinwh-cloud"
# Tests that compare replies with the app's captures: (module, endpoint dict, sendMqtt dict).
CLOUD_CAPTURE_TESTS = ("test_cloud_app", "test_cloud_installer", "test_cloud_more")


def _cloud_library_paths() -> set[str]:
    """Every Cloud API path in the installed franklinwh-cloud source (methods aren't recorded)."""
    import re

    import franklinwh_cloud
    found = set()
    for f in Path(franklinwh_cloud.__file__).parent.rglob("*.py"):
        found |= set(re.findall(r"[\"'/]((?:hes-gateway|api-[a-z-]+)/[A-Za-z0-9/_-]+)",
                                f.read_text(errors="ignore")))
    return {"/" + p.rstrip("/") for p in found}


def build_cloud() -> str:
    import hashlib
    import importlib
    import inspect
    import json
    import re

    from franklinwh_emulator import cloud as cloud_mod
    from franklinwh_emulator.gateway import Fleet

    lib = version("franklinwh-cloud")
    root = cloud_mod.GATEWAY_ROOT
    captured, mqtt_checked = {}, {}
    for mod in CLOUD_CAPTURE_TESTS:
        m = importlib.import_module(mod)
        for k in m.CAPTURED:
            if isinstance(k, tuple):
                captured[k[0], root + k[1]] = mod
            else:
                method = next(mt for mt, p in cloud_mod.APP_CALLS if p == k)
                captured[method, root + k] = mod
        for ty in getattr(m, "MQTT", {}):
            mqtt_checked[ty] = mod

    known = {(m, root + p) for m, p in cloud_mod.APP_CALLS}
    known |= {(m, p) for m, p in cloud_mod.cloud_more.SMART_CALLS}
    known |= {("GET", p) for p in (*cloud_mod.ENERGY, *cloud_mod.ACCESSORY_PATHS)}
    known |= {("POST", cloud_mod.PREFIX + n) for n in cloud_mod.STORM_WRITES}
    known.add(("POST", cloud_mod.PREFIX + "initialize/appUserOrInstallerLogin"))
    src = inspect.getsource(cloud_mod.CloudApi.route)
    for method, name in re.findall(r'method == "(GET|POST)" and name == "([^"]+)"', src):
        known.add((method, cloud_mod.PREFIX + name))
    for method, names in re.findall(r'method == "(GET|POST)" and name in \(([^)]*)\)', src):
        known |= {(method, cloud_mod.PREFIX + n) for n in re.findall(r'"([^"]+)"', names)}
    known |= set(captured)
    library = _cloud_library_paths()

    fleet = Fleet.from_dict({"gateways": [{"id": "g", "port": 0, "dc_port": 0, "seed": 7}]})
    fleet.start(cloud_port=0)
    try:
        api = fleet.cloud
        token = api.login({"account": api.account,
                           "password": hashlib.md5(api.password.encode()).hexdigest()})["result"]["token"]
        sn = fleet["g"].serial

        def served(method, path):
            try:
                api.route(method, f"{path}?gatewayId={sn}&equipNo={sn}", {"logintoken": token}, b"{}")
            except cloud_mod.CloudError as e:
                return e.unserved is None
            except Exception:                    # answered, but not with this empty request
                return True
            return True

        rows = {}
        for method, path in sorted(known):
            rows[method, path] = served(method, path)
        for path in sorted(library - {p for _, p in known}):
            hit = [m for m in ("GET", "POST") if served(m, path)]
            rows[(hit[0] if hit else "?"), path] = bool(hit)

        mqtt_known = set(cloud_mod.MQTT_CALLS) | set(mqtt_checked)
        mqtt_known |= {int(x) for x in re.findall(r"ty == (\d+)",
                                                  inspect.getsource(cloud_mod.CloudApi.command))}
        mqtt = {}
        for ty in sorted(mqtt_known):
            try:
                api.command(fleet["g"], ty, {})
                mqtt[ty] = True
            except cloud_mod.CloudError as e:
                mqtt[ty] = e.unserved is None
            except Exception:
                mqtt[ty] = True
    finally:
        fleet.stop()

    def ep_status(key, ok):
        if not ok:
            return TODO
        return FULL if key in captured else PARTIAL

    statuses = {k: ep_status(k, ok) for k, ok in rows.items()}
    mstat = {ty: (FULL if ty in mqtt_checked else PARTIAL) if ok else TODO for ty, ok in mqtt.items()}
    out = [
        "# Compatibility Matrix: Cloud API",
        "",
        f"{HEADER}{dt.date.today().isoformat()} by `scripts/compat_matrix.py` · emulator "
        f"{franklinwh_emulator.__version__} · [franklinwh-cloud]({CL}) {lib}",
        "",
        "The emulator's simulated FranklinWH Cloud API ([Cloud API](../cloud-api.md)): every "
        "endpoint and `sendMqtt` command type that the official app's captures, franklinwh-cloud "
        "or the emulator itself know of. It never contacts the real cloud. Full means a test "
        "compares the reply's fields with the app's captures (HTTP Toolkit captures of the official "
        "app, user and installer; kept privately, not in this repository; their dates are not "
        "recorded here). That is what one account returned, not a FranklinWH specification, and "
        "not a certification. Statuses are defined in the [overview](index.md).",
        "",
        "## Summary",
        "",
        "| Table | Full | Partial | Not implemented (feasible) |",
        "|---|---|---|---|",
    ]
    for label, st in (("Endpoints", statuses), ("sendMqtt cmdTypes", mstat)):
        n = len(st)
        out.append(f"| {label} | " + " | ".join(_pct(sum(v == s for v in st.values()), n)
                                                for s in (FULL, PARTIAL, TODO)) + " |")
    out += ["", "Endpoints are counted by method and path. Not feasible and out of scope: none.", "",
            "## Endpoints", "",
            "| Method | Path | Status | In the app's captures | Called by franklinwh-cloud | Checked by |",
            "|---|---|---|---|---|---|"]
    for (method, path), st in sorted(statuses.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        mod = captured.get((method, path))
        test = f"[`{mod}.py`]({EMU}/blob/main/tests/{mod}.py)" if mod else ""
        out.append(f"| {method} | `{path}` | {st} | {'yes' if mod else ''} | "
                   f"{'yes' if path in library else ''} | {test} |")
    out += ["", "## sendMqtt cmdTypes", "",
            "| cmdType | Status | Checked by |", "|---|---|---|"]
    for ty, st in mstat.items():
        mod = mqtt_checked.get(ty)
        test = f"[`{mod}.py`]({EMU}/blob/main/tests/{mod}.py)" if mod else ""
        out.append(f"| {ty} | {st} | {test} |")
    out += ["", "## How each status is decided", "",
            "- **Full:** served, and a test compares the reply's fields with the app's captures.",
            "- **Partial:** served (the emulator answers it), with no field check against a capture.",
            "- **Not implemented (feasible):** franklinwh-cloud calls it and the emulator answers "
            "that it is not emulated yet (listed under `unserved` on the monitor). A method of `?` "
            "means the library source does not say which; neither was served.",
            "",
            "## Sources", "",
            f"- franklinwh-cloud {lib}: [repository]({CL}), [changelog]({CL}/blob/main/CHANGELOG.md), "
            f"[issues]({CL}/issues). Its paths are read from the installed package's source.",
            f"- Emulator: [`cloud.py`]({EMU}/blob/main/src/franklinwh_emulator/cloud.py), "
            f"[`cloud_app.py`]({EMU}/blob/main/src/franklinwh_emulator/cloud_app.py), "
            f"[`cloud_more.py`]({EMU}/blob/main/src/franklinwh_emulator/cloud_more.py), "
            f"[`cloud_installer.py`]({EMU}/blob/main/src/franklinwh_emulator/cloud_installer.py); "
            f"test results in [`tests/results/`]({EMU}/tree/main/tests/results); "
            f"[issues]({EMU}/issues) (Cloud API: {emu_issue(295)}, {emu_issue(316)}).",
            ""]
    return "\n".join(out)


PAGES = {"direct-connect.md": build_dc, "modbus.md": build_modbus, "cloud.md": build_cloud}


def _body(text: str) -> list[str]:
    return [line for line in text.splitlines() if not line.startswith(HEADER)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if a page is out of date")
    args = ap.parse_args(argv)
    stale = []
    for name, build in PAGES.items():
        path, text = OUT / name, build()
        if args.check:
            if not path.exists() or _body(path.read_text()) != _body(text):
                stale.append(name)
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
    if stale:
        print(f"out of date: {', '.join(stale)}; run: .venv/bin/python scripts/compat_matrix.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
