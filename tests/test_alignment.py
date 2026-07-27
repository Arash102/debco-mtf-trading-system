"""Tests for causal completed-bar component alignment."""

import pandas as pd

from debco_mtf.data.alignment import align_component_close


def make_frame(
    times: list[str],
    closes: list[float],
) -> pd.DataFrame:
    """Create a minimal UTC rate frame."""

    return pd.DataFrame(
        {
            "time": pd.to_datetime(times, utc=True),
            "close": closes,
        }
    )


def test_same_bar_component_is_fresh() -> None:
    target = make_frame(
        ["2026-01-01 10:00"],
        [1.0],
    )
    component = make_frame(
        ["2026-01-01 10:00"],
        [2.0],
    )

    aligned = align_component_close(
        target,
        component,
        component_symbol="USDJPY",
        timeframe="M15",
        tolerance_bars=1,
    )

    assert aligned.loc[0, "USDJPY_close"] == 2.0
    assert bool(aligned.loc[0, "USDJPY_available"]) is True
    assert bool(aligned.loc[0, "USDJPY_fresh"]) is True
    assert aligned.loc[0, "USDJPY_age_seconds"] == 0.0


def test_previous_completed_bar_is_allowed_within_tolerance() -> None:
    target = make_frame(
        ["2026-01-01 10:15"],
        [1.0],
    )
    component = make_frame(
        ["2026-01-01 10:00"],
        [2.0],
    )

    aligned = align_component_close(
        target,
        component,
        component_symbol="USDJPY",
        timeframe="M15",
        tolerance_bars=1,
    )

    assert bool(aligned.loc[0, "USDJPY_available"]) is True
    assert bool(aligned.loc[0, "USDJPY_fresh"]) is False
    assert aligned.loc[0, "USDJPY_age_seconds"] == 900.0


def test_component_outside_tolerance_is_unavailable() -> None:
    target = make_frame(
        ["2026-01-01 10:30"],
        [1.0],
    )
    component = make_frame(
        ["2026-01-01 10:00"],
        [2.0],
    )

    aligned = align_component_close(
        target,
        component,
        component_symbol="USDJPY",
        timeframe="M15",
        tolerance_bars=1,
    )

    assert bool(aligned.loc[0, "USDJPY_available"]) is False
    assert pd.isna(aligned.loc[0, "USDJPY_close"])


def test_future_component_bar_is_never_used() -> None:
    target = make_frame(
        ["2026-01-01 10:00"],
        [1.0],
    )
    component = make_frame(
        ["2026-01-01 10:15"],
        [9.0],
    )

    aligned = align_component_close(
        target,
        component,
        component_symbol="USDJPY",
        timeframe="M15",
        tolerance_bars=1,
    )

    assert bool(aligned.loc[0, "USDJPY_available"]) is False
