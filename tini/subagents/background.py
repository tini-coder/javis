"""Background agents: sub-agents that run on their own schedule and report into chat.

Spec: specs/031-background-agents. One background agent = a stored goal + an
allowed tool set + a schedule + a notify threshold. Each run is ONE child loop
through the existing sub-agent runner (SubAgentManager), so there is no second
loop implementation here — only scheduling, the result contract, and delivery.

    tick() every 60s ──► due agents ──► run_agent()
                                         ├─ child loop (restricted tools, timeout)
                                         ├─ parse "LEVEL:" / "TITLE:" from the reply
                                         ├─ JEV may LOWER the level (never raise it)
                                         └─ level >= notify_level and not seen in 24h
                                              → chat_log row + dashboard alert

Agents only read and report. Tools that send, create or delete are refused.
The model runner and JEV are injected, so the evals drive all of this offline.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

LEVELS = ("info", "warning", "urgent")
MIN_INTERVAL_MINUTES = 15
DEDUPE_HOURS = 24
JEV_MIN_CONFIDENCE = 0.6
# Never handed to an unattended agent: anything that acts on the world.
FORBIDDEN_TOOLS = {
    "send_message", "create_user", "update_user_role", "delete_user", "update_lead_status",
    "create_event", "delegate_task", "run_command", "update_soul", "create_skill", "manage_memory",
    "spawn_subagent", "spawn_subagents", "cancel_subagent", "orchestrate_specialists",
}

RESULT_CONTRACT = """

When you finish, end your reply with exactly these two lines:
LEVEL: info | warning | urgent
TITLE: <one short line naming the finding>
Use "urgent" only when the user should act today, "warning" for something worth their
attention soon, "info" when nothing needs them. Do not invent findings; if you found
nothing new, say so and use LEVEL: info."""

# Each agent shows one of these (Lucide names) on the overview timeline, so a kind of agent is
# recognised by its icon. A closed list: an unknown name falls back to "bot".
AGENT_ICONS = {
    "bot": "Chung", "users": "Lead / khách hàng", "mail": "Email", "newspaper": "Tin tức",
    "calendar-clock": "Lịch", "search": "Tìm kiếm", "chart-line": "Số liệu",
    "megaphone": "Marketing / nội dung", "shield-check": "An ninh",
}

SEED_AGENTS = [
    {"id": "lead-watcher", "name": "Lead watcher",
     "goal": "Run a lead scan for the facebook channel, then look at the newest leads. Report people "
             "who clearly want to BUY (software, CRM, website, chatbot, automation): who, what they "
             "need, and the post link. Ignore sellers and chit-chat.",
     "tools": ["trigger_lead_scan", "list_leads"], "schedule": "interval", "every_minutes": 180,
     "notify_level": "warning", "icon": "users"},
    {"id": "inbox-watcher", "name": "Inbox watcher",
     "goal": "Read today's Gmail inbox. Report emails from real people that need a reply or a "
             "decision today (clients, payments, deadlines). Skip newsletters and notifications.",
     "tools": ["read_gmail_today"], "schedule": "daily", "daily_at": "08:00", "notify_level": "warning",
     "icon": "mail"},
    {"id": "niche-news", "name": "Niche news",
     "goal": "Search the web for news from the last 24 hours about AI agents, Claude, MCP and LLM "
             "tooling. Report only major items (new model or tool releases, outages, pricing "
             "changes) with links. Normal news is info.",
     "tools": ["search_web"], "schedule": "daily", "daily_at": "07:00", "notify_level": "warning",
     "icon": "newspaper"},
]


# --- pure helpers --------------------------------------------------------------

def next_run(agent: dict, after: datetime) -> datetime | None:
    """When the agent should run next, or None for manual-only agents."""
    if agent.get("schedule") == "interval":
        minutes = max(MIN_INTERVAL_MINUTES, int(agent.get("every_minutes") or 60))
        return after + timedelta(minutes=minutes)
    if agent.get("schedule") == "daily":
        hh, mm = (int(x) for x in str(agent.get("daily_at") or "08:00").split(":")[:2])
        at = after.replace(hour=hh, minute=mm, second=0, microsecond=0)
        return at if at > after else at + timedelta(days=1)
    return None


def parse_result(text: str) -> tuple[str, str, str]:
    """(level, title, body) from a reply ending in LEVEL:/TITLE: lines. A reply
    without a valid LEVEL is info: an agent that forgets the contract stays quiet."""
    level_m = re.search(r"^\s*LEVEL:\s*(info|warning|urgent)\b", text, re.IGNORECASE | re.MULTILINE)
    title_m = re.search(r"^\s*TITLE:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    body = re.sub(r"^\s*(LEVEL|TITLE):.*$", "", text, flags=re.IGNORECASE | re.MULTILINE).strip()
    level = level_m.group(1).lower() if level_m else "info"
    title = title_m.group(1).strip() if title_m else (body.splitlines() or ["(no title)"])[0][:120]
    return level, title, body


def combine_levels(agent_level: str, jev_level: str | None, jev_confidence: float | None) -> str:
    """JEV can only lower the agent's own level (fewer false alarms), never raise it."""
    if jev_level not in LEVELS or (jev_confidence or 0) < JEV_MIN_CONFIDENCE:
        return agent_level
    return min(agent_level, jev_level, key=LEVELS.index)


