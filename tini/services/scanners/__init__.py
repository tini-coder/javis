"""Social Lead Scanner Adapters for Facebook, Threads, and TikTok."""

from tini.services.scanners.base import BaseSocialScanner, RawLead
from tini.services.scanners.facebook import FacebookScanner
from tini.services.scanners.threads import ThreadsScanner
from tini.services.scanners.tiktok import TikTokScanner

__all__ = [
    "BaseSocialScanner",
    "RawLead",
    "FacebookScanner",
    "ThreadsScanner",
    "TikTokScanner",
]
