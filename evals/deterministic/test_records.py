"""tini/records — files become records in the organisation's system, never silently.

Offline: the vision model is a ScriptedClient, the organisation's system is the
LocalConnector (SQLite). What is pinned: values are cleaned by the schema, the
inbox is the only place files are read from, a draft writes nothing, a commit
writes once, and the same invoice is never created twice.
"""

from __future__ import annotations

import json

import pytest

from evals.helpers import ScriptedClient, make_tini, response, text_block, tool_block
from tini.db import connect
from tini.loop.models import OpenAICompatClient
from tini.ops.auth import permission_for_tool
from tini.records import pipeline
from tini.records.connectors import LocalConnector
from tini.records.schema import DEFAULT_SCHEMA, clean_record

INVOICE = DEFAULT_SCHEMA["invoice"]
CUSTOMER = DEFAULT_SCHEMA["customer"]


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def db(home):
    home.mkdir(parents=True, exist_ok=True)
    return connect(home)


def put(home, name: str, data: bytes | str) -> None:
    pipeline.save_to_inbox(home, name, data.encode() if isinstance(data, str) else data)


def count(db) -> int:
    return db.execute("SELECT COUNT(*) FROM ext_records").fetchone()[0]


# ── schema: the model proposes, the schema decides ─────────────────────

@pytest.mark.parametrize("raw, expected", [
    ("1.250.000", 1250000), ("1,250,000", 1250000), ("1.250.000 đ", 1250000),
    ("12.500", 12500), ("1.5", 1.5), ("1.250,75", 1250.75), ("1,250.75", 1250.75), (980, 980),
])
def test_numbers_as_people_write_them(raw, expected):
    record, problems = clean_record(INVOICE, {"number": "1", "date": "2026-01-02",
                                              "seller_name": "A", "total": raw})
    assert problems == [] and record["total"] == expected


def test_clean_record_reports_each_bad_field_and_drops_unknown_keys():
    record, problems = clean_record(INVOICE, {"number": "0001", "date": "31/12/2026",
                                              "total": "abc", "hacker": "x"})
    assert record == {"number": "0001", "date": "2026-12-31"}
    assert "seller_name: required" in problems
    assert any(p.startswith("total:") for p in problems)


# ── the inbox is the only door ────────────────────────────────────────

def test_tools_cannot_read_outside_the_inbox(home):
    put(home, "a.csv", "name\nAcme\n")
    with pytest.raises(FileNotFoundError, match="not in the inbox"):
        pipeline.inbox_file(home, "../../etc/passwd")
    assert pipeline.inbox_file(home, "some/dir/a.csv").name == "a.csv"


def test_upload_keeps_only_the_base_name_and_known_types(home):
    assert pipeline.save_to_inbox(home, "../../x.csv", b"name\n").parent == home / "inbox"
    with pytest.raises(ValueError, match="unsupported"):
        pipeline.save_to_inbox(home, "run.sh", b"rm -rf /")
    with pytest.raises(ValueError, match="empty"):
        pipeline.save_to_inbox(home, "a.csv", b"")


# ── CSV: many records, one confirm ────────────────────────────────────

CSV = ("Tên khách hàng;Mã số thuế;Email;Ghi chú\n"
       "Công ty An Phát;0101234567;an@example.vn;vip\n"
       ";0109999999;no-name@example.vn;\n"
       "Công ty An Phát;0101234567;an@example.vn;again\n"
       "Bình Minh;0107654321;;\n")


def test_csv_draft_writes_nothing_then_commit_writes_clean_rows_once(home, db):
    put(home, "khach.csv", CSV)
    target = LocalConnector(db, home)
    draft = pipeline.draft_from_file(db, home, target, "khach.csv", "customer",
                                     mapping={"Tên khách hàng": "name", "Mã số thuế": "tax_code"})
    assert count(db) == 0, "a draft must never write to the organisation's system"
    assert draft["rows"] == 4 and draft["ready"] == 2 and draft["duplicates"] == 1
    assert draft["with_problems"] == [{"row": 2, "problems": ["name: required"]}]
    assert draft["mapping"] == {"Tên khách hàng": "name", "Mã số thuế": "tax_code", "Email": "email"}
    assert draft["unmapped_columns"] == ["Ghi chú"]

    result = pipeline.commit(db, target, draft["draft_id"])
    assert (result["created"], result["skipped"]) == (2, 2)
    assert count(db) == 2
    with pytest.raises(ValueError, match="already committed"):
        pipeline.commit(db, target, draft["draft_id"])


