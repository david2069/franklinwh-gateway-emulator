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


def _rows(section):
    """(cells, firmware columns) for each row of a section of the Direct Connect page."""
    text = (cm.OUT / "direct-connect.md").read_text().split(f"## {section}")[1].split("\n## ")[0]
    lines = [line for line in text.splitlines() if line.startswith("|")]
    head = [c.strip() for c in lines[0].split("|")]
    fws = [h for h in head if h.startswith("V12")]
    return [[c.strip() for c in line.split("|")] for line in lines[2:]], fws


def test_counts_cover_the_whole_catalogue():
    """Every catalogued cmdType has one row, with a status per firmware."""
    from franklinwh_direct_connect_api.catalog import CATALOG
    rows, fws = _rows("Reads")
    assert sorted(int(r[1]) for r in rows) == sorted(CATALOG)
    assert all(r[4 + i] in cm.STATUSES for r in rows for i in range(len(fws)))


def test_full_reads_are_the_checked_ones():
    """Full is claimed only where the library recorded the read (and test_dc_keysets checks it)."""
    from franklinwh_direct_connect_api import keysets
    data = keysets.load()["firmware"]
    rows, fws = _rows("Reads")
    for r in rows:
        for i, fw_short in enumerate(fws):
            fw = next(f for f in data if f.startswith(fw_short))
            if r[4 + i] == cm.FULL:
                assert "read" in data[fw]["cmds"].get(r[1], {}), r
