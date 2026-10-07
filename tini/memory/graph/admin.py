"""What the dashboard page needs: browse entities, see one's links and prompt text, fix mistakes."""

from __future__ import annotations

import sqlite3

from tini.memory.graph.query import render_subgraph, subgraph
from tini.memory.graph.store import add_alias


def list_entities(conn: sqlite3.Connection, q: str = "", limit: int = 40) -> list[dict]:
    """Newest entities, or those whose name contains `q` (any accents/case folded by LIKE on the key)."""
    from tini.memory.graph.store import normalize

    if q.strip():
        rows = conn.execute("SELECT id, type, name FROM kg_entities WHERE key LIKE ? OR name LIKE ? "
                            "ORDER BY id DESC LIMIT ?", (f"%{normalize(q)}%", f"%{q.strip()}%", limit))
    else:
        rows = conn.execute("SELECT id, type, name FROM kg_entities ORDER BY id DESC LIMIT ?", (limit,))
    return [dict(r) for r in rows]


def entity_view(conn: sqlite3.Connection, entity_id: int) -> dict:
    """The entity, every edge touching it (superseded ones too, so they can be restored), its aliases,
    and the exact text the agent would be given for it."""
    sg = subgraph(conn, entity_id, hops=2, include_superseded=False)
    root = sg["nodes"][entity_id]
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM kg_entities")}
    edges = [dict(r, src_name=names[r["src"]], dst_name=names[r["dst"]]) for r in conn.execute(
        "SELECT * FROM kg_edges WHERE src = ? OR dst = ? ORDER BY ts DESC, id DESC", (entity_id, entity_id))]
    aliases = [r[0] for r in conn.execute("SELECT alias_key FROM kg_aliases WHERE entity_id = ?", (entity_id,))]
    return {"entity": {k: root[k] for k in ("id", "type", "name", "props")},
            "edges": edges, "aliases": aliases, "context": render_subgraph(sg)}


def set_edge_status(conn: sqlite3.Connection, edge_id: int, status: str) -> None:
    if status not in ("active", "superseded"):
        raise ValueError("status must be active or superseded")
    if not conn.execute("UPDATE kg_edges SET status = ? WHERE id = ?", (status, edge_id)).rowcount:
        raise ValueError(f"edge {edge_id} not found")
    conn.commit()


def delete_edge(conn: sqlite3.Connection, edge_id: int) -> None:
    if not conn.execute("DELETE FROM kg_edges WHERE id = ?", (edge_id,)).rowcount:
        raise ValueError(f"edge {edge_id} not found")
    conn.commit()


def add_entity_alias(conn: sqlite3.Connection, entity_id: int, alias: str) -> None:
    if not alias.strip():
        raise ValueError("alias is empty")
    if conn.execute("SELECT 1 FROM kg_entities WHERE id = ?", (entity_id,)).fetchone() is None:
        raise ValueError(f"entity {entity_id} not found")
    add_alias(conn, entity_id, alias)
