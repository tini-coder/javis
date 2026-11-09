"""`tini radar` — a daily content-idea report for a YouTube creator.

    0 6 * * *  cd ~/tini-agent && make radar

Binds the pure workflow in tini/graph/workflows/radar.py to real sources. All
four are key-free: YouTube search and your channel's uploads through the
`yt-dlp` binary (if it is on PATH; otherwise that scan says so and the report
ships without it), Hacker News through the public Algolia API, and GitHub
through its unauthenticated search API.

Configure in .env (all optional):

    TINI_RADAR_CHANNEL=https://www.youtube.com/@yourChannel
    TINI_RADAR_TOPICS=claude code, ai agent harness, mcp server, local llm
    TINI_RADAR_LANGUAGE=Vietnamese

The report lands in .tini/radar/YYYY-MM-DD.md. Nothing here can act: the scans
are reads, the synthesis is one model call with no tools.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from rich.console import Console

from tini import tenancy
from tini.app import Tini
from tini.ops import radar_ideas
from tini.graph import run_graph
from tini.graph.workflows.radar import (
    REPORT_PROMPT,
    build_radar_graph,
    rank_repos,
    rank_stories,
    rank_videos,
)

DEFAULT_TOPICS = "claude code, ai agent harness, mcp server, ai engineer, llm evals, local llm"
YT_THIS_WEEK = "EgIIAw%253D%253D"  # YouTube's own search filter: upload date = this week
UA = {"User-Agent": "tini-radar/1.0"}


def _topics() -> list[str]:
    raw = os.environ.get("TINI_RADAR_TOPICS") or DEFAULT_TOPICS
    return [t.strip() for t in raw.split(",") if t.strip()]


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def _yt_dlp(url: str, n: int) -> list[dict]:
    """Flat listing through yt-dlp. Raises when the binary is missing so the
    scan's _safe wrapper reports it, instead of an empty list that reads as
    "nothing happened in your niche this week"."""
    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp not on PATH (pip install yt-dlp)")
    out = subprocess.run(
        ["yt-dlp", "--flat-playlist", "--playlist-end", str(n), "--print",
         "%(title)s\t%(channel)s\t%(view_count)s\t%(id)s", url],
        capture_output=True, text=True, timeout=120, check=False)
    rows = []
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 4:
            title, channel, views, vid = parts
            rows.append({"title": title, "channel": channel,
                         "views": int(views) if views.isdigit() else None,
                         "url": f"https://youtu.be/{vid}"})
    return rows


def _youtube() -> dict:
    videos = []
    for q in _topics():
        url = ("https://www.youtube.com/results?search_query="
               + urllib.parse.quote_plus(q) + "&sp=" + YT_THIS_WEEK)
        videos += _yt_dlp(url, 8)
    ranked = rank_videos(videos)
    text = "\n".join(f"{v['views'] or '?'} | {v['title']} | {v['channel']} | {v['url']}"
                     for v in ranked)
    return {"yt_text": text or "(none)", "yt_count": len(ranked)}


def _hn() -> dict:
    since = int(time.time()) - 2 * 86400
    stories = []
    for q in _topics():
        qs = urllib.parse.urlencode({"query": q, "tags": "story",
                                     "numericFilters": f"created_at_i>{since},points>20"})
        for h in _get_json("https://hn.algolia.com/api/v1/search?" + qs)["hits"]:
            stories.append({"id": h["objectID"], "title": h["title"], "points": h["points"],
                            "url": f"https://news.ycombinator.com/item?id={h['objectID']}"})
    ranked = rank_stories(stories)
    text = "\n".join(f"{s['points']} | {s['title']} | {s['url']}" for s in ranked)
    return {"hn_text": text or "(none)", "hn_count": len(ranked)}


def _github() -> dict:
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    repos = []
    # Unauthenticated search allows 10 requests a minute — three topics is plenty.
    for q in _topics()[:3]:
        qs = urllib.parse.urlencode({"q": f"{q} created:>{week_ago}",
                                     "sort": "stars", "per_page": 10})
        for r in _get_json("https://api.github.com/search/repositories?" + qs)["items"]:
            repos.append({"repo": r["full_name"], "stars": r["stargazers_count"],
                          "desc": (r["description"] or "")[:120], "url": r["html_url"]})
    ranked = rank_repos(repos)
    text = "\n".join(f"{r['stars']} | {r['repo']} | {r['desc']} | {r['url']}" for r in ranked)
    return {"gh_text": text or "(none)", "gh_count": len(ranked)}


def _channel() -> str:
    channel = os.environ.get("TINI_RADAR_CHANNEL", "").rstrip("/")
    if not channel:
        return "(no TINI_RADAR_CHANNEL set)"
    return "\n".join(v["title"] for v in _yt_dlp(channel + "/videos", 40)) or "(none)"


def _synthesize(tini: Tini, state: dict) -> str:
    """One model call, NO tools parameter — same guarantee as gather."""
    prompt = REPORT_PROMPT.format(
        topics=", ".join(_topics()),
        language=os.environ.get("TINI_RADAR_LANGUAGE") or "English",
        today=date.today().isoformat(),
        own_text=state.get("own_text", ""), yt_text=state.get("yt_text", ""),
        hn_text=state.get("hn_text", ""), gh_text=state.get("gh_text", ""))
    resp = tini.client.messages.create(
        # Room for a reasoning model's thinking AND the report (~1.5k tokens).
        model=tini.settings.model, max_tokens=16000,
        messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def draft_report(home: Path, state: dict, day: date | None = None) -> str:
    """Write the report to .tini/radar/YYYY-MM-DD.md; refuse any path that
    resolves outside that folder."""
    folder = (home / "radar").resolve()
    folder.mkdir(parents=True, exist_ok=True)
    dest = (folder / f"{(day or date.today()).isoformat()}.md").resolve()
    if folder not in dest.parents:
        return "refused: report path escaped .tini/radar"
    dest.write_text(state.get("report", "") + "\n", encoding="utf-8")
    return str(dest)


def draft_and_store(home: Path, state: dict) -> str:
    """Write the markdown report, then store this scan as a run with one row per idea. A scan
    that fails to store still leaves its file; a second scan on the same day adds a new run
    (the file is overwritten, the database keeps both)."""
    path = draft_report(home, state)
    report = (state.get("report") or "").strip()
    if report and not path.startswith("refused"):
        try:
            from tini.db import connect
            conn = connect(home)
            try:
                radar_ideas.save_run(conn, report)
            finally:
                conn.close()
        except Exception:  # noqa: BLE001 — the file is saved; the page imports it later
            pass
    return path


def list_reports(home: Path, limit: int = 30) -> list[dict]:
    """Saved reports, newest first — what the dashboard's Signals page lists."""
    folder = home / "radar"
    if not folder.is_dir():
        return []
    files = sorted(folder.glob("????-??-??.md"), reverse=True)[:limit]
    return [{"date": f.stem, "content": f.read_text(encoding="utf-8")} for f in files]


