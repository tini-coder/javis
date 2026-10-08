"""DETERMINISTIC EVAL — content-radar ideas: one run per scan, one row per idea, flag and delete."""

from pathlib import Path

from tini import db
from tini.ops import radar, radar_ideas as ri

REPORT = """# Content Radar - 2026-10-03

## 5 video ideas

### Idea 1
**Title**: Build a plugin that makes you learn
- Why now: 76k views on https://youtu.be/a and 331 stars
- Build angle: build it, measure completion
- Format: long video
- Sources: https://youtu.be/a https://github.com/o/r

### Idea 2
**Title**: Local LLM on 128GB
- Why now: 42k views
- Format: series episode

## Worth watching
Video A - Chan - 100 - https://youtu.be/x

## New repos
o/r - 10 - a repo - https://github.com/o/r
"""

VI = """# Content Radar

## 3 ý tưởng video
### Ý tưởng 1
**Tiêu đề**: Xây MCP server
- Vì sao bây giờ: 11k lượt xem
- Hướng xây dựng: đo precision
"""


def run_titles(payload):
    return [[i["title"] for i in r["ideas"]] for r in payload["runs"]]


def test_parse_splits_ideas_fields_in_order_and_keeps_the_rest_as_notes():
    ideas, notes = ri.parse_report(REPORT)
    assert [i["title"] for i in ideas] == ["Build a plugin that makes you learn", "Local LLM on 128GB"]
    assert [f["label"] for f in ideas[0]["fields"]] == ["Why now", "Build angle", "Format", "Sources"]
    assert ideas[0]["fields"][3]["text"] == "https://youtu.be/a https://github.com/o/r"
    assert ideas[0]["fields"][0]["text"] == "76k views on https://youtu.be/a and 331 stars"   # colons in text survive
    assert notes.startswith("## Worth watching") and "## New repos" in notes and "Idea" not in notes


def test_parse_goes_by_structure_so_another_language_still_splits():
    ideas, notes = ri.parse_report(VI)
    assert [i["title"] for i in ideas] == ["Xây MCP server"]
    assert [f["label"] for f in ideas[0]["fields"]] == ["Vì sao bây giờ", "Hướng xây dựng"]


def test_an_unparseable_report_is_kept_whole_as_notes_and_a_bare_heading_is_the_title():
    ideas, notes = ri.parse_report("just raw signals\n- a\n- b")
    assert ideas == [] and notes == "just raw signals\n- a\n- b"
    ideas, _ = ri.parse_report("## ideas\n### Idea 7\n- Why now: x")
    assert ideas[0]["title"] == "Idea 7" and ideas[0]["fields"][0]["label"] == "Why now"


def test_each_scan_is_its_own_section_newest_first(tmp_path):
    conn = db.connect(tmp_path)
    ri.save_run(conn, REPORT, created_at="2026-10-03 06:00:00")
    ri.save_run(conn, VI, created_at="2026-10-04 07:00:00")
    ri.save_run(conn, REPORT, created_at="2026-10-04 09:30:00")            # a second scan the same day
    payload = ri.page_payload(conn)
    assert [r["created_at"] for r in payload["runs"]] == ["2026-10-04 09:30:00", "2026-10-04 07:00:00", "2026-10-03 06:00:00"]
    assert run_titles(payload)[0] == ["Build a plugin that makes you learn", "Local LLM on 128GB"]
    assert payload["flagged"] == []


def test_flag_pins_an_idea_on_top_and_unflag_returns_it_to_its_scan(tmp_path):
    conn = db.connect(tmp_path)
    ri.save_run(conn, REPORT, created_at="2026-10-03 06:00:00")
    ri.save_run(conn, VI, created_at="2026-10-04 07:00:00")
    old_idea = ri.page_payload(conn)["runs"][1]["ideas"][1]               # "Local LLM", in the older scan
    assert ri.set_flag(conn, old_idea["id"], True)
    payload = ri.page_payload(conn)
    assert [i["title"] for i in payload["flagged"]] == ["Local LLM on 128GB"]
    assert payload["flagged"][0]["run_at"] == "2026-10-03 06:00:00" and payload["flagged"][0]["flagged"] is True
    assert run_titles(payload) == [["Xây MCP server"], ["Build a plugin that makes you learn"]]   # left its section
    assert ri.set_flag(conn, old_idea["id"], False)
    payload = ri.page_payload(conn)
    assert payload["flagged"] == [] and run_titles(payload)[1] == ["Build a plugin that makes you learn", "Local LLM on 128GB"]


