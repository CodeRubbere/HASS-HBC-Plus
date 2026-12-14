"""HBC+ battery drivers: HomePower's battery drivers for HBC+ v2.0 slots.

Add it once (Settings > Devices & services > Add integration > HBC+ battery drivers), then per slot:
  - on HBC+'s Batteries view: battery type HomePower, the brand, its IP address and 'HBC+ may control'
    (helpers in packages/hbc_plus/drivers/hbc_driver_homepower.yaml), or
  - in YAML, packages/hbc_config.yaml option E, for what the view cannot hold (passwords, API keys, entities,
    limits the battery does not report):

    hbc_plus_drivers:
      batteries:
        - slot: 2
          profile: sessy
          connection: {host: 192.168.1.40, username: !secret sessy_user, password: !secret sessy_password}

Per slot the view wins for the brand, the IP address and control; YAML supplies the rest. A slot runs when it has a
YAML entry, or when its type is HomePower and a brand is chosen on the view.

For every running slot it creates the names HBC+ reads for a bridge battery type (Driver-API v1):
  sensor.hbc_bN_src_power (W, + charging), _soc (%), _capacity (kWh), _max_charge_power, _max_discharge_power (W)
  binary_sensor.hbc_bN_src_controlled   on = HBC+ commands take effect
and the action hbc_plus_drivers.set {slot, mode: stop|charge|discharge|firmware, power_w}, which HBC+ calls for a
slot of battery type HomePower (Node-RED 'Battery driver' and script.hbc_battery_command).
The drivers in homepower/ are HomePower's own (github.com/raymondjstone/HomePower, MIT), copied unchanged.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import voluptuous as vol

from homeassistant.components import persistent_notification
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import CoreState, Event, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_MODE, ATTR_POWER_W, ATTR_SLOT, BRAND_FROM_YAML, CONF_BATTERIES, CONF_CAPACITY_WH, CONF_COMMAND_TIMEOUT,
    CONF_CONNECTION, CONF_CONTROL, CONF_ENTITIES, CONF_INVERT_POWER, CONF_MAX_CHARGE_W, CONF_MAX_DISCHARGE_W,
    CONF_MIN_SOC, CONF_MODE_MAP, CONF_NAME, CONF_PROFILE, CONF_SCAN_INTERVAL, CONF_SLOT, DEFAULT_COMMAND_TIMEOUT_S,
    DEFAULT_SCAN_INTERVAL_S, DOMAIN, HELPER_CONTROL, HELPER_HOST, HELPER_PROFILE, HELPER_TYPE, MODES, REBUILD_DELAY_S,
    SERVICE_SET, SLOTS, TYPE_HOMEPOWER,
)
from .homepower.core.profiles import PROFILE_BY_ID
from .homepower.core.serde import ValidationError
from .slot import SlotRunner
from .store import DriverStore

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
YAML_KEY = f"{DOMAIN}_yaml"
PROFILE_BY_LABEL = {str(p["label"]): pid for pid, p in PROFILE_BY_ID.items()}
_HOST = re.compile(r"^[A-Za-z0-9.\-:\[\]]{1,64}$")
BAD_STATES = ("", "unknown", "unavailable")


def _unique_slots(batteries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[int] = set()
    for b in batteries:
        if b[CONF_SLOT] in seen:
            raise vol.Invalid(f"slot {b[CONF_SLOT]} is configured twice")
        seen.add(b[CONF_SLOT])
    return batteries


BATTERY_SCHEMA = vol.Schema({
    vol.Required(CONF_SLOT): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
    vol.Optional(CONF_PROFILE): vol.In(sorted(PROFILE_BY_ID)),          # optional: the brand can come from the view
    vol.Optional(CONF_NAME): cv.string,
    vol.Optional(CONF_CONNECTION, default={}): vol.Schema({cv.string: vol.Any(cv.string, int, float, bool, dict, list)}),
    vol.Optional(CONF_ENTITIES, default={}): vol.Schema({cv.string: cv.entity_id}),
    vol.Optional(CONF_MODE_MAP, default={}): vol.Schema({cv.string: cv.string}),
    vol.Optional(CONF_INVERT_POWER, default=False): cv.boolean,
    vol.Optional(CONF_CAPACITY_WH): vol.All(vol.Coerce(int), vol.Range(min=100, max=200000)),
    vol.Optional(CONF_MAX_CHARGE_W): vol.All(vol.Coerce(int), vol.Range(min=1, max=50000)),
    vol.Optional(CONF_MAX_DISCHARGE_W): vol.All(vol.Coerce(int), vol.Range(min=1, max=50000)),
    vol.Optional(CONF_MIN_SOC): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    vol.Optional(CONF_CONTROL, default=False): cv.boolean,
})

CONFIG_SCHEMA = vol.Schema({
    DOMAIN: vol.Any(None, vol.Schema({
        vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL_S): vol.All(vol.Coerce(int), vol.Range(min=2, max=300)),
        vol.Optional(CONF_COMMAND_TIMEOUT, default=DEFAULT_COMMAND_TIMEOUT_S): vol.All(vol.Coerce(int), vol.Range(min=60, max=3600)),
        vol.Optional(CONF_BATTERIES, default=[]): vol.All(cv.ensure_list, [BATTERY_SCHEMA], _unique_slots),
    })),
}, extra=vol.ALLOW_EXTRA)

SET_SCHEMA = vol.Schema({
    vol.Required(ATTR_SLOT): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
    vol.Required(ATTR_MODE): vol.In(MODES),
    vol.Optional(ATTR_POWER_W, default=0): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
})


def valid_host(value: str) -> bool:
    v = value.strip()
    if not v or not _HOST.match(v):
        return False
    try:
        ipaddress.ip_address(v.strip("[]"))
        return True
    except ValueError:
        return "." in v or v.isalnum()           # a host name (battery.local) is fine too


class DriversHub:
    """Every slot: its settings (view + YAML), its driver, the read loop and the set action."""

    def __init__(self, hass: HomeAssistant, conf: dict[str, Any] | None) -> None:
        conf = conf or {}
        self.hass = hass
        self.scan_interval = int(conf.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_S))
        self.command_timeout = int(conf.get(CONF_COMMAND_TIMEOUT, DEFAULT_COMMAND_TIMEOUT_S))
        self.yaml: dict[int, dict[str, Any]] = {int(b[CONF_SLOT]): b for b in conf.get(CONF_BATTERIES) or []}
        self.store = DriverStore(hass)
        self.slots: dict[int, SlotRunner] = {}
        self.listeners: dict[int, list[Callable[[], None]]] = {n: [] for n in SLOTS}
        self.adders: dict[str, Callable[[int], None]] = {}   # platform -> adds a slot's entities
        self.with_entities: set[int] = set()
        self._signature: dict[int, str] = {}
        self._busy: set[int] = set()
        self._unsub: list[Any] = []
        self._pending: Any = None
        self._started_unsub: Any = None
        self._lock = asyncio.Lock()
        self._closing = False

    # ------------------------------------------------------------------ settings per slot
    def _state(self, entity_id: str) -> str | None:
        st = self.hass.states.get(entity_id)
        return None if st is None or st.state in BAD_STATES else str(st.state)

    def effective(self, n: int) -> tuple[dict[str, Any] | None, str]:
        """(the settings slot n runs with, where its brand comes from); None when the slot does not run."""
        yaml = self.yaml.get(n)
        label = self._state(HELPER_PROFILE.format(n))
        chosen = PROFILE_BY_LABEL.get(label or "") if label and label != BRAND_FROM_YAML else None
        if yaml is None and (chosen is None or self._state(HELPER_TYPE.format(n)) != TYPE_HOMEPOWER):
            return None, ""
        conf: dict[str, Any] = dict(yaml or {CONF_SLOT: n, CONF_CONNECTION: {}, CONF_ENTITIES: {}, CONF_MODE_MAP: {},
                                             CONF_INVERT_POWER: False, CONF_CONTROL: False})
        conf[CONF_CONNECTION] = dict(conf.get(CONF_CONNECTION) or {})
        source = "hbc_config.yaml"
        if chosen is not None:
            conf[CONF_PROFILE] = chosen
            source = "Batteries view"
        if CONF_PROFILE not in conf:
            return None, ""
        host = self._state(HELPER_HOST.format(n))
        if host and valid_host(host):
            conf[CONF_CONNECTION]["host"] = host.strip()
        control = self._state(HELPER_CONTROL.format(n))
        if control in ("on", "off"):
            conf[CONF_CONTROL] = control == "on"            # the view's switch wins over control: in YAML
        return conf, source

    def watched(self) -> list[str]:
        return [h.format(n) for n in SLOTS for h in (HELPER_PROFILE, HELPER_HOST, HELPER_CONTROL, HELPER_TYPE)]

    async def async_sync(self) -> None:
        """Bring every slot in line with its settings: start, rebuild (another brand or address) or stop it."""
        async with self._lock:
            problems: list[str] = []
            for n in SLOTS:
                conf, source = self.effective(n)
                sig = json.dumps(conf, sort_keys=True, default=str) if conf else ""
                if sig == self._signature.get(n, ""):
                    if n in self.slots and self.slots[n].error:
                        problems.append(self.slots[n].error)
                    continue
                self._signature[n] = sig
                old = self.slots.pop(n, None)
                if old is not None:
                    await old.async_close()                # hands a forced battery back before the new driver starts
                if conf is None:
                    for cb in list(self.listeners[n]):
                        cb()
                    continue
                runner = SlotRunner(self.hass, conf, self.store, self.command_timeout, self.listeners[n], source)
                try:
                    runner.build()
                except (ValidationError, KeyError, ValueError) as err:
                    runner.error = f"slot {n} ({conf.get(CONF_PROFILE)}): {err}"
                    problems.append(runner.error)
                    _LOGGER.error("HBC+ drivers: %s", runner.error)
                self.slots[n] = runner
                _LOGGER.info("HBC+ drivers: B%s is %s (%s, from the %s), control %s", n, runner.label,
                             conf[CONF_CONNECTION].get("host", "-"), source, "on" if runner.control else "off")
                self._add_entities(n)
                for cb in list(self.listeners[n]):
                    cb()
                if runner.adapter is not None and not self._closing:
                    self.hass.async_create_task(self._read_one(runner), f"{DOMAIN} first read B{n}")
            if problems:
                persistent_notification.async_create(
                    self.hass, "Check the HomePower settings of these slots (Batteries view, or hbc_plus_drivers in "
                    "packages/hbc_config.yaml):\n\n" + "\n".join(f"- {p}" for p in problems),
                    title="HBC+ battery drivers", notification_id=f"{DOMAIN}_config")
            else:
                persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_config")

    def _add_entities(self, n: int) -> None:
        if n in self.with_entities or len(self.adders) < len(PLATFORMS):
            return
        self.with_entities.add(n)
        for add in self.adders.values():
            add(n)

    def platform_ready(self, platform: str, add: Callable[[int], None]) -> None:
        """A platform is set up: from now on it adds a slot's entities when the slot first runs."""
        self.adders[platform] = add
        if len(self.adders) == len(PLATFORMS):
            for n in sorted(self.slots):
                self._add_entities(n)

    @callback
    def _changed(self, _event: Event | None = None) -> None:
        if self._pending is not None:
            self._pending()
        self._pending = async_call_later(self.hass, REBUILD_DELAY_S, self._delayed_sync)

    async def _delayed_sync(self, _now: Any) -> None:
        self._pending = None
        await self.async_sync()

    # ------------------------------------------------------------------ running
    async def async_start(self) -> None:
        await self.store.async_load()
        await self.async_sync()
        self._unsub.append(async_track_state_change_event(self.hass, self.watched(), self._changed))
        self._unsub.append(async_track_time_interval(self.hass, self._tick, timedelta(seconds=self.scan_interval),
                                                     name=f"{DOMAIN} read"))
        if self.hass.state is not CoreState.running:
            # the view's helpers get their restored state while Home Assistant starts: look again once it runs
            self._started_unsub = self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, self._on_started)

    @callback
    def _on_started(self, event: Event) -> None:
        self._started_unsub = None
        self._changed(event)

    async def _read_one(self, runner: SlotRunner) -> None:
        if runner.n in self._busy or self._closing:
            return                                       # the previous read is still running (a slow cloud API)
        self._busy.add(runner.n)
        try:
            await runner.async_update()
        except Exception:  # noqa: BLE001 - one battery must never stop the others
            _LOGGER.exception("%s: read cycle failed", runner.slot)
        finally:
            self._busy.discard(runner.n)

    async def _read_all(self) -> None:
        await asyncio.gather(*(self._read_one(r) for r in list(self.slots.values()) if r.adapter is not None))

    @callback
    def _tick(self, _now: Any) -> None:
        self.hass.async_create_task(self._read_all(), f"{DOMAIN} read")

    async def async_set(self, call: ServiceCall) -> None:
        slot = int(call.data[ATTR_SLOT])
        runner = self.slots.get(slot)
        if runner is None:
            raise ServiceValidationError(f"B{slot} has no HomePower battery: choose its brand on the Batteries view "
                                         "(type HomePower) or under hbc_plus_drivers in hbc_config.yaml")
        await runner.async_set(str(call.data[ATTR_MODE]), float(call.data.get(ATTR_POWER_W, 0)))

    async def async_stop(self, _event: Event | None = None) -> None:
        """Hand every forced battery back to its own control, then close the connections."""
        self._closing = True
        if self._started_unsub is not None:
            self._started_unsub()
            self._started_unsub = None
        if self._pending is not None:
            self._pending()
            self._pending = None
        for u in self._unsub:
            u()
        self._unsub.clear()
        await asyncio.gather(*(r.async_close() for r in self.slots.values()), return_exceptions=True)
        await self.store.async_flush()


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """YAML (option E) is optional: it adds the integration if it is not there yet, and gives the slots' extras."""
    if DOMAIN in config:
        hass.data[YAML_KEY] = config[DOMAIN] or {}
        if not hass.config_entries.async_entries(DOMAIN):
            hass.async_create_task(hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_IMPORT}, data={}))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hub = DriversHub(hass, hass.data.get(YAML_KEY))
    hass.data[DOMAIN] = hub
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await hub.async_start()
    hass.services.async_register(DOMAIN, SERVICE_SET, hub.async_set, schema=SET_SCHEMA)
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, hub.async_stop))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hub: DriversHub | None = hass.data.get(DOMAIN)
    if hub is not None:
        await hub.async_stop()
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data.pop(DOMAIN, None)
        hass.services.async_remove(DOMAIN, SERVICE_SET)
    return ok
