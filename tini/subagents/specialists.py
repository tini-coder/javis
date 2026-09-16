"""Declarative specialist capabilities for bounded orchestration."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterable

from tini.ops.auth import permission_for_tool
from tini.tools.registry import ToolRegistry


@dataclass(frozen=True)
class SpecialistSpec:
    name: str
    capability: str
    system: str
    tool_names: tuple[str, ...] = ()
    model: str = ""
    timeout_seconds: int = 300
    max_iterations: int = 10
    output_contract: str = "Return concise findings with evidence and uncertainty."


class SpecialistRegistry:
    def __init__(self, specs: Iterable[SpecialistSpec] = ()):
        self._specs: dict[str, SpecialistSpec] = {}
        for spec in specs:
            self.register(spec)

    def register(self, spec: SpecialistSpec) -> None:
        name = spec.name.strip()
        if not name:
            raise ValueError("specialist name must not be empty")
        if name in self._specs:
            raise ValueError(f"specialist '{name}' is already registered")
        if not spec.capability.strip():
            raise ValueError(f"specialist '{name}' capability must not be empty")
        if spec.timeout_seconds <= 0:
            raise ValueError(f"specialist '{name}' timeout_seconds must be positive")
        if spec.max_iterations <= 0:
            raise ValueError(f"specialist '{name}' max_iterations must be positive")
        self._specs[name] = spec

    def get(self, name: str) -> SpecialistSpec:
        try:
            return self._specs[name]
        except KeyError as exc:
            raise ValueError(f"unknown specialist '{name}'") from exc

    def names(self) -> tuple[str, ...]:
        return tuple(self._specs)

    def update(self, name: str, **changes) -> SpecialistSpec:
        current = self.get(name)
        allowed = {"capability", "system", "tool_names", "model",
                   "timeout_seconds", "max_iterations", "output_contract"}
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"unknown specialist fields: {', '.join(sorted(unknown))}")
        values = {field: getattr(current, field) for field in allowed}
        values.update(changes)
        values["tool_names"] = tuple(str(tool).strip() for tool in values["tool_names"] if str(tool).strip())
        replacement = SpecialistSpec(name=name, **values)
        self._specs[name] = replacement
        return replacement

    def as_dicts(self) -> list[dict]:
        return [{"name": spec.name, "capability": spec.capability, "system": spec.system,
                 "tool_names": list(spec.tool_names), "model": spec.model,
                 "timeout_seconds": spec.timeout_seconds,
                 "max_iterations": spec.max_iterations,
                 "output_contract": spec.output_contract}
                for spec in self._specs.values()]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.as_dicts(), ensure_ascii=True, indent=2), encoding="utf-8")
        temporary.replace(path)

    def resolve_tools(self, spec: SpecialistSpec, parent_tools: ToolRegistry) -> tuple[str, ...]:
        available = set(parent_tools._tools)
        requested = set(spec.tool_names)
        unknown = requested - available
        if unknown:
            raise ValueError(
                f"specialist '{spec.name}' requested unavailable tools: {', '.join(sorted(unknown))}"
            )
        if parent_tools.permissions is None:
            return tuple(sorted(requested))
        denied = {
            name for name in requested
            if (permission := permission_for_tool(name)) is not None
            and permission not in parent_tools.permissions
        }
        if denied:
            raise ValueError(
                f"specialist '{spec.name}' requested forbidden tools: {', '.join(sorted(denied))}"
            )
        return tuple(sorted(requested))


def default_specialists(path: Path | None = None) -> SpecialistRegistry:
    registry = SpecialistRegistry([
        SpecialistSpec(
            name="researcher",
            capability="Find and compare evidence from approved search tools.",
            system="You are Tini's research specialist. Separate sourced findings from assumptions.",
            tool_names=("search_web",),
        ),
        SpecialistSpec(
            name="coder",
            capability="Inspect repositories and diagnose implementation behavior.",
            system="You are Tini's coding specialist. Inspect first, make no unrequested changes, and report evidence.",
            tool_names=("run_command",),
        ),
        SpecialistSpec(
            name="analyst",
            capability="Structure information, compare alternatives, and identify tradeoffs.",
            system="You are Tini's analysis specialist. State assumptions, comparisons, and unresolved risks.",
            tool_names=("search_web",),
        ),
        SpecialistSpec(
            name="reviewer",
            capability="Challenge findings for correctness, missing evidence, and contradictions.",
            system="You are Tini's review specialist. Look for defects and unsupported claims before approval.",
            tool_names=(),
        ),
    ])
    if path is None or not path.exists():
        return registry
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return registry
    for item in saved if isinstance(saved, list) else []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        try:
            registry.update(str(item["name"]), **{key: item[key] for key in (
                "capability", "system", "tool_names", "model", "timeout_seconds",
                "max_iterations", "output_contract") if key in item})
        except (TypeError, ValueError):
            continue
    return registry
