
<p align="center"><img src="assets/logo/hbc-plus-readme.svg" alt="HBC+ Home Battery Control Plus" width="720"></p>

# Home Battery Control Plus (HBC+)

Home Battery Control Plus is an open-source solution for the community to control home batteries and electric vehicles using Home Assistant and Node-RED. Control your batteries exactly how you want, all in one place without vendor lock-ins.

This project is designed for hobbyists who want full control over their home battery systems. It provides ready-to-use flows and configuration examples, including a PID controller for advanced battery management. Use at your own discretion.

[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Integration-3DDC84?logo=home-assistant&logoColor=#03A9F4)](https://www.home-assistant.io/) 
[![Node-RED](https://img.shields.io/badge/Node--RED-Flow-FF4A00?logo=node-red&logoColor=)](https://nodered.org/)
![License](https://img.shields.io/github/license/gitcodebob/marstek-venus-rs485-node-red)
[![GitHub stars](https://img.shields.io/github/stars/CodeRubbere/HASS-HBC-Plus?style=flat)](https://github.com/CodeRubbere/HASS-HBC-Plus/stargazers)

**Current version: v1.4.1** (31 December 2026) · [Download](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest) · [What's new in v1.4](docs/user-guide.en.md#whats-new-in-hbc-v14) · [Release notes](docs/release-notes/v1.4.md) · [Changelog](CHANGELOG.md)

**Next: v1.5**, planned for a later date · [What's new in v1.5](docs/user-guide.en.md#whats-new-in-hbc-v15) · [Release notes](docs/release-notes/v1.5.md)

**Installing:** [Installation guide](docs/installation.en.md) (requirements, new installation, updating, migrating from HBC)

> 🇳🇱 Nederlands: [README.nl.md](README.nl.md) · [installatiehandleiding](docs/installatie.nl.md) · [gebruikershandleiding](docs/gebruikershandleiding.nl.md) · [release notes v1.4](docs/release-notes/v1.4.nl.md) · [changelog](CHANGELOG.nl.md)

## Credits

HBC+ is a standalone version with its own development. It started from House Battery Control (HBC) v4.15.1 by **CodeBob** ([gitcodebob/marstek-venus-rs485-node-red](https://github.com/gitcodebob/marstek-venus-rs485-node-red)), the founding father of HBC: the original control loop, strategies, dashboard and helpers are his work, and all credit for that foundation goes to him. HBC+ has no further link with HBC.

The Node-RED + HA control schema is based on the approach by Ruald Ordelman. And the easy to use Modbus to HA boards by [Fonske](https://github.com/fonske). Many thanks for sharing your work and ideas with the community!

Battery packages contributed by the community:
- [Fonske](https://github.com/fonske) — Marstek Venus packages over [Modbus TCP-IP](https://github.com/fonske/MarstekVenusV3-modbus-TCP-IP) and RS485 ([Lilygo](https://github.com/fonske/MarstekVenus-LilygoRS485) / [M5Stack](https://github.com/fonske/MarstekVenus-M5stackRS485)), and the reference `marstek_m1_*` entity naming that every other package maps onto
- [Jos1958](https://github.com/Jos1958) — Anker SolarBank 3 Pro (cloud bridge)
- [@wouterbouvy](https://github.com/wouterbouvy) — Anker SOLIX Solarbank Max AC / Solarbank 4 (local Modbus TCP)

## What HBC+ adds

- **Phase guard** — a phase map for up to 6 batteries (M1–M6), one active battery per phase by default, and per-phase headroom under both the grid fuse and the battery circuit, computed from the P1 meter every tick. Optional *Shared headroom* mode.
- **Correct planner ceiling** — Charge Deadline plans with the max power per phase, not the sum of all batteries.
- **Charge Deadline strategy** — charges to a target (full, SoC or energy reserve) before a deadline, in the cheapest quarter-hours, with optional PV reserve and a follow-up strategy once the deadline has passed.
- **Grid Clock prices** — the tariff source *Grid Clock* reads all-in buy and sell prices per quarter for your own supplier from the public [Grid Clock](https://gridclock.eu) feed: no account, token or registration. Prices refresh automatically after a change of zone or supplier.
- **Buy and sell prices** — Price values *Sell* at what an exported kWh really earns.
- **Price guard** — while prices are negative, stop exporting and charge instead; signals for a PV limiter. Off by default.
- **Phase guard view** on the dashboard and an overload alarm in Home Assistant that works even when Node-RED is down.
- **Shared price fetch** — the *API call to Data Source* group in *HBC+ Strategy Price* is a link-call subroutine: any flow can fetch the current price list with one **link call** to *Dynamic Fetch from Data Source* (timeout ≥ 30 s), optionally for another source (`msg.dynamic.data_source`) or from the cache (`msg.dynamic_use_cache`). The caller always gets a reply in `msg.dynamic`: fresh prices, the last valid prices (`stale`) when the source fails, or `no_data`. Errors inside the group are caught, so a caller never waits for a timeout.
- **Safety, performance and stability** improvements (a fail-safe phase guard on *Enforce*, a *Full stop* when the batteries keep a phase overloaded, a heartbeat fallback that only counts working control cycles, battery values that never turn into NaN, warnings and errors that always reach the Node-RED log and `sensor.hbc_health`, fewer Modbus writes, one fast read node, bug fixes).

With the phase guard on *Off* or *Monitor*, HBC+ controls the batteries without phase rules. Only *Enforce* applies them.

**New in v1.4**:

- **Add additional quarters when needed** — Price can also charge in regular quarters between cheap ones when the cheap quarters cannot fill the batteries. Off by default.
- **Save energy for expensive hours** — Price can keep the stored energy for the most expensive hours, and sell only what is left over. Off by default.
- **Stop after reaching the goal** — with *Manual*, Charge and Sell can stop for good once their goal is reached. Off by default.
- **Average price of the energy in the batteries** — the *Savings* view shows what a stored kWh cost you, with solar at 0 ct, and how much of the stored energy is solar. Only with Grid Clock.
- **Separate breaker per battery** — batteries on the same phase that each have a breaker of their own can each get their own limit; the main fuse still counts everything. Off by default.
- **Update the Node-RED tabs with a button** — no more deleting and importing tabs by hand, with a backup and a way back. Only with the Node-RED app in Home Assistant.
- **One Overview instead of tabs** — tiles under *Settings & details* show the status of every other view and open it.
- **Clearer warnings** — HBC+ names duplicate Node-RED tabs, and the *Node-RED log* tile says when Node-RED is not running.
- **UI eXtension replaces card-mod** for the dashboard styling; card-mod still works.

**New in v1.3**:

- **Savings** — what your energy cost with the batteries compared with without them, per day, month and year, and the measured round-trip efficiency with a suggested *Minimum spread*.
- **Energy overview** — grid import and export, battery charge and discharge, solar and home use in three charts: through a day you choose, per day for the last 30 days and per month for the last 12 months.
- **Battery calibration** — a battery that has not been full for 14 days is charged to 100 % once, in the cheapest block of the night.
- **Setup self-test** — one button checks the setup and measures on which phase each battery is connected.
- **Load forecast** — HBC+ learns how much the house uses per quarter; optionally Price charges only what the expensive quarters need.
- **One notification setting** — *Notify targets* on the Connections view, with a test button.
- **Strategy requests from Home Assistant** — hold a strategy from an automation or over MQTT, with a time-out, without Node-RED.
- **Power setpoint for Charge and Sell** — a flow such as HELIOS can run Charge or Sell at a planned power instead of the maximum.
- **New dashboard** — choose in two steps (*Control mode*: Manual, Schedule, Price or External; then the mode), with badges on every view for who decides (*Controller*), the control mode and what runs now (*Strategy*). A calm *Dashboard mode* after every restart, one-line alerts you tap for details, info popups behind the grey headings with a link to the matching section of the user guide, and seven views instead of nine.
- **Market, buy and sell price for other flows** — with Grid Clock, every quarter in `sensor.hbc_energy_prices_data` carries the bare market price next to the buy and sell price, for flows such as HELIOS.
- **Batterijplan and HELIOS on the dashboard** — choose either with control mode *External*; HBC+ switches Batterijplan *Live* on and off for you. The *Control mode* badge, a *Managed by* line and the price chart show who decides and what they plan.
- **Upgrade steps in a popup** (v1.5) — after an upgrade the Overview shows which steps are done and which are left, until you tick *Do not show this popup again*.
- **Update and version check** — the Overview says when a newer release is out, and which part of your installation is of another version; the Setup view also checks the Marketplace items HBC+ needs, and whether MQTT and Node-RED work.
- **Follow month peak** — for a capacity tariff: once this month's 15-minute import peak is billed anyway, the import limit follows it for the rest of the month, so the batteries keep their energy; your own limit comes back on the 1st. Off by default.
- **Newer versions of what HBC+ uses** — a blue line under *Status & control* says when a Marketplace item, the Mosquitto broker or Node-RED app, or Batterijplan or HELIOS has a newer version.
- **Charge Deadline follows Price and Schedule** — the window is the cheap hours or the Schedule period, also past midnight (23:00–03:00); *Window from* and *Ready by* fill themselves and are hidden.
- **Price and Schedule** — *Dynamic* is now called *Price* and *Timed* *Schedule*, also in the Node-RED tabs and flow files (`02 strategy-price`, `02 strategy-schedule`); strategy values and entity ids stay, so automations keep working.
- **Usable SoC** — every SoC you see or set is the usable part: 0 % at a battery's discharge cutoff, 100 % at its charge cutoff, for *Battery remaining energy* and the Charge, Sell and Charge Deadline targets; the battery cards show the battery's own SoC by default and switch to usable SoC with one tap.
- **What runs now, in blue** — the active period, the price class of this quarter and the running strategy have a blue frame; in Dashboard mode the *Strategies* column shows only the strategy that runs.
- **Release zip** — `hbc-plus-vX.Y.Z.zip` under *Assets*, with only what you install.

## Works with Batterijplan

[Batterijplan](https://github.com/satscan1/hbc-batterijplan) is a Home Assistant integration that can steer HBC+. With HBC+ on **Price** and Batterijplan's **Live** switch on, Batterijplan sets the Price modes every quarter. From v1.3 you switch it in HBC+ with control mode *External* + *Batterijplan*, and the dashboard shows it: the *Control mode* badge says *Batterijplan*, the Overview shows *Managed by Batterijplan (Live)* with its current action, and the price chart is coloured by its plan (`packages/hbc_plus/hbc_prices.yaml`). Without Batterijplan nothing changes. Details: [Steered by Batterijplan](docs/user-guide.en.md#steered-by-batterijplan) · 🇳🇱 [Aangestuurd door Batterijplan](docs/gebruikershandleiding.nl.md#aangestuurd-door-batterijplan).

## Repository layout

| Path | Contents |
| --- | --- |
| `packages/` | Home Assistant packages: the folder `hbc_plus/` with six files — `hbc_control.yaml` (core helpers, Strategy arbiter, the phase-aware heartbeat fallback, notifications), `hbc_prices.yaml` (Grid Clock feed, price guard, Batterijplan indicator), `hbc_deadline_charge.yaml`, `hbc_battery.yaml` (phase guard, setup self-test, battery calibration), `hbc_savings.yaml` (savings, load forecast) and `hbc_dashboard.yaml` (dashboard helpers) — and your own `hbc_config.yaml` |
| `dashboards/hbc_plus.yaml` | The *Home Battery Control Plus* dashboard: the Overview, with the sub-views Batteries, **Phase guard**, Savings, PID Control, Node-RED log, Price guard, Peak shaving, Setup and Connections |
| `dashboards/hbc_plus.nl.yaml` | The same dashboard in Dutch (use one of the two) |
| `www/hbc-plus/` | The dashboard logo; copy it into your HA `www/` folder |
| `assets/logo/` | The HBC+ logo as SVG and PNG: on light, on dark, one colour, app icon, GitHub social preview |
| `node-red/hbc-plus-all-flows.json` | All 16 HBC+ Node-RED tabs in one import file |
| `node-red/*.json` | The same tabs as separate files |
| `node-red/README.md` | Per-tab overview of what HBC+ changes |
| `node-red/examples/` | Example tab for the shared price fetch |
| `tools/` | For maintainers: `set-version.py` sets the version of a release and writes `versions.json`; `check-versions.py` (versions, identical flow files, the package lists, `versions.json`), `check-docs.py` (English and Dutch guide in step, CHANGELOG entry) and `release-files.py` (what changed since the last tag, and that every changed part has a new version). `hooks/pre-commit` runs the first two before each commit (`git config core.hooksPath tools/hooks`). The GitHub Action in `.github/workflows/` runs them on every push and makes a draft release with the zip on a tag |
| `versions.json` | The release manifest: every part and its version. Home Assistant reads it at the release tag to say which parts are older than the release |
| `docs/` | Installation guide and user guide in English and Dutch, and the release notes per version (English and Dutch) |

## Requirements

- **Home Assistant** with packages enabled (`homeassistant: packages: !include_dir_named packages`).
- **Node-RED** (add-on or standalone) with `node-red-contrib-home-assistant-websocket` 0.80 or newer.
- **Node-RED palette** `node-red-contrib-time-range-switch`.
- **MQTT**: the MQTT integration in HA with a broker.
- **Batteries**: Marstek Venus E, up to 6, entities named `marstek_mN_*` (RS485 or Modbus TCP).
- **Grid meter**: `sensor.p1_meter_power` and per-phase power `sensor.p1_meter_power_phase_1` … `_3`, positive on import. Single-phase connection: only the total and phase 1.
- **Dashboard URL**: `home-battery-control-plus`, as the guides use. Since v1.4 the buttons also work with another URL; the URL cannot be changed later.
- **Dashboard**: `apexcharts-card` (2.3 or newer), `UI eXtension` (replaces `card-mod`), `fold-entity-row` and `browser_mod` (all Marketplace; browser_mod opens the info popups).
- **Prices**: the [Cheapest Energy Hours](https://github.com/TheFes/cheapest-energy-hours) macro (Marketplace) and a price integration, for Price and Charge Deadline.
- **Optional**: a solar forecast (for example Forecast.Solar or Solcast) for the Charge goal *solar forecast* and the sun check of the battery calibration; the Workday integration (`binary_sensor.workday_sensor`), so the load forecast counts a public holiday as a weekend day; a month-peak sensor (`sensor.p1_meter_peak_demand_current_month`, a HomeWizard P1 has it) for *Follow month peak*.

Details per requirement: [Requirements in the user guide](docs/installation.en.md#requirements).

## Quick start (new installation)

After installing, your Home Assistant config folder looks like this; only `hbc_config.yaml` is yours, the folder `hbc_plus/` belongs to HBC+ and is replaced as a whole by every update:

```text
<HA config>/
├── configuration.yaml        homeassistant: packages: !include_dir_named packages
├── packages/
│   ├── hbc_config.yaml       yours (P1 sensor names), never replaced
│   └── hbc_plus/             six HBC+ package files
└── www/hbc-plus/             dashboard logo
```

1. Download the [latest release](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest) (*Assets* → **hbc-plus-vX.Y.Z.zip**; before v1.3: *Source code (zip)*) and unzip it.
2. Make sure Home Assistant (with packages and MQTT) and Node-RED (see *Requirements*) are running.
   From Marketplace, install **Cheapest Energy Hours**, **UI eXtension**, **apexcharts-card**, **fold-entity-row** and **browser_mod**, then restart HA, add *Browser Mod* under *Settings* → *Devices & services* → *Add integration*, and reload the browser.
3. **Back up** Node-RED (*Export → All flows*) and Home Assistant.
4. Check that `configuration.yaml` has `packages: !include_dir_named packages` under `homeassistant:`. Copy the folder `packages/hbc_plus/` and `packages/hbc_config.yaml` to your HA `packages/` folder, and `www/hbc-plus/` to your HA `www/` folder. Different P1 sensor names? Set them in `hbc_config.yaml` (option A or B). Check the configuration, restart HA, and run the script **HBC+ phase guard: apply defaults** once.
5. Import `node-red/hbc-plus-all-flows.json` in Node-RED, check that the *HA System* server node has **Expose to global context** on, and Deploy.
6. Add a dashboard named *Home Battery Control Plus* (URL `home-battery-control-plus`) with the contents of `dashboards/hbc_plus.yaml` (Dutch: `dashboards/hbc_plus.nl.yaml`), make it *Admin only* (anyone who can open it can steer the batteries), set the phase of each battery on the **Batteries** view (*Settings* under each battery), and grid fuse and battery circuit on the **Phase guard** view (*Phase guard settings* → *Limits*).
7. Set *Notify targets* on the **Connections** view and press *Send a test notification*; run the self-test once on the **Phase guard** view (*Battery phase test* → *Measure phases*).
8. Press **HBC+** under *Controller* on the Overview to let HBC+ steer, and pick a *Control mode* (*Manual* → *Self-consumption* is a safe start).
9. Run the phase guard in **Monitor** for a few days, then switch to **Enforce**.

Full instructions: **[New installation](docs/installation.en.md#new-installation)** in the user guide. New to Home Assistant or Node-RED? Start with **[HBC+ for beginners](docs/hbc-plus-for-beginners.en.md)**: installing, setting up and using HBC+ in plain words. 🇳🇱 [HBC+ voor beginners](docs/hbc-plus-voor-beginners.nl.md).

**Updating?** To v1.5 from v1.4: follow [Updating from v1.4](docs/user-guide.en.md#updating-from-v14). To v1.4.2 from v1.4.1: follow [Updating from v1.4.1](docs/user-guide.en.md#updating-from-v141). To v1.4.1 from v1.4.0: follow [Updating from v1.4.0](docs/user-guide.en.md#updating-from-v140). To v1.4 from v1.3: follow [Updating from v1.3](docs/user-guide.en.md#updating-from-v13). To v1.3.2 from v1.3.1: follow [Updating from v1.3.1](docs/user-guide.en.md#updating-from-v131). From v1.2: follow [Updating from v1.2](docs/user-guide.en.md#updating-from-v12): delete the seven old HBC+ package files from `packages/` (keep `hbc_config.yaml`) and copy the folder `hbc_plus/` in their place; delete the old HBC+ tabs before the import, because Node-RED cannot replace a flow on import. Then check your SoC targets: they are now usable SoC. The general steps for every release: [Updating HBC+](docs/installation.en.md#updating-hbc).

Bugs: [report a problem](https://github.com/CodeRubbere/HASS-HBC-Plus/issues/new?template=bug_report.yml) with the form. Questions: ask on [Discord](https://discord.com/channels/1422227123925680228/1422227124391252080).

Ideas: see the [feature requests](https://github.com/CodeRubbere/HASS-HBC-Plus/issues?q=is%3Aissue+is%3Aopen+label%3Aenhancement+sort%3Areactions-%2B1-desc) and give a 👍 to the ones you want, or [send in your own](https://github.com/CodeRubbere/HASS-HBC-Plus/issues/new?template=feature_request.yml).

## Coming from HBC?

Already running House Battery Control (HBC) by CodeBob? You can switch to HBC+ without starting over: HBC+ uses the same helper names, so your strategy, Timed, Price, Charge, Sell and PID settings carry over. What changes:

- **Packages:** delete `house_battery_control.yaml`, rename your own `house_battery_control_config.yaml` to `hbc_config.yaml` and add the per-phase sensors to it, then copy the folder `packages/hbc_plus/` next to it (the `hbc_config.yaml` in this repository is for new installations; do not copy it over yours). Copy `www/hbc-plus/` into your HA `www/` folder.
- **Grid meter:** HBC+ also needs per-phase power (`sensor.p1_meter_power_phase_1` … `_3`). Single-phase connection: only phase 1.
- **New requirements:** MQTT, `UI eXtension`, `fold-entity-row` and `browser_mod`; `node-red-node-smooth` is no longer needed.
- **Flows:** all HBC tabs are deleted and replaced by the HBC+ tabs, with the Node-RED app by a button; never run both.
- **Dashboard:** a new dashboard with the URL `home-battery-control-plus`.

The switch takes about 45 minutes and the batteries stay on their own firmware until you set *Full control* again. Step by step: **[Migrating from HBC](docs/installation.en.md#migrating-from-hbc)** · 🇳🇱 [Overstappen van HBC](docs/installatie.nl.md#overstappen-van-hbc).

## Before you use it

- All HBC+ notifications (Battery Oscillation Guard, heartbeat fallback, error alert, missing prices, phase guard) go through `script.hbc_notify` in `packages/hbc_plus/hbc_control.yaml`. Set where they go once, in *Notify targets* on the *Connections* view (e.g. `notify.mobile_app_<phone>`; empty = `notify.notify`), and press *Send a test notification*.
- A Marstek over Modbus TCP works as well, as long as its entities follow the `marstek_mN_*` pattern.
- Always consult a qualified electrician about your installation and fuse ratings.

## Releasing (maintainers)

Every part of HBC+ carries its own version; `tools/` keeps them right. Once per clone or worktree:
`git config core.hooksPath tools/hooks` (checks versions and both guides before each commit).

1. **Set the version.** Minor release: `python3 tools/set-version.py X.Y.0` (every part). Patch release:
   `python3 tools/set-version.py X.Y.Z <part> …` with only the parts that changed (`flows`, `dashboard`, or a
   package file such as `hbc_battery`). It also writes `versions.json`.
2. **Write the docs.** A `## [X.Y.Z]` entry in `CHANGELOG.md` and `CHANGELOG.nl.md`, and the same change in both guides
   (English and Dutch); `python3 tools/check-docs.py` checks that they are in step (also the CHANGELOG entry, the
   release notes, the READMEs and the *for beginners* guides).
3. **Check before you tag.** On release day `python3 tools/set-version.py --released YYYY-MM-DD` turns every
   *planned* / *in development* line (READMEs, CHANGELOGs, guides, Node-RED README) into the release date. Then
   `python3 tools/check-versions.py --tag vX.Y.Z` (refuses while a *planned* line is left) and
   `python3 tools/release-files.py`: the last lists what changed since the last tag and fails when a changed part
   kept its version.
4. **Merge through a pull request** into `main`; the *check* job must pass (ruleset on `main`).
5. **Tag** `vX.Y.Z` on `main` and push the tag. The Action checks again and makes a **draft** release with
   `hbc-plus-vX.Y.Z.zip`, `versions.json` and notes (the CHANGELOG entry plus the files to copy).
6. **Publish the draft** after reading it. A patch for an *older* line (a 1.2.x after 1.3.0): untick
   *Set as the latest release*, or Home Assistant's update check compares with that one.
7. **After a merge between feature branches** (for example `main` into `feature/v1.3`): resolve version
   conflicts in favour of the branch's own version, then `python3 tools/set-version.py <branch version>` and
   `python3 tools/check-versions.py`.

**Supporters on Ko-fi:** after a new donation, change the number `supporters` in
[`assets/ko-fi.json`](https://github.com/CodeRubbere/HASS-HBC-Plus/edit/main/assets/ko-fi.json) on `main` (through a pull request).
Add a name to `names` only when that person agreed to be listed, for example `"names": ["First name", "Nickname"]`; a name stays
in the Git history after you remove it. Every dashboard reads the file there, so no release is needed: the number follows within
minutes, the names within 6 hours.

**Testing the update check before a release:** push the branch with its `versions.json`, then in Home Assistant
set `sensor.hbc_latest_version` to the branch name (*Developer tools* → *States*, for example `feature/v1.3`).
HBC+ fetches the manifest from that branch, and the Overview and the *Software versions* box on the Setup view show
what differs. The next release check (at most 6 hours, or a restart) puts the sensor back.

## License

GPL-3.0. See [LICENSE](LICENSE). HBC+ is derived from HBC v4.15.1 by CodeBob (GPL-3.0); all changes are described in [docs/user-guide.en.md](docs/user-guide.en.md).
