"""Tests for validated data-pipeline configuration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from debco_mtf.data.config import DataConfig, load_data_config


def valid_config_dict() -> dict:
    """Return a valid configuration dictionary for tests."""
    return {
        "terminal": {"timeout_ms": 60_000, "portable": False},
        "symbols": [
            {
                "canonical": "EURUSD",
                "mt5": "EURUSD",
                "enabled": True,
                "target": True,
                "dxy_weight": -0.576,
                "pip_size": 0.0001,
            },
            {
                "canonical": "XAUUSD",
                "mt5": "XAUUSD",
                "enabled": True,
                "target": True,
                "dxy_weight": None,
                "pip_size": 0.01,
            },
            {
                "canonical": "USDJPY",
                "mt5": "USDJPY",
                "enabled": True,
                "target": False,
                "dxy_weight": 0.136,
                "pip_size": 0.01,
            },
            {
                "canonical": "GBPUSD",
                "mt5": "GBPUSD",
                "enabled": True,
                "target": False,
                "dxy_weight": -0.119,
                "pip_size": 0.0001,
            },
            {
                "canonical": "USDCAD",
                "mt5": "USDCAD",
                "enabled": True,
                "target": False,
                "dxy_weight": 0.091,
                "pip_size": 0.0001,
            },
            {
                "canonical": "USDSEK",
                "mt5": "USDSEK",
                "enabled": True,
                "target": False,
                "dxy_weight": 0.042,
                "pip_size": 0.0001,
            },
            {
                "canonical": "USDCHF",
                "mt5": "USDCHF",
                "enabled": True,
                "target": False,
                "dxy_weight": 0.036,
                "pip_size": 0.0001,
            },
        ],
        "timeframes": {"enabled": ["M5", "M15", "H1"]},
        "history": {
            "anchor_timeframe": "M15",
            "target_m15_bars": 50_000,
            "minimum_m15_bars": 30_000,
            "drop_incomplete_last_bar": True,
        },
        "storage": {"raw_dir": "data/raw", "processed_dir": "data/processed", "format": "parquet"},
    }


def test_valid_config_loads_from_json(tmp_path: Path) -> None:
    config_path = tmp_path / "data_config.json"
    config_path.write_text(json.dumps(valid_config_dict()), encoding="utf-8")
    config = load_data_config(config_path)
    assert [symbol.canonical for symbol in config.target_symbols] == ["EURUSD", "XAUUSD"]
    assert len(config.dxy_symbols) == 6
    assert config.history.anchor_timeframe == "M15"


def test_duplicate_canonical_symbol_is_rejected() -> None:
    raw_config = valid_config_dict()
    raw_config["symbols"][1]["canonical"] = "EURUSD"
    with pytest.raises(ValidationError):
        DataConfig.model_validate(raw_config)


def test_anchor_timeframe_must_be_enabled() -> None:
    raw_config = valid_config_dict()
    raw_config["timeframes"]["enabled"] = ["M5", "H1"]
    with pytest.raises(ValidationError):
        DataConfig.model_validate(raw_config)


def test_minimum_bars_cannot_exceed_target() -> None:
    raw_config = valid_config_dict()
    raw_config["history"]["minimum_m15_bars"] = 60_000
    with pytest.raises(ValidationError):
        DataConfig.model_validate(raw_config)


def test_unknown_configuration_key_is_rejected() -> None:
    raw_config = valid_config_dict()
    raw_config["terminal"]["unknown_key"] = "invalid"
    with pytest.raises(ValidationError):
        DataConfig.model_validate(raw_config)
