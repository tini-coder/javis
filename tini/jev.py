"""Small, shared HTTP client for TypeSafe System One."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

JEV_URL = "https://api.typesafe.ai/v1/systemone"
REQUEST_TIMEOUT_SECONDS = 20


class JEVError(RuntimeError):
    """A safe, user-facing TypeSafe configuration, transport, or schema error."""


def _answer_value(answer: Mapping, question_type: str):
    field = {"choice": "choice", "score": "score", "noul": "noul"}.get(question_type)
    if field is None or answer.get("type") != question_type:
        raise JEVError("JEV response has an unsupported answer type")
    value = answer.get(field)
    if question_type == "choice":
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise JEVError("JEV response has an invalid numeric answer")
    if question_type == "noul" and not 0 <= value <= 1:
        raise JEVError("JEV response has an invalid Noul probability")
    return value


def evaluate_system_one(state: str, questions: dict) -> dict:
    """Evaluate typed questions and return normalized answers plus timing/usage."""
    if not isinstance(state, str) or not state.strip():
        raise JEVError("JEV state must be a non-empty string")
    if not isinstance(questions, dict) or not questions:
        raise JEVError("JEV questions must be a non-empty object")
    key = os.getenv("TYPESAFE_API_KEY", "").strip()
    if not key:
        raise JEVError("TYPESAFE_API_KEY is not configured")

    body = json.dumps(
        {"state": state, "model": "jev-latest", "questions": questions}
    ).encode()
    request = Request(
        JEV_URL,
        data=body,
        # TypeSafe rejects a bare key with 403; it wants the Bearer scheme.
        headers={"Authorization": key if key.startswith("Bearer ") else f"Bearer {key}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read())
    except HTTPError as exc:
        raise JEVError(f"JEV API HTTP {exc.code}") from None
    except TimeoutError:
        raise JEVError("JEV API timed out") from None
    except URLError:
        raise JEVError("JEV API unavailable") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JEVError(f"JEV response error: {type(exc).__name__}") from None

    if not isinstance(payload, dict) or not isinstance(payload.get("answers"), dict):
        raise JEVError("JEV response is missing answers")
    raw_answers = payload["answers"]
    answers = {}
    for name, question in questions.items():
        if not isinstance(question, dict):
            raise JEVError(f"JEV question '{name}' is invalid")
        answer = raw_answers.get(name)
        question_type = question.get("type")
        if not isinstance(answer, dict):
            raise JEVError(f"JEV response is missing answer '{name}'")
        value = _answer_value(answer, question_type)
        if question_type == "choice" and value not in question.get("criteria", {}):
            raise JEVError(f"JEV response has an invalid choice for '{name}'")
        answers[name] = {
            "type": question_type,
            "value": value,
            "confidence": answer.get("confidence"),
            "probabilities": answer.get("probabilities"),
        }

    usage = payload.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    model = payload.get("model")
    return {
        "answers": answers,
        "model": model if isinstance(model, str) else "jev-latest",
        "tokens_in": usage.get("input_tokens"),
        "tokens_out": usage.get("output_tokens"),
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }
