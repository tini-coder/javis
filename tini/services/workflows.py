"""CRM workflows: a drag-and-drop graph (the #crm/workflows builder) applied to leads.

A workflow is a graph of nodes and edges. Applying it to a lead creates a RUN
that walks the graph one node at a time:

    action     draft a message for the lead (crm_message_drafts) — NEVER sends.
               A human reviews it and sends it from their own account, then
               marks it sent; only then does the lead move NEW -> CONTACTED.
    delay      park the run (status 'waiting', wake_at) — tick() resumes it
    condition  branch on the lead: "replied" (RESPONDED/WON) or "converted" (WON);
               the edge marked branch "yes"/"no" is followed
    mutation   set the lead's CRM status and/or add a tag
    safeguard  stop the run if the lead replied / converted

The workflow-wide stopOnReply / stopOnConversion checks run before EVERY step,
so a lead who answers mid-sequence is never drafted another message.

Everything a run does is written to crm_workflow_events, which is what the page
shows. The engine is plain functions over a sqlite connection and an explicit
`now`, so the evals drive it without a clock or a browser.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta

from tini.services.contacts import convert_won_leads

NODE_TYPES = ("action", "delay", "condition", "mutation", "safeguard")
LEAD_STATUSES = ("NEW", "CONTACTED", "RESPONDED", "WON", "CANCELLED")
CONDITIONS = {"replied": ("RESPONDED", "WON"), "converted": ("WON",)}
MAX_STEPS = 50   # per advance(): a cycle in the graph ends the run, not the server


def _ts(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def validate(graph: dict) -> list[str]:
    """Problems that would stop a run partway; empty means it can be applied."""
    nodes, edges = graph.get("nodes") or [], graph.get("edges") or []
    if not nodes:
        return ["Add at least one block."]
    errors = []
    ids = {n["id"] for n in nodes}
    if not _start_node(graph):
        errors.append("No start block: every block has an incoming connection (a loop).")
    for n in nodes:
        cfg, label = n.get("config") or {}, n.get("label") or n["type"]
        if n["type"] not in NODE_TYPES:
            errors.append(f"Unknown block type '{n['type']}'.")
        if n["type"] == "action" and not str(cfg.get("message", "")).strip():
            errors.append(f"{label}: an Action needs a message.")
        if n["type"] == "delay" and not _positive(cfg.get("amount")):
            errors.append(f"{label}: a Delay must wait more than zero.")
        if n["type"] == "condition":
            if cfg.get("event") not in CONDITIONS:
                errors.append(f"{label}: condition must be 'replied' or 'converted'.")
            branches = {e.get("branch") for e in edges if e["from"] == n["id"]}
            if not branches & {"yes", "no"}:
                errors.append(f"{label}: connect at least a Yes or a No branch.")
        if n["type"] == "mutation":
            status = str(cfg.get("status") or "").strip().upper()
            if status and status not in LEAD_STATUSES:
                errors.append(f"{label}: status must be one of {', '.join(LEAD_STATUSES)}.")
            if not status and not str(cfg.get("tag") or "").strip():
                errors.append(f"{label}: set a status or a tag.")
    errors += [f"A connection points to a missing block ({e['to']})."
               for e in edges if e["from"] not in ids or e["to"] not in ids]
    return errors


def _positive(value) -> bool:
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def _start_node(graph: dict) -> dict | None:
    """The first block (in drawing order) that nothing points at."""
    targets = {e["to"] for e in graph.get("edges") or []}
    return next((n for n in graph.get("nodes") or [] if n["id"] not in targets), None)


def _next(graph: dict, node_id: str, branch: str | None = None) -> str | None:
    for e in graph.get("edges") or []:
        if e["from"] == node_id and (branch is None or e.get("branch") == branch):
            return e["to"]
    return None


# --- workflows -------------------------------------------------------------

def save_workflow(conn: sqlite3.Connection, workflow_id: str | None, name: str, graph: dict) -> str:
    workflow_id = workflow_id or f"wf-{uuid.uuid4().hex[:10]}"
    conn.execute(
        """INSERT INTO crm_workflows (id, name, graph, updated_at) VALUES (?, ?, ?, datetime('now'))
           ON CONFLICT(id) DO UPDATE SET name = excluded.name, graph = excluded.graph,
           updated_at = excluded.updated_at""",
        (workflow_id, name.strip() or "Untitled workflow", json.dumps(graph, ensure_ascii=False)))
    conn.commit()
    return workflow_id


def get_workflow(conn: sqlite3.Connection, workflow_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM crm_workflows WHERE id = ?", (workflow_id,)).fetchone()
    return {**dict(row), "graph": json.loads(row["graph"])} if row else None


def list_workflows(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT w.*, (SELECT COUNT(*) FROM crm_workflow_runs r WHERE r.workflow_id = w.id
                        AND r.status IN ('running', 'waiting')) AS active_runs
           FROM crm_workflows w ORDER BY w.updated_at DESC""").fetchall()
    out = []
    for r in rows:
        graph = json.loads(r["graph"])
        out.append({**dict(r), "graph": graph, "errors": validate(graph)})
    return out


