"""Dashboard — every pillar on one local page. Zero new dependencies.

    make dashboard        # → http://localhost:9000

One stdlib HTTP server reading the files Tini already writes:
  loop + harness   traces/*.jsonl   (turns, gate decisions, tool calls, tokens)
  memory           state.db         (facts, episodes, chat log, consolidation)
  tools            state.db + calendar.ics + outbox/
  eval             eval_report.json (written by `make gate`)

The overview mirrors the architecture diagram — every box is clickable and
opens that section's live data. The chat dock is a real gateway: type (or speak)
a message and watch the same harness (gate, loop, tools, memory) that the CLI/
voice/telegram gateways drive light up in the browser as it runs.

The frontend is plain static files (static/index.html + style.css + app.js)
served as-is — no build step, no framework. This file is just the server + API.
Bound to 127.0.0.1 only. For deep trace waterfalls use Phoenix (`make trace`).
"""

from __future__ import annotations

import json
import csv
import io
import os
import shutil
import threading
import time
from dataclasses import asdict
from datetime import UTC, date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tini import db, tenancy
from tini.config import load_settings
from tini.db import connect
from tini.ops import signal_intelligence, social_leads
from tini.graph.workflows.triage import NODE_ROUTE
from tini.memory.graph import admin as kg_admin
from tini.memory import lessons
from tini.memory.graph import proposals as kg_proposals
from tini.services import contacts, retention
from tini.integrations import (
    apply_integration,
    apply_provider,
    apply_provider_disabled,
    list_connections,
    list_providers,
    test_integration,
)
from tini.ops import auth, browser_agent, commands, compare_history, jev_arena
from tini.ops.alerts import demo_alerts, handle_webhook_event, list_alerts, register_alert_listener, verify_webhook_auth
from tini.tools.browser import screen_path
from tini.ops.arena import (
    compare_clear,
    compare_delete_run,
    compare_regrade,
    compare_stream,
    history_response,
)
from tini.ops.browser_agent import agent_lock, dash_session, get_agent, maybe_rotate_session
from tini.ops.catalog import list_models
from tini.ops.harness_version import current_harness_version
from tini.ops.pricing import price_for, usage_summary
from tini.ops.settings_api import apply_settings, pin_action, settings_info
from tini.ops.tracing import TraceEncodingError, iter_trace_lines

PORT = 9000
# The frontend lives in its own files (static/index.html + style.css + app.js),
# served as-is by this stdlib server — no build step, no framework. Edit those
# to change the UI; edit this file to change the server/API.
STATIC = Path(__file__).resolve().parent / "static"


def crm_leads_csv(leads: list[dict]) -> bytes:
    """Serialize the visible CRM rows as an Excel-compatible UTF-8 CSV."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(["STT", "Tên khách hàng", "Kênh", "Lý do AI", "SĐT", "Email", "Trạng thái", "Tệp khách hàng"])
    for index, lead in enumerate(leads, 1):
        writer.writerow([
            index,
            lead.get("author_name") or "",
            lead.get("channel_id") or "",
            lead.get("ai_reason") or lead.get("content_snippet") or "",
            lead.get("phone_number") or "",
            lead.get("email") or "",
            lead.get("status") or "NEW",
            lead.get("segment_name") or "",
        ])
    return output.getvalue().encode("utf-8-sig")


def youtube_comments_csv(comments: list[dict]) -> bytes:
    """Serialize synced YouTube comments and replies as an Excel-compatible CSV."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow([
        "Comment ID", "Thread ID", "Parent ID", "Type", "Video", "Video ID",
        "Author", "Author Channel ID", "Text", "Likes", "Published", "Updated",
    ])
    for comment in comments:
        writer.writerow([
            comment.get("comment_id") or "",
            comment.get("thread_id") or "",
            comment.get("parent_id") or "",
            "Reply" if comment.get("is_reply") else "Top-level",
            comment.get("video_title") or "",
            comment.get("video_id") or "",
            comment.get("author") or "",
            comment.get("author_channel_id") or "",
            comment.get("text") or "",
            comment.get("like_count", 0),
            comment.get("published_at") or "",
            comment.get("updated_at") or "",
        ])
    return output.getvalue().encode("utf-8-sig")


def chat(message: str, permissions: set[str] | None = None, actor_id: int | None = None,
         user: dict | None = None) -> dict:
    """One turn, one JSON result — the non-streaming door to the same room.

    The dashboard itself uses /api/chat/stream; this exists for scripts and for
    `curl`. It deliberately does NOT reimplement the turn: it drives chat_stream
    and keeps the final "done" payload, because the two used to be separate
    copies of the same 25 lines and had already drifted (the streaming one
    reported which model answered, this one didn't). One implementation means
    they cannot disagree again.
    """
    final: dict = {}

    def collect_done(kind: str, ev: dict) -> None:
        if kind == "done":
            final.update(ev)

    chat_stream(message, collect_done, permissions=permissions, actor_id=actor_id, user=user)
    return final


def chat_stream(message: str, emit, permissions: set[str] | None = None,
                actor_id: int | None = None, user: dict | None = None) -> None:
    """Run one turn, calling emit(kind, event) for every harness event AS it
    happens — gate decision, tool calls, and the reply text token by token —
    so the browser can show thinking stream in (like the CLI/voice do). Ends
    with a 'done' event carrying the final structured result.

    A leading slash calls a graph workflow BY NAME instead of running a turn.
    Both doors end in the same 'done' event, so the chat renders the answer the
    same way whether the harness routed it or you named the shape yourself."""
    command = commands.parse(message)
    if command is not None:
        _run_command(command, emit)
        return

    events: list[dict] = []

    def observer(kind, ev):
        if kind in ("gate", "consolidation", "route", "triage"):
            events.append({"kind": kind, **ev})
        emit(kind, ev)

    with agent_lock:
        agent = get_agent()
        maybe_rotate_session(agent)
        previous_user = agent.session.user
        previous_permissions = agent.tools.permissions
        previous_actor_id = agent.tools.actor_id
        agent.tools.permissions = permissions
        agent.tools.actor_id = actor_id
        agent.session.user = user
        start = datetime.now(UTC)
        try:
            # Consolidation is deferred until after 'done' (below): it is its
            # own model call, and the reply should not wait on it.
            result = agent.respond(message, observer=observer, source="dashboard",
                                   stream=True, defer_consolidation=True)
            latency_ms = int((datetime.now(UTC) - start).total_seconds() * 1000)
        finally:
            agent.tools.permissions = previous_permissions
            agent.tools.actor_id = previous_actor_id
            agent.session.user = previous_user

    gate = next((e for e in events if e["kind"] == "gate"), None)
    cons = next((e for e in events if e["kind"] == "consolidation"), None)
    route = next((e for e in events if e["kind"] == "route"), None)
    triage = next((e for e in events if e["kind"] == "triage"), None)
    graph_route = NODE_ROUTE.get((route or {}).get("target"), "full")
    brain = {"quick": agent.settings.small_model,
             "hard": agent._hard_brain()[1]}.get(graph_route, agent.settings.model)
    emit("done", {
        "reply": result.reply,
        "gate": {"decision": gate["decision"], "reason": gate.get("reason")} if gate else None,
        "graph": ({"workflow": route.get("workflow", "triage"),
                   "route": graph_route,
                   "reason": (triage or {}).get("reason", "")} if route else None),
        "tools": [{"tool": c["tool"], "args": c["args"], "output": c["output"],
                   "status": _tool_status(c["output"]),
                   "summary": (c["output"] or "").split(". ")[0].split("\n")[0][:120]} for c in result.tool_calls],
        "consolidation": {"new_facts": cons["new_facts"]} if cons else None,
        # the thread this turn was saved to — an idle rotation may have moved it
        "session_id": agent.session.session_id,
        "iterations": result.iterations,
        "usage": result.usage,
        "latency_ms": latency_ms,
        # which brain answered — shown per card (quick = small, hard = TINI_HARD_MODEL)
        "model": brain,
    })
    with agent_lock:
        agent.consolidate(notify=lambda kind, ev: emit(kind, ev))


# A NAME -> runner table, never a dynamic import of whatever the browser sent.
# "run the workflow the client named" is one careless refactor away from "import
# and call whatever string arrives", so the indirection is a dict on purpose.
def WORKFLOW_RUNNERS() -> dict[str, str]:  # noqa: N802 — reads as a table
    """Discovered, not hand-listed. A hardcoded table and a slash-command list
    are two registries of the same fact, and they drift."""
    return commands.discover()


def graph_stream(payload: dict, emit) -> None:
    """Run a graph workflow, streaming its node events as SSE.

    Only the engine's own events go out — graph_start / node_start / node_end /
    route / graph_end. They already carry `workflow` and `node`, which is all a
    card needs, and they carry no node OUTPUT, so a digest can never leak into
    a frame. Unlike the Arena this needs no lock of its own: run_graph already
    serialises notify() behind one (engine.py), so events arrive whole.
    """
    name = (payload.get("workflow") or "").strip()
    target = WORKFLOW_RUNNERS().get(name)
    if target is None:
        emit("done", {"error": f"unknown workflow '{name}'"})
        return
    module_name, _, fn_name = target.partition(":")
    try:
        import importlib

        run = getattr(importlib.import_module(module_name), fn_name)
        state = run(observer=lambda kind, ev: emit(kind, ev))
        emit("done", {
            "workflow": name,
            "digest": (state.get("digest") or "")[:4000],
            "draft_path": state.get("draft_path", ""),
            "errors": state.get("errors") or {},
        })
    except Exception as exc:
        # Includes GraphStateCollision, which run_graph raises OUT (unlike node
        # errors) — better shown in the card than dropped on the floor.
        emit("done", {"error": f"{type(exc).__name__}: {exc}"})


def _run_command(command: tuple[str, str], emit) -> None:
    """Handle `/name` from the chat box.

    The node events go out exactly as the engine emits them, so the topology
    chart animates from the same trace poll that animates a normal turn — a
    named workflow lights the picture as readily as a routed one.
    """
    name, arg = command
    start = datetime.now(UTC)
    if name in ("graphs", "help", "?"):
        emit("done", {"reply": commands.describe(), "tools": [], "iterations": 0,
                      "latency_ms": 0, "gate": None})
        return
    try:
        state = commands.run(name, emit, arg)
    except Exception as exc:
        emit("done", {"reply": f"`/{name}` failed: {type(exc).__name__}: {exc}",
                      "tools": [], "iterations": 0, "latency_ms": 0, "gate": None})
        return
    if state is None:
        emit("done", {"reply": commands.unknown_reply(name), "tools": [],
                      "iterations": 0, "latency_ms": 0, "gate": None})
        return
    reply = state.get("digest") or "(the workflow produced no text)"
    if state.get("ignored_argument"):
        reply = (f"*`/{name}` takes no input, so \u201c{state['ignored_argument']}\u201d "
                 f"was not used — a fixed shape always fetches the same sources. "
                 f"Ask a normal question to use the loop instead.*\n\n") + reply
    if state.get("draft_path"):
        reply += f"\n\n*saved to `{state['draft_path']}`*"
    for node, err in (state.get("errors") or {}).items():
        reply += f"\n\n*{node}: {err}*"
    emit("done", {
        "reply": reply, "tools": [], "gate": None, "consolidation": None,
        "iterations": 0,
        "latency_ms": int((datetime.now(UTC) - start).total_seconds() * 1000),
        "workflow": name,
    })


def _parse_ts(ts: str):
    try:
        return datetime.fromisoformat(ts)
    except (ValueError, TypeError):
        return None


def _tool_status(output: str) -> str:
    """Classify a tool result for the UI: ok / warn / error — from the output
    string alone (tools already report honestly, so trust their words)."""
    low = (output or "").lower()
    if "failed" in low or "timed out" in low or low.startswith("error"):
        return "error"
    if "already exists" in low or "not synced" in low or "skipped" in low:
        return "warn"
    return "ok"


# Notion-backed episodes live across the network, so the client AND the result
# are cached with a short TTL — collect() runs on every dashboard auto-refresh
# and must not round-trip to Notion every few seconds (rate limits + latency).
# The sqlite path is a local query and doesn't need this.
_NOTION_EPISODES_TTL = 30.0   # seconds; the page polls ~every 5s
_notion_lock = threading.Lock()
_notion_store = None                       # built once (its constructor calls Notion)
_notion_episodes: tuple[float, list] | None = None   # (fetched_at, items)


def invalidate_notion_cache() -> None:
    """Forget cached Notion clients/results after connection settings change."""
    global _notion_store, _notion_episodes
    with _notion_lock:
        _notion_store = None
        _notion_episodes = None


def _get_notion_store():
    """The ONE NotionEpisodeStore for the whole dashboard process. Its
    constructor round-trips to Notion (data-source resolution), so it's built
    lazily and cached. Callers must hold _notion_lock."""
    global _notion_store
    if _notion_store is None:
        from tini.memory.episodic.notion_store import NotionEpisodeStore

        _notion_store = NotionEpisodeStore()
    return _notion_store


def radar_background_status() -> dict:
    from tini.ops import radar

    return radar.background_status()


