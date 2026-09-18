# Facebook Group Scanner Contract

## Navigation

The dashboard exposes a `Facebook` item directly under `SOCIAL` and opens the dedicated Group scanner page.

## Session

The page can check the local browser session. A scan requires a `READY` session; `LOGIN_REQUIRED`, `BLOCKED`, and `ERROR` states prevent scanning and show guidance.

## Scan Request

A request contains exactly one validated Facebook Group URL, normalized keywords, and bounded page/comment limits. Credentials and cookies are never part of the request payload.

## Accepted Comment

An accepted record must have:

- real `comment_id` or another stable source identifier;
- observed comment content;
- Facebook Group/post/comment source evidence;
- `channel_id="facebook"` and `source_type="COMMENT"`.

Missing identity/evidence means skipped, never generated.

## Job Outcomes

- `COMPLETED`: source was readable; zero or more verified comments accepted.
- `PARTIAL`: some verified comments accepted and one or more pages/comments failed validation or access.
- `FAILED`: session/source/access prevented a trustworthy scan.

A blocked or unauthenticated source must never appear as successful empty data.
