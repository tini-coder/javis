"""The organisation's objects and their fields — data, not code.

A connected system describes itself (a real connector returns its own schema
from `describe()`); the local stand-in reads `.tini/records/schema.json`, which
is written with two starter objects the first time it is needed and is meant to
be edited. Field types are deliberately few: string, number, date, list.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

FIELD_TYPES = ("string", "number", "date", "list")

DEFAULT_SCHEMA: dict = {
    "customer": {
        "label": "Customer",
        "key": ["tax_code", "name"],
        "fields": {
            "name": {"type": "string", "required": True},
            "tax_code": {"type": "string"},
            "email": {"type": "string"},
            "phone": {"type": "string"},
            "address": {"type": "string"},
        },
    },
    "invoice": {
        "label": "Invoice",
        "key": ["seller_tax_code", "number"],
        "fields": {
            "number": {"type": "string", "required": True, "hint": "invoice number (Số hoá đơn)"},
            "date": {"type": "date", "required": True},
            "seller_name": {"type": "string", "required": True},
            "seller_tax_code": {"type": "string", "hint": "seller's tax code (MST người bán)"},
            "buyer_name": {"type": "string"},
            "buyer_tax_code": {"type": "string"},
            "subtotal": {"type": "number", "hint": "amount before VAT"},
            "vat": {"type": "number", "hint": "VAT amount"},
            "total": {"type": "number", "required": True, "hint": "amount payable incl. VAT"},
            "currency": {"type": "string", "hint": "ISO code, e.g. VND"},
            "lines": {"type": "list", "hint": "items: [{description, quantity, unit_price, amount}]"},
        },
    },
}


def schema_path(home: Path) -> Path:
    return home / "records" / "schema.json"


def load_schema(home: Path) -> dict:
    """The organisation's objects. Writes the starter schema on first use."""
    path = schema_path(home)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_SCHEMA, indent=2, ensure_ascii=False), encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def describe_for_model(objects: dict, name: str | None = None) -> str:
    """Field list in a compact form a model reads well."""
    lines = []
    for obj, spec in objects.items():
        if name and obj != name:
            continue
        lines.append(f"{obj} ({spec.get('label', obj)}):")
        for field, f in spec["fields"].items():
            req = ", required" if f.get("required") else ""
            hint = f" - {f['hint']}" if f.get("hint") else ""
            lines.append(f"  {field}: {f.get('type', 'string')}{req}{hint}")
    return "\n".join(lines)


_NUMBER_JUNK = re.compile(r"[^\d,.\-]")


def _number(value) -> float:
    """Numbers as people write them: "1.250.000 đ", "1,250,000", "1250000.5"."""
    if isinstance(value, bool):
        raise TypeError("not a number")
    if isinstance(value, int | float):
        return value
    text = _NUMBER_JUNK.sub("", str(value))
    if not text or text in "-.,":
        raise ValueError("not a number")
    # Both separators present: the LAST one is the decimal mark.
    if "," in text and "." in text:
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        text = text.replace(thousands, "").replace(decimal, ".")
    else:
        sep = "," if "," in text else "." if "." in text else ""
        # one separator followed by exactly 3 digits, or repeated: thousands
        if sep and (text.count(sep) > 1 or len(text.rsplit(sep, 1)[1]) == 3):
            text = text.replace(sep, "")
        else:
            text = text.replace(",", ".")
    number = float(text)
    return int(number) if number.is_integer() else number


def _date(value) -> str:
    if isinstance(value, date | datetime):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError("not a date (expected YYYY-MM-DD or DD/MM/YYYY)")


def clean_record(spec: dict, raw: dict) -> tuple[dict, list[str]]:
    """Coerce a raw record to the object's fields. Returns (record, problems).

    Unknown keys are dropped (the target system would reject them); empty
    values are omitted; a missing required field or an uncoercible value is a
    problem, reported per field so a human can fix exactly that cell."""
    record: dict = {}
    problems: list[str] = []
    for field, f in spec["fields"].items():
        value = raw.get(field)
        if value is None or (isinstance(value, str) and not value.strip()) or value == []:
            if f.get("required"):
                problems.append(f"{field}: required")
            continue
        kind = f.get("type", "string")
        try:
            if kind == "number":
                record[field] = _number(value)
            elif kind == "date":
                record[field] = _date(value)
            elif kind == "list":
                if not isinstance(value, list):
                    raise ValueError("not a list")
                record[field] = value
            else:
                record[field] = str(value).strip()
        except (ValueError, TypeError) as exc:
            problems.append(f"{field}: {exc} ({value!r})")
    return record, problems
