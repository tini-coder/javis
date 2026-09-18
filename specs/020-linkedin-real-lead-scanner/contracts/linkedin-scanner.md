# LinkedIn Scanner Contract

## Scanner Boundary

The LinkedIn adapter consumes configured keywords, authorized source descriptors, and a result limit. It returns normalized observed results or an explicit empty/error outcome.

Every returned result must satisfy:

- `channel_id` is `linkedin`.
- Content and identity fields come from the observed source.
- `post_url` or source metadata identifies the source that produced it.
- A stable external ID is preserved when the source provides one.
- Missing source fields are empty, not generated.
- The result is bounded by the requested limit.

## Failure Contract

The adapter or job must explicitly distinguish:

- empty: source was readable but no keyword matched;
- skipped: source was unsupported, unauthorized, private, blocked, or unavailable;
- partial: at least one verified source result was accepted and at least one source failed;
- failed: no verified result could be accepted because the job could not complete.

None of these outcomes may insert synthetic leads.

## Worker Contract

`channel_id=linkedin` selects only the LinkedIn adapter. An unknown or unavailable adapter produces an error; it never selects Facebook or another channel. The worker may run existing scoring/contact enrichment only after source validation and must preserve provenance when persisting the lead.

## UI Contract

The scan view must show the verified result count and the job outcome. For a source failure or partial result, it must expose a human-readable reason and must not display a generated lead row as if it came from LinkedIn.
