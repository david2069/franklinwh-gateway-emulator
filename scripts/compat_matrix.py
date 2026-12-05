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
    (1111, 1): {"note": f"library 0.10.0 `set_wifi` {DC_UNSERVED_ISSUE}"},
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


PAGES = {"direct-connect.md": build_dc}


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
