"""One HBC+ slot (B1..B6) driven by a HomePower driver.

The slot reads the battery every scan interval and carries out the HBC+ Driver-API v1 commands
(stop / charge / discharge / firmware with a power in W) that HBC+ sends through hbc_plus_drivers.set.
It does what HomePower's coordinator does around a driver, and nothing more:
  - build the driver from HomePower's own battery catalogue and validation (homepower/core/serde.py)
  - ask the battery for its capacity and power limits (probe) when hbc_config.yaml does not give them
  - send a command (apply), renew one that runs out on the battery's side (renew), feed a comms watchdog (keepalive)
  - keep what a driver remembers of the battery's own settings (orig) across restarts, to put them back on hand-back
It never plans: HBC+ decides. Two safety nets of its own:
  - control off (the default): monitor only, nothing is ever written to the battery
  - no command from HBC+ for command_timeout seconds while the battery is forced: hand it back to its own control
"""
from __future__ import annotations

import asyncio
import dataclasses
import importlib
import logging
import time
from collections.abc import Callable
from functools import partial
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    APPLY_TIMEOUT_S, CONF_CAPACITY_WH, CONF_CONNECTION, CONF_CONTROL, CONF_ENTITIES, CONF_INVERT_POWER,
    CONF_MAX_CHARGE_W, CONF_MAX_DISCHARGE_W, CONF_MIN_SOC, CONF_MODE_MAP, CONF_NAME, CONF_PROFILE, CONF_SLOT,
    HANDBACK_TIMEOUT_S, KEEPALIVE_EVERY_S, OFFLINE_GRACE_S, READ_TIMEOUT_S,
)
from .homepower.adapters.base import DeviceAdapter
from .homepower.adapters.direct import DirectAdapter
from .homepower.core.models import Actual, Desired, DeviceConfig, Mode
from .homepower.core.profiles import PROFILE_BY_ID
from .homepower.core.serde import ValidationError, device_from_dict

_LOGGER = logging.getLogger(__name__)

# HomePower's manager.VENDOR_DRIVERS: driver -> (module, class, what the constructor needs)
VENDOR_DRIVERS: dict[str, tuple[str, str, str]] = {
    "anker_modbus": ("anker", "AnkerModbusDriver", "modbus"),
    "ecoflow_stream": ("ecoflow", "EcoFlowStreamDriver", "ecoflow"),
    "ecoflow_modbus": ("ecoflow_modbus", "EcoFlowModbusDriver", "modbus"),
    "modbus_generic": ("modbus_generic", "GenericModbusDriver", "plain"),
    "apsystems_ezhi": ("apsystems", "EzhiDriver", "http_plain"),
    "alphaess": ("alphaess", "AlphaEssDriver", "modbus"), "huawei": ("huawei", "HuaweiDriver", "modbus"),
    "marstek": ("marstek", "MarstekDriver", "modbus"), "solis": ("solis", "SolisDriver", "modbus"),
    "sungrow": ("sungrow", "SungrowDriver", "modbus"), "solax": ("solax", "SolaxDriver", "modbus"),
    "foxess": ("foxess", "FoxEssDriver", "modbus"), "victron": ("victron", "VictronDriver", "modbus"),
    "sunsynk": ("sunsynk", "SunsynkDriver", "modbus"), "solaredge": ("solaredge", "SolarEdgeDriver", "modbus"),
    "sigenergy": ("sigenergy", "SigenergyDriver", "modbus"),
    "zendure": ("zendure", "ZendureDriver", "http"), "sessy": ("sessy", "SessyDriver", "http"),
    "indevolt": ("indevolt", "IndevoltDriver", "http"),
    "homewizard_battery": ("homewizard_battery", "HomeWizardBatteryDriver", "homewizard"),
    "hoymiles": ("hoymiles", "HoymilesDriver", "hass"), "tesla_powerwall": ("powerwall", "PowerwallDriver", "hass+orig"),
    "zendure_ha": ("zendure_ha", "ZendureHaDriver", "hass+orig"),
}
# drivers HomePower runs through its generic Home Assistant entity adapter (with a strategy of their own)
ENTITY_ADAPTER_DRIVERS = ("entities", "anker_solix_cloud", "goodwe_entities")

