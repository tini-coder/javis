"""DETERMINISTIC EVAL — create_contract: the client lands in the template's "Bên sử dụng" block.

Builds real .docx files in memory (stdlib zipfile) and fakes Google Drive, so this
pins the filling rules and the reply without a network or an account.
"""

import io
import zipfile

import pytest

from tini.db import connect
from tini.tools import contract

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def para(*runs: str) -> str:
    return "<w:p><w:pPr><w:jc w:val=\"left\"/></w:pPr>" + "".join(
        f"<w:r><w:rPr><w:b/></w:rPr><w:t xml:space=\"preserve\">{r}</w:t></w:r>" for r in runs) + "</w:p>"


def docx(*paragraphs: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{''.join(paragraphs)}</w:body></w:document>")
    return out.getvalue()


def text_of(data: bytes) -> list[str]:
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()
    return ["".join(contract._texts(p)) for p in contract.PARAGRAPH.findall(xml)]


TEMPLATE = docx(
    para("HỢP ĐỒNG DỊCH VỤ"),
    para("BÊN CUNG CẤP (Bên A): Công ty Tini"),
    para("Điện thoại: 0281234567"),
    para("BÊN SỬ DỤNG (Bên B): ", "................"),   # split across runs, as Word does
    para("Đại diện: ", "........"),
    para("Điện thoại: .......... Email: .........."),
    para("Tên tài khoản: .........."),
    para("Điều 1. Nội dung"),
    para("Điện thoại: ........"),                          # after Điều 1: not the client's block
)
LAN = {"name": "Nguyễn Lan", "company": "Công ty An Phát", "phone": "0908 111 222",
       "email": "lan@anphat.vn", "date": "10/10/2026"}


def test_the_client_block_is_filled_and_nothing_else():
    out, filled = contract.fill_docx(TEMPLATE, LAN)
    t = text_of(out)
    assert t[1] == "BÊN CUNG CẤP (Bên A): Công ty Tini" and t[2] == "Điện thoại: 0281234567"
    assert t[3] == "BÊN SỬ DỤNG (Bên B): Công ty An Phát"
    assert t[4] == "Đại diện: Nguyễn Lan"
    assert t[5] == "Điện thoại: 0908 111 222 Email: lan@anphat.vn"
    assert t[6] == "Tên tài khoản: .........."      # a bank account name is not the client's name
    assert t[8] == "Điện thoại: ........"
    assert filled == {"company", "name", "phone", "email"}


def test_a_label_that_already_has_text_is_left_alone():
    out, _ = contract.fill_docx(docx(para("Bên sử dụng:"), para("Điện thoại: 0900 000 000")), LAN)
    assert text_of(out)[1] == "Điện thoại: 0900 000 000"


def test_placeholders_win_when_the_template_has_them():
    out, filled = contract.fill_docx(docx(para("Ký với {{ten}} ", "({{ cong_ty }}) ngày {{ngay}}"),
                                          para("Bên B: ....")), LAN)
    assert text_of(out) == ["Ký với Nguyễn Lan (Công ty An Phát) ngày 10/10/2026", "Bên B: ...."]
    assert {"name", "company", "date"} <= filled


def test_formatting_and_other_parts_survive():
    out, _ = contract.fill_docx(TEMPLATE, LAN)
    z = zipfile.ZipFile(io.BytesIO(out))
    assert z.read("[Content_Types].xml") == b"<Types/>"
    xml = z.read("word/document.xml").decode()
    assert xml.count("<w:b/>") == TEMPLATE_RUNS and '<w:jc w:val="left"/>' in xml


TEMPLATE_RUNS = zipfile.ZipFile(io.BytesIO(TEMPLATE)).read("word/document.xml").decode().count("<w:b/>")


# ---- the tool, with a fake Drive

class FakeDrive:
    def __init__(self, files):
        self.files, self.uploads = files, []

    def find_file(self, home, name):
        return self.files.get(name)

    def download_docx(self, home, file):
        return TEMPLATE

    def upload_docx(self, home, filename, content, parents=None):
        self.uploads.append((filename, content, parents))
        return {"id": "new", "url": "https://drive.google.com/open?id=new"}


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    c.execute("INSERT INTO contacts (name, company_name, phone) VALUES ('Nguyễn Lan', 'Công ty An Phát', '0908')")
    c.execute("INSERT INTO contacts (name) VALUES ('Lan Anh')")
    c.commit()
    yield c
    c.close()


def test_the_tool_copies_the_template_next_to_it_and_says_what_is_missing(conn, tmp_path):
    drive = FakeDrive({"Contract.docx": {"id": "t", "name": "Contract.docx", "parents": ["folder"]}})
    reply = contract.create_contract(conn, tmp_path, "nguyen lan", drive=drive)
    [(name, content, parents)] = drive.uploads
    assert name.startswith("Hợp đồng - Nguyễn Lan - ") and parents == ["folder"]
    assert "Công ty An Phát" in " ".join(text_of(content))
    assert "https://drive.google.com/open?id=new" in reply and "chưa có email" in reply


def test_two_matching_contacts_ask_instead_of_guessing(conn, tmp_path):
    drive = FakeDrive({"Contract.docx": {"id": "t", "name": "Contract.docx"}})
    assert "Có 2 contact" in contract.create_contract(conn, tmp_path, "lan", drive=drive)
    assert drive.uploads == []


def test_a_missing_template_or_contact_creates_nothing(conn, tmp_path):
    drive = FakeDrive({})
    assert "Không thấy file mẫu" in contract.create_contract(conn, tmp_path, "Nguyễn Lan", drive=drive)
    assert "Không có contact" in contract.create_contract(conn, tmp_path, "Bình", drive=drive)
    assert drive.uploads == []


def test_the_value_takes_the_place_of_the_dots_not_of_the_label():
    out, _ = contract.fill_docx(docx(para("Bên sử dụng"), para("Đại diện: ", "........")), LAN)
    xml = zipfile.ZipFile(io.BytesIO(out)).read("word/document.xml").decode()
    assert contract._texts(contract.PARAGRAPH.findall(xml)[1]) == ["Đại diện:", " Nguyễn Lan"]


def test_a_drive_failure_is_reported_and_says_not_to_write_a_contract_instead(conn, tmp_path):
    class ReadOnlyDrive(FakeDrive):
        def upload_docx(self, home, filename, content, parents=None):
            raise RuntimeError("<HttpError 403 ... Request had insufficient authentication scopes.>")
    drive = ReadOnlyDrive({"Contract.docx": {"id": "t", "name": "Contract.docx"}})
    reply = contract.create_contract(conn, tmp_path, "Nguyễn Lan", drive=drive)
    assert "tini connect google-drive" in reply and "KHÔNG tự soạn" in reply


def test_a_read_only_drive_login_is_caught_before_any_upload(tmp_path):
    import json

    from tini.memory.knowledge import google_drive

    pytest.importorskip("google.oauth2.credentials")
    (tmp_path / "google-drive-token.json").write_text(json.dumps({
        "token": "t", "refresh_token": "r", "client_id": "c", "client_secret": "s",
        "scopes": [google_drive.DRIVE_READONLY_SCOPE]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="read-only"):
        google_drive._credentials(tmp_path, [google_drive.DRIVE_READONLY_SCOPE, google_drive.DRIVE_FILE_SCOPE])