def delete_workflow(conn: sqlite3.Connection, workflow_id: str) -> None:
    """Stops its active runs first; their history stays readable."""
    for (run_id,) in conn.execute("SELECT id FROM crm_workflow_runs WHERE workflow_id = ? "
                                  "AND status IN ('running', 'waiting')", (workflow_id,)).fetchall():
        _finish(conn, run_id, "stopped", "Stopped: workflow deleted")
    conn.execute("DELETE FROM crm_workflows WHERE id = ?", (workflow_id,))
    conn.commit()


# --- runs ------------------------------------------------------------------

def start_runs(conn: sqlite3.Connection, workflow_id: str, lead_ids: list[int],
               now: datetime | None = None) -> dict:
    """Apply a workflow to leads. A lead already in an active run of this
    workflow is skipped, so double-clicking Apply never double-messages."""
    now = now or datetime.now(UTC)
    wf = get_workflow(conn, workflow_id)
    if wf is None:
        raise ValueError("workflow not found")
    errors = validate(wf["graph"])
    if errors:
        raise ValueError("Workflow is not ready: " + " ".join(errors))
    start = _start_node(wf["graph"])
    started, skipped = [], []
    for lead_id in lead_ids:
        if not conn.execute("SELECT 1 FROM social_leads WHERE id = ?", (lead_id,)).fetchone():
            skipped.append({"lead_id": lead_id, "reason": "lead not found"})
            continue
        if conn.execute("SELECT 1 FROM crm_workflow_runs WHERE workflow_id = ? AND lead_id = ? "
                        "AND status IN ('running', 'waiting')", (workflow_id, lead_id)).fetchone():
            skipped.append({"lead_id": lead_id, "reason": "already running this workflow"})
            continue
        cur = conn.execute(
            "INSERT INTO crm_workflow_runs (workflow_id, lead_id, current_node, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)", (workflow_id, lead_id, start["id"], _ts(now), _ts(now)))
        _event(conn, cur.lastrowid, None, f"Started '{wf['name']}'", now)
        advance(conn, cur.lastrowid, now)
        started.append(cur.lastrowid)
    conn.commit()
    return {"started": started, "skipped": skipped}


