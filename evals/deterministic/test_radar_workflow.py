"""DETERMINISTIC EVAL — the content radar: fails open, never acts, stays in its folder.

Everything here runs offline: injected callables, no model, no network, no yt-dlp.
"""

from __future__ import annotations

import inspect
from datetime import date

from tini.graph import run_graph
from tini.graph.workflows import radar as radar_workflow
from tini.graph.workflows.radar import (
    SCAN_KEYS,
    build_radar_graph,
    has_signal,
    rank_repos,
    rank_stories,
    rank_videos,
)
from tini.ops import radar as radar_ops


def _graph(**overrides):
    base = {
        "youtube_fn": lambda: {"yt_text": "v", "yt_count": 3},
        "hn_fn": lambda: {"hn_text": "h", "hn_count": 2},
        "github_fn": lambda: {"gh_text": "g", "gh_count": 1},
        "channel_fn": lambda: "my old titles",
        "synth_fn": lambda s: "REPORT",
        "draft_fn": lambda s: "/tmp/radar.md",
    }
    base.update(overrides)
    return build_radar_graph(**base)


def test_happy_path_drafts_the_report():
    state = run_graph(_graph(), {})
    assert state["report"] == "REPORT"
    assert state["draft_path"] == "/tmp/radar.md"


def test_one_dead_source_still_yields_a_report():
    """yt-dlp missing or YouTube rate-limiting must not silence the morning report."""
    def boom():
        raise RuntimeError("yt-dlp not on PATH")

    seen = {}
    state = run_graph(_graph(youtube_fn=boom,
                             synth_fn=lambda s: (seen.update(s), "REPORT")[-1]), {})
    assert state.get("draft_path") == "/tmp/radar.md"
    assert "unavailable" in seen["yt_text"] and "yt-dlp" in seen["yt_text"], (
        "the model must be told the source died, not handed an empty string")


def test_model_failure_still_writes_the_raw_signals():
    """Live bug: an OpenRouter free-tier 429 at the synthesize step produced no
    file at all, throwing away a minute of scans. It must degrade, not vanish."""
    def quota(_state):
        raise RuntimeError("429 rate limit exceeded")

    written = {}
    state = run_graph(_graph(synth_fn=quota,
                             draft_fn=lambda s: (written.update(s), "/tmp/r.md")[-1]), {})
    assert state["draft_path"] == "/tmp/r.md"
    assert "429" in state["synth_error"]
    for raw in ("v", "h", "g"):
        assert raw in written["report"]


def test_empty_model_text_falls_back_to_raw_signals():
    """Live bug: a reasoning model spent its whole budget thinking, returned no
    text, and the empty report overwrote that day's file."""
    state = run_graph(_graph(synth_fn=lambda s: "  "), {})
    assert "no text" in state["synth_error"]
    assert "Raw signals below" in state["report"]


def test_quiet_when_every_source_is_empty():
    empty = {"youtube_fn": lambda: {"yt_text": "", "yt_count": 0},
             "hn_fn": lambda: {"hn_text": "", "hn_count": 0},
             "github_fn": lambda: {"gh_text": "", "gh_count": 0}}
    state = run_graph(_graph(**empty), {})
    assert "draft_path" not in state
    assert has_signal({"hn_count": 1}) == "propose"


def test_scan_nodes_write_disjoint_keys():
    seen: set[str] = set()
    for node, keys in SCAN_KEYS.items():
        assert not seen & set(keys), f"{node} reuses a key another parallel scan writes"
        seen |= set(keys)


def test_the_radar_cannot_act():
    """Propose-never-act, checked on the source: no tool-using machinery, and
    the one model call passes no tools."""
    for module in (radar_workflow, radar_ops):
        src = inspect.getsource(module)
        for banned in ("agent_node", "run_loop", "ToolRegistry", "tools="):
            assert banned not in src, f"{module.__name__} uses {banned}"


def test_ranking_dedupes_and_sorts():
    videos = [{"url": "a", "views": 5}, {"url": "b", "views": None},
              {"url": "a", "views": 5}, {"url": "c", "views": 90}]
    assert [v["url"] for v in rank_videos(videos)] == ["c", "a", "b"]
    stories = [{"id": "1", "points": 30}, {"id": "2", "points": 200}, {"id": "1", "points": 30}]
    assert [s["id"] for s in rank_stories(stories)] == ["2", "1"]
    repos = [{"repo": "x/y", "stars": 10}, {"repo": "x/z", "stars": 900}, {"repo": "x/y", "stars": 10}]
    assert [r["repo"] for r in rank_repos(repos, limit=1)] == ["x/z"]


def test_report_is_a_dated_markdown_file_under_radar(tmp_path):
    path = radar_ops.draft_report(tmp_path, {"report": "# hi"}, day=date(2026, 10, 3))
    assert path.endswith("radar/2026-10-03.md")
    assert (tmp_path / "radar" / "2026-10-03.md").read_text() == "# hi\n"


def test_missing_yt_dlp_raises_instead_of_reporting_nothing(monkeypatch):
    """An empty list would read as 'nothing happened in your niche'. It must raise
    so _safe turns it into honest 'unavailable' text."""
    monkeypatch.setattr(radar_ops.shutil, "which", lambda name: None)
    try:
        radar_ops._yt_dlp("https://youtube.com", 1)
    except RuntimeError as exc:
        assert "yt-dlp" in str(exc)
    else:
        raise AssertionError("missing yt-dlp returned silently")
