"""Record one daily portfolio snapshot from refreshed position views.

Service-layer only: never imports ui/. Snapshots are a history of complete,
fully-priced portfolios; stale or partially-priced runs are skipped so the
chart built later (5c) never renders a misleading dip.
"""

import logging
from datetime import date

from src.calculations import MONEY, ROUNDING
from src.services.summary import summarize

logger = logging.getLogger(__name__)


def record_daily_snapshot(views: list, repo, today: date) -> str:
    """Persist the portfolio total for ``today`` when the data is complete.

    Returns an outcome name:
    - "skipped_no_positions": nothing to record.
    - "skipped_incomplete": any excluded (unavailable) or stale price; the
      snapshot must never be built from stale or missing prices.
    - "saved_new" / "saved_updated": the quantized total was upserted.

    Only the outcome name is logged: no values, no ticker symbols.
    """
    if not views:
        logger.info("daily snapshot: %s", "skipped_no_positions")
        return "skipped_no_positions"

    summary = summarize(views)
    if summary.excluded_count > 0 or summary.includes_stale:
        logger.info("daily snapshot: %s", "skipped_incomplete")
        return "skipped_incomplete"

    value = summary.total_value.quantize(MONEY, rounding=ROUNDING)
    outcome = repo.upsert_day(today.isoformat(), value)
    name = "saved_new" if outcome == "inserted" else "saved_updated"
    logger.info("daily snapshot: %s", name)
    return name
