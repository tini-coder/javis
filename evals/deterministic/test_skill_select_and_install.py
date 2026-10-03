"""DETERMINISTIC EVAL — skills fire for Vietnamese messages, and install whole.

Two gaps found trying coreyhaines31/marketingskills with Tini:
  - keyword overlap with an English description never fired for a Vietnamese
    message ("lên lịch đăng bài mạng xã hội" scored 0 against `social`)
  - `tini skill install` fetched SKILL.md only, dropping its references/
"""

import json

import pytest

from tini.memory.procedural import installer
from tini.memory.procedural.loader import SkillLoader, references_for

SOCIAL = """---
name: social
description: "When the user wants help creating, scheduling, or optimizing social media content for LinkedIn"
---
Social playbook body."""
VIDEO = """---
name: video
description: When the user wants to create video content, scripts, hooks
---
Video playbook body."""


@pytest.fixture
def loader(tmp_path):
    for name, text in (("social", SOCIAL), ("video", VIDEO)):
        (tmp_path / name).mkdir()
        (tmp_path / name / "SKILL.md").write_text(text, encoding="utf-8")
    refs = tmp_path / "social" / "references"
    refs.mkdir()
    (refs / "post-templates.md").write_text("# Post templates\nLinkedIn hook formats...", encoding="utf-8")
    (refs / "x-algorithm.md").write_text("# X algorithm\nhow the feed ranks", encoding="utf-8")
    return SkillLoader([tmp_path])


def _jev(value, confidence=0.9):
    return lambda message, question: {"answers": {"skill": {"value": value, "confidence": confidence}}}


def test_keywords_alone_miss_vietnamese(loader):
    assert loader.select("lên lịch đăng bài mạng xã hội tuần này") == []


def test_jev_picks_the_skill_for_a_vietnamese_message(loader):
    picked = loader.select("lên lịch đăng bài mạng xã hội tuần này", jev=True, chooser=_jev("social"))
    assert [s.name for s in picked] == ["social"]


def test_jev_none_means_no_skill(loader):
    assert loader.select("cảm ơn nhé", jev=True, chooser=_jev("none")) == []


def test_unsure_or_failed_jev_falls_back_to_keywords(loader):
    msg = "write a linkedin social media post"
    assert [s.name for s in loader.select(msg, jev=True, chooser=_jev("video", 0.3))] == ["social"]

    def down(message, question):
        raise RuntimeError("JEV API HTTP 503")
    assert [s.name for s in loader.select(msg, jev=True, chooser=down)] == ["social"]


def test_question_lists_every_skill_plus_none(loader):
    seen = {}
    loader.select("x", jev=True, chooser=lambda m, q: seen.update(q) or _jev("none")(m, q))
    assert set(seen["skill"]["criteria"]) == {"social", "video", "none"}


def test_best_reference_is_inlined_the_rest_listed(loader):
    social = next(s for s in loader.skills if s.name == "social")
    text = references_for(social, "viết hook cho bài LinkedIn theo post templates")
    assert "LinkedIn hook formats" in text
    assert "x-algorithm.md" in text and "how the feed ranks" not in text


def test_folder_install_fetches_references_and_skips_evals(tmp_path, monkeypatch):
    tree = {"tree": [
        {"type": "blob", "path": "skills/social/SKILL.md"},
        {"type": "blob", "path": "skills/social/references/post-templates.md"},
        {"type": "blob", "path": "skills/social/evals/evals.json"},
        {"type": "blob", "path": "skills/video/SKILL.md"},
    ]}
    bodies = {"SKILL.md": SOCIAL.encode(), "post-templates.md": b"# templates"}

    def fake_get(url):
        if "api.github.com" in url:
            return json.dumps(tree).encode()
        return bodies[url.rsplit("/", 1)[-1]]

    class S:
        home = tmp_path
        def ensure_home(self):
            pass

    monkeypatch.setattr(installer, "_get", fake_get)
    monkeypatch.setattr(installer, "load_settings", lambda: S())
    installer.install("https://github.com/o/r/tree/main/skills/social")
    dest = tmp_path / "skills" / "social"
    assert (dest / "SKILL.md").exists()
    assert (dest / "references" / "post-templates.md").read_text() == "# templates"
    assert not (dest / "evals").exists()
