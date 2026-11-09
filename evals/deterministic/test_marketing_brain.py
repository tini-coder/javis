"""DETERMINISTIC EVAL — the marketing brain is a home skill the loader already understands.

`tini brain init` writes templates into TINI_HOME/skills/marketing-brain. These pin
that it never overwrites the user's edits, that a Vietnamese marketing request
loads it, that the closest reference file comes with it, and that small talk does not.
"""

from tini.memory.brain import brain_dir, init_brain
from tini.memory.procedural.loader import SkillLoader, references_for


def test_init_creates_the_skill_and_its_references(tmp_path):
    created = init_brain(tmp_path)
    root = brain_dir(tmp_path)
    assert root / "SKILL.md" in created
    names = {p.name for p in (root / "references").glob("*.md")}
    assert names == {"brand.md", "products.md", "audience.md", "positioning.md", "design.md", "history.md"}


def test_init_never_overwrites_what_the_user_wrote(tmp_path):
    init_brain(tmp_path)
    products = brain_dir(tmp_path) / "references" / "products.md"
    products.write_text("# Products\nKhóa học AI, 990k", encoding="utf-8")
    assert init_brain(tmp_path) == []
    assert "990k" in products.read_text(encoding="utf-8")


def test_a_vietnamese_marketing_request_loads_the_brain_and_the_right_reference(tmp_path):
    init_brain(tmp_path)
    loader = SkillLoader([tmp_path / "skills"])
    [skill] = loader.match("viết bài đăng facebook giới thiệu sản phẩm mới")
    assert skill.name == "marketing-brain" and "Never say" in skill.body
    assert "#### references/products.md" in references_for(skill, "viết bài đăng giới thiệu sản phẩm, giá ưu đãi")
    assert "#### references/history.md" in references_for(skill, "lên chiến dịch mới dựa trên kết quả chiến dịch cũ")


def test_small_talk_does_not_load_it(tmp_path):
    init_brain(tmp_path)
    assert SkillLoader([tmp_path / "skills"]).match("hôm nay thời tiết thế nào") == []
