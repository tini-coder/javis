"""Base class and dataclasses for multi-channel social lead scanners."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class RawLead:
    channel_id: str
    external_post_id: str
    external_author_id: str
    author_name: str
    author_profile_url: str
    content_snippet: str
    posted_at: Optional[datetime] = None
    phone_number: str = ""
    email: str = ""
    source_type: str = "POST"  # 'POST' | 'COMMENT'
    parent_post_id: str = ""
    author_avatar: str = ""
    post_url: str = ""
    raw_metadata: dict = field(default_factory=dict)


class LoginRequired(RuntimeError):
    """The scanner's browser profile has no session for this site. The dashboard
    answers it by opening a login window (scanners/login.py), not with an error."""


class BaseSocialScanner(ABC):
    """Abstract base scanner adapter for social channels."""

    def __init__(self, channel_id: str):
        self.channel_id = channel_id
        self.progress = lambda step: None   # the worker swaps in a live reporter

    @abstractmethod
    def scan_channel(
        self,
        keywords: List[str],
        source_urls: List[str],
        limit: int = 50,
    ) -> List[RawLead]:
        """Fetch raw leads/posts/comments matching target keywords and source URLs."""
        pass
