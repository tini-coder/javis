from __future__ import annotations

import sqlite3

from tini.memory.knowledge.models import SourceStatus
from tini.memory.semantic.store import _fts_query

# The query ORs every word, so weak hits that share one common word ("với", "the")
# trail far behind the real match. Keep passages at least this fraction as strong as
# the best one (bm25 is negative: lower is better).
MIN_RELATIVE = 0.5


def search_sources(conn: sqlite3.Connection, query: str, top_k: int = 8,
                   visible_group_ids: set[str] | None = None) -> list[dict]:
    fts = _fts_query(query)
    if not fts:
        return []
    visibility = " AND (s.group_id IS NULL OR s.group_id IN ({}))".format(
        ",".join("?" for _ in (visible_group_ids or set()))
    ) if visible_group_ids is not None else ""
    rows = conn.execute(
        """SELECT p.id AS passage_id, p.text AS passage_text, p.location,
                  s.id AS source_id, s.title AS source_title,
                  v.id AS source_version_id, bm25(knowledge_passages_fts) AS relevance
           FROM knowledge_passages_fts
           JOIN knowledge_passages p ON p.rowid = knowledge_passages_fts.rowid
           JOIN knowledge_source_versions v ON v.id = p.version_id
           JOIN knowledge_sources s ON s.current_version_id = v.id
                     WHERE knowledge_passages_fts MATCH ?
                         AND s.status IN ('READY', 'FAILED')
                         AND v.prepared_at IS NOT NULL
                         AND (s.expires_at IS NULL OR datetime(replace(s.expires_at, 'T', ' ')) > datetime('now'))""" + visibility + """
           ORDER BY relevance LIMIT ?""",
          (fts, *(visible_group_ids or set()), max(1, min(top_k, 50))),
    ).fetchall()
    if not rows:
        return []
    best = rows[0]["relevance"]
    return [dict(row) for row in rows if best >= 0 or row["relevance"] <= best * MIN_RELATIVE]