def should_notify(level: str, notify_level: str) -> bool:
    return LEVELS.index(level) >= LEVELS.index(notify_level if notify_level in LEVELS else "warning")


def should_push(level: str) -> bool:
    """Whether a delivered finding also goes to the phone. TINI_PUSH_LEVEL sets the floor
    (default urgent); "off" keeps everything in the dashboard."""
    floor = os.getenv("TINI_PUSH_LEVEL", "urgent").strip().lower()
    return floor in LEVELS and level in LEVELS and LEVELS.index(level) >= LEVELS.index(floor)


def _title_key(title: str) -> str:
    return re.sub(r"\W+", " ", title.casefold()).strip()


# Prefixes of tools that change something. Matched on the name after any MCP
# server prefix ("linear_save_issue" -> "save_issue"), so a newly connected MCP
# server's write tools are refused without anyone listing them here.
_ACTING = re.compile(r"(^|_)(save|create|update|delete|send|cancel|spawn|schedule|orchestrate|route|"
                     r"run|delegate|manage|mark|merge|submit|share|unshare|retire|restore|resolve|"
                     r"prepare|trigger_(?!lead_scan))", re.IGNORECASE)
_INTERNAL = {"list_subagents", "get_subagent_result", "demo_word_count", "demo_reverse_text"}


def is_forbidden(tool: str) -> bool:
    return tool in FORBIDDEN_TOOLS or tool in _INTERNAL or bool(_ACTING.search(tool))


def allowed_tools(requested: list[str]) -> list[str]:
    return [t for t in requested if not is_forbidden(t)]


def jev_level(text: str) -> tuple[str | None, float | None]:
    from tini.jev import evaluate_system_one

    q = {"level": {"type": "choice",
                   "instructions": "How urgently does the user need to see this report from a "
                                   "background agent?",
                   "criteria": {"urgent": "The user must act today: a buyer waiting, a deadline, a failure.",
                                "warning": "Worth the user's attention soon, but not today.",
                                "info": "Nothing new or nothing that needs the user."}}}
    answer = evaluate_system_one(text[:4000], q)["answers"]["level"]
    return answer["value"], answer.get("confidence")


# --- persistence -----------------------------------------------------------------

def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    a = dict(r)
    a["tools"] = json.loads(a.get("tools") or "[]")
    a["enabled"] = bool(a["enabled"])
    a["running"] = bool(a["running"])
    return a


def list_agents(conn: sqlite3.Connection) -> list[dict]:
    return [_row(r) for r in conn.execute("SELECT * FROM background_agents ORDER BY name")]


def get_agent(conn: sqlite3.Connection, agent_id: str) -> dict | None:
    return _row(conn.execute("SELECT * FROM background_agents WHERE id = ?", (agent_id,)).fetchone())


