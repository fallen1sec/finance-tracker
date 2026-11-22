"""Tests for YahooFinanceProvider using an injected fake yfinance module."""

import sys
from decimal import Decimal
from types import ModuleType

import pytest

from src.errors import ProviderError
from src.providers.yahoo import YahooFinanceProvider


def _install_fake_yfinance(monkeypatch, tickers):
    """Inject a fake ``yfinance`` module into ``sys.modules``.

    ``tickers`` maps symbol -> fast_info dict, or an Exception instance
    raised when ``yf.Ticker(symbol)`` is called.
    """
    fake = ModuleType("yfinance")

    def _ticker(symbol):
        entry = tickers[symbol]
        if isinstance(entry, Exception):
            raise entry

        class _FakeTicker:
            @property
            def fast_info(self):
                return entry

        return _FakeTicker()

    fake.Ticker = _ticker
    monkeypatch.setitem(sys.modules, "yfinance", fake)


def test_yahoo_inr_accepted(monkeypatch):
    _install_fake_yfinance(
        monkeypatch,
        {
            "RELIANCE.NS": {
                "currency": "INR",
                "lastPrice": "2450.50",
                "previousClose": "2400.00",
            },
        },
    )
    quotes = YahooFinanceProvider().get_quotes(["RELIANCE.NS"])
    assert quotes["RELIANCE.NS"].price == Decimal("2450.50")


def test_yahoo_non_inr_skipped(monkeypatch):
    _install_fake_yfinance(
        monkeypatch,
        {
            "BTC-USD": {
                "currency": "USD",
                "lastPrice": "1234.56",
                "previousClose": "1200.00",
            },
        },
    )
    assert YahooFinanceProvider().get_quotes(["BTC-USD"]) == {}


def test_yahoo_zero_price_skipped(monkeypatch):
    _install_fake_yfinance(
        monkeypatch,
        {
            "SOMETHING.NS": {
                "currency": "INR",
                "lastPrice": "0",
                "previousClose": "10.00",
            },
        },
    )
    assert YahooFinanceProvider().get_quotes(["SOMETHING.NS"]) == {}


def test_yahoo_exception_raises_provider_error(monkeypatch):
    _install_fake_yfinance(
        monkeypatch,
        {
            "BROKEN.NS": RuntimeError("network down"),
        },
    )
    with pytest.raises(ProviderError):
        YahooFinanceProvider().get_quotes(["BROKEN.NS"])
