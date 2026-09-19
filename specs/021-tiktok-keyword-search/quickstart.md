# TikTok Keyword Search Quickstart

This feature uses the optional `social-scan` extra and a dedicated Playwright
browser profile. It does not require a TikTok Research API project or token.

Install the extra and set an optional profile directory before starting the dashboard:

```bash
uv pip install -e '.[social-scan]'
export TINI_TIKTOK_USER_DATA_DIR=".tini/tiktok-profile"
```

The scanner searches public TikTok result pages, is bounded by the configured
job limit, and keeps the observed video ID, URL, username, description, and
retrieval timestamp. If TikTok requests a login or CAPTCHA, open the dedicated
profile, resolve it yourself, and start a new scan. Tini does not bypass it.

Setup must document:

- how to configure keywords without source URLs;
- that TikTok page markup and available public results may change;
- login wall, CAPTCHA, and browser failure meanings;
- how to run fixture tests without TikTok credentials.
