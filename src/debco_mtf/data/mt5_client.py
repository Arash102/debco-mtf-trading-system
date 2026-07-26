"""Safe MetaTrader 5 connection wrapper."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import MetaTrader5 as mt5

from debco_mtf.data.config import DataConfig


class MT5ConnectionError(RuntimeError):
    """Raised when the MetaTrader 5 connection cannot be established."""


@dataclass(frozen=True)
class MT5SessionInfo:
    """Non-sensitive information about an active MT5 session."""

    version: tuple[int, int, str] | None
    terminal_name: str | None
    terminal_path: str | None
    account_login: int | None
    account_server: str | None
    selected_symbols: tuple[str, ...]


class MT5Client:
    """Connect to MetaTrader 5 and validate configured symbols."""

    def __init__(self, config: DataConfig, backend: Any = mt5) -> None:
        self.config = config
        self._backend = backend
        self._connected = False

    @staticmethod
    def _read_environment_variable(variable_name: str | None) -> str | None:
        if variable_name is None:
            return None
        value = os.getenv(variable_name)
        if value is None or not value.strip():
            raise MT5ConnectionError(f"Required environment variable is missing: {variable_name}")
        return value.strip()

    def connect(self) -> MT5SessionInfo:
        """Initialize MT5 and make all enabled symbols available."""
        terminal = self.config.terminal
        initialize_kwargs: dict[str, object] = {
            "timeout": terminal.timeout_ms,
            "portable": terminal.portable,
        }
        login_value = self._read_environment_variable(terminal.login_env)
        password_value = self._read_environment_variable(terminal.password_env)
        server_value = self._read_environment_variable(terminal.server_env)

        if login_value is not None:
            try:
                initialize_kwargs["login"] = int(login_value)
            except ValueError as error:
                raise MT5ConnectionError(f"{terminal.login_env} must contain an integer login") from error
        if password_value is not None:
            initialize_kwargs["password"] = password_value
        if server_value is not None:
            initialize_kwargs["server"] = server_value

        if terminal.path:
            initialized = self._backend.initialize(terminal.path, **initialize_kwargs)
        else:
            initialized = self._backend.initialize(**initialize_kwargs)

        if not initialized:
            raise MT5ConnectionError(f"MT5 initialize failed: {self._backend.last_error()}")

        self._connected = True
        selected_symbols: list[str] = []
        try:
            for symbol in self.config.enabled_symbols:
                if self._backend.symbol_info(symbol.mt5) is None:
                    raise MT5ConnectionError(f"Configured MT5 symbol does not exist: {symbol.mt5}")
                if not self._backend.symbol_select(symbol.mt5, True):
                    raise MT5ConnectionError(
                        f"MT5 symbol selection failed for {symbol.mt5}: {self._backend.last_error()}"
                    )
                selected_symbols.append(symbol.mt5)

            terminal_info = self._backend.terminal_info()
            account_info = self._backend.account_info()
            return MT5SessionInfo(
                version=self._backend.version(),
                terminal_name=getattr(terminal_info, "name", None),
                terminal_path=getattr(terminal_info, "path", None),
                account_login=getattr(account_info, "login", None),
                account_server=getattr(account_info, "server", None),
                selected_symbols=tuple(selected_symbols),
            )
        except Exception:
            self.shutdown()
            raise

    def shutdown(self) -> None:
        """Close the active MetaTrader 5 connection."""
        if self._connected:
            self._backend.shutdown()
            self._connected = False

    def __enter__(self) -> MT5Client:
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.shutdown()
