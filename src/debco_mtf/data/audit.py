"""Data-quality auditing for MT5 OHLCV rate frames."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Final

import numpy as np
import pandas as pd

from debco_mtf.data.rates import REQUIRED_RATE_COLUMNS
from debco_mtf.data.timeframes import timeframe_seconds

PRICE_COLUMNS: Final[tuple[str, ...]] = (
    "open",
    "high",
    "low",
    "close",
)


@dataclass(frozen=True)
class DatasetAudit:
    """Compact quality summary for one symbol and timeframe."""

    canonical_symbol: str
    mt5_symbol: str
    timeframe: str
    row_count: int
    start_time_utc: str | None
    end_time_utc: str | None
    duplicate_time_count: int
    missing_value_count: int
    non_finite_price_count: int
    invalid_ohlc_count: int
    negative_tick_volume_count: int
    negative_real_volume_count: int
    negative_spread_count: int
    non_monotonic_time: bool
    gap_count: int
    max_gap_seconds: float
    critical_issue_count: int

    @property
    def is_critical_valid(self) -> bool:
        """Return True when no critical data-quality issue exists."""

        return self.critical_issue_count == 0

    def to_record(self) -> dict[str, object]:
        """Return a serializable audit record."""

        return asdict(self)


def audit_rate_frame(
    frame: pd.DataFrame,
    *,
    canonical_symbol: str,
    mt5_symbol: str,
    timeframe: str,
) -> tuple[DatasetAudit, pd.DataFrame]:
    """Audit one MT5 frame and return summary plus detected time gaps."""

    missing_columns = sorted(set(REQUIRED_RATE_COLUMNS) - set(frame.columns))
    if missing_columns:
        raise ValueError(f"Cannot audit {canonical_symbol} {timeframe}; missing columns: {missing_columns}")

    row_count = len(frame)
    start_time = frame["time"].min() if row_count else None
    end_time = frame["time"].max() if row_count else None

    duplicate_time_count = int(frame["time"].duplicated(keep=False).sum())
    missing_value_count = int(frame.loc[:, REQUIRED_RATE_COLUMNS].isna().sum().sum())

    prices = frame.loc[:, PRICE_COLUMNS].apply(pd.to_numeric, errors="coerce")
    non_finite_price_count = int((~np.isfinite(prices.to_numpy())).sum())

    invalid_ohlc_mask = (
        (frame["high"] < frame[["open", "close", "low"]].max(axis=1))
        | (frame["low"] > frame[["open", "close", "high"]].min(axis=1))
        | (frame["high"] < frame["low"])
    )
    invalid_ohlc_count = int(invalid_ohlc_mask.sum())

    negative_tick_volume_count = int((frame["tick_volume"] < 0).sum())
    negative_real_volume_count = int((frame["real_volume"] < 0).sum())
    negative_spread_count = int((frame["spread"] < 0).sum())
    non_monotonic_time = not frame["time"].is_monotonic_increasing

    gaps = _build_gap_frame(
        frame,
        canonical_symbol=canonical_symbol,
        mt5_symbol=mt5_symbol,
        timeframe=timeframe,
    )

    gap_count = len(gaps)
    max_gap_seconds = float(gaps["gap_seconds"].max()) if gap_count else 0.0

    critical_issue_count = sum(
        (
            duplicate_time_count,
            missing_value_count,
            non_finite_price_count,
            invalid_ohlc_count,
            negative_tick_volume_count,
            negative_real_volume_count,
            negative_spread_count,
            int(non_monotonic_time),
        )
    )

    audit = DatasetAudit(
        canonical_symbol=canonical_symbol,
        mt5_symbol=mt5_symbol,
        timeframe=timeframe,
        row_count=row_count,
        start_time_utc=_timestamp_to_iso(start_time),
        end_time_utc=_timestamp_to_iso(end_time),
        duplicate_time_count=duplicate_time_count,
        missing_value_count=missing_value_count,
        non_finite_price_count=non_finite_price_count,
        invalid_ohlc_count=invalid_ohlc_count,
        negative_tick_volume_count=negative_tick_volume_count,
        negative_real_volume_count=negative_real_volume_count,
        negative_spread_count=negative_spread_count,
        non_monotonic_time=non_monotonic_time,
        gap_count=gap_count,
        max_gap_seconds=max_gap_seconds,
        critical_issue_count=critical_issue_count,
    )

    return audit, gaps


def _build_gap_frame(
    frame: pd.DataFrame,
    *,
    canonical_symbol: str,
    mt5_symbol: str,
    timeframe: str,
) -> pd.DataFrame:
    expected_seconds = timeframe_seconds(timeframe)
    sorted_times = frame["time"].sort_values(kind="stable").drop_duplicates()
    previous_times = sorted_times.shift(1)
    gaps_seconds = (sorted_times - previous_times).dt.total_seconds()
    mask = gaps_seconds > expected_seconds

    gaps = pd.DataFrame(
        {
            "canonical_symbol": canonical_symbol,
            "mt5_symbol": mt5_symbol,
            "timeframe": timeframe,
            "previous_bar_time_utc": previous_times.loc[mask],
            "next_bar_time_utc": sorted_times.loc[mask],
            "expected_seconds": expected_seconds,
            "gap_seconds": gaps_seconds.loc[mask],
        }
    )

    if gaps.empty:
        return gaps.reset_index(drop=True)

    gaps["missing_bar_equivalents"] = (gaps["gap_seconds"] / expected_seconds - 1).round(3)

    return gaps.reset_index(drop=True)


def _timestamp_to_iso(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).isoformat()
