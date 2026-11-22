"""Pytest path setup for the Finance Tracker test suite.

Also includes an autouse guard that fails any test if the real
``yfinance.Ticker`` is created. Tests that exercise the Yahoo provider
inject a fake ``yfinance`` module into ``sys.modules`` before calling
``get_quotes``; since the provider imports lazily, the fake is picked up
and the guard never fires.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def _no_real_yfinance(monkeypatch):
    """Fail the test if the real yfinance Ticker is created.

    Exemption: yahoo tests inject a fake ``yfinance`` module into
    ``sys.modules``; the lazy ``import yfinance`` in ``YahooFinanceProvider``
    then returns the fake, so the real ``Ticker`` is never called.
    """
    try:
        import yfinance
    except ImportError:
        return

    def _blocked(*args, **kwargs):
        pytest.fail(
            "real yfinance.Ticker created; tests must inject a fake yfinance module"
        )

    monkeypatch.setattr(yfinance, "Ticker", _blocked)
