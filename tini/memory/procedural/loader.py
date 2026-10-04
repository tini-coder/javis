"""Procedural memory — SKILL.md files: how to act, loaded only when relevant.

Official Anthropic Agent Skills format: YAML frontmatter with `name` and
`description` (the description doubles as the trigger — no custom `triggers:`
field, which launch-agent-skills used before the spec settled).

Progressive disclosure, the part that matters:
  1. frontmatter of every skill is always scanned (cheap)
  2. a skill's BODY is loaded into the prompt only when it matches the message
  3. a skill's references/ files: the one that best fits the message is inlined
     (capped), the rest are listed by name — there is no file-read tool to
     fetch them on demand, and adding one to every prompt costs more

Choosing a skill: keyword overlap counts Unicode words, so a skill whose
description includes Vietnamese phrases can match a Vietnamese message; an
English-only description never fires for one, so when JEV is enabled the choice is a typed
JEV question over the installed skills instead, with keywords as the fallback.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Skill:
    name: str
    description: str
    body: str
    path: Path


def _parse_text(text: str, path: Path) -> Skill | None:
    """Validate SKILL.md content (used by the loader AND the create_skill tool)."""
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not match:
        return None
    front, body = match.groups()
    fields = {
        k.strip(): v.strip().strip("'\"")
        for k, _, v in (line.partition(":") for line in front.splitlines() if ":" in line)
    }
    if "name" not in fields or "description" not in fields:
        return None
    return Skill(fields["name"], fields["description"], body.strip(), path)


def _parse(path: Path) -> Skill | None:
    return _parse_text(path.read_text(encoding="utf-8"), path)


JEV_MIN_CONFIDENCE = 0.6
REFERENCE_INLINE_CHARS = 6000


def references_for(skill: Skill, message: str) -> str:
    """The skill's references/ folder for the prompt: the file whose name and
    first heading share the most words with the message inlined (capped), the
    rest listed. Empty when the skill has no references."""
    folder = skill.path.parent / "references"
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    if not files:
        return ""
    words = set(re.findall(r"\w{3,}", message.lower()))

    def score(f: Path) -> int:
        head = f.read_text(encoding="utf-8", errors="replace")[:300].lower()
        return len(words & set(re.findall(r"\w{3,}", f.stem.replace("-", " ") + " " + head)))

    best = max(files, key=score)
    parts = []
    if score(best) > 0:
        text = best.read_text(encoding="utf-8", errors="replace")
        parts.append(f"#### references/{best.name}\n{text[:REFERENCE_INLINE_CHARS]}"
                     + ("\n... (truncated)" if len(text) > REFERENCE_INLINE_CHARS else ""))
    others = [f.name for f in files if not (parts and f == best)]
    if others:
        parts.append("Other reference files in this skill (not loaded): " + ", ".join(others))
    return "\n\n".join(parts)


class SkillLoader:
    """Scans skill directories: the repo's skills/ (built-in + community) and
    TINI_HOME/skills (installed or agent-authored). Re-scans automatically
    when any SKILL.md changes, so a skill created mid-session is live next turn."""

    def __init__(self, dirs: list[Path]):
        self.dirs = dirs
        self.skills: list[Skill] = []
        self._sig: tuple = ()
        self.refresh()

    def _scan_sig(self) -> tuple:
        sig = []
        for d in self.dirs:
            if d.is_dir():
                for f in sorted(d.rglob("SKILL.md")):
                    sig.append((str(f), f.stat().st_mtime))
        return tuple(sig)

    def refresh(self) -> None:
        self.skills = []
        for d in self.dirs:
            if not d.is_dir():
                continue
            for f in sorted(d.rglob("SKILL.md")):
                skill = _parse(f)
                if skill:
                    self.skills.append(skill)
        self._sig = self._scan_sig()

    def select(self, message: str, jev: bool = False,
               chooser: Callable[[str, dict], dict] | None = None) -> list[Skill]:
        """The skills to load for this message. With JEV on, one typed question
        picks the skill (or "none"); an unsure or failed answer falls back to
        keyword matching, so JEV can only add recall, never lose a match."""
        if self._scan_sig() != self._sig:
            self.refresh()
        if jev and self.skills:
            try:
                picked = self._jev_choice(message, chooser)
                if picked is not None:
                    return picked
            except Exception:  # noqa: BLE001 — JEV down/misconfigured: keywords still work
                pass
        return self.match(message)

    def _jev_choice(self, message: str, chooser) -> list[Skill] | None:
        """[skill], [] for a confident "none", or None when JEV is unsure."""
        if chooser is None:
            from tini.jev import evaluate_system_one as chooser
        by_name = {s.name: s for s in self.skills}
        criteria = {name: s.description[:300] for name, s in by_name.items()}
        criteria["none"] = "Small talk, a question no listed skill is about, or anything else."
        question = {"skill": {"type": "choice", "criteria": criteria,
                              "instructions": "Which skill (playbook) should guide the reply to this "
                                              "message? Messages may be in Vietnamese."}}
        answer = chooser(message, question)["answers"]["skill"]
        if (answer.get("confidence") or 0) < JEV_MIN_CONFIDENCE:
            return None
        return [] if answer["value"] == "none" else [by_name[answer["value"]]]

    def match(self, message: str, max_skills: int = 2) -> list[Skill]:
        """Transparent trigger: keyword overlap between the message and each
        skill's name+description. No embeddings, no magic — you can compute
        the score in your head."""
        if self._scan_sig() != self._sig:   # a skill was added/edited — reload
            self.refresh()
        msg_words = set(re.findall(r"\w{3,}", message.lower()))
        scored = []
        for skill in self.skills:
            skill_words = set(re.findall(r"\w{3,}", (skill.name + " " + skill.description).lower()))
            overlap = len(msg_words & skill_words)
            if overlap >= 2:
                scored.append((overlap, skill))
        scored.sort(key=lambda pair: -pair[0])
        return [skill for _, skill in scored[:max_skills]]