def test_most_recently_flagged_is_first(tmp_path):
    conn = db.connect(tmp_path)
    ri.save_run(conn, REPORT)
    first, second = [i["id"] for i in ri.page_payload(conn)["runs"][0]["ideas"]]
    ri.set_flag(conn, first, True)
    conn.execute("UPDATE radar_ideas SET flagged_at = '2000-01-01 00:00:00' WHERE id = ?", (first,))
    ri.set_flag(conn, second, True)
    assert [i["id"] for i in ri.page_payload(conn)["flagged"]] == [second, first]


def test_delete_removes_the_idea_and_an_emptied_scan_disappears_but_an_unparsed_one_stays(tmp_path):
    conn = db.connect(tmp_path)
    ri.save_run(conn, VI, created_at="2026-10-03 06:00:00")
    ri.save_run(conn, "raw signals only", created_at="2026-10-04 06:00:00")
    only = ri.page_payload(conn)["runs"][1]["ideas"][0]["id"]
    assert ri.delete_idea(conn, only) is True and ri.delete_idea(conn, only) is False
    payload = ri.page_payload(conn)
    assert [r["created_at"] for r in payload["runs"]] == ["2026-10-04 06:00:00"]     # emptied scan is gone
    assert payload["runs"][0]["ideas"] == [] and payload["runs"][0]["notes"] == "raw signals only"
    assert ri.set_flag(conn, 9999, True) is False


def test_legacy_reports_are_imported_once_and_never_duplicate_a_live_scan(tmp_path):
    folder = tmp_path / "radar"
    folder.mkdir()
    (folder / "2026-10-01.md").write_text(REPORT)
    (folder / "2026-10-03.md").write_text(VI)
    (folder / "raw-2026-10-03.json").write_text("{}")
    conn = db.connect(tmp_path)
    ri.save_run(conn, REPORT, created_at="2026-10-03 08:00:00")             # a live scan already covers the 3rd
    assert ri.import_legacy(conn, tmp_path) == 1                              # only 10-01 is new
    assert ri.import_legacy(conn, tmp_path) == 0
    runs = ri.page_payload(conn)["runs"]
    assert len(runs) == 2
    assert [r["created_at"] for r in runs] == ["2026-10-03 08:00:00", "2026-10-01 00:00:00"]   # day from the file name
    assert ri.import_legacy(conn, tmp_path / "missing") == 0


def test_draft_and_store_writes_the_file_and_each_scan_adds_a_run(tmp_path):
    conn = db.connect(tmp_path)
    radar.draft_and_store(tmp_path, {"report": REPORT})
    radar.draft_and_store(tmp_path, {"report": REPORT})
    assert len(ri.page_payload(conn)["runs"]) == 2                           # same day, two sections
    assert (tmp_path / "radar").glob("????-??-??.md")
    assert radar.draft_and_store(tmp_path, {"report": ""}).endswith(".md")   # nothing to store, no run
    assert len(ri.page_payload(conn)["runs"]) == 2


def test_page_and_routes_are_wired():
    root = Path(__file__).resolve().parents[2] / "tini" / "ops"
    js = (root / "static" / "js" / "radar.js").read_text()
    dashboard = (root / "dashboard.py").read_text()
    assert "radarIdeaAction" in js and 'fetch("/api/radar/idea"' in js and '"unflag" : "flag"' in js and "'delete'" in js
    assert '"/api/radar/idea": "settings.write"' in dashboard and 'self.path == "/api/radar/idea"' in dashboard
    assert "radar_ideas.import_legacy" in dashboard and "radar_ideas.page_payload" in dashboard