def collect(permissions: set[str] | None = None) -> dict:
    """Everything the page shows, in one JSON blob."""
    settings = load_settings()
    info = settings_info()
    settings.ensure_home()
    home = settings.home
    conn = connect(home)

    def rows(sql: str) -> list[dict]:
        return [dict(r) for r in conn.execute(sql).fetchall()]

    def episodes_payload() -> dict:
        """Episodes from the active backend: sqlite (default) or notion.
        A Notion outage must not take down the whole dashboard payload."""
        if settings.episodic_store != "notion":
            return {
                "source": "sqlite",
                "error": "",
                "items": rows(
                    "SELECT id, happened_at, summary FROM episodes ORDER BY happened_at DESC"
                ),
            }
        try:
            global _notion_episodes
            with _notion_lock:
                store = _get_notion_store()
                if _notion_episodes and time.time() - _notion_episodes[0] < _NOTION_EPISODES_TTL:
                    return {"source": "notion", "error": "", "items": _notion_episodes[1]}
                items = store.list()
                _notion_episodes = (time.time(), items)
                return {"source": "notion", "error": "", "items": items}
        except Exception as exc:
            # Degrade gracefully: never take the payload down, and serve the
            # last good fetch if we have one (an outage shouldn't blank the tab).
            stale = _notion_episodes[1] if _notion_episodes else []
            return {"source": "notion", "error": str(exc), "items": stale}

    episodes_data = episodes_payload()

    # --- traces → turns (group events between turn_start and turn_end)
    events = []
    trace_errors = []
    trace_files = sorted((home / "traces").glob("*.jsonl"))
    for path in trace_files:
        try:
            lines = list(iter_trace_lines(path))
        except TraceEncodingError as exc:
            trace_errors.append({"file": path.name, "error": str(exc)})
            continue
        for line in lines:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    turns, current, wake_scans = [], None, []
    for ev in events:
        kind = ev.get("type")
        if kind == "turn_start":
            current = {"user_message": ev.get("user_message"), "ts": ev.get("ts"),
                       "gate": None, "llm_calls": [], "tools": [], "reply": None}
        elif kind == "wake_scan":
            wake_scans.append(ev)
        elif current is not None:
            if kind == "gate":
                current["gate"] = ev
            elif kind == "route":
                current["graph"] = {"workflow": ev.get("workflow"),
                                    "route": NODE_ROUTE.get(ev.get("target"), "full"),
                                    "reason": (current.get("graph") or {}).get("reason", "")}
            elif kind == "triage":
                current.setdefault("graph", {})["reason"] = ev.get("reason", "")
            elif kind == "llm":
                current["llm_calls"].append(ev)
            elif kind == "tool":
                current["tools"].append(ev)
            elif kind == "consolidation":
                current["consolidation"] = ev
            elif kind == "turn_end":
                current["reply"] = ev.get("reply")
                current["iterations"] = ev.get("iterations")
                turns.append(current)
                current = None
    if current is not None:  # a turn that never ended = the smoking gun for hangs
        current["reply"] = "TURN NEVER FINISHED — check for a hang after this point"
        current["unfinished"] = True
        turns.append(current)

    # --- derive per-turn latency + dollar cost (the ops numbers humans feel)
    if settings.base_url or settings.provider == "openrouter":
        list_models()  # warm the per-model price cache (5-min cached fetch)
    price_in, price_out = price_for(settings.provider, settings.model or "")
    for t in turns:
        start, end = _parse_ts(t["ts"]), None
        last = t["llm_calls"][-1]["ts"] if t["llm_calls"] else None
        end = _parse_ts(last)
        t["latency_ms"] = int((end - start).total_seconds() * 1000) if start and end else None
        tin = sum(c.get("usage", {}).get("in", 0) for c in t["llm_calls"])
        tout = sum(c.get("usage", {}).get("out", 0) for c in t["llm_calls"])
        t["cost"] = tin / 1e6 * price_in + tout / 1e6 * price_out
        for x in t["tools"]:
            x["status"] = _tool_status(x.get("output", ""))
            x["summary"] = (x.get("output", "") or "").split(". ")[0][:120]

    latencies = sorted(t["latency_ms"] for t in turns if t["latency_ms"] is not None)
    total_cost = sum(t["cost"] for t in turns)
    tool_calls = [tool for turn in turns for tool in turn["tools"]]
    tool_successes = sum(1 for tool in tool_calls if tool["status"] != "error")
    tool_error_breakdown: dict[str, int] = {}
    for tool in tool_calls:
        if tool["status"] == "error":
            name = tool.get("tool") or "unknown"
            tool_error_breakdown[name] = tool_error_breakdown.get(name, 0) + 1
    completed_turns = sum(1 for turn in turns if not turn.get("unfinished"))
    gate_decisions = sum(1 for turn in turns if turn["gate"])
    gate_skips = sum(1 for turn in turns if turn["gate"] and turn["gate"].get("decision") == "skip")
    gate_retrieves = sum(1 for turn in turns if turn["gate"] and turn["gate"].get("decision") == "retrieve")

    def pct(p: float) -> int:
        return latencies[min(len(latencies) - 1, int(len(latencies) * p))] if latencies else 0

    feedback_stats = db.get_feedback_stats(conn)
    eval_dataset = Path(__file__).resolve().parents[2] / "evals" / "dataset.jsonl"
    eval_dataset_cases = (sum(1 for line in eval_dataset.read_text(encoding="utf-8").splitlines()
                              if line.strip()) if eval_dataset.exists() else 0)

    from tini.memory import bundled_skill_dirs
    from tini.memory.procedural.loader import SkillLoader

    skills = [{"name": s.name, "description": s.description, "body": s.body,
               "path": str(s.path),
               # relative path (for reveal) + whether it lives in the editable home dir
               "rel": _rel_to_home(s.path, home),
               "editable": str((home / "skills").resolve()) in str(s.path.resolve())}
              for s in SkillLoader([*bundled_skill_dirs(), home / "skills"]).skills]

    eval_report = None
    report_path = home / "eval_report.json"
    if report_path.exists():
        eval_report = json.loads(report_path.read_text(encoding="utf-8"))

    eval_history = []
    hist_path = home / "eval_runs.jsonl"
    if hist_path.exists():
        for line in hist_path.read_text(encoding="utf-8").splitlines()[-20:]:
            try:
                eval_history.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    eval_history.reverse()
    gate_runs = eval_history
    gate_passes = sum(1 for run in gate_runs
                      if run.get("deterministic") == "pass" and run.get("judge") != "fail")

    outbox = [{"name": p.name, "text": p.read_text(encoding="utf-8")[:400]}
              for p in sorted((home / "outbox").glob("*.txt"), reverse=True)[:20]]

    # --- state.db introspection: the actual SQLite tables, so the persistence
    # layer is visible (not just its contents). Table names are hard-coded, so
    # the f-string SQL is safe.
    def table_info(name):
        info = conn.execute(f"PRAGMA table_info({name})").fetchall()
        cols = [r["name"] for r in info]
        types = {r["name"]: r["type"] for r in info}
        count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        # up to 200 newest rows so each table has its own scrollable tab
        sample = [dict(r) for r in conn.execute(f"SELECT * FROM {name} ORDER BY rowid DESC LIMIT 200").fetchall()]
        return {"name": name, "columns": cols, "types": types, "count": count, "sample": sample}

    db_path = home / "state.db"
    all_tables = [r["name"] for r in
                  conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
    db_info = {
        "path": str(db_path.resolve()),
        "size": db_path.stat().st_size if db_path.exists() else 0,
        "tables": [table_info(n) for n in ("calendar_events", "facts", "episodes", "chat_log")],
        "fts": [t for t in all_tables if t.endswith("_fts")],
        "all_tables": all_tables,
    }

    # Peek at the shared agent WITHOUT building one — a page load should never
    # pay for an agent nobody has chatted with yet.
    live = browser_agent.current()
    facts = rows("SELECT id, subject, content, source, created_at FROM facts ORDER BY id DESC")
    facts_source = "sqlite"
    facts_error = ""
    if settings.semantic_store != "sqlite":
        facts_source = settings.semantic_store
        if live is not None:
            try:
                facts = live.memory.facts.list()
            except Exception as exc:
                facts = []
                facts_error = str(exc)
        else:
            facts = []
            facts_error = "Start a chat to load the active semantic backend."

    # --- graph workflows: topology straight from the engine (never hand-drawn,
    # so the picture can't drift) + quick/full split from the trace events
    from tini.graph.workflows.gather import gather_topology
    from tini.graph.workflows.triage import triage_topology
    graph_routes = [e.get("target") for e in events if e.get("type") == "route"]
    # The last few completed runs, newest first. Overview needs this because the
    # two workflows are two different JOBS with different triggers — triage runs
    # itself on every message, gather runs when you ask — so "which chart is
    # relevant right now" is a question only the trace can answer. Rendering a
    # fixed workflow there showed triage forever, seconds after a gather ran.
    graph_runs = [{"workflow": e.get("workflow"), "ms": e.get("ms"),
                   "at": e.get("ts"), "steps": e.get("steps"),
                   "path": e.get("path") or [], "error": e.get("error")}
                  for e in events if e.get("type") == "graph_end"][-8:][::-1]

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "home": str(home.resolve()),
        "provider": settings.provider,
        "model": info["model"],
        "harness_version": current_harness_version(),
        "stats": {
            "turns": len(turns),
            "tool_calls": len(tool_calls),
            "tool_errors": len(tool_calls) - tool_successes,
            "gate_skips": gate_skips,
            "gate_retrieves": gate_retrieves,
            "tokens_in": sum(c.get("usage", {}).get("in", 0) for t in turns for c in t["llm_calls"]),
            "tokens_out": sum(c.get("usage", {}).get("out", 0) for t in turns for c in t["llm_calls"]),
            "cost": round(total_cost, 4),
            "latency_avg": int(sum(latencies) / len(latencies)) if latencies else 0,
            "latency_p95": pct(0.95),
            "trace_files": len(trace_files),
        },
        "turns": turns[::-1][:50],
        "wake_scans": wake_scans[::-1][:25],
        # last raw trace lines, so Ops shows traces inline (no folder needed)
        "trace_tail": [{"type": e.get("type"), "ts": e.get("ts"),
                "provider": e.get("provider"), "model": e.get("model"),
                "usage": e.get("usage"),
                "detail": (e.get("user_message") or e.get("decision") or e.get("tool")
                       or e.get("reply") or "")}
                       for e in events[-200:]][::-1],
        "trace_file": (trace_files[-1].name if trace_files else None),
        "trace_errors": trace_errors,
        "facts": facts,
        "facts_source": facts_source,
        "facts_error": facts_error,
        "episodes": episodes_data["items"],
        "episodes_source": episodes_data["source"],
        "episodes_error": episodes_data["error"],
        "soul": (home / "SOUL.md").read_text(encoding="utf-8") if (home / "SOUL.md").exists() else "",
        "chat_pending": conn.execute("SELECT COUNT(*) FROM chat_log WHERE consolidated=0").fetchone()[0],
        "chat_log": rows("SELECT role, content, consolidated, source, session_id, created_at FROM chat_log ORDER BY id DESC LIMIT 80")[::-1],
        "alerts": list_alerts(),
        "sessions": session_list(conn),
        "current_session": (live.session.session_id if live is not None else dash_session()),
        "consolidate_every": settings.consolidate_every,
        "consolidate_batch_rows": settings.consolidate_batch_rows,
        "consolidation": ({
            "status": live.memory.last_consolidation.status,
            "selected_rows": live.memory.last_consolidation.selected_rows,
            "facts_written": live.memory.last_consolidation.facts_written,
            "pending_rows": live.memory.last_consolidation.pending_rows,
            "error": live.memory.last_consolidation.error,
        } if live is not None else {"status": "not_run", "selected_rows": 0,
                                  "facts_written": 0, "pending_rows": 0, "error": ""}),
        "calendar": rows('SELECT title, start, "end", attendees, created_at FROM calendar_events ORDER BY start'),
        "radar": radar_background_status(),   # the sidebar's Signals badge: running / finished / failed
        "crm_counts": social_leads.get_sidebar_counts(conn),   # sidebar badges ride the 5s poll, no extra request
        "outbox": outbox,
        "skills": skills,
        "eval_report": eval_report,
        "eval_history": eval_history,
        "performance": {
            "live": {
                "completed_turns": completed_turns,
                "unfinished_turns": len(turns) - completed_turns,
                "turn_completion_rate": round(completed_turns / len(turns) * 100, 1) if turns else 0.0,
                "tool_success_rate": round(tool_successes / len(tool_calls) * 100, 1) if tool_calls else 0.0,
                "tool_error_breakdown": tool_error_breakdown,
                "latency_p50": pct(0.5),
                "latency_p95": pct(0.95),
                "cost_per_turn": total_cost / len(turns) if turns else 0.0,
                "cost_per_completed_turn": total_cost / completed_turns if completed_turns else 0.0,
                "retrieval_rate": round(gate_retrieves / gate_decisions * 100, 1) if gate_decisions else 0.0,
                "gate_decisions": gate_decisions,
            },
            "feedback": feedback_stats,
            "evals": {
                "gate_runs": len(gate_runs),
                "gate_pass_rate": round(gate_passes / len(gate_runs) * 100, 1) if gate_runs else 0.0,
                "dataset_cases": eval_dataset_cases,
            },
        },
        "graph": {
            # NOTE: `enabled` gates TRIAGE ONLY — the per-message front door.
            # `tini gather` is a routine you run yourself and ignores this flag
            # entirely, so the UI must not say "off = no graphs run".
            "enabled": settings.graph_workflows,
            "workflows": [triage_topology(), gather_topology()],
            "runs": graph_runs,
            "stats": {"quick": sum(1 for t in graph_routes if t == "quick_reply"),
                      "full": sum(1 for t in graph_routes if t == "full_agent"),
                      "hard": sum(1 for t in graph_routes if t == "hard_agent")},
        },
        "db": db_info,
        "settings": info,
        "providers": [asdict(view) for view in list_providers()],
        "connections": [asdict(view) for view in list_connections()],
        "tools": tools_info(permissions),
        "usage": usage_summary(home),
    }


