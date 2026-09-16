from __future__ import annotations

import sqlite3

from tini.memory.knowledge.models import SourceStatus, can_transition
from tini.memory.knowledge.preparation import prepare_source


def change_source_status(
    conn: sqlite3.Connection, source_id: str, target: SourceStatus | str
) -> dict:
    source = conn.execute("SELECT * FROM knowledge_sources WHERE id = ?", (source_id,)).fetchone()
    if source is None:
        raise ValueError("source not found")
    target_status = SourceStatus(target)
    current_status = SourceStatus(source["status"])
    if target_status == SourceStatus.PENDING and current_status == SourceStatus.FAILED:
        conn.execute(
            "UPDATE knowledge_sources SET status = 'PENDING', last_error = '', updated_at = datetime('now') WHERE id = ?",
            (source_id,),
        )
        conn.commit()
        return prepare_source(conn, source_id)
    if target_status == SourceStatus.READY and not source["current_version_id"]:
        raise ValueError("source has no version")
    if not can_transition(current_status, target_status):
        raise ValueError(f"cannot change source from {current_status} to {target_status}")
    conn.execute(
        "UPDATE knowledge_sources SET status = ?, updated_at = datetime('now') WHERE id = ?",
        (target_status.value, source_id),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM knowledge_sources WHERE id = ?", (source_id,)).fetchone()
    return dict(row)
