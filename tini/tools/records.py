"""Records tools — the loop's hands on the organisation's own systems.

Four tools, behind TINI_RECORDS=1 (see tini/records/ for the pipeline):

  list_record_objects  what can be created, and which fields each object has
  draft_records        read a file from the inbox into a DRAFT (writes nothing)
  commit_records       write a draft — only after the user said yes
  find_records         look up what is already there (lookups, simple reports)
"""

from __future__ import annotations

import json
import sqlite3

from tini.config import Settings
from tini.records import pipeline
from tini.records.connectors import Connector, LocalConnector
from tini.records.schema import describe_for_model
from tini.tools.registry import Tool


def make_tools(conn: sqlite3.Connection, settings: Settings, client=None,
               connector: Connector | None = None) -> list[Tool]:
    target = connector or LocalConnector(conn, settings.home)

    def list_record_objects() -> str:
        files = sorted(p.name for p in pipeline.inbox(settings.home).iterdir() if p.is_file())
        return (f"Connected system: {target.name}\n\n{describe_for_model(target.describe())}"
                f"\n\nFiles in the inbox: {', '.join(files) or '(none)'}")

    def draft_records(file: str, object: str, mapping: dict | None = None) -> str:
        draft = pipeline.draft_from_file(conn, settings.home, target, file, object,
                                         client=client, model=settings.model,
                                         mapping=mapping)
        return json.dumps(draft, ensure_ascii=False, indent=1)

    def commit_records(draft_id: str) -> str:
        return json.dumps(pipeline.commit(conn, target, draft_id), ensure_ascii=False)

    def find_records(object: str, text: str = "", limit: int = 20) -> str:
        rows = target.find(object, text, max(1, min(int(limit), 200)))
        return json.dumps(rows, ensure_ascii=False) if rows else f"No {object} records found."

    return [
        Tool(
            name="list_record_objects",
            description=("List the objects the organisation's connected system has (invoice, "
                         "customer, ...), their fields, and the files waiting in the inbox. "
                         "Call this first when the user wants to create records from a file."),
            input_schema={"type": "object", "properties": {}},
            fn=list_record_objects,
        ),
        Tool(
            name="draft_records",
            description=(
                "Read a file from the inbox into a DRAFT of records. Writes NOTHING. An image or "
                "PDF (invoice, receipt) becomes one record; a CSV or .xlsx becomes one record per row. "
                "Show the user the preview, the row count, duplicates and every problem, and ask "
                "them to confirm before commit_records. For a sheet whose headers do not match the "
                "field names, pass mapping {column: field}."),
            input_schema={
                "type": "object",
                "properties": {
                    "file": {"type": "string", "description": "file name in the inbox"},
                    "object": {"type": "string", "description": "target object, e.g. 'invoice'"},
                    "mapping": {"type": "object", "description": "optional {column: field}",
                                "additionalProperties": {"type": "string"}},
                },
                "required": ["file", "object"],
            },
            fn=draft_records,
        ),
        Tool(
            name="commit_records",
            description=("Write a draft into the connected system. ONLY call this after the user "
                         "has seen the draft and explicitly confirmed. Rows with problems and "
                         "duplicates are skipped, never written."),
            input_schema={"type": "object",
                          "properties": {"draft_id": {"type": "string"}},
                          "required": ["draft_id"]},
            fn=commit_records,
        ),
        Tool(
            name="find_records",
            description=("Look up records already in the connected system, newest first, "
                         "optionally containing some text. Use for lookups and simple reports."),
            input_schema={
                "type": "object",
                "properties": {
                    "object": {"type": "string"},
                    "text": {"type": "string", "description": "optional text to match"},
                    "limit": {"type": "integer", "description": "max rows, default 20, max 200"},
                },
                "required": ["object"],
            },
            fn=find_records,
        ),
    ]