def _rel_to_home(path, home) -> str:
    """Path relative to TINI_HOME if it lives there, else the repo-relative
    'skills/...' path — either way something reveal_path can open."""
    try:
        return str(path.resolve().relative_to(home.resolve()))
    except ValueError:
        return str(path)


def session_list(conn) -> list[dict]:
    """One row per conversation for the chat-history picker: id, its first user
    message (the title), message count, newest first. Sessions are just a
    session_id label on chat_log rows — the same table, no new storage."""
    groups = conn.execute(
        """SELECT session_id, COUNT(*) AS messages, MAX(created_at) AS last_at
           FROM chat_log GROUP BY session_id ORDER BY last_at DESC"""
    ).fetchall()
    out = []
    for g in groups:
        sid = g["session_id"]
        first = conn.execute(
            "SELECT content FROM chat_log WHERE session_id=? AND role='user' ORDER BY id LIMIT 1",
            (sid,),
        ).fetchone()
        last = conn.execute(
            "SELECT role, content FROM chat_log WHERE session_id=? ORDER BY id DESC LIMIT 1", (sid,)
        ).fetchone()
        sources = [r["source"] for r in conn.execute(
            "SELECT DISTINCT source FROM chat_log WHERE session_id=?", (sid,)).fetchall()]
        preview = ""
        if last:
            preview = ("you: " if last["role"] == "user" else "tini: ") + last["content"][:80]
        out.append({"id": sid,
                    "title": (first["content"][:60] if first else "(empty)"),
                    "last": preview,
                    "sources": sources,
                    "messages": g["messages"],
                    "last_at": g["last_at"]})
    return out


# A tool's origin, for grouping in the Tools tab (name → category).
_FLAGSHIP = {"create_event", "list_events", "save_note", "send_message"}
_SELFMGMT = {"manage_memory", "update_soul", "create_skill"}
_APPLE = {"read_apple_calendar", "read_apple_mail", "create_reminder", "create_note"}
_WEB = {"search_web"}


def _tool_source(name: str, mcp_servers: list[str]) -> str:
    if name in _FLAGSHIP:
        return "flagship"
    if name in _WEB:
        return "web"
    if name in _SELFMGMT:
        return "self-management"
    if name in _APPLE:
        return "apple"
    if any(name.startswith(f"{s}_") for s in mcp_servers):
        return "mcp"
    return "other"


def tools_info(permissions: set[str] | None = None) -> dict:
    """The agent's available tools + any configured MCP servers — so the Tools
    tab shows CAPABILITIES, not just the artifacts tool calls produced. Reflects
    the live agent's registry when one exists (exact), else builds a display-only
    catalog (no MCP subprocess is spawned just to render the page)."""
    settings = load_settings()
    settings.ensure_home()
    mcp = {"configured": False, "servers": [], "live": False}
    mcp_path = settings.home / "mcp.json"
    if mcp_path.exists():
        mcp["configured"] = True
        try:
            mcp["servers"] = [s.get("name", "?") for s in json.loads(mcp_path.read_text(encoding="utf-8")).get("servers", [])]
        except (json.JSONDecodeError, OSError):
            pass

    catalog = []
    live = browser_agent.current()
    if live is not None:
        mcp["live"] = getattr(live, "mcp_bridge", None) is not None
        tools = list(live.tools._tools.values())
    else:
        # Display-only: same tools minus MCP (building the real registry would
        # start MCP servers, which we don't want on a 5-second poll).
        from tini.memory import Memory
        from tini.tools import calendar, memory_admin, messages, notes, search, user_management

        conn = connect(settings.home)
        try:
            # Notion mode: reuse the dashboard's one cached client instead of
            # letting Memory() build a fresh one per poll (issue #20).
            episode_store = None
            if settings.episodic_store == "notion":
                with _notion_lock:
                    episode_store = _get_notion_store()
            mem = Memory(conn, settings, None, episode_store=episode_store)
        except Exception:
            # A misconfigured optional backend (notion/supabase) must not take
            # the dashboard down — drop the memory-admin tools from the
            # display-only catalog instead.
            mem = None
        tools = [calendar.make_tool(
                     conn,
                     settings.home,
                     apple_calendar=settings.apple_calendar,
                     google_calendar=settings.google_calendar,
                     google_calendar_id=settings.google_calendar_id,
                 ),
                 calendar.make_list_tool(conn),
                 notes.make_tool(conn), messages.make_tool(settings.home),
                 search.make_tool(),
                 memory_admin.make_update_soul_tool(settings)]
        tools += user_management.make_tools(conn, lambda: None)
        if mem is not None:
            tools += [memory_admin.make_manage_memory_tool(mem),
                      memory_admin.make_create_skill_tool(settings, mem)]
        if settings.apple_tools:
            from tini.tools import apple

            tools += apple.make_tools()
        if settings.experimental:
            # Mirror build_registry: without this the catalog LIES after you
            # flip the experimental toggle — delegate_task is missing until the
            # first chat turn builds the real agent, so it looks like the
            # switch did nothing.
            from tini.tools import experimental as experimental_tools

            tools += experimental_tools.make_tools(settings)
    for t in tools:
        required = auth.permission_for_tool(t.name)
        if permissions is not None and required and required not in permissions:
            continue
        catalog.append({"name": t.name, "description": t.description,
                        "source": _tool_source(t.name, mcp["servers"])})
    catalog.sort(key=lambda c: (c["source"], c["name"]))
    from tini.tools.experimental import PLANNED

    return {"catalog": catalog, "mcp": mcp, "apple_on": settings.apple_tools,
            "planned": PLANNED}   # whiteboard boxes not wired in yet (coming soon)


def subagents_info() -> dict:
    """Return specialist configuration and live runs without creating an agent."""
    settings = load_settings()
    live = browser_agent.current()
    manager = getattr(getattr(live, "tools", None), "subagent_manager", None)
    orchestrator = getattr(manager, "orchestrator", None)
    registry = getattr(orchestrator, "registry", None)
    if registry is None:
        # The agent is lazy, but the specialist catalog is static configuration
        # and should be visible as soon as the dashboard opens.
        from tini.subagents.specialists import default_specialists

        registry = default_specialists(settings.home / "specialists.json")
    specialists = registry.as_dicts()
    # The manager is created lazily with the dashboard agent. Do not report the
    # feature as disabled just because nobody has opened a chat yet; the POST
    # action can create that agent when the user presses Spawn.
    return {"enabled": bool(settings.experimental),
            "runs": manager.list() if manager else [],
            "orchestrations": orchestrator.records() if orchestrator else [],
            "specialists": specialists,
            "max_workers": manager.max_workers if manager else 0,
            "max_depth": manager.max_depth if manager else 0,
            "default_model": settings.model or "",
            "small_model": settings.small_model or ""}


def subagent_action(payload: dict) -> dict:
    """Spawn or cancel a child through the dashboard's live agent manager."""
    from tini.subagents.models import SubAgentSpec

    action = payload.get("action")
    with agent_lock:
        agent = browser_agent.get_agent()
        manager = getattr(agent.tools, "subagent_manager", None)
        if action == "update_specialist":
            from tini.subagents.specialists import default_specialists

            orchestrator = getattr(manager, "orchestrator", None)
            registry = orchestrator.registry if orchestrator else default_specialists(
                load_settings().home / "specialists.json"
            )
            name = str(payload.get("name", "")).strip()
            try:
                changes = {
                    "capability": str(payload.get("capability", "")).strip(),
                    "system": str(payload.get("system", "")).strip(),
                    "tool_names": payload.get("tool_names") or [],
                    "model": str(payload.get("model", "")).strip(),
                    "timeout_seconds": int(payload.get("timeout_seconds", 300)),
                    "max_iterations": int(payload.get("max_iterations", 10)),
                    "output_contract": str(payload.get("output_contract", "")).strip(),
                }
                updated = registry.update(name, **changes)
                registry.save(load_settings().home / "specialists.json")
                return {"specialist": registry.as_dicts()[registry.names().index(updated.name)]}
            except (TypeError, ValueError) as exc:
                return {"error": str(exc)}
        if manager is None:
            return {"error": "native sub-agents are off; set TINI_EXPERIMENTAL=1 and restart"}
        if action == "cancel":
            run = manager.cancel(str(payload.get("run_id", "")))
            return {"run": run} if run else {"error": "sub-agent run not found"}
        if action == "spawn":
            raw_tools = payload.get("tool_names") or []
            if isinstance(raw_tools, str):
                raw_tools = raw_tools.split(",")
            tool_names = tuple(str(x).strip() for x in raw_tools if str(x).strip())
            run = manager.spawn(SubAgentSpec(
                task=str(payload.get("task", "")), label=str(payload.get("label", "subagent")),
                parent_session_id=agent.session.session_id, model=str(payload.get("model", "")),
                tool_names=tool_names, cwd=str(payload.get("cwd", "")),
                timeout_seconds=int(payload.get("timeout_seconds", 300) or 300)))
            return {"run": run.public()}
    return {"error": f"unknown action {action}"}


def run_query(payload: dict) -> dict:
    """A tiny read-only SQL console (the Supabase-editor idea, scoped down).
    Opens state.db in read-only mode so a write can't slip through, and only
    accepts a single SELECT/WITH statement. Caps at 200 rows."""
    sql = (payload.get("sql") or "").strip().rstrip(";").strip()
    if not sql:
        return {"error": "Type a SELECT query."}
    low = sql.lower()
    if not (low.startswith(("select", "with"))):
        return {"error": "Only SELECT (or WITH … SELECT) queries are allowed."}
    if ";" in sql:
        return {"error": "One statement at a time (no semicolons)."}
    import sqlite3

    settings = load_settings()
    settings.ensure_home()
    db = (settings.home / "state.db").resolve()
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        c.row_factory = sqlite3.Row
        cur = c.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        data = [[str(r[i]) if r[i] is not None else "" for i in range(len(cols))]
                for r in cur.fetchmany(200)]
        c.close()
        return {"columns": cols, "rows": data}
    except sqlite3.Error as exc:
        return {"error": str(exc)}


_whisper = None
_whisper_lock = threading.Lock()


def transcribe_audio(raw: bytes) -> dict:
    """Server-side speech-to-text for the dashboard mic button — the SAME local
    Whisper (`make voice` uses it), so voice works in the browser without any
    cloud. Needs the [voice] extra. Returns {text} or a friendly {error}."""
    if not raw:
        return {"error": "no audio received"}
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {"error": "voice isn't installed — run: uv sync --extra voice, then restart the dashboard"}
    global _whisper
    import os as _os
    import tempfile

    with _whisper_lock:
        if _whisper is None:
            _whisper = WhisperModel(os.getenv("TINI_WHISPER_MODEL", "base"), compute_type="int8")
    # the browser sends WAV (PCM) — Whisper/PyAV decode it reliably (WebM/Opus
    # from MediaRecorder often fails to decode).
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(raw)
    try:
        segments, _ = _whisper.transcribe(tmp.name)
        return {"text": " ".join(s.text for s in segments).strip()}
    except Exception as exc:
        return {"error": f"transcription failed: {exc}"}
    finally:
        try:
            _os.unlink(tmp.name)
        except OSError:
            pass


def _thread_history(conn, sid: str) -> list[dict]:
    """The ONE way to load a thread for the chat dock: role + content + the
    per-turn meta (gate/stats/tools/model) so every card renders in full.
    id '__all__' returns the whole cross-thread timeline (like the Loop tab,
    but as chat). Every history-loading path goes through here so they can't
    drift apart (they used to: 'switch' dropped meta and showed only text)."""
    if sid == "__all__":
        rows = conn.execute(
            "SELECT role, content, meta FROM chat_log ORDER BY id DESC LIMIT 200"
        ).fetchall()[::-1]
    else:
        rows = conn.execute(
            "SELECT role, content, meta FROM chat_log WHERE session_id=? ORDER BY id",
            (sid,),
        ).fetchall()
    # History written before usage metadata existed can still recover its token
    # counts from traces by matching each completed turn's user message.
    traced = {}
    current = None
    for path in sorted((load_settings().home / "traces").glob("*.jsonl")):
        try:
            events = (json.loads(line) for line in iter_trace_lines(path))
            for event in events:
                if event.get("type") == "turn_start":
                    current = {"message": event.get("user_message"),
                               "provider": None, "model": None,
                               "usage": {"in": 0, "out": 0, "calls": 0}}
                elif current is not None and event.get("type") == "llm":
                    usage = event.get("usage") or {}
                    current["provider"] = event.get("provider") or current["provider"]
                    current["model"] = event.get("model") or current["model"]
                    current["usage"]["in"] += int(usage.get("in", 0) or 0)
                    current["usage"]["out"] += int(usage.get("out", 0) or 0)
                    current["usage"]["calls"] += 1
                elif current is not None and event.get("type") == "turn_end":
                    traced.setdefault(current["message"], []).append(current)
                    current = None
        except TraceEncodingError:
            continue

    out, pending_user = [], None
    for row in rows:
        meta = json.loads(row["meta"]) if row["meta"] else None
        if row["role"] == "user":
            pending_user = row["content"]
        elif meta is None or not meta.get("usage"):
            matches = traced.get(pending_user or "", [])
            if matches:
                trace = matches.pop(0)
                meta = dict(meta or {})
                meta["usage"] = trace["usage"]
                meta.setdefault("provider", trace["provider"])
                meta.setdefault("model", trace["model"])
        out.append({"role": row["role"], "content": row["content"], "meta": meta})
    return out


