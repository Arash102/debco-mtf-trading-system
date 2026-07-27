"""Tests for atomic parquet, CSV, and JSON storage helpers."""

import json
from pathlib import Path

import pandas as pd

from debco_mtf.data.storage import (
    write_csv_atomic,
    write_json_atomic,
    write_parquet_atomic,
)


def test_storage_helpers_write_expected_files(tmp_path: Path) -> None:
    frame = pd.DataFrame({"value": [1, 2, 3]})

    parquet_path = write_parquet_atomic(
        frame,
        tmp_path / "data.parquet",
    )
    csv_path = write_csv_atomic(
        frame,
        tmp_path / "data.csv",
    )
    json_path = write_json_atomic(
        {"status": "ok"},
        tmp_path / "data.json",
    )

    assert pd.read_parquet(parquet_path).equals(frame)
    assert pd.read_csv(csv_path).equals(frame)
    assert json.loads(json_path.read_text(encoding="utf-8")) == {"status": "ok"}
    assert not list(tmp_path.glob("*.tmp"))
