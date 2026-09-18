from __future__ import annotations

import hashlib
import sqlite3
import uuid
from datetime import datetime
from typing import Any, Protocol

from tini.memory.knowledge.models import SourceStatus, validate_source_input


class KnowledgeStoreProtocol(Protocol):
    """Storage boundary for future local or hosted knowledge backends."""

    def get_source(self, source_id: str) -> dict[str, Any] | None: ...

    def list_sources(self, limit: int = 200, offset: int = 0) -> list[dict[str, Any]]: ...

    def create_source(self, title: str, source_type: str, content: str, **kwargs: Any) -> dict[str, Any]: ...

    def update_source(self, source_id: str, changes: dict[str, Any]) -> dict[str, Any] | None: ...


def _id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _expiry(value: str | None) -> str | None:
    clean = str(value or "").strip()
    if not clean:
        return None
    try:
        parsed = datetime.fromisoformat(clean)
    except ValueError as exc:
        raise ValueError("expires_at must be an ISO date or datetime") from exc
    return parsed.isoformat(timespec="minutes")


class KnowledgeStore:
    """SQLite-backed v1 store behind the knowledge-source boundary."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def create_group(self, name: str, description: str = "", created_by: int | None = None) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("group name is required")
        group_id = _id("group")
        now = _now()
        self.conn.execute(
            """INSERT INTO knowledge_groups
               (id, name, description, created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (group_id, clean_name, description.strip(), created_by, now, now),
        )
        self.conn.commit()
        return self.get_group(group_id)

    def get_group(self, group_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM knowledge_groups WHERE id = ?", (group_id,)).fetchone()
        return dict(row) if row else None

    def delete_group(self, group_id: str) -> bool:
        source_count = self.conn.execute(
            "SELECT COUNT(*) FROM knowledge_sources WHERE group_id = ? AND status != ?",
            (group_id, SourceStatus.REMOVED.value),
        ).fetchone()[0]
        if source_count:
            raise ValueError("group must be empty before it can be removed")
        self.conn.execute("UPDATE knowledge_sources SET group_id = NULL WHERE group_id = ?", (group_id,))
        cur = self.conn.execute("DELETE FROM knowledge_groups WHERE id = ?", (group_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def create_source(
        self,
        title: str,
        source_type: str,
        content: str,
        origin: str = "",
        group_id: str | None = None,
        created_by: int | None = None,
        expires_at: str | None = None,
        source_provider: str = "upload",
        external_id: str | None = None,
        external_url: str | None = None,
        external_mime_type: str | None = None,
        external_modified_at: str | None = None,
        external_revision_id: str | None = None,
    ) -> dict[str, Any]:
        clean = validate_source_input({
            "title": title,
            "source_type": source_type,
            "content": content,
            "origin": origin,
        })
        source_id = _id("source")
        version_id = _id("version")
        now = _now()
        fingerprint = hashlib.sha256(clean["content"].encode("utf-8")).hexdigest()
        expiry = _expiry(expires_at)
        self.conn.execute(
            """INSERT INTO knowledge_sources
               (id, title, source_type, origin, group_id, status, current_version_id,
            pending_version_id, expires_at, source_provider, external_id, external_url,
            external_mime_type, external_modified_at, external_revision_id,
            created_at, updated_at, last_synced_at, last_error, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (source_id, clean["title"], clean["source_type"], clean["origin"], group_id,
             SourceStatus.PENDING.value, version_id, None, expiry, source_provider,
             external_id, external_url, external_mime_type, external_modified_at,
             external_revision_id, now, now, None, "", created_by),
        )
        self.conn.execute(
            """INSERT INTO knowledge_source_versions
               (id, source_id, version_number, content, content_fingerprint, prepared_at, created_at)
               VALUES (?, ?, 1, ?, ?, NULL, ?)""",
            (version_id, source_id, clean["content"], fingerprint, now),
        )
        self.conn.commit()
        return self.get_source(source_id)

    def update_external_metadata(self, source_id: str, metadata: dict[str, Any]) -> None:
        self.conn.execute(
            """UPDATE knowledge_sources SET source_provider=?, external_id=?, external_url=?,
               external_mime_type=?, external_modified_at=?, external_revision_id=?,
               last_synced_at=?, sync_error='', updated_at=? WHERE id=?""",
            (
                metadata.get("source_provider", "google_drive"), metadata.get("external_id"),
                metadata.get("external_url"), metadata.get("external_mime_type"),
                metadata.get("external_modified_at"), metadata.get("external_revision_id"),
                metadata.get("last_synced_at", _now()), _now(), source_id,
            ),
        )
        self.conn.commit()

    def get_source(self, source_id: str, visible_group_ids: set[str] | None = None) -> dict[str, Any] | None:
        row = self.conn.execute(
            """SELECT s.*,
                      COALESCE(pv.version_number, v.version_number) AS version_number,
                      COALESCE(pv.content, v.content) AS content,
                      COALESCE(pv.content_fingerprint, v.content_fingerprint) AS content_fingerprint,
                      v.prepared_at,
                  pv.version_number AS pending_version_number,
                  pv.prepared_at AS pending_prepared_at
               FROM knowledge_sources s
               LEFT JOIN knowledge_source_versions v ON v.id = s.current_version_id
               LEFT JOIN knowledge_source_versions pv ON pv.id = s.pending_version_id
            WHERE s.id = ?""" + (" AND (s.group_id IS NULL OR s.group_id IN ({ }))".format(
                ",".join("?" for _ in (visible_group_ids or set()))
            ) if visible_group_ids is not None else ""),
            (source_id, *(visible_group_ids or set())),
        ).fetchone()
        return dict(row) if row else None

    def list_sources(self, limit: int = 200, offset: int = 0,
                     visible_group_ids: set[str] | None = None) -> list[dict[str, Any]]:
        visibility = " AND (s.group_id IS NULL OR s.group_id IN ({}))".format(
            ",".join("?" for _ in (visible_group_ids or set()))
        ) if visible_group_ids is not None else ""
        rows = self.conn.execute(
             """SELECT s.*,
                 COALESCE(pv.version_number, v.version_number) AS version_number,
                 COALESCE(pv.content, v.content) AS content,
                 v.prepared_at,
                 pv.version_number AS pending_version_number,
                 pv.prepared_at AS pending_prepared_at
               FROM knowledge_sources s
               LEFT JOIN knowledge_source_versions v ON v.id = s.current_version_id
             LEFT JOIN knowledge_source_versions pv ON pv.id = s.pending_version_id
               WHERE s.status != ?
               """ + visibility + " ORDER BY s.updated_at DESC LIMIT ? OFFSET ?",
            (SourceStatus.REMOVED.value, *(visible_group_ids or set()), limit, offset),
        ).fetchall()
        return [dict(row) for row in rows]

    def list_groups(self, visible_group_ids: set[str] | None = None) -> list[dict[str, Any]]:
        params = tuple(visible_group_ids or set())
        visibility = " WHERE g.id IN ({})".format(
            ",".join("?" for _ in params)
        ) if visible_group_ids is not None else ""
        rows = self.conn.execute(
            """SELECT g.*, COUNT(CASE WHEN s.status != ? THEN s.id END) AS source_count
               FROM knowledge_groups g LEFT JOIN knowledge_sources s ON s.group_id = g.id"""
            + visibility + " GROUP BY g.id ORDER BY g.name",
            (SourceStatus.REMOVED.value, *params),
        ).fetchall()
        return [dict(row) for row in rows]

    def update_group(self, group_id: str, name: str, description: str = "") -> dict[str, Any] | None:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("group name is required")
        cur = self.conn.execute(
            "UPDATE knowledge_groups SET name=?, description=?, updated_at=? WHERE id=?",
            (clean_name, description.strip(), _now(), group_id),
        )
        self.conn.commit()
        return self.get_group(group_id) if cur.rowcount else None

    def list_versions(self, source_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, source_id, version_number, content_fingerprint, prepared_at, created_at "
            "FROM knowledge_source_versions WHERE source_id = ? ORDER BY version_number DESC",
            (source_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def list_preparation_runs(self, source_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM knowledge_preparation_runs WHERE source_id = ? ORDER BY started_at DESC",
            (source_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def update_source(self, source_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        source = self.get_source(source_id)
        if source is None:
            return None
        title = str(changes.get("title", source["title"]) or "").strip()
        origin = str(changes.get("origin", source["origin"]) or "").strip()
        group_id = changes.get("group_id", source["group_id"]) or None
        expires_at = _expiry(changes.get("expires_at", source.get("expires_at")))
        if not title:
            raise ValueError("title is required")
        now = _now()
        content = changes.get("content")
        if content is not None:
            clean_content = str(content).strip()
            if not clean_content:
                raise ValueError("content is required")
            next_version = self.conn.execute(
                "SELECT COALESCE(MAX(version_number), 0) FROM knowledge_source_versions WHERE source_id = ?",
                (source_id,),
            ).fetchone()[0] + 1
            version_id = _id("version")
            fingerprint = hashlib.sha256(clean_content.encode("utf-8")).hexdigest()
            self.conn.execute(
                """INSERT INTO knowledge_source_versions
                   (id, source_id, version_number, content, content_fingerprint, prepared_at, created_at)
                   VALUES (?, ?, ?, ?, ?, NULL, ?)""",
                (version_id, source_id, next_version, clean_content, fingerprint, now),
            )
            self.conn.execute(
                """UPDATE knowledge_sources SET title=?, origin=?, group_id=?, status=?,
                   pending_version_id=?, expires_at=?, updated_at=?, last_error='' WHERE id=?""",
                (title, origin, group_id, SourceStatus.PENDING.value, version_id, expires_at, now, source_id),
            )
        else:
            self.conn.execute(
                """UPDATE knowledge_sources SET title=?, origin=?, group_id=?, expires_at=?, updated_at=? WHERE id=?""",
                (title, origin, group_id, expires_at, now, source_id),
            )
        self.conn.commit()
        return self.get_source(source_id)
