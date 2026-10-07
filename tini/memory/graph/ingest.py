"""Filling the graph from records Tini already has. Deterministic: no model, no network.

Each source row becomes entities and edges whose `source_ref` names the row, so running
this again changes nothing and every fact traces back. Only entities the graph already
knows are linked from free text (a calendar title, an attendee list); nothing is invented.
"""

from __future__ import annotations

import sqlite3

from tini.memory.graph.query import match_entities
from tini.memory.graph.store import add_edge, normalize, reindex_entities, upsert_entity


def _edge_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM kg_edges").fetchone()[0]


def ingest_contacts(conn: sqlite3.Connection) -> None:
    """Contact (+ their company as a Client, linked WORKS_AT). What the source lead said they
    want rides along as props, so a contact with no links still has something to tell the agent.
    Phone and email stay out of the prompt (see render_subgraph)."""
    rows = conn.execute(
        """SELECT c.*, l.channel_id, l.intent_level, l.content_snippet
           FROM contacts c LEFT JOIN social_leads l ON l.id = c.source_lead_id""").fetchall()
    for c in rows:
        props = {"company": c["company_name"] or "", "since": (c["created_at"] or "")[:10],
                 "channel": c["channel_id"] or "", "intent": c["intent_level"] or "",
                 "need": (c["content_snippet"] or "")[:200]}
        who = upsert_entity(conn, "Contact", c["name"], email=c["email"] or "",
                            props={k: v for k, v in props.items() if v})
        company = (c["company_name"] or "").strip()
        if company and normalize(company) != normalize(c["name"]):   # a business that is its own contact
            client = upsert_entity(conn, "Client", company)
            add_edge(conn, who, "WORKS_AT", client, f"contacts:{c['id']}", ts=c["created_at"])


def ingest_calendar(conn: sqlite3.Connection) -> None:
    """A Meeting for each calendar event that mentions something the graph knows.

    Clients named in the title, notes or attendees discussed it, people attended it,
    products named in it were mentioned as a need."""
    for ev in conn.execute("SELECT * FROM calendar_events").fetchall():
        text = " ".join(filter(None, [ev["title"], ev["attendees"], ev["notes"]]))
        known = {i: conn.execute("SELECT type FROM kg_entities WHERE id = ?", (i,)).fetchone()[0]
                 for i in match_entities(conn, text, limit=10)}
        links = {i: t for i, t in known.items() if t in ("Client", "Contact", "Employee", "Product")}
        if not links:
            continue
        meeting = upsert_entity(conn, "Meeting", f"{ev['title']} ({ev['start'][:10]})")
        ref, ts = f"calendar:{ev['id']}", ev["start"].replace("T", " ")[:19]
        for entity_id, type_ in links.items():
            if type_ == "Client":
                add_edge(conn, entity_id, "DISCUSSED_IN", meeting, ref, ts=ts)
            elif type_ == "Product":
                add_edge(conn, meeting, "MENTIONED_NEED", entity_id, ref, ts=ts)
            else:
                add_edge(conn, entity_id, "ATTENDED", meeting, ref, ts=ts)


def ingest_sent_messages(conn: sqlite3.Connection) -> None:
    """Messages a human marked sent to a lead who is now a contact: Email -ABOUT-> Contact."""
    rows = conn.execute(
        """SELECT d.id, d.subject, d.channel, d.created_at, c.name, c.email
           FROM crm_message_drafts d JOIN contacts c ON c.source_lead_id = d.lead_id
           WHERE d.status = 'sent'""").fetchall()
    for d in rows:
        label = d["subject"] or f"{d['channel']} message"
        email = upsert_entity(conn, "Email", f"{label} to {d['name']} ({d['created_at'][:10]}) #{d['id']}")
        contact = upsert_entity(conn, "Contact", d["name"], email=d["email"] or "")
        add_edge(conn, email, "ABOUT", contact, f"crm_message_drafts:{d['id']}", ts=d["created_at"])


def ingest_all(conn: sqlite3.Connection) -> int:
    """Run every source (contacts first, so calendar can link to them). Returns new edges."""
    before = _edge_count(conn)
    reindex_entities(conn)   # no-op unless the search index drifted
    ingest_contacts(conn)
    ingest_calendar(conn)
    ingest_sent_messages(conn)
    return _edge_count(conn) - before
