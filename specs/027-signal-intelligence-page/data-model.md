# Data Model: Signal Intelligence Page

## ResearchRun

Represents one investigation started by a user in Research or Discover mode.

- `id`: stable identifier
- `mode`: `research` or `discover`
- `query`: optional normalized topic or seed query; required only in Research mode
- `region`: selected geographic scope, defaulting to `global`
- `category`: optional category constraint, defaulting to `all`
- `recency_window`: time range used for collection and trend detection
- `status`: `queued`, `running`, `completed`, `partial`, `failed`
- `requested_sources`: configured source identifiers
- `source_results`: per-source state, count, limitation, and last update
- `created_at`, `started_at`, `completed_at`, `updated_at`
- `error_message`: safe, user-readable failure reason

State transitions: `queued -> running -> completed|partial|failed`; `failed|partial -> queued` on retry. A completed run is immutable evidence; a retry creates a new run linked to the same mode and scope.

## RawSignal

One normalized observation from an approved connector or fixture.

- `id`: stable internal identifier
- `run_id`: owning research run
- `source`: source family such as `reddit`, `youtube`, `trends`, or `web`
- `source_id`: source-provided stable identifier when available
- `canonical_url`: optional canonical reference
- `title`, `content_excerpt`
- `author_label`: optional non-sensitive display label
- `published_at`, `collected_at`
- `engagement`: structured, source-specific summary
- `access_state`: `available`, `restricted`, `deleted`, `unavailable`
- `fingerprint`: deterministic duplicate key

Validation: a signal must have a source, collection time, and either source ID, canonical URL, or content fingerprint. Restricted content must not expose its body in the page payload.

## DemandCluster

Groups signals that represent one demand or problem.

- `id`: stable identifier
- `run_id`: owning run
- `topic`, `audience`, `category`
- `what_summary`, `why_summary`
- `intent_breakdown`: counts by intent taxonomy
- `trend_state`, `trend_window`, `trend_change`
- `evidence_count`, `first_seen_at`, `last_seen_at`
- `confidence`, `confidence_rationale`
- `status`: `active`, `uncertain`, `non_opportunity`

Relationships: one cluster has many signals, intent observations, trend observations, opportunities, and evidence records.

## Opportunity

An interpretable ranking of a demand cluster.

- `id`, `cluster_id`
- `demand_score`, `intent_score`, `trend_score`, `competition_score`, `monetization_score`
- `opportunity_score`, `confidence`
- `recommended_action`, `action_rationale`
- `created_at`, `updated_at`

The component scores remain queryable and visible. `opportunity_score` is a decision-support ranking, not a revenue forecast.

## ProductMatch

A candidate product or affiliate program associated with an opportunity.

- `id`, `opportunity_id`
- `product_name`, `category`
- `match_rationale`
- `program_reference`
- `verification_state`: `verified`, `unverified`, `unavailable`
- `checked_at`

Unverified matches may be inspected but cannot be presented as active monetization opportunities.

## ContentOpportunity

A saved content action.

- `id`, `opportunity_id`, `cluster_id`
- `audience`, `problem`, `suggested_angle`
- `evidence_summary`, `source_date`
- `status`: `draft`, `accepted`, `dismissed`
- `created_at`, `updated_at`

## ResearchEvidence

The provenance link shown to the user.

- `id`, `cluster_id`, `signal_id`
- `source`, `source_reference`, `excerpt`
- `published_at`, `collected_at`
- `relationship`: why this evidence supports or qualifies the insight
- `access_state`

Evidence must retain enough context to explain the result even if the live source later disappears.

## CRM Handoff

An optional link from an eligible opportunity to an existing CRM lead/opportunity record. The handoff stores `opportunity_id`, target record ID, eligibility reason, and created time; it does not duplicate the full CRM record.