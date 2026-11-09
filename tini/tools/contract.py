"""create_contract — copy the contract template in Google Drive and fill in the client.

    "tạo hợp đồng với An"  ──► contacts row for An (name, company, phone, email)
                           ──► Contract.docx from Drive (TINI_CONTRACT_TEMPLATE)
                           ──► fill the client's party ──► a NEW .docx next to it

Two ways the template can mark where the client goes, both supported:
  1. placeholders anywhere: {{ten}} {{cong_ty}} {{dien_thoai}} {{email}} {{ngay}}
  2. no placeholders: the paragraphs under the "Bên sử dụng" heading (or "Bên B"),
     where a label line such as "Điện thoại: ........" gets its dots replaced.
A field the contact does not have stays blank and is named in the reply.

The template is only read. Registered only when Google Drive is connected.
"""

from __future__ import annotations

import html
import io
import os
import re
import sqlite3
import unicodedata
import zipfile
from datetime import date
from pathlib import Path

from tini.tools.registry import Tool

DEFAULT_TEMPLATE = "Contract.docx"
SECTION_LINES = 14   # how far below the heading the client's party can run

PLACEHOLDERS = {
    "ten": "name", "ho_ten": "name", "name": "name", "khach_hang": "name",
    "cong_ty": "company", "company": "company",
    "dien_thoai": "phone", "sdt": "phone", "phone": "phone",
    "email": "email", "ngay": "date", "date": "date",
}
# Folded label (no accents, lowercase) -> field. Checked in order, first hit wins.
LABELS: list[tuple[str, str | None]] = [
    ("tai khoan", None), ("ngan hang", None), ("ma so thue", None),   # "Tên tài khoản" is not the client's name
    ("dien thoai", "phone"), ("sdt", "phone"), ("so dt", "phone"), ("di dong", "phone"), ("tel", "phone"),
    ("email", "email"), ("e-mail", "email"), ("thu dien tu", "email"),
    ("cong ty", "company"), ("don vi", "company"), ("doanh nghiep", "company"), ("to chuc", "company"),
    ("dai dien", "name"), ("ho va ten", "name"), ("ho ten", "name"), ("ong/ba", "name"), ("ten", "name"),
    ("ben su dung", "party"), ("ben xu dung", "party"), ("ben b", "party"),
]
FIELD_VI = {"name": "tên", "company": "công ty", "phone": "điện thoại", "email": "email"}

PARAGRAPH = re.compile(r"<w:p(?=[ >]).*?</w:p>", re.DOTALL)
TEXT_RUN = re.compile(r"(<w:t(?=[ >])[^>]*>)(.*?)(</w:t>)", re.DOTALL)
FILLER = r"[ \t]*(?:[.…_]{2,}[ \t.…_]*)?"
LABELLED = re.compile(r"(?P<label>[^:：]{1,48})[:：](?P<fill>" + FILLER + r")(?=$|[^ \t.…_])")


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower().strip()


def find_contact(conn: sqlite3.Connection, name: str) -> list[dict]:
    """Contacts whose name or company contains `name`, accents and case ignored."""
    want = fold(name)
    rows = conn.execute("SELECT id, name, company_name, email, phone FROM contacts ORDER BY id").fetchall()
    found = [dict(r) for r in rows if want and (want in fold(r["name"]) or want in fold(r["company_name"] or ""))]
    exact = [r for r in found if fold(r["name"]) == want or fold(r["company_name"] or "") == want]
    return exact or found


def _field(label: str) -> str | None:
    folded = re.sub(r"^[\s\-–•*\d.)]+", "", fold(label))
    for key, field in LABELS:
        if re.search(rf"(?<![a-z]){re.escape(key)}(?![a-z])", folded):
            return field
    return None


Edit = tuple[int, int, str]   # replace text[start:end] with the string


def _line_edits(text: str, values: dict[str, str], filled: set[str]) -> list[Edit]:
    """Edits that put a value after each known label on one line, replacing only the dots.
    A label that already has text is left alone."""
    edits = []
    for m in LABELLED.finditer(text):
        field = _field(m["label"])
        if field == "party":   # the party heading itself takes the company, else the person
            field = "company" if values.get("company") else "name"
        value = values.get(field or "", "")
        if not value or not m["fill"].strip(" \t") and m.end() < len(text):
            continue
        filled.add(field)
        edits.append((m.start("fill"), m.end("fill"), f" {value}" + (" " if m.end() < len(text) else "")))
    return edits


