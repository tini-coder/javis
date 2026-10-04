# LinkedIn Real Lead Scanner Quickstart

## Current behavior

LinkedIn scanning uses configured keywords and the authorized LinkedIn search
connector. The scanner keeps the observed LinkedIn profile URL, identity,
returned text, and retrieval time. A missing field remains empty; it is never
invented. No source URL field is required for LinkedIn.

## Operator checklist

- Configure keywords such as `công ty marketing` in the existing Social Lead
	Scanner channel configuration; leave source URLs empty for LinkedIn.
- Ensure the authorized `linkedin-scraper` MCP connector is configured and
	logged in before scanning.
- Review the lead row's `Nguồn đã xác minh` label and use `Xem nguồn` to open
	the observed LinkedIn URL.
- Treat `empty` as a successful search with no matching LinkedIn profiles.
- Treat `partial` as verified leads plus one or more source errors.
- Treat `failed` or `skipped` as no verified lead from the affected source.
- `Dữ liệu demo` rows are seeded dashboard examples, not newly observed leads.
- Run the deterministic scanner tests without LinkedIn credentials or network
	access.
