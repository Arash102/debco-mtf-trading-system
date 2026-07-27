"""Tests for OHLCV data-quality auditing."""

from datetime import timedelta

import pandas as pd

from debco_mtf.data.audit import audit_rate_frame
from debco_mtf.data.rates import rates_to_frame


def build_frame() -> pd.DataFrame:
    """Return a valid three-bar M15 frame."""

    rates = [
        {
            "time": 1_700_000_000 + index * 900,
            "open": 1.0,
            "high": 1.2,
            "low": 0.9,
            "close": 1.1,
            "tick_volume": 10,
            "spread": 2,
            "real_volume": 0,
        }
        for index in range(3)
    ]
    return rates_to_frame(
        rates,
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M15",
    )


def test_valid_frame_has_no_critical_issues() -> None:
    frame = build_frame()

    audit, gaps = audit_rate_frame(
        frame,
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M15",
    )

    assert audit.is_critical_valid is True
    assert audit.critical_issue_count == 0
    assert gaps.empty


def test_duplicate_timestamp_is_critical() -> None:
    frame = build_frame()
    duplicate = frame.iloc[[0]].copy()
    frame = pd.concat([frame, duplicate], ignore_index=True)

    audit, _ = audit_rate_frame(
        frame,
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M15",
    )

    assert audit.duplicate_time_count == 2
    assert audit.is_critical_valid is False


def test_gap_is_reported_but_not_critical() -> None:
    frame = build_frame()
    frame.loc[2, "time"] = frame.loc[1, "time"] + timedelta(minutes=30)

    audit, gaps = audit_rate_frame(
        frame,
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M15",
    )

    assert audit.gap_count == 1
    assert audit.is_critical_valid is True
    assert gaps.loc[0, "missing_bar_equivalents"] == 1.0


def test_invalid_ohlc_is_critical() -> None:
    frame = build_frame()
    frame.loc[1, "high"] = 0.8

    audit, _ = audit_rate_frame(
        frame,
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M15",
    )

    assert audit.invalid_ohlc_count == 1
    assert audit.is_critical_valid is False
