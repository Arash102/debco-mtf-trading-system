"""Tests for the causal multi-timeframe historical-data pipeline."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import MetaTrader5 as mt5
import pandas as pd
import pytest

from debco_mtf.data.config import DataConfig
from debco_mtf.data.fetcher import DataPipelineError, MTFDataFetcher
from tests.test_data_config import valid_config_dict


class FakeRatesBackend:
    """Return deterministic synthetic rates for every symbol/timeframe."""

    def __init__(
        self,
        *,
        anchor_rows: int = 12,
        duplicate_anchor: bool = False,
    ) -> None:
        self.anchor_rows = anchor_rows
        self.duplicate_anchor = duplicate_anchor

    def copy_rates_from_pos(
        self,
        symbol: str,
        timeframe: int,
        start_position: int,
        count: int,
    ) -> list[dict[str, float | int]]:
        del timeframe, start_position, count
        rows = self._make_rates(
            start=1_700_000_000,
            step_seconds=900,
            count=self.anchor_rows,
        )
        if self.duplicate_anchor and symbol == "EURUSD":
            rows.append(rows[-1].copy())
        return rows

    def copy_rates_range(
        self,
        symbol: str,
        timeframe: int,
        start: datetime,
        end: datetime,
    ) -> list[dict[str, float | int]]:
        del symbol
        step_seconds = {
            mt5.TIMEFRAME_M5: 300,
            mt5.TIMEFRAME_M15: 900,
            mt5.TIMEFRAME_H1: 3600,
        }[timeframe]

        start_epoch = int(start.timestamp())
        end_epoch = int(end.timestamp())
        return self._make_rates_for_window(
            start_epoch=start_epoch,
            end_epoch=end_epoch,
            step_seconds=step_seconds,
        )

    @staticmethod
    def _make_rates(
        *,
        start: int,
        step_seconds: int,
        count: int,
    ) -> list[dict[str, float | int]]:
        return [
            {
                "time": start + index * step_seconds,
                "open": 1.0,
                "high": 1.2,
                "low": 0.9,
                "close": 1.1,
                "tick_volume": 10,
                "spread": 2,
                "real_volume": 0,
            }
            for index in range(count)
        ]

    @classmethod
    def _make_rates_for_window(
        cls,
        *,
        start_epoch: int,
        end_epoch: int,
        step_seconds: int,
    ) -> list[dict[str, float | int]]:
        first_open = (start_epoch + step_seconds - 1) // step_seconds * step_seconds
        opens = range(first_open, end_epoch, step_seconds)
        return cls._make_rates(
            start=first_open,
            step_seconds=step_seconds,
            count=len(list(opens)),
        )


def build_small_config(tmp_path: Path) -> DataConfig:
    """Return a valid config using small synthetic history sizes."""

    raw = valid_config_dict()
    raw["history"]["target_m15_bars"] = 12
    raw["history"]["minimum_m15_bars"] = 8
    raw["storage"] = {
        "raw_dir": str(tmp_path / "raw"),
        "processed_dir": str(tmp_path / "processed"),
        "reports_dir": str(tmp_path / "reports"),
        "format": "parquet",
    }
    return DataConfig.model_validate(raw)


def test_fetcher_writes_all_symbol_timeframe_datasets(
    tmp_path: Path,
) -> None:
    config = build_small_config(tmp_path)
    backend = FakeRatesBackend()
    now = datetime.fromtimestamp(
        1_700_000_000 + 30 * 900,
        tz=timezone.utc,
    )

    result = MTFDataFetcher(
        config,
        backend=backend,
        clock=lambda: now,
    ).run()

    assert len(result.dataset_paths) == 21
    assert result.audit_summary_path.exists()
    assert result.gap_report_path.exists()
    assert result.manifest_path.exists()

    summary = pd.read_csv(result.audit_summary_path)
    assert len(summary) == 21
    assert summary["critical_issue_count"].eq(0).all()


def test_fetcher_rejects_insufficient_anchor_history(
    tmp_path: Path,
) -> None:
    config = build_small_config(tmp_path)
    backend = FakeRatesBackend(anchor_rows=5)

    with pytest.raises(DataPipelineError, match="minimum"):
        MTFDataFetcher(config, backend=backend).run()


def test_fetcher_rejects_duplicate_anchor_times(
    tmp_path: Path,
) -> None:
    config = build_small_config(tmp_path)
    backend = FakeRatesBackend(duplicate_anchor=True)

    with pytest.raises(DataPipelineError, match="Critical"):
        MTFDataFetcher(config, backend=backend).run()


def test_manifest_uses_half_open_common_window(
    tmp_path: Path,
) -> None:
    config = build_small_config(tmp_path)
    backend = FakeRatesBackend()
    now = datetime.fromtimestamp(
        1_700_000_000 + 30 * 900,
        tz=timezone.utc,
    )

    result = MTFDataFetcher(
        config,
        backend=backend,
        clock=lambda: now,
    ).run()

    assert result.common_end_exclusive_utc > result.common_start_utc
    assert (result.common_end_exclusive_utc - result.common_start_utc) == timedelta(minutes=180)
