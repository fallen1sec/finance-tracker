Deferred Ideas:

- Per-asset-type price TTL (mutual fund NAVs update daily, so a 15-minute TTL shows them stale all day)
- Market-closed indicator (needs NSE holiday and timezone logic)
- Desktop widget
- PWA
- Capital gains/tax (STCG/LTCG)
- XIRR for SIPs
- Mutual fund overlap analysis
- id is currently used as the ticker symbol, so one position per symbol; revisit when supporting multiple lots
- Refresh button (prices only update at startup)
- Growth chart from daily snapshots (needs a few days of real data; deposits must not look like growth, so track invested amount too)
- Weighted-average lots for repeat purchases of the same symbol
- Real estate and savings add/edit forms (generated ids, no price check)
- Spending import from a bank statement CSV, with category charts
- Markdown export of holdings and snapshots
- Quantize provider prices at the provider boundary
- Cosmetic: green N/A, chart left-axis scale, dead variables in _position_row, raise-from-None in verify_and_add_holding
