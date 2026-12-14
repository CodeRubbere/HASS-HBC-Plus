"""What the drivers remember across restarts (HBC+ v2.0).

  orig       per slot: the battery's own settings a driver saved before it took control (work mode, backup reserve,
             EMS mode...), so a hand-back after a restart still puts them back (HomePower's ecoflow_orig)
  hw_tokens  per HomeWizard P1 meter / battery address: the API v2 token paired by a button press
"""
from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import STORE_KEY, STORE_VERSION

SAVE_DELAY_S = 5


class DriverStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, STORE_KEY)
        self.data: dict[str, Any] = {"orig": {}, "hw_tokens": {}}

    async def async_load(self) -> None:
        got = await self._store.async_load()
        if isinstance(got, dict):
            self.data["orig"] = dict(got.get("orig") or {})
            self.data["hw_tokens"] = dict(got.get("hw_tokens") or {})

    def _save(self) -> None:
        self._store.async_delay_save(lambda: self.data, SAVE_DELAY_S)

    async def async_flush(self) -> None:
        await self._store.async_save(self.data)

    # HomePower drivers call these from the event loop (on_orig / tokens / on_token)
    def orig(self, device_id: str) -> dict[str, Any] | None:
        v = self.data["orig"].get(device_id)
        return dict(v) if isinstance(v, dict) else None

    def keep_orig(self, device_id: str, value: dict[str, Any] | None) -> None:
        if value:
            self.data["orig"][device_id] = dict(value)
        elif self.data["orig"].pop(device_id, None) is None:
            return
        self._save()

    def hw_token(self, host: str) -> str | None:
        v = self.data["hw_tokens"].get(host)
        return str(v) if v else None

    def keep_hw_token(self, host: str, token: str) -> None:
        if token:
            self.data["hw_tokens"][host] = token
        elif self.data["hw_tokens"].pop(host, None) is None:
            return
        self._save()
