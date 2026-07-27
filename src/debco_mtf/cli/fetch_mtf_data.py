"""Fetch, audit, align, and store multi-timeframe MT5 history."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from debco_mtf.data.config import load_data_config
from debco_mtf.data.fetcher import DataPipelineError, MTFDataFetcher
from debco_mtf.data.mt5_client import MT5Client, MT5ConnectionError


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""

    parser = argparse.ArgumentParser(description="Build the DebCo M5/M15/H1 raw-data layer.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/data_config.json"),
        help="Path to the local JSON data configuration.",
    )
    return parser


def main() -> int:
    """Run the multi-timeframe historical-data pipeline."""

    args = build_parser().parse_args()

    try:
        config = load_data_config(args.config)

        with MT5Client(config) as client:
            session = client.connect()
            print(f"MT5 connected: {session.terminal_name} / {session.account_server}")

            result = MTFDataFetcher(config).run()

        print("MTF data pipeline: OK")
        print(f"Common start UTC: {result.common_start_utc}")
        print(f"Common end exclusive UTC: {result.common_end_exclusive_utc}")
        print(f"Datasets written: {len(result.dataset_paths)}")
        print(f"Audit summary: {result.audit_summary_path}")
        print(f"Gap report: {result.gap_report_path}")
        print(f"Manifest: {result.manifest_path}")

        return 0

    except (
        FileNotFoundError,
        ValueError,
        MT5ConnectionError,
        DataPipelineError,
    ) as error:
        print(f"MTF data pipeline failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
