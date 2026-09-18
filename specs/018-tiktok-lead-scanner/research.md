# Research: TikTok Lead Scanner

## Decision: Reuse the existing browser-scanner boundary

The Facebook scanner already establishes the repository's public-page scanning
pattern with Crawlee and Playwright. TikTok should use the same optional browser
extra and the same `BaseSocialScanner.scan_channel` contract rather than adding
an API client or a second ingestion path.

## Decision: Keep the worker unchanged unless validation exposes a gap

The worker already maps `tiktok` to `TikTokScanner`, runs scoring/contact
extraction, deduplicates by channel and external post ID, and persists through
the existing CRM tables. The smallest implementation is therefore localized to
the adapter and tests.

## Decision: Public sources only

TikTok login, private content, account automation, and CAPTCHA bypassing create
security, policy, and reliability risk. The first release accepts public source
URLs and reports blocked/login-required sources instead of fabricating sample
results.

## Alternatives considered

- **TikTok API integration**: rejected for the first release because it requires
  separate app credentials, scopes, review, and a new connector surface.
- **Keep sample data**: rejected because it makes the CRM report false leads.
- **LinkedIn first**: rejected because no LinkedIn scanner or connector exists in
  the current repository, so its scope would be larger and less testable.