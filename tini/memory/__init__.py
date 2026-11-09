"""Memory facade — the three pillars behind one small interface.

    procedural  SKILL.md files      how to act
    semantic    facts table (FTS5)  what is durably true
    episodic    episodes table      what happened, when

Plus the two agents that manage them:
    retrieval_gate   decides IF a turn needs memory   (hero moment #1)
    consolidation    distills chats into facts, every N exchanges
    lessons          turns feedback + lead outcomes into lessons to approve
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import anthropic

from tini.config import Settings
from tini.memory import consolidation, lessons, retrieval_gate
from tini.memory.episodic.store import SqliteEpisodeStore
from tini.memory.procedural.loader import SkillLoader
from tini.memory.semantic.store import SqliteFactStore


def bundled_skill_dirs() -> list[Path]:
    """Where the skills that SHIP with Tini live — and why there are two answers.

    Contributors add skills to `skills/` at the repo root: that is what
    CONTRIBUTING.md documents, what CI validates, and what a checkout has. But
    the wheel only packages the `tini/` directory, so a `pip install tini-agent`
    would have found nothing there and silently started with zero skills —
    procedural memory, one of the four pillars, quietly missing. (It did, until
    2026-07-31.) pyproject force-includes the same folder into the wheel at
    `tini/skills`, so an installed Tini finds it next to the code.

    Exactly one of these exists at a time — the package copy only in a built
    wheel, the repo copy only in a checkout — so returning both is not a
    double-load, it is "wherever you installed from, the skills came too".
    """
    here = Path(__file__).resolve()
    return [p for p in (here.parents[1] / "skills", here.parents[2] / "skills") if p.is_dir()]


class Memory:
    def __init__(self, conn: sqlite3.Connection, settings: Settings, client: anthropic.Anthropic,
                 episode_store=None):
        # episode_store: inject an already-built store (the dashboard caches ONE
        # NotionEpisodeStore process-wide — its constructor hits the network,
        # so building one per Memory would re-query Notion on every poll).
        self.conn = conn
        self.settings = settings
        self.client = client
        self.facts = self._make_fact_store(conn, settings)
        self.episodes = episode_store if episode_store is not None else self._make_episode_store(conn, settings)
        self.skills = SkillLoader([*bundled_skill_dirs(), settings.home / "skills"])
        self.last_knowledge_results: list[dict] = []
        self.last_consolidation = consolidation.ConsolidationOutcome("not_due", 0, 0, 0)

    @staticmethod
    def _make_fact_store(conn, settings):
        # Every branch here returns something that satisfies FactStore
        # (semantic/base.py) and is held to it by the conformance suite — which
        # is the whole reason a hosted service can stand in for local SQLite
        # without anything upstream noticing.
        if settings.semantic_store == "supabase":
            from tini.memory.semantic.supabase_store import SupabaseFactStore

            return SupabaseFactStore(settings)
        if settings.semantic_store == "mem0":
            from tini.memory.semantic.mem0_store import Mem0FactStore

            return Mem0FactStore(settings)
        if settings.semantic_store == "zep":
            from tini.memory.semantic.zep_store import ZepFactStore

            return ZepFactStore(settings)
        if settings.semantic_store == "langmem":
            from tini.memory.semantic.langmem_store import LangMemFactStore

            return LangMemFactStore(settings)
        return SqliteFactStore(conn)

    @staticmethod
    def _make_episode_store(conn, settings):
        if settings.episodic_store == "notion":
            from tini.memory.episodic.notion_store import NotionEpisodeStore

            return NotionEpisodeStore()
        return SqliteEpisodeStore(conn)

    # ---- retrieval (gated — see retrieval_gate.py for why)
    def gated_retrieve(self, message: str, notify=None, user: dict | None = None,
                       decision: tuple[bool, str, str] | None = None) -> str:
        """`decision` is a gate answer already in hand (JEV answers it in the
        same request as triage); without one, the gate runs here."""
        if decision is None:
            decision = retrieval_gate.should_retrieve(
                self.client, self.settings.small_model, message,
                jev_enabled=self.settings.jev_enabled,
            )
        retrieve, query, reason = decision
        if notify:
            notify("gate", {"decision": "retrieve" if retrieve else "skip", "reason": reason})
        if not retrieve:
            self.last_knowledge_results = []
            return ""
        found = self.facts.search(query, self.settings.retrieval_top_k)
        found += self.episodes.search(query, top_k=3)
        self.last_knowledge_results = []
        try:
            from tini.memory.knowledge import citations
            from tini.memory.knowledge.search import search_sources

            from tini.ops.auth import visible_group_ids

            knowledge = search_sources(
                self.conn, query, top_k=self.settings.retrieval_top_k,
                visible_group_ids=visible_group_ids(self.conn, user),
            )
            self.last_knowledge_results = knowledge
            if knowledge:   # labelled, so the reply's Sources list only what it used (knowledge/citations.py)
                found.append(citations.INSTRUCTION)
            found += [
                (f"[{citations.label(i)}] [source: {item['source_title']} ({item['source_id']})] "
                 f"{item['passage_text']} (version {item['source_version_id']}; {item['location']})")
                for i, item in enumerate(knowledge, 1)
            ]
        except Exception as exc:
            if notify:
                notify("knowledge_retrieval", {"status": "failed", "error": str(exc)})
        if getattr(self.settings, "knowledge_graph", True):
            try:   # questions with no name in them ("which customer asked about ...") search the graph's words
                from tini.memory.graph import search_entities

                found += search_entities(self.conn, query)
            except Exception:
                pass
        return "\n".join(found)

    def graph_context(self, message: str, notify=None) -> str:
        """Knowledge-graph facts around entities the message names ("" when none). Free to
        call every turn: matching is string lookup, and any failure just means no context."""
        if not getattr(self.settings, "knowledge_graph", True):
            return ""
        try:
            import time

            from tini.memory.graph import context_with_status, ingest_all

            # Pull in new contacts / meetings / sent messages, at most once a minute.
            if time.monotonic() - getattr(self, "_graph_ingested_at", -1e9) > 60:
                ingest_all(self.conn)
                self._graph_ingested_at = time.monotonic()
            text, names, how = context_with_status(self.conn, message)
        except Exception as exc:
            if notify:
                notify("graph_context", {"status": "failed", "error": str(exc)})
            return ""
        if names and notify:
            notify("graph_context", {"status": "ok" if how == "exact" else how, "entities": names,
                                     "lines": text.count("\n- ")})
        return text

    # ---- procedural
    def matching_skills(self, message: str) -> str:
        from tini.memory.procedural.loader import references_for

        matched = self.skills.select(message, jev=bool(getattr(self.settings, "jev_enabled", False)))
        return "\n\n".join(
            "\n\n".join(filter(None, (f"### {s.name}\n{s.body}", references_for(s, message))))
            for s in matched)

    # ---- write paths
    def log_chat(self, user_message: str, reply: str, session_id: str = "default",
                 source: str = "cli", meta: dict | None = None) -> None:
        import json as _json
        self.conn.execute(
            "INSERT INTO chat_log (role, content, session_id, source) VALUES ('user', ?, ?, ?)",
            (user_message, session_id, source),
        )
        # meta (gate/latency/iterations/tools) rides on the assistant row so a
        # reopened thread can render the full turn card, not just the text.
        assistant = self.conn.execute(
            "INSERT INTO chat_log (role, content, session_id, source, meta) VALUES ('assistant', ?, ?, ?, ?)",
            (reply, session_id, source, _json.dumps(meta) if meta else None),
        )
        for citation in (meta or {}).get("knowledge_citations", []):
            self.conn.execute(
                """INSERT INTO knowledge_citations
                   (id, answer_id, source_id, source_version_id, passage_id,
                    source_title, passage_text, location, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))""",
                (
                    f"citation-{assistant.lastrowid}-{citation['passage_id']}",
                    assistant.lastrowid,
                    citation["source_id"],
                    citation["source_version_id"],
                    citation["passage_id"],
                    citation["source_title"],
                    citation["passage_text"],
                    citation.get("location", ""),
                ),
            )
        self.conn.commit()

    # ---- sessions (for the dashboard's chat history + "New chat")
    def session_history(self, session_id: str) -> list[tuple[str, str]]:
        """The (user, assistant) exchanges of one past session, in order — used
        to reload working memory when the user switches back to a conversation."""
        rows = self.conn.execute(
            "SELECT role, content FROM chat_log WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
        pairs, pending = [], None
        for r in rows:
            if r["role"] == "user":
                pending = r["content"]
            elif pending is not None:
                pairs.append((pending, r["content"]))
                pending = None
        return pairs

    def list_sessions(self) -> list[dict]:
        """One row per conversation: id, first user message (the title), message
        count, and when it started — newest first."""
        rows = self.conn.execute(
            """SELECT session_id,
                      COUNT(*) AS messages,
                      MIN(created_at) AS started_at,
                      MAX(created_at) AS last_at
               FROM chat_log GROUP BY session_id ORDER BY last_at DESC"""
        ).fetchall()
        out = []
        for r in rows:
            first = self.conn.execute(
                "SELECT content FROM chat_log WHERE session_id = ? AND role = 'user' ORDER BY id LIMIT 1",
                (r["session_id"],),
            ).fetchone()
            out.append({
                "id": r["session_id"],
                "title": (first["content"][:60] if first else "(empty)"),
                "messages": r["messages"],
                "started_at": r["started_at"],
                "last_at": r["last_at"],
            })
        return out

    def export_markdown(self) -> None:
        """Mirror memory to a human-readable MEMORY.md next to state.db — so the
        whiteboard's `~/.tini/MEMORY.md` box is literally real, and "your memory
        is a file you can open" is true. state.db stays the queryable source of
        truth; this file is a generated view, refreshed after each turn."""
        facts = self.conn.execute(
            "SELECT subject, content FROM facts ORDER BY subject, id"
        ).fetchall()
        eps = self.conn.execute(
            "SELECT happened_at, summary FROM episodes ORDER BY happened_at DESC, id DESC"
        ).fetchall()
        lines = [
            "# Tini memory",
            "",
            ("_A human-readable mirror of what Tini remembers. The source of truth is "
            "`state.db` (the `facts` and `episodes` tables, keyword-searchable via FTS5); "
            "this file is regenerated after every turn._"),
            "",
            f"## Facts — semantic memory ({len(facts)})",
            "",
        ]
        lines += [f"- **{f['subject']}** — {f['content']}" for f in facts] or ["_none yet_"]
        lines += ["", f"## Episodes — episodic memory ({len(eps)})", ""]
        lines += [f"- **{e['happened_at']}** — {e['summary']}" for e in eps] or ["_none yet_"]
        (self.settings.home / "MEMORY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def maybe_consolidate(self, notify=None) -> None:
        self.last_consolidation = consolidation.consolidate_if_due(
            self.conn,
            self.client,
            self.settings.small_model,
            self.settings.consolidate_every,
            self.facts,
            self.episodes,
            self.settings.consolidate_batch_rows,
            graph=getattr(self.settings, "knowledge_graph", True),
        )
        if notify and self.last_consolidation.status != "not_due":
            notify("consolidation", {
                "status": self.last_consolidation.status,
                "new_facts": self.last_consolidation.facts_written,
                "selected_rows": self.last_consolidation.selected_rows,
                "error": self.last_consolidation.error,
                "graph_edges": self.last_consolidation.graph_edges,
                "graph_proposed": self.last_consolidation.graph_proposed,
            })
        # The learning loop rides the same beat: feedback and lead outcomes since the last
        # run become lesson proposals for a human to approve (memory/lessons.py).
        try:
            outcome = lessons.propose_if_due(self.conn, self.client, self.settings.small_model)
            if notify and outcome.proposed:
                notify("lessons", {"proposed": outcome.proposed})
        except Exception:  # noqa: BLE001 — optional layer: never costs the turn or the consolidation
            pass
