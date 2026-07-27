"""Atomic local storage helpers for market data and audit reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def write_parquet_atomic(frame: pd.DataFrame, path: str | Path) -> Path:
    """Write a parquet file through a temporary path and atomic replace."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")

    frame.to_parquet(temporary, index=False)
    temporary.replace(destination)

    return destination


def write_csv_atomic(frame: pd.DataFrame, path: str | Path) -> Path:
    """Write a CSV file through a temporary path and atomic replace."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")

    frame.to_csv(temporary, index=False)
    temporary.replace(destination)

    return destination


def write_json_atomic(
    payload: dict[str, Any],
    path: str | Path,
) -> Path:
    """Write a UTF-8 JSON file through a temporary path."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")

    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(destination)

    return destination
