# Signal Intelligence API Contract

All endpoints are served by the existing local dashboard and require the existing authenticated dashboard session. Read operations use the existing read permission boundary; actions use the existing write boundary appropriate to the target record.

## GET `/api/signal-intelligence/overview`

Returns the latest run summary and ranked opportunities.

```json
{
  "run": {
    "id": "run-123",
    "mode": "discover",
    "query": "AI meeting tools",
    "region": "global",
    "category": "all",
    "status": "partial",
    "source_coverage": [{"source": "reddit", "status": "completed", "count": 23}, {"source": "trends", "status": "unavailable", "message": "No configured connector"}],
    "updated_at": "2026-09-19T10:00:00Z"
  },
  "metrics": {"signals": 1247, "clusters": 18, "high_intent": 82, "opportunities": 6},
  "opportunities": []
}
```

The response must disclose whether values are current, partial, stale, or empty. No inaccessible source body is returned.

## GET `/api/signal-intelligence/runs/{run_id}`

Returns a run, its source results, clusters, and limitations. The payload must be bounded and paginated or limited when evidence is large.

## GET `/api/signal-intelligence/clusters/{cluster_id}`

Returns one cluster with WHAT/WHY/BUY/WHEN/ACTION sections, score components, rationale, matched products, saved actions, and evidence references.

## POST `/api/signal-intelligence/runs`

Creates a research run.

Request:

```json
{"mode":"research","query":"AI meeting tools","sources":["reddit","youtube"],"region":"global","category":"all"}
```

Response:

```json
{"ok":true,"run":{"id":"run-123","status":"queued"}}
```

In Research mode, an invalid or empty query returns a 400-style JSON error and does not create a run. In Discover mode, `query` may be omitted or empty, but at least one approved source is required. Duplicate active submissions return the existing compatible run rather than creating another active run.

## Discover mode

```json
{"mode":"discover","sources":["reddit","youtube","trends"],"region":"global","category":"all","recency_window":"30d"}
```

Discover results are ranked as emerging opportunities. The response must include the discovery scope and actual source coverage so the user can distinguish market-wide discovery from a topic-specific research result.

## POST `/api/signal-intelligence/runs/{run_id}/retry`

Retries a partial or failed run. It must preserve the original run and return a new run ID or an explicit existing retry state.

## POST `/api/signal-intelligence/clusters/{cluster_id}/content`

Saves a content opportunity from a cluster. The request includes `suggested_angle` and optional user notes; the server attaches the cluster, evidence summary, and source date.

## POST `/api/signal-intelligence/opportunities/{opportunity_id}/handoff`

Creates or links an eligible CRM opportunity. The response includes the target record ID and originating cluster ID. Ineligible or unverified opportunities return a clear error without creating a record.

## Error and state contract

- `400`: invalid query, unsupported action, or missing required field
- `403`: existing permission denial shape
- `404`: run or cluster not found
- `409`: conflicting active run or ineligible action
- `5xx`: only for unexpected server failures; source-level failures belong in run `partial`/`failed` state

Every user-visible error is safe and actionable. Credentials, raw provider responses, and private source content are never included.