# Research: LinkedIn Real Lead Scanner

## Decision: Add an explicit LinkedIn adapter and registry entry

The worker currently maps known channels through `SCANNER_REGISTRY` but defaults unknown channels to `FacebookScanner`. That behavior is unsafe for LinkedIn because it can return Facebook-shaped data with a LinkedIn request. LinkedIn must have an explicit adapter entry, and an absent/unsupported adapter must fail closed.

**Alternatives considered**: Keep the fallback and special-case LinkedIn in the UI; rejected because API callers and future channels would still be able to receive the wrong platform's data.

## Decision: Treat provenance as a required result contract

`RawLead` already has `post_url` and `raw_metadata`, while `social_leads` stores external IDs, author identity, content, and scan timestamps. The adapter should populate these from observed source data and preserve the source descriptor, canonical URL, matched keyword, retrieval time, and source type in metadata. Missing source fields remain empty rather than inferred.

**Alternatives considered**: Generate deterministic IDs from keyword/name text; rejected because a stable-looking ID is not evidence that the source result exists.

## Decision: Separate observed facts from AI enrichment

The existing worker applies contact extraction and intent scoring after scanning. This is useful for CRM ranking, but generated intent reasons and extracted contact values cannot become source facts. The plan therefore keeps observed content/identity immutable and labels enrichment separately in the existing lead fields or metadata.

**Alternatives considered**: Require the adapter to provide every enriched field; rejected because it duplicates the existing pipeline and encourages guessing when the source omits data.

## Decision: Use fixture-injected access for deterministic tests

LinkedIn access is variable and may require authorization. Tests must inject HTML/JSON fixtures or a fetcher and verify exact source-to-result mapping without network access, credentials, or CAPTCHA handling.

**Alternatives considered**: Live integration tests; rejected because they are non-deterministic, require secrets, and cannot prove no-fabrication reliably.

## Decision: Make demo LinkedIn records visibly non-live

The database seeds LinkedIn records for dashboard demonstrations even though no LinkedIn scanner currently exists. Those rows must carry a demo/unverified distinction or be excluded from the live result view, otherwise operators cannot tell seeded content from observed content.

**Alternatives considered**: Delete all existing seed rows silently; rejected because it destroys demo usability and would be unsafe for existing local data.
