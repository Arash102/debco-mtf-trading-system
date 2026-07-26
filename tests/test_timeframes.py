"""Tests for MetaTrader 5 timeframe resolution."""

import MetaTrader5 as mt5
import pytest

from debco_mtf.data.timeframes import resolve_mt5_timeframe, timeframe_seconds


def test_timeframe_constants_are_resolved() -> None:
    assert resolve_mt5_timeframe("M5") == mt5.TIMEFRAME_M5
    assert resolve_mt5_timeframe("M15") == mt5.TIMEFRAME_M15
    assert resolve_mt5_timeframe("H1") == mt5.TIMEFRAME_H1


def test_timeframe_seconds_are_correct() -> None:
    assert timeframe_seconds("M5") == 300
    assert timeframe_seconds("M15") == 900
    assert timeframe_seconds("H1") == 3600


def test_invalid_timeframe_is_rejected() -> None:
    with pytest.raises(ValueError):
        resolve_mt5_timeframe("M30")
