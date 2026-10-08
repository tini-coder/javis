"""Reading the graph: the neighbourhood around one entity, as text an LLM can use."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from difflib import SequenceMatcher

from tini.memory.graph.store import normalize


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


def _profile(entity: dict) -> list[str]:
    """Plain facts stored on the entity itself (not phone or email: those leave the database
    only when a message needs them)."""
    props = json.loads(entity.get("props") or "{}")
    labels = (("company", "company"), ("since", "contact since"), ("channel", "came from"),
              ("intent", "buying intent"), ("need", "what they asked for"))
    return [f"- {label}: {props[key]}" for key, label in labels if props.get(key)]


def render_subgraph(sg: dict, now: datetime | None = None, budget_tokens: int = 400) -> str:
    """One line per fact, newest first, each ending with its source. Over budget, the oldest
    facts are dropped first (about 4 characters to a token)."""
    now = now or datetime.now(UTC)
    nodes = sg["nodes"]
    root = nodes[sg["root"]]
    head = f"{root['name']} ({root['type']}) - what is known about it:"
    details = _profile(root)
    lines = [f"- {_ago(e['ts'], now)}: {nodes[e['src']]['name']} ({nodes[e['src']]['type']}) "
             f"{e['rel']} {nodes[e['dst']]['name']} ({nodes[e['dst']]['type']}) [{e['source_ref']}]"
             for e in sg["edges"]]
    while lines and (len(head) + sum(len(x) + 1 for x in lines)) > budget_tokens * 4:
        lines.pop()
    return "\n".join([head, *details, *lines]) if (lines or details) else ""


def match_entities(conn: sqlite3.Connection, message: str, limit: int = 3) -> list[int]:
    """Ids of known entities (any type) whose name, email or alias appears in the message as
    whole words. No model call. Longest names first, so "Client A Holdings" beats "Client A"."""
    padded = f" {normalize(message)} "
    found: dict[int, int] = {}
    rows = conn.execute("SELECT id, key FROM kg_entities UNION ALL SELECT entity_id, alias_key FROM kg_aliases")
    for entity_id, key in rows:
        if len(key) >= 2 and f" {key} " in padded:
            found[entity_id] = max(found.get(entity_id, 0), len(key))
    return sorted(found, key=lambda i: -found[i])[:limit]


FUZZY_MIN = 0.85       # how alike a typed phrase and a known name must be (difflib ratio)
FUZZY_MIN_LEN = 5      # shorter names are never fuzzy-matched: "Lan" vs "Lam" is a different person


def fuzzy_candidates(conn: sqlite3.Connection, message: str) -> list[tuple[int, str]]:
    """Known entities whose name looks like something typed in the message but is not an exact
    hit ("Fiuine" for "Fine"). Compares each name with every run of words of the same length.
    Returns [(entity id, the phrase that resembled it)], best first."""
    words = normalize(message).split()
    runs: dict[int, list[str]] = {}
    best: dict[int, tuple[float, str]] = {}
    rows = conn.execute("SELECT id, key FROM kg_entities UNION ALL SELECT entity_id, alias_key FROM kg_aliases")
    for entity_id, key in rows:
        if len(key) < FUZZY_MIN_LEN:
            continue
        k = len(key.split())
        if k not in runs:
            runs[k] = [" ".join(words[i:i + k]) for i in range(len(words) - k + 1)]
        for phrase in runs[k]:
            m = SequenceMatcher(None, phrase, key)
            if m.real_quick_ratio() >= FUZZY_MIN and m.quick_ratio() >= FUZZY_MIN and m.ratio() >= FUZZY_MIN:
                if m.ratio() > best.get(entity_id, (0, ""))[0]:
                    best[entity_id] = (m.ratio(), phrase)
    return [(i, best[i][1]) for i in sorted(best, key=lambda i: -best[i][0])]


def _describe(conn: sqlite3.Connection, entity_id: int) -> str:
    e = conn.execute("SELECT * FROM kg_entities WHERE id = ?", (entity_id,)).fetchone()
    props = json.loads(e["props"] or "{}")
    hint = props.get("company") or props.get("need") or ""
    return f"{e['name']} ({e['type']}{', ' + hint[:60] if hint else ''})"


def context_with_status(conn: sqlite3.Connection, message: str, hops: int = 2, max_nodes: int = 25,
                        budget_tokens: int = 400, now: datetime | None = None) -> tuple[str, list[str], str]:
    """(prompt text, entity names, how) where how is "exact", "fuzzy", "ambiguous" or "none".

    An exact name wins. With none, a near-miss resolves only when exactly one entity is near;
    when two or more are, nothing is guessed: the text tells the agent to ask the user which."""
    ids, how, typed = match_entities(conn, message), "exact", {}
    if not ids:
        close = fuzzy_candidates(conn, message)
        if len(close) > 1:
            options = "; ".join(f"{n}) {_describe(conn, i)}" for n, (i, _) in enumerate(close[:4], 1))
            text = ("The message does not match a known name exactly but could mean one of: " + options
                    + ". Ask the user which one they mean before doing anything else. Do not pick one yourself.")
            return text, [subgraph(conn, i, hops=0)["nodes"][i]["name"] for i, _ in close[:4]], "ambiguous"
        if close:
            ids, how, typed = [close[0][0]], "fuzzy", {close[0][0]: close[0][1]}
    blocks, names = [], []
    for entity_id in ids:
        text = render_subgraph(subgraph(conn, entity_id, hops=hops, max_nodes=max_nodes), now=now,
                               budget_tokens=budget_tokens // len(ids))
        if text:
            name = subgraph(conn, entity_id, hops=0)["nodes"][entity_id]["name"]
            if how == "fuzzy":
                text = f'(The user wrote "{typed[entity_id]}"; read as "{name}". Say so in your answer.)\n' + text
            blocks.append(text)
            names.append(name)
    return "\n\n".join(blocks), names, (how if blocks else "none")


def context_for(conn: sqlite3.Connection, message: str, **kwargs) -> tuple[str, list[str]]:
    """(text for the system prompt, names matched). Empty text when the message names nothing
    the graph knows, so an unrelated turn costs nothing."""
    text, names, _ = context_with_status(conn, message, **kwargs)
    return text, names


def search_entities(conn: sqlite3.Connection, text: str, limit: int = 5) -> list[str]:
    """Entities whose name or known details match the words in `text`, as one line each, best
    first: "which customer asked about apartments?" has no name to look up, so look in the words.
    FTS5 keyword match (accent-insensitive); a hit also names what it is linked to, so a meeting
    about pricing leads to the client who had it."""
    from tini.memory.semantic.store import _fts_query   # same tokenizing as facts: Unicode-aware

    fts = _fts_query(text)
    if not fts:
        return []
    lines = []
    for row in conn.execute(
            "SELECT e.* FROM kg_entities_fts f JOIN kg_entities e ON e.id = f.rowid "
            "WHERE kg_entities_fts MATCH ? ORDER BY rank LIMIT ?", (fts, limit)).fetchall():
        entity = dict(row)
        near = conn.execute(
            "SELECT DISTINCT o.name, o.type FROM kg_edges e JOIN kg_entities o "
            "ON o.id = CASE WHEN e.src = ? THEN e.dst ELSE e.src END "
            "WHERE (e.src = ? OR e.dst = ?) AND e.status = 'active' LIMIT 3", (entity["id"],) * 3).fetchall()
        facts = "; ".join(p[2:] for p in _profile(entity))
        linked = ", ".join(f"{n['name']} ({n['type']})" for n in near)
        lines.append(f"[graph] {entity['name']} ({entity['type']})"
                     + (f": {facts}" if facts else "") + (f" | linked to {linked}" if linked else ""))
    return lines
