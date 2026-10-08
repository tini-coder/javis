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
    assert run('[rtMoney(450), rtMoney(299000), rtMoney(1200000), rtMoney(2000000), rtMoney(43668000), rtMoney(2300000000)]') == \
        ["450", "299k", "1,2tr", "2tr", "43,7tr", "2,3tỷ"]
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
    assert "RT_DOTS_BELOW = 40" in code and "vis.length < RT_DOTS_BELOW" in code
    assert "r.thresholds ? r.thresholds.due : 1" in code, "the due line comes from the payload, not a second copy of the rule"
    contacts = (SRC / "contacts.js").read_text(encoding="utf-8")
    assert "/api/crm/contacts?" in contacts and contacts.count("fetch(\"/api/crm/contacts?") == 1, "one request feeds table and chart"
    assert "rowsOnly" in contacts, "searching re-sends rows only"


# ---- the window, the quick filters and the selection

POINTS = ("[{id:1,ratio:.2,lifetime:1e6,status:'on_time'},{id:2,ratio:.6,lifetime:3e6,status:'on_time'},"
          "{id:3,ratio:1.1,lifetime:2e6,status:'due'},{id:4,ratio:1.4,lifetime:8e6,status:'drifting'},"
          "{id:5,ratio:3.9,lifetime:5e7,status:'drifting'},{id:6,ratio:2.0,lifetime:9e5,status:'drifting'}]")


def test_the_over_threshold_is_a_round_number_near_the_top_quarter():
    assert run("[rtNiceFloor(12.3e6), rtNiceFloor(27e6), rtNiceFloor(60e6), rtNiceFloor(1e6), rtNiceFloor(999)]") == [1e7, 2e7, 5e7, 1e6, 500]
    assert run(f"rtOverThreshold({POINTS})") == 5e6      # sorted lifetimes 0.9,1,2,3,8,50 (million): index 4 is 8e6 -> 5e6


def test_a_quick_filter_frames_exactly_its_group_and_past_due_starts_at_the_due_line():
    d = run(f"rtFilterDomain({POINTS}, 'past_due', 5e6, 1.0)")
    assert d["x0"] == 1.0 and d["x1"] == 2.5 and d["y0"] == pytest.approx(0.9e6 * 0.8) and d["y1"] == pytest.approx(5e7 * 1.25)
    over = run(f"rtFilterDomain({POINTS}, 'past_due_over', 5e6, 1.0)")
    assert over["y0"] == 5e6, "'over N' starts the vertical axis at N"
    assert run(f"rtFilterDomain([{{id:1,ratio:.2,lifetime:1e6,status:'on_time'}}], 'past_due', 5e6, 1.0)") is None


def test_the_selection_is_whoever_is_inside_the_window_and_matches_the_filter():
    ids = run(f"rtStats(rtVisible({POINTS}, rtFullDomain({POINTS}), null, 0)).ids")
    assert ids == [1, 2, 3, 4, 5, 6]
    late = run(f"rtStats(rtVisible({POINTS}, rtFullDomain({POINTS}), 'past_due', 0))")
    assert late["ids"] == [3, 4, 5, 6] and late["late"] == 4 and late["lifetime"] == 2e6 + 8e6 + 5e7 + 9e5
    boxed = run(f"rtStats(rtVisible({POINTS}, {{x0:.5, x1:1.5, y0:1e6, y1:1e7}}, null, 0))")
    assert boxed["ids"] == [2, 3, 4], "ratio .2 is left of the window and 5e7 is above it; edges are inclusive"
    edge = run(f"rtInDomain({POINTS}[4], {{x0:2.4, x1:2.5, y0:1e6, y1:1e9}})")
    assert edge is True, "contacts beyond 2.5x are drawn on the right edge, so a window that includes the edge includes them"


def test_pointer_positions_map_back_to_the_data_they_were_drawn_from():
    out = run("(() => { const s = rtScale(" + POINTS + ", {x0:0.5,x1:1.5,y0:1e6,y1:1e8});"
              " return [s.unx(s.x(1.2)), s.uny(s.y(2e7)), s.x(0.5), s.x(1.5)]; })()")
    assert out[0] == pytest.approx(1.2) and out[1] == pytest.approx(2e7, rel=1e-9) and out[3] > out[2]