def save_agent(conn: sqlite3.Connection, data: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    agent_id = data.get("id") or f"agent-{uuid.uuid4().hex[:8]}"
    schedule = data.get("schedule") if data.get("schedule") in ("manual", "interval", "daily") else "manual"
    every = max(MIN_INTERVAL_MINUTES, int(data.get("every_minutes") or 60))
    daily_at = str(data.get("daily_at") or "08:00")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", daily_at):
        raise ValueError("daily_at must be HH:MM")
    notify = data.get("notify_level") if data.get("notify_level") in LEVELS else "warning"
    tools = allowed_tools([str(t) for t in data.get("tools") or []])
    enabled = bool(data.get("enabled"))
    fields = {"name": str(data.get("name") or "Agent").strip(), "goal": str(data.get("goal") or "").strip(),
              "tools": json.dumps(tools), "schedule": schedule, "every_minutes": every, "daily_at": daily_at,
              "notify_level": notify, "enabled": int(enabled),
              "icon": data.get("icon") if data.get("icon") in AGENT_ICONS else "bot"}
    if not fields["goal"]:
        raise ValueError("goal must not be empty")
    nxt = next_run({**fields, "schedule": schedule}, now) if enabled else None
    fields["next_run_at"] = nxt.isoformat(timespec="seconds") if nxt else None
    conn.execute(
        f"""INSERT INTO background_agents (id, {", ".join(fields)}) VALUES (?, {", ".join("?" * len(fields))})
            ON CONFLICT(id) DO UPDATE SET {", ".join(f"{k} = excluded.{k}" for k in fields)}""",
        (agent_id, *fields.values()))
    conn.commit()
    return get_agent(conn, agent_id)


def delete_agent(conn: sqlite3.Connection, agent_id: str) -> None:
    conn.execute("DELETE FROM background_agent_runs WHERE agent_id = ?", (agent_id,))
    conn.execute("DELETE FROM background_agents WHERE id = ?", (agent_id,))
    conn.commit()


def seed_agents(conn: sqlite3.Connection) -> None:
    """The three example agents, created once and disabled — the user turns them on."""
    for spec in SEED_AGENTS:
        if not get_agent(conn, spec["id"]):
            save_agent(conn, {**spec, "enabled": False})


def list_runs(conn: sqlite3.Connection, agent_id: str = "", limit: int = 50) -> list[dict]:
    q = "SELECT r.*, a.name AS agent_name, a.icon AS agent_icon FROM background_agent_runs r LEFT JOIN background_agents a ON a.id = r.agent_id"
    args: tuple = ()
    if agent_id:
        q += " WHERE r.agent_id = ?"
        args = (agent_id,)
    return [dict(r) for r in conn.execute(q + " ORDER BY r.id DESC LIMIT ?", (*args, limit))]


# --- running ---------------------------------------------------------------------

Runner = Callable[[dict], str]            # agent -> reply text (raises on failure/timeout)
Deliver = Callable[[dict, dict], None]    # (agent, run) -> post to chat + alert
Judge = Callable[[str], tuple[str | None, float | None]]


def run_agent(conn: sqlite3.Connection, agent: dict, runner: Runner, deliver: Deliver,
              judge: Judge | None = None, now: datetime | None = None) -> dict:
    """One run, start to finish. Returns the run row. Never raises."""
    now = now or datetime.now()
    claimed = conn.execute("UPDATE background_agents SET running = 1 WHERE id = ? AND running = 0",
                           (agent["id"],)).rowcount
    conn.commit()
    if not claimed:   # already running: a second trigger must not start a parallel run
        return {"status": "skipped", "error": "already running"}
    run_id = conn.execute("INSERT INTO background_agent_runs (agent_id, status, started_at) VALUES (?, 'running', ?)",
                          (agent["id"], now.isoformat(timespec="seconds"))).lastrowid
    conn.commit()
    update: dict = {}
    try:
        reply = runner(agent)
        level, title, body = parse_result(reply)
        jev, conf = (None, None)
        if judge:
            try:
                jev, conf = judge(body)
            except Exception:  # noqa: BLE001 — JEV down: keep the agent's own level
                pass
        final = combine_levels(level, jev, conf)
        update = {"status": "completed", "agent_level": level, "jev_level": jev, "level": final,
                  "title": title, "result": body[:6000]}
        if should_notify(final, agent.get("notify_level", "warning")):
            since = (now - timedelta(hours=DEDUPE_HOURS)).isoformat(timespec="seconds")
            seen = conn.execute(
                "SELECT title FROM background_agent_runs WHERE agent_id = ? AND notified = 1 AND started_at >= ?",
                (agent["id"], since)).fetchall()
            if any(_title_key(r["title"] or "") == _title_key(title) for r in seen):
                update["notified"] = 0
                update["note"] = "deduped"
            else:
                deliver(agent, {**update, "id": run_id})
                update["notified"] = 1
    except Exception as exc:  # noqa: BLE001 — a failed run is recorded, not raised
        update = {"status": "failed", "result": f"{type(exc).__name__}: {str(exc)[:500]}"}
    finally:
        nxt = next_run(agent, now) if agent.get("enabled") else None
        conn.execute("UPDATE background_agents SET running = 0, last_run_at = ?, next_run_at = ? WHERE id = ?",
                     (now.isoformat(timespec="seconds"), nxt.isoformat(timespec="seconds") if nxt else None,
                      agent["id"]))
    update["finished_at"] = datetime.now().isoformat(timespec="seconds")
    conn.execute(f"UPDATE background_agent_runs SET {', '.join(f'{k} = ?' for k in update)} WHERE id = ?",
                 (*update.values(), run_id))
    conn.commit()
    return dict(conn.execute("SELECT * FROM background_agent_runs WHERE id = ?", (run_id,)).fetchone())


def due_agents(conn: sqlite3.Connection, now: datetime) -> list[dict]:
    rows = conn.execute("SELECT * FROM background_agents WHERE enabled = 1 AND running = 0 "
                        "AND next_run_at IS NOT NULL AND next_run_at <= ?", (now.isoformat(timespec="seconds"),))
    return [_row(r) for r in rows]


def tick(conn: sqlite3.Connection, runner: Runner, deliver: Deliver, judge: Judge | None = None,
         now: datetime | None = None) -> int:
    now = now or datetime.now()
    agents = due_agents(conn, now)
    for agent in agents:
        run_agent(conn, agent, runner, deliver, judge, now)
    return len(agents)


def start_ticker(home, runner: Runner, deliver: Deliver, judge: Judge | None = None,
                 interval_s: float = 60.0) -> None:
    """Run due agents every minute on a daemon thread with its own connection.
    Agents left 'running' by a crash or restart are released first."""
    import time

    from tini.db import connect

    conn = connect(home)
    conn.execute("UPDATE background_agents SET running = 0")
    conn.execute("UPDATE background_agent_runs SET status = 'failed', result = 'interrupted by restart' "
                 "WHERE status = 'running'")
    seed_agents(conn)
    conn.commit()
    conn.close()

    def loop() -> None:
        while True:
            time.sleep(interval_s)
            try:
                c = connect(home)
                try:
                    tick(c, runner, deliver, judge)
                finally:
                    c.close()
            except Exception as exc:  # noqa: BLE001 — the timer must keep ticking
                print(f"background agent tick failed: {exc}")

    threading.Thread(target=loop, daemon=True, name="background-agents").start()


def run_now(home, agent_id: str, runner: Runner, deliver: Deliver, judge: Judge | None = None) -> bool:
    """'Chạy ngay' from the dashboard: run on a thread, return at once."""
    from tini.db import connect

    def work() -> None:
        c = connect(home)
        try:
            agent = get_agent(c, agent_id)
            if agent:
                run_agent(c, agent, runner, deliver, judge)
        finally:
            c.close()

    threading.Thread(target=work, daemon=True, name=f"agent-{agent_id}").start()
    return True
