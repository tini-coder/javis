"""Where records go. One protocol; a local stand-in until a real system is connected.

A connector for an ERP/CRM (MISA AMIS, Odoo, HubSpot...) implements the same
four methods against that system's API, with the organisation's own
credentials. The pipeline above it never changes: it only ever talks to
`Connector`.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Protocol

from tini.records.schema import load_schema


class Connector(Protocol):
    name: str

    def describe(self) -> dict:
        """{object: {"label", "key": [fields], "fields": {name: {type, required, hint}}}}"""

    def exists(self, obj: str, key: str) -> bool:
        """Is a record with this idempotency key already there?"""

    def create(self, obj: str, record: dict, key: str) -> str:
        """Write one record; return the system's id for it."""

    def find(self, obj: str, text: str = "", limit: int = 20) -> list[dict]:
        """Newest records of `obj`, optionally containing `text`."""


class LocalConnector:
    """Records in state.db (`ext_records`), schema from `.tini/records/schema.json`.

    It plays the part of the organisation's system so the whole pipeline can be
    used — and tested — before any real account exists."""

    name = "local"

    def __init__(self, conn: sqlite3.Connection, home: Path):
        self.conn, self.home = conn, home

    def describe(self) -> dict:
        return load_schema(self.home)

    def exists(self, obj: str, key: str) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM ext_records WHERE connector=? AND object=? AND key=?",
            (self.name, obj, key)).fetchone() is not None

    def create(self, obj: str, record: dict, key: str) -> str:
        cur = self.conn.execute(
            "INSERT INTO ext_records(connector, object, key, data) VALUES (?,?,?,?)",
            (self.name, obj, key, json.dumps(record, ensure_ascii=False)))
        self.conn.commit()
        return f"local-{cur.lastrowid}"

    def find(self, obj: str, text: str = "", limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, data, created_at FROM ext_records WHERE connector=? AND object=?"
            " AND (?='' OR data LIKE ?) ORDER BY id DESC LIMIT ?",
            (self.name, obj, text, f"%{text}%", limit)).fetchall()
        return [{"id": f"local-{r['id']}", "created_at": r["created_at"], **json.loads(r["data"])}
                for r in rows]