def session_action(payload: dict) -> dict:
    """Chat history control: start a new conversation, switch to a past one, or
    read a conversation's history (read-only, for the live inbox). Sessions live
    in chat_log."""
    action = payload.get("action")
    if action == "history":
        # read-only view of a conversation — never touches the agent, so the
        # dashboard can poll it live (e.g. to show new Telegram messages arrive).
        settings = load_settings()
        settings.ensure_home()
        conn = connect(settings.home)
        sid = payload.get("id") or "default"
        return {"ok": True, "session_id": sid, "history": _thread_history(conn, sid)}
    with agent_lock:
        agent = get_agent()
        if action == "new":
            sid = datetime.now().strftime("s-%Y%m%d-%H%M%S")
            agent.session.start_new(sid)
            return {"ok": True, "session_id": sid, "history": []}
        if action == "switch":
            sid = payload.get("id") or "default"
            agent.session.switch(sid)
            # Same meta-rich rows as the read-only "history" action, so a
            # switched thread renders its full turn cards (gate/stats/tools/
            # model) — not just the text. (These two paths used to disagree.)
            return {"ok": True, "session_id": sid, "history": _thread_history(agent.conn, sid)}
    return {"error": f"unknown action {action}"}


def _editor_cmd() -> list[str] | None:
    """The user's code editor CLI: $TINI_EDITOR, then cursor, then code."""

    custom = os.getenv("TINI_EDITOR")
    if custom and shutil.which(custom):
        return [custom]
    for cli in ("cursor", "code"):
        if shutil.which(cli):
            return [cli]
    return None


def reveal_path(rel: str) -> dict:
    """Open a file/folder under TINI_HOME — in the user's code editor if one
    is on PATH (cursor/code/$TINI_EDITOR), otherwise reveal in Finder.
    Restricted to paths inside TINI_HOME."""
    import subprocess
    import sys

    settings = load_settings()
    settings.ensure_home()
    home = settings.home.resolve()
    target = (home / (rel or ".")).resolve()
    if target != home and home not in target.parents:
        return {"error": "path is outside the .tini home"}
    if not target.exists():
        return {"error": f"not found: {target}"}

    editor = _editor_cmd()
    if editor and target.is_file() and target.suffix != ".db":  # editors choke on sqlite
        subprocess.run([*editor, str(target)], check=False)
        return {"ok": True, "opened_in": editor[0], "path": str(target)}
    if sys.platform != "darwin":
        return {"error": f"no editor found and reveal is macOS-only — the path is {target}"}
    subprocess.run(
        ["open", "-R", str(target)] if target.is_file() else ["open", str(target)],
        check=False,
    )
    return {"ok": True, "revealed": str(target)}


def memory_action(payload: dict) -> dict:
    """Human CRUD on memory from the dashboard: update/delete facts & episodes,
    rewrite SOUL.md. Writes the same sqlite file the agent uses (busy_timeout
    covers contention); changes are live for the next agent turn."""
    from tini.memory.episodic.store import SqliteEpisodeStore
    from tini.memory.semantic.store import SqliteFactStore

    settings = load_settings()
    settings.ensure_home()
    action = payload.get("action")
    if action == "save_soul":
        text = (payload.get("content") or "").strip()
        if not text:
            return {"error": "SOUL cannot be empty"}
        (settings.home / "SOUL.md").write_text(text + "\n")
        return {"ok": True}
    if action == "save_skill":
        # Edit any loaded SKILL.md by hand (same file the agent's create_skill
        # writes) — repo skills and home skills alike. Sandboxed to the two
        # skills folders; validates the frontmatter before writing.
        from pathlib import Path

        from tini.memory import bundled_skill_dirs
        from tini.memory.procedural.loader import _parse_text

        text = (payload.get("content") or "").strip()
        dest = Path(payload.get("path") or "").resolve()
        allowed = [d.resolve() for d in bundled_skill_dirs()] + [(settings.home / "skills").resolve()]
        if dest.name != "SKILL.md" or not any(a in dest.parents for a in allowed):
            return {"error": "can only edit SKILL.md files inside the skills folders"}
        if _parse_text(text, dest) is None:
            return {"error": "invalid SKILL.md — needs a name and description in the frontmatter"}
        dest.write_text(text.rstrip() + "\n", encoding="utf-8")
        return {"ok": True}

    conn = connect(settings.home)
    facts, episodes = SqliteFactStore(conn), SqliteEpisodeStore(conn)
    if action == "delete_episode" and settings.episodic_store == "notion":
        global _notion_episodes
        with _notion_lock:
            ok = _get_notion_store().delete(str(payload.get("id", "")))
            # bust the TTL cache so the next collect() refetches — otherwise a
            # deleted episode would linger on the page for up to 30s
            _notion_episodes = None
        return {"ok": ok}
    try:
        rid = int(payload.get("id", 0))
    except (TypeError, ValueError):
        return {"error": "bad id"}
    if action == "update_fact":
        return {"ok": facts.update(rid, payload.get("content", ""), payload.get("subject") or None)}
    if action == "delete_fact":
        return {"ok": facts.delete(rid)}
    if action == "delete_episode":
        return {"ok": episodes.delete(rid)}
    return {"error": f"unknown action {action}"}




def events_since(cursor):
    """New trace events past `cursor` (a line count in today's trace file).
    Any gateway — browser, CLI, voice, Telegram — appends to this same file,
    so the live diagram lights up for all of them. cursor=None returns just
    the current tail so the browser starts fresh instead of replaying history."""
    settings = load_settings()
    settings.ensure_home()
    path = settings.home / "traces" / (datetime.now().strftime("%Y-%m-%d") + ".jsonl")
    if not path.exists():
        return {"events": [], "cursor": 0}
    try:
        lines = list(iter_trace_lines(path))
    except TraceEncodingError as exc:
        return {"events": [], "cursor": 0, "error": str(exc)}
    if cursor is None or cursor < 0 or cursor > len(lines):
        return {"events": [], "cursor": len(lines)}
    out = []
    for ln in lines[cursor:]:
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            pass
    return {"events": out, "cursor": len(lines)}


# With tenancy on, these read or write the platform's shared .env / process
# environment (keys, providers, integrations) or broadcast platform-wide events.
PLATFORM_ONLY = ("/api/settings", "/api/pin", "/api/providers", "/api/connections",
                 "/api/crm/gmail/connect", "/api/memory-arena", "/api/alerts/stream")


