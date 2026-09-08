"""One SQLite file (state.db) holds everything Tini remembers and does.

This mirrors the Hermes approach on the whiteboard: SQLite + FTS5, no server.
Open it yourself anytime:  sqlite3 .tini/state.db '.tables'
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
-- Flagship-task artifact: events the calendar tool creates. The deterministic
-- eval asserts directly on rows in this table ("did the meeting trigger?").
CREATE TABLE IF NOT EXISTS calendar_events (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    start TEXT NOT NULL,           -- ISO 8601
    "end" TEXT,
    attendees TEXT DEFAULT '',     -- comma-separated
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now'))
);

-- Semantic memory: durable facts about you, your people, your projects.
CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY,
    subject TEXT NOT NULL,         -- who/what the fact is about, e.g. 'alex'
    content TEXT NOT NULL,         -- the fact itself
    source TEXT DEFAULT 'user',    -- 'user' (told directly) or 'consolidation'
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
    subject, content, content=facts, content_rowid=id
);
CREATE TRIGGER IF NOT EXISTS facts_ai AFTER INSERT ON facts BEGIN
    INSERT INTO facts_fts(rowid, subject, content) VALUES (new.id, new.subject, new.content);
END;
CREATE TRIGGER IF NOT EXISTS facts_ad AFTER DELETE ON facts BEGIN
    INSERT INTO facts_fts(facts_fts, rowid, subject, content) VALUES ('delete', old.id, old.subject, old.content);
END;
CREATE TRIGGER IF NOT EXISTS facts_au AFTER UPDATE ON facts BEGIN
    INSERT INTO facts_fts(facts_fts, rowid, subject, content) VALUES ('delete', old.id, old.subject, old.content);
    INSERT INTO facts_fts(rowid, subject, content) VALUES (new.id, new.subject, new.content);
END;

-- Episodic memory: dated things that happened (past chats, distilled).
CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY,
    happened_at TEXT NOT NULL,     -- ISO 8601 date of the episode
    summary TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(
    summary, content=episodes, content_rowid=id
);
CREATE TRIGGER IF NOT EXISTS episodes_ai AFTER INSERT ON episodes BEGIN
    INSERT INTO episodes_fts(rowid, summary) VALUES (new.id, new.summary);
END;
CREATE TRIGGER IF NOT EXISTS episodes_ad AFTER DELETE ON episodes BEGIN
    INSERT INTO episodes_fts(episodes_fts, rowid, summary) VALUES ('delete', old.id, old.summary);
END;

-- Raw chat log ("save the messages" box). Consolidation reads from here.
-- session_id tags each row with which conversation it belongs to, so the
-- dashboard can offer "New chat" and switch between past sessions (like a
-- chat app). Everything shares this one table — sessions are just a label.
CREATE TABLE IF NOT EXISTS chat_log (
    id INTEGER PRIMARY KEY,
    role TEXT NOT NULL,            -- 'user' | 'assistant'
    content TEXT NOT NULL,
    consolidated INTEGER DEFAULT 0,
    session_id TEXT DEFAULT 'default',
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS auth_roles (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    permissions TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS auth_users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role_id INTEGER NOT NULL REFERENCES auth_roles(id),
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS auth_audit_log (
    id INTEGER PRIMARY KEY,
    actor_id INTEGER,
    action TEXT NOT NULL,
    target_user_id INTEGER,
    result TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Feedback Loop: Explicit user feedback on agent responses.
CREATE TABLE IF NOT EXISTS feedbacks (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL DEFAULT 'default',
    turn_id INTEGER,               -- reference to chat_log row
    rating INTEGER NOT NULL,       -- +1 (up) or -1 (down)
    category TEXT DEFAULT '',      -- 'incorrect_tool', 'hallucination', 'bad_tone', 'formatting', 'wrong_answer'
    comment TEXT DEFAULT '',       -- user feedback notes or corrections
    created_at TEXT DEFAULT (datetime('now'))
);
"""