LIST_REPORT = """# Content Radar - 2026-10-04

## 5 video ideas
- **Tiêu đề:** Xây dựng Mod Claude Code để tự động hoá trò chơi  
  - Why now: universal-modder đạt 2791 stars, HN có 220 điểm https://news.ycombinator.com/item?id=1  
  - Build angle: cài universal-modder, tạo một mod đơn giản, đo thời gian  
  - Format: video dài (khoảng 20-30 phút)  
  - Sources: https://github.com/o/r https://youtu.be/x  

- **Tiêu đề:** Tạo Bot CS khách hàng bằng Hermes Agent
  - Why now: video có 46.725 lượt xem
    và một dòng nối tiếp
  - Format: tập phim series

## Worth watching
- Every Size Local AI - Tina - 586561 - https://youtu.be/r
- Another video - Chan - 100 - https://youtu.be/s

## New repos
- o/r - 10 - a repo - https://github.com/o/r
"""


def test_list_layout_one_idea_per_top_level_item_with_indented_fields():
    ideas, notes = ri.parse_report(LIST_REPORT)
    assert [i["title"] for i in ideas] == ["Xây dựng Mod Claude Code để tự động hoá trò chơi",
                                           "Tạo Bot CS khách hàng bằng Hermes Agent"]
    assert [f["label"] for f in ideas[0]["fields"]] == ["Why now", "Build angle", "Format", "Sources"]
    assert ideas[0]["fields"][0]["text"] == "universal-modder đạt 2791 stars, HN có 220 điểm https://news.ycombinator.com/item?id=1"
    assert ideas[1]["fields"][0]["text"] == "video có 46.725 lượt xem và một dòng nối tiếp"      # continuation joins
    assert notes.startswith("## Worth watching") and "Tina" in notes and "Hermes" not in notes


def test_numbered_and_plain_bold_titles_also_split():
    ideas, _ = ri.parse_report("## Ideas\n1. **Learn MCP in a day**\n   - Why now: x\n2. **Build a CRM bot**\n   - Why now: y\n")
    assert [i["title"] for i in ideas] == ["Learn MCP in a day", "Build a CRM bot"]
    assert ideas[1]["fields"] == [{"label": "Why now", "text": "y"}]


def test_a_later_list_of_repos_is_never_mistaken_for_ideas():
    ideas, notes = ri.parse_report("## 5 video ideas\njust a paragraph, no list\n\n## New repos\n- a/b - 10 - desc\n- c/d - 5 - desc\n")
    assert ideas == [] and "New repos" in notes                                  # kept whole instead of guessed


def test_a_stored_run_with_an_old_unparsed_layout_is_split_in_place(tmp_path):
    conn = db.connect(tmp_path)
    run_id = conn.execute("INSERT INTO radar_runs (created_at, notes_md, idea_count) VALUES ('2026-10-04 18:24:16', ?, 0)",
                          (LIST_REPORT,)).lastrowid
    conn.commit()
    assert [len(r["ideas"]) for r in ri.page_payload(conn)["runs"]] == [0]       # one blob, as the user saw
    assert ri.reparse_unparsed(conn) == 1 and ri.reparse_unparsed(conn) == 0     # fixed once, then a no-op
    run = ri.page_payload(conn)["runs"][0]
    assert run["id"] == run_id and len(run["ideas"]) == 2
    assert run["notes"].startswith("## Worth watching") and "Hermes" not in run["notes"]
    ri.delete_idea(conn, run["ideas"][0]["id"])
    assert ri.reparse_unparsed(conn) == 0                                        # a deleted idea does not come back


def test_the_prompt_asks_for_the_shape_the_parser_reads():
    from tini.graph.workflows.radar import REPORT_PROMPT
    filled = REPORT_PROMPT.format(topics="t", language="Vietnamese", today="2026-10-05",
                                  own_text="o", yt_text="y", hn_text="h", gh_text="g")
    assert "### Idea 1" in filled and "**Title**:" in filled and "- Why now:" in filled
    assert "do not use a\nbulleted or numbered list" in filled
    # the template itself, with the placeholders filled in, must split into ideas
    sample = ("## 5 video ideas\n\n### Idea 1\n**Title**: T1\n- Why now: a\n- Build angle: b\n- Format: c\n- Sources: d\n\n"
              "### Idea 2\n**Title**: T2\n- Why now: a\n\n## Worth watching\nx\n")
    ideas, notes = ri.parse_report(sample)
    assert [i["title"] for i in ideas] == ["T1", "T2"] and notes.startswith("## Worth watching")