def fill_paragraphs(paragraphs: list[str], values: dict[str, str]) -> tuple[list[list[Edit]], set[str]]:
    """The whole filling logic on plain paragraph texts (document order). Returns the edits
    for each paragraph and the fields that found a home."""
    filled: set[str] = set()
    edits: list[list[Edit]] = [[] for _ in paragraphs]
    for i, text in enumerate(paragraphs):
        for m in re.finditer(r"\{\{\s*([^{}]+?)\s*\}\}", text):
            field = PLACEHOLDERS.get(fold(m[1]).replace(" ", "_"))
            if field:
                filled.add(field)
                edits[i].append((m.start(), m.end(), values.get(field, "")))
    if filled:
        return edits, filled

    # The heading the user named wins over the generic "Bên B".
    starts = ([i for i, t in enumerate(paragraphs) if re.search(r"ben (?:su|xu) dung", fold(t))]
              or [i for i, t in enumerate(paragraphs) if re.match(r"ben b\b", fold(t))])
    for start in starts[:1]:
        for i in range(start, min(start + SECTION_LINES, len(paragraphs))):
            if i > start and re.match(r"(?:ben [a-z]|dieu \d|can cu)", fold(paragraphs[i])):
                break   # the next party or the first article: the client's block is over
            edits[i] = _line_edits(paragraphs[i], values, filled)
    return edits, filled


def apply_edits(text: str, edits: list[Edit]) -> str:
    for start, end, repl in sorted(edits, reverse=True):
        text = text[:start] + repl + text[end:]
    return text


def _texts(paragraph_xml: str) -> list[str]:
    return [html.unescape(m[2]) for m in TEXT_RUN.finditer(paragraph_xml)]


def _rewrite(paragraph_xml: str, edits: list[Edit]) -> str:
    """Apply edits run by run, so every character outside them keeps its own formatting.
    Word splits a line into runs at will ("Điện thoại: " bold, "......" plain); the value
    goes into the run that held the first dot, so it looks like what it replaced."""
    runs = _texts(paragraph_xml)
    bounds, pos = [], 0
    for r in runs:
        bounds.append((pos, pos + len(r)))
        pos += len(r)

    def run_at(i: int) -> int:
        return next((k for k, (a, b) in enumerate(bounds) if a <= i < b), len(runs) - 1)

    # Last edit first: an edit only shifts text after it, so earlier offsets stay valid.
    for start, end, repl in sorted(edits, reverse=True):
        visible = next((i for i in range(start, end) if not runs[run_at(i)][i - bounds[run_at(i)][0]].isspace()),
                       start)
        home = run_at(visible)
        at = max(start, bounds[home][0]) - bounds[home][0]
        for k, (a, b) in enumerate(bounds):   # cut the span out of every run it touches
            lo, hi = max(start, a), min(end, b)
            if lo < hi:
                runs[k] = runs[k][:lo - a] + runs[k][hi - a:]
        runs[home] = runs[home][:at] + repl + runs[home][at:]
    it = iter(runs)

    def swap(m: re.Match) -> str:
        opening = m[1] if "xml:space" in m[1] else m[1][:-1] + ' xml:space="preserve">'
        return opening + html.escape(next(it), quote=False) + m[3]
    return TEXT_RUN.sub(swap, paragraph_xml)


def fill_docx(data: bytes, values: dict[str, str]) -> tuple[bytes, set[str]]:
    """Fill a .docx (bytes in, bytes out). Only word/document.xml changes."""
    src = zipfile.ZipFile(io.BytesIO(data))
    xml = src.read("word/document.xml").decode("utf-8")
    paragraphs = list(PARAGRAPH.finditer(xml))
    edits, filled = fill_paragraphs(["".join(_texts(m.group(0))) for m in paragraphs], values)
    pieces, pos = [], 0
    for m, todo in zip(paragraphs, edits):
        pieces += [xml[pos:m.start()], _rewrite(m.group(0), todo) if todo else m.group(0)]
        pos = m.end()
    pieces.append(xml[pos:])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            body = "".join(pieces).encode("utf-8") if item.filename == "word/document.xml" else src.read(item)
            dst.writestr(item, body)
    return out.getvalue(), filled