def test_the_axis_labels_follow_the_window():
    assert run("[0, 1, 2, 2.5, 0.25, 1.5].map(rtXLabel)") == ["Vừa trả", "Đến hạn", "Gấp đôi chu kỳ", "2,5 lần trở lên", "25% chu kỳ", "1,5 lần chu kỳ"]
    full = run("rtXTicks({x0:0, x1:2.5})")
    assert full[0] == 0 and full[-1] == 2.5 and 1 in full and 2 in full
    from_due = run("rtXTicks({x0:1, x1:2.5})")
    assert from_due[0] == 1 and from_due[-1] == 2.5 and len(from_due) >= 3
    zoomed = run("rtXTicks({x0:0, x1:0.25}).map(rtXLabel)")
    assert zoomed[0] == "Vừa trả" and zoomed[-1] == "25% chu kỳ"
    assert run("rtXTicks({x0:0.31, x1:0.74}).map(rtXLabel)")[0] == "31% chu kỳ"


def test_the_legend_shows_only_the_groups_on_screen_and_drag_wiring_exists():
    code = (SRC / "retention.js").read_text(encoding="utf-8")
    assert "rtLegendHTML(cur.marks)" in code and "RT_MIN_DRAG" in code and "onmousedown=\"rtBrushStart(event)\"" in code
    assert "rt-avatar-hit" in code and "crmOpenDrawer(${a.id})" in code, "chart avatars open the drawer"
    contacts = (SRC / "contacts.js").read_text(encoding="utf-8")
    assert "rtState.onChange = crmRetentionChanged" in contacts and "/api/crm/contacts/rows" in contacts
    assert "token !== crmSelToken" in contacts, "a stale selection reply must not overwrite a newer one"


# ---- zoom as a glide, bins that know their members, hover and click

def test_the_window_glides_between_two_windows_and_lands_exactly():
    a, b = "{x0:0,x1:2.5,y0:1e5,y1:1e9}", "{x0:0.5,x1:1.5,y0:1e7,y1:1e8}"
    start, mid, end = (run(f"rtLerpDomain({a}, {b}, {t})") for t in (0, 0.5, 1))
    assert start == {"x0": 0, "x1": 2.5, "y0": pytest.approx(1e5), "y1": pytest.approx(1e9)}
    assert end == {"x0": 0.5, "x1": 1.5, "y0": pytest.approx(1e7), "y1": pytest.approx(1e8)}
    assert mid["x0"] == 0.25 and mid["x1"] == 2.0, "x moves linearly"
    assert mid["y0"] == pytest.approx(1e6) and mid["y1"] == pytest.approx(10 ** 8.5), "y moves on its log scale, evenly per decade"
    assert run("[rtEase(0), rtEase(1), rtEase(0.5)]") == [0, 1, 0.5]
    assert run(f"rtSameDomain({a}, {a})") is True and run(f"rtSameDomain({a}, {b})") is False


def test_a_hexagon_remembers_who_is_in_it_so_it_can_be_described_and_picked():
    pts = ("[{id:7,ratio:.2,lifetime:1e6,status:'on_time'},{id:8,ratio:.2,lifetime:1e6,status:'drifting'},"
           "{id:9,ratio:2,lifetime:5e7,status:'due'}]")
    bins = run(f"(() => {{ const p = {pts}; return rtHexbin(p, rtScale(p), 11); }})()")
    pair = max(bins, key=lambda b: b["count"])
    assert sorted(pair["ids"]) == [7, 8] and pair["lifetime"] == 2e6 and pair["late"] == 1
    assert len({b["key"] for b in bins}) == len(bins), "each bin has its own key"


def test_hover_click_zoom_and_avatars_are_wired_to_what_is_under_the_pointer():
    code = (SRC / "retention.js").read_text(encoding="utf-8")
    assert 'data-i="${i}"' in code and 'data-id="${p.id}"' in code, "hexagons and dots carry what they stand for"
    assert 'onmousemove="rtHover(event)"' in code and "Bấm để chọn nhóm này" in code and "Bấm để xem chi tiết" in code
    assert "if (bin.count === 1) { crmOpenDrawer(bin.ids[0]); return; }" in code, "a single contact opens the drawer, a group becomes the selection"
    assert "rtState.pick = {key: bin.key, ids: bin.ids}" in code
    assert "rtLerpDomain(from, to, rtEase(p))" in code and "setTimeout(finish, RT_ANIM_MS + 120)" in code, "it glides, and still lands when frames are paused"
    assert "(rtState.avatars || r.avatars || [])" in code, "avatars come from the selection, not only the richest overall"
    contacts = (SRC / "contacts.js").read_text(encoding="utf-8")
    assert "rtState.avatars = (data.contacts || []).slice(0, 6)" in contacts and "rtState.needNames = crmNeedNames" in contacts
    assert "rtAnimateToCurrent();" in contacts
