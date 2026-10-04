"""DETERMINISTIC EVAL — shared TypeSafe HTTP client contract."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError

import pytest

from tini import jev

QUESTIONS = {
    "route": {
        "type": "choice",
        "instructions": "Choose the route.",
        "criteria": {"quick": "Simple conversation", "full": "Needs work"},
    }
}


class Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def read(self):
        return self.payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class RawResponse(Response):
    def __init__(self, payload):
        self.payload = payload


def test_evaluate_sends_authenticated_typed_request_and_normalizes_response(monkeypatch):
    captured = {}
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-secret")

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return Response({
            "model": "jev-1",
            "answers": {"route": {"type": "choice", "choice": "quick", "confidence": .91}},
            "usage": {"input_tokens": 18, "output_tokens": 2},
        })

    monkeypatch.setattr(jev, "urlopen", fake_urlopen)

    result = jev.evaluate_system_one("Hi there", QUESTIONS)

    request = captured["request"]
    assert request.full_url == jev.JEV_URL
    assert request.get_header("Authorization") == "Bearer test-secret"
    assert json.loads(request.data) == {
        "state": "Hi there", "model": "jev-latest", "questions": QUESTIONS,
    }
    assert captured["timeout"] > 0
    assert result["answers"]["route"] == {
        "type": "choice", "value": "quick", "confidence": .91, "probabilities": None,
    }
    assert result["model"] == "jev-1"
    assert result["tokens_in"] == 18
    assert result["tokens_out"] == 2
    assert result["latency_ms"] >= 0


def test_evaluate_requires_api_key(monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)

    with pytest.raises(jev.JEVError, match="not configured"):
        jev.evaluate_system_one("Hi there", QUESTIONS)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (HTTPError(jev.JEV_URL, 401, "unauthorized", {}, None), "HTTP 401"),
        (URLError("offline"), "unavailable"),
        (TimeoutError(), "timed out"),
    ],
)
def test_evaluate_surfaces_safe_network_errors(monkeypatch, error, expected):
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-secret")

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(jev, "urlopen", fail)

    with pytest.raises(jev.JEVError, match=expected) as exc_info:
        jev.evaluate_system_one("Hi there", QUESTIONS)

    assert "test-secret" not in str(exc_info.value)


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        json.dumps({"answers": {}}).encode(),
        json.dumps({"answers": {"route": {"type": "choice", "choice": "unknown"}}}).encode(),
    ],
)
def test_evaluate_rejects_invalid_responses(monkeypatch, payload):
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-secret")
    monkeypatch.setattr(jev, "urlopen", lambda *args, **kwargs: RawResponse(payload))

    with pytest.raises(jev.JEVError):
        jev.evaluate_system_one("Hi there", QUESTIONS)
