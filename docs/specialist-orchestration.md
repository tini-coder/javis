# Specialist Orchestration

Tini's multi-agent layer is a bounded leader-worker workflow built on the native
sub-agent manager. The leader chooses named specialists, independent tasks run
in parallel, and the leader receives ordered findings plus explicit failures.

## Built-in specialists

- `researcher`: public web evidence through `search_web`.
- `coder`: repository inspection through `run_command`.
- `analyst`: comparison and tradeoff analysis through `search_web`.
- `reviewer`: challenge findings with no tools by default.

The model-facing entry point is `orchestrate_specialists`, available when
`TINI_EXPERIMENTAL=1`. Low-level `spawn_subagent` and `spawn_subagents` remain
available for manual delegation.

A task has this shape:

```json
{
  "task_id": "api-review",
  "specialist": "reviewer",
  "task": "Check the proposed API for missing failure cases."
}
```

An orchestration accepts at most four tasks. Unknown specialists, unavailable
tools, forbidden tools, duplicate task ids, and empty tasks are rejected before
any worker is started. Results are ordered by the submitted task list, not by
worker completion time. Partial results retain successful findings and list
failed or timed-out workers separately.

Child runs are stored in `.tini/subagents.json`; parent plans and their
synthesis inputs are stored in `.tini/orchestrations.json`. Both are runtime
state and remain outside version control. Lifecycle events use the existing
observer/tracing path with `orchestration_start` and `orchestration_end`.

The final answer is still synthesized by the leader loop. A specialist never
gets orchestration tools by default, and the existing plain loop remains the
fallback when orchestration is unavailable or rejected.

## Automatic routing

When `TINI_EXPERIMENTAL=1`, clear requests are routed before the leader loop:

- current news, latest updates, and today's information -> `researcher`;
- code, bug, repository, and tests -> `coder`;
- comparisons and tradeoffs -> `analyst`;
- reviews, audits, and critique -> `reviewer`.

The rules-first router is intentionally cheap and returns no specialist for
ambiguous requests. In that case the normal leader loop handles the message.
Routing decisions are included in turn metadata and observer events. The
explicit `route_to_specialist` tool exposes the same behavior to integrations
that want to route a standalone request.
