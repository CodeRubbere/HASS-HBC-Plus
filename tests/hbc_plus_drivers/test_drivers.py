"""hbc_plus_drivers: the HBC+ bridge contract on top of HomePower's drivers.

Most tests run a real HomePower driver (Marstek Venus E v1/v2 over Modbus TCP) against a fake Modbus server on
127.0.0.1, through Home Assistant: setup from YAML, the five src sensors, src_controlled and hbc_plus_drivers.set.
"""
from __future__ import annotations

import time

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component

from custom_components.hbc_plus_drivers.const import DOMAIN
from custom_components.hbc_plus_drivers.homepower.core.models import Mode
from custom_components.hbc_plus_drivers.homepower.core.profiles import PROFILES
from custom_components.hbc_plus_drivers.slot import ENTITY_ADAPTER_DRIVERS, VENDOR_DRIVERS, SlotRunner

from .fake_modbus import FakeModbusServer, marstek_e_v12

RS485_ON, RS485_OFF = 0x55AA, 0x55BB


@pytest.fixture
async def marstek(socket_enabled):
    server = FakeModbusServer()
    await server.start()
    marstek_e_v12(server)
    yield server
    await server.stop()


async def _setup(hass: HomeAssistant, server: FakeModbusServer, control: bool, **extra) -> None:
    conf = {DOMAIN: {"batteries": [{"slot": 2, "profile": "marstek_venus", "control": control,
                                    "connection": {"host": "127.0.0.1", "port": server.port, "model": "e_v12"}, **extra}]}}
    assert await async_setup_component(hass, DOMAIN, conf)
    await hass.async_block_till_done()
    await _read(hass)


async def _read(hass: HomeAssistant) -> None:
    await hass.data[DOMAIN]._read_all()
    await hass.async_block_till_done()


def _state(hass: HomeAssistant, entity_id: str) -> str:
    st = hass.states.get(entity_id)
    assert st is not None, f"{entity_id} missing"
    return st.state


async def test_monitor_only_reads_and_never_writes(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=False)
    assert float(_state(hass, "sensor.hbc_b2_src_power")) == -300          # + charging, as HBC+
    assert float(_state(hass, "sensor.hbc_b2_src_soc")) == 55
    assert float(_state(hass, "sensor.hbc_b2_src_capacity")) == 5.12        # from the battery (32105), not hbc_config
    assert float(_state(hass, "sensor.hbc_b2_src_max_charge_power")) == 2500
    assert float(_state(hass, "sensor.hbc_b2_src_max_discharge_power")) == 2500
    assert _state(hass, "binary_sensor.hbc_b2_src_controlled") == "off"
    assert "monitor only" in hass.states.get("binary_sensor.hbc_b2_src_controlled").attributes["reason"]
    attrs = hass.states.get("sensor.hbc_b2_src_power").attributes
    assert attrs["profile"] == "marstek_venus" and attrs["driver"] == "marstek" and attrs["mode"] == "auto"
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "charge", "power_w": 800}, blocking=True)
    assert marstek.writes == []


async def test_commands_reach_the_battery(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True)
    assert _state(hass, "binary_sensor.hbc_b2_src_controlled") == "on"

    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "charge", "power_w": 800}, blocking=True)
    assert marstek.writes == [(42000, [RS485_ON]), (42021, [0]), (42020, [800]), (42010, [1])]

    marstek.writes.clear()
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "discharge", "power_w": 9000}, blocking=True)
    assert (42021, [2500]) in marstek.writes and marstek.writes[-1] == (42010, [2])      # capped at the battery's limit

    marstek.writes.clear()
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "stop", "power_w": 0}, blocking=True)
    assert marstek.writes[-1] == (42010, [0]) and marstek.holding[42000] == RS485_ON     # Hold: RS485 on, no force

    marstek.writes.clear()
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "firmware"}, blocking=True)
    assert marstek.writes == [(42010, [0]), (42000, [RS485_OFF])]                       # back to the Marstek app's mode
    assert hass.data[DOMAIN].slots[2].desired is None


