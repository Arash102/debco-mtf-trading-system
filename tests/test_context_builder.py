"""Tests for target-specific market-context construction."""

from pathlib import Path

import pandas as pd

from debco_mtf.data.config import DataConfig
from debco_mtf.data.context_builder import MarketContextBuilder
from tests.test_data_config import valid_config_dict


def make_raw_frame(
    *,
    symbol: str,
    timeframe: str,
    periods: int,
    frequency: str,
    base_price: float,
) -> pd.DataFrame:
    """Create a complete synthetic raw rate dataset."""

    times = pd.date_range(
        "2026-01-01 00:00",
        periods=periods,
        freq=frequency,
        tz="UTC",
    )
    close = pd.Series([base_price + index * 0.001 for index in range(periods)])

    return pd.DataFrame(
        {
            "canonical_symbol": symbol,
            "mt5_symbol": symbol,
            "timeframe": timeframe,
            "time": times,
            "open": close,
            "high": close + 0.01,
            "low": close - 0.01,
            "close": close,
            "tick_volume": 10,
            "spread": 2,
            "real_volume": 0,
        }
    )


def build_config(tmp_path: Path) -> DataConfig:
    """Create a test configuration using temporary storage."""

    raw = valid_config_dict()
    raw["alignment"] = {
        "component_tolerance_bars": 1,
        "minimum_coverage_ratio": 0.95,
        "renormalize_eurusd_excluded_weights": True,
    }
    raw["storage"] = {
        "raw_dir": str(tmp_path / "raw"),
        "processed_dir": str(tmp_path / "processed"),
        "reports_dir": str(tmp_path / "reports"),
        "format": "parquet",
    }
    return DataConfig.model_validate(raw)


def write_all_raw_files(config: DataConfig) -> None:
    """Write all symbol/timeframe raw inputs."""

    frequency_by_timeframe = {
        "M5": "5min",
        "M15": "15min",
        "H1": "1h",
    }
    base_prices = {
        "EURUSD": 1.10,
        "XAUUSD": 2300.0,
        "USDJPY": 150.0,
        "GBPUSD": 1.28,
        "USDCAD": 1.36,
        "USDSEK": 10.4,
        "USDCHF": 0.88,
    }

    for symbol in config.enabled_symbols:
        for timeframe in config.timeframes.enabled:
            frame = make_raw_frame(
                symbol=symbol.canonical,
                timeframe=timeframe,
                periods=20,
                frequency=frequency_by_timeframe[timeframe],
                base_price=base_prices[symbol.canonical],
            )
            path = config.storage.raw_dir / symbol.canonical / f"{symbol.canonical}_{timeframe}.parquet"
            path.parent.mkdir(parents=True, exist_ok=True)
            frame.to_parquet(path, index=False)


def test_builder_writes_six_target_context_files(
    tmp_path: Path,
) -> None:
    config = build_config(tmp_path)
    write_all_raw_files(config)

    result = MarketContextBuilder(config).run()

    assert len(result.context_paths) == 6
    assert result.summary_path.exists()
    assert result.unavailable_rows_path.exists()
    assert result.manifest_path.exists()

    summary = pd.read_csv(result.summary_path)
    assert len(summary) == 6
    assert summary["coverage_ratio"].eq(1.0).all()
    assert summary["stale_but_available_rows"].eq(0).all()

    eurusd = pd.read_parquet(config.storage.processed_dir / "context" / "EURUSD" / "EURUSD_M15_context.parquet")
    xauusd = pd.read_parquet(config.storage.processed_dir / "context" / "XAUUSD" / "XAUUSD_M15_context.parquet")

    assert eurusd.columns.is_unique
    assert xauusd.columns.is_unique
    assert eurusd.columns.tolist().count("decision_time_utc") == 1
    assert xauusd.columns.tolist().count("decision_time_utc") == 1
    assert "dxy_ex_eurusd_level" in eurusd.columns
    assert eurusd["dxy_ex_eurusd_level"].notna().all()
    assert "EURUSD_close" not in eurusd.columns
    assert "dxy_full_level" in xauusd.columns
    assert "EURUSD_close" in xauusd.columns
