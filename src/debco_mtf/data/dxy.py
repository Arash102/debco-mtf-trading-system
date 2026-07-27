"""Causal weighted DXY-style index construction."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

DXY_CLASSIC_CONSTANT = 50.14348112


class DXYBuildError(RuntimeError):
    """Raised when aligned component data cannot build an index."""


@dataclass(frozen=True)
class DXYDefinition:
    """Definition of one target-specific DXY-style index."""

    prefix: str
    component_weights: dict[str, float]
    renormalize_absolute_weights: bool
    level_mode: str


def effective_weights(
    definition: DXYDefinition,
) -> dict[str, float]:
    """Return the weights actually used by the index."""

    weights = dict(definition.component_weights)

    if not definition.renormalize_absolute_weights:
        return weights

    denominator = sum(abs(weight) for weight in weights.values())
    if denominator <= 0:
        raise DXYBuildError("Cannot renormalize zero absolute component weights")

    return {symbol: weight / denominator for symbol, weight in weights.items()}


def build_dxy_index(
    frame: pd.DataFrame,
    *,
    definition: DXYDefinition,
) -> pd.DataFrame:
    """Add availability masks and a weighted geometric index."""

    output = frame.copy()
    weights = effective_weights(definition)
    symbols = list(weights)

    for symbol in symbols:
        required = {
            f"{symbol}_close",
            f"{symbol}_available",
            f"{symbol}_fresh",
        }
        missing = sorted(required - set(output.columns))
        if missing:
            raise DXYBuildError(f"Missing aligned columns for {symbol}: {missing}")

    available_columns = [f"{symbol}_available" for symbol in symbols]
    fresh_columns = [f"{symbol}_fresh" for symbol in symbols]

    prefix = definition.prefix
    output[f"{prefix}_required_component_count"] = len(symbols)
    output[f"{prefix}_available_component_count"] = output[available_columns].sum(axis=1)
    output[f"{prefix}_all_available"] = output[available_columns].all(axis=1)
    output[f"{prefix}_all_fresh"] = output[fresh_columns].all(axis=1)

    valid_prices = pd.Series(True, index=output.index)
    for symbol in symbols:
        valid_prices &= output[f"{symbol}_close"].gt(0)

    valid = output[f"{prefix}_all_available"] & valid_prices
    log_basket = pd.Series(np.nan, index=output.index, dtype=float)

    if valid.any():
        weighted_logs = [weight * np.log(output.loc[valid, f"{symbol}_close"]) for symbol, weight in weights.items()]
        log_basket.loc[valid] = sum(weighted_logs)

    output[f"{prefix}_log_basket"] = log_basket

    if definition.level_mode == "classic":
        output[f"{prefix}_level"] = DXY_CLASSIC_CONSTANT * np.exp(log_basket)
    elif definition.level_mode == "geometric_100":
        output[f"{prefix}_level"] = 100.0 * np.exp(log_basket)
    else:
        raise DXYBuildError(f"Unsupported DXY level mode: {definition.level_mode}")

    output[f"{prefix}_log_return_1"] = log_basket.diff()

    return output