async def test_charge_at_zero_watt_is_a_stop(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True)
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "charge", "power_w": 0}, blocking=True)
    assert marstek.writes[-1] == (42010, [0])
    assert hass.data[DOMAIN].slots[2].desired.mode is Mode.HOLD


async def test_safety_net_hands_back_without_hbc(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True)
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "charge", "power_w": 500}, blocking=True)
    runner = hass.data[DOMAIN].slots[2]
    runner.last_set = time.monotonic() - runner.command_timeout_s - 1          # HBC+ went quiet
    marstek.writes.clear()
    await _read(hass)
    assert marstek.writes == [(42010, [0]), (42000, [RS485_OFF])]
    assert runner.desired is None


async def test_stopping_home_assistant_hands_back(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True)
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "discharge", "power_w": 300}, blocking=True)
    marstek.writes.clear()
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert marstek.writes == [(42010, [0]), (42000, [RS485_OFF])]


async def test_offline_battery_is_unavailable_and_not_controlled(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True)
    runner = hass.data[DOMAIN].slots[2]
    marstek.down = True
    runner.last_ok = time.monotonic() - 31
    await _read(hass)
    assert _state(hass, "sensor.hbc_b2_src_power") == "unavailable"
    assert _state(hass, "sensor.hbc_b2_src_capacity") == "5.12"                # rated: stays known
    assert _state(hass, "binary_sensor.hbc_b2_src_controlled") == "off"


async def test_config_values_win_over_the_battery(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True, capacity_wh=10240, max_charge_w=2000, max_discharge_w=1800)
    assert float(_state(hass, "sensor.hbc_b2_src_capacity")) == 10.24
    assert float(_state(hass, "sensor.hbc_b2_src_max_charge_power")) == 2000
    await hass.services.async_call(DOMAIN, "set", {"slot": 2, "mode": "discharge", "power_w": 2500}, blocking=True)
    assert (42021, [1800]) in marstek.writes


async def test_unknown_slot_is_refused(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set", {"slot": 5, "mode": "stop"}, blocking=True)


async def test_bad_settings_are_reported_not_fatal(hass: HomeAssistant) -> None:
    conf = {DOMAIN: {"batteries": [
        {"slot": 1, "profile": "huawei_luna2000", "connection": {}},                              # no host
        {"slot": 3, "profile": "goodwe", "entities": {"soc": "sensor.soc"}}]}}                    # no limits, no entities
    assert await async_setup_component(hass, DOMAIN, conf)
    await hass.async_block_till_done()
    slots = hass.data[DOMAIN].slots
    assert "IP address" in slots[1].error
    assert "capacity_wh" in slots[3].error
    assert hass.states.get("binary_sensor.hbc_b1_src_controlled").state == "off"
    assert hass.states.get("sensor.hbc_b1_src_power").state == "unavailable"
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "set", {"slot": 1, "mode": "stop"}, blocking=True)


async def test_duplicate_slot_fails_config(hass: HomeAssistant) -> None:
    conf = {DOMAIN: {"batteries": [{"slot": 1, "profile": "sessy", "connection": {"host": "a", "username": "u", "password": "p"}},
                                   {"slot": 1, "profile": "sessy", "connection": {"host": "b", "username": "u", "password": "p"}}]}}
    assert not await async_setup_component(hass, DOMAIN, conf)


# ---------------------------------------------------------------------------------------------- every profile builds
def _minimal(profile: dict) -> dict:
    """The least hbc_config.yaml needs for a profile (made-up addresses: nothing is contacted)."""
    from custom_components.hbc_plus_drivers.homepower.core.profiles import DRIVERS
    spec = DRIVERS[profile["driver"]]
    conn: dict = {}
    for f in spec.get("connection", []):
        if f.get("req"):
            if f.get("options"):
                conn[f["k"]] = f.get("default") or f["options"][0]["value"]
            else:
                conn[f["k"]] = "SN123" if f["k"] == "sn" else ("dev1" if f["k"] == "device_id" else "192.0.2.10")
    out = {"slot": 1, "profile": profile["id"], "connection": conn, "control": True,
           "capacity_wh": 5000, "max_charge_w": 2000, "max_discharge_w": 2000}
    if spec.get("form") == "entities" or profile["driver"] == "entities":
        out["entities"] = {e["k"]: f"{e['domains'][0]}.x_{e['k']}" for e in spec["entities"]}
        out["mode_map"] = {m["k"]: m["k"] for m in spec.get("mode_map", [])}
    if profile["driver"] == "modbus_generic" and not profile.get("preset_map"):
        out["connection"]["map"] = {"soc": {"addr": 1, "type": "u16"}, "power": {"addr": 2, "type": "i16"}}
    return out