def advance(conn: sqlite3.Connection, run_id: int, now: datetime | None = None) -> str:
    """Walk the run forward until it waits, ends, or stops. Returns its status."""
    now = now or datetime.now(UTC)
    run = conn.execute("SELECT * FROM crm_workflow_runs WHERE id = ?", (run_id,)).fetchone()
    if run is None or run["status"] not in ("running", "waiting"):
        return run["status"] if run else "missing"
    wf = get_workflow(conn, run["workflow_id"])
    if wf is None:
        return _finish(conn, run_id, "stopped", "Stopped: workflow deleted", now)
    graph = wf["graph"]
    nodes = {n["id"]: n for n in graph.get("nodes") or []}
    node_id, wake_at = run["current_node"], run["wake_at"]

    for _ in range(MAX_STEPS):
        if node_id is None:
            return _finish(conn, run_id, "done", "Finished", now)
        node = nodes.get(node_id)
        if node is None:
            return _finish(conn, run_id, "failed", f"Block {node_id} no longer exists", now)
        lead = conn.execute("SELECT * FROM social_leads WHERE id = ?", (run["lead_id"],)).fetchone()
        if lead is None:
            return _finish(conn, run_id, "stopped", "Stopped: lead deleted", now)
        if reason := _global_stop(graph, lead["status"]):
            return _finish(conn, run_id, "stopped", reason, now)

        cfg, kind = node.get("config") or {}, node["type"]
        if kind == "delay":
            if wake_at is None:
                unit = "hours" if cfg.get("unit") == "hours" else "days"
                wake = now + timedelta(**{unit: float(cfg.get("amount") or 1)})
                conn.execute("UPDATE crm_workflow_runs SET status = 'waiting', current_node = ?, "
                             "wake_at = ?, last_event = ?, updated_at = ? WHERE id = ?",
                             (node_id, _ts(wake), f"Waiting until {_ts(wake)} UTC", _ts(now), run_id))
                _event(conn, run_id, node_id, f"Delay {cfg.get('amount')} {unit}", now)
                conn.commit()
                return "waiting"
            if wake_at > _ts(now):
                return "waiting"
            wake_at = None
            conn.execute("UPDATE crm_workflow_runs SET status = 'running', wake_at = NULL WHERE id = ?",
                         (run_id,))
            node_id = _next(graph, node_id)
        elif kind == "action":
            body = _render(cfg.get("message", ""), lead)
            conn.execute("INSERT INTO crm_message_drafts (run_id, lead_id, channel, subject, body, created_at) "
                         "VALUES (?, ?, ?, ?, ?, ?)",
                         (run_id, lead["id"], cfg.get("channel") or "email",
                          _render(cfg.get("subject", ""), lead), body, _ts(now)))
            _event(conn, run_id, node_id, f"Drafted {cfg.get('channel') or 'email'} message for review", now)
            node_id = _next(graph, node_id)
        elif kind == "condition":
            hit = lead["status"] in CONDITIONS.get(cfg.get("event"), ())
            branch = "yes" if hit else "no"
            _event(conn, run_id, node_id, f"If {cfg.get('event')}: {branch}", now)
            node_id = _next(graph, node_id, branch)
        elif kind == "mutation":
            _event(conn, run_id, node_id, _mutate(conn, lead, cfg), now)
            node_id = _next(graph, node_id)
        elif kind == "safeguard":
            if reason := _safeguard_stop(cfg, lead["status"]):
                return _finish(conn, run_id, "stopped", reason, now)
            _event(conn, run_id, node_id, "Safeguard passed", now)
            node_id = _next(graph, node_id)
        else:
            return _finish(conn, run_id, "failed", f"Unknown block type {kind}", now)
        conn.execute("UPDATE crm_workflow_runs SET current_node = ?, updated_at = ? WHERE id = ?",
                     (node_id, _ts(now), run_id))
    return _finish(conn, run_id, "failed", f"Stopped after {MAX_STEPS} steps: the graph loops", now)


