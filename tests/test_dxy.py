"""Tests for weighted DXY-style index construction."""

import math

import pandas as pd

from debco_mtf.data.dxy import (
    DXY_CLASSIC_CONSTANT,
    DXYDefinition,
    build_dxy_index,
    effective_weights,
)


def component_frame() -> pd.DataFrame:
    """Create one aligned row for the six DXY components."""

    closes = {
        "EURUSD": 1.10,
        "USDJPY": 150.0,
        "GBPUSD": 1.28,
        "USDCAD": 1.36,
        "USDSEK": 10.4,
        "USDCHF": 0.88,
    }
    values: dict[str, list[object]] = {}

    for symbol, close in closes.items():
        values[f"{symbol}_close"] = [close]
        values[f"{symbol}_available"] = [True]
        values[f"{symbol}_fresh"] = [True]

    return pd.DataFrame(values)


def test_full_dxy_matches_classic_formula() -> None:
    weights = {
        "EURUSD": -0.576,
        "USDJPY": 0.136,
        "GBPUSD": -0.119,
        "USDCAD": 0.091,
        "USDSEK": 0.042,
        "USDCHF": 0.036,
    }
    frame = component_frame()
    definition = DXYDefinition(
        prefix="dxy_full",
        component_weights=weights,
        renormalize_absolute_weights=False,
        level_mode="classic",
    )

    output = build_dxy_index(frame, definition=definition)

    expected = DXY_CLASSIC_CONSTANT
    for symbol, weight in weights.items():
        expected *= frame.loc[0, f"{symbol}_close"] ** weight

    assert math.isclose(
        output.loc[0, "dxy_full_level"],
        expected,
        rel_tol=1e-12,
    )
    assert bool(output.loc[0, "dxy_full_all_available"]) is True
    assert bool(output.loc[0, "dxy_full_all_fresh"]) is True


def test_eurusd_excluded_weights_are_renormalized() -> None:
    weights = {
        "USDJPY": 0.136,
        "GBPUSD": -0.119,
        "USDCAD": 0.091,
        "USDSEK": 0.042,
        "USDCHF": 0.036,
    }
    definition = DXYDefinition(
        prefix="dxy_ex_eurusd",
        component_weights=weights,
        renormalize_absolute_weights=True,
        level_mode="first_valid_100",
    )

    result = effective_weights(definition)

    assert math.isclose(
        sum(abs(value) for value in result.values()),
        1.0,
        rel_tol=1e-12,
    )
    assert "EURUSD" not in result


def test_missing_component_invalidates_index() -> None:
    frame = component_frame()
    frame.loc[0, "USDSEK_available"] = False
    frame.loc[0, "USDSEK_close"] = float("nan")

    definition = DXYDefinition(
        prefix="dxy_full",
        component_weights={
            "EURUSD": -0.576,
            "USDJPY": 0.136,
            "GBPUSD": -0.119,
            "USDCAD": 0.091,
            "USDSEK": 0.042,
            "USDCHF": 0.036,
        },
        renormalize_absolute_weights=False,
        level_mode="classic",
    )

    output = build_dxy_index(frame, definition=definition)

    assert bool(output.loc[0, "dxy_full_all_available"]) is False
    assert pd.isna(output.loc[0, "dxy_full_level"])


def test_geometric_100_level_does_not_depend_on_first_row() -> None:
    weights = {
        "USDJPY": 0.136,
        "GBPUSD": -0.119,
        "USDCAD": 0.091,
        "USDSEK": 0.042,
        "USDCHF": 0.036,
    }
    definition = DXYDefinition(
        prefix="dxy_ex_eurusd",
        component_weights=weights,
        renormalize_absolute_weights=True,
        level_mode="geometric_100",
    )

    one_row = component_frame().drop(
        columns=[
            "EURUSD_close",
            "EURUSD_available",
            "EURUSD_fresh",
        ]
    )
    shifted = pd.concat(
        [
            one_row.assign(
                USDJPY_close=140.0,
                GBPUSD_close=1.20,
            ),
            one_row,
        ],
        ignore_index=True,
    )

    single_output = build_dxy_index(
        one_row,
        definition=definition,
    )
    shifted_output = build_dxy_index(
        shifted,
        definition=definition,
    )

    assert math.isclose(
        single_output.loc[0, "dxy_ex_eurusd_level"],
        shifted_output.loc[1, "dxy_ex_eurusd_level"],
        rel_tol=1e-12,
    )
