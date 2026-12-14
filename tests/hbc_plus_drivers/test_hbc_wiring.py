"""The HomePower battery type in HBC+'s own packages (hbc_battery.yaml), rendered against a running hbc_plus_drivers:
the neutral model picks the src sensors, the command script routes to hbc_plus_drivers.set, and the self-test
checks the integration instead of a bridge package."""
from __future__ import annotations

import os

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import loader

from custom_components.hbc_plus_drivers.const import DOMAIN

from .fake_modbus import FakeModbusServer, marstek_e_v12

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BATTERY = loader.load_yaml(os.path.join(ROOT, "packages", "hbc_plus", "hbc_battery.yaml"))


def _model_sensor(name: str) -> dict:
    for block in BATTERY["template"]:
        for s in block.get("sensor", []) + block.get("binary_sensor", []):
            if s.get("name") == name:
                return s
    raise KeyError(name)


def _selftest_checks() -> str:
    for step in BATTERY["script"]["hbc_selftest_run"]["sequence"]:
        v = step.get("variables", {}) if isinstance(step, dict) else {}
        if "checks" in v and "nb.sugg" in v["checks"]:
            return v["checks"]
    raise KeyError("checks")


@pytest.fixture
async def hbc(hass: HomeAssistant, socket_enabled):
    server = FakeModbusServer()
    await server.start()
    marstek_e_v12(server)
    conf = {DOMAIN: {"batteries": [{"slot": 2, "profile": "marstek_venus", "control": True,
                                    "connection": {"host": "127.0.0.1", "port": server.port, "model": "e_v12"}}]}}
    assert await async_setup_component(hass, DOMAIN, conf)
    await hass.async_block_till_done()
    await hass.data[DOMAIN]._read_all()
    await hass.async_block_till_done()
    for i in range(1, 7):
        hass.states.async_set(f"input_select.hbc_b{i}_type", "HomePower" if i == 2 else "Not used")
    yield server
    await server.stop()


def _render(hass: HomeAssistant, tpl: str, **variables) -> str:
    return Template(tpl, hass).async_render(variables, parse_result=False)


async def test_type_is_offered(hass: HomeAssistant) -> None:
    for i in range(1, 7):
        assert "HomePower" in BATTERY["input_select"][f"hbc_b{i}_type"]["options"]


async def test_model_reads_the_src_sensors(hass: HomeAssistant, hbc) -> None:
    power = _model_sensor("HBC B2 power")
    assert _render(hass, power["availability"]) == "True"
    assert float(_render(hass, power["state"])) == -300
    soc = _model_sensor("HBC B2 SoC")
    assert float(_render(hass, soc["state"])) == 55
    attrs = _model_sensor("HBC B2 available")["attributes"]
    assert _render(hass, attrs["driver"]) == "homepower"
    rendered = _render(hass, attrs["capabilities"])
    assert "'firmware_handover': True" in rendered and "'setpoint': True" in rendered
    controlled = _model_sensor("HBC B2 controlled")
    assert _render(hass, controlled["state"]) == "True"


async def test_command_script_routes_to_the_integration(hass: HomeAssistant, hbc) -> None:
    seq = BATTERY["script"]["hbc_battery_command"]["sequence"]
    loops = [s["repeat"] for s in seq if isinstance(s, dict) and "repeat" in s]
    bridge = next(r for r in loops if "script.hbc_b" in str(r["sequence"]))
    homepower = next(r for r in loops if "hbc_plus_drivers.set" in str(r["sequence"]))
    assert _render(hass, bridge["for_each"], slots=[1, 2, 3], mode="firmware") == "[]"
    assert _render(hass, homepower["for_each"], slots=[1, 2, 3], mode="firmware") == "[2]"
    assert _render(hass, homepower["for_each"], slots=[2], mode="control") == "[]"


