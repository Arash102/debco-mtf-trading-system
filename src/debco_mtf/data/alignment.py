"""Causal alignment of completed component bars to target decisions."""

from __future__ import annotations

import pandas as pd

from debco_mtf.data.timeframes import timeframe_seconds


class AlignmentError(RuntimeError):
    """Raised when a frame cannot be aligned safely."""


def align_component_close(
    target_frame: pd.DataFrame,
    component_frame: pd.DataFrame,
    *,
    component_symbol: str,
    timeframe: str,
    tolerance_bars: int,
) -> pd.DataFrame:
    """Backward-asof align one completed component close to target bars.

    The target decision time is the close time of each target bar. A component
    bar becomes available only at its own close time. Therefore the alignment
    cannot use a component bar that had not completed at the target decision.
    """

    _validate_rate_frame(target_frame, role="target")
    _validate_rate_frame(component_frame, role=component_symbol)

    duration = pd.to_timedelta(
        timeframe_seconds(timeframe),
        unit="s",
    )
    tolerance = duration * tolerance_bars

    left = target_frame.loc[:, ["time"]].copy()
    left["decision_time_utc"] = left["time"] + duration
    left["_target_order"] = range(len(left))

    right = component_frame.loc[:, ["time", "close"]].copy()
    right = right.rename(
        columns={
            "time": f"{component_symbol}_source_time_utc",
            "close": f"{component_symbol}_close",
        }
    )
    right[f"{component_symbol}_available_at_utc"] = right[f"{component_symbol}_source_time_utc"] + duration

    left = left.sort_values("decision_time_utc", kind="stable")
    right = right.sort_values(
        f"{component_symbol}_available_at_utc",
        kind="stable",
    )

    aligned = pd.merge_asof(
        left,
        right,
        left_on="decision_time_utc",
        right_on=f"{component_symbol}_available_at_utc",
        direction="backward",
        tolerance=tolerance,
        allow_exact_matches=True,
    )

    available_column = f"{component_symbol}_available"
    fresh_column = f"{component_symbol}_fresh"
    age_column = f"{component_symbol}_age_seconds"

    aligned[available_column] = aligned[f"{component_symbol}_close"].notna()
    aligned[age_column] = (
        aligned["decision_time_utc"] - aligned[f"{component_symbol}_available_at_utc"]
    ).dt.total_seconds()
    aligned[fresh_column] = aligned[available_column] & aligned[age_column].eq(0.0)

    aligned = aligned.sort_values(
        "_target_order",
        kind="stable",
    ).reset_index(drop=True)

    return aligned.drop(
        columns=[
            "time",
            "_target_order",
            f"{component_symbol}_available_at_utc",
        ]
    )


def _validate_rate_frame(
    frame: pd.DataFrame,
    *,
    role: str,
) -> None:
    required = {"time", "close"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise AlignmentError(f"{role} frame is missing columns: {missing}")

    if frame.empty:
        raise AlignmentError(f"{role} frame is empty")

    if frame["time"].duplicated().any():
        raise AlignmentError(f"{role} frame contains duplicate timestamps")

    if not frame["time"].is_monotonic_increasing:
        raise AlignmentError(f"{role} frame timestamps are not monotonic")

    if not isinstance(frame["time"].dtype, pd.DatetimeTZDtype):
        raise AlignmentError(f"{role} frame timestamps must be timezone-aware")
