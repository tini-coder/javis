---
name: affiliate-tracking
description: Affiliate cho IT/AI - chọn chương trình, so hoa hồng và cookie, gắn link vào nội dung và lead, báo cáo link nào ra tiền. Dùng cho "chương trình affiliate", "hoa hồng", "cookie bao nhiêu ngày", "link nào hiệu quả", "EPC", "gắn link vào video", "affiliate report".
---

## Instructions

Everything goes through the `affiliate` tool (needs TINI_AFFILIATE=1). Never
quote clicks, earnings or commission from memory: read them with `report`.

0. If the user has a PartnerStack account, `sync` first: it imports their
   programs (joined / pending), commission terms and partner links. It never
   imports clicks or earnings; those still come from `record`.
1. Choose a program: `search` the PartnerStack marketplace (prefer recurring
   commission for software people pay for monthly). Cookie days are not in that
   data: never state one; ask the user or have them read the program page. If
   `search` errors (no key), use `search_web` and say the figures come from web
   snippets. Show 3 at most, with commission and the offer wording. Tell the
   user to confirm terms on the program's own page before joining.
2. Save the one they pick with `track` (status watching, then joined once they
   have signed up). Terms the directory lacks are entered by hand, only as given.
3. Each link we publish gets `link`: a short label, the url, `content_ref` (the
   video or post it sits in), and `lead_id` when it was sent to a specific lead
   from `list_leads`. Re-using a label updates it.
4. Numbers arrive monthly from the user: `record` clicks, conversions, earnings
   for that month. It replaces the month, so confirm before overwriting.
5. `report` then read it in one breath: best and worst link by EPC, which
   content brings clicks that do not convert (traffic fit), and any joined
   program with no link yet. Use `calc_marketing_metrics` for anything beyond
   CVR and EPC (profit needs margin; ask, do not assume).
6. Say plainly when the sample is too small to judge (a handful of clicks).
