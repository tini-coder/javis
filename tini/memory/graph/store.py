"""Writing the graph: entities, aliases, edges. Every edge must say where it came from."""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from datetime import UTC, datetime

# Closed lists on purpose: a model inventing relation names makes the graph mush.
# Adding one is a code change, reviewed like any other.
ENTITY_TYPES = ("Client", "Contact", "Contract", "Opportunity", "Email", "Meeting", "Product", "Employee")
RELATIONS = (
    "DRAFTED",         # Employee -> Contract
    "FOR_CLIENT",      # Contract / Opportunity -> Client
    "WORKS_AT",        # Contact -> Client
    "DISCUSSED_IN",    # Client -> Meeting
    "ATTENDED",        # Contact / Employee -> Meeting
    "MENTIONED_NEED",  # Meeting / Email -> Product
    "ABOUT",           # Email -> Client / Contract / Opportunity
    "SENT_BY",         # Email -> Contact / Employee
)


def normalize(text: str) -> str:
    """Lowercase, accent-free, single-spaced: 'Công ty  Á' and 'cong ty a' match."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9@.]+", " ", text.lower()).strip()


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _index(conn: sqlite3.Connection, entity_id: int) -> None:
    """(Re)write the search row for one entity: its name and its props, never the email."""
    e = conn.execute("SELECT name, props FROM kg_entities WHERE id = ?", (entity_id,)).fetchone()
    props = json.loads(e["props"] or "{}")
    body = " ".join(str(v) for k, v in props.items() if k != "email" and v)
    conn.execute("DELETE FROM kg_entities_fts WHERE rowid = ?", (entity_id,))
    conn.execute("INSERT INTO kg_entities_fts (rowid, name, body) VALUES (?, ?, ?)", (entity_id, e["name"], body))


def reindex_entities(conn: sqlite3.Connection) -> int:
    """Rebuild the whole search index when it has drifted from the entities (cheap check first)."""
    n = conn.execute("SELECT COUNT(*) FROM kg_entities").fetchone()[0]
    if n == conn.execute("SELECT COUNT(*) FROM kg_entities_fts").fetchone()[0]:
        return 0
    conn.execute("DELETE FROM kg_entities_fts")
    for (entity_id,) in conn.execute("SELECT id FROM kg_entities").fetchall():
        _index(conn, entity_id)
    conn.commit()
    return n


def find_entity(conn: sqlite3.Connection, type_: str, name: str, email: str = "") -> int | None:
    """Entity id by (type, email or name), falling back to an alias; None when unknown."""
    key = normalize(email or name)
    row = conn.execute("SELECT id FROM kg_entities WHERE type = ? AND key = ?", (type_, key)).fetchone()
    if row is None and not email:   # a different email is a different person, whatever the name
        row = conn.execute(
            "SELECT e.id FROM kg_aliases a JOIN kg_entities e ON e.id = a.entity_id "
            "WHERE a.alias_key = ? AND e.type = ?", (normalize(name), type_)).fetchone()
    return row[0] if row else None


def upsert_entity(conn: sqlite3.Connection, type_: str, name: str, email: str = "",
                  props: dict | None = None) -> int:
    """Create the entity or return the one that already matches. Props are merged, not replaced."""
    if type_ not in ENTITY_TYPES:
        raise ValueError(f"unknown entity type {type_!r}")
    if not normalize(email or name):
        raise ValueError("entity needs a name or an email")
    props = {**(props or {}), **({"email": email} if email else {})}
    existing = find_entity(conn, type_, name, email)
    if existing is not None:
        old = json.loads(conn.execute("SELECT props FROM kg_entities WHERE id = ?", (existing,)).fetchone()[0])
        conn.execute("UPDATE kg_entities SET props = ?, updated_at = ? WHERE id = ?",
                     (json.dumps({**old, **props}, ensure_ascii=False), _now(), existing))
        _index(conn, existing)
        conn.commit()
        return existing
    cur = conn.execute("INSERT INTO kg_entities (type, name, key, props) VALUES (?, ?, ?, ?)",
                       (type_, name, normalize(email or name), json.dumps(props, ensure_ascii=False)))
    _index(conn, cur.lastrowid)
    conn.commit()
    if email:
        # Identity is the email, but people say the name: make the name findable too.
        # Two people sharing a name keep the first claim; the second is found by email only.
        try:
            add_alias(conn, cur.lastrowid, name)
        except ValueError:
            pass
    return cur.lastrowid


def add_alias(conn: sqlite3.Connection, entity_id: int, alias: str) -> None:
    """Another name for the same entity ('Công ty A' = 'Client A'). One alias, one entity."""
    key = normalize(alias)
    owner = conn.execute("SELECT entity_id FROM kg_aliases WHERE alias_key = ?", (key,)).fetchone()
    if owner and owner[0] != entity_id:
        raise ValueError(f"alias {alias!r} already belongs to entity {owner[0]}")
    conn.execute("INSERT OR IGNORE INTO kg_aliases (alias_key, entity_id) VALUES (?, ?)", (key, entity_id))
    conn.commit()


def add_edge(conn: sqlite3.Connection, src: int, rel: str, dst: int, source_ref: str,
             ts: str | None = None, props: dict | None = None) -> int:
    """Link two entities. `source_ref` ('gmail:<id>', 'calendar:5', ...) is mandatory so every
    line the agent later reads can be traced to a record. Same (src, rel, dst, source_ref)
    twice returns the existing edge."""
    if rel not in RELATIONS:
        raise ValueError(f"unknown relation {rel!r}")
    if not (source_ref or "").strip():
        raise ValueError("an edge needs a source_ref")
    for entity_id in (src, dst):
        if conn.execute("SELECT 1 FROM kg_entities WHERE id = ?", (entity_id,)).fetchone() is None:
            raise ValueError(f"entity {entity_id} does not exist")
    conn.execute(
        "INSERT OR IGNORE INTO kg_edges (src, rel, dst, ts, source_ref, props) VALUES (?, ?, ?, ?, ?, ?)",
        (src, rel, dst, ts or _now(), source_ref.strip(), json.dumps(props or {}, ensure_ascii=False)))
    conn.commit()
    return conn.execute("SELECT id FROM kg_edges WHERE src = ? AND rel = ? AND dst = ? AND source_ref = ?",
                        (src, rel, dst, source_ref.strip())).fetchone()[0]


def supersede_edge(conn: sqlite3.Connection, edge_id: int) -> None:
    """Mark a fact as no longer true (the draft got signed). Kept for history, hidden from context."""
    conn.execute("UPDATE kg_edges SET status = 'superseded' WHERE id = ?", (edge_id,))
    conn.commit()
