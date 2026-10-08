"""Lead -> Contact: a lead that becomes a customer gets a durable person record.

`social_leads` is a funnel (NEW .. WON); a WON lead used to be just a label. A contact
is the person we now work with, keeping `source_lead_id` so the first touch stays
traceable. Conversion is idempotent: one lead, at most one contact.
"""

from __future__ import annotations

import sqlite3


def _row(conn: sqlite3.Connection, lead_id: int) -> dict | None:
    r = conn.execute("SELECT * FROM contacts WHERE source_lead_id = ?", (lead_id,)).fetchone()
    return dict(r) if r else None


def convert_lead(conn: sqlite3.Connection, lead_id: int) -> dict:
    """Create (or return the existing) contact for a lead.

    Raises ValueError when the lead does not exist or was cancelled."""
    existing = _row(conn, lead_id)
    if existing:
        return existing
    lead = conn.execute("SELECT * FROM social_leads WHERE id = ?", (lead_id,)).fetchone()
    if lead is None:
        raise ValueError(f"lead {lead_id} not found")
    if lead["status"] == "CANCELLED":
        raise ValueError(f"lead {lead_id} is cancelled")
    conn.execute(
        """INSERT INTO contacts (name, company_name, email, phone, source_lead_id)
           VALUES (?, ?, ?, ?, ?)""",
        (lead["author_name"], lead["company_name"] or "", lead["email"] or "",
         lead["phone_number"] or "", lead_id))
    conn.commit()
    return _row(conn, lead_id)


def convert_won_leads(conn: sqlite3.Connection) -> int:
    """Contacts for WON leads that predate the contacts table. Safe to run on every start."""
    ids = [r[0] for r in conn.execute(
        "SELECT id FROM social_leads WHERE status = 'WON' "
        "AND id NOT IN (SELECT source_lead_id FROM contacts WHERE source_lead_id IS NOT NULL)")]
    for lead_id in ids:
        convert_lead(conn, lead_id)
    return len(ids)


def list_contacts(conn: sqlite3.Connection, include_demo: bool = True) -> list[dict]:
    """Contacts newest first, each with a few fields of the lead it came from.
    Sample contacts (is_demo) are included unless asked otherwise."""
    return [dict(r) for r in conn.execute(
        f"""SELECT c.*, l.channel_id, l.intent_level, l.intent_score,
                   l.ai_reason, l.content_snippet, l.post_url, l.author_profile_url
            FROM contacts c LEFT JOIN social_leads l ON l.id = c.source_lead_id
            {"" if include_demo else "WHERE c.is_demo = 0"}
            ORDER BY c.created_at DESC, c.id DESC""")]
