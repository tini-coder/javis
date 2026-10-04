from __future__ import annotations

from tini.ops.alerts import AlertEvent, handle_webhook_event, register_alert_listener, route_event, normalize_event, verify_webhook_auth


def test_verify_webhook_auth_accepts_api_key(monkeypatch):
    monkeypatch.setenv("TINI_WEBHOOK_API_KEY", "demo-secret")

    assert verify_webhook_auth({"Authorization": "Bearer demo-secret"}) is True
    assert verify_webhook_auth({"X-API-Key": "demo-secret"}) is True
    assert verify_webhook_auth({}) is False


def test_handle_webhook_event_routes_email_alert():
    result = handle_webhook_event({
        "source": "gmail",
        "type": "email.urgent",
        "priority": "high",
        "payload": {
            "from": "billing@northstar.co",
            "subject": "URGENT: payment issue",
        },
    })

    assert result["accepted"] is True
    assert result["route"]["chat"] is True
    assert result["route"]["banner"] is True
    assert result["event"]["event_type"] == "email.urgent"


def test_normalize_event_builds_canonical_schema():
    event = normalize_event({
        "source": "gmail",
        "type": "email.urgent",
        "priority": "high",
        "message": "Payment issue",
        "metadata": {"from": "acct@demo.com"},
    })

    assert event["source"] == "gmail"
    assert event["event_type"] == "email.urgent"
    assert event["priority"] == "high"
    assert event["payload"]["subject"] == "Payment issue"
    assert event["payload"]["from"] == "acct@demo.com"


def test_route_event_includes_chat_and_dashboard_targets():
    event = AlertEvent(
        source="gmail",
        event_type="email.urgent",
        priority="high",
        payload={"from": "acct@demo.com", "subject": "Urgent: payment issue"},
        occurred_at="2026-09-18T12:00:00Z",
    )

    route = route_event(event)

    assert route["chat"] is True
    assert route["banner"] is True
    assert route["queue"] is True
    assert route["severity"] == "high"


def test_handle_webhook_event_notifies_live_listeners():
    seen = []

    def listener(event):
        seen.append(event["summary"])

    unregister = register_alert_listener(listener)
    try:
        result = handle_webhook_event({
            "source": "gmail",
            "type": "email.urgent",
            "priority": "high",
            "payload": {"from": "acct@demo.com", "subject": "Urgent: payment issue"},
        })
        assert result["accepted"] is True
        assert "Urgent: payment issue" in seen
    finally:
        unregister()


def test_route_event_accepts_non_email_source():
    event = AlertEvent(
        source="crm",
        event_type="lead.new",
        priority="normal",
        payload={"lead_id": "L-42", "company": "Demo Co"},
        occurred_at="2026-09-18T12:00:00Z",
    )

    route = route_event(event)

    assert route["dashboard"] is True
    assert route["chat"] is False
    assert route["severity"] == "normal"
