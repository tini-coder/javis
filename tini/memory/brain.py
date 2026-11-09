"""Marketing brain — the business context marketing work needs, as plain Markdown.

    tini brain init  ──► TINI_HOME/skills/marketing-brain/
                           SKILL.md        voice, never-say, how to use the rest
                           references/     brand, products, audience, positioning,
                                           design, history (campaigns + lessons)

No new machinery: it is an ordinary skill in the user's home. The loader already
loads SKILL.md when a message is about marketing, and inlines the one reference
file closest to the message (procedural/loader.py). Writing a post about a
product pulls in products.md; planning a campaign pulls in history.md.

The brain is the user's own data, so it lives in TINI_HOME, never in the repo.
Init never overwrites: run it again after an upgrade to add only new files.
"""

from __future__ import annotations

from pathlib import Path

SKILL_NAME = "marketing-brain"
TEMPLATES = Path(__file__).parent / "brain_templates"


def brain_dir(home: Path) -> Path:
    return home / "skills" / SKILL_NAME


def init_brain(home: Path) -> list[Path]:
    """Copy the templates into TINI_HOME. Returns the files created; existing ones are kept."""
    root = brain_dir(home)
    targets = {TEMPLATES / "SKILL.md.tmpl": root / "SKILL.md"}
    targets |= {f: root / "references" / f.name for f in sorted(TEMPLATES.glob("*.md"))}
    created = []
    for src, dest in targets.items():
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        created.append(dest)
    return created


def main(args: list[str]) -> int:
    from tini.config import load_settings

    if args[:1] != ["init"]:
        print("usage: tini brain init")
        return 1
    home = load_settings().home
    created = init_brain(home)
    print(f"Marketing brain: {brain_dir(home)}")
    for path in created:
        print(f"  created {path.relative_to(brain_dir(home))}")
    if not created:
        print("  every file already exists, nothing changed")
    print("Fill in SKILL.md and references/*.md; Tini reads them on marketing requests.")
    return 0
