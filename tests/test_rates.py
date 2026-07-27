"""Tests for rate conversion and causal time-window filtering."""

from datetime import datetime, timezone

import pandas as pd

from debco_mtf.data.rates import (
    filter_closed_bars,
    filter_complete_window,
    rates_to_frame,
)


def sample_rates() -> list[dict[str, float | int]]:
    """Return four synthetic five-minute MT5 bars."""

    return [
        {
            "time": 1_700_000_000 + index * 300,
            "open": 1.0,
            "high": 1.2,
            "low": 0.9,
            "close": 1.1,
            "tick_volume": 10,
            "spread": 2,
            "real_volume": 0,
        }
        for index in range(4)
    ]


def test_rates_are_converted_to_utc_frame() -> None:
    frame = rates_to_frame(
        sample_rates(),
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M5",
    )

    assert str(frame["time"].dtype) == "datetime64[ns, UTC]"
    assert frame["canonical_symbol"].eq("EURUSD").all()
    assert frame["timeframe"].eq("M5").all()


def test_incomplete_last_bar_is_removed() -> None:
    frame = rates_to_frame(
        sample_rates(),
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M5",
    )
    third_open = frame.loc[2, "time"]

    filtered = filter_closed_bars(
        frame,
        timeframe="M5",
        now_utc=third_open + pd.Timedelta("5min"),
    )

    assert len(filtered) == 3


def test_only_fully_contained_bars_remain() -> None:
    frame = rates_to_frame(
        sample_rates(),
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M5",
    )
    start = frame.loc[1, "time"]
    end_exclusive = frame.loc[3, "time"]

    filtered = filter_complete_window(
        frame,
        timeframe="M5",
        start_utc=start,
        end_exclusive_utc=end_exclusive,
    )

    assert filtered["time"].tolist() == [
        frame.loc[1, "time"],
        frame.loc[2, "time"],
    ]


def test_naive_now_is_interpreted_as_utc() -> None:
    frame = rates_to_frame(
        sample_rates(),
        canonical_symbol="EURUSD",
        mt5_symbol="EURUSD",
        timeframe="M5",
    )
    now = datetime.fromtimestamp(
        int(frame.loc[1, "time"].timestamp()) + 300,
        tz=timezone.utc,
    ).replace(tzinfo=None)

    filtered = filter_closed_bars(
        frame,
        timeframe="M5",
        now_utc=now,
    )

    assert len(filtered) == 2
