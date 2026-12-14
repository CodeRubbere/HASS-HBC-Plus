"""The brand chosen on HBC+'s Batteries view (hbc_driver_homepower.yaml helpers): brand, IP address and 'HBC+ may
control' per slot, merged with what hbc_config.yaml adds, and the integration added without any YAML."""
from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

import pytest

from custom_components.hbc_plus_drivers.const import BRAND_FROM_YAML, DOMAIN
from custom_components.hbc_plus_drivers.homepower.core.profiles import PROFILE_BY_ID

from .fake_modbus import FakeModbusServer, marstek_e_v12

MARSTEK = PROFILE_BY_ID["marstek_venus"]["label"]
HUAWEI = PROFILE_BY_ID["huawei_luna2000"]["label"]
RS485_ON, RS485_OFF = 0x55AA, 0x55BB


@pytest.fixture
async def marstek(socket_enabled):
    server = FakeModbusServer()
    await server.start()
    marstek_e_v12(server)
    yield server
    await server.stop()


def _view(hass: HomeAssistant, n: int, brand: str, host: str = "", control: str = "off", kind: str = "HomePower") -> None:
    hass.states.async_set(f"input_select.hbc_b{n}_type", kind)
    hass.states.async_set(f"input_select.hbc_b{n}_homepower_brand", brand)
    hass.states.async_set(f"input_text.hbc_b{n}_homepower_host", host)
    hass.states.async_set(f"input_boolean.hbc_b{n}_homepower_control", control)


async def _sync(hass: HomeAssistant) -> None:
    hub = hass.data[DOMAIN]
    await hub.async_sync()
    await hass.async_block_till_done()
    await hub._read_all()
    await hass.async_block_till_done()


async def test_added_without_yaml_from_the_ui(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("sensor.hbc_version_hbc_plus_drivers") is not None
    assert hass.states.get("sensor.hbc_b1_src_power") is None                  # no brand chosen anywhere: no slot entities
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert again["type"] is FlowResultType.ABORT


async def _entry(hass: HomeAssistant, yaml: dict | None = None) -> None:
    if yaml is not None:
        assert await async_setup_component(hass, DOMAIN, {DOMAIN: yaml})
    else:
        MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, title="HBC+ battery drivers").add_to_hass(hass)
        assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()


async def test_brand_and_address_from_the_view(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    # the view has the brand and the address; YAML only the port and the Marstek model of this test battery
    await _entry(hass, {"batteries": [{"slot": 3, "connection": {"port": marstek.port, "model": "e_v12"}}]})
    assert 3 not in hass.data[DOMAIN].slots or hass.data[DOMAIN].slots[3].error   # no brand yet
    _view(hass, 3, MARSTEK, host="127.0.0.1", control="on")
    await _sync(hass)
    runner = hass.data[DOMAIN].slots[3]
    assert runner.error is None and runner.source == "Batteries view" and runner.profile == "marstek_venus"
    assert float(hass.states.get("sensor.hbc_b3_src_soc").state) == 55
    assert hass.states.get("binary_sensor.hbc_b3_src_controlled").state == "on"
    assert hass.states.get("sensor.hbc_b3_src_power").attributes["battery"] == MARSTEK
    await hass.services.async_call(DOMAIN, "set", {"slot": 3, "mode": "charge", "power_w": 400}, blocking=True)
    assert marstek.writes[-1] == (42010, [1])


async def test_view_switch_wins_over_yaml_control(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _entry(hass, {"batteries": [{"slot": 2, "profile": "marstek_venus", "control": True,
                                       "connection": {"host": "127.0.0.1", "port": marstek.port, "model": "e_v12"}}]})
    _view(hass, 2, BRAND_FROM_YAML, control="off")
    await _sync(hass)
    assert hass.data[DOMAIN].slots[2].source == "hbc_config.yaml"
    assert hass.states.get("binary_sensor.hbc_b2_src_controlled").state == "off"
    hass.states.async_set("input_boolean.hbc_b2_homepower_control", "on")
    await _sync(hass)
    assert hass.states.get("binary_sensor.hbc_b2_src_controlled").state == "on"


async def test_brand_without_type_homepower_does_not_run(hass: HomeAssistant) -> None:
    await _entry(hass)
    _view(hass, 4, HUAWEI, host="192.0.2.50", kind="Marstek Venus E (Modbus)")
    await _sync(hass)
    assert 4 not in hass.data[DOMAIN].slots
    hass.states.async_set("input_select.hbc_b4_type", "HomePower")
    await _sync(hass)
    assert hass.data[DOMAIN].slots[4].profile == "huawei_luna2000"
    assert hass.data[DOMAIN].slots[4].conf["connection"]["host"] == "192.0.2.50"
    await hass.data[DOMAIN].slots[4].adapter.close()


async def test_brand_without_address_is_reported(hass: HomeAssistant) -> None:
    await _entry(hass)
    _view(hass, 5, HUAWEI, host="")
    await _sync(hass)
    assert "IP address" in hass.data[DOMAIN].slots[5].error
    assert "no brand" not in hass.states.get("binary_sensor.hbc_b5_src_controlled").attributes["reason"]


async def test_new_address_rebuilds_and_hands_back(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _entry(hass, {"batteries": [{"slot": 3, "connection": {"port": marstek.port, "model": "e_v12"}}]})
    _view(hass, 3, MARSTEK, host="127.0.0.1", control="on")
    await _sync(hass)
    await hass.services.async_call(DOMAIN, "set", {"slot": 3, "mode": "discharge", "power_w": 300}, blocking=True)
    first = hass.data[DOMAIN].slots[3]
    marstek.writes.clear()
    hass.states.async_set("input_text.hbc_b3_homepower_host", "localhost")
    await _sync(hass)
    assert marstek.writes[:2] == [(42010, [0]), (42000, [RS485_OFF])]            # the old driver handed it back first
    assert hass.data[DOMAIN].slots[3] is not first
    assert hass.data[DOMAIN].slots[3].conf["connection"]["host"] == "localhost"


async def test_clearing_the_brand_stops_the_slot(hass: HomeAssistant, marstek: FakeModbusServer) -> None:
    await _entry(hass, {"batteries": [{"slot": 3, "connection": {"port": marstek.port, "model": "e_v12"}}]})
    _view(hass, 3, MARSTEK, host="127.0.0.1", control="on")
    await _sync(hass)
    hass.states.async_set("input_select.hbc_b3_homepower_brand", BRAND_FROM_YAML)
    await _sync(hass)
    assert 3 not in hass.data[DOMAIN].slots
    assert hass.states.get("sensor.hbc_b3_src_power").state == "unavailable"
    assert "no brand" in hass.states.get("binary_sensor.hbc_b3_src_controlled").attributes["reason"]


async def test_helper_options_match_the_catalogue() -> None:
    """The brand list in hbc_driver_homepower.yaml is the profile catalogue of the vendored HomePower, A-Z."""
    import os

    from homeassistant.util.yaml import loader
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    pkg = loader.load_yaml(os.path.join(root, "packages", "hbc_plus", "drivers", "hbc_driver_homepower.yaml"))
    labels = sorted((str(p["label"]) for p in PROFILE_BY_ID.values()), key=str.casefold)   # A-Z
    for n in range(1, 7):
        assert pkg["input_select"][f"hbc_b{n}_homepower_brand"]["options"] == [BRAND_FROM_YAML] + labels
