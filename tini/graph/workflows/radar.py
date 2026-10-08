"""The content radar — what should I make a video about today?

A creator's version of the morning gather. Same four-scans-then-one-call shape,
different sources:

    START ─┬─ scan_youtube ─┐   videos uploaded this week in your niche
           ├─ scan_hn      ─┤   Hacker News stories from the last 48h
           ├─ scan_github  ─┼─► synthesize ──router──► draft_report → END
           └─ scan_channel ─┘   your own recent titles (so ideas don't repeat)
                                                  └── quiet ───────► END

It obeys the same two rules as gather.py, for the same reasons:

1. IT PROPOSES, IT NEVER ACTS. One bare model call with NO tools parameter;
   the only write is a markdown file for a human to read.
2. EVERY BRANCH CATCHES ITS OWN FAILURE. YouTube rate-limits, HN goes down,
   yt-dlp isn't installed — the report still ships, minus that source. Unlike
   gather, the model call degrades too: on a quota error the raw signals are
   written instead (see fallback_report).

The pure scorers below (rank_*) are plain functions so the evals can pin the
ranking without a network.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from tini.graph.engine import END, START, Graph, Node
from tini.graph.workflows.gather import _safe

SCAN_KEYS = {
    "scan_youtube": ("yt_text", "yt_count"),
    "scan_hn": ("hn_text", "hn_count"),
    "scan_github": ("gh_text", "gh_count"),
    "scan_channel": ("own_text",),
}

REPORT_PROMPT = """You are a content strategist for a YouTube channel.
Channel niche: {topics}
Write the report in {language}.

WHAT THE CHANNEL ALREADY MADE (do not repeat these topics):
{own_text}

YOUTUBE VIDEOS UPLOADED THIS WEEK IN THE NICHE (views, title, channel, link):
{yt_text}

HACKER NEWS, LAST 48 HOURS (points, title, link):
{hn_text}

NEW GITHUB REPOS THIS WEEK (stars, repo, description, link):
{gh_text}

Write a markdown report titled "# Content Radar - {today}":

## 5 video ideas
Write each idea in EXACTLY this shape (the dashboard splits the report on it, so do not use a
bulleted or numbered list for the ideas themselves, and put nothing between the ideas):

### Idea 1
**Title**: <a specific video title>
- Why now: <the signal, with its numbers (views / points / stars)>
- Build angle: <what gets built on camera and what result gets measured>
- Format: <long video, series episode, or Short>
- Sources: <2-3 links taken from the data above>

### Idea 2
(the same four lines, and so on up to Idea 5)

## Worth watching
The 5 strongest videos from the data above: title - channel - views - link.

## New repos
3-5 repos: name - stars - one line - link.

Rules: a topic is strong when it appears in two or more sources. Prefer a hands-on
build with a measured result over a news recap. Every claim needs a link from
the data above, written as a bare URL (no brackets around it); never invent a
link or a number. No emojis. If a source says
"unavailable", mention it in one line at the end.

LANGUAGE: write the whole report - title, headings, labels and every sentence -
in {language}. Keep video titles, repo names and links as they are. Translate the words only:
keep the markdown shape of the ideas (the "### Idea N" heading, the **Title**: line and the
"- label: text" bullets) exactly as shown."""


# --- pure ranking: what goes into the prompt -------------------------------

def rank_videos(videos: list[dict], limit: int = 30) -> list[dict]:
    """Dedupe by url (one video matches several queries), sort by views.
    Unknown view counts (live streams, premieres) sort last, not first."""
    by_url = {v["url"]: v for v in videos}
    return sorted(by_url.values(), key=lambda v: v.get("views") or 0, reverse=True)[:limit]


def rank_stories(stories: list[dict], limit: int = 20) -> list[dict]:
    """Dedupe by HN id, sort by points."""
    by_id = {s["id"]: s for s in stories}
    return sorted(by_id.values(), key=lambda s: s["points"], reverse=True)[:limit]


def rank_repos(repos: list[dict], limit: int = 15) -> list[dict]:
    """Dedupe by full name, sort by stars."""
    by_name = {r["repo"]: r for r in repos}
    return sorted(by_name.values(), key=lambda r: r["stars"], reverse=True)[:limit]


def fallback_report(state: dict, reason: str, today: str) -> str:
    """The report when the model call fails (quota, outage, bad key).

    The scans already did the expensive, slow part; throwing their output away
    because the last step failed would leave the creator with nothing at 6am.
    So the raw signals ship as-is, with the reason on top."""
    return "\n\n".join([
        f"# Content Radar - {today}",
        f"> The model could not write ideas today ({reason}). Raw signals below.",
        "## YouTube this week\n" + (state.get("yt_text") or "(none)"),
        "## Hacker News, 48h\n" + (state.get("hn_text") or "(none)"),
        "## New GitHub repos\n" + (state.get("gh_text") or "(none)"),
    ])


def _synthesize_or_fallback(synth_fn: Callable[[dict], str], state: dict) -> dict:
    try:
        report = synth_fn(state)
        if not (report or "").strip():
            # Reasoning models can spend the whole token budget thinking and
            # return no text; an empty file would overwrite the day's report.
            raise RuntimeError("model returned no text")
        return {"report": report}
    except Exception as exc:  # noqa: BLE001 — degrade to raw signals, never to nothing
        reason = f"{type(exc).__name__}: {str(exc)[:160]}"
        return {"report": fallback_report(state, reason, date.today().isoformat()),
                "synth_error": reason}


def has_signal(state: dict) -> str:
    """The router: code over counts, never the model's prose (see gather.py)."""
    if state.get("yt_count") or state.get("hn_count") or state.get("gh_count"):
        return "propose"
    return "quiet"


def build_radar_graph(*, youtube_fn: Callable[[], dict],
                      hn_fn: Callable[[], dict],
                      github_fn: Callable[[], dict],
                      channel_fn: Callable[[], str],
                      synth_fn: Callable[[dict], str],
                      draft_fn: Callable[[dict], str]) -> Graph:
    """Callables injected so evals can script them and tini/ops/radar.py can
    bind the real network calls."""
    g = Graph("radar")

    g.add_node(Node("scan_youtube", lambda s: _safe(
        youtube_fn, {"yt_text": "", "yt_count": 0}), kind="tool"))
    g.add_node(Node("scan_hn", lambda s: _safe(
        hn_fn, {"hn_text": "", "hn_count": 0}), kind="tool"))
    g.add_node(Node("scan_github", lambda s: _safe(
        github_fn, {"gh_text": "", "gh_count": 0}), kind="tool"))
    g.add_node(Node("scan_channel", lambda s: _safe(
        lambda: {"own_text": channel_fn()}, {"own_text": ""}), kind="tool"))

    # The model call degrades to the raw signals rather than to nothing.
    g.add_node(Node("synthesize", lambda s: _synthesize_or_fallback(synth_fn, s), kind="llm"))
    g.add_node(Node("draft_report", lambda s: {"draft_path": draft_fn(s)}, kind="tool"))

    for scan in SCAN_KEYS:
        g.add_edge(START, scan)
        g.add_edge(scan, "synthesize")
    g.add_router("synthesize", has_signal, {"propose": "draft_report", "quiet": END})
    g.add_edge("draft_report", END)
    return g
