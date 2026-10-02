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
        # Time words alone ("today", "hôm nay", "update") are NOT here: "what's on
        # my calendar today" is a personal question the leader answers with a
        # tool in seconds; routing it to research cost 70s and a wrong answer.
        ("news", "tin tức", "tin mới", "mới nhất", "latest", "breaking"),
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
        # "kiểm tra" is everyday "check" ("kiểm tra lịch"), not a review request.
        ("review", "audit", "phản biện", "risk", "rủi ro", "critique"),
        "critique or review request",
        0.92,
    ),
)


def _has_word(text: str, keyword: str) -> bool:
    """Whole-word match, so "test" doesn't fire on "latest" or "repo" on "report"."""
    return re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", text) is not None


def route_specialist(message: str, registry: SpecialistRegistry) -> RoutingDecision | None:
    """Return a registered specialist only for one clear, high-confidence intent."""
    normalized = re.sub(r"\s+", " ", message.casefold()).strip()
    if not normalized:
        return None
    matches = [
        (specialist, reason, confidence)
        for specialist, keywords, reason, confidence in _RULES
        if any(_has_word(normalized, keyword) for keyword in keywords)
    ]
    if len(matches) != 1:
        return None
    specialist, reason, confidence = matches[0]
    if specialist not in registry.names():
        return None
    return RoutingDecision(specialist, confidence, reason)
