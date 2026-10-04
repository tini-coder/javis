"""Claude Code status line: tokens + cost of the current Tini session.

Reads the permanent ledger (.tini/usage.jsonl) and prices it with ops/pricing.py,
so the number matches the dashboard. A "session" is the latest run of calls with
no idle gap longer than GAP_MIN minutes. Read-only; prints one line.

Wire it up in .claude/settings.local.json:
  {"statusLine": {"type": "command", "command": "python3 scripts/statusline.py"}}
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tini.ops.pricing import price_for  # noqa: E402

GAP_MIN = 30


def _k(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def session_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            r["_t"] = datetime.fromisoformat(r["ts"])
            rows.append(r)
        except (ValueError, KeyError):
            pass
    session = []
    for r in reversed(rows):
        if session and (session[-1]["_t"] - r["_t"]).total_seconds() > GAP_MIN * 60:
            break
        session.append(r)
    return session


def main() -> None:
    home = Path(os.environ.get("TINI_HOME") or ROOT / ".tini")
    path = home / "usage.jsonl"
    if not path.exists() or not (rows := session_rows(path)):
        print("tini: no session yet")
        return
    tin = sum(r.get("in", 0) for r in rows)
    tout = sum(r.get("out", 0) for r in rows)
    cost = 0.0
    for r in rows:
        pin, pout = price_for(r.get("provider", ""), r.get("model", ""))
        cost += r.get("in", 0) / 1e6 * pin + r.get("out", 0) / 1e6 * pout
    print(f"tini {len(rows)} calls | {_k(tin)} in / {_k(tout)} out | ${cost:.4f}")


if __name__ == "__main__":
    try:
        sys.stdin.read()  # Claude Code pipes session JSON; unused
        main()
    except Exception as e:  # a status line must never crash the UI
        print(f"tini: meter error ({type(e).__name__})")
