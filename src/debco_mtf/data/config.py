"""Validated configuration models for the market-data pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

TimeframeName = Literal["M5", "M15", "H1"]


class StrictBaseModel(BaseModel):
    """Base model that rejects unknown configuration keys."""

    model_config = ConfigDict(extra="forbid")


class TerminalConfig(StrictBaseModel):
    """Configuration used to connect to MetaTrader 5."""

    path: str | None = None
    login_env: str | None = None
    password_env: str | None = None
    server_env: str | None = None
    timeout_ms: int = Field(default=60_000, ge=1_000)
    portable: bool = False


class SymbolConfig(StrictBaseModel):
    """Canonical and broker-specific properties of one symbol."""

    canonical: str = Field(min_length=1)
    mt5: str = Field(min_length=1)
    enabled: bool = True
    target: bool = False
    dxy_weight: float | None = None
    pip_size: float = Field(gt=0)


class TimeframesConfig(StrictBaseModel):
    """Enabled market-data timeframes."""

    enabled: list[TimeframeName] = Field(default_factory=lambda: ["M5", "M15", "H1"])

    @field_validator("enabled")
    @classmethod
    def validate_unique_timeframes(
        cls,
        values: list[TimeframeName],
    ) -> list[TimeframeName]:
        if not values:
            raise ValueError("At least one timeframe must be enabled")
        if len(values) != len(set(values)):
            raise ValueError("Enabled timeframes must be unique")
        return values


class HistoryConfig(StrictBaseModel):
    """Requested and minimum historical coverage."""

    anchor_timeframe: TimeframeName = "M15"
    target_m15_bars: int = Field(default=50_000, ge=1)
    minimum_m15_bars: int = Field(default=30_000, ge=1)
    drop_incomplete_last_bar: bool = True

    @model_validator(mode="after")
    def validate_bar_counts(self) -> HistoryConfig:
        if self.minimum_m15_bars > self.target_m15_bars:
            raise ValueError("minimum_m15_bars cannot exceed target_m15_bars")
        return self


class AlignmentConfig(StrictBaseModel):
    """Causal cross-symbol alignment and DXY construction settings."""

    component_tolerance_bars: int = Field(default=1, ge=0, le=3)
    minimum_coverage_ratio: float = Field(
        default=0.95,
        ge=0.0,
        le=1.0,
    )
    renormalize_eurusd_excluded_weights: bool = True


class StorageConfig(StrictBaseModel):
    """Local data-storage settings."""

    raw_dir: Path = Path("data/raw")
    processed_dir: Path = Path("data/processed")
    reports_dir: Path = Path("reports/data_audit")
    format: Literal["parquet"] = "parquet"


class DataConfig(StrictBaseModel):
    """Top-level data-pipeline configuration."""

    terminal: TerminalConfig
    symbols: list[SymbolConfig]
    timeframes: TimeframesConfig
    history: HistoryConfig
    alignment: AlignmentConfig = Field(default_factory=AlignmentConfig)
    storage: StorageConfig

    @model_validator(mode="after")
    def validate_pipeline_config(self) -> DataConfig:
        enabled_symbols = [symbol for symbol in self.symbols if symbol.enabled]

        if not enabled_symbols:
            raise ValueError("At least one symbol must be enabled")

        if not any(symbol.target for symbol in enabled_symbols):
            raise ValueError("At least one enabled target symbol is required")

        canonical_names = [symbol.canonical for symbol in self.symbols]
        if len(canonical_names) != len(set(canonical_names)):
            raise ValueError("Canonical symbol names must be unique")

        mt5_names = [symbol.mt5 for symbol in self.symbols]
        if len(mt5_names) != len(set(mt5_names)):
            raise ValueError("MT5 symbol names must be unique")

        if self.history.anchor_timeframe not in self.timeframes.enabled:
            raise ValueError("The anchor timeframe must be included in enabled timeframes")

        dxy_components = [symbol for symbol in enabled_symbols if symbol.dxy_weight is not None]

        if len(dxy_components) != 6:
            raise ValueError("Exactly six enabled DXY components are required")

        absolute_weight_sum = sum(abs(symbol.dxy_weight or 0.0) for symbol in dxy_components)

        if abs(absolute_weight_sum - 1.0) > 1e-9:
            raise ValueError("Absolute DXY component weights must sum to 1.0")

        return self

    @property
    def enabled_symbols(self) -> list[SymbolConfig]:
        """Return all enabled symbols."""

        return [symbol for symbol in self.symbols if symbol.enabled]

    @property
    def target_symbols(self) -> list[SymbolConfig]:
        """Return enabled target symbols."""

        return [symbol for symbol in self.enabled_symbols if symbol.target]

    @property
    def dxy_symbols(self) -> list[SymbolConfig]:
        """Return enabled DXY components."""

        return [symbol for symbol in self.enabled_symbols if symbol.dxy_weight is not None]

    def symbol_by_canonical(self, canonical: str) -> SymbolConfig:
        """Return one configured symbol by canonical name."""

        for symbol in self.symbols:
            if symbol.canonical == canonical:
                return symbol
        raise KeyError(f"Unknown canonical symbol: {canonical}")


def load_data_config(path: str | Path) -> DataConfig:
    """Load and validate a JSON data configuration."""

    config_path = Path(path)

    if not config_path.exists():
        raise FileNotFoundError(f"Data configuration does not exist: {config_path}")

    with config_path.open("r", encoding="utf-8") as file:
        raw_config = json.load(file)

    return DataConfig.model_validate(raw_config)
