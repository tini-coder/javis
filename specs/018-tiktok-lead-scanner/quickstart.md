# TikTok Lead Scanner Quickstart

## Deterministic validation

```bash
uv run pytest -q tests/test_social_leads.py
```

Expected result: existing Facebook/Threads coverage remains green and the TikTok
fixture tests prove keyword filtering, normalization, limits, source errors,
scoring, and deduplication without network access.

## Manual validation

1. Install the optional browser stack already used by the social scanner.
2. Open `#crm/scan` and configure the TikTok channel with a public source URL
   and a distinctive keyword.
3. Click `Quét ngay` for TikTok.
4. Confirm the job reports success, zero results, or an explicit source failure.
5. Open the TikTok lead list and confirm source URL, content, author, intent,
   and extracted contact fields.

## Safety check

Use only public URLs. Do not provide TikTok credentials or attempt to bypass a
login wall, CAPTCHA, rate limit, or private-content restriction.