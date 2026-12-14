# Bridge packages: Zendure, Anker Solix, Sessy, Hoymiles (HBC+ v2.0)

Ready-made packages for battery type **Generic**, for Zendure, Anker Solix, Sessy and Hoymiles. The same batteries are also in
the battery type list by name, through HomePower's drivers, without a package: that is the simpler way. Each file gives
HBC+ the fixed names of option D in `packages/hbc_plus/config/hbc_config.yaml` (`sensor.hbc_bN_src_*`,
`binary_sensor.hbc_bN_src_controlled`, `script.hbc_bN_set`), and talks to the battery itself over its own
local connection. They are written for slot **B2** (Anker: placeholder **BX**, replace it with your slot); the header of each file
says how to use another slot.

| File | Battery type | Batteries | Connection |
|---|---|---|---|
| `hbc_b2_zendure_solarflow.yaml` | Generic | Zendure SolarFlow 800 / 800 Plus / 800 Pro, 1600 AC+, 2400 AC+ / AC Pro, 3000 Mix AC+, 4000 Mix AC+ / Pro | local HTTP (zenSDK), HEMS off |
| `hbc_bx_anker_solix_modbus_tcp.yaml` | Generic | Anker SOLIX Solarbank Max AC, XE AC, 4 E5000 Pro, Max | Modbus TCP, Third-Party Control on |
| `hbc_b2_sessy_local_api.yaml` | Generic | Sessy | local HTTP API of the dongle |
| `hbc_b2_hoymiles_mqtt.yaml` | Generic | Hoymiles MS-A2, HiBattery 1920 AC, 4020 X, 4020 AC | MQTT Service via your broker |
| `hbc_bx_marstek_modbus_tcp.yaml` | Marstek Venus E (Modbus) | Marstek Venus E (EMS V144 or higher) over Modbus TCP; not needed on RS485 (ESPHome). No bridge: it makes the `marstek_mN_*` entities the Marstek driver reads. Replace `marstek_mx`, `Marstek mx` and `marstekvenusx` with your slot number | Modbus TCP |

**Not tested on hardware.** None of these files has run against a real battery yet. Test each one with the
strategy on *Full stop*: run `script.hbc_b2_set` by hand with mode `charge`, power_w 300, and check that
`sensor.hbc_b2_src_power` goes positive (charging). Then `discharge` (negative), `stop`, and `firmware`.

How to install: copy the file to `/config/packages/hbc_plus/batteries/` as `hbc_b<nr>_….yaml` (nr = the slot; keep
that folder when you update HBC+, an update replaces the rest of `hbc_plus/`), follow the steps in its header, restart Home Assistant,
set the slot to type *Generic* on the Batteries view (in *Full stop*), press *Apply* and run the self-test.
Each name may exist once: with option D or a test simulator for the same slot, Home Assistant reports
*integration 'script' has duplicate key 'alias'* (two `script.hbc_bN_set`). Remove the other one. The self-test checks that the
package's sensors and script are there (and, for Zendure, that the IP address is filled in), and suggests type *Generic*
for a *Not used* slot that has one.

Another brand: first look at type *HomePower*: some 30 batteries through HomePower's drivers, without a package per slot
(the integration `custom_components/hbc_plus_drivers`, brand and IP address chosen on the Batteries view; user guide, *HomePower battery drivers*).
Otherwise type *Generic*, with your own sensors and script (option D in `hbc_config.yaml`).

The protocol knowledge (registers, endpoints, signs, quirks) comes from the manufacturers' documentation and from
[Omnibattery](https://github.com/ffunes/Omnibattery) by ffunes (GPL-3.0, the same license as HBC+). No code was
copied; each file is a new Home Assistant implementation and names its sources.
