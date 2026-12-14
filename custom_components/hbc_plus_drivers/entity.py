"""Base entity: one slot's value under the fixed name HBC+ reads (sensor.hbc_bN_src_*). It follows the slot's
driver, which is rebuilt when the brand or the address changes on the Batteries view."""
from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, VERSION
from .slot import SlotRunner

if TYPE_CHECKING:
    from . import DriversHub


class SlotEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = False

    def __init__(self, hub: DriversHub, n: int, domain: str, key: str, name: str) -> None:
        self.hub = hub
        self.n = n
        self.entity_id = f"{domain}.hbc_b{n}_src_{key}"            # the name HBC+ looks for, not one made from the name
        self._attr_unique_id = f"{DOMAIN}_b{n}_src_{key}"
        self._attr_name = f"HBC B{n} src {name}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"b{n}")}, name=f"HBC+ B{n} (HomePower)",
                                            manufacturer="HBC+ / HomePower", sw_version=f"HBC+ drivers {VERSION}")

    @property
    def runner(self) -> SlotRunner | None:
        return self.hub.slots.get(self.n)

    async def async_added_to_hass(self) -> None:
        self.hub.listeners[self.n].append(self.async_write_ha_state)

    async def async_will_remove_from_hass(self) -> None:
        if self.async_write_ha_state in self.hub.listeners[self.n]:
            self.hub.listeners[self.n].remove(self.async_write_ha_state)