def contact_values(contact: dict, today: date | None = None) -> dict[str, str]:
    return {"name": contact["name"], "company": contact.get("company_name") or "",
            "phone": contact.get("phone") or "", "email": contact.get("email") or "",
            "date": (today or date.today()).strftime("%d/%m/%Y")}


def _failed(step: str, exc: Exception) -> str:
    """A failure the model must relay as-is. Without the last sentence a model was seen writing
    a whole contract of its own in chat, which looks like success and is not the template."""
    reason = str(exc)
    if "insufficient authentication scopes" in reason or "insufficientPermissions" in reason:
        reason = ("Google Drive đang chỉ được cấp quyền đọc. Chạy `tini connect google-drive` "
                  "và cho phép quyền tạo file, rồi thử lại.")
    return (f"Không tạo được hợp đồng: lỗi khi {step}. {reason[:300]}\n"
            "Chưa có file nào được tạo. Báo lỗi này cho người dùng; KHÔNG tự soạn nội dung hợp đồng thay thế.")


def create_contract(conn: sqlite3.Connection, home: Path, contact: str, drive=None) -> str:
    """The tool body. `drive` is the google_drive module (a fake in tests)."""
    if drive is None:
        from tini.memory.knowledge import google_drive as drive
    matches = find_contact(conn, contact)
    if not matches:
        return f"Không có contact nào tên '{contact}'. Kiểm tra lại tên, hoặc thêm contact trước."
    if len(matches) > 1:
        names = "; ".join(f"{m['name']}" + (f" ({m['company_name']})" if m["company_name"] else "")
                          for m in matches[:5])
        return f"Có {len(matches)} contact khớp '{contact}': {names}. Hỏi người dùng chọn ai."
    person = matches[0]
    template_name = os.getenv("TINI_CONTRACT_TEMPLATE", DEFAULT_TEMPLATE)
    template = drive.find_file(home, template_name)
    if template is None and template_name.lower().endswith(".docx"):
        template = drive.find_file(home, template_name[:-5])   # the same template kept as a Google Doc
    if template is None:
        return f"Không thấy file mẫu '{template_name}' trong Google Drive."
    values = contact_values(person)
    try:
        filled_doc, filled = fill_docx(drive.download_docx(home, template), values)
    except Exception as exc:  # noqa: BLE001 — Drive/auth errors become a reply the model can relay
        return _failed("tải file mẫu", exc)
    if not filled:
        return (f"Không tìm thấy chỗ điền thông tin khách trong '{template['name']}': không có placeholder "
                "như {{ten}} và không có mục 'Bên sử dụng'. Chưa tạo file nào.")
    filename = f"Hợp đồng - {person['name']} - {date.today().isoformat()}.docx"
    try:
        made = drive.upload_docx(home, filename, filled_doc, template.get("parents"))
    except Exception as exc:  # noqa: BLE001
        return _failed("lưu hợp đồng lên Google Drive", exc)
    missing = [FIELD_VI[f] for f in ("phone", "email") if not values[f]]
    lines = [f"Đã tạo [{filename}]({made['url']}) từ '{template['name']}' cho {person['name']}.",
             "Đã điền: " + ", ".join(FIELD_VI.get(f, f) for f in sorted(filled) if f in FIELD_VI) + "."]
    if missing:
        lines.append("Contact chưa có " + ", ".join(missing) + ", các chỗ đó vẫn để trống.")
    lines.append("File mẫu không bị sửa. Đây là bản cần người có thẩm quyền xem trước khi ký.")
    return "\n".join(lines)


def make_tool(conn: sqlite3.Connection, home: Path) -> Tool:
    return Tool(
        name="create_contract",
        description=(
            "Tạo hợp đồng cho một contact: chép file hợp đồng mẫu trong Google Drive "
            f"({DEFAULT_TEMPLATE}) thành file mới và điền thông tin contact vào phần Bên sử dụng. "
            "Dùng khi người dùng yêu cầu tạo/làm hợp đồng với một khách hàng có tên."
        ),
        input_schema={
            "type": "object",
            "properties": {"contact": {"type": "string", "description": "tên contact hoặc tên công ty"}},
            "required": ["contact"],
        },
        fn=lambda contact: create_contract(conn, home, contact),
    )
