"""Facts a model proposes for the graph. Confident ones land; the rest wait for a human.

Consolidation asks the summarizer for (entity, relation, entity) triples found in a chat.
A model can be wrong about who did what, so each carries a confidence: at or above
AUTO_WRITE the edge is written (its source_ref names the chat rows, so it can be traced
and superseded); below it the triple waits in `kg_proposals` until approved or rejected.
"""

from __future__ import annotations

import re
import sqlite3

from tini.memory.graph.store import ENTITY_TYPES, RELATIONS, add_edge, upsert_entity

AUTO_WRITE = 0.85


def _clean(item: object, today: str) -> dict | None:
    """One well-formed triple, or None. The model's types and relations must be on the closed lists."""
    if not isinstance(item, dict):
        return None
    try:
        out = {"src_type": item["src_type"], "src_name": str(item["src_name"]).strip(), "rel": item["rel"],
               "dst_type": item["dst_type"], "dst_name": str(item["dst_name"]).strip(),
               "confidence": float(item.get("confidence", 0))}
    except (KeyError, TypeError, ValueError):
        return None
    if (out["src_type"] not in ENTITY_TYPES or out["dst_type"] not in ENTITY_TYPES or out["rel"] not in RELATIONS
            or not out["src_name"] or not out["dst_name"] or not 0 <= out["confidence"] <= 1):
        return None
    when = str(item.get("when") or "")
    out["ts"] = (when if re.fullmatch(r"\d{4}-\d{2}-\d{2}", when) else today) + " 00:00:00"
    return out


def _write(conn: sqlite3.Connection, t: dict, source_ref: str) -> None:
    src = upsert_entity(conn, t["src_type"], t["src_name"])
    dst = upsert_entity(conn, t["dst_type"], t["dst_name"])
    add_edge(conn, src, t["rel"], dst, source_ref, ts=t["ts"])


def apply_relations(conn: sqlite3.Connection, items: list, source_ref: str, today: str) -> tuple[int, int]:
    """(edges written, proposals queued). Malformed triples are dropped."""
    written = queued = 0
    for item in items if isinstance(items, list) else []:
        t = _clean(item, today)
        if t is None:
            continue
        if t["confidence"] >= AUTO_WRITE:
            _write(conn, t, source_ref)
            written += 1
        elif conn.execute(
                "SELECT 1 FROM kg_proposals WHERE status = 'pending' AND src_type = ? AND src_name = ? AND rel = ? "
                "AND dst_type = ? AND dst_name = ? AND source_ref = ?",
                (t["src_type"], t["src_name"], t["rel"], t["dst_type"], t["dst_name"], source_ref)).fetchone() is None:
            conn.execute(
                "INSERT INTO kg_proposals (src_type, src_name, rel, dst_type, dst_name, ts, confidence, source_ref) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (t["src_type"], t["src_name"], t["rel"], t["dst_type"], t["dst_name"], t["ts"], t["confidence"], source_ref))
            queued += 1
    conn.commit()
    return written, queued


def list_proposals(conn: sqlite3.Connection, status: str = "pending") -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM kg_proposals WHERE status = ? ORDER BY id DESC", (status,))]


def _decide(conn: sqlite3.Connection, proposal_id: int, status: str) -> dict:
    row = conn.execute("SELECT * FROM kg_proposals WHERE id = ? AND status = 'pending'", (proposal_id,)).fetchone()
    if row is None:
        raise ValueError(f"no pending proposal {proposal_id}")
    if status == "approved":
        _write(conn, dict(row), row["source_ref"])
    conn.execute("UPDATE kg_proposals SET status = ? WHERE id = ?", (status, proposal_id))
    conn.commit()
    return {**dict(row), "status": status}


def approve_proposal(conn: sqlite3.Connection, proposal_id: int) -> dict:
    return _decide(conn, proposal_id, "approved")


def reject_proposal(conn: sqlite3.Connection, proposal_id: int) -> dict:
    return _decide(conn, proposal_id, "rejected")