async def test_selftest_checks_the_integration(hass: HomeAssistant, hbc) -> None:
    hass.states.async_set("binary_sensor.hbc_b2_controlled", "on")
    hass.states.async_set("sensor.hbc_b2_power", "-300")
    hass.states.async_set("sensor.hbc_b2_soc", "55")
    hass.states.async_set("input_select.hbc_b2_phase", "L1")
    out = _render(hass, _selftest_checks(), flow={})
    line = next(c for c in eval(out) if c["id"] == "b2")                        # the template returns a list literal
    assert line["result"] == "ok", line
    assert line["label"] == "B2 (HomePower)"

    # a HomePower slot that hbc_plus_drivers does not have
    hass.states.async_set("input_select.hbc_b3_type", "HomePower")
    out = _render(hass, _selftest_checks(), flow={})
    line = next(c for c in eval(out) if c["id"] == "b3")
    assert line["result"] == "error" and "hbc_plus_drivers" in line["info"]


async def test_selftest_suggests_the_type(hass: HomeAssistant, hbc) -> None:
    hass.states.async_set("input_select.hbc_b2_type", "Not used")
    out = _render(hass, _selftest_checks(), flow={})
    types = next(c for c in eval(out) if c["id"] == "types")
    assert "B2: slot 2 found under hbc_plus_drivers, type HomePower?" in types["info"]


CONTROL = loader.load_yaml(os.path.join(ROOT, "packages", "hbc_plus", "hbc_control.yaml"))


def _control_sensor(name: str) -> dict:
    for block in CONTROL["template"]:
        for s in block.get("sensor", []):
            if s.get("name") == name:
                return s
    raise KeyError(name)


async def test_update_check_counts_the_integration_only_where_installed(hass: HomeAssistant) -> None:
    outdated = _control_sensor("HBC outdated parts")
    hass.states.async_set("sensor.hbc_release_manifest", "2.0.1", {"parts": {"hbc_battery": "2.0.0", "hbc_plus_drivers": "2.0.1"}})
    hass.states.async_set("sensor.hbc_package_version", "2.0.0", {"files": {"hbc_battery": "2.0.0"}})
    assert _render(hass, outdated["state"]) == "0"                        # not installed: not missing either
    hass.states.async_set("sensor.hbc_version_hbc_plus_drivers", "2.0.0")
    assert _render(hass, outdated["state"]) == "1"
    assert "custom_components/hbc_plus_drivers: 2.0.0 → 2.0.1" in _render(hass, outdated["attributes"]["parts"])


HOMEPOWER_PKG = loader.load_yaml(os.path.join(ROOT, "packages", "hbc_plus", "drivers", "hbc_driver_homepower.yaml"))


def _name_sensor(n: int) -> dict:
    for block in HOMEPOWER_PKG["template"]:
        for s in block.get("sensor", []):
            if s.get("unique_id") == f"hbc_b{n}_battery_name":
                return s
    raise KeyError(n)


async def test_battery_name_for_the_headings(hass: HomeAssistant) -> None:
    tpl = _name_sensor(2)["state"]
    hass.states.async_set("input_select.hbc_b2_type", "HomePower")
    hass.states.async_set("input_select.hbc_b2_homepower_brand", "Huawei SUN2000 with LUNA2000")
    assert _render(hass, tpl) == "Huawei SUN2000 with LUNA2000"
    hass.states.async_set("input_select.hbc_b2_homepower_brand", "(hbc_config.yaml)")
    hass.states.async_set("sensor.hbc_b2_src_power", "0", {"battery": "Sessy home battery"})
    assert _render(hass, tpl) == "Sessy home battery"                         # the brand from hbc_config.yaml
    hass.states.async_set("input_select.hbc_b2_type", "Generic")
    assert _render(hass, tpl) == "Generic"


def _apply_changes_template() -> str:
    for step in BATTERY["script"]["hbc_battery_type_apply"]["sequence"]:
        if isinstance(step, dict) and "changes" in step.get("variables", {}):
            return step["variables"]["changes"]
    raise KeyError("changes")