class Handler(BaseHTTPRequestHandler):
    def _db_user(self):
        settings = load_settings()
        settings.ensure_home()
        conn = connect(settings.home)
        return conn, auth.current_user(conn, auth.cookie_session(self.headers))

    def _send_json(self, payload: dict, status: int = 200, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _guard(self):
        conn, user = self._db_user()
        if user is None:
            status = 428 if auth.user_count(conn) == 0 else 401
            self._send_json({"error": "setup_required" if status == 428 else "login_required"}, status)
            conn.close()
            return None
        conn.close()
        return user

    def _require(self, user, permission: str) -> bool:
        if auth.has(user, permission):
            return True
        self._send_json({"error": "permission_denied", "permission": permission}, 403)
        return False

    def _send(self, body: bytes, ctype: str, *, no_cache: bool = False) -> None:
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        # The frontend files (app.js/style.css) change as we develop; without
        # this the browser serves a stale cached copy and edits look "missing".
        if no_cache:
            self.send_header("Cache-Control", "no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._as_tenant(self._do_GET)

    def do_POST(self):
        self._as_tenant(self._do_POST)

    def _as_tenant(self, handler) -> None:
        """Run one request as its tenant (tini/tenancy.py). Off: unchanged.
        On: an unknown tenant is a 404, and endpoints that read or write the
        platform's shared .env are refused, so one organisation's admin can
        never change (or see) another's keys and integrations."""
        if not tenancy.enabled():
            handler()
            return
        slug = tenancy.resolve(self.headers.get("Host", ""), self.headers.get("X-Tini-Tenant", ""))
        try:
            tenancy.home_for(slug or "")
        except LookupError:
            self._send_json({"error": "unknown_tenant"}, 404)
            return
        if self.path.split("?", 1)[0].startswith(PLATFORM_ONLY):
            if self.path.startswith("/api/alerts/stream"):
                self.send_response(204)  # EventSource stops reconnecting on 204
                self.end_headers()
                return
            self._send_json({"error": "platform_only", "detail": "configured by the platform "
                             "operator in .env, shared by every organisation"}, 403)
            return
        with tenancy.use(slug):
            handler()

    def _do_GET(self):
        if self.path == "/api/alerts/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            def emit(event):
                try:
                    payload = json.dumps({"type": "alert", "event": event}, default=str)
                    self.wfile.write(f"data: {payload}\n\n".encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            listener = register_alert_listener(emit)
            try:
                while True:
                    time.sleep(30)
                    if self.connection is None:
                        break
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                listener()
            return
        if self.path == "/api/auth":
            conn, user = self._db_user()
            self._send_json({"setup_required": auth.user_count(conn) == 0,
                             "user": auth.public_user(user),
                             "permissions": auth.PERMISSIONS})
            conn.close()
            return
        if self.path.startswith("/api/webhooks/") or self.path == "/api/webhook":
            if not verify_webhook_auth(dict(self.headers)):
                self._send_json({"error": "unauthorized"}, 401)
                return
        user = self._guard() if self.path.startswith("/api/") else None
        if self.path.startswith("/api/") and user is None:
            return
        if self.path.startswith("/api/knowledge") and not self._require(user, "memory.read"):
            return
        if self.path.startswith("/api/signal-intelligence") and not self._require(user, "settings.read"):
            return
        get_permissions = {
            "/api/compare/history": "settings.read", "/api/models": "settings.read",
            "/api/radar": "settings.read", "/api/workflows": "settings.read",
            "/api/crm/upcoming": "settings.read", "/api/crm/overdue": "settings.read",
            "/api/agents": "settings.read", "/api/affiliate": "settings.read",
            "/api/jev-arena/suites": "settings.read", "/api/jev-arena/history": "settings.read",
            "/api/events": "settings.read", "/api/reveal": "memory.read",
            "/api/roles": "admin.roles", "/api/users": "admin.roles",
            "/api/subagents": "settings.read", "/api/harness-version": "settings.read",
        }
        for path, permission in get_permissions.items():
            if (self.path == path or self.path.startswith(path + "?")) and not self._require(user, permission):
                return
        if self.path == "/api/data":
            conn, user = self._db_user()
            if not auth.has(user, "settings.read") and not auth.has(user, "chat.use"):
                self._send_json({"error": "permission_denied", "permission": "settings.read"}, 403)
            else:
                self._send(json.dumps(collect(user["permissions"]), default=str).encode(), "application/json")
            conn.close()
        elif self.path == "/api/harness-version":
            self._send_json(current_harness_version())
        elif self.path == "/api/compare/history":
            runs = compare_history.load_runs(load_settings().home)
            self._send(json.dumps(history_response(runs)).encode(), "application/json")
        elif self.path == "/api/jev-arena/suites":
            self._send_json({"suites": jev_arena.suites()})
        elif self.path == "/api/jev-arena/history":
            self._send_json(jev_arena.history_response(load_settings().home))
        elif self.path.startswith("/api/memory-arena/stores"):
            # What each configured store holds right now. On demand only —
            # every hosted backend here is a live round trip, and a dashboard
            # that bills you for leaving a tab open is not one to ship.
            from urllib.parse import parse_qs, urlparse

            from tini.ops import memory_arena

            try:
                q = parse_qs(urlparse(self.path).query)
                # "see all" asks for ONE store in full. It used to be a link to
                # the Memory page, which only ever renders sqlite — so clicking
                # it under mem0 showed you tini's local facts and said nothing.
                only = (q.get("store", [""])[0] or "").strip()
                limit = 500 if only else 8
                # Track and model identify WHICH arena home to read for sqlite,
                # so the cards compare the same seeding rather than putting the
                # live agent's months of real use next to a benchmark run.
                # Same path-safety rule as the race: only a probe set this
                # server offered, never a browser-supplied path.
                from pathlib import Path as _P

                wanted = (q.get("probes", [""])[0] or "").strip()
                hit = next((s for s in memory_arena.probe_sets() if s["id"] == wanted), None)
                fixture = memory_arena.load_fixture(_P(hit["path"])) if hit else None
                track = hit["track"] if hit else (q.get("track", [""])[0] or "").strip()
                model = (q.get("model", [""])[0] or "").strip()
                self._send(json.dumps(memory_arena.store_contents(
                    limit, only, track=track, model=model, fixture=fixture)).encode(),
                    "application/json")
            except Exception as exc:
                self._send(json.dumps([{"store": "?", "error": f"{type(exc).__name__}: {exc}"}]).encode(),
                           "application/json")
        elif self.path.startswith("/api/memory-arena?") or self.path == "/api/memory-arena":
            # The bake-off fixture, so the Arena's Memory tab can show WHAT is
            # being asked before any of it has been run. It lives in evals/,
            # which a wheel does not ship — a pip-installed Tini answers with
            # `available: false` instead of 500ing on a file that was never
            # meant to be there.
            from tini.ops import memory_arena

            try:
                from pathlib import Path as _P
                from urllib.parse import parse_qs, unquote, urlparse

                wanted = unquote(parse_qs(urlparse(self.path).query).get("probes", [""])[0]).strip()
                sets = memory_arena.probe_sets()
                hit = next((s for s in sets if s["id"] == wanted), None)
                payload = {"available": True, "backends": memory_arena._available_backends(),
                           "sets": sets, "chosen": hit["id"] if hit else "",
                           "models": memory_arena.arena_models(),
                           **memory_arena.load_fixture(_P(hit["path"]) if hit else None)}
                self._send(json.dumps(payload).encode(), "application/json")
            except (OSError, ValueError):
                self._send(json.dumps({"available": False}).encode(), "application/json")
        elif self.path.startswith("/api/models"):
            from urllib.parse import parse_qs, urlparse

            prov = parse_qs(urlparse(self.path).query).get("provider", [None])[0]
            self._send(json.dumps(list_models(prov)).encode(), "application/json")
        elif self.path == "/api/roles":
            conn, user = self._db_user()
            if user is None or not auth.has(user, "admin.roles"):
                self._send_json({"error": "permission_denied"}, 403)
            else:
                self._send_json({"roles": auth.roles(conn), "permissions": auth.PERMISSIONS})
            conn.close()
        elif self.path == "/api/users":
            conn, user = self._db_user()
            if user is None or not auth.has(user, "admin.roles"):
                self._send_json({"error": "permission_denied"}, 403)
            else:
                self._send_json({"users": auth.users(conn), "roles": auth.roles(conn)})
            conn.close()
        elif self.path == "/api/subagents":
            self._send_json(subagents_info())
        elif self.path == "/api/feedback" or self.path.startswith("/api/feedback?"):
            from urllib.parse import parse_qs, urlparse
            conn, _ = self._db_user()
            session_id = parse_qs(urlparse(self.path).query).get("session_id", [None])[0]
            feedbacks = db.get_feedbacks(conn, session_id=session_id)
            conn.close()
            self._send_json({"feedbacks": feedbacks})
        elif self.path == "/api/feedback/stats":
            conn, _ = self._db_user()
            stats = db.get_feedback_stats(conn)
            conn.close()
            self._send_json(stats)
        elif self.path == "/api/social-leads/channels":
            conn, _ = self._db_user()
            data = social_leads.get_social_channels_summary(conn)
            conn.close()
            self._send_json({"channels": data})
        elif self.path == "/api/social-leads/leads" or self.path.startswith("/api/social-leads/leads?"):
            from urllib.parse import parse_qs, urlparse
            conn, _ = self._db_user()
            ch_id = parse_qs(urlparse(self.path).query).get("channel_id", [None])[0]
            leads = social_leads.get_channel_leads(conn, channel_id=ch_id)
            conn.close()
            self._send_json({"leads": leads})
        elif self.path.startswith("/api/kg/entities"):
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            conn, _ = self._db_user()
            try:
                if q.get("id"):
                    try:
                        self._send_json(kg_admin.entity_view(conn, int(q["id"][0])))
                    except (ValueError, KeyError):
                        self._send_json({"error": "entity_not_found"}, 404)
                else:
                    self._send_json({"entities": kg_admin.list_entities(conn, (q.get("q") or [""])[0])})
            finally:
                conn.close()
        elif self.path == "/api/lessons":
            conn, _ = self._db_user()
            try:
                self._send_json({"lessons": lessons.list_proposals(conn)})
            finally:
                conn.close()
        elif self.path == "/api/kg/proposals":
            conn, _ = self._db_user()
            try:
                self._send_json({"proposals": kg_proposals.list_proposals(conn)})
            finally:
                conn.close()
        elif self.path == "/api/crm/contacts" or self.path.startswith("/api/crm/contacts?"):
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            conn, _ = self._db_user()
            try:
                try:
                    page = max(1, int((q.get("page") or ["1"])[0]))
                except ValueError:
                    page = 1
                self._send_json(retention.contacts_page(
                    conn, date.today(), include_demo=(q.get("demo") or ["0"])[0] == "1", q=(q.get("q") or [""])[0],
                    offset=(page - 1) * retention.PAGE_ROWS, rows_only=(q.get("rows") or ["0"])[0] == "1"))
            finally:
                conn.close()
        elif self.path.startswith("/api/crm/contacts/detail"):
            from urllib.parse import parse_qs, urlparse
            conn, _ = self._db_user()
            try:
                try:
                    found = retention.contact_detail(
                        conn, int((parse_qs(urlparse(self.path).query).get("id") or ["0"])[0]), date.today())
                except ValueError:
                    found = None
                self._send_json(found or {"error": "contact_not_found"}, 200 if found else 404)
            finally:
                conn.close()
        elif self.path == "/api/crm/leads/stats":
            conn, _ = self._db_user()
            stats = social_leads.get_crm_lead_stats(conn)
            conn.close()
            self._send_json(stats)
        elif self.path.startswith("/api/social-leads/jobs/"):
            conn, _ = self._db_user()
            job = social_leads.get_scan_job(conn, int(self.path.rsplit("/", 1)[1].split("?")[0]))
            conn.close()
            self._send_json({"job": job} if job else {"error": "not_found"}, 200 if job else 404)
        elif self.path.startswith("/api/social-leads/login-status"):
            from urllib.parse import parse_qs, urlparse

            from tini.services.scanners import login
            channel = parse_qs(urlparse(self.path).query).get("channel_id", [""])[0]
            self._send_json(login.status(channel))
        elif self.path == "/api/affiliate" or self.path.startswith("/api/affiliate?"):
            from urllib.parse import parse_qs, urlparse

            from tini.ops import affiliate
            conn, _ = self._db_user()
            month = parse_qs(urlparse(self.path).query).get("month", [""])[0]
            self._send_json(affiliate.report(conn, month if len(month) == 7 else ""))
            conn.close()
        elif self.path == "/api/agents" or self.path.startswith("/api/agents/runs"):
            from urllib.parse import parse_qs, urlparse

            from tini.subagents import background
            conn, _ = self._db_user()
            if self.path == "/api/agents":
                self._send_json({"agents": background.list_agents(conn), "runs": background.list_runs(conn),
                                 "icons": background.AGENT_ICONS,
                                 "tools": background.allowed_tools(sorted(getattr(get_agent().tools, "_tools", {})))})
            else:
                aid = parse_qs(urlparse(self.path).query).get("agent_id", [""])[0]
                self._send_json({"runs": background.list_runs(conn, aid)})
            conn.close()
        elif self.path.startswith("/api/crm/overdue"):
            from tini.ops.overdue import overdue
            agent = get_agent()
            tools = getattr(agent.tools, "_tools", {})
            # Linear lives behind the agent's MCP bridge; read it directly, not via a turn.
            call = ((lambda name, args: tools[name].fn(**args))
                    if "linear_list_issues" in tools else None)
            self._send_json(overdue(load_settings().home, call, refresh="refresh=1" in self.path))
        elif self.path == "/api/crm/upcoming":
            from tini.ops.upcoming import upcoming
            conn, _ = self._db_user()
            self._send_json({"items": upcoming(conn, load_settings().home)})
            conn.close()
        elif self.path == "/api/workflows":
            from tini.services import workflows
            conn, _ = self._db_user()
            workflows.tick(conn)   # catch up on delays now, not only on the timer
            self._send_json({"workflows": workflows.list_workflows(conn),
                             "runs": workflows.list_runs(conn),
                             "drafts": workflows.list_drafts(conn)})
            conn.close()
        elif self.path.startswith("/api/workflows/events?"):
            from urllib.parse import parse_qs, urlparse

            from tini.services import workflows
            conn, _ = self._db_user()
            run_id = int(parse_qs(urlparse(self.path).query).get("run_id", ["0"])[0])
            self._send_json({"events": workflows.run_events(conn, run_id)})
            conn.close()
        elif self.path == "/api/radar":
            from tini.ops import radar, radar_ideas
            conn, _ = self._db_user()
            try:
                radar_ideas.import_legacy(conn, load_settings().home)   # reports from before the table
                radar_ideas.reparse_unparsed(conn)                       # scans a past parser could not split
                self._send_json({**radar.background_status(), **radar_ideas.page_payload(conn)})
            finally:
                conn.close()
        elif self.path == "/api/signal-intelligence/overview" or self.path.startswith("/api/signal-intelligence/overview?"):
            from urllib.parse import parse_qs, urlparse

            conn, _ = self._db_user()
            run_id = parse_qs(urlparse(self.path).query).get("run_id", [None])[0]
            payload = signal_intelligence.get_overview(conn, run_id)
            conn.close()
            run = payload.get("run") or {}
            if str(run.get("status", "")).upper() in {"QUEUED", "RUNNING"}:
                signal_intelligence.start_research_run(run["id"])
            self._send_json(payload)
        elif self.path.startswith("/api/signal-intelligence/runs/"):
            run_id = self.path.split("/api/signal-intelligence/runs/", 1)[1].split("?", 1)[0]
            conn, _ = self._db_user()
            run = signal_intelligence.get_run(conn, run_id)
            if run is None:
                conn.close()
                self._send_json({"error": "research_run_not_found"}, 404)
            else:
                self._send_json({"run": run, **signal_intelligence.get_overview(conn, run_id)})
                conn.close()
        elif self.path.startswith("/api/signal-intelligence/clusters/"):
            cluster_id = self.path.split("/api/signal-intelligence/clusters/", 1)[1].split("?", 1)[0]
            conn, _ = self._db_user()
            cluster = signal_intelligence.get_cluster(conn, cluster_id)
            conn.close()
            if cluster is None:
                self._send_json({"error": "cluster_not_found"}, 404)
            else:
                self._send_json({"cluster": cluster})
        elif self.path == "/api/signal-intelligence/runs":
            conn, _ = self._db_user()
            self._send_json({"run": signal_intelligence.get_latest_run(conn)})
            conn.close()
        elif self.path == "/api/crm/gmail/status":
            from tini.ops import gmail as gmail_ops
            self._send_json(gmail_ops.get_status(load_settings().home))
        elif self.path.startswith("/api/crm/gmail/messages") and "/api/crm/gmail/messages/" not in self.path:
            from urllib.parse import parse_qs, urlparse
            from tini.ops import gmail as gmail_ops
            qs = parse_qs(urlparse(self.path).query)
            q = qs.get("q", [""])[0]
            label_ids = qs.get("labelIds") or None
            page_token = qs.get("pageToken", [None])[0]
            max_results = int(qs.get("maxResults", ["50"])[0])
            try:
                result = gmail_ops.list_messages(
                    load_settings().home, q=q,
                    label_ids=label_ids, page_token=page_token,
                    max_results=max_results,
                )
                self._send_json(result)
            except Exception as exc:
                self._send_json({"error": str(exc)}, 400)
        elif self.path.startswith("/api/crm/gmail/messages/"):
            from tini.ops import gmail as gmail_ops
            message_id = self.path.split("/api/crm/gmail/messages/", 1)[1].split("?")[0]
            try:
                self._send_json(gmail_ops.get_message(load_settings().home, message_id))
            except Exception as exc:
                self._send_json({"error": str(exc)}, 400)
        elif self.path == "/api/crm/gmail/labels":
            from tini.ops import gmail as gmail_ops
            try:
                self._send_json({"labels": gmail_ops.list_labels(load_settings().home)})
            except Exception as exc:
                self._send_json({"error": str(exc)}, 400)
        elif self.path.startswith("/api/webhooks/") or self.path == "/api/webhook":
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = self.rfile.read(length) if length else b""
                payload = json.loads(body.decode("utf-8")) if body else {}
                result = handle_webhook_event(payload)
                self._send_json({"ok": True, **result})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
        elif self.path.startswith("/api/connections/youtube/status"):
            from urllib.parse import parse_qs, urlparse

            from tini.tools.youtube import connect_status

            session_id = parse_qs(urlparse(self.path).query).get("session", [""])[0]
            status = connect_status(session_id)
            if status.get("status") == "connected":
                result = apply_integration("youtube", {
                    "TINI_YOUTUBE": "1",
                    "YOUTUBE_CREDENTIALS_FILE": str(load_settings().home / "credentials.json"),
                    "YOUTUBE_TOKEN_FILE": status["token_file"],
                })
                if not result.ok:
                    status = {"status": "error", "error": result.error or "YouTube connection failed"}
            self._send_json(status)
        elif self.path.startswith("/api/connections/threads/status"):
            from tini.services.scanners.threads import threads_connection_status

            self._send_json(threads_connection_status())
        elif self.path == "/api/youtube/overview":
            from tini.tools.youtube import channel_overview

            try:
                self._send_json({"ok": True, "channel": channel_overview(os.environ)})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
        elif self.path == "/api/youtube/comments":
            from tini.tools.youtube import fetch_all_comments

            try:
                comments = fetch_all_comments(os.environ)
                self._send_json({"ok": True, "comments": comments, "count": len(comments)})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
        elif self.path.startswith("/api/knowledge/"):
            from urllib.parse import parse_qs, unquote, urlparse

            from tini.memory.knowledge.search import search_sources
            from tini.memory.knowledge.store import KnowledgeStore

            conn, user = self._db_user()
            store = KnowledgeStore(conn)
            visible_groups = auth.visible_group_ids(conn, user)
            parsed = urlparse(self.path)
            path = parsed.path
            parts = [unquote(part) for part in path.split("/") if part]
            if parts == ["api", "knowledge", "sources"]:
                payload = {"sources": store.list_sources(visible_group_ids=visible_groups)}
            elif parts == ["api", "knowledge", "groups"]:
                payload = {"groups": store.list_groups(visible_groups)}
            elif len(parts) == 4 and parts[:3] == ["api", "knowledge", "sources"]:
                source = store.get_source(parts[3], visible_groups)
                payload = {"source": source,
                           "versions": store.list_versions(parts[3]) if source else [],
                           "preparation_runs": store.list_preparation_runs(parts[3]) if source else []}
                if payload["source"] is None:
                    payload = {"error": "source_not_found"}
            elif parts == ["api", "knowledge", "search"]:
                query = parse_qs(parsed.query).get("q", [""])[0]
                payload = {"query": query, "results": search_sources(conn, query, visible_group_ids=visible_groups)}
            else:
                payload = {"error": "unknown knowledge route"}
            conn.close()
            self._send_json(payload, 404 if "error" in payload else 200)
        elif self.path.startswith("/api/events"):
            from urllib.parse import parse_qs, urlparse

            raw = parse_qs(urlparse(self.path).query).get("cursor", [None])[0]
            cursor = int(raw) if raw and raw.lstrip("-").isdigit() else None
            self._send(json.dumps(events_since(cursor)).encode(), "application/json")
        elif self.path.startswith("/api/reveal"):
            from urllib.parse import parse_qs, unquote, urlparse

            rel = unquote(parse_qs(urlparse(self.path).query).get("path", [""])[0])
            self._send(json.dumps(reveal_path(rel)).encode(), "application/json")
        elif self.path.startswith("/api/screens/"):
            self._serve_screen(self.path)
        elif self.path.startswith("/static/"):
            self._serve_static(self.path)
        else:
            self._send((STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")

    def _serve_screen(self, path: str) -> None:  # browse_web screenshots (outbox/screens)
        target = screen_path(load_settings().home, path.split("/api/screens/", 1)[1].split("?")[0])
        if target is None:
            self.send_response(404)
            self.end_headers()
            return
        self._send(target.read_bytes(), "image/jpeg")

    def _serve_static(self, path: str) -> None:  # the frontend files
        name = path.split("/static/", 1)[1].split("?")[0]
        target = (STATIC / name).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            self.send_response(404)
            self.end_headers()
            return
        ctype = {".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml",
                 ".html": "text/html; charset=utf-8"}.get(target.suffix, "application/octet-stream")
        self._send(target.read_bytes(), ctype, no_cache=True)

    def _do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        if self.path.startswith("/api/webhooks/") or self.path == "/api/webhook":
            if not verify_webhook_auth(dict(self.headers)):
                self._send_json({"error": "unauthorized"}, 401)
                return
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                result = handle_webhook_event(payload)
                self._send_json({"ok": True, **result})
                return
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
                return
        if self.path == "/api/auth":
            payload = json.loads(self.rfile.read(length) or "{}")
            conn, user = self._db_user()
            action = payload.get("action")
            if action == "setup" and tenancy.enabled():
                # a new organisation's first admin comes from `tini tenant create`,
                # never from whoever reaches its URL first
                self._send_json({"error": "setup is done with `tini tenant create`"}, 403)
            elif action == "setup":
                result = auth.setup_admin(conn, payload.get("username", ""), payload.get("password", ""))
                if result is None:
                    self._send_json({"error": "first admin requires a username and a password of at least 12 characters"}, 400)
                else:
                    token, _ = auth.login(conn, payload["username"], payload["password"])
                    self._send_json({"ok": True, "user": auth.public_user(result)}, headers={
                        "Set-Cookie": f"{auth.SESSION_COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/"})
            elif action == "login":
                token, result = auth.login(conn, payload.get("username", ""), payload.get("password", ""))
                if result is None:
                    self._send_json({"error": "invalid credentials"}, 401)
                else:
                    self._send_json({"ok": True, "user": auth.public_user(result)}, headers={
                        "Set-Cookie": f"{auth.SESSION_COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/"})
            elif action == "logout":
                auth.logout(auth.cookie_session(self.headers))
                self._send_json({"ok": True}, headers={"Set-Cookie": f"{auth.SESSION_COOKIE}=; Max-Age=0; Path=/"})
            else:
                self._send_json({"error": "unknown auth action"}, 400)
            conn.close()
            return
        user = self._guard()
        if self.path.startswith("/api/") and user is None:
            return
        if self.path.startswith("/api/records/inbox"):
            # Raw file body, name in the query: the chat's attach button. The
            # records tools then read it from .tini/inbox/ (tini/records/).
            if not self._require(user, "records.write"):
                return
            from urllib.parse import parse_qs, urlparse

            from tini.records.pipeline import save_to_inbox

            name = (parse_qs(urlparse(self.path).query).get("name") or [""])[0]
            data = self.rfile.read(length) if length <= 10 * 1024 * 1024 else b""
            try:
                if not load_settings().records:
                    raise ValueError("records are off - set TINI_RECORDS=1")
                if length > 10 * 1024 * 1024:
                    raise ValueError("file is larger than 10 MB")
                saved = save_to_inbox(load_settings().home, name, data)
                self._send_json({"ok": True, "name": saved.name})
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path.startswith("/api/knowledge/groups") and not self._require(user, "admin.roles"):
            return
        if self.path.startswith("/api/knowledge") and not self._require(user, "memory.write"):
            return
        if self.path.startswith("/api/signal-intelligence") and not self._require(user, "settings.write"):
            return
        required = {
            "/api/chat": "chat.use", "/api/chat/stream": "chat.use", "/api/voice": "chat.use",
            "/api/radar/run": "settings.write", "/api/radar/idea": "settings.write",
            "/api/agents/save": "settings.write", "/api/agents/delete": "settings.write",
            "/api/agents/run": "settings.write",
            "/api/workflows/save": "settings.write", "/api/workflows/delete": "settings.write",
            "/api/workflows/apply": "settings.write", "/api/workflows/stop": "settings.write",
            "/api/workflows/draft": "settings.write",
            "/api/session": "chat.use", "/api/memory": "memory.write", "/api/query": "settings.read",
            "/api/settings": "settings.write", "/api/connections": "settings.write",
            "/api/connections/test": "settings.write", "/api/providers": "settings.write",
            "/api/connections/youtube/connect": "settings.write",
            "/api/connections/youtube/disconnect": "settings.write",
            "/api/connections/threads/connect": "settings.write",
            "/api/youtube/overview": "settings.read", "/api/youtube/comments": "settings.read",
            "/api/youtube/comments/sync": "settings.read", "/api/youtube/comments/export/drive": "settings.read",
            "/api/pin": "settings.write", "/api/compare/stream": "settings.read",
            "/api/jev-arena/stream": "settings.read",
            "/api/jev-arena/app-benchmark/stream": "settings.read",
            "/api/jev-arena/clear": "settings.read", "/api/jev-arena/delete-run": "settings.read",
            "/api/graph/stream": "chat.use",
            "/api/subagents": "chat.use",
            "/api/feedback": "chat.use",
            "/api/crm/leads/export/drive": "memory.read",
            "/api/kg/proposals/approve": "settings.write",
            "/api/kg/proposals/reject": "settings.write",
            "/api/lessons/approve": "settings.write", "/api/lessons/reject": "settings.write",
            "/api/crm/contacts/demo": "settings.write", "/api/crm/contacts/demo/clear": "settings.write",
            "/api/kg/edge/status": "settings.write", "/api/kg/edge/delete": "settings.write",
            "/api/kg/alias": "settings.write",
            "/api/crm/gmail/status": "memory.read",
            "/api/crm/gmail/labels": "memory.read",
            "/api/crm/gmail/connect": "settings.write",
            "/api/crm/gmail/disconnect": "settings.write",
            "/api/roles": "admin.roles",
            "/api/users": "admin.roles",
        }
        permission = required.get(self.path)
        if permission is None and self.path.startswith("/api/connections/youtube/status"):
            permission = "settings.write"
        if permission is None and self.path.startswith("/api/connections/threads/status"):
            permission = "settings.write"
        if permission and not self._require(user, permission):
            return
        if self.path == "/api/feedback":
            payload = json.loads(self.rfile.read(length) or "{}")
            conn, _ = self._db_user()
            fid = db.add_feedback(
                conn,
                session_id=payload.get("session_id", "default"),
                rating=int(payload.get("rating", 0)),
                turn_id=payload.get("turn_id"),
                category=payload.get("category", ""),
                comment=payload.get("comment", "")
            )
            comment = (payload.get("comment") or "").strip()
            rating = int(payload.get("rating", 0))
            if rating < 0 and comment:
                try:
                    from tini.ops.feedback_loop import process_explicit_feedback
                    process_explicit_feedback(conn, session_id=payload.get("session_id", "default"),
                                              comment=comment, category=payload.get("category", ""))
                except Exception:
                    pass
            conn.close()
            self._send_json({"ok": True, "id": fid})
            return
        if self.path in ("/api/agents/save", "/api/agents/delete", "/api/agents/run"):
            from tini.subagents import background
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                conn, _ = self._db_user()
                try:
                    if self.path == "/api/agents/save":
                        out = {"ok": True, "agent": background.save_agent(conn, payload)}
                    elif self.path == "/api/agents/delete":
                        background.delete_agent(conn, str(payload["id"]))
                        out = {"ok": True}
                    else:
                        if not background.get_agent(conn, str(payload["id"])):
                            raise ValueError("agent not found")
                        background.run_now(load_settings().home, str(payload["id"]), *_background_hooks())
                        out = {"ok": True, "started": True}
                finally:
                    conn.close()
                self._send_json(out)
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path.startswith("/api/workflows/"):
            from tini.services import workflows
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                conn, _ = self._db_user()
                try:
                    if self.path == "/api/workflows/save":
                        wid = workflows.save_workflow(conn, payload.get("id") or None,
                                                      str(payload.get("name") or ""), payload.get("graph") or {})
                        out = {"ok": True, "id": wid, "errors": workflows.validate(payload.get("graph") or {})}
                    elif self.path == "/api/workflows/delete":
                        workflows.delete_workflow(conn, str(payload["id"]))
                        out = {"ok": True}
                    elif self.path == "/api/workflows/apply":
                        ids = [int(i) for i in payload.get("lead_ids") or []]
                        out = {"ok": True, **workflows.start_runs(conn, str(payload["workflow_id"]), ids)}
                    elif self.path == "/api/workflows/stop":
                        workflows.stop_run(conn, int(payload["run_id"]))
                        out = {"ok": True}
                    elif self.path == "/api/workflows/draft":
                        workflows.mark_draft(conn, int(payload["id"]), str(payload.get("status")))
                        out = {"ok": True}
                    else:
                        out = None
                finally:
                    conn.close()
                if out is None:
                    self._send_json({"error": "not_found"}, 404)
                else:
                    self._send_json(out)
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path == "/api/radar/idea":
            from tini.ops import radar_ideas
            payload = json.loads(self.rfile.read(length) or "{}")
            action, idea_id = payload.get("action"), payload.get("id")
            if action not in ("flag", "unflag", "delete") or not isinstance(idea_id, int):
                self._send_json({"ok": False, "error": "need id (int) and action flag|unflag|delete"}, 400)
                return
            conn, _ = self._db_user()
            try:
                done = (radar_ideas.delete_idea(conn, idea_id) if action == "delete"
                        else radar_ideas.set_flag(conn, idea_id, action == "flag"))
            finally:
                conn.close()
            self._send_json({"ok": done}, 200 if done else 404)
            return
        if self.path == "/api/radar/run":
            from tini.ops import radar
            self.rfile.read(length)
            with agent_lock:
                agent = get_agent()
            started = radar.start_background(agent)   # runs on its own thread
            self._send_json({"ok": True, "started": started, **radar.background_status()})
            return
        if self.path == "/api/signal-intelligence/runs":
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                sources = payload.get("sources") or []
                if not isinstance(sources, list):
                    raise ValueError("sources must be a list")
                conn, _ = self._db_user()
                query = payload.get("query", "")
                requested_mode = payload.get("mode")
                mode = requested_mode or ("discover" if not str(query).strip() else "research")
                if str(mode).strip().lower() == "discover":
                    query = ""
                run, created = signal_intelligence.create_research_run(
                    conn,
                    query,
                    sources,
                    mode=mode,
                    region="vietnam",
                    category=payload.get("category", "all"),
                    recency_window=payload.get("recency_window", "30d"),
                )
                conn.close()
                if created:
                    signal_intelligence.start_research_run(run["id"])
                self._send_json({"ok": True, "created": created, "run": run}, 201 if created else 200)
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path.startswith("/api/signal-intelligence/clusters/") and self.path.endswith("/content"):
            try:
                cluster_id = self.path.split("/api/signal-intelligence/clusters/", 1)[1].rsplit("/content", 1)[0]
                payload = json.loads(self.rfile.read(length) or "{}")
                conn, _ = self._db_user()
                content_id = signal_intelligence.save_content_opportunity(
                    conn, cluster_id, str(payload.get("opportunity_id") or ""), payload.get("suggested_angle", ""), payload.get("notes", "")
                )
                conn.close()
                self._send_json({"ok": True, "content_id": content_id}, 201)
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path.startswith("/api/signal-intelligence/opportunities/") and self.path.endswith("/handoff"):
            try:
                opportunity_id = self.path.split("/api/signal-intelligence/opportunities/", 1)[1].rsplit("/handoff", 1)[0]
                conn, _ = self._db_user()
                result = signal_intelligence.handoff_to_crm(conn, opportunity_id)
                conn.close()
                self._send_json({"ok": True, **result}, 201 if result.get("created") else 200)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 409)
            return
        if self.path.startswith("/api/social-leads/jobs/") and self.path.endswith("/cancel"):
            self.rfile.read(length)
            conn, _ = self._db_user()
            job = social_leads.cancel_scan_job(conn, int(self.path.split("/")[-2]))
            conn.close()
            self._send_json({"ok": bool(job), "job": job}, 200 if job else 404)
            return
        if self.path == "/api/social-leads/scan-now":
            payload = json.loads(self.rfile.read(length) or "{}")
            ch_id = payload.get("channel_id", "facebook")
            blocked = social_leads.scan_blocked_reason(ch_id)
            if blocked:
                self._send_json({"ok": False, "error": blocked}, 409)
                return
            conn, _ = self._db_user()
            conn.close()
            # Runs on a thread; the page polls /api/social-leads/jobs/<id> for steps.
            self._send_json({"ok": True, "job": social_leads.start_scan_job(load_settings().home, ch_id)})
            return
        if self.path == "/api/connections/youtube/connect":
            try:
                from tini.tools.youtube import start_connect

                payload = json.loads(self.rfile.read(length) or "{}")
                home = load_settings().home
                credential_file = (payload.get("credential_file") or "").strip() or None
                self._send_json({"ok": True, **start_connect(home, credential_file)})
            except (json.JSONDecodeError, RuntimeError, OSError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path == "/api/connections/youtube/disconnect":
            try:
                from tini.tools.youtube import disconnect

                home = load_settings().home
                disconnect(home)
                result = apply_integration(
                    "youtube", {"TINI_YOUTUBE": ""},
                    ("YOUTUBE_CREDENTIALS_FILE", "YOUTUBE_TOKEN_FILE", "YOUTUBE_CHANNEL_ID"),
                    force=True,
                )
                if not result.ok:
                    self._send_json({"error": result.error or "YouTube disconnect failed"}, 400)
                else:
                    self._send_json({"ok": True})
            except (RuntimeError, OSError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path == "/api/crm/gmail/connect":
            try:
                from tini.ops import gmail as gmail_ops

                payload = json.loads(self.rfile.read(length) or "{}")
                home = load_settings().home
                credential_file = (payload.get("credential_file") or "").strip() or os.environ.get(
                    "GOOGLE_GMAIL_CREDENTIALS_FILE", str(home / "credentials.json")
                )
                previous_credential_file = os.environ.get("GOOGLE_GMAIL_CREDENTIALS_FILE")
                if credential_file != previous_credential_file:
                    os.environ["GOOGLE_GMAIL_CREDENTIALS_FILE"] = credential_file
                gmail_ops.connect(home)
                result = apply_integration(
                    "gmail",
                    {
                        "TINI_GMAIL": "1",
                        "GOOGLE_GMAIL_CREDENTIALS_FILE": credential_file,
                    },
                )
                if not result.ok:
                    self._send_json({"error": result.error or "Gmail connection failed"}, 400)
                else:
                    self._send_json({"ok": True, **gmail_ops.get_status(home)})
            except (RuntimeError, OSError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path == "/api/crm/gmail/disconnect":
            try:
                from tini.ops import gmail as gmail_ops

                home = load_settings().home
                gmail_ops.disconnect(home)
                result = apply_integration("gmail", {"TINI_GMAIL": ""}, force=True)
                if not result.ok:
                    self._send_json({"error": result.error or "Gmail disconnect failed"}, 400)
                else:
                    self._send_json({"ok": True, "connected": False, "email": None})
            except (RuntimeError, OSError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path == "/api/youtube/comments/sync":
            from tini.tools.youtube import fetch_all_comments

            try:
                comments = fetch_all_comments(os.environ)
                self._send_json({"ok": True, "comments": comments, "count": len(comments)})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return
        if self.path == "/api/youtube/comments/export/drive":
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                comments = payload.get("comments") or []
                if not isinstance(comments, list):
                    raise ValueError("comments must be a list")
                comments = [comment for comment in comments if isinstance(comment, dict) and not comment.get("error")]
                if not comments:
                    raise ValueError("No synced comments to export")
                from tini.memory.knowledge.google_drive import upload_csv

                filename = f"YouTube_Comments_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.csv"
                result = upload_csv(load_settings().home, filename, youtube_comments_csv(comments))
                self._send_json({"ok": True, "filename": filename, "drive_url": result["url"], "file_id": result["id"]})
            except (json.JSONDecodeError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            except RuntimeError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self._send_json({"error": f"Google Drive upload failed: {exc}"}, 502)
            return
        if self.path == "/api/crm/leads/export/drive":
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                leads = payload.get("leads") or []
                if not isinstance(leads, list):
                    raise ValueError("leads must be a list")
                content = crm_leads_csv([lead for lead in leads if isinstance(lead, dict)])
                from tini.memory.knowledge.google_drive import upload_csv

                filename = f"CRM_Leads_Export_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.csv"
                result = upload_csv(load_settings().home, filename, content)
                self._send_json({"ok": True, "filename": filename, "drive_url": result["url"], "file_id": result["id"]})
            except (json.JSONDecodeError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            except RuntimeError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self._send_json({"error": f"Google Drive upload failed: {exc}"}, 502)
            return
        if self.path.startswith("/api/knowledge"):
            from urllib.parse import unquote, urlparse

            from tini.memory.knowledge.models import SourceValidationError
            from tini.memory.knowledge.google_drive import sync_file
            from tini.memory.knowledge.preparation import prepare_source
            from tini.memory.knowledge.service import change_source_status
            from tini.memory.knowledge.store import KnowledgeStore
            from tini.memory.knowledge.upload import parse_source_upload

            raw_body = self.rfile.read(length)
            try:
                is_multipart = self.headers.get("Content-Type", "").lower().startswith("multipart/form-data")
                if is_multipart:
                    payload = parse_source_upload(self.headers, raw_body)
                else:
                    payload = json.loads(raw_body or "{}")
            except (SourceValidationError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, 400)
                return
            conn, _ = self._db_user()
            store = KnowledgeStore(conn)
            visible_groups = auth.visible_group_ids(conn, user)
            parsed = urlparse(self.path)
            parts = [unquote(part) for part in parsed.path.split("/") if part]
            try:
                if self.path == "/api/knowledge/drive/sync":
                    file_id = str(payload.get("file_id") or "").strip()
                    if not file_id:
                        raise ValueError("file_id is required")
                    group_id = payload.get("group_id") or None
                    if visible_groups is not None and group_id is not None and group_id not in visible_groups:
                        raise PermissionError("permission_denied")
                    source = sync_file(
                        conn, load_settings().home, file_id,
                        group_id=group_id, expires_at=payload.get("expires_at"),
                    )
                    from tini.memory.ingestion import IngestionService
                    facts = IngestionService(conn).distill_existing_source(
                        source["id"],
                        title=source["title"],
                        content=source.get("content") or "",
                        source_version_id=source.get("current_version_id"),
                    )
                    out = {"source": source, "facts": facts}
                    status = 200
                elif self.path == "/api/knowledge/sources":
                    group_id = payload.get("group_id") or None
                    if visible_groups is not None and group_id is not None and group_id not in visible_groups:
                        raise PermissionError("permission_denied")
                    source = store.create_source(
                        title=payload.get("title", ""),
                        source_type=payload.get("source_type", "text"),
                        content=payload.get("content", ""),
                        origin=payload.get("origin", ""),
                        group_id=group_id,
                        created_by=user["id"],
                        expires_at=payload.get("expires_at"),
                    )
                    from tini.memory.ingestion import IngestionService
                    prepared = prepare_source(conn, source["id"])
                    facts = IngestionService(conn).distill_existing_source(
                        source["id"],
                        title=source["title"],
                        content=payload.get("content", ""),
                        source_version_id=prepared.get("current_version_id") or source["current_version_id"],
                    )
                    out, status = {"source": source, "facts": facts}, 201
                elif self.path == "/api/knowledge/groups":
                    action = payload.get("action", "create")
                    if action == "create":
                        group = store.create_group(payload.get("name", ""), payload.get("description", ""), user["id"])
                        out, status = {"group": group}, 201
                    elif action == "update":
                        group = store.update_group(payload.get("group_id", ""), payload.get("name", ""), payload.get("description", ""))
                        out, status = ({"group": group}, 200) if group else ({"error": "group_not_found"}, 404)
                    elif action == "delete":
                        out, status = {"ok": store.delete_group(payload.get("group_id", ""))}, 200
                    else:
                        out, status = {"error": "unknown group action"}, 400
                elif len(parts) == 4 and parts[:3] == ["api", "knowledge", "sources"]:
                    source_id = parts[3]
                    if store.get_source(source_id, visible_groups) is None:
                        raise PermissionError("permission_denied")
                    target_group = payload.get("group_id", None)
                    if visible_groups is not None and target_group and target_group not in visible_groups:
                        raise PermissionError("permission_denied")
                    out = {"source": store.update_source(source_id, payload)}
                    status = 200
                elif len(parts) == 5 and parts[:3] == ["api", "knowledge", "sources"] and parts[4] == "action":
                    source_id = parts[3]
                    if store.get_source(source_id, visible_groups) is None:
                        raise PermissionError("permission_denied")
                    action = payload.get("action", "")
                    if action == "enable":
                        target = "READY"
                    elif action == "disable":
                        target = "DISABLED"
                    elif action == "remove":
                        target = "REMOVED"
                    elif action == "retry":
                        source = store.get_source(source_id, visible_groups)
                        if source is None:
                            raise ValueError("source not found")
                        if source["status"] != "PENDING":
                            change_source_status(conn, source_id, "PENDING")
                        out = {"source": prepare_source(conn, source_id)}
                        status = 200
                        target = None
                    else:
                        raise ValueError("unknown source action")
                    if target is not None:
                        out = {"source": change_source_status(conn, source_id, target)}
                        status = 200
                else:
                    out, status = {"error": "unknown knowledge route"}, 404
            except PermissionError as exc:
                out, status = {"error": str(exc)}, 403
            except (SourceValidationError, ValueError) as exc:
                out, status = {"error": str(exc)}, 400
            finally:
                conn.close()
            self._send_json(out, status)
            return
        if self.path == "/api/social-leads/config":
            payload = json.loads(self.rfile.read(length) or "{}")
            ch_id = payload.get("channel_id", "facebook")
            kws = payload.get("keywords", [])
            srcs = payload.get("sources", [])
            conn, _ = self._db_user()
            social_leads.update_channel_config(conn, ch_id, kws, srcs)
            conn.close()
            self._send_json({"ok": True, "channel_id": ch_id, "keywords": kws, "sources": srcs})
            return
        if self.path == "/api/crm/leads/update-status":
            payload = json.loads(self.rfile.read(length) or "{}")
            lead_id = payload.get("lead_id")
            new_status = payload.get("status", "NEW")
            conn, _ = self._db_user()
            social_leads.update_lead_status(conn, lead_id, new_status)
            conn.close()
            self._send_json({"ok": True, "lead_id": lead_id, "status": new_status})
            return
        if self.path == "/api/crm/contacts/rows":
            try:
                body = json.loads(self.rfile.read(length) or "{}")
                ids = [int(i) for i in body.get("ids", [])][:5000]
                limit = max(1, min(int(body.get("limit") or retention.SELECTION_ROWS), 200))
                offset = max(0, int(body.get("offset") or 0))
            except (json.JSONDecodeError, TypeError, ValueError):
                self._send_json({"error": "ids must be a list of integers"}, 400)
                return
            conn, _ = self._db_user()
            try:
                self._send_json(retention.rows_for(conn, ids, date.today(), limit, offset))
            finally:
                conn.close()
            return
        if self.path in ("/api/crm/contacts/demo", "/api/crm/contacts/demo/clear"):
            conn, _ = self._db_user()
            try:
                if self.path.endswith("/clear"):
                    self._send_json({"ok": True, **retention.clear_demo(conn)})
                else:
                    self._send_json({"ok": True, "created": retention.seed_demo(conn, date.today())})
            finally:
                conn.close()
            return
        if self.path in ("/api/kg/edge/status", "/api/kg/edge/delete", "/api/kg/alias"):
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                conn, _ = self._db_user()
                try:
                    if self.path.endswith("alias"):
                        kg_admin.add_entity_alias(conn, int(payload.get("entity_id")), str(payload.get("alias") or ""))
                    elif self.path.endswith("delete"):
                        kg_admin.delete_edge(conn, int(payload.get("id")))
                    else:
                        kg_admin.set_edge_status(conn, int(payload.get("id")), str(payload.get("status") or ""))
                finally:
                    conn.close()
                self._send_json({"ok": True})
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        if self.path in ("/api/lessons/approve", "/api/lessons/reject"):
            try:
                lesson_id = int(json.loads(self.rfile.read(length) or "{}").get("id"))
            except (json.JSONDecodeError, TypeError, ValueError):
                self._send_json({"error": "id must be an integer"}, 400)
                return
            conn, _ = self._db_user()
            try:
                if self.path.endswith("approve"):
                    path = lessons.approve(conn, load_settings().home, lesson_id)
                    self._send_json({"ok": True, "written_to": str(path)})
                else:
                    lessons.reject(conn, lesson_id)
                    self._send_json({"ok": True})
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 404)
            finally:
                conn.close()
            return
        if self.path in ("/api/kg/proposals/approve", "/api/kg/proposals/reject"):
            try:
                proposal_id = int(json.loads(self.rfile.read(length) or "{}").get("id"))
            except (json.JSONDecodeError, TypeError, ValueError):
                self._send_json({"error": "id must be an integer"}, 400)
                return
            conn, _ = self._db_user()
            try:
                decide = kg_proposals.approve_proposal if self.path.endswith("approve") else kg_proposals.reject_proposal
                self._send_json({"ok": True, "proposal": decide(conn, proposal_id)})
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 404)
            finally:
                conn.close()
            return
        if self.path == "/api/crm/leads/convert":
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                lead_id = int(payload.get("lead_id"))
            except (json.JSONDecodeError, TypeError, ValueError):
                self._send_json({"error": "lead_id must be an integer"}, 400)
                return
            conn, _ = self._db_user()
            try:
                self._send_json({"ok": True, "contact": contacts.convert_lead(conn, lead_id)})
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 404 if "not found" in str(exc) else 409)
            finally:
                conn.close()
            return
        if self.path == "/api/crm/leads/delete":
            try:
                payload = json.loads(self.rfile.read(length) or "{}")
                lead_id = int(payload.get("lead_id"))
            except (json.JSONDecodeError, TypeError, ValueError):
                self._send_json({"error": "lead_id must be an integer"}, 400)
                return
            conn, _ = self._db_user()
            deleted = social_leads.delete_lead(conn, lead_id)
            conn.close()
            if not deleted:
                self._send_json({"error": "lead_not_found", "lead_id": lead_id}, 404)
            else:
                self._send_json({"ok": True, "lead_id": lead_id})
            return
        if self.path == "/api/roles":
            payload = json.loads(self.rfile.read(length) or "{}")
            conn, _ = self._db_user()
            try:
                out = auth.save_role(conn, payload.get("id"), payload.get("name", ""),
                                     payload.get("description", ""), payload.get("permissions", []),
                                     payload.get("group_ids", []))
            except Exception as exc:
                out = {"error": f"{type(exc).__name__}: {exc}"}
            conn.close()
            self._send_json(out, 200 if out.get("ok") else 400)
            return
        if self.path == "/api/users":
            payload = json.loads(self.rfile.read(length) or "{}")
            conn, _ = self._db_user()
            if payload.get("action") == "update_role":
                out = auth.update_user_role(conn, int(payload.get("user_id", 0) or 0),
                                            int(payload.get("role_id", 0) or 0), actor_id=user["id"])
            elif payload.get("action") == "delete_user":
                out = auth.delete_user(conn, int(payload.get("user_id", 0) or 0), actor_id=user["id"])
            else:
                out = auth.create_user(conn, payload.get("username", ""), payload.get("password", ""),
                                       int(payload.get("role_id", 0) or 0), actor_id=user["id"])
            conn.close()
            self._send_json(out, 200 if out.get("ok") else 400)
            return
        # /api/voice takes a raw audio blob, not JSON — handle it first.
        if self.path == "/api/voice":
            raw = self.rfile.read(length)
            self._send(json.dumps(transcribe_audio(raw)).encode(), "application/json")
            return
        # /api/chat/stream streams harness events (SSE) as the turn runs.
        if self.path == "/api/chat/stream":
            payload = json.loads(self.rfile.read(length) or "{}")
            message = (payload.get("message") or "").strip()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def emit(kind, ev):
                try:
                    self.wfile.write(f"data: {json.dumps({'kind': kind, **ev}, default=str)}\n\n".encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the browser navigated away mid-stream — fine

            if not message:
                emit("done", {"error": "empty message"})
                return
            try:
                chat_stream(message, emit, permissions=user["permissions"], actor_id=user["id"], user=user)
            except Exception as exc:  # surface as a terminal event, don't 500
                emit("done", {"error": f"{type(exc).__name__}: {exc}"})
            return
        # /api/compare/stream races several models, emitting each result as it lands.
        if self.path == "/api/compare/stream":
            payload = json.loads(self.rfile.read(length) or "{}")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def emit(kind, ev):
                try:
                    self.wfile.write(f"data: {json.dumps({'kind': kind, **ev}, default=str)}\n\n".encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            try:
                compare_stream((payload.get("message") or "").strip(), payload.get("models") or [],
                               emit, judge=bool(payload.get("judge")), coding=bool(payload.get("coding")),
                               judge_spec=(payload.get("judge_model") or ""), apple=bool(payload.get("apple")))
            except Exception as exc:
                emit("done", {"error": f"{type(exc).__name__}: {exc}"})
            return
        if self.path == "/api/jev-arena/stream":
            payload = json.loads(self.rfile.read(length) or "{}")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def emit(kind, ev):
                try:
                    self.wfile.write(f"data: {json.dumps({'kind': kind, **ev}, default=str)}\n\n".encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            try:
                jev_arena.run_stream((payload.get("suite") or "").strip(),
                                     (payload.get("baseline") or "").strip(),
                                     payload.get("task"), emit)
            except Exception as exc:
                emit("done", {"error": f"{type(exc).__name__}: {exc}"})
            return
        if self.path == "/api/jev-arena/app-benchmark/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            def emit(kind, event):
                try:
                    payload = json.dumps({"kind": kind, **event}, default=str)
                    self.wfile.write(f"data: {payload}\n\n".encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            try:
                jev_arena.run_app_benchmark(emit)
            except Exception as exc:
                emit("done", {"error": f"Benchmark failed ({type(exc).__name__})"})
            return
        # /api/memory-arena/stream — same shape as the model race above, one dial
        # over: every contestant is the same agent on the same model, and only
        # the semantic store changes.
        if self.path == "/api/memory-arena/clean":
            # Deletes only what a race wrote: the .tini-arena homes for this
            # seed and the tini-arena-<key> partition. It cannot reach the live
            # store or the `tini` partition because it never asks for them by
            # name. Same probe-set validation as the race — a browser-supplied
            # path must never reach the filesystem.
            from pathlib import Path as _P

            from tini.ops import memory_arena

            payload = json.loads(self.rfile.read(length) or "{}")
            wanted = (payload.get("probes") or "").strip()
            hit = next((s for s in memory_arena.probe_sets() if s["id"] == wanted), None)
            fixture = memory_arena.load_fixture(_P(hit["path"])) if hit else None
            track = hit["track"] if hit else (payload.get("track") or "")
            try:
                out = memory_arena.clean_stores(
                    track=track, model=(payload.get("model") or "").strip(), fixture=fixture)
            except Exception as exc:
                out = {"error": f"{type(exc).__name__}: {exc}"}
            self._send(json.dumps(out).encode(), "application/json")
            return
        if self.path == "/api/memory-arena/stream":
            payload = json.loads(self.rfile.read(length) or "{}")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def emit_mem(kind, ev):
                try:
                    self.wfile.write(f"data: {json.dumps({'kind': kind, **ev}, default=str)}\n\n".encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            try:
                # The chosen file must be one this server offered. Echoing a
                # browser-supplied path straight into read_text() would turn a
                # benchmark page into an arbitrary local file reader.
                from pathlib import Path as _P

                from tini.ops import memory_arena

                wanted = (payload.get("probes") or "").strip()
                hit = next((s for s in memory_arena.probe_sets() if s["id"] == wanted), None)
                fixture = memory_arena.load_fixture(_P(hit["path"])) if hit else None
                track = hit["track"] if hit else (payload.get("track") or "example")
                memory_arena.run_arena(payload.get("backends") or ["sqlite"],
                                       track, emit_mem, fixture=fixture,
                                       model=(payload.get("model") or "").strip(),
                                       seed_only=bool(payload.get("seed_only")))
            except Exception as exc:
                emit_mem("done", {"error": f"{type(exc).__name__}: {exc}"})
            return
        if self.path == "/api/graph/stream":
            payload = json.loads(self.rfile.read(length) or "{}")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def emit(kind, ev):
                try:
                    self.wfile.write(f"data: {json.dumps({'kind': kind, **ev}, default=str)}\n\n".encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            graph_stream(payload, emit)
            return
        routes = {"/api/chat": None, "/api/memory": memory_action, "/api/settings": apply_settings,
              "/api/query": run_query, "/api/session": session_action, "/api/pin": pin_action,
              "/api/subagents": subagent_action,
                  "/api/connections": None, "/api/connections/test": None,
                  "/api/providers": None, "/api/connections/threads/connect": None,
                  "/api/compare/clear": compare_clear,
                  "/api/compare/regrade": compare_regrade, "/api/compare/delete_run": compare_delete_run,
                  "/api/jev-arena/clear": lambda _p: jev_arena.clear_history(load_settings().home),
                  "/api/jev-arena/delete-run": lambda p: jev_arena.delete_run(load_settings().home, p.get("ts", ""))}
        if self.path not in routes:
            self.send_response(404)
            self.end_headers()
            return
        payload = json.loads(self.rfile.read(length) or "{}")
        try:
            if self.path == "/api/chat":
                message = (payload.get("message") or "").strip()
                out = chat(message, permissions=user["permissions"], actor_id=user["id"]) if message else {"error": "empty message"}
            elif self.path == "/api/connections":
                result = apply_integration(payload.get("key", ""), payload.get("values") or {},
                                           tuple(payload.get("clear") or ()), force=bool(payload.get("force")))
                if result.ok and payload.get("key") == "notion":
                    invalidate_notion_cache()
                out = asdict(result)
            elif self.path == "/api/connections/test":
                out = asdict(test_integration(payload.get("key", "")))
            elif self.path == "/api/connections/threads/connect":
                from tini.services.scanners.threads import start_threads_connection

                out = {"ok": True, **start_threads_connection()}
            elif self.path == "/api/providers":
                # A payload that only toggles availability goes to the enable/
                # disable path; everything else is the existing provider apply.
                if "disabled" in payload and set(payload) <= {"provider", "disabled"}:
                    out = asdict(apply_provider_disabled(payload.get("provider", ""),
                                                         disabled=bool(payload["disabled"])))
                else:
                    out = asdict(apply_provider(**payload))
            else:
                out = routes[self.path](payload)
        except Exception as exc:  # surface, don't 500 — the browser shows it
            out = {"error": f"{type(exc).__name__}: {exc}"}
        self._send(json.dumps(out, default=str).encode(), "application/json")

    def log_message(self, *args):  # keep the terminal quiet
        pass


_bg_manager = None


def _background_hooks():
    """(runner, deliver, judge) for background agents, bound to the live agent.

    runner: one child loop through the existing sub-agent runner (make_tools), with
            the agent's allowed tools and a timeout — the same path spawn_subagent uses.
    deliver: a chat_log row in the active chat thread + a dashboard alert (toast/badge).
    judge: JEV level check when JEV is enabled (it can only lower the level)."""
    from tini.ops import alerts
    from tini.subagents import background
    from tini.subagents.models import SubAgentSpec

    def runner(cfg: dict) -> str:
        global _bg_manager
        agent = get_agent()
        manager = getattr(agent.tools, "subagent_manager", None) or _bg_manager
        if manager is None:
            from tini.subagents.tools import make_tools
            _, _bg_manager = make_tools(agent.settings, agent.tools, agent.client)
            manager = _bg_manager
        run = manager.spawn(SubAgentSpec(
            task=cfg["goal"] + background.RESULT_CONTRACT, label=f"bg:{cfg['id']}",
            system=f"You are '{cfg['name']}', a background agent of Tini. You run unattended on a "
                   "schedule: gather facts with your tools, never act on the user's behalf.",
            tool_names=tuple(background.allowed_tools(cfg.get("tools") or [])),
            timeout_seconds=180, inherit_tools=False))
        done = manager.wait(run.run_id) or {}
        if done.get("status") != "completed":
            raise RuntimeError(done.get("error") or f"sub-agent {done.get('status', 'failed')}")
        return done.get("result") or ""

    def deliver(cfg: dict, run: dict) -> None:
        from tini.db import connect
        session_id = get_agent().session.session_id
        text = f"**{cfg['name']}** · {run['level'].upper()}\n\n**{run['title']}**\n\n{run['result']}"
        conn = connect(load_settings().home)
        try:
            conn.execute("INSERT INTO chat_log (role, content, session_id, source) VALUES ('assistant', ?, ?, ?)",
                         (text, session_id, f"agent:{cfg['id']}"))
            conn.commit()
        finally:
            conn.close()
        alerts.handle_webhook_event({
            "source": cfg["name"], "type": f"agent.{run['level']}", "entity_id": cfg["id"],
            "priority": {"urgent": "urgent", "warning": "high"}.get(run["level"], "normal"),
            "message": run["title"]})
        if background.should_push(run["level"]):   # reaches the phone too, when Telegram is set up
            from tini.gateway.telegram import push
            push(f"[{run['level'].upper()}] {cfg['name']}: {run['title']}\n\n{run['result'][:3000]}")

    def judge(text: str):
        if not getattr(get_agent().settings, "jev_enabled", False):
            return None, None
        return background.jev_level(text)

    return runner, deliver, judge


def main() -> None:
    # Port precedence: TINI_DASHBOARD_PORT, then the conventional PORT (used by
    # deploy platforms and IDE preview panes), then 9000. If it's taken, walk on.
    base = int(os.getenv("TINI_DASHBOARD_PORT") or os.getenv("PORT") or PORT)
    for port in range(base, base + 10):  # walk past a busy port instead of crashing
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError:
            print(f"port {port} busy, trying {port + 1}…")
            continue
        # One owner for gateway lifecycle: configuration saves can now stop and
        # restart a bot in-process instead of requiring a dashboard restart.
        from tini.gateway.discord import start_in_background as start_discord
        from tini.gateway.supervisor import GatewaySupervisor
        from tini.gateway.telegram import start_in_background as start_telegram
        from tini.gateway.whatsapp import start_in_background as start_whatsapp
        from tini.integrations import (
            INTEGRATIONS,
            register_gateway_reloader,
            register_gateway_status_provider,
        )

        gateway_items = [item for item in INTEGRATIONS if item.reload.value == "gateway"]
        supervisor = GatewaySupervisor(
            {"telegram": start_telegram, "discord": start_discord, "whatsapp": start_whatsapp},
            {item.key: tuple(field.name for field in item.env) for item in gateway_items},
        )
        register_gateway_status_provider(supervisor.status)
        register_gateway_reloader(supervisor.reconcile)
        supervisor.reconcile()
        from tini.services.workflows import start_ticker
        start_ticker(load_settings().home)   # resumes workflow Delay nodes when due
        from tini.subagents import background
        background.start_ticker(load_settings().home, *_background_hooks())   # spec 031
        from tini.ops import watchers
        watchers.start_ticker(load_settings().home, _background_hooks()[1])   # same chat + alert + push delivery
        print(f"Tini dashboard → http://localhost:{port}  (Ctrl-C to stop)")
        try:
            server.serve_forever()
        finally:
            supervisor.shutdown()
        return
    raise SystemExit(f"no free port in {base}–{base + 9}")


if __name__ == "__main__":
    main()
