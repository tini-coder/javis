---
name: marketing-metrics
description: Marketing and digital-product metrics - ads report, ROAS, CPA, break-even ROAS, CVR, CTR, AOV, EPC, LTV, profit, affiliate commission and margin, month-over-month comparison. Dùng cho "báo cáo ads tháng", "chỉ số quảng cáo", "chi phí mỗi đơn", "hoa hồng affiliate", "hòa vốn", "lời hay lỗ", "ROAS bao nhiêu".
---

## Instructions

Numbers come from the user's message. Never do the arithmetic yourself:
call `calc_marketing_metrics` (one metric per call, or `compare` for two periods).

1. Identify what is asked: a single metric, a monthly report, or "am I
   profitable". A report is several calls: `cpa`, `roas`, `aov`, then `compare`
   against the previous period if they gave one.
2. Ask for what is missing in ONE short question. For profit or break-even you
   need the margin (after payment fees, refunds, and affiliate commission).
   Do not assume a margin; if you offer an example, label it as an example.
3. Answer with the numbers first, then one line of reading: above or below
   break-even ROAS, what moved versus last period and the likely cause.
4. If `product_metrics` is available, `read` the product first to compare with
   last month. To save a month, call `append` WITHOUT confirm, show the proposed
   row, and call again with `confirm=true` only after the user says yes. Rows are
   never edited or deleted; a duplicate month/channel is refused.
5. Quote the formula from the tool result when the user asks "how".

## Reading the numbers

- ROAS above break-even ROAS (1 / margin) means the ads pay for themselves;
  below it, they lose money even if ROAS looks above 1.
- Fewer orders at a higher price is not a drop by itself: compare revenue
  and profit, not order count.
- Keep paid-ads orders and affiliate orders apart. Affiliate commission lowers
  the margin of those orders (`affiliate_net_margin`).
- Funnel leaks: low CTR is the ad, low CVR is the landing page or offer.

More definitions and the vault layout (Products / Affiliate / Experiments) are
in `references/`; copy-ready note templates are in `templates/`.

## Edge cases

| Situation | Do |
|---|---|
| Zero orders or zero spend | Say the metric is undefined; do not print 0 or infinity |
| Numbers look inconsistent (orders x price far from revenue) | Point it out and ask which is right |
| User asks for investment or tax advice | Stick to the marketing arithmetic |
| Currency not stated | Assume the user's own (VND for Vietnamese messages) and say nothing else |
