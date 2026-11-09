"""One CSV or Excel sheet → many records, through a column mapping.

The mapping is {csv column: field}. Columns whose header already names a field
(case, spaces, underscores and Vietnamese diacritics ignored) map themselves;
the model fills in the rest from the headers it is shown, and anything left
unmapped is ignored and reported, never guessed silently.

.xlsx needs the `[records]` extra (openpyxl); only the first sheet is read, and
its first non-empty row is the header.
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


def read_xlsx(path: Path) -> tuple[list[str], list[dict]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError("reading .xlsx needs the records extra: "
                         "pip install 'tini-agent[records]' (or save the sheet as CSV)") from exc
    workbook = load_workbook(path, read_only=True, data_only=True)  # formulas -> their values
    try:
        values = workbook.worksheets[0].iter_rows(values_only=True)
        rows = [r for r in values if any(c not in (None, "") for c in r)]
    finally:
        workbook.close()
    if len(rows) > MAX_ROWS + 1:
        raise ValueError(f"more than {MAX_ROWS} rows; split the file")
    if not rows:
        return [], []
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    # Cells keep their types: a date cell is a datetime and a number stays a
    # number, which schema.clean_record already understands.
    return headers, [{h: c for h, c in zip(headers, row) if h} for row in rows[1:]]


def read_table(path: Path) -> tuple[list[str], list[dict]]:
    return read_xlsx(path) if path.suffix.lower() == ".xlsx" else read_csv(path)


def auto_mapping(headers: list[str], fields: dict) -> dict[str, str]:
    by_norm = {_norm(f): f for f in fields}
    return {h: by_norm[_norm(h)] for h in headers if _norm(h) in by_norm}


def apply_mapping(rows: list[dict], mapping: dict[str, str]) -> list[dict]:
    return [{field: row.get(column) for column, field in mapping.items()} for row in rows]
