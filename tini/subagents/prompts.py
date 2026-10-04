"""Structured contracts used by the leader around specialist runs."""

from __future__ import annotations

import json
from typing import Any

SPECIALIST_PLANNER_PROMPT = """\
Create a bounded specialist plan for the user's request.
Return ONLY JSON in this shape:
{"tasks":[{"task_id":"short-id","specialist":"researcher|coder|analyst|reviewer","task":"self-contained task"}]}
Use no more than four tasks. Fan out only independent work. Do not invent a
specialist name and do not give a worker permissions it does not need.
"""

SPECIALIST_SYNTHESIS_PROMPT = """\
Synthesize specialist findings for the user. Preserve source task ids, separate
evidence from assumptions, report disagreements explicitly, and report failed
or timed-out tasks. Do not turn an absent finding into a confident conclusion.
"""


def parse_plan(text: str, *, max_tasks: int = 4) -> list[dict[str, Any]]:
	"""Parse only the task list from a planner response; reject everything else."""
	try:
		start, end = text.index("{"), text.rindex("}") + 1
		payload = json.loads(text[start:end])
	except (ValueError, json.JSONDecodeError) as exc:
		raise ValueError("specialist planner did not return valid JSON") from exc
	tasks = payload.get("tasks") if isinstance(payload, dict) else None
	if not isinstance(tasks, list) or not tasks:
		raise ValueError("specialist planner returned no tasks")
	if len(tasks) > max_tasks:
		raise ValueError(f"specialist planner returned more than {max_tasks} tasks")
	if any(not isinstance(task, dict) for task in tasks):
		raise ValueError("specialist planner tasks must be objects")
	return tasks


def build_synthesis_prompt(findings: list[dict[str, Any]],
						   failures: list[dict[str, Any]]) -> str:
	payload = json.dumps({"findings": findings, "failures": failures}, ensure_ascii=True)
	return f"{SPECIALIST_SYNTHESIS_PROMPT}\n\nWorker results:\n{payload}"
