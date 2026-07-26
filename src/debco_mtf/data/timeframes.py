"""MetaTrader 5 timeframe definitions."""

from typing import Final

import MetaTrader5 as mt5

MT5_TIMEFRAMES: Final[dict[str, int]] = {
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "H1": mt5.TIMEFRAME_H1,
}

TIMEFRAME_SECONDS: Final[dict[str, int]] = {
    "M5": 5 * 60,
    "M15": 15 * 60,
    "H1": 60 * 60,
}


def resolve_mt5_timeframe(name: str) -> int:
    """Resolve a configured timeframe to an MT5 constant."""
    try:
        return MT5_TIMEFRAMES[name]
    except KeyError as error:
        supported = ", ".join(sorted(MT5_TIMEFRAMES))
        raise ValueError(f"Unsupported timeframe {name!r}. Supported: {supported}") from error


def timeframe_seconds(name: str) -> int:
    """Return timeframe duration in seconds."""
    try:
        return TIMEFRAME_SECONDS[name]
    except KeyError as error:
        supported = ", ".join(sorted(TIMEFRAME_SECONDS))
        raise ValueError(f"Unsupported timeframe {name!r}. Supported: {supported}") from error
