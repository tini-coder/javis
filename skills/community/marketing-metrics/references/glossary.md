# Marketing metrics glossary

| Metric | Formula | Reads as |
|---|---|---|
| CPA | spend / orders | cost to win one order |
| ROAS | revenue / spend | revenue per unit of ad spend |
| Break-even ROAS | 1 / margin | the ROAS where profit is zero |
| Profit | revenue x margin - spend - commission paid | what is left after ads |
| CTR | clicks / impressions | how well the ad earns the click |
| CPC | spend / clicks | price of a visit |
| CVR | orders / visitors | how well the page sells |
| AOV | revenue / orders | average order value |
| EPC | affiliate earnings / clicks | what 1 click is worth to an affiliate |
| Affiliate net margin | margin - commission rate | margin left on affiliate orders |
| LTV | AOV x purchases per customer (x margin) | value of a customer over time |
| Payback | CAC / monthly margin per customer | months to earn the acquisition cost back |

Margin is the share kept after payment fees, refunds, and (for affiliate
orders) commission. Digital products usually have a high gross margin, so a
low ROAS can still be profitable, but only compute it from a margin the user gave.

## Vault layout for a digital product

- `Products/<product>/` - offer, funnel, assets, monthly metrics, objections, testimonials
- `Affiliate/` - program terms, partners (EPC, CVR, refund rate), swipe kit, payouts
- `Experiments/` - one note per test: hypothesis, result, decision

Monthly: record spend, orders, revenue, CPA, ROAS, refunds, affiliate orders and
commission per product, then compare with the previous month.
