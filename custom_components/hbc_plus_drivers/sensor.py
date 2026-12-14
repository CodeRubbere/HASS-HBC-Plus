"""The five values HBC+ reads per bridge slot: sensor.hbc_bN_src_power / _soc / _capacity / _max_charge_power /
_max_discharge_power. Unavailable while the slot has no brand, the battery does not answer (more than 30 s) or the
value is not known. And sensor.hbc_version_hbc_plus_drivers for HBC+'s update check."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_CAPACITY_WH, CONF_MAX_CHARGE_W, CONF_MAX_DISCHARGE_W, DOMAIN, VERSION
from .entity import SlotEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    hub = hass.data[DOMAIN]
    async_add_entities([VersionSensor()])

    def add(n: int) -> None:
        async_add_entities([PowerSensor(hub, n), SocSensor(hub, n), CapacitySensor(hub, n),
                            LimitSensor(hub, n, "max_charge_power", "max charge power", CONF_MAX_CHARGE_W),
                            LimitSensor(hub, n, "max_discharge_power", "max discharge power", CONF_MAX_DISCHARGE_W)])
    hub.platform_ready("sensor", add)


class _SrcSensor(SlotEntity, SensorEntity):
    def __init__(self, hub: Any, n: int, key: str, name: str) -> None:
        SlotEntity.__init__(self, hub, n, "sensor", key, name)

    def _value(self) -> float | None:
        raise NotImplementedError

    @property
    def available(self) -> bool:
        r = self.runner
        return r is not None and r.error is None and r.online and self._value() is not None

    @property
    def native_value(self) -> float | None:
        v = self._value()
        return None if v is None else round(float(v), 3)


class PowerSensor(_SrcSensor):
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0

    def __init__(self, hub: Any, n: int) -> None:
        super().__init__(hub, n, "power", "power")

    def _value(self) -> float | None:
        r = self.runner
        a = r.actual if r is not None else None
        return a.power_w if a is not None and a.online else None            # HomePower: + charging, as HBC+

    @property
    def available(self) -> bool:
        r = self.runner
        return r is not None and r.error is None and r.online and r.actual is not None

    @property
    def native_value(self) -> float | None:
        r = self.runner
        a = r.actual if r is not None else None
        if a is None or a.power_w is None:
            return None
        return round(float(a.power_w), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        r = self.runner
        return r.details() if r is not None else {}


class SocSensor(_SrcSensor):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0

    def __init__(self, hub: Any, n: int) -> None:
        super().__init__(hub, n, "soc", "SoC")

    def _value(self) -> float | None:
        r = self.runner
        a = r.actual if r is not None else None
        return a.soc if a is not None and a.online else None


class CapacitySensor(_SrcSensor):
    _attr_device_class = SensorDeviceClass.ENERGY_STORAGE
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2

    def __init__(self, hub: Any, n: int) -> None:
        super().__init__(hub, n, "capacity", "capacity")

    def _value(self) -> float | None:
        r = self.runner
        if r is None or r.cfg is None or CONF_CAPACITY_WH in r.unknown:
            return None
        return r.cfg.caps.capacity_wh / 1000

    @property
    def available(self) -> bool:                     # a rated value: also while the battery is briefly offline
        r = self.runner
        return r is not None and r.error is None and self._value() is not None


class LimitSensor(_SrcSensor):
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0

    def __init__(self, hub: Any, n: int, key: str, name: str, conf_key: str) -> None:
        super().__init__(hub, n, key, name)
        self._conf_key = conf_key

    def _value(self) -> float | None:
        r = self.runner
        if r is None or r.cfg is None or self._conf_key in r.unknown:
            return None
        rated = r.cfg.caps.max_charge_w if self._conf_key == CONF_MAX_CHARGE_W else r.cfg.caps.max_discharge_w
        # what the battery can take or give now, where it says (an Anker in the cold charges slower): never above rated
        a = r.actual
        now = None
        if a is not None and a.online:
            now = a.avail_charge_w if self._conf_key == CONF_MAX_CHARGE_W else a.avail_discharge_w
        return float(min(rated, now)) if isinstance(now, (int, float)) and now >= 0 else float(rated)

    @property
    def available(self) -> bool:
        r = self.runner
        return r is not None and r.error is None and self._value() is not None


class VersionSensor(SensorEntity):
    """sensor.hbc_version_hbc_plus_drivers: the version of this integration, for HBC+'s update check (outdated parts)."""

    _attr_should_poll = False
    _attr_icon = "mdi:tag-outline"
    _attr_name = "HBC version hbc_plus_drivers"
    _attr_unique_id = f"{DOMAIN}_version"
    _attr_native_value = VERSION

    def __init__(self) -> None:
        self.entity_id = "sensor.hbc_version_hbc_plus_drivers"
