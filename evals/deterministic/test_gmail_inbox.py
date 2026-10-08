"""Deterministic coverage for the CRM Gmail Inbox contract."""

from __future__ import annotations

import inspect
import sqlite3

from tini.config import Settings
from tini.ops import dashboard, gmail
from tini.runtime.session import DEFAULT_SOUL
from tini.tools import build_registry


def test_gmail_status_is_disconnected_without_cached_token(tmp_path):
    assert gmail.get_status(tmp_path) == {"connected": False, "email": None}


def test_gmail_disconnect_is_idempotent(tmp_path):
    token = tmp_path / "gmail-token.json"
    token.write_text('{"token":"test"}', encoding="utf-8")

    gmail.disconnect(tmp_path)
    gmail.disconnect(tmp_path)

    assert not token.exists()


def test_gmail_message_listing_preserves_ids_and_cursor(monkeypatch, tmp_path):
    captured = {}

    class Request:
        def __init__(self, value):
            self.value = value

        def execute(self):
            return self.value

    class Messages:
        def list(self, **kwargs):
            captured["list"] = kwargs
            return Request({"messages": [{"id": "real-message-id"}], "nextPageToken": "next-cursor"})

        def get(self, **kwargs):
            captured.setdefault("get", []).append(kwargs)
            return Request({
                "id": kwargs["id"],
                "threadId": "real-thread-id",
                "snippet": "Preview",
                "labelIds": ["INBOX"],
                "payload": {"headers": [
                    {"name": "From", "value": "sender@example.com"},
                    {"name": "Subject", "value": "Subject"},
                ]},
            })

    class Users:
        def messages(self):
            return Messages()

    class Service:
        def users(self):
            return Users()

    monkeypatch.setattr(gmail, "_service", lambda home: Service())

    result = gmail.list_messages(
        tmp_path,
        q="Vinhomes",
        label_ids=["INBOX"],
        page_token="previous-cursor",
    )

    assert captured["list"] == {
        "userId": "me",
        "maxResults": 50,
        "q": "Vinhomes",
        "labelIds": ["INBOX"],
        "pageToken": "previous-cursor",
    }
    assert result["messages"][0]["id"] == "real-message-id"
    assert result["nextPageToken"] == "next-cursor"


def test_gmail_api_disabled_error_is_explained(monkeypatch, tmp_path):
    from googleapiclient.errors import HttpError

    class FakeResp:
        status = 403
        reason = "Forbidden"

    def broken_service(home):
        raise HttpError(
            resp=FakeResp(),
            content=(
                b'{"error":{"message": "Gmail API has not been used in project 423139861207 before or it is disabled. " '
                b'"Enable it by visiting https://console.developers.google.com/apis/api/gmail.googleapis.com/overview"}}'
            ),
            uri="https://gmail.googleapis.com/gmail/v1/users/me/labels",
        )

    monkeypatch.setattr(gmail, "_service", broken_service)

    try:
        gmail.list_labels(tmp_path)
        raise AssertionError("Expected Gmail API disabled error to be raised")
    except RuntimeError as exc:
        text = str(exc)
        assert "Google Cloud Console" in text
        assert "Gmail API" in text
        assert "enabled" in text.lower()


def test_gmail_prompt_tells_agent_to_use_the_tool_for_today_summary():
    assert "read_gmail_today" in DEFAULT_SOUL
    assert "email today" in DEFAULT_SOUL.lower()


def test_gmail_daily_summary_tool_is_registered(tmp_path):
    settings = Settings(home=tmp_path)
    registry = build_registry(sqlite3.connect(":memory:"), settings)

    assert "read_gmail_today" in registry._tools


def test_gmail_daily_summary_tool_summarizes_today_inbox(monkeypatch, tmp_path):
    import tini.tools.gmail as gmail_tool

    monkeypatch.setattr(gmail_tool, "get_status", lambda home: {"connected": True, "email": "me@example.com"})
    monkeypatch.setattr(
        gmail_tool,
        "list_messages",
        lambda home, q="", label_ids=None, page_token=None, max_results=20: {
            "messages": [
                {"id": "1", "from": "alice@example.com", "subject": "Launch plan", "date": "Tue, 1 Oct 2024 09:00:00 +0000", "snippet": "Here is the launch plan."},
                {"id": "2", "from": "bob@example.com", "subject": "Design review", "date": "Tue, 1 Oct 2024 12:30:00 +0000", "snippet": "Please review the mockups."},
            ],
            "nextPageToken": None,
            "resultSizeEstimate": 2,
        },
    )

    result = gmail_tool.read_gmail_today(home=tmp_path, days=1, limit=10)

    assert "2 new emails" in result
    assert "Launch plan" in result
    assert "Design review" in result


def test_crm_routes_and_overview_navigation_are_exposed():
    dashboard_source = inspect.getsource(dashboard)
    index_source = dashboard.STATIC.joinpath("index.html").read_text(encoding="utf-8")
    main_source = dashboard.STATIC.joinpath("js/main.js").read_text(encoding="utf-8")
    views_source = dashboard.STATIC.joinpath("js/views.js").read_text(encoding="utf-8")

    assert 'self.path == "/api/crm/gmail/connect"' in dashboard_source
    assert 'self.path == "/api/crm/gmail/disconnect"' in dashboard_source
    assert 'href="#crm/overview"' in index_source
    assert '"crm/overview":"CRM — Overview"' in main_source
    assert 'activeSub === "overview"' in views_source
    assert 'setTimeout(loadCrmLeadsData, 50);' in views_source
    assert 'renderCrmOverviewHTML' in views_source
    # sidebar badges come from the /api/data payload (no per-page request), for every CRM link
    assert 'D.crm_counts' in main_source and 'n-contacts' in main_source and 'n-leads' in main_source
    assert 'href="#crm/gmail"' not in index_source
    assert '"crm/gmail":"CRM — Gmail Inbox"' not in main_source
