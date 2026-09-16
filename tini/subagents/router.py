"""Fast, rules-first routing from user intent to a registered specialist."""

from __future__ import annotations

import re
from dataclasses import dataclass

from tini.subagents.specialists import SpecialistRegistry


@dataclass(frozen=True)
class RoutingDecision:
    specialist: str
    confidence: float
    reason: str


_RULES: tuple[tuple[str, tuple[str, ...], str, float], ...] = (
    (
        "researcher",
        ("news", "tin tức", "mới nhất", "hôm nay", "latest", "today", "current", "recent", "update"),
        "current-information request",
        0.96,
    ),
    (
        "coder",
        ("code", "coding", "bug", "fix", "debug", "repository", "repo", "test", "lỗi", "sửa code"),
        "software-engineering request",
        0.95,
    ),
    (
        "analyst",
        ("compare", "comparison", "so sánh", "phân tích", "analyze", "tradeoff", "pros and cons", "đánh giá"),
        "comparison or analysis request",
        0.93,
    ),
    (
        "reviewer",
        ("review", "audit", "kiểm tra", "phản biện", "risk", "rủi ro", "critique"),
        "critique or review request",
        0.92,
    ),
)


def route_specialist(message: str, registry: SpecialistRegistry) -> RoutingDecision | None:
    """Return a registered specialist only for one clear, high-confidence intent."""
    normalized = re.sub(r"\s+", " ", message.casefold()).strip()
    if not normalized:
        return None
    matches = [
        (specialist, reason, confidence)
        for specialist, keywords, reason, confidence in _RULES
        if any(keyword in normalized for keyword in keywords)
    ]
    if len(matches) != 1:
        return None
    specialist, reason, confidence = matches[0]
    if specialist not in registry.names():
        return None
    return RoutingDecision(specialist, confidence, reason)
