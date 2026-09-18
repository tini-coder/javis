"""Generic event-driven alerting utilities.

This module is intentionally small and framework-free: it defines a reusable
canonical event schema and a routing table used by multiple sources (Gmail,
CRM, calendar, social, etc.). Each source adapter emits a normalized event,
then the dispatcher decides which sinks should react.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

_ALERT_STORE: list[dict[str, Any]] = []
_ALERT_LISTENERS: list[Any] = []


def register_alert_listener(listener: Any):
    """Register a callback for new alert events. Returns an unregister function."""
    _ALERT_LISTENERS.append(listener)

    def unregister():
        if listener in _ALERT_LISTENERS:
            _ALERT_LISTENERS.remove(listener)

    return unregister


def _notify_alert_listeners(event: dict[str, Any]) -> None:
    for listener in list(_ALERT_LISTENERS):
        try:
            listener(event)
        except Exception:
            pass


def verify_webhook_auth(headers: dict[str, str] | None = None) -> bool:
    """Verify a webhook request using an API key instead of the browser session.

    Accepts either an Authorization: Bearer <token> header or X-API-Key.
    The token is read from TINI_WEBHOOK_API_KEY; if the env var is not set,
    webhook requests are rejected until a secret is configured.
    """
    expected = (os.environ.get("TINI_WEBHOOK_API_KEY") or "").strip()
    if not expected:
        return False

    incoming = headers or {}
    auth = incoming.get("Authorization") or incoming.get("authorization") or ""
    api_key = incoming.get("X-API-Key") or incoming.get("x-api-key") or ""

    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1].strip() == expected
    if auth.startswith("bearer "):
        return auth.split(" ", 1)[1].strip() == expected
    return api_key == expected


@dataclass
class AlertEvent:
    source: str
    event_type: str
    priority: str = "normal"
    payload: dict[str, Any] | None = None
    occurred_at: str | None = None
    entity_id: str | None = None


def normalize_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Canonicalize an inbound source event into a shared schema."""
    source = (raw.get("source") or "unknown").strip().lower()
    event_type = (raw.get("type") or raw.get("event_type") or "generic.event").strip().lower()
    priority = (raw.get("priority") or "normal").strip().lower()
    payload = dict(raw.get("payload") or raw.get("metadata") or {})

    if raw.get("message") and "message" not in payload:
        payload["message"] = raw["message"]
    if raw.get("message") and "subject" not in payload:
        payload["subject"] = raw["message"]
    if raw.get("subject") and "subject" not in payload:
        payload["subject"] = raw["subject"]
    if raw.get("from") and "from" not in payload:
        payload["from"] = raw["from"]

    if not payload and raw.get("message"):
        payload["subject"] = raw["message"]

    return {
        "source": source,
        "event_type": event_type,
        "priority": priority,
        "payload": payload,
        "occurred_at": raw.get("occurred_at") or raw.get("timestamp") or raw.get("time") or "",
        "entity_id": raw.get("entity_id") or raw.get("id") or None,
    }


def route_event(event: AlertEvent | dict[str, Any]) -> dict[str, bool | str]:
    """Decide where the event should be sent.

    The actual UI sinks may vary by product, but the central point is this:
    one event type can fan out to chat, dashboard, or queue without custom code
    at the UI layer.
    """
    if isinstance(event, dict):
        event = AlertEvent(
            source=event.get("source", "unknown"),
            event_type=event.get("event_type") or event.get("type") or "generic.event",
            priority=event.get("priority", "normal"),
            payload=event.get("payload") or {},
            occurred_at=event.get("occurred_at"),
            entity_id=event.get("entity_id"),
        )

    event_type = event.event_type.lower()
    priority = (event.priority or "normal").lower()

    chat = event_type.startswith("email.") and priority in {"high", "urgent", "critical"}
    dashboard = event_type.startswith("lead.") or event_type.startswith("crm.") or event_type.startswith("deal.")
    banner = priority in {"high", "urgent", "critical"} or event_type.startswith("email.")
    queue = True

    return {
        "chat": chat,
        "dashboard": dashboard,
        "banner": banner,
        "queue": queue,
        "severity": priority,
    }


def list_alerts() -> list[dict[str, Any]]:
    """Return the in-memory alert queue for live dashboard rendering."""
    return [dict(item) for item in _ALERT_STORE]


def handle_webhook_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Process an inbound webhook event from a source like Gmail.

    The webhook payload is intentionally source-agnostic: some adapters send a
    bare event, others wrap payloads under `payload` or `metadata`. The
    canonicalization step normalizes them before routing to chat, dashboard,
    banner, or queue sinks.
    """
    normalized = normalize_event(raw)
    route = route_event(normalized)
    summary = normalized["payload"].get("subject") or normalized["payload"].get("message") or normalized["event_type"]
    event = {
        "source": normalized["source"],
        "event_type": normalized["event_type"],
        "priority": normalized["priority"],
        "payload": normalized["payload"],
        "occurred_at": normalized["occurred_at"],
        "entity_id": normalized["entity_id"],
        "summary": summary,
        "route": route,
    }
    _ALERT_STORE.insert(0, event)
    _notify_alert_listeners(event)
    return {
        "accepted": True,
        "event": event,
        "route": route,
        "summary": summary,
    }


def demo_alerts() -> list[dict[str, Any]]:
    """Seed a few generic alerts to exercise the event-driven contract.

    Gmail is only one example; the same route table can support lead, CRM,
    calendar, and other sources without changing the consumer layer.
    """
    candidates = [
        {
            "source": "gmail",
            "type": "email.urgent",
            "priority": "high",
            "message": "Urgent: payment issue for Q3 invoice",
            "from": "billing@northstar.co",
            "occurred_at": "2026-09-18T09:41:00Z",
        },
        {
            "source": "crm",
            "type": "lead.new",
            "priority": "normal",
            "message": "New lead from demo account",
            "entity_id": "lead-42",
            "occurred_at": "2026-09-18T10:05:00Z",
        },
        {
            "source": "calendar",
            "type": "calendar.reminder",
            "priority": "high",
            "message": "Client call starts in 15 minutes",
            "occurred_at": "2026-09-18T11:00:00Z",
        },
    ]

    alerts: list[dict[str, Any]] = []
    for index, raw in enumerate(candidates, 1):
        normalized = normalize_event(raw)
        route = route_event(normalized)
        if not any(route.get(key) for key in ("chat", "dashboard", "banner", "queue")):
            continue
        subject = normalized["payload"].get("subject") or normalized["payload"].get("message") or raw.get("message") or normalized["event_type"]
        summary = subject
        alerts.append({
            "id": f"alert-{index}",
            "source": normalized["source"],
            "event_type": normalized["event_type"],
            "priority": normalized["priority"],
            "summary": summary,
            "payload": normalized["payload"],
            "occurred_at": normalized["occurred_at"],
            "route": route,
        })
    return alerts
