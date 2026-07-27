"""Conversion and causal filtering utilities for MT5 rate arrays."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Final

import pandas as pd

from debco_mtf.data.timeframes import timeframe_seconds

REQUIRED_RATE_COLUMNS: Final[tuple[str, ...]] = (
    "time",
    "open",
    "high",
    "low",
    "close",
    "tick_volume",
    "spread",
    "real_volume",
)


class RateDataError(RuntimeError):
    """Raised when MT5 returns unusable rate data."""


def rates_to_frame(
    rates: object,
    *,
    canonical_symbol: str,
    mt5_symbol: str,
    timeframe: str,
) -> pd.DataFrame:
    """Convert an MT5 structured rate array into a UTC pandas frame."""

    if rates is None:
        raise RateDataError(f"MT5 returned no rates for {canonical_symbol} {timeframe}")

    frame = pd.DataFrame(rates)

    if frame.empty:
        raise RateDataError(f"MT5 returned an empty rate set for {canonical_symbol} {timeframe}")

    missing = sorted(set(REQUIRED_RATE_COLUMNS) - set(frame.columns))
    if missing:
        raise RateDataError(f"Missing MT5 rate columns for {canonical_symbol} {timeframe}: {missing}")

    output = frame.loc[:, REQUIRED_RATE_COLUMNS].copy()
    output["time"] = pd.to_datetime(output["time"], unit="s", utc=True)
    output.insert(0, "timeframe", timeframe)
    output.insert(0, "mt5_symbol", mt5_symbol)
    output.insert(0, "canonical_symbol", canonical_symbol)

    return output


def sort_rate_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Sort rates chronologically without silently removing duplicates."""

    return frame.sort_values("time", kind="stable").reset_index(drop=True)


def filter_closed_bars(
    frame: pd.DataFrame,
    *,
    timeframe: str,
    now_utc: datetime | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Keep only bars whose close time is not later than now."""

    now = pd.Timestamp(now_utc or datetime.now(timezone.utc))
    if now.tzinfo is None:
        now = now.tz_localize("UTC")
    else:
        now = now.tz_convert("UTC")

    duration = pd.to_timedelta(timeframe_seconds(timeframe), unit="s")
    mask = frame["time"] + duration <= now

    return frame.loc[mask].reset_index(drop=True)


def filter_complete_window(
    frame: pd.DataFrame,
    *,
    timeframe: str,
    start_utc: pd.Timestamp,
    end_exclusive_utc: pd.Timestamp,
) -> pd.DataFrame:
    """Keep bars fully contained inside a half-open UTC time window."""

    start = _as_utc_timestamp(start_utc)
    end_exclusive = _as_utc_timestamp(end_exclusive_utc)
    duration = pd.to_timedelta(timeframe_seconds(timeframe), unit="s")

    mask = (frame["time"] >= start) & (frame["time"] + duration <= end_exclusive)

    return frame.loc[mask].reset_index(drop=True)


def _as_utc_timestamp(value: pd.Timestamp | datetime) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        return timestamp.tz_localize("UTC")
    return timestamp.tz_convert("UTC")
