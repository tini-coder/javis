"""Skill installer — try anyone's skill in one command.

    python -m tini skill install https://github.com/<user>/<repo>/blob/main/skills/foo/SKILL.md
    python -m tini skill install https://gist.github.com/<user>/<id>
    python -m tini skill install https://github.com/<user>/<repo>/tree/main/skills/foo

The folder form fetches the whole skill — SKILL.md plus references/ and any
other files it points to (evals/ is skipped: it tests the skill, it is not
read when the skill runs). Many published skills keep their templates there.

Downloads the SKILL.md, validates the frontmatter (same check CI runs on
community PRs), and drops it in TINI_HOME/skills/<name>/ where the loader
picks it up on next start. Skills are markdown — read what you install.
"""

from __future__ import annotations

import json
import re
import urllib.request

from tini.config import load_settings
from tini.memory.procedural.loader import _parse


def _raw_url(url: str) -> str:
    """Turn common GitHub/Gist page URLs into raw-content URLs."""
    if "github.com" in url and "/blob/" in url:
        return url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    if "gist.github.com" in url and not url.endswith("/raw"):
        return url.rstrip("/") + "/raw"
    return url


_TREE = re.compile(r"github\.com/([^/]+)/([^/]+)/tree/([^/]+)/(.+?)/?$")


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "tini-skill-installer"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return response.read()


def folder_files(url: str) -> list[tuple[str, str]]:
    """(path inside the skill, raw URL) for every file in a GitHub tree URL."""
    m = _TREE.search(url)
    if not m:
        raise SystemExit(f"Not a GitHub folder URL: {url}")
    owner, repo, ref, folder = m.groups()
    tree = json.loads(_get(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{ref}?recursive=1"))
    prefix = folder.rstrip("/") + "/"
    out = []
    for item in tree.get("tree", []):
        path = item.get("path", "")
        if item.get("type") != "blob" or not path.startswith(prefix):
            continue
        rel = path[len(prefix):]
        if rel.startswith("evals/") or "/evals/" in rel:
            continue
        out.append((rel, f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}"))
    return out


def install_folder(url: str) -> None:
    files = folder_files(url)
    skill_md = next((u for rel, u in files if rel == "SKILL.md"), None)
    if skill_md is None:
        raise SystemExit(f"No SKILL.md in {url}")
    settings = load_settings()
    settings.ensure_home()
    tmp = settings.home / "skills" / "_incoming" / "SKILL.md"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(_get(skill_md))
    skill = _parse(tmp)
    tmp.unlink()
    tmp.parent.rmdir()
    if skill is None:
        raise SystemExit("Invalid skill: SKILL.md needs YAML frontmatter with `name` and `description`.")
    dest = settings.home / "skills" / skill.name
    for rel, raw in files:
        target = (dest / rel).resolve()
        if dest.resolve() not in target.parents:   # a crafted path must not escape the skill dir
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_get(raw))
    print(f"Installed '{skill.name}' ({len(files)} files) → {dest}")
    print(f"  {skill.description[:200]}")
    print("It loads next time Tini starts. Read it first — skills are instructions.")


def install(url: str) -> None:
    if "github.com" in url and "/tree/" in url:
        install_folder(url)
        return
    raw = _raw_url(url)
    print(f"Fetching {raw}")
    with urllib.request.urlopen(raw, timeout=15) as response:
        text = response.read().decode("utf-8", errors="replace")

    settings = load_settings()
    settings.ensure_home()
    tmp = settings.home / "skills" / "_incoming" / "SKILL.md"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(text, encoding="utf-8")

    skill = _parse(tmp)
    if skill is None:
        tmp.unlink()
        raise SystemExit(
            "Invalid skill: SKILL.md needs YAML frontmatter with `name` and `description`. "
            "See skills/TEMPLATE.md in the repo."
        )

    dest = settings.home / "skills" / skill.name / "SKILL.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp.rename(dest)
    tmp.parent.rmdir()
    print(f"Installed '{skill.name}' → {dest}")
    print(f"  {skill.description}")
    print("It loads next time Tini starts. Read it first — skills are instructions.")