PLACEHOLDER_CAPACITY_WH = 1000      # only to pass validation until the battery reports its own (never shown)
PLACEHOLDER_POWER_W = 1


def driver_of(profile: str) -> str:
    return str(PROFILE_BY_ID[profile]["driver"])


def can_probe(profile: str) -> bool:
    return driver_of(profile) not in ENTITY_ADAPTER_DRIVERS


class SlotRunner:
    """The HomePower driver of one HBC+ slot."""

    def __init__(self, hass: HomeAssistant, conf: dict[str, Any], store: Any, command_timeout_s: float,
                 listeners: list[Callable[[], None]] | None = None, source: str = "hbc_config.yaml") -> None:
        self.hass = hass
        self.n: int = int(conf[CONF_SLOT])
        self.slot = f"B{self.n}"
        self.profile: str = conf[CONF_PROFILE]
        self.label: str = str(PROFILE_BY_ID[self.profile]["label"])
        self.driver_name = driver_of(self.profile)
        self.name: str = conf.get(CONF_NAME) or f"HBC B{self.n} {self.label}"
        self.conf = conf
        self.control: bool = bool(conf.get(CONF_CONTROL, False))
        self.command_timeout_s = command_timeout_s
        self._store = store
        # what hbc_config.yaml leaves open, asked from the battery (probe)
        self.unknown: set[str] = {k for k in (CONF_CAPACITY_WH, CONF_MAX_CHARGE_W, CONF_MAX_DISCHARGE_W) if not conf.get(k)}
        self.cfg: DeviceConfig | None = None
        self.adapter: DeviceAdapter | None = None
        self.error: str | None = None             # why the slot cannot be used at all (bad settings)
        self.probe_info: dict[str, Any] = {}
        self._probed = False
        self._probe_tries = 0
        self.actual: Actual | None = None
        self.last_ok: float | None = None         # monotonic time of the last online read
        self.lock = asyncio.Lock()                # one command (apply / renew / keepalive) at a time
        self.desired: Desired | None = None       # the command in force (None = the battery's own control)
        self.last_command: dict[str, Any] | None = None
        self.last_set: float = 0.0                # monotonic time of the last hbc_plus_drivers.set
        self._last_keepalive = 0.0
        self.listeners: list[Callable[[], None]] = listeners if listeners is not None else []
        self.source = source                      # where the brand was chosen: the Batteries view or hbc_config.yaml

    # ------------------------------------------------------------------ building
    def _device_dict(self) -> dict[str, Any]:
        c = self.conf
        return {
            "device_id": f"hbc_b{self.n}", "name": self.name, "kind": self.profile,
            "connection": dict(c.get(CONF_CONNECTION) or {}),
            "entities": dict(c.get(CONF_ENTITIES) or {}), "mode_map": dict(c.get(CONF_MODE_MAP) or {}),
            "invert_power": bool(c.get(CONF_INVERT_POWER, False)),
            "capacity_wh": c.get(CONF_CAPACITY_WH) or PLACEHOLDER_CAPACITY_WH,
            "max_charge_w": c.get(CONF_MAX_CHARGE_W) or PLACEHOLDER_POWER_W,
            "max_discharge_w": c.get(CONF_MAX_DISCHARGE_W) or PLACEHOLDER_POWER_W,
            "min_soc": c.get(CONF_MIN_SOC, 0),
            "control_enabled": self.control,
        }

    def build(self) -> None:
        """Validate the slot with HomePower's own rules and build its driver. Raises ValidationError."""
        if self.unknown and not can_probe(self.profile):
            raise ValidationError(f"{self.label} does not report its capacity and power limits: set "
                                  + ", ".join(sorted(self.unknown)) + f" for slot {self.n} in hbc_config.yaml")
        self.cfg = device_from_dict(self._device_dict())
        self.adapter = self._make_adapter(self.cfg)

    def _make_adapter(self, cfg: DeviceConfig) -> DeviceAdapter:
        driver = cfg.extra.get("driver", "entities")
        if driver in ENTITY_ADAPTER_DRIVERS:
            from .homepower.adapters.ha_entities import HaEntityAdapter

            return HaEntityAdapter(self.hass, cfg)
        module, cls_name, needs = VENDOR_DRIVERS[driver]
        cls = getattr(importlib.import_module(f".homepower.drivers.{module}", __package__), cls_name)
        did = cfg.device_id
        kept = {"orig": self._store.orig(did), "on_orig": partial(self._store.keep_orig, did)}
        if needs == "modbus":
            drv = cls(cfg, **kept)
        elif needs == "plain":
            drv = cls(cfg)
        elif needs == "http":
            drv = cls(cfg, async_get_clientsession(self.hass), **kept)
        elif needs == "http_plain":
            drv = cls(cfg, async_get_clientsession(self.hass))
        elif needs == "ecoflow":
            # no live (MQTT) feed: HBC+ reads every scan interval through the API, as HomePower does with live off
            drv = cls(cfg, async_get_clientsession(self.hass), None, **kept)
        elif needs == "homewizard":
            drv = cls(cfg, async_get_clientsession(self.hass), tokens=self._store.hw_token, on_token=self._store.keep_hw_token)
        elif needs == "hass":
            drv = cls(cfg, self.hass)
        else:                                                          # "hass+orig"
            drv = cls(cfg, self.hass, **kept)
        return DirectAdapter(cfg, drv)

    @property
    def driver(self) -> Any:
        return getattr(self.adapter, "driver", None)

    # ------------------------------------------------------------------ state
    @property
    def caps_known(self) -> bool:
        return not self.unknown

    @property
    def online(self) -> bool:
        return self.last_ok is not None and time.monotonic() - self.last_ok <= OFFLINE_GRACE_S

    @property
    def supported(self) -> frozenset[Mode]:
        return self.cfg.caps.supported_modes if self.cfg else frozenset()

    @property
    def controllable(self) -> bool:
        """HBC+ may drive it: control on, limits known, online, and the profile can do more than its own mode."""
        return bool(self.cfg and self.control and self.caps_known and self.online and len(self.supported) > 1
                    and self.error is None)

    def not_controlled_reason(self) -> str | None:
        if self.error:
            return self.error
        if not self.control:
            return "control is off in hbc_config.yaml (monitor only)"
        if len(self.supported) <= 1:
            return f"{self.label} is read-only"
        if not self.caps_known:
            return "not reported by the battery yet: " + ", ".join(sorted(self.unknown))
        if not self.online:
            return "the battery is not answering"
        return None

    def _notify(self) -> None:
        for cb in list(self.listeners):
            cb()

    # ------------------------------------------------------------------ reading
    async def _probe(self) -> None:
        """Fill the limits hbc_config.yaml leaves open from what the battery reports. Tried on every read until it works."""
        drv = self.driver
        if self._probed or drv is None or not hasattr(drv, "probe") or self.cfg is None:
            return
        self._probe_tries += 1
        try:
            info = await asyncio.wait_for(drv.probe(), READ_TIMEOUT_S)
        except Exception as err:  # noqa: BLE001 - offline, refused...: tried again next time
            if self._probe_tries in (1, 10) or self._probe_tries % 100 == 0:
                _LOGGER.warning("%s (%s): could not read its capacity and limits yet: %s", self.slot, self.label, err)
            return
        self._probed = True
        self.probe_info = {k: v for k, v in (info or {}).items() if isinstance(v, (str, int, float, bool)) or v is None}
        caps = self.cfg.caps
        new: dict[str, Any] = {}
        for key, field in ((CONF_CAPACITY_WH, "capacity_wh"), (CONF_MAX_CHARGE_W, "max_charge_w"),
                           (CONF_MAX_DISCHARGE_W, "max_discharge_w")):
            got = info.get(field) if isinstance(info, dict) else None
            if key in self.unknown and isinstance(got, (int, float)) and got > 0:
                new[field] = int(got)
                self.unknown.discard(key)
        if CONF_MIN_SOC not in self.conf and isinstance(info.get("min_soc"), (int, float)):
            new["min_soc"] = int(info["min_soc"])
        if new:
            self.cfg.caps = dataclasses.replace(caps, **new)
        if self.unknown:
            _LOGGER.warning("%s (%s) does not report %s: set it for slot %s in hbc_config.yaml before HBC+ can drive it",
                            self.slot, self.label, ", ".join(sorted(self.unknown)), self.n)

    async def async_update(self) -> None:
        """One read cycle: probe if needed, read, then the safety net, renew and keep-alive."""
        if self.adapter is None:
            return
        await self._probe()
        try:
            actual = await asyncio.wait_for(self.adapter.read(), READ_TIMEOUT_S)
        except Exception as err:  # noqa: BLE001 - a driver should not raise on read; never stop the loop for it
            _LOGGER.debug("%s read failed: %s", self.slot, err)
            actual = Actual(online=False)
        self.actual = actual
        if actual.online:
            self.last_ok = time.monotonic()
        await self._safety_and_renew()
        self._notify()

    async def _safety_and_renew(self) -> None:
        if self.desired is None or self.desired.mode is Mode.AUTO or not self.control:
            return
        mono = time.monotonic()
        if mono - self.last_set > self.command_timeout_s:
            _LOGGER.warning("%s: no command from HBC+ for %d s while %s: handing the battery back to its own control",
                            self.slot, self.command_timeout_s, self.desired.mode.value)
            await self.hand_back("no command from HBC+")
            return
        async with self.lock:
            try:
                await asyncio.wait_for(self.adapter.renew(), APPLY_TIMEOUT_S)
            except Exception:  # noqa: BLE001 - tried again next cycle; the battery's own timeout is the safe side
                _LOGGER.debug("%s: renewing the command failed", self.slot, exc_info=True)
            if self.cfg and self.cfg.extra.get("watchdog") and mono - self._last_keepalive >= KEEPALIVE_EVERY_S:
                self._last_keepalive = mono
                try:
                    await asyncio.wait_for(self.adapter.keepalive(), APPLY_TIMEOUT_S)
                except Exception:  # noqa: BLE001
                    _LOGGER.debug("%s: keep-alive failed", self.slot, exc_info=True)

    # ------------------------------------------------------------------ commands
    def _cutoffs(self) -> tuple[int | None, int | None]:
        """HBC+'s own SoC limits for this slot (input_number.hbc_bN_charging_cutoff / _discharging_cutoff), for the
        drivers that take a target with a charge or a reserve with a discharge (EcoFlow, Powerwall, Sunsynk, AlphaESS,
        Indevolt, SolaX)."""
        def num(entity_id: str) -> int | None:
            st = self.hass.states.get(entity_id)
            try:
                return int(float(st.state)) if st is not None else None
            except (TypeError, ValueError):
                return None
        return num(f"input_number.hbc_b{self.n}_charging_cutoff"), num(f"input_number.hbc_b{self.n}_discharging_cutoff")

    def desired_for(self, mode: str, power_w: float) -> Desired:
        """The HomePower command for an HBC+ Driver-API v1 command. Raises HomeAssistantError when the battery cannot do it."""
        assert self.cfg is not None
        caps, modes = self.cfg.caps, self.cfg.caps.supported_modes
        target, reserve = self._cutoffs()
        watts = max(0, int(round(float(power_w or 0))))
        if mode == "firmware":
            return Desired(Mode.AUTO)
        if mode in ("charge", "discharge") and watts == 0:
            mode = "stop"
        if mode == "stop":
            if Mode.HOLD in modes:
                return Desired(Mode.HOLD, 0)
            return Desired(Mode.AUTO)                     # no Hold (Solis): its own mode is the nearest to a stop
        want = Mode.CHARGE if mode == "charge" else Mode.DISCHARGE
        if want not in modes:
            raise HomeAssistantError(f"{self.slot} ({self.label}) cannot {mode}: it supports "
                                     + ", ".join(sorted(m.value for m in modes)))
        limit = caps.max_charge_w if want is Mode.CHARGE else caps.max_discharge_w
        watts = min(watts, int(limit)) if limit else watts
        # the target only with a charge and the reserve only with a discharge: a driver that writes them to the battery
        # (HomePower's entity strategies) must not move a reserve on a stop
        if want is Mode.CHARGE:
            return Desired(want, watts if caps.power_control else None, target_soc=target)
        return Desired(want, watts if caps.power_control else None, reserve_soc=reserve)

    async def async_set(self, mode: str, power_w: float) -> None:
        """hbc_plus_drivers.set for this slot. Monitor only (control off): nothing is written, and that is no error."""
        self.last_set = time.monotonic()
        if self.adapter is None or self.cfg is None:
            raise HomeAssistantError(f"{self.slot}: {self.error or 'not set up'}")
        if not self.control:
            _LOGGER.debug("%s: control is off (monitor only), %s not sent", self.slot, mode)
            return
        if not self.caps_known and mode in ("charge", "discharge"):
            raise HomeAssistantError(f"{self.slot}: {self.not_controlled_reason()}")
        desired = self.desired_for(mode, power_w)
        await self._apply(desired)
        self.last_command = {"mode": mode, "power_w": int(round(float(power_w or 0))), "sent": desired.mode.value,
                             "sent_power_w": desired.power_w}
        self._notify()

    async def _apply(self, desired: Desired) -> None:
        assert self.adapter is not None
        async with self.lock:
            try:
                await asyncio.wait_for(self.adapter.apply(desired), APPLY_TIMEOUT_S)
            except asyncio.TimeoutError as err:
                raise HomeAssistantError(f"{self.slot}: the battery did not take the command in {APPLY_TIMEOUT_S} s") from err
            except (ValueError, OSError) as err:
                raise HomeAssistantError(f"{self.slot}: {err}") from err
            except HomeAssistantError:
                raise
            except Exception as err:  # noqa: BLE001 - a vendor error (Modbus, HTTP, cloud): say which battery
                raise HomeAssistantError(f"{self.slot}: sending {desired.mode.value} failed: {err}") from err
        self.desired = None if desired.mode is Mode.AUTO else desired

    async def hand_back(self, why: str) -> None:
        """Back to the battery's own control (HomePower's Auto): on the safety net and when Home Assistant stops."""
        if self.adapter is None or self.desired is None:
            return
        try:
            await asyncio.wait_for(self._apply(Desired(Mode.AUTO)), HANDBACK_TIMEOUT_S)
            self.last_command = {"mode": "firmware", "power_w": 0, "sent": "auto", "sent_power_w": None, "why": why}
        except Exception as err:  # noqa: BLE001 - tried again on the next cycle (the safety net) or not at all (stopping)
            _LOGGER.warning("%s: handing back to its own control failed: %s", self.slot, err)
        self._notify()

    async def async_close(self) -> None:
        await self.hand_back("Home Assistant stops")
        if self.adapter is not None:
            try:
                await asyncio.wait_for(self.adapter.close(), HANDBACK_TIMEOUT_S)
            except Exception:  # noqa: BLE001
                _LOGGER.debug("%s: closing the driver failed", self.slot, exc_info=True)

    # ------------------------------------------------------------------ for the entities
    def details(self) -> dict[str, Any]:
        """Attributes for the src power sensor: what the battery is and what it says beyond the five HBC+ values."""
        a = self.actual
        out: dict[str, Any] = {"profile": self.profile, "battery": self.label, "driver": self.driver_name, "source": self.source,
                               "control": self.control, "online": self.online,
                               "supported_modes": sorted(m.value for m in self.supported)}
        for k in ("model", "serial", "firmware"):
            if self.probe_info.get(k):
                out[k] = self.probe_info[k]
        if a is not None:
            for k in ("mode", "set_power_w", "ac_w", "grid_w", "pv_w", "load_w", "temp_c", "soh", "status", "firmware"):
                v = getattr(a, k, None)
                if v is not None:
                    out[k] = v.value if isinstance(v, Mode) else v
            if a.protected:
                out["protected"] = True
        err = getattr(self.driver, "last_error", None)
        if err:
            out["last_error"] = str(err)
        if self.desired is not None:
            out["forced"] = self.desired.mode.value
        if self.last_command:
            out["last_command"] = self.last_command
        return out


