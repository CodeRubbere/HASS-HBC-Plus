"""binary_sensor.hbc_bN_src_controlled: on = HBC+ commands take effect on this slot's battery.
Off while no brand is chosen, 'HBC+ may control' is off (monitor only), the battery is read-only, its limits are not
known yet or it does not answer; the attribute 'reason' says which."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import SlotEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN]
    hub.platform_ready("binary_sensor", lambda n: async_add_entities([ControlledSensor(hub, n)]))


class ControlledSensor(SlotEntity, BinarySensorEntity):
    _attr_icon = "mdi:remote"

    def __init__(self, hub: Any, n: int) -> None:
        SlotEntity.__init__(self, hub, n, "binary_sensor", "controlled", "controlled")

    @property
    def is_on(self) -> bool:
        r = self.runner
        return r is not None and r.controllable

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        r = self.runner
        if r is None:
            return {"reason": "no brand chosen (Batteries view, type HomePower)", "control": False, "supported_modes": []}
        return {"reason": r.not_controlled_reason(), "control": r.control, "battery": r.label, "source": r.source,
                "supported_modes": sorted(m.value for m in r.supported)}