def tick(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """Resume every waiting run whose delay is over. The dashboard calls this
    on a timer; returns how many runs it advanced."""
    now = now or datetime.now(UTC)
    due = conn.execute("SELECT id FROM crm_workflow_runs WHERE status = 'waiting' AND wake_at <= ?",
                       (_ts(now),)).fetchall()
    for (run_id,) in due:
        advance(conn, run_id, now)
    conn.commit()
    return len(due)


def stop_run(conn: sqlite3.Connection, run_id: int) -> None:
    _finish(conn, run_id, "stopped", "Stopped by user")


def list_runs(conn: sqlite3.Connection, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        """SELECT r.*, l.author_name AS lead_name, l.status AS lead_status,
                  COALESCE(w.name, '(deleted workflow)') AS workflow_name, w.graph AS graph
           FROM crm_workflow_runs r JOIN social_leads l ON l.id = r.lead_id
           LEFT JOIN crm_workflows w ON w.id = r.workflow_id
           ORDER BY r.updated_at DESC, r.id DESC LIMIT ?""", (limit,)).fetchall()
    out = []
    for r in rows:
        nodes = {n["id"]: n for n in json.loads(r["graph"] or "{}").get("nodes", [])}
        node = nodes.get(r["current_node"]) or {}
        item = {k: r[k] for k in r.keys() if k != "graph"}  # noqa: SIM118 — `in` on a Row tests values
        item["current_label"] = node.get("label") or node.get("type") or ""
        out.append(item)
    return out


def run_events(conn: sqlite3.Connection, run_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM crm_workflow_events WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()]


# --- drafts ----------------------------------------------------------------

def list_drafts(conn: sqlite3.Connection, status: str = "pending") -> list[dict]:
    return [dict(r) for r in conn.execute(
        """SELECT d.*, l.author_name AS lead_name, l.author_profile_url, l.email, l.post_url
           FROM crm_message_drafts d JOIN social_leads l ON l.id = d.lead_id
           WHERE d.status = ? ORDER BY d.id DESC""", (status,)).fetchall()]


def mark_draft(conn: sqlite3.Connection, draft_id: int, status: str) -> None:
    """The human's side of an Action: they sent it themselves (or threw it away)."""
    if status not in ("sent", "discarded"):
        raise ValueError("status must be 'sent' or 'discarded'")
    row = conn.execute("SELECT * FROM crm_message_drafts WHERE id = ?", (draft_id,)).fetchone()
    if row is None:
        raise ValueError("draft not found")
    conn.execute("UPDATE crm_message_drafts SET status = ? WHERE id = ?", (status, draft_id))
    if status == "sent":
        conn.execute("UPDATE social_leads SET status = 'CONTACTED' WHERE id = ? AND status = 'NEW'",
                     (row["lead_id"],))
        if row["run_id"]:
            _event(conn, row["run_id"], None, f"Message marked sent ({row['channel']})", datetime.now(UTC))
    conn.commit()


# --- helpers ---------------------------------------------------------------

def _render(template: str, lead: sqlite3.Row) -> str:
    """{name} {post} {post_url} {channel} — unknown braces are left as typed."""
    values = {"name": lead["author_name"] or "", "post": (lead["content_snippet"] or "")[:200],
              "post_url": lead["post_url"] or "", "channel": lead["channel_id"] or ""}
    out = str(template or "")
    for key, value in values.items():
        out = out.replace("{" + key + "}", value)
    return out


def _mutate(conn: sqlite3.Connection, lead: sqlite3.Row, cfg: dict) -> str:
    done = []
    status = str(cfg.get("status") or "").strip().upper()
    if status in LEAD_STATUSES:
        conn.execute("UPDATE social_leads SET status = ? WHERE id = ?", (status, lead["id"]))
        if status == "WON":
            convert_won_leads(conn)
        done.append(f"status -> {status}")
    tag = str(cfg.get("tag") or "").strip()
    if tag:
        tags = json.loads(lead["tags"] or "[]")
        if tag not in tags:
            tags.append(tag)
            conn.execute("UPDATE social_leads SET tags = ? WHERE id = ?",
                         (json.dumps(tags, ensure_ascii=False), lead["id"]))
        done.append(f"tag '{tag}'")
    return "Updated lead: " + ", ".join(done) if done else "Nothing to update"


def _global_stop(graph: dict, lead_status: str) -> str | None:
    if graph.get("stopOnConversion", True) and lead_status == "WON":
        return "Stopped: lead converted"
    if graph.get("stopOnReply", True) and lead_status == "RESPONDED":
        return "Stopped: lead replied"
    return None


def _safeguard_stop(cfg: dict, lead_status: str) -> str | None:
    if cfg.get("stopOnConversion", True) and lead_status == "WON":
        return "Safeguard: lead converted"
    if cfg.get("stopOnReply", True) and lead_status in ("RESPONDED", "WON"):
        return "Safeguard: lead replied"
    return None


def _event(conn, run_id: int, node_id: str | None, detail: str, now: datetime) -> None:
    conn.execute("INSERT INTO crm_workflow_events (run_id, node_id, detail, created_at) VALUES (?, ?, ?, ?)",
                 (run_id, node_id, detail, _ts(now)))
    conn.execute("UPDATE crm_workflow_runs SET last_event = ? WHERE id = ?", (detail, run_id))


def _finish(conn, run_id: int, status: str, detail: str, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    conn.execute("UPDATE crm_workflow_runs SET status = ?, wake_at = NULL, updated_at = ? WHERE id = ?",
                 (status, _ts(now), run_id))
    _event(conn, run_id, None, detail, now)
    conn.commit()
    return status


def start_ticker(home, interval_s: float = 60.0) -> None:
    """Resume due Delay nodes every `interval_s` on a daemon thread (the dashboard
    starts one). It opens its own connection: a sqlite handle belongs to the
    thread that made it."""
    import threading
    import time

    from tini.db import connect

    def loop() -> None:
        while True:
            time.sleep(interval_s)
            try:
                conn = connect(home)
                try:
                    tick(conn)
                finally:
                    conn.close()
            except Exception as exc:  # noqa: BLE001 — a bad tick must not kill the timer
                print(f"workflow tick failed: {exc}")

    threading.Thread(target=loop, daemon=True, name="workflow-ticker").start()
