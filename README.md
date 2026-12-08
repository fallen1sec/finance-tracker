# Finance Tracker

A private, local-first portfolio tracker for Indian investors. It tracks stocks and crypto with live prices, shows totals and simple charts, and keeps everything in a SQLite file on your own computer.

It never asks for bank logins, never sends your holdings anywhere, and never tells you what to buy or sell. It is a tracker and explainer, not investment advice.

![Dashboard in demo mode](docs/screenshot.png)

## What it does

- Add, edit and delete stock and crypto holdings (symbol, quantity, amount invested).
- Fetches live prices from Yahoo Finance and shows value and profit/loss per holding and in total.
- Shows an allocation donut and a P&L bar chart.
- Shows when a price is stale or unavailable instead of hiding it. Holdings without a price are left out of the totals, and the dashboard says how many.
- Verifies a symbol has an INR price before saving it, so a typo or a USD ticker is refused up front.
- Records one portfolio snapshot per day in the local database (not charted yet).

## Run it

Requires Python 3.12. Developed and tested on Linux only.

```
git clone https://github.com/fallen1sec/finance-tracker.git
cd finance-tracker
python3.12 -m venv .venv
source .venv/bin/activate        # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
python main.py --demo            # safe sample data in a temporary folder
python main.py                   # your own data
```

The first launch downloads the Flet desktop client (a few minutes, one time). Demo mode uses a temporary database and config and never touches your real data. `--mock` uses fake random prices and is for development only.

Your data lives in `~/.local/share/finance-tracker/`. Back up `finance_tracker.db` if you care about it.

## Tests

```
python -m pytest
```

The suite makes no network calls.

## Known limits

- **Prices come from Yahoo Finance through the unofficial `yfinance` library.** It can break or be rate-limited without notice.
- **"as of HH:MM" is the time the app fetched the price, not the time of the last trade.** On a weekend you see the last close stamped with the current time.
- **Prices load at startup and are cached for 15 minutes.** There is no refresh button yet.
- **INR only.** Symbols must end in `.NS`, `.BO` or `-INR`. Prices in other currencies are skipped, never converted.
- **One lot per symbol.** Buying the same stock twice means editing the quantity and amount by hand.
- **Real estate and savings** appear in the demo, but the forms only add stocks and crypto for now.
- **No bank connection and no automatic import.** You enter your holdings yourself.

## How it is built

- UI: [Flet](https://flet.dev) with flet-charts.
- Storage: SQLite with versioned migrations and automatic backups. Money is stored as integer paise or exact decimal text, never floats.
- All money maths uses Python `Decimal`. Floats exist only in the chart adapter.
- Layers: `providers/` (market data) → `storage/` (database, price cache) → `services/` (portfolio logic, no UI) → `ui/` (all display wording).

## License

MIT. See `LICENSE`.
