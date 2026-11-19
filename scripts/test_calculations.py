"""Step 1 verification: SIP and lump-sum compounding math."""

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.calculations import (  # noqa: E402
    DEFAULT_ANNUAL_GROWTH_RATE,
    DEFAULT_INVESTMENT_TERM_MONTHS,
    DEFAULT_MONTHLY_INVESTMENT,
    lump_sum_future_value,
    sip_future_value,
    simulate_lump_sum,
    simulate_sip,
)


def approx_equal(actual: Decimal, expected: Decimal, tolerance: Decimal = Decimal("0.05")) -> bool:
    return abs(actual - expected) <= tolerance


def main() -> None:
    # SIP: ₹2,500/month for 3 years at assumed ~15.5% annual growth
    sip_fv = sip_future_value(DEFAULT_MONTHLY_INVESTMENT, DEFAULT_ANNUAL_GROWTH_RATE, DEFAULT_INVESTMENT_TERM_MONTHS)
    total_invested_sip = DEFAULT_MONTHLY_INVESTMENT * DEFAULT_INVESTMENT_TERM_MONTHS
    sip_interest = sip_fv - total_invested_sip

    sip_snapshots = simulate_sip(
        DEFAULT_MONTHLY_INVESTMENT, DEFAULT_ANNUAL_GROWTH_RATE, DEFAULT_INVESTMENT_TERM_MONTHS
    )
    final_sip_balance = sip_snapshots[-1]["balance"]

    # Lump sum: single principal, same term and assumed rate
    lump_principal = Decimal("10000")
    lump_fv = lump_sum_future_value(lump_principal, DEFAULT_ANNUAL_GROWTH_RATE, DEFAULT_INVESTMENT_TERM_MONTHS)
    lump_snapshots = simulate_lump_sum(lump_principal, DEFAULT_ANNUAL_GROWTH_RATE, DEFAULT_INVESTMENT_TERM_MONTHS)
    final_lump_balance = lump_snapshots[-1]["balance"]

    print(f"SIP future value (₹{DEFAULT_MONTHLY_INVESTMENT:,.0f}/mo x {DEFAULT_INVESTMENT_TERM_MONTHS // 12} yrs @ {DEFAULT_ANNUAL_GROWTH_RATE:.1%}): ₹{sip_fv:,.2f}")
    print(f"SIP total invested:            ₹{total_invested_sip:,.2f}")
    print(f"SIP interest earned:           ₹{sip_interest:,.2f}")
    print(f"SIP final simulated balance:  ₹{final_sip_balance:,.2f}")
    print(f"Lump-sum future value (₹{lump_principal:,.0f} @ {DEFAULT_ANNUAL_GROWTH_RATE:.1%}): ₹{lump_fv:,.2f}")
    print(f"Lump-sum final simulated balance: ₹{final_lump_balance:,.2f}")

    # Consistency checks between closed-form FV and simulation
    assert approx_equal(final_sip_balance, sip_fv), "SIP simulation final balance does not match SIP future value"
    assert approx_equal(final_lump_balance, lump_fv), "Lump-sum simulation final balance does not match lump-sum FV"

    # Sanity checks for the sample Nippon Large Cap Fund scenario
    assert sip_fv > total_invested_sip, "SIP should have earned interest"
    assert sip_fv < 130_000, "SIP of ₹2,500/mo for 3y at 15.5% should stay under ₹130k"

    print("\nStep 1 verification passed: SIP and lump-sum math are consistent.")


if __name__ == "__main__":
    main()
