"""Causal multi-timeframe historical-data fetcher for MetaTrader 5."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5
import pandas as pd

from debco_mtf.data.audit import DatasetAudit, audit_rate_frame
from debco_mtf.data.config import DataConfig, SymbolConfig
from debco_mtf.data.rates import (
    RateDataError,
    filter_closed_bars,
    filter_complete_window,
    rates_to_frame,
    sort_rate_frame,
)
from debco_mtf.data.storage import (
    write_csv_atomic,
    write_json_atomic,
    write_parquet_atomic,
)
from debco_mtf.data.timeframes import (
    resolve_mt5_timeframe,
    timeframe_seconds,
)


class DataPipelineError(RuntimeError):
    """Raised when historical data cannot satisfy pipeline requirements."""


@dataclass(frozen=True)
class FetchResult:
    """Paths and shared time range produced by one pipeline run."""

    common_start_utc: pd.Timestamp
    common_end_exclusive_utc: pd.Timestamp
    dataset_paths: tuple[Path, ...]
    audit_summary_path: Path
    gap_report_path: Path
    manifest_path: Path


class MTFDataFetcher:
    """Fetch, audit, align, and store M5/M15/H1 data."""

    def __init__(
        self,
        config: DataConfig,
        *,
        backend: Any = mt5,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.config = config
        self._backend = backend
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def run(self) -> FetchResult:
        """Execute the complete historical-data pipeline."""

        now_utc = self._clock()
        anchor_name = self.config.history.anchor_timeframe

        anchor_frames = {
            symbol.canonical: self._fetch_anchor_frame(
                symbol,
                timeframe=anchor_name,
                now_utc=now_utc,
            )
            for symbol in self.config.enabled_symbols
        }

        common_start, common_end_exclusive = self._resolve_common_anchor_window(
            anchor_frames,
            anchor_name=anchor_name,
        )

        dataset_paths: list[Path] = []
        audits: list[DatasetAudit] = []
        gap_frames: list[pd.DataFrame] = []

        for symbol in self.config.enabled_symbols:
            for timeframe in self.config.timeframes.enabled:
                if timeframe == anchor_name:
                    frame = anchor_frames[symbol.canonical]
                else:
                    frame = self._fetch_range_frame(
                        symbol,
                        timeframe=timeframe,
                        start_utc=common_start,
                        end_exclusive_utc=common_end_exclusive,
                        now_utc=now_utc,
                    )

                frame = filter_complete_window(
                    frame,
                    timeframe=timeframe,
                    start_utc=common_start,
                    end_exclusive_utc=common_end_exclusive,
                )
                frame = sort_rate_frame(frame)

                audit, gaps = audit_rate_frame(
                    frame,
                    canonical_symbol=symbol.canonical,
                    mt5_symbol=symbol.mt5,
                    timeframe=timeframe,
                )
                self._raise_for_critical_audit(audit)

                if timeframe == anchor_name:
                    self._validate_anchor_count(audit)

                data_path = self.config.storage.raw_dir / symbol.canonical / f"{symbol.canonical}_{timeframe}.parquet"
                dataset_paths.append(write_parquet_atomic(frame, data_path))
                audits.append(audit)

                if not gaps.empty:
                    gap_frames.append(gaps)

        reports_dir = self.config.storage.reports_dir
        audit_summary = pd.DataFrame(audit.to_record() for audit in audits).sort_values(
            ["canonical_symbol", "timeframe"],
            kind="stable",
        )

        if gap_frames:
            gap_report = pd.concat(gap_frames, ignore_index=True)
        else:
            gap_report = pd.DataFrame(
                columns=[
                    "canonical_symbol",
                    "mt5_symbol",
                    "timeframe",
                    "previous_bar_time_utc",
                    "next_bar_time_utc",
                    "expected_seconds",
                    "gap_seconds",
                    "missing_bar_equivalents",
                ]
            )

        audit_summary_path = write_csv_atomic(
            audit_summary,
            reports_dir / "data_audit_summary.csv",
        )
        gap_report_path = write_csv_atomic(
            gap_report,
            reports_dir / "data_gap_report.csv",
        )

        manifest = self._build_manifest(
            generated_at_utc=now_utc,
            common_start_utc=common_start,
            common_end_exclusive_utc=common_end_exclusive,
            audits=audits,
            dataset_paths=dataset_paths,
        )
        manifest_path = write_json_atomic(
            manifest,
            reports_dir / "data_manifest.json",
        )

        return FetchResult(
            common_start_utc=common_start,
            common_end_exclusive_utc=common_end_exclusive,
            dataset_paths=tuple(dataset_paths),
            audit_summary_path=audit_summary_path,
            gap_report_path=gap_report_path,
            manifest_path=manifest_path,
        )

    def _fetch_anchor_frame(
        self,
        symbol: SymbolConfig,
        *,
        timeframe: str,
        now_utc: datetime,
    ) -> pd.DataFrame:
        start_position = 1 if self.config.history.drop_incomplete_last_bar else 0
        rates = self._backend.copy_rates_from_pos(
            symbol.mt5,
            resolve_mt5_timeframe(timeframe),
            start_position,
            self.config.history.target_m15_bars,
        )

        try:
            frame = rates_to_frame(
                rates,
                canonical_symbol=symbol.canonical,
                mt5_symbol=symbol.mt5,
                timeframe=timeframe,
            )
        except RateDataError as error:
            raise DataPipelineError(str(error)) from error

        frame = filter_closed_bars(
            frame,
            timeframe=timeframe,
            now_utc=now_utc,
        )

        audit, _ = audit_rate_frame(
            frame,
            canonical_symbol=symbol.canonical,
            mt5_symbol=symbol.mt5,
            timeframe=timeframe,
        )
        self._raise_for_critical_audit(audit)

        if audit.row_count < self.config.history.minimum_m15_bars:
            raise DataPipelineError(
                f"{symbol.canonical} {timeframe} returned only "
                f"{audit.row_count:,} closed bars; minimum is "
                f"{self.config.history.minimum_m15_bars:,}"
            )

        return sort_rate_frame(frame)

    def _fetch_range_frame(
        self,
        symbol: SymbolConfig,
        *,
        timeframe: str,
        start_utc: pd.Timestamp,
        end_exclusive_utc: pd.Timestamp,
        now_utc: datetime,
    ) -> pd.DataFrame:
        rates = self._backend.copy_rates_range(
            symbol.mt5,
            resolve_mt5_timeframe(timeframe),
            start_utc.to_pydatetime(),
            end_exclusive_utc.to_pydatetime(),
        )

        try:
            frame = rates_to_frame(
                rates,
                canonical_symbol=symbol.canonical,
                mt5_symbol=symbol.mt5,
                timeframe=timeframe,
            )
        except RateDataError as error:
            raise DataPipelineError(str(error)) from error

        return filter_closed_bars(
            frame,
            timeframe=timeframe,
            now_utc=now_utc,
        )

    def _resolve_common_anchor_window(
        self,
        anchor_frames: dict[str, pd.DataFrame],
        *,
        anchor_name: str,
    ) -> tuple[pd.Timestamp, pd.Timestamp]:
        common_start = max(frame["time"].min() for frame in anchor_frames.values())
        common_last_open = min(frame["time"].max() for frame in anchor_frames.values())
        duration = pd.to_timedelta(timeframe_seconds(anchor_name), unit="s")
        common_end_exclusive = common_last_open + duration

        if common_start >= common_end_exclusive:
            raise DataPipelineError("Enabled symbols have no common anchor-timeframe window")

        for canonical_symbol, frame in anchor_frames.items():
            common_frame = filter_complete_window(
                frame,
                timeframe=anchor_name,
                start_utc=common_start,
                end_exclusive_utc=common_end_exclusive,
            )
            if len(common_frame) < self.config.history.minimum_m15_bars:
                raise DataPipelineError(
                    f"{canonical_symbol} has only {len(common_frame):,} "
                    f"{anchor_name} bars inside the common window; minimum is "
                    f"{self.config.history.minimum_m15_bars:,}"
                )

        return common_start, common_end_exclusive

    def _validate_anchor_count(self, audit: DatasetAudit) -> None:
        if audit.row_count < self.config.history.minimum_m15_bars:
            raise DataPipelineError(
                f"{audit.canonical_symbol} {audit.timeframe} has only "
                f"{audit.row_count:,} rows after common-window alignment"
            )

    @staticmethod
    def _raise_for_critical_audit(audit: DatasetAudit) -> None:
        if audit.is_critical_valid:
            return

        raise DataPipelineError(
            f"Critical data-quality failure for "
            f"{audit.canonical_symbol} {audit.timeframe}: "
            f"{audit.critical_issue_count} issue(s)"
        )

    def _build_manifest(
        self,
        *,
        generated_at_utc: datetime,
        common_start_utc: pd.Timestamp,
        common_end_exclusive_utc: pd.Timestamp,
        audits: list[DatasetAudit],
        dataset_paths: list[Path],
    ) -> dict[str, object]:
        return {
            "schema_version": 1,
            "generated_at_utc": pd.Timestamp(generated_at_utc).isoformat(),
            "anchor_timeframe": self.config.history.anchor_timeframe,
            "target_m15_bars": self.config.history.target_m15_bars,
            "minimum_m15_bars": self.config.history.minimum_m15_bars,
            "common_start_utc": common_start_utc.isoformat(),
            "common_end_exclusive_utc": common_end_exclusive_utc.isoformat(),
            "enabled_symbols": [symbol.canonical for symbol in self.config.enabled_symbols],
            "timeframes": list(self.config.timeframes.enabled),
            "datasets": [audit.to_record() for audit in audits],
            "dataset_paths": [path.as_posix() for path in dataset_paths],
        }
