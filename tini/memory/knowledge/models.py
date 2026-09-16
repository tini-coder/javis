from __future__ import annotations

from enum import StrEnum
from typing import Any


class SourceStatus(StrEnum):
    PENDING = "PENDING"
    READY = "READY"
    FAILED = "FAILED"
    DISABLED = "DISABLED"
    REMOVED = "REMOVED"


class SourceValidationError(ValueError):
    """Raised when a source cannot be saved as a valid knowledge source."""


_TRANSITIONS = {
    SourceStatus.PENDING: {SourceStatus.READY, SourceStatus.FAILED, SourceStatus.REMOVED},
    SourceStatus.READY: {SourceStatus.DISABLED, SourceStatus.PENDING, SourceStatus.REMOVED},
    SourceStatus.FAILED: {SourceStatus.PENDING, SourceStatus.REMOVED},
    SourceStatus.DISABLED: {SourceStatus.READY, SourceStatus.REMOVED},
    SourceStatus.REMOVED: set(),
}


def can_transition(current: SourceStatus | str, target: SourceStatus | str) -> bool:
    current_status = SourceStatus(current)
    target_status = SourceStatus(target)
    return target_status in _TRANSITIONS[current_status]


def validate_source_input(payload: dict[str, Any]) -> dict[str, str]:
    title = str(payload.get("title") or "").strip()
    source_type = str(payload.get("source_type") or "text").strip().lower()
    content = str(payload.get("content") or "").strip()
    if not title:
        raise SourceValidationError("title is required")
    if source_type not in {"text", "markdown", "document"}:
        raise SourceValidationError("unsupported source type")
    if not content:
        raise SourceValidationError("content is required")
    return {
        "title": title,
        "source_type": source_type,
        "content": content,
        "origin": str(payload.get("origin") or "").strip(),
    }
