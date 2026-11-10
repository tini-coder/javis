"""Entrypoints — installed as the `tini` command (and `python -m tini`):

  tini                       chat in the terminal (default)
    tini dashboard             the browser cockpit → localhost:9000 (+ Telegram if configured)
  tini connections           list configured integrations and their health
    tini connect google-drive [file.json]  connect Google Drive through OAuth or a token JSON
    tini connect youtube [client.json]      connect YouTube through browser OAuth
    tini connect facebook      log the social scanner's browser profile in to Facebook
    tini connect google-calendar  authorize Google Calendar (writes .tini/token.json)
    tini connect linkedin      log the social scanner's browser profile in to LinkedIn
  tini tenant list|create|serve  organisations, one home each (TINI_TENANTS_DIR set):
                             `tini tenant create acme alice` (password on stdin);
                             `serve` runs one dashboard process per organisation
  tini inbox [files...]      copy files into .tini/inbox/ for the records tools
                             (TINI_RECORDS=1): invoice photos, PDFs, CSV, .xlsx
  tini voice                 talk to it (needs the [voice] extra)
  tini telegram              phone → laptop (needs TELEGRAM_BOT_TOKEN)
  tini discord               Discord → laptop (needs DISCORD_BOT_TOKEN)
  tini whatsapp              WhatsApp → laptop (needs WHATSAPP_TOKEN, public URL)
  tini brief                 morning briefing (calendar + mail + memory) — as a LOOP
  tini gather                same job as a GRAPH: github, web, calendar and
                             memory fetched together, then one digest
  tini radar                 content ideas for a YouTube creator: youtube,
                             hacker news, github, your channel -> .tini/radar/*.md
  tini skill install <url>   install a community skill
  tini brain init            create the marketing brain (brand, products,
                             audience, history) in TINI_HOME/skills/
"""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    args = sys.argv[1:]
    if not args:
        from tini.gateway.cli import main as cli_main

        cli_main()
    elif args[0] == "dashboard":
        from tini.ops.dashboard import main as dash_main

        dash_main()
    elif args[0] == "connections":
        from tini.integrations import cli_main

        sys.exit(cli_main())
    elif args[0] == "connect" and len(args) >= 2 and args[1] in {"google-drive", "drive"}:
        from tini.config import load_settings
        from tini.memory.knowledge.google_drive import connect, connect_from_file

        try:
            home = load_settings().home
            cached = connect_from_file(home, args[2]) if len(args) >= 3 else connect(home)
            print(f"Google Drive credentials cached at {cached}")
        except (RuntimeError, OSError, ValueError) as exc:
            print(f"Google Drive connection failed: {exc}")
            sys.exit(1)
    elif args[0] == "connect" and len(args) >= 2 and args[1] in {"youtube", "yt"}:
        from tini.config import load_settings
        from tini.tools.youtube import connect

        try:
            cached = connect(load_settings().home, args[2] if len(args) >= 3 else None)
            print(f"YouTube credentials cached at {cached}")
        except (RuntimeError, OSError, ValueError) as exc:
            print(f"YouTube connection failed: {exc}")
            sys.exit(1)
    elif args[0] == "connect" and len(args) >= 2 and args[1] in {"google-calendar", "gcal"}:
        from tini.config import load_settings
        from tini.tools.calendar import connect_google_calendar

        try:
            print(f"Google Calendar token saved at {connect_google_calendar(load_settings().home)}")
        except (RuntimeError, OSError, ValueError) as exc:
            print(f"Google Calendar connection failed: {exc}")
            sys.exit(1)
    elif args[0] == "connect" and len(args) >= 2 and args[1] in {"linkedin", "li"}:
        from tini.services.scanners.linkedin import connect as connect_linkedin

        print("Opening a browser - log in to LinkedIn there; it closes by itself once you're in.")
        try:
            print(f"LinkedIn session saved in {connect_linkedin()}")
        except (RuntimeError, OSError) as exc:
            print(f"LinkedIn connection failed: {exc}")
            sys.exit(1)
    elif args[0] == "connect" and len(args) >= 2 and args[1] in {"facebook", "fb"}:
        from tini.services.scanners.facebook import connect

        print("Opening a browser - log in to Facebook there; it closes by itself once you're in.")
        try:
            print(f"Facebook session saved in {connect()}")
        except (RuntimeError, OSError) as exc:
            print(f"Facebook connection failed: {exc}")
            sys.exit(1)
    elif args[0] == "tenant":
        from tini.tenancy import cli_main as tenant_main

        sys.exit(tenant_main(args[1:]))
    elif args[0] == "inbox":
        # Drop files where the records tools can read them: `tini inbox a.jpg b.csv`.
        import shutil

        from tini.config import load_settings
        from tini.records.pipeline import inbox

        folder = inbox(load_settings().home)
        for name in args[1:]:
            print(f"added {shutil.copy(name, folder / Path(name).name)}")
        print(f"inbox {folder}: {', '.join(sorted(p.name for p in folder.iterdir())) or '(empty)'}")
    elif args[0] == "voice":
        from tini.gateway.voice import main as voice_main

        voice_main()
    elif args[0] == "telegram":
        from tini.gateway.telegram import main as tg_main

        tg_main()
    elif args[0] == "discord":
        from tini.gateway.discord import main as discord_main

        discord_main()
    elif args[0] == "whatsapp":
        from tini.gateway.whatsapp import main as wa_main

        wa_main()
    elif args[0] == "brief":
        from tini.ops.brief import main as brief_main

        brief_main()
    elif args[0] == "gather":
        from tini.ops.gather import main as gather_main

        gather_main()
    elif args[0] == "radar":
        from tini.ops.radar import main as radar_main

        radar_main()
    elif args[0] == "brain":
        from tini.memory.brain import main as brain_main

        sys.exit(brain_main(args[1:]))
    elif args[0] == "skill" and len(args) >= 3 and args[1] == "install":
        from tini.memory.procedural.installer import install

        install(args[2])
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