def _brand_options(hass: HomeAssistant, n: int, brand: str) -> None:
    opts = HOMEPOWER_PKG["input_select"][f"hbc_b{n}_homepower_brand"]["options"]
    hass.states.async_set(f"input_select.hbc_b{n}_homepower_brand", brand, {"options": opts})


async def test_type_list_ends_with_the_homepower_batteries() -> None:
    brands = HOMEPOWER_PKG["input_select"]["hbc_b1_homepower_brand"]["options"][1:]
    for n in range(1, 7):
        pending = BATTERY["input_select"][f"hbc_b{n}_type_pending"]["options"]
        start = pending.index(brands[0])
        assert pending[start:start + len(brands)] == brands                    # A-Z, in one block
        assert all(o == "Not used" or o.startswith("Marstek ") for o in pending[:start])
        assert "HomePower" not in pending                                      # every HomePower battery by name
        assert pending[start + len(brands):] == (["Generic", "Measure only", "Not used"] if n == 1 else ["Generic", "Measure only"])
        for bridge in ("Zendure", "Anker Solix", "Sessy", "Hoymiles"):           # bridge packages: type Generic
            assert bridge not in pending and f"{bridge} (bridge package)" not in pending


async def test_apply_a_homepower_battery_chosen_by_name(hass: HomeAssistant) -> None:
    tpl = _apply_changes_template()
    huawei = "Huawei SUN2000 with LUNA2000"
    for n in range(1, 7):
        hass.states.async_set(f"input_select.hbc_b{n}_type", "Not used")
        hass.states.async_set(f"input_select.hbc_b{n}_type_pending", "Not used")
        _brand_options(hass, n, "(hbc_config.yaml)")
    hass.states.async_set("input_select.hbc_b2_type_pending", huawei)
    changes = Template(tpl, hass).async_render({})
    assert changes == [{"n": 2, "from": "Not used", "to": "HomePower", "brand": huawei, "shown": huawei}]

    # applied: nothing left to do
    hass.states.async_set("input_select.hbc_b2_type", "HomePower")
    _brand_options(hass, 2, huawei)
    assert Template(tpl, hass).async_render({}) == []

    # another HomePower battery: only the brand changes
    hass.states.async_set("input_select.hbc_b2_type_pending", "Sigenergy SigenStor / Sigen hybrid")
    c = Template(tpl, hass).async_render({})
    assert c[0]["to"] == "HomePower" and c[0]["brand"] == "Sigenergy SigenStor / Sigen hybrid" and c[0]["from"] == huawei

    # back to an HBC+ type: the brand stays as it is (the integration stops: the type is no longer HomePower)
    hass.states.async_set("input_select.hbc_b2_type_pending", "Generic")
    c = Template(tpl, hass).async_render({})
    assert c[0] == {"n": 2, "from": huawei, "to": "Generic", "brand": "", "shown": "Generic"}


async def test_chosen_type_shows_the_battery_by_name(hass: HomeAssistant) -> None:
    follow = next(a for a in BATTERY["automation"] if a["id"] == "hbc_battery_type_pending_follow")
    v = follow["variables"]
    hass.states.async_set("input_select.hbc_b3_type", "HomePower")
    _brand_options(hass, 3, "Huawei SUN2000 with LUNA2000")
    ctx = {"trigger": {"entity_id": "input_select.hbc_b3_homepower_brand"}}
    n = Template(v["n"], hass).async_render(ctx)
    assert n == 3
    ctx["n"] = n
    for k in ("t", "b", "brands"):
        ctx[k] = Template(v[k], hass).async_render(ctx)
    assert Template(v["shown"], hass).async_render(ctx) == "Huawei SUN2000 with LUNA2000"
    # named only in hbc_config.yaml: the battery the integration runs, by name
    _brand_options(hass, 3, "(hbc_config.yaml)")
    hass.states.async_set("sensor.hbc_b3_src_power", "0", {"battery": "Sessy home battery"})
    ctx["b"] = Template(v["b"], hass).async_render(ctx)
    assert Template(v["shown"], hass).async_render(ctx) == "Sessy home battery"