def _migrate(conn: sqlite3.Connection) -> None:
    """Additive, idempotent column upgrades for databases created before a
    column existed. SQLite has no 'ADD COLUMN IF NOT EXISTS', so we check."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(chat_log)").fetchall()}
    if "session_id" not in cols:
        conn.execute("ALTER TABLE chat_log ADD COLUMN session_id TEXT DEFAULT 'default'")
        conn.commit()
    if "source" not in cols:
        # which gateway a message came in through (cli / voice / telegram / dashboard)
        conn.execute("ALTER TABLE chat_log ADD COLUMN source TEXT DEFAULT 'cli'")
        conn.commit()
    if "meta" not in cols:
        # per-turn telemetry as JSON on the assistant row (gate decision,
        # latency, iterations, tools) — so reopening a thread still shows how
        # each answer was produced, not just the plain text.
        conn.execute("ALTER TABLE chat_log ADD COLUMN meta TEXT")
        conn.commit()


def connect(home: Path, check_same_thread: bool = True) -> sqlite3.Connection:
    # check_same_thread=False lets the dashboard's threaded HTTP server reuse
    # one agent connection across worker threads (guarded by a lock). busy_timeout
    # avoids "database is locked" when the dashboard reads while a chat writes.
    conn = sqlite3.connect(home / "state.db", check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=3000")
    conn.executescript(SCHEMA)
    _seed_auth_roles(conn)
    _migrate(conn)
    return conn


def _seed_auth_roles(conn: sqlite3.Connection) -> None:
    from tini.ops.auth import PERMISSIONS

    all_permissions = ",".join(PERMISSIONS)
    defaults = [
        ("Administrator", "Full dashboard access", all_permissions),
        ("Operator", "Chat, memory and operational tools",
         ",".join(p for p in PERMISSIONS if not p.startswith("admin.") and p != "settings.write")),
        ("Viewer", "Read-only dashboard access",
         ",".join(p for p in PERMISSIONS if p.endswith(".read") or p in {"memory.read", "settings.read"})),
    ]
    conn.executemany("INSERT OR IGNORE INTO auth_roles(name,description,permissions) VALUES(?,?,?)", defaults)
    admin = conn.execute("SELECT id,permissions FROM auth_roles WHERE name='Administrator'").fetchone()
    if admin:
        permissions = set(filter(None, (admin["permissions"] or "").split(",")))
        missing = set(PERMISSIONS) - permissions
        if missing:
            conn.execute("UPDATE auth_roles SET permissions=? WHERE id=?",
                         (",".join(sorted(permissions | missing)), admin["id"]))
    conn.commit()


def add_feedback(conn: sqlite3.Connection, session_id: str, rating: int,
                 turn_id: int | None = None, category: str = "", comment: str = "") -> int:
    """Record explicit user feedback for a turn or session."""
    cur = conn.execute(
        "INSERT INTO feedbacks (session_id, turn_id, rating, category, comment) VALUES (?, ?, ?, ?, ?)",
        (session_id or "default", turn_id, rating, category, comment)
    )
    conn.commit()
    return cur.lastrowid


def get_feedbacks(conn: sqlite3.Connection, session_id: str | None = None, limit: int = 100) -> list[dict]:
    """Retrieve explicit user feedback records."""
    if session_id:
        rows = conn.execute(
            "SELECT * FROM feedbacks WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM feedbacks ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_feedback_stats(conn: sqlite3.Connection) -> dict:
    """Calculate feedback summary metrics for dashboard analytics."""
    total = conn.execute("SELECT COUNT(*) FROM feedbacks").fetchone()[0] or 0
    positive = conn.execute("SELECT COUNT(*) FROM feedbacks WHERE rating > 0").fetchone()[0] or 0
    negative = conn.execute("SELECT COUNT(*) FROM feedbacks WHERE rating < 0").fetchone()[0] or 0
    cat_rows = conn.execute(
        "SELECT category, COUNT(*) as cnt FROM feedbacks WHERE category != '' GROUP BY category"
    ).fetchall()
    categories = {r["category"]: r["cnt"] for r in cat_rows}
    satisfaction_rate = (positive / total * 100.0) if total > 0 else 0.0
    # Satisfaction only describes people who chose to rate an answer. Pair it
    # with coverage and negative-feedback-per-answer so a tiny rated sample is
    # never mistaken for broad user satisfaction.
    assistant_replies = conn.execute(
        "SELECT COUNT(*) FROM chat_log WHERE role = 'assistant'"
    ).fetchone()[0] or 0
    feedback_rate = (total / assistant_replies * 100.0) if assistant_replies else 0.0
    negative_feedback_rate = (negative / assistant_replies * 100.0) if assistant_replies else 0.0
    return {
        "total": total,
        "positive": positive,
        "negative": negative,
        "satisfaction_rate": round(satisfaction_rate, 1),
        "assistant_replies": assistant_replies,
        "feedback_rate": round(feedback_rate, 1),
        "negative_feedback_rate": round(negative_feedback_rate, 1),
        "categories": categories,
    }