class _NoStore:
    def orig(self, _did):
        return None

    def keep_orig(self, _did, _v):
        pass

    def hw_token(self, _h):
        return None

    def keep_hw_token(self, _h, _t):
        pass


@pytest.mark.parametrize("profile", PROFILES, ids=[p["id"] for p in PROFILES])
async def test_every_homepower_profile_builds(hass: HomeAssistant, profile: dict) -> None:
    runner = SlotRunner(hass, _minimal(profile), _NoStore(), 180)
    runner.build()
    assert runner.adapter is not None
    assert profile["driver"] in VENDOR_DRIVERS or profile["driver"] in ENTITY_ADAPTER_DRIVERS
    modes = runner.supported
    # HBC+ commands map onto what the profile can do, or are refused with a reason
    for mode in ("stop", "charge", "discharge", "firmware"):
        want = {"charge": Mode.CHARGE, "discharge": Mode.DISCHARGE}.get(mode)
        if want is not None and want not in modes:
            with pytest.raises(HomeAssistantError):
                runner.desired_for(mode, 500)
        else:
            d = runner.desired_for(mode, 500)
            assert d.mode in modes or d.mode is Mode.AUTO
    await runner.adapter.close()


async def test_entity_profile_reads_entities(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.pw_soc", "64")
    hass.states.async_set("sensor.pw_power", "-1.5", {"unit_of_measurement": "kW"})
    hass.states.async_set("number.pw_reserve", "20")
    conf = {DOMAIN: {"batteries": [{"slot": 4, "profile": "tesla_powerwall", "capacity_wh": 13500, "max_charge_w": 5000,
                                    "max_discharge_w": 5000, "entities": {"soc": "sensor.pw_soc", "power": "sensor.pw_power",
                                                                          "reserve": "number.pw_reserve"}}]}}
    assert await async_setup_component(hass, DOMAIN, conf)
    await hass.async_block_till_done()
    await _read(hass)
    assert float(_state(hass, "sensor.hbc_b4_src_soc")) == 64
    assert float(_state(hass, "sensor.hbc_b4_src_power")) == 1500             # Powerwall + discharging -> HBC+ + charging
    assert float(_state(hass, "sensor.hbc_b4_src_capacity")) == 13.5
    runner = hass.data[DOMAIN].slots[4]
    with pytest.raises(HomeAssistantError):
        runner.desired_for("discharge", 1000)                                   # Powerwall: no discharge command


async def test_version_sensor_for_the_update_check(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    from custom_components.hbc_plus_drivers.const import VERSION
    await _setup(hass, marstek, control=False)
    assert _state(hass, "sensor.hbc_version_hbc_plus_drivers") == VERSION


async def test_cutoffs_go_with_charge_and_discharge_only(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _setup(hass, marstek, control=True)
    hass.states.async_set("input_number.hbc_b2_charging_cutoff", "95")
    hass.states.async_set("input_number.hbc_b2_discharging_cutoff", "12")
    runner = hass.data[DOMAIN].slots[2]
    c = runner.desired_for("charge", 800)
    assert (c.mode, c.power_w, c.target_soc, c.reserve_soc) == (Mode.CHARGE, 800, 95, None)
    d = runner.desired_for("discharge", 800)
    assert (d.mode, d.target_soc, d.reserve_soc) == (Mode.DISCHARGE, None, 12)
    s = runner.desired_for("stop", 0)
    assert (s.mode, s.target_soc, s.reserve_soc) == (Mode.HOLD, None, None)
