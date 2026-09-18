# Research: Facebook Group Comment Scanner

## Decision: Use an authenticated local browser session for the MVP

The current Facebook integration is already shaped around Crawlee/Playwright. A local persistent browser profile can read only what the operator's logged-in account can see, which fits an owned or authorized Group and avoids storing credentials in Tini.

**Alternatives considered**:

- **Graph API**: not selected for the MVP because Group content/comment access depends on Meta permissions and app review that are not guaranteed by Group ownership.
- **Unauthenticated public scraping**: rejected because private/visible-to-member content would be missed and results would not represent the operator's real access.
- **Generated/sample fallback**: rejected because it makes CRM leads false.

## Decision: Real comment identity is a hard acceptance gate

The existing Facebook adapter currently uses random external IDs when extracting DOM content. This feature must replace that behavior for Group comments: an extracted comment is accepted only when a real `comment_id` or stable source identifier and a source URL/evidence are available.

**Alternatives considered**: Hashing author/text into a synthetic ID; rejected because it looks stable but is not a Facebook source identity and can merge unrelated comments.

## Decision: Treat access failures as non-success outcomes

Login walls, CAPTCHA, permission blocks, selector failures, and expired sessions must be visible as failed or partial jobs, not successful empty results. This prevents an account/session problem from looking like the Group has no leads.

## Decision: Keep the page separate from the existing multi-channel card view

The requested `Facebook` page gets its own hash route under `SOCIAL`, while the existing scanner view can remain as an overview. This gives the Group workflow room for session status, evidence details, and job diagnostics without overloading the existing channel card.
