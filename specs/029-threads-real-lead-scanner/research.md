# Research: Threads Real Lead Scanner

## Decision: Replace synthetic generation with an explicit provider boundary

**Rationale**: The current `ThreadsScanner` creates sample names, contacts, IDs, URLs, text, and timestamps. No implementation can claim accuracy while those values are generated. An injected provider/browser adapter makes observed input testable and lets production fail clearly when no authorized provider is configured.

**Alternatives considered**: Keeping templates as a fallback was rejected because it makes an unavailable scan look successful and pollutes CRM data with fabricated leads. Blind HTML scraping without a source contract was rejected because it cannot guarantee stable identity or authorized access.

## Decision: Require source identity and provenance before persistence

**Rationale**: CRM deduplication and source verification require a real post/reply identity. A source URL or stable reference, observed content, retrieval time, and provider context allow operators to inspect the result and distinguish source facts from AI enrichment.

**Alternatives considered**: Deriving IDs from author/text/index was rejected because it is unstable, collision-prone, and not a Threads identity.

## Decision: Reuse the existing worker and RawLead pipeline

**Rationale**: The worker already owns bounded jobs, shared scoring, deduplication, CRM persistence, and scan status. Keeping these responsibilities avoids a second persistence path and preserves behavior across channels.

**Alternatives considered**: A separate Threads database/table was rejected because it would duplicate CRM behavior and increase provenance drift.

## Decision: Fail closed on unavailable access and malformed records

**Rationale**: Empty results are only honest when the provider completed successfully. Login walls, CAPTCHA, rate limits, timeouts, connector absence, and invalid records must be visible as failure/partial outcomes.

**Alternatives considered**: Returning zero leads with `COMPLETED` for provider failure was rejected because it hides the difference between no demand and no access.
