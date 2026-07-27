"""Build causal target-specific DXY and availability context."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from debco_mtf.data.alignment import AlignmentError
from debco_mtf.data.config import load_data_config
from debco_mtf.data.context_builder import (
    ContextBuildError,
    MarketContextBuilder,
)
from debco_mtf.data.dxy import DXYBuildError


def build_parser() -> argparse.ArgumentParser:
    """Build command-line arguments."""

    parser = argparse.ArgumentParser(description=("Build causal EURUSD and XAUUSD multi-symbol context."))
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/data_config.json"),
        help="Path to the local JSON data configuration.",
    )
    return parser


def main() -> int:
    """Run context construction."""

    args = build_parser().parse_args()

    try:
        config = load_data_config(args.config)
        result = MarketContextBuilder(config).run()

        print("Market context build: OK")
        print(f"Context datasets written: {len(result.context_paths)}")
        print(f"Alignment summary: {result.summary_path}")
        print(f"Unavailable rows: {result.unavailable_rows_path}")
        print(f"Context manifest: {result.manifest_path}")
        return 0

    except (
        FileNotFoundError,
        KeyError,
        ValueError,
        AlignmentError,
        DXYBuildError,
        ContextBuildError,
    ) as error:
        print(
            f"Market context build failed: {error}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
