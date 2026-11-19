# Finance Tracker

Cross-platform, all-in-one personal finance tracker (Android, Linux, Windows, Mac).

## Planned modules

- `src/calculations.py` — SIP & lump-sum compounding math, portfolio simulation
- `src/ui/` — desktop widget dashboards (Tkinter / PyQt)
- `src/providers/` — market data integrations (live API keys later)
- `src/storage/` — persistence layer

## Current status

- [x] Step 1 — Core calculations (SIP + lump-sum compounding)
- [x] Step 2 — Cross-platform UI blueprint (Flet + `flet-charts` LineChart)
- [x] Step 3 — Market data provider setup (mock + yahoo, portfolio service)
- [ ] Step 4 — Open architecture / packaging

## Step 2 — architecture

- `main.py` — unified cross-platform entry point (`flet.run(main)`)
- `src/ui/dashboard.py` — Flet dashboard: stat cards, growth line chart, asset positions
- `src/models.py` — `AssetType` + `AssetPosition` (stock / crypto / real estate / savings)
- `src/calculations.py` — SIP/lump-sum math + `portfolio_summary`
- Run: `flet run` (desktop) or `flet run --platform android` etc. for mobile builds.
