"""Core financial mathematics for the Finance Tracker.

Handles SIP (Systematic Investment Plan) and lump-sum compounding math,
plus portfolio aggregation across asset positions.

All monetary values use major currency units (e.g. INR for the current
Nippon Large Cap Fund example) and are represented with :class:`decimal.Decimal`
to avoid binary floating-point rounding errors.
"""

from decimal import Decimal, ROUND_HALF_UP

from src.errors import FinanceTrackerError, raise_if_negative
from src.models import AssetPosition, AssetType

#: Quantize monetary values to two decimal places.
MONEY = Decimal("0.01")
ROUNDING = ROUND_HALF_UP

DEFAULT_MONTHLY_INVESTMENT = Decimal("2500.00")  # e.g. Nippon Large Cap Fund SIP
DEFAULT_ANNUAL_GROWTH_RATE = Decimal("0.155")  # assumed annual growth ~15-16%
DEFAULT_INVESTMENT_TERM_MONTHS = 36  # 3 years


def _monthly_rate(annual_rate: Decimal) -> Decimal:
    """Convert an annual growth rate to a monthly rate."""
    raise_if_negative(annual_rate, "annual_rate")
    return annual_rate / 12


def _quantize(value: Decimal) -> Decimal:
    """Round a monetary value to two decimal places."""
    return value.quantize(MONEY, rounding=ROUNDING)


def sip_future_value(monthly_investment: Decimal, annual_rate: Decimal, months: int) -> Decimal:
    """Future value of a Systematic Investment Plan (SIP).

    Monthly contribution compounded monthly, contributions applied at the
    end of each period (ordinary annuity):

        FV = P * ((1 + r)^n - 1) / r

    Args:
        monthly_investment: Contribution per month (P).
        annual_rate: Assumed annual growth rate (e.g. Decimal('0.155') for 15.5%).
        months: Number of compounding periods (e.g. 36 for 3 years).

    Returns:
        Rounded future value.
    """
    if months <= 0:
        return Decimal("0")
    raise_if_negative(monthly_investment, "monthly_investment")
    raise_if_negative(annual_rate, "annual_rate")
    r = _monthly_rate(annual_rate)
    if r == 0:
        return _quantize(monthly_investment * months)
    fv = monthly_investment * ((1 + r) ** months - 1) / r
    return _quantize(fv)


def lump_sum_future_value(principal: Decimal, annual_rate: Decimal, periods: int) -> Decimal:
    """Future value of a lump-sum investment compounded over `periods`.

        FV = P * (1 + r)^n   where r = annual_rate / 12
    """
    if periods <= 0:
        return principal
    raise_if_negative(principal, "principal")
    raise_if_negative(annual_rate, "annual_rate")
    r = _monthly_rate(annual_rate)
    return _quantize(principal * (1 + r) ** periods)


def simulate_sip(
    monthly_investment: Decimal,
    annual_rate: Decimal,
    months: int,
    start_balance: Decimal = Decimal("0"),
) -> list[dict]:
    """Simulate SIP balance month by month.

    Contributions are applied at the end of each period, after growth.

    Returns:
        List of snapshots: [{\"month\": int, \"balance\": Decimal}, ...]
    """
    raise_if_negative(monthly_investment, "monthly_investment")
    raise_if_negative(start_balance, "start_balance")
    raise_if_negative(annual_rate, "annual_rate")
    r = _monthly_rate(annual_rate)
    balance = start_balance
    snapshots: list[dict] = []
    for month in range(1, months + 1):
        balance = balance * (1 + r) + monthly_investment
        snapshots.append({"month": month, "balance": _quantize(balance)})
    return snapshots


def portfolio_summary(positions: list[AssetPosition]) -> dict:
    """Aggregate invested amounts, current values and P&L across positions."""
    total_invested = sum(p.invested_amount for p in positions)
    total_value = sum(p.latest_value for p in positions)
    return {
        "positions": list(positions),
        "total_invested": total_invested,
        "total_value": total_value,
        "total_pnl": total_value - total_invested,
    }


def portfolio_value_by_type(positions: list[AssetPosition], asset_type: AssetType) -> Decimal:
    """Current aggregated value of positions of a single asset type."""
    return sum(
        (p.latest_value for p in positions if p.asset_type == asset_type),
        Decimal("0"),
    )


def simulate_lump_sum(
    principal: Decimal,
    annual_rate: Decimal,
    months: int,
    start_balance: Decimal = Decimal("0"),
) -> list[dict]:
    """Simulate lump-sum balance growth month by month.

    Returns:
        List of snapshots: [{\"month\": int, \"balance\": Decimal}, ...]
    """
    raise_if_negative(principal, "principal")
    raise_if_negative(start_balance, "start_balance")
    raise_if_negative(annual_rate, "annual_rate")
    r = _monthly_rate(annual_rate)
    balance = start_balance + principal
    snapshots: list[dict] = []
    for month in range(1, months + 1):
        balance = balance * (1 + r)
        snapshots.append({"month": month, "balance": _quantize(balance)})
    return snapshots
