"""Check connection and configured-symbol availability in MetaTrader 5."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from debco_mtf.data.config import load_data_config
from debco_mtf.data.mt5_client import MT5Client, MT5ConnectionError


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(description="Validate the DebCo MetaTrader 5 connection.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/data_config.json"),
        help="Path to the local JSON data configuration.",
    )
    return parser


def main() -> int:
    """Run the MT5 connection check."""
    args = build_parser().parse_args()
    try:
        config = load_data_config(args.config)
        with MT5Client(config) as client:
            session = client.connect()
            print("MT5 connection: OK")
            print(f"Terminal version: {session.version}")
            print(f"Terminal name: {session.terminal_name}")
            print(f"Terminal path: {session.terminal_path}")
            print(f"Account login: {session.account_login}")
            print(f"Account server: {session.account_server}")
            print("Selected symbols: " + ", ".join(session.selected_symbols))
        return 0
    except (FileNotFoundError, ValueError, MT5ConnectionError) as error:
        print(f"MT5 connection check failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
