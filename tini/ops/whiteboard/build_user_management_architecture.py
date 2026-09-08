"""Generate the user-management and chat/RBAC architecture whiteboard."""

from __future__ import annotations

import json
from pathlib import Path

from . import style as S
from .build_tini_architecture import write_svg_proxy

ROOT = Path(__file__).resolve().parents[3]
BOARD = ROOT / "docs" / "whiteboards" / "user-management-architecture.excalidraw"
SVG_PROXY = Path("/tmp/user-management-architecture.svg")


def _add(elements: list[dict], item) -> None:
    elements.extend(item) if isinstance(item, list) else elements.append(item)


def build_elements() -> list[dict]:
    e: list[dict] = []
    a = lambda item: _add(e, item)

    a(S.text(60, 36, "User management — how the chat model knows", size=S.FS_TITLE))
    a(S.underline(64, 112, 1120, color=S.PAL["green"][1]))
    a(S.text(64, 132, "one identity · one permission context · one source of truth", size=S.FS_HEADER,
             color=S.PAL["grey"][1]))
    a(S.socials_block(2040, 40))

    # Identity and access boundary.
    a(S.boundary(40, 205, 680, 850, "1  IDENTITY & ACCESS — dashboard", color="red"))
    a(S.labeled_box(80, 275, 260, 145, "Login UI\nusername + password\nHttpOnly session cookie",
                    color="grey", size=S.FS_BODY))
    a(S.labeled_box(400, 275, 260, 145, "auth API\nlogin · logout\nbootstrap first admin",
                    color="red", size=S.FS_BODY))
    a(S.labeled_arrow(340, 348, 400, 348, "credentials"))
    a(S.labeled_box(80, 510, 260, 170, "Session\ncurrent user id\nrole + permissions\nexpires after TTL",
                    color="red", size=S.FS_BODY))
    a(S.labeled_arrow(530, 420, 210, 510, "cookie → principal"))
    a(S.labeled_box(400, 510, 260, 170, "RBAC policy\nadmin.roles\nusers.read / create\nupdate_role / delete",
                    color="red", size=S.FS_BODY))
    a(S.labeled_arrow(340, 595, 400, 595, "authorize"))
    a(S.diamond(205, 770, 310, 170, "permission\nallowed?", color="red"))
    a(S.labeled_arrow(210, 680, 300, 770, "request"))
    a(S.chip(80, 980, 260, 60, "403 + clear message", color="red"))
    a(S.labeled_arrow(205, 940, 205, 980, "deny"))
    a(S.annotate(385, 865, "same check in UI, API,\nand model tool execution"))

    # Agent context and capability boundary.
    a(S.boundary(780, 205, 830, 850, "2  AGENT TURN — authenticated context", color="orange"))
    a(S.chip(830, 275, 250, 75, "user asks:\n“How many users?”", color="green"))
    a(S.labeled_box(1160, 270, 390, 115, "request context\nprincipal = admin\npermission set attached to turn",
                    color="grey", size=S.FS_BODY))
    a(S.labeled_arrow(1080, 313, 1160, 313, "message + identity"))
    a(S.ellipse(830, 470, 260, 145, "LLM\nsees only\nallowed tools", color="pink"))
    a(S.labeled_box(1190, 445, 340, 195, "ToolRegistry\n\nlist_users\ncount_users\ncreate_user\nupdate_user_role\ndelete_user",
                    color="orange", size=S.FS_BODY))
    a(S.labeled_arrow(1090, 535, 1190, 535, "tool schema"))
    a(S.labeled_arrow(1190, 595, 1090, 595, "tool result"))
    a(S.labeled_arrow(980, 350, 960, 470, "authorized turn"))
    a(S.chip(830, 735, 250, 75, "model reply:\n“There are 5 users.”", color="green"))
    a(S.labeled_arrow(960, 615, 960, 735, "count result"))
    a(S.red_note(1160, 735, "No user list in system prompt.\nThe model reads live state through a tool."))
    a(S.labeled_arrow(1160, 640, 1160, 710, "fresh data"))

    # Persistence and audit.
    a(S.boundary(1670, 205, 790, 850, "3  SOURCE OF TRUTH — .tini/state.db", color="blue"))
    a(S.labeled_box(1720, 285, 300, 150, "auth_users\nusername · password_hash\nrole_id · active",
                    color="blue", size=S.FS_BODY))
    a(S.labeled_box(2070, 285, 330, 150, "auth_roles\nname · permissions\nconfigured by admin UI",
                    color="blue", size=S.FS_BODY))
    a(S.labeled_arrow(2020, 360, 2070, 360, "role_id"))
    a(S.labeled_box(1720, 535, 300, 150, "auth_audit_log\nactor · action · target\nwhen · result",
                    color="blue", size=S.FS_BODY))
    a(S.labeled_box(2070, 535, 330, 150, "soft delete\nactive = 0\nkeep history, hide from count",
                    color="grey", size=S.FS_BODY))
    a(S.labeled_arrow(2020, 610, 2070, 610, "delete safely"))
    a(S.labeled_arrow(1530, 535, 1720, 360, "read / write"))
    a(S.labeled_arrow(1530, 570, 1720, 610, "audit every mutation", color=S.PAL["blue"][1]))
    a(S.labeled_arrow(2020, 435, 2020, 535, "record change", color=S.PAL["blue"][1]))
    a(S.annotate(1720, 760, "UI mutation and chat mutation\ncall the same service + tables"))
    a(S.labeled_arrow(2070, 685, 1530, 735, "active users only", color=S.PAL["blue"][1]))
    a(S.red_note(1720, 900, "Never expose password hashes.\nNever let a user delete the last admin."))

    # Admin UI loop-back.
    a(S.labeled_arrow(400, 680, 400, 205, "admin configures roles", dashed=True,
                      color=S.PAL["red"][1]))
    a(S.labeled_arrow(660, 595, 1720, 360, "role policy", dashed=True,
                      color=S.PAL["red"][1]))
    a(S.labeled_arrow(2020, 435, 1550, 535, "tool result", dashed=True,
                      color=S.PAL["green"][1]))
    a(S.source_label(60, 1110,
                     "source: tini/ops/auth.py, dashboard.py, tools/registry.py, db.py — 2026-09-03"))
    a(S.watermark(2200, 1110))
    return e


def main() -> None:
    elements = build_elements()
    S.validate(elements)
    BOARD.write_text(json.dumps(S.document(elements), indent=2), encoding="utf-8")
    write_svg_proxy(elements, SVG_PROXY, w=2520, h=1180)
    print(f"wrote {BOARD}")
    print(f"proxy {SVG_PROXY}")


if __name__ == "__main__":
    main()