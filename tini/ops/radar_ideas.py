"""Content-radar ideas as rows: one run per scan, one row per idea.

The radar still writes its markdown report (tini/ops/radar.py); this module reads that report
into SQLite so the Signals page can treat each idea on its own: flag it to pin it to the top,
or delete it. Parsing goes by structure, not by label text, so a report written in another
language still splits into the same ideas. The model does not always use the same layout, so
two are understood (the first "##" section is where ideas are looked for):

    ### Idea 1               <- layout 1: one idea per "###" block; **Title**: ... gives the title
    **Title**: ...              (else the heading); every "- label: text" bullet is a field
    - Why now: ...

    - **Title:** ...         <- layout 2: one idea per top-level list item ("-", "*" or "1.");
      - Why now: ...            its first line is the title, the indented bullets are fields

Every other "##" section is kept as the run's notes.

A report that cannot be split still becomes a run whose notes hold the whole text, so nothing
the model wrote is ever lost. Reports from before this table existed are imported once.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

_BOLD = re.compile(r"^\*\*(.+?)\*\*\s*:?\s*(.*)$")
_BULLET = re.compile(r"^\s*[-*]\s+(.*)$")
_TOP_ITEM = re.compile(r"^(?:[-*]|\d+[.)])\s+(.*)$")    # a list item at column 0


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("**", "")).strip()


def _sections(md: str) -> list[tuple[str, str]]:
    """Top-level "## " sections as (heading, body); text before the first one is dropped."""
    parts = re.split(r"^##\s+", md, flags=re.M)[1:]
    out = []
    for part in parts:
        heading, _, body = part.partition("\n")
        out.append((heading.strip(), body))
    return out


def _title(line: str) -> str:
    """A title from the first line of an item: "**Label:** text" gives the text, "**Text**" gives
    the text, anything else is the line itself."""
    line = line.strip()
    bold = _BOLD.match(line)
    return _clean(bold.group(2) or bold.group(1)) if bold else _clean(line)


def _fields(lines: list[str]) -> list[dict[str, str]]:
    """Every "- label: text" bullet in order; an indented line that is not a bullet continues the
    field before it."""
    fields: list[dict[str, str]] = []
    for line in lines:
        bullet = _BULLET.match(line)
        if bullet:
            label, sep, text = bullet.group(1).partition(":")
            fields.append({"label": _clean(label), "text": _clean(text)} if sep
                          else {"label": "", "text": _clean(label)})
        elif line.strip() and fields:
            fields[-1]["text"] = f"{fields[-1]['text']} {_clean(line)}".strip()
    return fields


def _heading_idea(heading: str, body: str) -> dict[str, Any]:
    """Layout 1: a "###" block. The title is its first bold line, else the heading."""
    title, rest = "", []
    for line in body.splitlines():
        bold = _BOLD.match(line.strip())
        if bold and not title:
            title = _clean(bold.group(2) or bold.group(1))
        else:
            rest.append(line)
    return {"title": title or _clean(heading), "fields": _fields(rest)}


def _list_ideas(body: str) -> list[dict[str, Any]]:
    """Layout 2: one idea per top-level list item; indented lines belong to the item above."""
    items: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        mark = _TOP_ITEM.match(line)
        if mark:
            items.append((mark.group(1), []))
        elif items:
            items[-1][1].append(line)
    return [{"title": _title(first), "fields": _fields(rest)} for first, rest in items]


def parse_report(md: str) -> tuple[list[dict[str, Any]], str]:
    """(ideas, notes): the ideas from the first "##" section (either layout) and the rest."""
    ideas: list[dict[str, Any]] = []
    notes: list[str] = []
    for index, (heading, body) in enumerate(_sections(md or "")):
        found: list[dict[str, Any]] = []
        if not ideas:
            if re.search(r"^###\s", body, flags=re.M):
                found = [_heading_idea(*block.partition("\n")[::2])
                         for block in re.split(r"^###\s+", body, flags=re.M)[1:]]
            elif index == 0:       # layout 2 only in the first section, so a later list of repos is not ideas
                found = _list_ideas(body)
        if found:
            ideas = found
        else:
            notes.append(f"## {heading}\n{body}".rstrip())
    if not ideas:                      # nothing to split: keep the whole report as notes
        return [], (md or "").strip()
    return ideas, "\n\n".join(notes).strip()


def save_run(conn: sqlite3.Connection, md: str, created_at: str | None = None,
             source_file: str | None = None) -> int:
    """Store one scan: a run row plus one row per idea. Returns the run id."""
    ideas, notes = parse_report(md)
    when = created_at or datetime.now().isoformat(sep=" ", timespec="seconds")
    run_id = conn.execute(
        "INSERT INTO radar_runs (created_at, source_file, notes_md, idea_count) VALUES (?,?,?,?)",
        (when, source_file, notes, len(ideas))).lastrowid
    conn.executemany(
        "INSERT INTO radar_ideas (run_id, position, title, fields_json) VALUES (?,?,?,?)",
        [(run_id, i, idea["title"], json.dumps(idea["fields"], ensure_ascii=False))
         for i, idea in enumerate(ideas)])
    conn.commit()
    return run_id


def reparse_unparsed(conn: sqlite3.Connection) -> int:
    """Split runs that were stored without ideas (their report had a layout an older parser did not
    know). Their notes still hold the whole report, so nothing is lost; runs that parse now get
    their ideas and keep only the remaining sections as notes."""
    fixed = 0
    for run in conn.execute("SELECT id, notes_md FROM radar_runs WHERE idea_count = 0").fetchall():
        if conn.execute("SELECT 1 FROM radar_ideas WHERE run_id = ? LIMIT 1", (run["id"],)).fetchone():
            continue
        ideas, notes = parse_report(run["notes_md"] or "")
        if not ideas:
            continue
        conn.executemany(
            "INSERT INTO radar_ideas (run_id, position, title, fields_json) VALUES (?,?,?,?)",
            [(run["id"], i, idea["title"], json.dumps(idea["fields"], ensure_ascii=False))
             for i, idea in enumerate(ideas)])
        conn.execute("UPDATE radar_runs SET idea_count = ?, notes_md = ? WHERE id = ?",
                     (len(ideas), notes, run["id"]))
        fixed += 1
    conn.commit()
    return fixed


def import_legacy(conn: sqlite3.Connection, home: Path) -> int:
    """Import .tini/radar/YYYY-MM-DD.md reports that predate the table. A file whose day already
    has a run (a live scan overwrites that day's file) or whose name was imported is skipped."""
    folder = home / "radar"
    if not folder.is_dir():
        return 0
    imported = 0
    for path in sorted(folder.glob("????-??-??.md")):
        seen = conn.execute(
            "SELECT 1 FROM radar_runs WHERE source_file = ? OR date(created_at) = ? LIMIT 1",
            (path.name, path.stem)).fetchone()
        if seen:
            continue
        # The file name is the report's day. Its modified time only supplies the hour, and only
        # when it falls on that same day (a copied or checked-out file carries today's time).
        modified = datetime.fromtimestamp(path.stat().st_mtime)
        stamp = (modified.isoformat(sep=" ", timespec="seconds") if modified.date().isoformat() == path.stem
                 else f"{path.stem} 00:00:00")
        save_run(conn, path.read_text(encoding="utf-8"), created_at=stamp, source_file=path.name)
        imported += 1
    return imported


def _idea_row(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "run_id": row["run_id"], "title": row["title"],
            "fields": json.loads(row["fields_json"] or "[]"), "flagged": bool(row["flagged"]),
            "run_at": row["created_at"]}


def page_payload(conn: sqlite3.Connection) -> dict[str, Any]:
    """What the Signals page shows: flagged ideas pinned on top, then one section per scan
    (newest first) holding that scan's remaining ideas. A scan whose ideas were all deleted or
    pinned disappears; a scan that never parsed into ideas stays, showing its notes."""
    base = ("SELECT i.*, r.created_at FROM radar_ideas i JOIN radar_runs r ON r.id = i.run_id ")
    flagged = [_idea_row(r) for r in conn.execute(
        base + "WHERE i.flagged = 1 ORDER BY i.flagged_at DESC, i.id DESC")]
    runs = []
    for run in conn.execute("SELECT * FROM radar_runs ORDER BY created_at DESC, id DESC"):
        ideas = [_idea_row(r) for r in conn.execute(
            base + "WHERE i.run_id = ? AND i.flagged = 0 ORDER BY i.position", (run["id"],))]
        if not ideas and run["idea_count"]:
            continue
        runs.append({"id": run["id"], "created_at": run["created_at"], "notes": run["notes_md"],
                     "ideas": ideas})
    return {"flagged": flagged, "runs": runs}


def set_flag(conn: sqlite3.Connection, idea_id: int, flagged: bool) -> bool:
    cur = conn.execute(
        "UPDATE radar_ideas SET flagged = ?, flagged_at = ? WHERE id = ?",
        (int(flagged), datetime.now().isoformat(sep=" ", timespec="seconds") if flagged else None, idea_id))
    conn.commit()
    return cur.rowcount > 0


def delete_idea(conn: sqlite3.Connection, idea_id: int) -> bool:
    cur = conn.execute("DELETE FROM radar_ideas WHERE id = ?", (idea_id,))
    conn.commit()
    return cur.rowcount > 0
