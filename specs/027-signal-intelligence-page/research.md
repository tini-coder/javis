# Research: Signal Intelligence Page

## Decision: Extend the existing local dashboard

**Rationale**: The repository already serves a static dashboard from `tini/ops/dashboard.py`, routes CRM sub-pages through `tini/ops/static/js/main.js`, and renders them in `tini/ops/static/js/views.js`. A new route under the existing CRM shell minimizes risk and preserves the current auth, refresh, navigation, and responsive styling behavior.

**Alternatives considered**: A new frontend application or dashboard framework was rejected because it would duplicate the existing page shell and add a default dependency without increasing user value.

## Decision: Keep source collection outside the page

**Rationale**: Existing social scanners and future connectors have different access, rate-limit, and provenance concerns. The page should consume canonical observations and disclose actual source coverage. This preserves the boundary in the feature spec: do not rebuild Google Trends, social platforms, or crawling infrastructure.

**Alternatives considered**: Letting the browser call each source directly was rejected because it would leak connector logic into the UI, make permissions inconsistent, and make partial failure hard to represent.

## Decision: Use local SQLite for the first persistence model

**Rationale**: The project already stores local runtime state in SQLite under `.tini/`, and the target is one authenticated local operator. SQLite supports research history, provenance, retryable runs, and saved actions without a new service.

**Alternatives considered**: PostgreSQL plus a vector database was rejected for this page milestone because it violates the project's local-first and dependency constraints before scale requires it.

## Decision: Expose score components and rationale

**Rationale**: The product promise depends on trust. Demand, intent, trend, competition, monetization, confidence, and evidence must remain inspectable. A single unexplained score would make the page look like a raw LLM opinion and would fail the provenance requirements.

**Alternatives considered**: A single high/medium/low label was rejected because it cannot distinguish rising awareness from purchase intent or explain why two clusters rank differently.

## Decision: Deterministic first-pass deduplication with explicit limits

**Rationale**: Exact canonical URL/source identifiers and normalized content fingerprints are testable offline and prevent obvious inflation. Semantic clustering can be introduced behind the same domain contract later, but the UI must not claim it exists when the first implementation only has deterministic matching.

**Alternatives considered**: Making embeddings mandatory for the first page was rejected because it adds operational cost and an opaque failure mode to a feature that can demonstrate value with seeded canonical data.

## Decision: Persist partial research results and source limitations

**Rationale**: One unavailable connector should not erase successful evidence. A run therefore has explicit `partial` and `failed` states, per-source outcomes, and a retry path. The page can remain useful while being honest about coverage.

**Alternatives considered**: All-or-nothing runs were rejected because they hide useful results and make unreliable external sources the availability boundary for the whole page.

## Decision: Actions are explicit, linked records

**Rationale**: Content ideas, product matches, and CRM handoffs need provenance and should be distinguishable from system interpretation. Saving an action creates a record linked to the cluster and evidence rather than silently publishing, enrolling, or messaging.

**Alternatives considered**: Automatic publishing or outreach was rejected because the spec requires explicit user action and the repository does not yet define a safe autonomous monetization workflow.