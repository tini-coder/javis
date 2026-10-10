"""Which knowledge passages an answer actually used — the "Sources" under a reply.

Retrieval is lexical (FTS5 over every word of the question), so it hands the model
passages that merely share a word: in Vietnamese a syllable like "với" or "tạo" is
enough. Listing everything retrieved as a source therefore cited files the answer
never touched. Instead each passage is labelled [K1], [K2], ... in the prompt, the
model puts the label after a sentence that relies on it, and only labelled passages
are cited. No label means no sources: an empty list is honest, a padded one is not.
"""

from __future__ import annotations

import re

LABEL = re.compile(r"\[K(\d+)\]")

INSTRUCTION = ("Knowledge passages are labelled [K1], [K2], ... When a sentence of your answer "
               "relies on one, end that sentence with its label, e.g. [K1]. Never add the label "
               "of a passage you did not use; many answers use none.")


def label(index: int) -> str:
    """1-based, matching the order the passages were given to the model."""
    return f"K{index}"


def cited(results: list[dict], reply: str) -> list[dict]:
    """The retrieved passages whose label appears in the reply, each with its label."""
    used = {int(n) for n in LABEL.findall(reply or "")}
    return [{**item, "label": label(i)} for i, item in enumerate(results, 1) if i in used]
