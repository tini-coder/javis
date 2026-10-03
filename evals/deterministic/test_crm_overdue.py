"""DETERMINISTIC EVAL — "Overdue Actions" = late Linear tasks + unanswered email.

It used to be three hard-coded people (Rob M., Kartick S., Demo pipeline seed).
"""

from datetime import UTC, date, datetime

from tini.ops.overdue import overdue_linear, unanswered_threads

TODAY = date(2026, 10, 3)
NOW = datetime(2026, 10, 3, 9, 0, tzinfo=UTC)


def test_only_open_linear_issues_past_their_due_date():
    issues = [
        {"id": "KAN-1", "title": "Send proposal", "dueDate": "2026-09-28", "statusType": "started", "status": "In Progress", "url": "u1"},
        {"id": "KAN-2", "title": "Done already", "dueDate": "2026-09-20", "statusType": "completed"},
        {"id": "KAN-3", "title": "Due today", "dueDate": "2026-10-03", "statusType": "unstarted"},
        {"id": "KAN-4", "title": "No due date", "dueDate": None, "statusType": "backlog"},
        {"id": "KAN-5", "title": "Very late", "dueDate": "2026-09-01", "statusType": "unstarted", "url": "u5"},
    ]
    items = overdue_linear(issues, TODAY)
    assert [i["who"] for i in items] == ["KAN-5", "KAN-1"], "most overdue first"
    assert items[1]["days"] == 5


def _thread(tid, *msgs):
    return {"id": tid, "messages": [{"from": f, "subject": s, "date": d} for f, s, d in msgs]}


def test_threads_waiting_on_my_reply():
    threads = [
        _thread("a", ("Lan <lan@client.vn>", "Báo giá CRM", "Mon, 28 Sep 2026 08:00:00 +0000")),
        _thread("b", ("Lan <lan@client.vn>", "Đã trả lời", "Mon, 28 Sep 2026 08:00:00 +0000"),
                     ("Me <me@tini.vn>", "Re: Đã trả lời", "Tue, 29 Sep 2026 08:00:00 +0000")),
        _thread("c", ("GitHub <noreply@github.com>", "Build failed", "Mon, 28 Sep 2026 08:00:00 +0000")),
        _thread("d", ("An <an@x.vn>", "Mới gửi", "Fri, 02 Oct 2026 20:00:00 +0000")),
    ]
    items = unanswered_threads(threads, "me@tini.vn", NOW)
    assert [i["title"] for i in items] == ["Báo giá CRM"]
    assert items[0]["who"] == "Lan" and items[0]["days"] == 5
    assert items[0]["url"].endswith("#inbox/a")
