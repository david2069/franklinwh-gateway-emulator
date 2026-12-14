"""#415: the Compatibility Matrix pages match a fresh build from the code and the libraries."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("franklinwh_direct_connect_api.keysets")
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "compat_matrix.py"
spec = importlib.util.spec_from_file_location("compat_matrix", SCRIPT)
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)


def test_pages_are_current():
    assert cm.main(["--check"]) == 0, "run: .venv/bin/python scripts/compat_matrix.py"


def _rows(section, page="direct-connect.md"):
    """(cells, firmware columns) for each row of a section of a page."""
    text = (cm.OUT / page).read_text().split(f"## {section}")[1].split("\n## ")[0]
    lines = [line for line in text.splitlines() if line.startswith("|")]
    head = [c.strip() for c in lines[0].split("|")]
    fws = [(i, h) for i, h in enumerate(head) if h.startswith("V1")]   # (column, firmware)
    return [[c.strip() for c in line.split("|")] for line in lines[2:]], fws


def test_counts_cover_the_whole_catalogue():
    """Every catalogued cmdType has one row, with a status per firmware."""
    from franklinwh_direct_connect_api.catalog import CATALOG
    rows, fws = _rows("Reads")
    assert sorted(int(r[1]) for r in rows) == sorted(CATALOG)
    assert all(r[i] in cm.STATUSES for r in rows for i, _ in fws)


def test_full_reads_are_the_checked_ones():
    """Full is claimed only where the library recorded the read (and test_dc_keysets checks it)."""
    from franklinwh_direct_connect_api import keysets
    data = keysets.load()["firmware"]
    rows, fws = _rows("Reads")
    for r in rows:
        for i, fw_short in fws:
            fw = next(f for f in data if f.startswith(fw_short))
            if r[i] == cm.FULL:
                assert "read" in data[fw]["cmds"].get(r[1], {}), r


def _quirks():
    import json

    import franklinwh_modbus
    return json.loads((Path(franklinwh_modbus.__file__).parent / "firmware_quirks.json").read_text())


def test_modbus_rows_cover_every_behaviour():
    rows, fws = _rows("Behaviours", "modbus.md")
    assert sorted(r[1].strip("`") for r in rows) == sorted(_quirks()["behaviours"])
    assert len(fws) == 3
    assert all(r[i].split(" · ")[0] in (*cm.STATUSES, "—") for r in rows for i, _ in fws)


def test_modbus_full_needs_measured_or_documented():
    """Full is claimed only where the library measured or documented it on that firmware."""
    rows, fws = _rows("Behaviours", "modbus.md")
    for r in rows:
        for i, fw in fws:
            st, _, ev = r[i].partition(" · ")
            if st == cm.FULL:
                assert ev in ("measured", "documented"), (r[1], fw)


def test_cloud_rows_cover_every_served_call():
    """Every call the emulator routes is a row, and Full only where a test checks it against the
    app's captures."""
    from franklinwh_emulator import cloud
    page = (cm.OUT / "cloud.md").read_text()
    rows = [[c.strip() for c in line.split("|")] for line in
            page.split("## Endpoints")[1].split("\n## ")[0].splitlines()[4:] if line.startswith("|")]
    listed = {(r[1], r[2].strip("`")) for r in rows}
    assert {(m, cloud.GATEWAY_ROOT + p) for m, p in cloud.APP_CALLS} <= listed
    assert all(r[3] in cm.STATUSES for r in rows)
    assert all(r[4] == "yes" for r in rows if r[3] == cm.FULL)


def test_17000_dispatch_row_follows_the_block():
    """#427: Full where a V12 profile serves the block and the library measured it; none on V10."""
    rows, fws = _rows("Behaviours", "modbus.md")
    row = next(r for r in rows if r[1] == "`disp_battery_dispatch`")
    status = {fw: row[i].split(" · ")[0] for i, fw in fws}
    assert status == {"V10R01B04D00": "—", "V12R02B60D00": cm.FULL, "V12R02B65D00": cm.FULL}
