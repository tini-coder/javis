# TikTok Keyword Search Quickstart

This feature requires an approved TikTok Research Tools project. A normal TikTok developer account is not sufficient.

Set the token in the environment before starting the dashboard:

```bash
export TIKTOK_RESEARCH_ACCESS_TOKEN="<approved-project-access-token>"
```

The default endpoint is `https://open.tiktokapis.com/v2/research/video/query/`.
The scanner searches the most recent 30-day query window, is bounded by the
configured job limit, and keeps the provider's video ID, share URL, username,
description, and retrieval timestamp.

Setup must document:

- how to obtain and refresh a Research API access token;
- the environment variables used for the token/provider;
- how to configure keywords without source URLs;
- that Research API video data is archived and may lag current TikTok content;
- quota and scope/approval failure meanings;
- how to run fixture tests without TikTok credentials.
