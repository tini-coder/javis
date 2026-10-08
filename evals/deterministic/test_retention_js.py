"""DETERMINISTIC EVAL — the chart maths in js/retention.js, run in Node (skipped without it)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run(expression: str):
    """Evaluate an expression against the pure half of retention.js."""
    code = (SRC / "retention.js").read_text(encoding="utf-8")
    pure = code[: code.index("// ---- drawing")]
    out = subprocess.run(["node", "-e", f"{pure}\nconsole.log(JSON.stringify({expression}))"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_money_initials_and_dates_read_the_vietnamese_way():
    assert run('[rtMoney(450), rtMoney(299000), rtMoney(1200000), rtMoney(2000000), rtMoney(43668000)]') == \
        ["450", "299k", "1,2tr", "2tr", "43,7tr"]
    assert run('[rtInitials("Phan Quốc Phúc"), rtInitials("An"), rtInitials("")]') == ["QP", "A", "?"]
    assert run('rtDate("2026-10-08T00:00:00")') == "08/10/2026"


def test_the_scale_puts_the_due_line_at_two_fifths_and_clamps_the_rest():
    s = "const s = rtScale([{lifetime: 600000}, {lifetime: 90000000}]);"
    xs = run(f"(() => {{ {s} return [s.x(0), s.x(1), s.x(2.5), s.x(9), s.x(-1)]; }})()")
    left, due, right = xs[0], xs[1], xs[2]
    assert xs[3] == right and xs[4] == left, "beyond 2.5x and below 0 stay on the edges"
    assert abs((due - left) / (right - left) - 0.4) < 1e-9
    ys = run(f"(() => {{ {s} return [s.y(600000), s.y(90000000), s.y(1), s.y(1e12)]; }})()")
    assert ys[1] < ys[0], "richer contacts sit higher"
    assert ys[2] >= ys[0] and ys[3] <= ys[1], "values outside the domain are clamped, not drawn off the chart"


def test_hexbin_keeps_every_contact_and_calls_a_bin_late_by_majority():
    pts = ("[{ratio:.2,lifetime:1e6,status:'on_time'},{ratio:.2,lifetime:1e6,status:'on_time'},"
           "{ratio:.2,lifetime:1e6,status:'drifting'},{ratio:2,lifetime:5e7,status:'drifting'},{ratio:2,lifetime:5e7,status:'due'}]")
    bins = run(f"(() => {{ const p = {pts}; return rtHexbin(p, rtScale(p), 11); }})()")
    assert sum(b["count"] for b in bins) == 5
    by_count = sorted(bins, key=lambda b: -b["count"])
    assert [b["count"] for b in by_count] == [3, 2] and by_count[0]["isLate"] is False and by_count[1]["isLate"] is True


def test_a_hexagon_has_six_corners_around_its_centre():
    pts = run("rtHexPoints(100, 100, 10)").split(" ")
    assert len(pts) == 6
    for corner in pts:
        x, y = map(float, corner.split(","))
        assert abs(((x - 100) ** 2 + (y - 100) ** 2) ** 0.5 - 10) < 0.1


def test_few_contacts_draw_dots_and_the_block_reads_the_server_thresholds():
    code = (SRC / "retention.js").read_text(encoding="utf-8")
    assert "RT_DOTS_BELOW = 40" in code and "pts.length < RT_DOTS_BELOW" in code
    assert "r.thresholds ? r.thresholds.due : 1" in code, "the due line comes from the payload, not a second copy of the rule"
    contacts = (SRC / "contacts.js").read_text(encoding="utf-8")
    assert "/api/crm/contacts?" in contacts and contacts.count("fetch(\"/api/crm/contacts?") == 1, "one request feeds table and chart"
    assert "rowsOnly" in contacts, "searching re-sends rows only"
