"""Reading the graph: the neighbourhood around one entity, as text an LLM can use."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime


def subgraph(conn: sqlite3.Connection, entity_id: int, hops: int = 2, max_nodes: int = 25,
             since: str | None = None, include_superseded: bool = False) -> dict:
    """Entities within `hops` links of `entity_id`, either direction, and the edges between them.

    Breadth-first, so near things win the node budget over far ones; within a hop the newest
    edge goes first. A node is never visited twice, so cycles end on their own."""
    root = conn.execute("SELECT * FROM kg_entities WHERE id = ?", (entity_id,)).fetchone()
    if root is None:
        raise ValueError(f"entity {entity_id} does not exist")
    status_sql = "" if include_superseded else "AND status = 'active'"
    since_sql, since_args = ("AND ts >= ?", [since]) if since else ("", [])
    nodes = {entity_id: dict(root)}
    frontier = [entity_id]
    for _ in range(hops):
        if not frontier or len(nodes) >= max_nodes:
            break
        marks = ",".join("?" * len(frontier))
        rows = conn.execute(
            f"SELECT src, dst, ts FROM kg_edges WHERE (src IN ({marks}) OR dst IN ({marks})) "
            f"{status_sql} {since_sql} ORDER BY ts DESC, id DESC", [*frontier, *frontier, *since_args]).fetchall()
        reached = set(frontier)
        nxt = []
        for r in rows:
            for n in (r["src"], r["dst"]):
                if n not in nodes and n not in reached and len(nodes) < max_nodes:
                    ent = conn.execute("SELECT * FROM kg_entities WHERE id = ?", (n,)).fetchone()
                    nodes[n] = dict(ent)
                    nxt.append(n)
        frontier = nxt
    marks = ",".join("?" * len(nodes))
    edges = [dict(r) for r in conn.execute(
        f"SELECT * FROM kg_edges WHERE src IN ({marks}) AND dst IN ({marks}) "
        f"{status_sql} {since_sql} ORDER BY ts DESC, id DESC", [*nodes, *nodes, *since_args])]
    return {"root": entity_id, "nodes": nodes, "edges": edges}


def _ago(ts: str, now: datetime) -> str:
    when = datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    days = (now.date() - when.date()).days   # calendar days: 10-04 late is still '3 days ago' on 10-07
    return f"{ts[:10]} ({'today' if days <= 0 else '1 day ago' if days == 1 else f'{days} days ago'})"


def render_subgraph(sg: dict, now: datetime | None = None, budget_tokens: int = 400) -> str:
    """One line per fact, newest first, each ending with its source. Over budget, the oldest
    facts are dropped first (about 4 characters to a token)."""
    now = now or datetime.now(UTC)
    nodes = sg["nodes"]
    root = nodes[sg["root"]]
    head = f"{root['name']} ({root['type']}) - what is linked to it:"
    lines = [f"- {_ago(e['ts'], now)}: {nodes[e['src']]['name']} ({nodes[e['src']]['type']}) "
             f"{e['rel']} {nodes[e['dst']]['name']} ({nodes[e['dst']]['type']}) [{e['source_ref']}]"
             for e in sg["edges"]]
    while lines and (len(head) + sum(len(x) + 1 for x in lines)) > budget_tokens * 4:
        lines.pop()
    return "\n".join([head, *lines]) if lines else ""