# One background run at a time, shared by every dashboard tab. A radar takes a
# minute or more, far longer than an HTTP request should hang open.
_bg_lock = threading.Lock()
_bg: dict = {"running": False, "error": "", "started_at": "", "finished_at": ""}


def background_status() -> dict:
    with _bg_lock:
        return dict(_bg)


def start_background(tini: Tini) -> bool:
    """Start a run on a daemon thread with the caller's Tini (the dashboard's
    agent — so no second MCP/tool startup). False if one is already running."""
    with _bg_lock:
        if _bg["running"]:
            return False
        _bg.update(running=True, error="", started_at=datetime.now().isoformat(timespec="seconds"))

    def work() -> None:
        error = ""
        try:
            state = run_radar(tini)
            if not state.get("draft_path"):
                error = "no report: every source came back empty"
            elif state.get("synth_error"):
                error = f"model failed, raw signals saved ({state['synth_error'][:120]})"
        except Exception as exc:  # noqa: BLE001 — surface on the page, never kill the server
            error = f"{type(exc).__name__}: {exc}"
        with _bg_lock:
            _bg.update(running=False, error=error, finished_at=datetime.now().isoformat(timespec="seconds"))

    tenancy.spawn(work, name="radar")  # carries the request's tenant
    return True


def run_radar(tini: Tini | None = None, observer=None) -> dict:
    """Run one radar to completion. Returns the final state; never raises."""
    own = tini is None
    tini = tini or Tini()
    try:
        def notify(kind: str, ev: dict) -> None:
            tini.tracer.event(kind, ev)
            if observer:
                observer(kind, ev)

        graph = build_radar_graph(
            youtube_fn=_youtube, hn_fn=_hn, github_fn=_github, channel_fn=_channel,
            synth_fn=lambda s: _synthesize(tini, s),
            draft_fn=lambda s: draft_and_store(tini.settings.home, s))
        return run_graph(graph, {}, observer=notify)
    finally:
        if own:
            tini.close()


def main() -> None:
    console = Console()
    tini = Tini()
    try:
        console.print("[dim]radar - youtube, hacker news, github and your channel, together...[/dim]")
        state = run_radar(tini)
        console.print(state.get("report") or "(no report - every source was empty)")
        if state.get("draft_path"):
            console.print(f"[dim]saved to {state['draft_path']}[/dim]")
        if state.get("synth_error"):
            console.print(f"[dim]model failed, wrote raw signals: {state['synth_error']}[/dim]")
        for node, err in (state.get("errors") or {}).items():
            console.print(f"[dim]{node}: {err}[/dim]")
    finally:
        tini.close()


if __name__ == "__main__":
    main()
