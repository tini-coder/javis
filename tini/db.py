"""One SQLite file (state.db) holds everything Tini remembers and does.

This mirrors the Hermes approach on the whiteboard: SQLite + FTS5, no server.
Open it yourself anytime:  sqlite3 .tini/state.db '.tables'
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tini.services.lead_scoring import LEARNER_KEYWORDS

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
    source_id TEXT DEFAULT NULL,   -- knowledge source that generated this fact
    source_version_id TEXT DEFAULT NULL, -- exact knowledge version provenance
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

-- Social Lead Scanner: Channels (Facebook, Threads, TikTok, etc.)
CREATE TABLE IF NOT EXISTS social_channels (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    icon TEXT NOT NULL,
    description TEXT NOT NULL,
    active_campaigns_count INTEGER DEFAULT 0,
    active_segments_count INTEGER DEFAULT 0,
    total_leads INTEGER DEFAULT 0,
    growth_7d_percent REAL DEFAULT 0.0,
    leads_added_7d INTEGER DEFAULT 0,
    last_scanned_at TEXT DEFAULT (datetime('now')),
    status TEXT DEFAULT 'ACTIVE',
    target_keywords TEXT DEFAULT '[]',
    target_sources TEXT DEFAULT '[]'
);

-- Social Lead Scanner: Lead Segments / Tệp Lead
CREATE TABLE IF NOT EXISTS lead_segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT NOT NULL REFERENCES social_channels(id),
    name TEXT NOT NULL,
    keywords TEXT DEFAULT '[]',
    source_urls TEXT DEFAULT '[]',
    lead_count INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Social Lead Scanner: Scanned Leads
CREATE TABLE IF NOT EXISTS social_leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT NOT NULL REFERENCES social_channels(id),
    segment_id INTEGER REFERENCES lead_segments(id),
    external_post_id TEXT,
    external_author_id TEXT,
    author_name TEXT NOT NULL,
    company_name TEXT DEFAULT '',
    author_profile_url TEXT DEFAULT '',
    content_snippet TEXT NOT NULL,
    ai_reason TEXT DEFAULT '',
    phone_number TEXT DEFAULT '',
    email TEXT DEFAULT '',
    intent_score INTEGER DEFAULT 50,
    intent_level TEXT DEFAULT 'MEDIUM',
    status TEXT DEFAULT 'NEW',  -- 'NEW' (Vừa quét), 'CONTACTED' (Đã liên hệ), 'RESPONDED' (Phản hồi), 'WON' (Thành công), 'CANCELLED' (Đã huỷ)
    posted_at TEXT DEFAULT (datetime('now')),
    scanned_at TEXT DEFAULT (datetime('now')),
    source_verified INTEGER DEFAULT 0,
    source_metadata TEXT DEFAULT '{}',
    is_demo INTEGER DEFAULT 0
);

-- A lead that became a customer (tini/services/contacts.py). One contact per lead.
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    company_name TEXT DEFAULT '',
    email TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    source_lead_id INTEGER UNIQUE REFERENCES social_leads(id) ON DELETE SET NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Action log (tini/memory/actions.py): every tool call the agent made, verbatim, so
-- "what did I do?" is looked up, not remembered.
CREATE TABLE IF NOT EXISTS action_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tool TEXT NOT NULL,
    args TEXT NOT NULL DEFAULT '{}',
    output TEXT NOT NULL DEFAULT '',
    ok INTEGER NOT NULL DEFAULT 1,
    at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_action_log_tool ON action_log(tool);

-- Enterprise knowledge graph (tini/memory/graph/): entities, other names for them, and
-- typed relations. Every edge carries the record it came from (source_ref).
CREATE TABLE IF NOT EXISTS kg_entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    key TEXT NOT NULL,                 -- email, else the accent-free lowercase name
    props TEXT NOT NULL DEFAULT '{}',
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    UNIQUE (type, key)
);
-- Words about each entity (name + what is known), searchable by content. rowid = kg_entities.id.
CREATE VIRTUAL TABLE IF NOT EXISTS kg_entities_fts USING fts5(name, body);
CREATE TABLE IF NOT EXISTS kg_aliases (
    alias_key TEXT PRIMARY KEY,
    entity_id INTEGER NOT NULL REFERENCES kg_entities(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS kg_edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    src INTEGER NOT NULL REFERENCES kg_entities(id) ON DELETE CASCADE,
    rel TEXT NOT NULL,
    dst INTEGER NOT NULL REFERENCES kg_entities(id) ON DELETE CASCADE,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    source_ref TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',   -- active | superseded
    props TEXT NOT NULL DEFAULT '{}',
    UNIQUE (src, rel, dst, source_ref)
);
-- Triples a model proposed from chat that were not confident enough to write directly.
CREATE TABLE IF NOT EXISTS kg_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    src_type TEXT NOT NULL, src_name TEXT NOT NULL,
    rel TEXT NOT NULL,
    dst_type TEXT NOT NULL, dst_name TEXT NOT NULL,
    ts TEXT NOT NULL,
    confidence REAL NOT NULL,
    source_ref TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | rejected
    created_at TEXT DEFAULT (datetime('now'))
);
-- Learning loop (tini/memory/lessons.py): every lead status change, the lessons a model
-- proposed from feedback and lead outcomes, and how far each run read.
CREATE TABLE IF NOT EXISTS lead_status_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    at TEXT DEFAULT (datetime('now'))
);
CREATE TRIGGER IF NOT EXISTS lead_status_logged AFTER UPDATE OF status ON social_leads
WHEN NEW.status IS NOT OLD.status
BEGIN
    INSERT INTO lead_status_log (lead_id, status) VALUES (NEW.id, NEW.status);
END;
CREATE TABLE IF NOT EXISTS lesson_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,                       -- preference | hypothesis
    lesson TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '',
    applies_to TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | rejected
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS lesson_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    feedback_upto INTEGER NOT NULL,
    lead_event_upto INTEGER NOT NULL,
    proposed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_kg_edges_src ON kg_edges(src);
CREATE INDEX IF NOT EXISTS idx_kg_edges_dst ON kg_edges(dst);

-- Contact retention (tini/services/retention.py): monthly renewal payments per contact, and the
-- drafts a bulk "win them back" action creates. Drafts are only ever written, never sent.
CREATE TABLE IF NOT EXISTS contact_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    paid_at TEXT NOT NULL,                   -- ISO date
    amount INTEGER NOT NULL,                 -- dong
    product TEXT DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_contact_payments ON contact_payments(contact_id, paid_at);
CREATE TABLE IF NOT EXISTS crm_contact_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    batch_id TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'email',
    subject TEXT DEFAULT '',
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | sent | discarded
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_contact_drafts_batch ON crm_contact_drafts(batch_id);

-- Affiliate: programs being watched/joined, the links we publish, monthly numbers per link.
-- A link can point at the content it lives in (content_ref) and the lead it was sent to (lead_id).
CREATE TABLE IF NOT EXISTS affiliate_programs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    url TEXT DEFAULT '',
    reward_type TEXT DEFAULT '',
    reward_value TEXT DEFAULT '',
    reward_duration TEXT DEFAULT '',
    cookie_days INTEGER,
    tags TEXT DEFAULT '[]',
    status TEXT DEFAULT 'watching',  -- 'watching', 'joined', 'dropped'
    notes TEXT DEFAULT '',
    synced_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS affiliate_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    program_id INTEGER NOT NULL REFERENCES affiliate_programs(id),
    label TEXT NOT NULL,
    url TEXT DEFAULT '',
    content_ref TEXT DEFAULT '',
    lead_id INTEGER REFERENCES social_leads(id),
    created_at TEXT DEFAULT (datetime('now')),
    UNIQUE(program_id, label)
);

CREATE TABLE IF NOT EXISTS affiliate_stats (
    link_id INTEGER NOT NULL REFERENCES affiliate_links(id),
    month TEXT NOT NULL,  -- 'YYYY-MM'
    clicks INTEGER DEFAULT 0,
    conversions INTEGER DEFAULT 0,
    earnings REAL DEFAULT 0,
    PRIMARY KEY (link_id, month)
);

-- Content radar: one run per scan, one row per idea (tini/ops/radar_ideas.py)
CREATE TABLE IF NOT EXISTS radar_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    source_file TEXT,
    notes_md TEXT DEFAULT '',
    idea_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS radar_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES radar_runs(id),
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    fields_json TEXT DEFAULT '[]',
    flagged INTEGER DEFAULT 0,
    flagged_at TEXT
);

-- Knowledge source brain: user-managed source records and immutable versions
CREATE TABLE IF NOT EXISTS knowledge_groups (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    created_by INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_role_knowledge_groups (
    role_id INTEGER NOT NULL REFERENCES auth_roles(id) ON DELETE CASCADE,
    group_id TEXT NOT NULL REFERENCES knowledge_groups(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (role_id, group_id)
);
CREATE TABLE IF NOT EXISTS knowledge_access_migrations (
    name TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS knowledge_sources (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    source_type TEXT NOT NULL,
    origin TEXT DEFAULT '',
    group_id TEXT REFERENCES knowledge_groups(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    current_version_id TEXT,
    pending_version_id TEXT,
    expires_at TEXT,
    source_provider TEXT NOT NULL DEFAULT 'upload',
    external_id TEXT,
    external_url TEXT,
    external_mime_type TEXT,
    external_modified_at TEXT,
    external_revision_id TEXT,
    last_synced_at TEXT,
    sync_error TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_error TEXT DEFAULT '',
    created_by INTEGER
);

CREATE TABLE IF NOT EXISTS knowledge_source_versions (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES knowledge_sources(id),
    version_number INTEGER NOT NULL,
    content TEXT NOT NULL,
    content_fingerprint TEXT NOT NULL,
    prepared_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(source_id, version_number)
);

CREATE TABLE IF NOT EXISTS knowledge_passages (
    id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES knowledge_source_versions(id),
    sequence INTEGER NOT NULL,
    text TEXT NOT NULL,
    location TEXT DEFAULT '',
    UNIQUE(version_id, sequence)
);

CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_passages_fts USING fts5(
    text, location, content=knowledge_passages, content_rowid=rowid
);

CREATE TRIGGER IF NOT EXISTS knowledge_passages_ai AFTER INSERT ON knowledge_passages BEGIN
    INSERT INTO knowledge_passages_fts(rowid, text, location) VALUES (new.rowid, new.text, new.location);
END;
CREATE TRIGGER IF NOT EXISTS knowledge_passages_ad AFTER DELETE ON knowledge_passages BEGIN
    INSERT INTO knowledge_passages_fts(knowledge_passages_fts, rowid, text, location)
    VALUES ('delete', old.rowid, old.text, old.location);
END;
CREATE TRIGGER IF NOT EXISTS knowledge_passages_au AFTER UPDATE ON knowledge_passages BEGIN
    INSERT INTO knowledge_passages_fts(knowledge_passages_fts, rowid, text, location)
    VALUES ('delete', old.rowid, old.text, old.location);
    INSERT INTO knowledge_passages_fts(rowid, text, location)
    VALUES (new.rowid, new.text, new.location);
END;

CREATE TABLE IF NOT EXISTS knowledge_preparation_runs (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES knowledge_sources(id),
    version_id TEXT NOT NULL REFERENCES knowledge_source_versions(id),
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    error_message TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS knowledge_citations (
    id TEXT PRIMARY KEY,
    answer_id INTEGER,
    source_id TEXT NOT NULL,
    source_version_id TEXT NOT NULL,
    passage_id TEXT,
    source_title TEXT NOT NULL,
    passage_text TEXT NOT NULL,
    location TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_knowledge_sources_status ON knowledge_sources(status);
CREATE INDEX IF NOT EXISTS idx_knowledge_sources_updated ON knowledge_sources(updated_at);
CREATE INDEX IF NOT EXISTS idx_knowledge_versions_source ON knowledge_source_versions(source_id, version_number);
CREATE INDEX IF NOT EXISTS idx_knowledge_runs_source ON knowledge_preparation_runs(source_id, started_at);

-- Social Lead Scanner: Hourly Posting Activity (0-23h for 14d)
CREATE TABLE IF NOT EXISTS hourly_lead_activity (
    channel_id TEXT NOT NULL REFERENCES social_channels(id),
    hour_of_day INTEGER NOT NULL,  -- 0..23
    lead_count INTEGER DEFAULT 0,
    updated_at TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (channel_id, hour_of_day)
);

-- CRM workflows (tini/services/workflows.py): a drag-and-drop graph, applied to
-- leads. One run per (workflow, lead); every step it takes lands in events.
CREATE TABLE IF NOT EXISTS crm_workflows (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    graph TEXT NOT NULL DEFAULT '{}',     -- {nodes, edges, stopOnReply, stopOnConversion}
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS crm_workflow_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_id TEXT NOT NULL REFERENCES crm_workflows(id),
    lead_id INTEGER NOT NULL REFERENCES social_leads(id),
    status TEXT NOT NULL DEFAULT 'running',   -- running | waiting | done | stopped | failed
    current_node TEXT,
    wake_at TEXT,                              -- set while a Delay node is waiting
    last_event TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_workflow_runs_wake ON crm_workflow_runs(status, wake_at);
CREATE TABLE IF NOT EXISTS crm_workflow_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES crm_workflow_runs(id),
    node_id TEXT,
    detail TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);
-- What an Action node produces: a message for a human to review and send.
CREATE TABLE IF NOT EXISTS crm_message_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER REFERENCES crm_workflow_runs(id),
    lead_id INTEGER NOT NULL REFERENCES social_leads(id),
    channel TEXT NOT NULL,
    subject TEXT DEFAULT '',
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',    -- pending | sent | discarded
    created_at TEXT DEFAULT (datetime('now'))
);

-- Background agents (tini/subagents/background.py, spec 031): sub-agents that run
-- on a schedule and post warnings/urgent findings into chat.
CREATE TABLE IF NOT EXISTS background_agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    goal TEXT NOT NULL,
    tools TEXT NOT NULL DEFAULT '[]',
    schedule TEXT NOT NULL DEFAULT 'manual',    -- manual | interval | daily
    every_minutes INTEGER DEFAULT 60,
    daily_at TEXT DEFAULT '08:00',               -- HH:MM, machine local time
    notify_level TEXT NOT NULL DEFAULT 'warning',
    icon TEXT NOT NULL DEFAULT 'bot',            -- one of background.AGENT_ICONS
    enabled INTEGER NOT NULL DEFAULT 0,
    running INTEGER NOT NULL DEFAULT 0,
    next_run_at TEXT,                            -- local ISO time
    last_run_at TEXT
);
CREATE TABLE IF NOT EXISTS background_agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT NOT NULL,
    status TEXT NOT NULL,                        -- running | completed | failed
    agent_level TEXT, jev_level TEXT, level TEXT,
    title TEXT, result TEXT,
    notified INTEGER DEFAULT 0, note TEXT DEFAULT '',
    started_at TEXT, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_bg_runs_agent ON background_agent_runs(agent_id, id);

-- Proactive watchers (tini/ops/watchers.py): one row per finding delivered, so the
-- same finding is not repeated before its reminder window is up.
CREATE TABLE IF NOT EXISTS proactive_findings (
    key TEXT PRIMARY KEY,
    watcher TEXT NOT NULL,
    level TEXT NOT NULL,
    title TEXT NOT NULL,
    notified_at TEXT NOT NULL
);

-- Social Lead Scanner: Background Scan Jobs
CREATE TABLE IF NOT EXISTS scan_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT NOT NULL REFERENCES social_channels(id),
    trigger_type TEXT DEFAULT 'MANUAL',  -- 'MANUAL' | 'SCHEDULED'
    status TEXT DEFAULT 'PENDING',       -- 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED'
    leads_found_count INTEGER DEFAULT 0,
    error_message TEXT DEFAULT '',
    started_at TEXT DEFAULT (datetime('now')),
    completed_at TEXT
);

-- Signal Intelligence: normalized research runs and explainable opportunity records.
CREATE TABLE IF NOT EXISTS signal_research_runs (
    id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'research',
    region TEXT NOT NULL DEFAULT 'global',
    category TEXT NOT NULL DEFAULT 'all',
    recency_window TEXT NOT NULL DEFAULT '30d',
    status TEXT NOT NULL DEFAULT 'QUEUED',
    requested_sources TEXT NOT NULL DEFAULT '[]',
    source_results TEXT NOT NULL DEFAULT '{}',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    started_at TEXT,
    completed_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS signal_raw_signals (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES signal_research_runs(id),
    source TEXT NOT NULL,
    source_id TEXT DEFAULT '',
    canonical_url TEXT DEFAULT '',
    title TEXT DEFAULT '',
    content_excerpt TEXT DEFAULT '',
    published_at TEXT,
    collected_at TEXT NOT NULL,
    access_state TEXT NOT NULL DEFAULT 'available',
    fingerprint TEXT NOT NULL,
    UNIQUE(run_id, fingerprint)
);

CREATE TABLE IF NOT EXISTS signal_clusters (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES signal_research_runs(id),
    topic TEXT NOT NULL,
    audience TEXT DEFAULT '',
    category TEXT DEFAULT '',
    what_summary TEXT DEFAULT '',
    why_summary TEXT DEFAULT '',
    intent_breakdown TEXT NOT NULL DEFAULT '{}',
    trend_state TEXT DEFAULT 'STABLE',
    trend_window TEXT DEFAULT '',
    trend_change REAL DEFAULT 0,
    evidence_count INTEGER DEFAULT 0,
    first_seen_at TEXT,
    last_seen_at TEXT,
    confidence REAL DEFAULT 0,
    confidence_rationale TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ACTIVE'
);

CREATE TABLE IF NOT EXISTS signal_opportunities (
    id TEXT PRIMARY KEY,
    cluster_id TEXT NOT NULL REFERENCES signal_clusters(id),
    demand_score REAL DEFAULT 0,
    intent_score REAL DEFAULT 0,
    trend_score REAL DEFAULT 0,
    competition_score REAL DEFAULT 0,
    monetization_score REAL DEFAULT 0,
    opportunity_score REAL DEFAULT 0,
    confidence REAL DEFAULT 0,
    recommended_action TEXT DEFAULT '',
    action_rationale TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS signal_evidence (
    id TEXT PRIMARY KEY,
    cluster_id TEXT NOT NULL REFERENCES signal_clusters(id),
    signal_id TEXT NOT NULL REFERENCES signal_raw_signals(id),
    source TEXT NOT NULL,
    source_reference TEXT DEFAULT '',
    excerpt TEXT DEFAULT '',
    published_at TEXT,
    collected_at TEXT NOT NULL,
    relationship TEXT DEFAULT '',
    access_state TEXT NOT NULL DEFAULT 'available'
);

CREATE INDEX IF NOT EXISTS idx_signal_runs_updated ON signal_research_runs(updated_at);
CREATE INDEX IF NOT EXISTS idx_signal_signals_run ON signal_raw_signals(run_id, collected_at);
CREATE INDEX IF NOT EXISTS idx_signal_clusters_run ON signal_clusters(run_id);
CREATE INDEX IF NOT EXISTS idx_signal_opportunities_cluster ON signal_opportunities(cluster_id);
CREATE INDEX IF NOT EXISTS idx_signal_evidence_cluster ON signal_evidence(cluster_id);

CREATE TABLE IF NOT EXISTS signal_product_matches (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT NOT NULL REFERENCES signal_opportunities(id),
    product_name TEXT NOT NULL,
    category TEXT DEFAULT '',
    match_rationale TEXT DEFAULT '',
    program_reference TEXT DEFAULT '',
    verification_state TEXT NOT NULL DEFAULT 'unverified',
    checked_at TEXT
);

CREATE TABLE IF NOT EXISTS signal_content_opportunities (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT NOT NULL REFERENCES signal_opportunities(id),
    cluster_id TEXT NOT NULL REFERENCES signal_clusters(id),
    audience TEXT DEFAULT '',
    problem TEXT DEFAULT '',
    suggested_angle TEXT NOT NULL,
    evidence_summary TEXT DEFAULT '',
    source_date TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Records written into an organisation's system by tini/records. The local
-- connector keeps them here; `key` is the idempotency key (no double invoices).
CREATE TABLE IF NOT EXISTS ext_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector TEXT NOT NULL,
    object TEXT NOT NULL,
    key TEXT NOT NULL,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(connector, object, key)
);

-- What a file WOULD write, waiting for a human's yes (tini/records/pipeline.py).
CREATE TABLE IF NOT EXISTS ext_drafts (
    id TEXT PRIMARY KEY,
    connector TEXT NOT NULL,
    object TEXT NOT NULL,
    source TEXT NOT NULL,
    rows TEXT NOT NULL,
    info TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    committed_at TEXT
);

CREATE TABLE IF NOT EXISTS signal_crm_handoffs (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT NOT NULL UNIQUE REFERENCES signal_opportunities(id),
    cluster_id TEXT NOT NULL REFERENCES signal_clusters(id),
    target_lead_id INTEGER REFERENCES social_leads(id),
    eligibility_reason TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def _migrate(conn: sqlite3.Connection) -> None:
    """Additive, idempotent column upgrades for databases created before a
    column existed. SQLite has no 'ADD COLUMN IF NOT EXISTS', so we check."""
    contact_cols = {r[1] for r in conn.execute("PRAGMA table_info(contacts)").fetchall()}
    if "is_demo" not in contact_cols:
        # sample contacts for the retention block are flagged so they can be hidden or removed alone
        conn.execute("ALTER TABLE contacts ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
        conn.commit()
    agent_cols = {r[1] for r in conn.execute("PRAGMA table_info(background_agents)").fetchall()}
    if "icon" not in agent_cols:
        # each kind of background agent has its own icon on the overview timeline
        conn.execute("ALTER TABLE background_agents ADD COLUMN icon TEXT NOT NULL DEFAULT 'bot'")
        for agent_id, icon in (("lead-watcher", "users"), ("inbox-watcher", "mail"), ("niche-news", "newspaper")):
            conn.execute("UPDATE background_agents SET icon = ? WHERE id = ?", (icon, agent_id))
        conn.commit()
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

    signal_run_cols = {r[1] for r in conn.execute("PRAGMA table_info(signal_research_runs)").fetchall()}
    for name, definition in {
        "mode": "TEXT NOT NULL DEFAULT 'research'",
        "region": "TEXT NOT NULL DEFAULT 'global'",
        "category": "TEXT NOT NULL DEFAULT 'all'",
        "recency_window": "TEXT NOT NULL DEFAULT '30d'",
    }.items():
        if name not in signal_run_cols:
            conn.execute(f"ALTER TABLE signal_research_runs ADD COLUMN {name} {definition}")

    # Migration for social_leads table
    sl_cols = {r[1] for r in conn.execute("PRAGMA table_info(social_leads)").fetchall()}
    if "status" not in sl_cols:
        conn.execute("ALTER TABLE social_leads ADD COLUMN status TEXT DEFAULT 'NEW'")
    if "ai_reason" not in sl_cols:
        conn.execute("ALTER TABLE social_leads ADD COLUMN ai_reason TEXT DEFAULT ''")
    if "company_name" not in sl_cols:
        conn.execute("ALTER TABLE social_leads ADD COLUMN company_name TEXT DEFAULT ''")
    if "post_url" not in sl_cols:
        conn.execute("ALTER TABLE social_leads ADD COLUMN post_url TEXT DEFAULT ''")
    if "source_verified" not in sl_cols:
        conn.execute("ALTER TABLE social_leads ADD COLUMN source_verified INTEGER DEFAULT 0")
    if "source_metadata" not in sl_cols:
        conn.execute("ALTER TABLE social_leads ADD COLUMN source_metadata TEXT DEFAULT '{}'")
    if "is_demo" not in sl_cols:
        conn.execute("ALTER TABLE social_leads ADD COLUMN is_demo INTEGER DEFAULT 0")
    job_cols = {r[1] for r in conn.execute("PRAGMA table_info(scan_jobs)").fetchall()}
    if "progress" not in job_cols:   # JSON [{at, step}], shown live on #crm/scan
        conn.execute("ALTER TABLE scan_jobs ADD COLUMN progress TEXT DEFAULT '[]'")
    if "items" not in job_cols:      # JSON [{author, snippet, url, state, ...}]: the scan's live feed
        conn.execute("ALTER TABLE scan_jobs ADD COLUMN items TEXT DEFAULT '[]'")
    if "tags" not in sl_cols:   # JSON list, written by workflow Tag nodes
        conn.execute("ALTER TABLE social_leads ADD COLUMN tags TEXT DEFAULT '[]'")
    conn.execute(
        "UPDATE social_leads SET is_demo = 1 WHERE channel_id = 'linkedin' "
        "AND external_post_id IS NULL AND is_demo = 0"
    )
    conn.executemany(
        "UPDATE social_leads SET is_demo = 1 WHERE author_name = ? AND content_snippet = ? "
        "AND external_post_id IS NULL AND is_demo = 0",
        SAMPLE_LEAD_KEYS,
    )
    source_cols = {r[1] for r in conn.execute("PRAGMA table_info(knowledge_sources)").fetchall()}
    if "pending_version_id" not in source_cols:
        conn.execute("ALTER TABLE knowledge_sources ADD COLUMN pending_version_id TEXT")
    if "expires_at" not in source_cols:
        conn.execute("ALTER TABLE knowledge_sources ADD COLUMN expires_at TEXT")
    fact_cols = {r[1] for r in conn.execute("PRAGMA table_info(facts)").fetchall()}
    if "source_id" not in fact_cols:
        conn.execute("ALTER TABLE facts ADD COLUMN source_id TEXT DEFAULT NULL")
    if "source_version_id" not in fact_cols:
        conn.execute("ALTER TABLE facts ADD COLUMN source_version_id TEXT DEFAULT NULL")
    source_columns = {
        "source_provider": "TEXT NOT NULL DEFAULT 'upload'",
        "external_id": "TEXT",
        "external_url": "TEXT",
        "external_mime_type": "TEXT",
        "external_modified_at": "TEXT",
        "external_revision_id": "TEXT",
        "last_synced_at": "TEXT",
        "sync_error": "TEXT DEFAULT ''",
    }
    for name, definition in source_columns.items():
        if name not in source_cols:
            conn.execute(f"ALTER TABLE knowledge_sources ADD COLUMN {name} {definition}")
    marker = conn.execute(
        "SELECT 1 FROM knowledge_access_migrations WHERE name = 'seed_existing_role_groups'"
    ).fetchone()
    if marker is None:
        conn.execute(
            "INSERT OR IGNORE INTO auth_role_knowledge_groups(role_id, group_id) "
            "SELECT r.id, g.id FROM auth_roles r CROSS JOIN knowledge_groups g"
        )
        conn.execute(
            "INSERT INTO knowledge_access_migrations(name) VALUES ('seed_existing_role_groups')"
        )
    conn.commit()


# The UI mock-up rows connect() inserts into an empty leads table. They are illustrations,
# not leads: _migrate() flags them is_demo=1 (by author + text, so a real lead is never
# touched) and the stats, the agent's list_leads and the dashboard treat them accordingly.
SAMPLE_LEAD_KEYS = [
    ("Nguyễn Minh", "Đang hỏi mua căn 2PN Vinhomes Grand Park, ngân sách 3.2 tỷ"),
    ("Trần Thu Hà", "Trưởng phòng Nhân sự đang tìm phần mềm quản lý tuyển dụng cho công ty 200 nhân sự"),
    ("Lê Hoàng Phúc", "Hỏi khoá học tiếng Anh giao tiếp cho con lớp 6, khu vực Cầu Giấy"),
    ("Cơ sở Fine Dining An Nhiên", "Nhà hàng cao cấp Quận 1 — tiềm năng cung cấp suất ăn & rượu vang"),
    ("Phạm Quốc Dũng", "Cần báo giá gói bảo hiểm sức khoẻ cho gia đình 4 người, quyến quyền lợi cao"),
    ("Đỗ Thảo Ngân", "Tìm xưởng gia công mỹ phẩm handmade số lượng nhỏ để khởi nghiệp"),
]


def connect(home: Path, check_same_thread: bool = True) -> sqlite3.Connection:
    # check_same_thread=False lets the dashboard's threaded HTTP server reuse
    # one agent connection across worker threads (guarded by a lock). busy_timeout
    # avoids "database is locked" when the dashboard reads while a chat writes.
    conn = sqlite3.connect(home / "state.db", check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=3000")
    conn.executescript(SCHEMA)
    _seed_auth_roles(conn)
    _seed_social_channels(conn)
    _migrate(conn)
    from tini.services.contacts import convert_won_leads
    convert_won_leads(conn)
    return conn


_LEARNER_KEYWORDS_JSON = json.dumps(LEARNER_KEYWORDS, ensure_ascii=False)


def _seed_social_channels(conn: sqlite3.Connection) -> None:
    """Seed initial Social Lead Scanner channels and mock segments matching UI mockup."""
    channels = [
        ("facebook", "Facebook", "👥", "Tìm khách đang hỏi mua trong hội nhóm & bài đăng Facebook", 6, 6, 18420, 24.0, 1240, "2026-09-08 10:44:00", "ACTIVE"),
        ("threads", "Threads", "#", "Tìm khách nhắc tới nhu cầu của bạn trên Threads theo từ khoá", 3, 3, 9860, 42.0, 980, "2026-09-08 09:26:00", "ACTIVE"),
        ("tiktok", "TikTok", "🎵", "Tìm khách quan tâm qua bình luận & bài đăng trên TikTok", 4, 4, 12540, 65.0, 2180, "2026-09-08 11:02:00", "ACTIVE"),
        ("linkedin", "LinkedIn", "💼", "Tìm khách hàng B2B, quản lý & nhân sự trên LinkedIn", 2, 2, 4210, 15.0, 450, "2026-09-08 08:15:00", "ACTIVE"),
        ("google_maps", "Google Maps", "📍", "Tìm địa điểm, nhà hàng & cơ sở kinh doanh trên Maps", 2, 2, 3600, 18.0, 380, "2026-09-08 09:50:00", "ACTIVE"),
    ]
    conn.executemany(
        """INSERT OR IGNORE INTO social_channels 
           (id, name, icon, description, active_campaigns_count, active_segments_count, total_leads, growth_7d_percent, leads_added_7d, last_scanned_at, status) 
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        channels
    )

    # Public-feed channels (scanners/feeds.py). The keywords and sources are starting points:
    # tune them on the Scan page. Measured 2026-10-04: exact phrases such as "alternative to
    # zapier" or "looking for crm" matched nothing on HN or GitHub in 30 days, loose words
    # matched only noise, so these are the phrases that returned a few real posts. Voz feeds
    # carry titles only, so they score less reliably.
    feed_channels = [
        ("rss", "RSS, Reddit & Diễn đàn", "RSS",
         "Đọc RSS miễn phí: subreddit, box Voz, Google Alerts, F5Bot/Syften, blog. Không cần đăng nhập",
         _LEARNER_KEYWORDS_JSON,
         '["https://www.reddit.com/r/n8n/new.rss?limit=50", "https://www.reddit.com/r/automation/new.rss?limit=50", '
         '"https://www.reddit.com/r/SaaS/new.rss?limit=50", "https://www.reddit.com/r/learnprogramming/new.rss?limit=50", '
         '"https://www.reddit.com/r/vietnam/new.rss?limit=50", "https://voz.vn/f/lap-trinh-cntt.91/index.rss", '
         '"https://voz.vn/f/phan-mem.13/index.rss", "https://voz.vn/f/tuyen-dung-tim-viec.95/index.rss"]'),
        ("hn", "Hacker News", "HN", "Bài viết và bình luận Hacker News theo từ khóa (API Algolia, không cần key)",
         _LEARNER_KEYWORDS_JSON, "[]"),
        ("github", "GitHub Issues", "GH", "Issue đang mở theo từ khóa (API GitHub; GITHUB_TOKEN để tăng hạn mức)",
         _LEARNER_KEYWORDS_JSON, "[]"),
    ]
    conn.executemany(
        """INSERT OR IGNORE INTO social_channels
           (id, name, icon, description, last_scanned_at, status, target_keywords, target_sources)
           VALUES (?, ?, ?, ?, NULL, 'ACTIVE', ?, ?)""",
        feed_channels,
    )

    # Channels still on an empty or the previous default keyword list move to the learner
    # keywords; anything the user edited is left alone.
    conn.execute(
        "UPDATE social_channels SET target_keywords = ? WHERE target_keywords IN ('[]', '') OR target_keywords IN "
        "('[\"n8n\", \"chatbot for\", \"looking for a developer\", \"hire a developer\"]', "
        "'[\"looking for a developer\", \"hire a developer\", \"n8n consultant\", \"looking for an automation\"]', "
        "'[\"khóa học\", \"lộ trình\", \"học lập trình\", \"tư vấn phần mềm\", \"chatbot\", \"automation\", \"n8n\", "
        "\"AI agent\", \"looking for\", \"alternative\", \"recommend\"]')",
        (_LEARNER_KEYWORDS_JSON,))
    conn.commit()

    # Seed segments if empty
    seg_check = conn.execute("SELECT COUNT(*) FROM lead_segments").fetchone()[0]
    if seg_check == 0:
        segments = [
            ("facebook", "AI Agency", "[\"AI\", \"Automation\", \"Agency\"]", 4500),
            ("facebook", "Khách IT tuyển dụng", "[\"Lập trình\", \"Freelance\", \"Senior Dev\"]", 3200),
            ("facebook", "Spa & thẩm mỹ", "[\"Spa\", \"Thẩm mỹ viện\", \"Làm đẹp\"]", 2800),
            ("facebook", "Bảo hiểm gia đình", "[\"Bảo hiểm\", \"Sức khoẻ\"]", 2100),
            ("threads", "Media Marketing", "[\"Marketing\", \"Agency\", \"Content\"]", 4100),
            ("threads", "Mỹ phẩm handmade", "[\"Mỹ phẩm\", \"Skincare\", \"Son\"]", 3800),
            ("linkedin", "Khách IT tuyển dụng", "[\"Tuyển dụng\", \"HR\"]", 1200),
            ("google_maps", "Nhà cung cấp Fine Dining", "[\"Fine dining\", \"Nhà hàng\", \"Bếp\"]", 5400),
        ]
        conn.executemany(
            "INSERT INTO lead_segments (channel_id, name, keywords, lead_count) VALUES (?, ?, ?, ?)",
            segments
        )

    # Seed sample leads matching exact mockup rows
    lead_check = conn.execute("SELECT COUNT(*) FROM social_leads").fetchone()[0]
    if lead_check == 0:
        sample_leads = [
            ("facebook", 1, "Nguyễn Minh", "", "Đang hỏi mua căn 2PN Vinhomes Grand Park, ngân sách 3.2 tỷ", "✨ Đang hỏi mua căn 2PN Vinhomes Grand Park, ngân...", "0908 217 ***", "", 85, "HIGH", "NEW", "2026-09-08 10:44:00"),
            ("linkedin", 7, "Trần Thu Hà", "", "Trưởng phòng Nhân sự đang tìm phần mềm quản lý tuyển dụng cho công ty 200 nhân sự", "✨ Trưởng phòng Nhân sự đang tìm phần mềm quản lý tuyển...", "", "ha.tran@***.vn", 90, "HIGH", "CONTACTED", "2026-09-08 09:30:00"),
            ("threads", 5, "Lê Hoàng Phúc", "", "Hỏi khoá học tiếng Anh giao tiếp cho con lớp 6, khu vực Cầu Giấy", "✨ Hỏi khoá học tiếng Anh giao tiếp cho con lớp 6, khu vực...", "0987 155 ***", "", 80, "HIGH", "RESPONDED", "2026-09-08 09:15:00"),
            ("google_maps", 8, "Cơ sở Fine Dining An Nhiên", "Cơ sở Fine Dining An Nhiên", "Nhà hàng cao cấp Quận 1 — tiềm năng cung cấp suất ăn & rượu vang", "✨ Nhà hàng cao cấp Quận 1 — tiềm năng cung cấp suất ăn...", "028 3822 ***", "", 95, "HIGH", "WON", "2026-09-08 08:50:00"),
            ("facebook", 4, "Phạm Quốc Dũng", "", "Cần báo giá gói bảo hiểm sức khoẻ cho gia đình 4 người, quyến quyền lợi cao", "✨ Cần báo giá gói bảo hiểm sức khoẻ cho gia đình 4 người...", "0977 034 ***", "", 88, "HIGH", "NEW", "2026-09-08 08:20:00"),
            ("threads", 6, "Đỗ Thảo Ngân", "", "Tìm xưởng gia công mỹ phẩm handmade số lượng nhỏ để khởi nghiệp", "✨ Tìm xưởng gia công mỹ phẩm handmade số lượng nhỏ để...", "0966 128 ***", "", 82, "HIGH", "CONTACTED", "2026-09-08 07:45:00"),
        ]
        conn.executemany(
            """INSERT INTO social_leads 
               (channel_id, segment_id, author_name, company_name, content_snippet, ai_reason, phone_number, email, intent_score, intent_level, status, posted_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            sample_leads
        )

    # Seed 24-hour activity distribution if empty
    act_check = conn.execute("SELECT COUNT(*) FROM hourly_lead_activity").fetchone()[0]
    if act_check == 0:
        hourly_weights = [15, 10, 8, 5, 4, 6, 12, 35, 60, 85, 120, 110, 95, 80, 90, 105, 115, 130, 150, 175, 160, 120, 70, 35]
        for ch_id in ["facebook", "threads", "tiktok", "linkedin", "google_maps"]:
            for h in range(24):
                val = int(hourly_weights[h] * (1.0 + (hash(ch_id + str(h)) % 20) / 100.0))
                conn.execute(
                    "INSERT INTO hourly_lead_activity (channel_id, hour_of_day, lead_count) VALUES (?, ?, ?)",
                    (ch_id, h, val)
                )
    conn.commit()


def _seed_auth_roles(conn: sqlite3.Connection) -> None:
    from tini.ops.auth import PERMISSIONS, hash_password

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