def test_reimporting_the_same_file_creates_nothing_new(home, db):
    put(home, "khach.csv", CSV)
    target = LocalConnector(db, home)
    mapping = {"Tên khách hàng": "name", "Mã số thuế": "tax_code"}
    first = pipeline.draft_from_file(db, home, target, "khach.csv", "customer", mapping=mapping)
    pipeline.commit(db, target, first["draft_id"])
    again = pipeline.draft_from_file(db, home, target, "khach.csv", "customer", mapping=mapping)
    assert again["ready"] == 0
    assert pipeline.commit(db, target, again["draft_id"])["created"] == 0
    assert count(db) == 2


def test_a_record_that_lands_after_the_draft_is_still_not_duplicated(home, db):
    put(home, "a.csv", "name,tax_code\nAcme,0101\n")
    target = LocalConnector(db, home)
    one = pipeline.draft_from_file(db, home, target, "a.csv", "customer")
    two = pipeline.draft_from_file(db, home, target, "a.csv", "customer")
    pipeline.commit(db, target, one["draft_id"])
    assert pipeline.commit(db, target, two["draft_id"])["created"] == 0
    assert count(db) == 1


# ── documents: a vision model reads, the same pipeline decides ─────────

class Recording(ScriptedClient):
    def __init__(self, script):
        super().__init__(script)
        self.calls: list[dict] = []

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return super()._create(**kwargs)


INVOICE_JSON = json.dumps({"number": "0000123", "date": "15/10/2026", "seller_name": "Cty Sao Mai",
                           "seller_tax_code": "0312345678", "total": "1.250.000",
                           "vat": "92.593", "currency": "VND"})


def test_invoice_photo_becomes_one_draft_record(home, db):
    put(home, "hoadon.jpg", b"\xff\xd8\xff fake jpeg")
    client = Recording([response([text_block("Here you go:\n" + INVOICE_JSON)])])
    target = LocalConnector(db, home)
    draft = pipeline.draft_from_file(db, home, target, "hoadon.jpg", "invoice",
                                     client=client, model="vision-model")
    content = client.calls[0]["messages"][0]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/jpeg"
    assert "seller_tax_code" in content[1]["text"]
    assert draft["ready"] == 1
    assert draft["preview"][0]["total"] == 1250000 and draft["preview"][0]["date"] == "2026-10-15"
    pipeline.commit(db, target, draft["draft_id"])
    row = json.loads(db.execute("SELECT key, data FROM ext_records").fetchone()["data"])
    assert row["number"] == "0000123"


def test_the_same_invoice_photographed_twice_is_one_record(home, db):
    put(home, "a.jpg", b"\xff\xd8 one")
    put(home, "b.png", b"\x89PNG two")
    client = ScriptedClient([response([text_block(INVOICE_JSON)]), response([text_block(INVOICE_JSON)])])
    target = LocalConnector(db, home)
    first = pipeline.draft_from_file(db, home, target, "a.jpg", "invoice", client=client, model="m")
    pipeline.commit(db, target, first["draft_id"])
    second = pipeline.draft_from_file(db, home, target, "b.png", "invoice", client=client, model="m")
    assert second["duplicates"] == 1 and second["ready"] == 0


def test_unreadable_model_answer_is_an_error_not_a_record(home, db):
    put(home, "a.jpg", b"\xff\xd8")
    client = ScriptedClient([response([text_block("I cannot read this image.")])])
    with pytest.raises(ValueError, match="no JSON"):
        pipeline.draft_from_file(db, home, LocalConnector(db, home), "a.jpg", "invoice",
                                 client=client, model="m")
    assert db.execute("SELECT COUNT(*) FROM ext_drafts").fetchone()[0] == 0


