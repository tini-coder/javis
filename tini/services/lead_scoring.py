"""AI Intent Extractor and Lead Scoring Pipeline."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Tuple


@dataclass
class ScoredLeadResult:
    phone_number: str
    email: str
    intent_score: int
    intent_level: str  # 'HIGH' | 'MEDIUM' | 'LOW'


# Regex patterns for Vietnamese phone numbers and email addresses
PHONE_REGEX = re.compile(r"(?:\+84|0)(?:3|5|7|8|9)\d{8}\b")
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

# High intent buying keywords
HIGH_INTENT_KEYWORDS = [
    "cần mua", "cần tìm", "cho xin giá", "báo giá", "tư vấn", "sđt",
    "inbox", "ib", "liên hệ", "thuê", "mua nhà", "báo cáo thuế", "contact",
    "đặt hàng", "ship cod", "giá bao nhiêu", "cần thuê"
]

MEDIUM_INTENT_KEYWORDS = [
    "hỏi", "review", "dùng tốt không", " feedback", "xin kinh nghiệm", "đánh giá"
]


def extract_contact_info(text: str) -> Tuple[str, str]:
    """Extract phone number and email address from text content using regex."""
    phone_match = PHONE_REGEX.search(text)
    email_match = EMAIL_REGEX.search(text)

    phone = phone_match.group(0) if phone_match else ""
    email = email_match.group(0) if email_match else ""
    return phone, email


def score_lead_intent(text: str) -> ScoredLeadResult:
    """Analyze buying intent level and calculate an intent score (0 to 100)."""
    phone, email = extract_contact_info(text)
    lower_text = text.lower()

    score = 40  # base score

    # Contact info bonus
    if phone:
        score += 30
    if email:
        score += 20

    # Keyword match bonus
    for kw in HIGH_INTENT_KEYWORDS:
        if kw in lower_text:
            score += 20
            break

    for kw in MEDIUM_INTENT_KEYWORDS:
        if kw in lower_text:
            score += 10
            break

    score = min(100, max(0, score))

    if score >= 75:
        level = "HIGH"
    elif score >= 50:
        level = "MEDIUM"
    else:
        level = "LOW"

    return ScoredLeadResult(
        phone_number=phone,
        email=email,
        intent_score=score,
        intent_level=level,
    )
