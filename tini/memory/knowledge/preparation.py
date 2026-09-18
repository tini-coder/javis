from __future__ import annotations

import sqlite3
from datetime import datetime

from tini.memory.knowledge.models import SourceStatus
from tini.memory.knowledge.store import _id


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def split_content(content: str, max_chars: int = 900) -> list[tuple[str, str]]:
    paragraphs = [part.strip() for part in content.split("\n\n") if part.strip()]
    passages: list[tuple[str, str]] = []
    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            passages.append((paragraph, ""))
            continue
        for start in range(0, len(paragraph), max_chars):
            passages.append((paragraph[start:start + max_chars].strip(), ""))
    if not passages:
        raise ValueError("source content is empty")
    return passages


def prepare_source(conn: sqlite3.Connection, source_id: str) -> dict:
    source = conn.execute(
          """SELECT s.*, v.content, v.version_number
           FROM knowledge_sources s
              JOIN knowledge_source_versions v ON v.id = COALESCE(s.pending_version_id, s.current_version_id)
           WHERE s.id = ?""",
        (source_id,),
    ).fetchone()
    if source is None:
        raise ValueError("source not found")

    run_id = _id("run")
    started = _now()
    version_id = source["pending_version_id"] or source["current_version_id"]
    conn.execute(
        """INSERT INTO knowledge_preparation_runs
           (id, source_id, version_id, status, started_at)
              VALUES (?, ?, ?, 'PENDING', ?)""",
          (run_id, source_id, version_id, started),
    )
    try:
        passages = split_content(source["content"])
        conn.execute("DELETE FROM knowledge_passages WHERE version_id = ?", (version_id,))
        for sequence, (text, location) in enumerate(passages):
            conn.execute(
                """INSERT INTO knowledge_passages (id, version_id, sequence, text, location)
                   VALUES (?, ?, ?, ?, ?)""",
                (_id("passage"), version_id, sequence, text, location),
            )
        finished = _now()
        conn.execute(
            """UPDATE knowledge_source_versions SET prepared_at = ? WHERE id = ?""",
            (finished, version_id),
        )
        conn.execute(
            """UPDATE knowledge_sources
               SET status = 'READY', current_version_id = COALESCE(pending_version_id, current_version_id),
                   pending_version_id = NULL, updated_at = ?, last_error = '' WHERE id = ?""",
            (finished, source_id),
        )
        conn.execute(
            """UPDATE knowledge_preparation_runs SET status = 'READY', finished_at = ? WHERE id = ?""",
            (finished, run_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM knowledge_sources WHERE id = ?", (source_id,)).fetchone()
        return dict(row)
    except Exception as exc:
        finished = _now()
        conn.execute(
            """UPDATE knowledge_sources SET status = 'FAILED', updated_at = ?, last_error = ? WHERE id = ?""",
            (finished, str(exc), source_id),
        )
        conn.execute(
            """UPDATE knowledge_preparation_runs SET status = 'FAILED', finished_at = ?, error_message = ? WHERE id = ?""",
            (finished, str(exc), run_id),
        )
        conn.commit()
        raise
