"""Find public post URLs by keyword through Exa's search API (no browser, no login).

Used as a fallback when a scanner's browser profile is logged out: Exa discovers the
URLs, then the scanner's normal public-page reader verifies each one. Opt-in — it only
runs when EXA_API_KEY is set.
"""

from __future__ import annotations

import json
import os
import urllib.request

EXA_URL = "https://api.exa.ai/search"


def available() -> bool:
    return bool(os.getenv("EXA_API_KEY"))


def exa_post_urls(keyword: str, domain: str, limit: int = 10, post=None) -> list[str]:
    """Public URLs on `domain` that Exa matches to `keyword`, newest-indexed first."""
    payload = json.dumps({"query": keyword, "numResults": limit, "includeDomains": [domain],
                          "type": "auto"}).encode()
    request = urllib.request.Request(
        EXA_URL, data=payload,
        headers={"x-api-key": os.environ["EXA_API_KEY"], "Content-Type": "application/json"})
    if post is not None:   # test seam
        return post(request)
    with urllib.request.urlopen(request, timeout=20) as response:
        data = json.loads(response.read(1_000_000))
    return [r["url"] for r in data.get("results", []) if r.get("url")]
