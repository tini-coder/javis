# Tasks: Hermes-Inspired Specialist Orchestration

## Phase 1: Contracts and Registry

 [x] T001 Add `SpecialistSpec` with capability, prompt, tools, model, timeout,
  and output contract fields.
 [x] T002 Add `SpecialistRegistry` with four built-in specialists and strict
  unknown-name/duplicate-name validation.
 [x] T003 Add deterministic unit tests for registry validation and parent-tool
  permission intersection.

## Phase 2: Orchestrator

 [x] T004 Add a bounded orchestration request/result model with max-four-task
  validation and depth-one enforcement.
 [x] T005 Implement specialist task expansion using the existing
  `SubAgentManager.spawn_many()` API.
 [x] T006 Implement deterministic collection by task id, preserving successful
  results when another worker fails, times out, or is cancelled.
 [x] T007 Add planner and synthesis prompt contracts with strict parsing and
  fail-open behavior.
 [x] T008 Add unit tests for fan-out, partial failure, timeout, ordering, and
  planner/synthesis fallback.

## Phase 3: Agent Integration

- [x] T009 Add the `orchestrate_specialists` model-facing tool behind
  `TINI_EXPERIMENTAL=1`; preserve the existing low-level delegation tools.
- [x] T010 Emit orchestration lifecycle events and persist parent metadata beside
  `.tini/subagents.json` without changing existing run record compatibility.
- [x] T011 Add dashboard read-only visibility for parent plans, child runs,
  synthesis state, and partial failures.

## Phase 4: Evaluation and Documentation

- [x] T012 Add deterministic evaluation for specialist routing, permission
  boundaries, disagreement reporting, and plain-loop fallback.
- [x] T013 Add a four-worker fan-out benchmark and record sequential-vs-parallel
  latency in the orchestration test output.
- [x] T014 Document specialist authoring, tool boundaries, and when to use
  `spawn_subagent` versus `orchestrate_specialists`.
- [ ] T015 Run `make gate`, review the diff, and ship as a single logical change.
- [x] T016 Add a rules-first specialist router with observable decisions.
- [x] T017 Add `route_to_specialist` and keep ambiguous requests on the leader
  loop without spawning a child.
- [x] T018 Add routing examples and update specialist dashboard documentation.