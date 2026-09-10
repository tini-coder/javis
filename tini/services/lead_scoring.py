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
    ai_reason: str = ""


# Enhanced Regex patterns for Vietnamese phone numbers and email addresses
PHONE_REGEX = re.compile(r"(?:\+84|0)[35789](?:[\s.-]?\d){8}\b")
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

# High intent buying keywords for software and general business
HIGH_INTENT_KEYWORDS = [
    "cần mua", "cần tìm", "cho xin giá", "báo giá", "tư vấn", "sđt",
    "inbox", "ib", "liên hệ", "thuê", "phần mềm", "crm", "chatbot",
    "tự động hoá", "lead scanner", "website", "dev", "automation", "erp",
    "đặt hàng", "ship cod", "giá bao nhiêu", "cần thuê"
]

SOFTWARE_SPECIFIC_KEYWORDS = [
    "phần mềm", "software", "crm", "lead scanner", "chatbot", "tự động",
    "automation", "website", "dev", "python", "fastapi", "react", "erp"
]

MEDIUM_INTENT_KEYWORDS = [
    "hỏi", "review", "dùng tốt không", "feedback", "xin kinh nghiệm", "đánh giá"
]


def extract_contact_info(text: str) -> Tuple[str, str]:
    """Extract phone number and email address from text content using regex."""
    phone_match = PHONE_REGEX.search(text)
    email_match = EMAIL_REGEX.search(text)

    phone = phone_match.group(0).strip() if phone_match else ""
    email = email_match.group(0).strip() if email_match else ""
    return phone, email


def score_lead_intent(text: str) -> ScoredLeadResult:
    """Analyze buying intent level and calculate an intent score (0 to 100)."""
    phone, email = extract_contact_info(text)
    lower_text = text.lower()

    score = 40  # base score
    reasons = []

    # Contact info bonus
    if phone:
        score += 30
        reasons.append("Có SĐT liên hệ")
    if email:
        score += 20
        reasons.append("Có Email liên hệ")

    # Keyword match bonus
    matched_high = [kw for kw in HIGH_INTENT_KEYWORDS if kw in lower_text]
    if matched_high:
        score += 20
        reasons.append(f"Từ khoá mua hàng: '{matched_high[0]}'")

    matched_sw = [kw for kw in SOFTWARE_SPECIFIC_KEYWORDS if kw in lower_text]
    if matched_sw:
        score += 15
        reasons.append(f"Nhu cầu Software Leads: '{matched_sw[0]}'")

    matched_med = [kw for kw in MEDIUM_INTENT_KEYWORDS if kw in lower_text]
    if matched_med and not matched_high:
        score += 10
        reasons.append(f"Từ khoá quan tâm: '{matched_med[0]}'")

    score = min(100, max(0, score))

    if score >= 75:
        level = "HIGH"
    elif score >= 50:
        level = "MEDIUM"
    else:
        level = "LOW"

    ai_reason = " · ".join(reasons) if reasons else "Phân tích nhu cầu tự động"

    return ScoredLeadResult(
        phone_number=phone,
        email=email,
        intent_score=score,
        intent_level=level,
        ai_reason=f"✨ {ai_reason}",
    )

