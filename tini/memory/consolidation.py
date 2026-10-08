"""Consolidation — distilling chats into durable memory, but only sometimes.

The whiteboard's diamond: "only consolidate after N new chats". Running a
summarizer after every message is wasteful and noisy; batching N exchanges
gives the summarizer enough context to extract facts worth keeping.

A cheap model reads the unconsolidated chat log and produces:
  - facts   → semantic memory ("Alex prefers morning meetings")
  - episode → episodic memory ("2026-07-10: planned the Acme demo with Alex")
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

import anthropic

from tini.memory.episodic.store import SqliteEpisodeStore
from tini.memory.semantic.store import SqliteFactStore

SUMMARIZER_PROMPT = """\
You distill a personal assistant's recent conversation into long-term memory.

From the exchanges below, extract:
1. durable facts about the user, their people, projects, or preferences —
   only things worth remembering in a month; skip chit-chat and one-offs.
2. one single-sentence episode summarizing what happened in this conversation.

3. business relations between named things (people, clients, contracts, meetings, emails,
   products), only when the conversation states them. Types: Client, Contact, Contract,
   Opportunity, Email, Meeting, Product, Employee. Relations: DRAFTED (Employee->Contract),
   FOR_CLIENT (Contract/Opportunity->Client), WORKS_AT (Contact->Client), DISCUSSED_IN
   (Client->Meeting), ATTENDED (Contact/Employee->Meeting), MENTIONED_NEED (Meeting/Email->Product),
   ABOUT (Email->Client/Contract/Opportunity), SENT_BY (Email->Contact/Employee).
   "when" is an absolute YYYY-MM-DD date (resolve "yesterday", "3 days ago" from today's date,
   given at the top of the exchanges). "confidence" is 0 to 1: how sure the text states it.
   Return [] when there are none; never guess names.

Reply with ONLY this JSON:
{{"facts": [{{"subject": "<who/what>", "content": "<one sentence>"}}], "episode": "<one sentence>",
 "relations": [{{"src_type": "Employee", "src_name": "<name>", "rel": "DRAFTED", "dst_type": "Contract",
                "dst_name": "<name>", "when": "YYYY-MM-DD", "confidence": 0.9}}]}}

Exchanges:
{log}"""


@dataclass(frozen=True)
class ConsolidationOutcome:
    """Safe operational result for one attempted memory consolidation."""

    status: str
    selected_rows: int
    facts_written: int
    pending_rows: int
    error: str = ""
    graph_edges: int = 0       # relations written straight to the knowledge graph
    graph_proposed: int = 0    # relations queued for a human to approve


def _pending_rows(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM chat_log WHERE consolidated = 0").fetchone()[0]


def _batch_rows(conn, batch_rows: int):
    """Return an oldest-first whole-exchange batch, never splitting a pair."""
    cap = max(2, batch_rows - (batch_rows % 2))
    rows = conn.execute(
        "SELECT id, role, content FROM chat_log WHERE consolidated = 0 ORDER BY id LIMIT ?",
        (cap,),
    ).fetchall()
    return rows[:-1] if len(rows) % 2 else rows


def consolidate_if_due(
    conn,
    client: anthropic.Anthropic,
    small_model: str,
    every_n: int,
    facts: SqliteFactStore,
    episodes: SqliteEpisodeStore,
    batch_rows: int = 24,
    graph: bool = True,
) -> ConsolidationOutcome:
    """Consolidate one bounded batch without ever losing a failed conversation."""
    pending = _pending_rows(conn)
    if pending < every_n * 2:  # each exchange = 2 rows (user + assistant)
        return ConsolidationOutcome("not_due", 0, 0, pending)

    rows = _batch_rows(conn, batch_rows)
    if not rows:
        return ConsolidationOutcome("not_due", 0, 0, pending)

    log = f"(today is {date.today().isoformat()})\n" + "\n".join(f"{r['role']}: {r['content']}" for r in rows)
    try:
        response = client.messages.create(
            model=small_model,
            # generous budget: reasoning models (Kimi K2.6/K3, ...) spend a
            # thinking block BEFORE the JSON, and this prompt carries the whole
            # unconsolidated log (not one short message like the retrieval
            # gate) — 600 was measured truncating kimi-k2.6 to a thinking-only
            # reply (stop_reason=max_tokens, zero text blocks) on a 40-row backlog.
            max_tokens=4096,
            messages=[{"role": "user", "content": SUMMARIZER_PROMPT.format(log=log)}],
        )
    except Exception:
        return ConsolidationOutcome(
            "failed", len(rows), 0, _pending_rows(conn),
            "The memory model request failed. Check the provider, model, and quota; the batch is queued for retry.",
        )
    text = "".join(b.text for b in response.content if b.type == "text")
    try:
        if "{" not in text or "}" not in text:
            raise ValueError("missing JSON object")
        distilled = json.loads(text[text.index("{") : text.rindex("}") + 1])
        if not isinstance(distilled, dict):
            raise TypeError("JSON object required")
    except (ValueError, TypeError, json.JSONDecodeError):
        return ConsolidationOutcome(
            "failed", len(rows), 0, _pending_rows(conn),
            "The memory model returned invalid JSON. The batch is still queued for retry.",
        )

    try:
        facts_written = 0
        for fact in distilled.get("facts", []):
            if fact.get("subject") and fact.get("content"):
                facts.add(fact["subject"], fact["content"], source="consolidation")
                facts_written += 1
        if distilled.get("episode"):
            episodes.add(distilled["episode"], happened_at=date.today().isoformat())

        graph_edges = graph_proposed = 0
        if graph:
            try:   # optional layer: a graph problem must never cost the batch its facts
                from tini.memory.graph import apply_relations

                graph_edges, graph_proposed = apply_relations(
                    conn, distilled.get("relations", []), f"chat:{rows[-1]['id']}", date.today().isoformat())
            except Exception:
                pass

        conn.execute(
            f"UPDATE chat_log SET consolidated = 1 WHERE id IN ({','.join('?' * len(rows))})",
            [r["id"] for r in rows],
        )
        conn.commit()
    except Exception:
        return ConsolidationOutcome(
            "failed", len(rows), 0, _pending_rows(conn),
            "The memory store could not save this batch. The chat remains queued for retry.",
        )
    return ConsolidationOutcome("completed", len(rows), facts_written, _pending_rows(conn),
                                graph_edges=graph_edges, graph_proposed=graph_proposed)
