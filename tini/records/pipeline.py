"""Drafts and commit — the confirm step between "the model read it" and "it's written".

draft_from_file never writes to the organisation's system: it extracts, maps,
validates, checks for duplicates and stores the result as a draft. commit
writes a draft's clean rows through the connector, once. The tool layer tells
the model to show the draft and wait for the human's yes in between; the
draft/commit split is what makes that wait possible at all.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from pathlib import Path

from tini.records import bulk, extract
from tini.records.connectors import Connector
from tini.records.schema import clean_record


def inbox(home: Path) -> Path:
    path = home / "inbox"
    path.mkdir(parents=True, exist_ok=True)
    return path


def inbox_file(home: Path, name: str) -> Path:
    """Resolve a file name inside the inbox. Directories in `name` are dropped,
    so the model can never point a tool at a path outside it."""
    path = inbox(home) / Path(name).name
    if not path.is_file():
        files = ", ".join(sorted(p.name for p in inbox(home).iterdir() if p.is_file())) or "(empty)"
        raise FileNotFoundError(f"'{Path(name).name}' is not in the inbox. Inbox: {files}")
    return path


TABLE_TYPES = (".csv", ".xlsx")
INBOX_TYPES = (*TABLE_TYPES, ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif")


def save_to_inbox(home: Path, name: str, data: bytes) -> Path:
    """Store an uploaded file in the inbox (dashboard upload). Only the base
    name is kept, and only the file types the pipeline can read are accepted."""
    filename = Path(name).name
    if Path(filename).suffix.lower() not in INBOX_TYPES:
        raise ValueError(f"unsupported file type; accepted: {', '.join(INBOX_TYPES)}")
    if not data:
        raise ValueError("file is empty")
    if len(data) > extract.MAX_BYTES:
        raise ValueError("file is larger than 10 MB")
    path = inbox(home) / filename
    path.write_bytes(data)
    return path


def record_key(obj: str, spec: dict, record: dict) -> str:
    """Idempotency key: the object's key fields when all are present (an
    invoice is its seller + number), else a hash of the whole record."""
    fields = spec.get("key") or []
    if fields and all(record.get(f) not in (None, "") for f in fields):
        return obj + ":" + "|".join(str(record[f]).strip().lower() for f in fields)
    blob = json.dumps(record, sort_keys=True, ensure_ascii=False)
    return obj + ":sha256:" + hashlib.sha256(blob.encode()).hexdigest()[:24]


def _rows(connector: Connector, obj: str, spec: dict, raws: list[dict]) -> list[dict]:
    rows, seen = [], set()
    for raw in raws:
        record, problems = clean_record(spec, raw)
        key = record_key(obj, spec, record)
        duplicate = key in seen or connector.exists(obj, key)
        seen.add(key)
        rows.append({"record": record, "problems": problems, "key": key, "duplicate": duplicate})
    return rows


def draft_from_file(conn: sqlite3.Connection, home: Path, connector: Connector,
                    filename: str, obj: str, *, client=None, model: str = "",
                    mapping: dict[str, str] | None = None) -> dict:
    objects = connector.describe()
    if obj not in objects:
        raise ValueError(f"unknown object '{obj}'. Objects: {', '.join(objects)}")
    spec = objects[obj]
    path = inbox_file(home, filename)
    info: dict = {}
    if path.suffix.lower() in TABLE_TYPES:
        headers, rows = bulk.read_table(path)
        used = {**bulk.auto_mapping(headers, spec["fields"]), **(mapping or {})}
        used = {c: f for c, f in used.items() if c in headers and f in spec["fields"]}
        info = {"mapping": used, "unmapped_columns": [h for h in headers if h not in used]}
        raws = bulk.apply_mapping(rows, used)
    else:
        if client is None:
            raise ValueError("reading documents needs a model client")
        raws = [extract.extract_record(client, model, path, obj, objects)]

    draft_id = uuid.uuid4().hex[:8]
    rows = _rows(connector, obj, spec, raws)
    conn.execute("INSERT INTO ext_drafts(id, connector, object, source, rows, info)"
                 " VALUES (?,?,?,?,?,?)",
                 (draft_id, connector.name, obj, path.name,
                  json.dumps(rows, ensure_ascii=False), json.dumps(info, ensure_ascii=False)))
    conn.commit()
    return summarize(draft_id, obj, path.name, rows, info)


def summarize(draft_id: str, obj: str, source: str, rows: list[dict], info: dict) -> dict:
    ready = [r for r in rows if not r["problems"] and not r["duplicate"]]
    return {
        "draft_id": draft_id, "object": obj, "source": source, "rows": len(rows),
        "ready": len(ready),
        "duplicates": sum(r["duplicate"] for r in rows),
        "with_problems": [{"row": i + 1, "problems": r["problems"]}
                          for i, r in enumerate(rows) if r["problems"]][:20],
        "preview": [r["record"] for r in rows[:5]],
        **info,
    }


def commit(conn: sqlite3.Connection, connector: Connector, draft_id: str) -> dict:
    """Write a draft's ready rows. Rows with problems or duplicates are skipped
    and counted, never written; a draft commits at most once."""
    row = conn.execute("SELECT * FROM ext_drafts WHERE id=?", (draft_id,)).fetchone()
    if row is None:
        raise ValueError(f"no draft '{draft_id}'")
    if row["status"] != "draft":
        raise ValueError(f"draft '{draft_id}' is already {row['status']}")
    if row["connector"] != connector.name:
        raise ValueError(f"draft '{draft_id}' belongs to connector '{row['connector']}'")
    created, skipped = [], 0
    for item in json.loads(row["rows"]):
        # re-check at commit time: the same invoice may have landed since the draft
        if item["problems"] or item["duplicate"] or connector.exists(row["object"], item["key"]):
            skipped += 1
            continue
        created.append(connector.create(row["object"], item["record"], item["key"]))
    conn.execute("UPDATE ext_drafts SET status='committed', committed_at=datetime('now') WHERE id=?",
                 (draft_id,))
    conn.commit()
    return {"draft_id": draft_id, "created": len(created), "skipped": skipped, "ids": created[:20]}
