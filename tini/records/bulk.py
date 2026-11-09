"""One CSV → many records, through a column mapping.

The mapping is {csv column: field}. Columns whose header already names a field
(case, spaces, underscores and Vietnamese diacritics ignored) map themselves;
the model fills in the rest from the headers it is shown, and anything left
unmapped is ignored and reported, never guessed silently.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from pathlib import Path

MAX_ROWS = 5000


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return "".join(c for c in text.lower() if c.isalnum())


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig", errors="strict") if raw else ""
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = [h.strip() for h in (reader.fieldnames or [])]
    rows = []
    for i, row in enumerate(reader):
        if i >= MAX_ROWS:
            raise ValueError(f"more than {MAX_ROWS} rows; split the file")
        rows.append({(k or "").strip(): v for k, v in row.items()})
    return headers, rows


def auto_mapping(headers: list[str], fields: dict) -> dict[str, str]:
    by_norm = {_norm(f): f for f in fields}
    return {h: by_norm[_norm(h)] for h in headers if _norm(h) in by_norm}


def apply_mapping(rows: list[dict], mapping: dict[str, str]) -> list[dict]:
    return [{field: row.get(column) for column, field in mapping.items()} for row in rows]