def test_openai_wire_carries_images_and_pdfs():
    adapter = object.__new__(OpenAICompatClient)
    kwargs = adapter._to_openai(model="m", max_tokens=10, messages=[{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}},
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "UERG"}},
        {"type": "text", "text": "read it"},
    ]}])
    parts = kwargs["messages"][0]["content"]
    assert parts[0] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}}
    assert parts[1]["type"] == "file" and parts[1]["file"]["file_data"].endswith("UERG")
    assert parts[2] == {"type": "text", "text": "read it"}


# ── the loop: off by default, gated by role, draft → confirm → commit ──

def test_records_tools_are_opt_in_and_permissioned(home):
    names = {t["name"] for t in make_tini(home, client=ScriptedClient([])).tools.schemas()}
    assert "draft_records" not in names
    assert permission_for_tool("draft_records") == "records.write"
    assert permission_for_tool("commit_records") == "records.write"
    assert permission_for_tool("find_records") == "records.read"
    app = make_tini(home, client=ScriptedClient([]), records=True)
    app.tools.permissions = {"chat.use", "records.read"}
    names = {t["name"] for t in app.tools.schemas()}
    assert "find_records" in names and "commit_records" not in names


def test_agent_drafts_then_commits_after_the_user_confirms(home):
    put(home, "khach.csv", "name,tax_code\nAcme,0101\nGlobex,0202\n")
    gate = response([text_block('{"retrieve": false, "query": "", "reason": "n"}')])
    turn1 = [gate,
             response([tool_block("draft_records", {"file": "khach.csv", "object": "customer"})],
                      "tool_use"),
             response([text_block("2 customers ready. Create them?")])]
    app = make_tini(home, client=ScriptedClient(turn1), records=True)
    app.respond('Create records from the file "khach.csv"')
    draft_id = app.conn.execute("SELECT id FROM ext_drafts").fetchone()["id"]
    assert count(app.conn) == 0

    app.client._script.extend([gate,
                               response([tool_block("commit_records", {"draft_id": draft_id})],
                                        "tool_use"),
                               response([text_block("Created 2 customers.")])])
    assert app.respond("yes").reply == "Created 2 customers."
    assert count(app.conn) == 2


# ── Excel: same pipeline, typed cells ──────────────────────────────────

def test_xlsx_rows_become_records_with_typed_cells(home, db):
    openpyxl = pytest.importorskip("openpyxl")
    from datetime import datetime

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append([])                                   # a blank first row is skipped
    sheet.append(["Số HĐ", "Ngày", "Người bán", "MST người bán", "Tổng tiền"])
    sheet.append(["0001", datetime(2026, 10, 15), "Cty Sao Mai", "0312345678", 1250000])
    sheet.append(["0002", "16/10/2026", "Cty Sao Mai", "0312345678", "2.500.000"])
    sheet.append(["0001", datetime(2026, 10, 15), "Cty Sao Mai", "0312345678", 1250000])
    inbox = pipeline.inbox(home)
    book.save(inbox / "hoadon.xlsx")

    target = LocalConnector(db, home)
    draft = pipeline.draft_from_file(db, home, target, "hoadon.xlsx", "invoice", mapping={
        "Số HĐ": "number", "Ngày": "date", "Người bán": "seller_name",
        "MST người bán": "seller_tax_code", "Tổng tiền": "total"})
    assert (draft["rows"], draft["ready"], draft["duplicates"]) == (3, 2, 1)
    assert draft["preview"][0]["date"] == "2026-10-15" and draft["preview"][0]["total"] == 1250000
    assert draft["preview"][1]["total"] == 2500000
    assert pipeline.commit(db, target, draft["draft_id"])["created"] == 2


def test_xlsx_without_the_extra_says_how_to_get_it(home, db, monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_openpyxl(name, *args, **kwargs):
        if name == "openpyxl":
            raise ImportError("no openpyxl")
        return real_import(name, *args, **kwargs)

    put(home, "a.xlsx", b"PK not really a workbook")
    monkeypatch.setattr(builtins, "__import__", no_openpyxl)
    with pytest.raises(ValueError, match=r"tini-agent\[records\]"):
        pipeline.draft_from_file(db, home, LocalConnector(db, home), "a.xlsx", "customer")
