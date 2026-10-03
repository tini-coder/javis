"""Monthly product metrics in the user's Markdown vault.

One note per product, `<vault>/07 - Products/<product>/03-metrics.md`, holding
a table with one row per (month, channel). This module only ever ADDS rows: it
never edits or deletes an existing line, and every path is confined to the
products folder. The maths comes from tini/ops/marketing_metrics.py.
"""

from __future__ import annotations

from pathlib import Path

from tini.ops import marketing_metrics as mm

PRODUCTS_DIR = "07 - Products"
FILE_NAME = "03-metrics.md"
COLUMNS = ["Month", "Channel", "Spend", "Orders", "Revenue", "CPA", "ROAS", "Refunds", "Commission paid", "Profit"]


class VaultError(ValueError):
    """The request cannot be honoured; the message says why."""


def metrics_path(vault: str | Path, product: str) -> Path:
    """The product's metrics note, refusing anything that escapes the products folder."""
    name = (product or "").strip()
    if not name or name.startswith(".") or any(c in name for c in "/\\\0"):
        raise VaultError(f"invalid product name {product!r}")
    root = (Path(vault).expanduser() / PRODUCTS_DIR).resolve()
    path = (root / name / FILE_NAME).resolve()
    if root not in path.parents:
        raise VaultError(f"invalid product name {product!r}")
    return path


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _table_lines(text: str) -> list[tuple[int, str]]:
    return [(i, ln) for i, ln in enumerate(text.splitlines()) if ln.lstrip().startswith("|")]


def read_rows(path: Path) -> list[dict[str, str]]:
    """Every data row of the metrics table, as {column: value}. [] if the note is missing."""
    if not path.exists():
        return []
    table = [ln for _, ln in _table_lines(path.read_text(encoding="utf-8"))]
    if len(table) < 2:
        return []
    header = _cells(table[0])
    rows = []
    for line in table[2:]:  # skip header and the ---- separator
        cells = _cells(line)
        if any(cells):
            rows.append(dict(zip(header, cells)))
    return rows


def _fmt(value: float, digits: int = 0) -> str:
    return f"{value:.{digits}f}"


def build_row(month: str, channel: str, spend: float, orders: float, revenue: float,
              refunds: float | None = None, commission: float | None = None,
              margin: float | None = None) -> list[str]:
    """One table row. CPA/ROAS/Profit are computed here, blank when undefined."""
    if len(month) != 7 or month[4] != "-" or not (month[:4] + month[5:]).isdigit() or not 1 <= int(month[5:]) <= 12:
        raise VaultError(f"month must look like 2026-09, got {month!r}")
    if not (channel or "").strip():
        raise VaultError("channel is required (e.g. ads, affiliate)")
    base = {"spend": spend, "orders": orders, "revenue": revenue}
    cpa = mm.compute("cpa", base)
    roas = mm.compute("roas", base)
    profit = ""
    if margin is not None:
        result = mm.compute("profit", {**base, "margin": margin, "commission": commission or 0})
        profit = _fmt(result["value"]) if "value" in result else ""
    return [
        month, channel.strip(), _fmt(spend), _fmt(orders), _fmt(revenue),
        _fmt(cpa["value"]) if "value" in cpa else "",
        _fmt(roas["value"], 2) if "value" in roas else "",
        "" if refunds is None else _fmt(refunds),
        "" if commission is None else _fmt(commission),
        profit,
    ]


def append_row(path: Path, product: str, row: list[str]) -> None:
    """Add `row` to the table, after its last row. Creates the note (with the
    standard header) if missing. Refuses a duplicate (month, channel)."""
    key = (row[0], row[1].lower())
    for existing in read_rows(path):
        if (existing.get("Month", ""), existing.get("Channel", "").lower()) == key:
            raise VaultError(f"{row[0]} / {row[1]} already has a row in {path.name}; edit it by hand")
    line = "| " + " | ".join(row) + " |"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        header = "| " + " | ".join(COLUMNS) + " |\n|" + "---|" * len(COLUMNS)
        path.write_text(f"# Metrics: {product}\n\n{header}\n{line}\n", encoding="utf-8")
        return
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    table = _table_lines(text)
    if table:
        lines.insert(table[-1][0] + 1, line)
    else:
        header = "| " + " | ".join(COLUMNS) + " |"
        lines += ["", header, "|" + "---|" * len(COLUMNS), line]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
