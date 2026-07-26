"""Tests for the MetaTrader 5 connection wrapper."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from debco_mtf.data.config import DataConfig
from debco_mtf.data.mt5_client import MT5Client, MT5ConnectionError
from tests.test_data_config import valid_config_dict


class FakeMT5Backend:
    """Small MT5 test double used by connection tests."""

    def __init__(self, initialize_result: bool = True, missing_symbol: str | None = None) -> None:
        self.initialize_result = initialize_result
        self.missing_symbol = missing_symbol
        self.shutdown_called = False
        self.selected_symbols: list[str] = []

    def initialize(self, *args, **kwargs) -> bool:
        return self.initialize_result

    def last_error(self) -> tuple[int, str]:
        return 500, "fake error"

    def symbol_info(self, symbol: str) -> SimpleNamespace | None:
        if symbol == self.missing_symbol:
            return None
        return SimpleNamespace(name=symbol, visible=True)

    def symbol_select(self, symbol: str, enabled: bool) -> bool:
        if enabled:
            self.selected_symbols.append(symbol)
        return True

    def terminal_info(self) -> SimpleNamespace:
        return SimpleNamespace(name="Fake Terminal", path="C:/Fake/terminal64.exe")

    def account_info(self) -> SimpleNamespace:
        return SimpleNamespace(login=123456, server="Fake-Demo")

    def version(self) -> tuple[int, int, str]:
        return 500, 1, "2026-01-01"

    def shutdown(self) -> None:
        self.shutdown_called = True


def test_mt5_client_connects_and_selects_enabled_symbols() -> None:
    config = DataConfig.model_validate(valid_config_dict())
    backend = FakeMT5Backend()
    client = MT5Client(config=config, backend=backend)
    session = client.connect()
    assert session.account_login == 123456
    assert session.account_server == "Fake-Demo"
    assert len(session.selected_symbols) == 7
    assert backend.selected_symbols == [symbol.mt5 for symbol in config.enabled_symbols]
    client.shutdown()
    assert backend.shutdown_called is True


def test_mt5_initialize_failure_is_reported() -> None:
    config = DataConfig.model_validate(valid_config_dict())
    backend = FakeMT5Backend(initialize_result=False)
    client = MT5Client(config=config, backend=backend)
    with pytest.raises(MT5ConnectionError, match="initialize failed"):
        client.connect()


def test_missing_symbol_is_reported_and_connection_is_closed() -> None:
    config = DataConfig.model_validate(valid_config_dict())
    backend = FakeMT5Backend(missing_symbol="USDSEK")
    client = MT5Client(config=config, backend=backend)
    with pytest.raises(MT5ConnectionError, match="does not exist"):
        client.connect()
    assert backend.shutdown_called is True
