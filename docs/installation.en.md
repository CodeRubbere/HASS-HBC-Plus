# HBC+ v1.5 — Installation guide

*30 December 2026* · 🇳🇱 [Nederlandse versie](installatie.nl.md) · [User guide](user-guide.en.md)

This guide sets up HBC+ on your Home Assistant and Node-RED. First sort out everything in [Requirements](#requirements); after that, installing takes about 30 minutes. HBC+ steers your batteries only once you press **HBC+** in [Step 6](#step-6--first-start) (*Full control*); until then they stay on their own firmware.

New to Home Assistant or Node-RED? [HBC+ for beginners](hbc-plus-for-beginners.en.md) walks through the same steps in plain words. What HBC+ does and how to set it up is in the [user guide](user-guide.en.md).

**Pick your route**

- **New installation** (no HBC or HBC+ yet): [Requirements](#requirements), [Download the release](#download-the-release), then [New installation](#new-installation) and [After installing](#after-installing).
- **Migrating from HBC** (House Battery Control by CodeBob): [Migrating from HBC](#migrating-from-hbc); your settings carry over.
- **Updating HBC+** (for example v1.3 → v1.4): [Updating HBC+](#updating-hbc) and the release notes of the new version. With the Node-RED app, a button now installs the flows: [Installing the flows with the button](#installing-the-flows-with-the-button).

Stuck? See [Installation problems](#installation-problems). Want to remove HBC+ again? See [Removing HBC+](#removing-hbc).

## Requirements

Sort out everything below before [Step 1](#step-1--back-up). Each item says how to install it; if you already have it, only check the version.

### Batteries and grid meter

- **Batteries**: Marstek Venus E, up to 6, with entities `marstek_mN_*` (RS485 or Modbus TCP). HBC+ reads SoC (state of charge), power, limits and RS485 mode per battery. Those entities come from a battery package, for example Fonske's: [Modbus TCP-IP](https://github.com/fonske/MarstekVenusV3-modbus-TCP-IP), RS485 via [Lilygo](https://github.com/fonske/MarstekVenus-LilygoRS485) or [M5Stack](https://github.com/fonske/MarstekVenus-M5stackRS485). Number your batteries M1, M2, … so the entities are named exactly `marstek_m1_*`, `marstek_m2_*`; HBC+ looks for those names. If your package has `sensor.marstek_mN_ac_power` (power on the grid side), HBC+ uses it for the size of the power; without it, it falls back to `battery_power`.
- **Grid meter**: total power `sensor.p1_meter_power` **and** per-phase power `sensor.p1_meter_power_phase_1` … `_3`, in W, positive on import. A HomeWizard P1 already uses these names; other names are set in [Step 2](#step-2--home-assistant-packages). **Single-phase connection:** you only need the total and phase 1; leave out the sensors of phase 2 and 3.
- **Signs**: `sensor.marstek_mN_battery_power` is positive while **charging**, `sensor.p1_meter_power_phase_N` positive on **import**. If your meter uses the opposite sign, first make a template sensor that flips it; otherwise HBC+ computes the fuse room wrongly. Note: on the dashboard, battery power is **positive while discharging** (+ = discharging, − = charging); HBC+ flips the sign itself.
- **Fuses**: look up the value of your main fuse per phase and of the group the batteries of one phase share. You set them in [Step 5](#step-5--set-your-phase-map-and-fuse) (default 16 A per phase = 3680 W; for example a 3 × 32 A connection ≈ 7360 W with the batteries on a 16 A group per phase ≈ 3680 W).

### Home Assistant and MQTT

- **Home Assistant** with packages enabled; you do that in [Step 2](#step-2--home-assistant-packages). You need an editor for the config folder, for example the *File editor* or *Studio Code Server* app. (Older Home Assistant versions call apps *add-ons*.)
- **MQTT**: an MQTT broker and the MQTT integration. The HBC+ packages contain MQTT sensors, and HBC+ publishes the phase guard status (`hbc/phase/*`), the heartbeat (`hbc/heartbeat`) and HBC+ health (`hbc/health`) there. Without MQTT, Home Assistant reports under *Settings* → *Repairs* after Step 2: *MQTT is not set up correctly*.

No MQTT yet? Install the **Mosquitto broker** app (*Settings* → *Apps*, search *Mosquitto broker*) and start it. Then add the **MQTT** integration under *Settings* → *Devices & services*; Home Assistant usually offers it by itself.

### Node-RED

- **Node-RED**: the **Node-RED** app (*Settings* → *Apps*; switch on *Show in sidebar*) or a Node-RED installation of your own. Only with the app can HBC+ [update its flows with a button](#installing-the-flows-with-the-button).
- **Home Assistant nodes**: the palette `node-red-contrib-home-assistant-websocket`, version 0.80 or newer. The app already has it; update it if it is older.
- **Palette `node-red-contrib-time-range-switch`**: used by the Schedule tab. Without it, Node-RED reports an unknown node type on import.

To install or update a palette: Node-RED menu ☰ → *Manage palette* → *Install* tab → search the name → *Install*. To update, use *update* on the *Nodes* tab.

### Marketplace (dashboard and prices)

Install these five from Marketplace (*Settings* → *Marketplace* → search → *Download*). Marketplace is built into Home Assistant; you do not need to install it separately (it used to be HACS). Without them Price and Charge Deadline get no price periods, the charts stay empty and the info popups do not open.

1. **Cheapest Energy Hours** ([TheFes/cheapest-energy-hours](https://github.com/TheFes/cheapest-energy-hours)), type *Template*: the macro Price and Charge Deadline use to find the cheap and expensive periods. Restart Home Assistant afterwards, so it loads the macro.
2. **UI eXtension** (UIX, [Lint-Free-Technology/uix](https://github.com/Lint-Free-Technology/uix)), type *Integration*: styles the dashboard, such as the frames around the charts and the green or red border of the *Health* badge. Check afterwards that *UI eXtension* is listed under *Settings* → *Devices & services*; if not, restart Home Assistant and add it there with *Add integration*. It replaces **card-mod** since v1.4 and does not work next to it: do you have card-mod, see [From card-mod to UI eXtension](#from-card-mod-to-ui-extension). UI eXtension 9.2 and newer needs Home Assistant 2026.12.
3. **apexcharts-card** ([RomRider/apexcharts-card](https://github.com/RomRider/apexcharts-card)), type *Dashboard*: draws the price and history charts. Version 2.3 or newer is required: on 2.2.x the price charts stay empty.
4. **fold-entity-row** ([thomasloven/lovelace-fold-entity-row](https://github.com/thomasloven/lovelace-fold-entity-row)), type *Dashboard*: folds the *Details* under *Tariff data source* on the Tariff & price guard view (the *Tariff Source* tile on the Overview), where you choose the Grid Clock zone, supplier and grid operator.
5. **browser_mod** ([thomasloven/hass-browser_mod](https://github.com/thomasloven/hass-browser_mod)), type *Integration*: opens the upgrade popup (v1.5) and the info popup when you tap a grey heading on the dashboard (headings that open another view or a link keep doing that). Version 2.7 or newer is required. After downloading, restart Home Assistant and add it under *Settings* → *Devices & services* → *Add integration* → *Browser Mod*.

After installing, reload the browser (in the Home Assistant app: close and reopen it), so the dashboard finds the cards.

By default HBC+ gets its prices from [Grid Clock](https://gridclock.eu), with no extra integration (see [Grid Clock feed](user-guide.en.md#grid-clock-feed)).

### Optional

- A solar forecast (for example Forecast.Solar or Solcast) for the Charge goal *solar forecast* and the sun check of the [battery calibration](user-guide.en.md#battery-calibration)
- The Workday integration (`binary_sensor.workday_sensor`), so the [load forecast](user-guide.en.md#load-forecast) counts a public holiday as a weekend day
- A month-peak sensor `sensor.p1_meter_peak_demand_current_month` for *Follow month peak* (see [Advanced settings](user-guide.en.md#advanced-settings)).

### Check beforehand

Two minutes that prevent a half-finished installation. In Home Assistant, open *Developer tools* → *States*:

1. Search `p1_meter_power`: you see the total and a value in W per phase (other names are fine; you set them in Step 2). Single-phase: only the total and your one phase.
2. Search `marstek_m1_` (and `m2`, … for each battery): SoC and `battery_power` have a value.
3. Check the signs: let a battery charge (for example with the battery's own app); `sensor.marstek_m1_battery_power` should then be positive. Switch on a kettle; the power of its phase should rise.
4. Check under *Settings* → *Devices & services* that the **MQTT** integration is there.

## Download the release

Download the latest release from the [Releases page](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest): under *Assets*, choose **hbc-plus-vX.Y.Z.zip** and unzip it. It holds only what you install; *Source code (zip)* holds the whole repository, maintainer tools included (releases before v1.3 only have *Source code*). Each release is a tested version; the files on the repository's main page (*Code* → *Download ZIP*) can include work that is not released yet.

## Where the files go

Every route ends with the same layout in Home Assistant. Only `hbc_config.yaml` is yours; everything in `hbc_plus/` belongs to HBC+ and is replaced as a whole by an update, so no file of an older release can stay behind.

```text
<HA config>/                          the folder with configuration.yaml
├── configuration.yaml                homeassistant: packages: !include_dir_named packages
├── packages/
│   ├── hbc_config.yaml               YOURS: P1 aliases (options A, B, C). Copied once, never replaced
│   └── hbc_plus/                     HBC+: replaced as a whole by every update
│       ├── hbc_battery.yaml          phase guard, self-test, calibration
│       ├── hbc_control.yaml          core helpers, arbiter, heartbeat, notifications, version check
│       ├── hbc_dashboard.yaml        control mode, badges, dashboard helpers
│       ├── hbc_deadline_charge.yaml  Charge Deadline
│       ├── hbc_prices.yaml           Grid Clock feed, price guard, Batterijplan
│       ├── hbc_savings.yaml          savings, efficiency, load forecast
│       ├── hbc_update_flows.py       replaces the HBC+ tabs in Node-RED (v1.4)
│       └── hbc-plus-all-flows.json   the tabs it installs
└── www/
    └── hbc-plus/
        └── hbc-plus-dashboard.svg    dashboard logo, served as /local/hbc-plus/…

Node-RED    import node-red/hbc-plus-all-flows.json (16 tabs, all named "HBC+ … v1.5.0")
Dashboard   paste dashboards/hbc_plus.yaml (Dutch: hbc_plus.nl.yaml), URL home-battery-control-plus
```

Home Assistant reads packages in subfolders too (`!include_dir_named` looks in every folder under `packages/`), so the six files work from `packages/hbc_plus/`. Do not put a second copy of an HBC+ file anywhere else under `packages/`: two files with the same name or the same ids are refused.

## New installation

Got everything from [Requirements](#requirements)? The steps at a glance; each links to its details below.

1. **Back up** Home Assistant and Node-RED ([Step 1](#step-1--back-up)).
2. **Packages:** enable packages, copy the files, check your P1 sensor names, restart and run *HBC+ phase guard: apply defaults* ([Step 2](#step-2--home-assistant-packages)).
3. **Node-RED:** import the flows, check the server node (*Expose to global context*), deploy ([Step 3](#step-3--node-red-flows)).
4. **Dashboard:** new dashboard with URL `home-battery-control-plus`, paste `dashboards/hbc_plus.yaml`, *Admin only* ([Step 4](#step-4--dashboard)).
5. **Phase map and fuses** ([Step 5](#step-5--set-your-phase-map-and-fuse)).
6. **First start:** the *Setup* checklist, *Full control*, notifications and the self-test ([Step 6](#step-6--first-start)).

### Step 1 — Back up

1. Node-RED: menu ☰ → *Export* → *All flows* → *Download*.
2. Home Assistant: make a full backup (*Settings* → *System* → *Backups*), or at least copy your `packages/` folder and the YAML of your dashboards.

**Done when** you have downloaded the exported flows and the backup shows in Home Assistant under *Backups*.

### Step 2 — Home Assistant packages

1. **Packages enabled?** Open `configuration.yaml` (in the folder *File editor* or *Studio Code Server* opens) and check that it has:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

   If `homeassistant:` is already there, add only the `packages:` line under it. Create the folder `packages/` next to `configuration.yaml` if it does not exist.
2. **Copy the files** as in [Where the files go](#where-the-files-go):
   - the folder `packages/hbc_plus/` (six files) into your HA `packages/` folder;
   - `packages/hbc_config.yaml` into your HA `packages/` folder, next to `hbc_plus/`;
   - the folder `www/hbc-plus/` into your HA `www/` folder (create `www/` next to `packages/` if it is not there). It holds the logo for the dashboard header.

   How to copy? With the *Studio Code Server* app, drag the folders from the unzipped release into the explorer on the left. With the *Samba share* app, open the config folder as a network folder (Windows: `\\homeassistant.local\config`, Mac: *Go* → *Connect to Server* → `smb://homeassistant.local/config`) and copy as usual.

   Coming from HBC by CodeBob? Follow [Migrating from HBC](#migrating-from-hbc) instead: you keep your own config file. Updating HBC+? See [Updating HBC+](#updating-hbc).
3. Check that your P1 sensor names match (`sensor.p1_meter_power`, `sensor.p1_meter_power_phase_1` … `_3`). If not, uncomment option A or B in `hbc_config.yaml` and replace the sensors marked `<< YOUR` (the comments in the file explain both). Single-phase connection: uncomment only the total and phase 1 of option A, leave out phase 2 and 3, and set every battery to phase L1 in Step 5. Want *Follow month peak* and your meter has no `sensor.p1_meter_peak_demand_current_month`? Uncomment option C and point it to your month-peak sensor.
4. *Developer tools* → *Check configuration*, then restart Home Assistant. Any *Setup of package … failed* message names the file; see [Troubleshooting](user-guide.en.md#troubleshooting). A message under *Repairs* that MQTT is not set up correctly means the MQTT integration is missing; see [Home Assistant and MQTT](#home-assistant-and-mqtt).
5. Run the script **HBC+ phase guard: apply defaults** once (*Settings* → *Automations & scenes* → *Scripts* → the script → *Run*). It sets safe starting values; without it, Self-consumption among others does nothing.

<details><summary>What the script sets</summary>

New helpers without `initial:` start at their minimum or first option. The script sets:

- guard mode *Monitor*, *One battery per phase* and *SoC balance*;
- grid fuse and battery circuit 3680 W (16 A), margin 200 W;
- swap delta 5 %, dwell 15 min;
- the phase map M1/M4 = L1, M2/M5 = L2, M3/M6 = L3;
- the PID preset *Safe* (Kp 0.3, Ki 0.3, Kd 0.1).

Home Assistant restores these values after every later restart, so your own changes stay. Running the script again later puts the phase map and the fuses back to these defaults.

</details>

**Done when** *Check configuration* shows no errors, *Repairs* shows nothing about HBC+ or MQTT, and `input_select.house_battery_phase_guard_mode` shows *Monitor* in *Developer tools* → *States*.

### Step 3 — Node-RED flows

1. **Old tabs out first.** New installation without HBC or HBC+? Skip this step. Already have tabs from HBC+ or HBC? Do not follow this step, but [Updating HBC+](#updating-hbc) or [Migrating from HBC](#migrating-from-hbc). By hand, the old tabs must go first: Node-RED cannot replace a tab on import, it skips it or imports a copy, and then two control loops write to the same batteries.
2. **Import.** Menu ☰ → *Import* → *select a file to import* → choose `node-red/hbc-plus-all-flows.json` → *Import*. If Node-RED reports that the *HA System* server node already exists, leave it unselected, so your own server node and its access token stay.
3. **Check the server node.** Menu ☰ → *Configuration nodes* → under *server*, double-click *HA System* (or your own server node if you kept it):
   - Node-RED app: *Using the Home Assistant Add-on* is on; no address or token needed.
   - Node-RED installation of your own: enter the Home Assistant address (*Base URL*) and a *long-lived access token* (create one in Home Assistant under your profile → *Security*).
   - Node-RED installation of your own (for example Docker): give Node-RED the time zone of Home Assistant, in Docker with the environment variable `TZ` (`TZ=Europe/Amsterdam`), and restart it. Price takes its days and hours from Node-RED's clock. The Node-RED app follows Home Assistant by itself; *Run setup check* checks it (*Time zone*).
   - Switch on **Expose to global context**. *Read HA states (fast)*, the HBC+ planner and guard, and *Prepare request* in Price read the Home Assistant states from it. After a fresh import it is already on; on a server node you kept it often is not.

   <!-- screenshot: server node HA System with the Expose to global context checkbox -->
   Click *Update*.
4. **Deploy.** Click *Deploy* at the top right. The flows now run, but HBC+ does not steer the batteries yet: that only starts in [Step 6](#step-6--first-start).

**Done when** the 16 tabs *HBC+ … v1.5.0* are there, no node has a red triangle (missing setting) and the deploy succeeded without an error.

### Step 4 — Dashboard

1. *Settings* → *Dashboards* → *Add dashboard* → *New dashboard from scratch*, name it *Home Battery Control Plus*. **Use the URL `home-battery-control-plus`**, as these guides do. Home Assistant fills it in from the name; with another name, change the URL field to `home-battery-control-plus` before you save. <!-- screenshot: New dashboard dialog with the URL field --> Since v1.4 the buttons that open other views also work with another URL. You can rename the dashboard later, but not change its URL.
2. Open it → ⋮ → *Edit dashboard* → ⋮ → *Raw configuration editor*, paste the contents of `dashboards/hbc_plus.yaml` (or `dashboards/hbc_plus.nl.yaml` for the Dutch dashboard), save.
3. Open the **Phase guard** view and check that the grid and battery cards show values. Batteries you have not set up yet (Step 5) may be empty.
4. **Make it admin only.** *Settings* → *Dashboards* → select *Home Battery Control Plus* → switch on *Admin only*. From this dashboard you can hand the batteries to their firmware, change the control mode, run the self-test (it charges at 800 W) and change the phase map; other users of your Home Assistant (family, a wall tablet) should not.

**Done when** the dashboard opens at `/home-battery-control-plus`, the **Phase guard** view shows values, and tapping a grey heading opens an info popup.

### Step 5 — Set your phase map and fuse

First, on the **Setup** view (open it with the tile under *Settings & details* on the Overview), in the *Setup* checklist, set **Number of batteries** (1–6). Then, on the **Batteries** view, open *Marstek M1 settings* (M2, M3 … up to that number) under each battery you have and set *Connected to phase* to the phase the battery is physically connected to. Single-phase connection: choose *L1* for every battery (M2 starts on *L2*, M3 on *L3*). On the **Phase guard** view, under *Phase guard settings*, open *Limits* and set *Grid fuse per phase* to your main fuse and *Battery circuit* to the group the batteries of one phase share (A × 230 V; 16 A → 3680 W, the default for both). No separate battery group? Set both to the main fuse. Not sure which phase a battery is on? Once HBC+ runs (Step 6), the [setup self-test](user-guide.en.md#setup-self-test) measures it. Then continue with [Step 6](#step-6--first-start).

**Done when** the **Phase guard** view shows each battery under the right phase, with your values for *Grid fuse per phase* and *Battery circuit*.

### Step 6 — First start

1. **Setup.** <!-- screenshot: Setup checklist on the Setup view --> The **Setup** view has the *Setup* checklist; until you finish it, the Overview shows how many steps are done, with a link to it. Check **Number of batteries** (`input_number.house_battery_count`, set in Step 5). Check that *Grid Power Sensor* shows *Configured* and *Node-RED* shows *Configured and script deployed* (the Start flow turns `input_boolean.house_battery_control_has_node_red` on). Optionally enter your solar power sensor (step 3 of the checklist) for *Home power*. When all is done, *Hide onboarding details* folds the checklist away; *Setup is finished* then lists the steps, and the same button brings the checklist back.
2. **Battery entities.** Every battery needs its `marstek_mN_*` entities, from M1 up to the number you set. Check on the Overview, under *Batteries*, that each battery shows SoC and power.
3. **PID preset.** On the Overview, tap *PID Control* (under *Settings & details*) and choose *Safe* (see [Self-consumption and PID tuning](user-guide.en.md#self-consumption-and-pid-tuning)).
4. **Control mode.** On the Overview, choose *Control mode* **Manual** and the mode **Self-consumption** or **Solar only**: a safe start. *Schedule*, *Price* and *External* come later.
5. **Master mode.** Press **HBC+** under *Controller* on the Overview (*Master Battery Mode* = **Full control**). Only now does HBC+ steer the batteries. To hand them back to their own firmware, press *Battery* (*Marstek control*).
6. **Notifications.** On the *Connections* view, under *Notifications*, put your notify action in *Notify targets* (e.g. `notify.mobile_app_<phone>`; several comma-separated; empty = `notify.notify`; the notify entity of your phone works too) and press *Send a test notification*. A typo in the name gives no notification, only an error in the HA log. When HBC+ sends a notification is listed in [Notifications](user-guide.en.md#notifications).
7. **Self-test.** On the *Phase guard* view, section *Battery phase test*, press **Measure phases**. It first runs the setup check (its result is on the *Setup* view, section *Setup check*) and then measures which phase each battery is on; each battery charges briefly at 800 W for it. See [Setup self-test](user-guide.en.md#setup-self-test).

**Done when** the *Setup* checklist is complete, **HBC+** is active under *Controller*, the test notification arrived and the self-test shows *All checks passed*.

## After installing

- **Commissioning:** leave the phase guard on *Monitor* for a few days, then switch to *Enforce*; see [Commissioning](user-guide.en.md#commissioning-from-monitor-to-enforce).
- **Securing:** shield the Node-RED editor, MQTT and the dashboard; see [Securing your setup](user-guide.en.md#securing-your-setup). Restrict with an ACL in your broker who may write to `hbc/#`, and leave *Allow MQTT requests* on the *Connections* view off unless another device asks HBC+ for strategies.
- **Choosing a strategy:** *Schedule*, *Price* and *External*; see [Choosing a strategy](user-guide.en.md#choosing-a-strategy).
- **Flows or automations of your own** that want to request a strategy: see [Strategy requests](user-guide.en.md#strategy-requests-from-your-own-flows-and-home-assistant).

## Updating HBC+

A new HBC+ version comes as a new release on the [Releases page](https://github.com/CodeRubbere/HASS-HBC-Plus/releases); download it as in [Download the release](#download-the-release). Your settings are kept: they live in the helpers, and Home Assistant restores them after a restart.

**Minor and patch releases.** A minor release (1.3 → 1.4) replaces every part: all packages, all flows and the dashboard. A patch release (1.3.0 → 1.3.1) only replaces the parts it changed; its release notes name the files, and you copy only those. HBC+ checks that every part is of the same release: *HBC+ version mismatch* on the Overview and the *Software versions* status box on the Setup view tell you which part is older (*Show software version details* lists every part). Patch numbers may differ between parts. The update notice compares GitHub with the newest version you have installed, and after a patch release it lists every part you still have to copy.

1. **Back up** as in Step 1.
2. **Read the release notes** for files that were renamed or removed, and delete those from your HA `packages/` folder (v1.4: none; in v1.3: the seven package files became six in `packages/hbc_plus/`, see [Updating from v1.2](user-guide.en.md#updating-from-v12); in v1.0: `house_battery_control.yaml`, `house_battery_control_config.yaml`, `house_battery_deadline_charge.yaml` and `nodered_heartbeat.yaml` became `hbc_control.yaml`, `hbc_config.yaml`, `hbc_deadline_charge.yaml` and `hbc_heartbeat.yaml`).
3. **Packages:** delete the folder `hbc_plus/` in your HA `packages/` folder and copy the new one in its place. Leave `hbc_config.yaml` alone: that one is yours and is never replaced. Replacing the whole folder makes sure no file of an older release stays behind. If you changed a package yourself, carry that change over into the new file. Then *Check configuration* and restart HA: it loads new package files only when it starts.
4. **Dashboard:** if the release changed `dashboards/hbc_plus.yaml`, paste it again in the raw configuration editor. Copy `www/hbc-plus/` again as well when the release changed it. From v1.5, a popup then shows the steps that are left ([Upgrade popup](user-guide.en.md#upgrade-popup)).
5. **Flows:** with the Node-RED app, use the button on the *Setup* view: [Installing the flows with the button](#installing-the-flows-with-the-button). Otherwise: [Installing the flows by hand](#installing-the-flows-by-hand).
6. **New settings:** a helper that is new in a release starts at its minimum. Set it right after the update; the release notes name it (for example *Battery circuit per phase*). Running *HBC+ phase guard: apply defaults* also sets it, but resets the phase map too.

### Installing the flows with the button

*New in v1.4.* HBC+ replaces its own tabs in Node-RED: you no longer delete and import them. Does it work on your installation?

| Your installation | The button |
| --- | --- |
| Home Assistant OS or Supervised, with the **Node-RED app** (add-on) | Works |
| Node-RED in Docker or on another machine, also next to Home Assistant OS | Does not work: [by hand](#installing-the-flows-by-hand) |
| Home Assistant Container or Core (these have no apps) | Does not work: [by hand](#installing-the-flows-by-hand) |
| No HBC or HBC+ tab in Node-RED yet | Does not work the first time: import once, as in [Step 3](#step-3--node-red-flows) |

Pressing it where it does not work does no harm: HBC+ says that nothing was changed.

**Before you start:** the new package files are in and Home Assistant has restarted, the new dashboard is in, and open changes in the Node-RED editor are deployed or closed.

1. Open the **Setup** view (the tile under *Settings & details* on the Overview) and look under *Software versions*. The message there names the next step:

   | Message | What you do |
   | --- | --- |
   | *Step 1 of 2: load the … package files* | Copy the folder `packages/hbc_plus/` if you did not do that yet, then press *Restart Home Assistant* |
   | *The new package files … are in the folder* | Press *Restart Home Assistant* |
   | *Now install the Node-RED flows of …* | Go on with step 2 below |
   | *Node-RED … tabs up-to-date* | Nothing: you are done |
   | *Node-RED … tabs differ from the release* | Changed them yourself? Leave it. Otherwise go on with step 3 below |

2. Press **Check Node-RED tabs**. This only reads. After a moment you see *Ready to update the Node-RED tabs*, with the old and the new version, what stays and what goes. Lines with ⚠️ need your attention.
3. Press **Update Node-RED tabs** and confirm. HBC+ first makes a backup, then replaces its tabs and checks that they work. This usually takes about 1 minute, 5 at most. Do not restart Home Assistant or Node-RED while you see *Update running, please wait*.
4. Wait for *Node-RED tabs updated to v1.5.0*. Then look at *Controller* on the Overview: does it not show **HBC+**, press it to let HBC+ steer the batteries again. Are you migrating from HBC, do that only in step 10 of [Migrating from HBC](#migrating-from-hbc).

**Good to know**

- **What stays:** your own tabs, the server node with its token, and the environment variables of the HBC+ tabs. **What goes:** extra copies of HBC+ tabs, the tabs of the original HBC, and changes you made inside HBC+ tabs. The backup has them.
- **When the new tabs do not work,** HBC+ puts the previous ones back by itself and sends a notification.
- **Going back yourself:** press *Put the previous tabs back*, in the same place. It restores the last backup of the HBC+ and HBC tabs. The package files keep their new version, so HBC+ then reports a version mismatch.
- **Backups** are in `/config/hbc_plus_backup`, the last five. They hold all your flows as text: do not share them without looking.

All details are in [Updating the Node-RED tabs](user-guide.en.md#updating-the-node-red-tabs) in the user guide.

**Done when** *Software versions* on the Setup view reports no old tabs and no version mismatch.

### Installing the flows by hand

For Node-RED that is not an app in Home Assistant, or when the button does not work. Node-RED cannot replace a flow tab on import (it skips it or imports a copy), so the old tabs go first.

1. **Delete the old tabs.** In the Node-RED editor, double-click each tab whose name starts with *HBC+* and choose *Delete*, extra copies too. Leave your own flows alone and do not deploy yet.
2. **Import** `node-red/hbc-plus-all-flows.json` once. If Node-RED reports that the *HA System* server node already exists, leave it unselected.
3. **Deploy.** HBC+ then sets the mode and power of every battery once more, which is normal.
4. **Check your own flows.** The tabs come back with the same node ids; if a flow of your own links to an HBC+ tab, open its link node and check that it still points to the right target.

Changes you made inside HBC+ tabs are gone. From v1.3 the notification targets live in *Notify targets* on the Connections view, outside the flows, so they stay (updating from v1.2 or older: see [Updating from v1.2](user-guide.en.md#updating-from-v12), step 5).

**Done when** Node-RED has 16 tabs *HBC+ … v1.5.0*, each only once.

### From card-mod to UI eXtension

Since v1.4 HBC+ uses **UI eXtension** (UIX) for the dashboard styling instead of card-mod. card-mod can load after the cards are drawn; the dashboard then misses its colours and frames, and shows an empty round badge next to the clock. UI eXtension loads before the cards. It reads the same `card_mod:` settings, so the HBC+ dashboard and other dashboards of yours keep their styling.

1. Update HBC+ to v1.4 first. Before v1.4, HBC+ reports card-mod as *not found* once you remove it.
2. In **Marketplace**, remove *card-mod*. Then open `configuration.yaml` (*File editor* or *Studio Code Server*) and search for `extra_module_url`. Is there a line with `card-mod.js` under it, remove that line, and `extra_module_url:` too when nothing else is under it; leave the rest of `frontend:` alone. Not there? Then you never added it, or it is in a package or included file: search all files for `card-mod.js`. Restart Home Assistant.
3. In **Marketplace**, download *UI eXtension*. Check that it is listed under *Settings* → *Devices & services*; if not, restart Home Assistant and add it with *Add integration*. If it says that card-mod is still there, delete `card-mod.js` under *Settings* → *Dashboards* → ⋮ → *Resources*.
4. Reload the browser; in the Home Assistant app: close and reopen it.

Is your Home Assistant older than 2026.12? Choose an older version of UI eXtension when downloading (9.0 needs 2026.11), or keep card-mod for now: HBC+ v1.4 works with either.

## Migrating from HBC

Coming from House Battery Control (HBC) by CodeBob? HBC+ started from HBC v4.15.1 and keeps its helper names, so you do not have to start over. These steps are for HBC v4.x; with an older HBC, update to v4.15.1 first or install HBC+ as new.

**Your files before and after**

```text
Before (HBC)                                   After (HBC+)
packages/                                      packages/
├── house_battery_control.yaml     → delete    ├── hbc_config.yaml       ← your house_battery_control_config.yaml, renamed
└── house_battery_control_config.yaml          └── hbc_plus/             ← copied from the release (six files)
                                               www/hbc-plus/             ← copied from the release (dashboard logo)
Node-RED: tabs "Home Battery …", "Strategy … v4.x"   → deleted, replaced by the 16 tabs "HBC+ … v1.5.0"
Dashboard: URL home-battery                         → new dashboard, URL home-battery-control-plus
```

**What carries over and what changes**

| | HBC | HBC+ |
| --- | --- | --- |
| Settings (strategy, Timed, Price, Charge, Sell, PID, battery count) | `input_*.house_battery_*` | Same entities: your values stay |
| Packages | `house_battery_control.yaml`, `house_battery_control_config.yaml` | The folder `hbc_plus/` (six files) from the release, plus your own `house_battery_control_config.yaml`, renamed to `hbc_config.yaml` |
| Grid meter | `sensor.p1_meter_power` | The same, **plus** per phase `sensor.p1_meter_power_phase_1` … `_3` |
| Batteries | `marstek_mN_*` | The same, up to 6, plus a phase per battery (phase map) |
| Node-RED | Tabs *Home Battery …* and *Strategy … v4.x* | Tabs *HBC+ …*; the HBC tabs are deleted |
| Palette | `time-range-switch`, `node-red-node-smooth` | `time-range-switch` only |
| Requirements | apexcharts-card, Cheapest Energy Hours | Also **MQTT**, apexcharts-card **2.3 or newer**, **UI eXtension**, **fold-entity-row** and **browser_mod** |
| Dashboard | URL `home-battery` | New dashboard, URL `home-battery-control-plus` |
| Strategy changes from your own flows | Write `input_select.house_battery_strategy` | Through the *Strategy arbiter* (link call *Strategy request*) |

**Step by step**

1. **Back up.** Node-RED: *Export* → *All flows* → *Download*. Home Assistant: a full backup. Keep both until HBC+ has run well for a week: they are your way back.
2. **Write down your PID values.** On the HBC dashboard: Kp, Ki, Kd and output dampening. Step 5 sets the preset *Safe*, which overwrites them.
3. **Hand the batteries to their firmware.** Set *Master Battery Mode* to *Marstek control*. The batteries now run on their own firmware while you switch, and nothing writes to them twice.
4. **Check the requirements** (see [Requirements](#requirements)):
   - MQTT: the MQTT integration with a broker (for example the Mosquitto broker app).
   - Grid meter per phase: HBC only needed `sensor.p1_meter_power`; HBC+ also reads `sensor.p1_meter_power_phase_1` … `_3`, in W, positive on import. A HomeWizard P1 provides these names already.
   - From Marketplace: **UI eXtension** (instead of card-mod), **fold-entity-row** and **browser_mod** (new; browser_mod also needs a restart and *Add integration* → *Browser Mod*). apexcharts-card and Cheapest Energy Hours you already have from HBC. Reload the browser afterwards.
5. **Packages.**
   1. **Rename** your own `house_battery_control_config.yaml` to `hbc_config.yaml`, in your HA `packages/` folder. It keeps your P1 alias with its `unique_id: p1_meter_power`, so the entity id stays `sensor.p1_meter_power`. The `hbc_config.yaml` in this repository is for new HBC+ installations: do not copy it over your renamed file.
   2. **Add the phase sensors** to your renamed `hbc_config.yaml`. Take the three *phase* aliases (`P1 meter power phase 1` … `3`) from option A (or option B) of the repository's `hbc_config.yaml`, put them under the `- sensor:` list of your existing `template:` block, and fill in your own sensors. Single-phase connection: take only phase 1. Do not take the first alias of option A (`P1 meter power`): you already have it, and a second one would become `sensor.p1_meter_power_2`.
   3. **Delete** `house_battery_control.yaml` from your HA `packages/` folder. With both HBC and HBC+ packages present, Home Assistant sees duplicate ids and refuses them. Also remove any HBC entities you once copied into `configuration.yaml` or another file (search `/config` for `house_battery_strategy`). Check after the restart: `input_select.house_battery_strategy` (*Developer tools* → *States*) must offer *Self-test* and *Charge Deadline*; does it still show *Charge Dynamic*, the old definition is still active. The setup check (*Setup* view) also looks for the old files: *Old HBC files*.
   4. **Copy** the folder `packages/hbc_plus/` (not `hbc_config.yaml`) and the folder `www/hbc-plus/` as in [Step 2](#step-2--home-assistant-packages). *Check configuration* and restart Home Assistant.
   5. Run the script **HBC+ phase guard: apply defaults** once. Then put back the PID values you wrote down in step 2 (*PID Control* on the Overview, preset *Custom*).
6. **Node-RED.** With the Node-RED app and v1.4 or newer, a button does steps 1 to 3 below: do step 8 (*Dashboard*) first, then press *Check Node-RED tabs* and *Update Node-RED tabs* on the *Setup* view. It removes the HBC tabs and puts the HBC+ tabs in their place, with a backup (see [Installing the flows with the button](#installing-the-flows-with-the-button)). Leave *Master Battery Mode* on *Marstek control*. Continue with step 4 below. By hand:
   1. Delete **every HBC tab**: *Home Battery Master Switch*, *Home Battery PID presets*, *Home Battery Start v4.x* (and *Home Battery Start - deprecated*, if present), and *Strategy Charge / Dynamic / Full stop / Partials / Self-consumption / Sell / Timed v4.x*. Double-click each tab → *Delete*; do not deploy yet. Disabling is not enough: the HBC and HBC+ Start tabs share node ids, so Node-RED would import copies, and two control loops would write to the same batteries.
   2. *Import* `node-red/hbc-plus-all-flows.json` as in [Step 3](#step-3--node-red-flows). Node-RED reports that the HA server node already exists (HBC uses the same id): leave it unselected, so your own server node and its access token stay. Check that **Expose to global context** is on.
   3. *Deploy*. Then, under *Manage palette*, you can remove `node-red-node-smooth`.
   4. Set your notify target once, on the *Connections* view under *Notifications*, and send a test notification (see [Step 6](#step-6--first-start)).
7. **Flows of your own.** Did a flow of your own link to an HBC tab, or set `input_select.house_battery_strategy` itself (for example HBC's *super-strategy* or *custom strategy* examples)? Link it to the HBC+ tab again, and let it request strategies through the *Strategy arbiter* (see [Strategy requests](user-guide.en.md#strategy-requests-from-your-own-flows-and-home-assistant)). The arbiter is the only writer of the strategy selection; a flow that writes it directly is overruled.
8. **Dashboard.** Add a new dashboard named *Home Battery Control Plus* with **URL `home-battery-control-plus`** and paste `dashboards/hbc_plus.yaml`, as in [Step 4](#step-4--dashboard). Keep the old HBC dashboard until the new one works, then delete it.
9. **Phase map and fuses.** Set each battery's phase on the **Batteries** view, and the grid fuse and battery circuit on the **Phase guard** view (*Phase guard settings* → *Limits*), as in [Step 5](#step-5--set-your-phase-map-and-fuse).
10. **Back to Full control.** Go through the *Setup* checklist on the Setup view, check on the Overview that every battery shows SoC and power, and press **HBC+** under *Controller* (*Full control*). Your strategy is the one you had in HBC.
11. **Commission.** Leave the phase guard on *Monitor* for a few days, then switch to *Enforce* (see [Commissioning](user-guide.en.md#commissioning-from-monitor-to-enforce)).

**Good to know**

- **Tariff source.** Your Price data source stays as it was. *Grid Clock* (buy and sell prices for your own supplier, no extra integration) is optional; see [Grid Clock feed](user-guide.en.md#grid-clock-feed).
- **New strategies.** *Charge Deadline* is added to the strategy lists; nothing uses it until you choose it.
- **Way back to HBC.** Set *Marstek control*, delete the HBC+ tabs, the folder `packages/hbc_plus/` and the HBC+ dashboard, rename `hbc_config.yaml` back to `house_battery_control_config.yaml` (the phase sensors may stay), put back `house_battery_control.yaml` and import your exported HBC flows. Did the button remove the HBC tabs, and did you not update with it since? Then *Put the previous tabs back* on the *Setup* view does the Node-RED part; press it before you delete the folder and the dashboard. Your settings survive both ways.

## Removing HBC+

Want to stop using HBC+? Your batteries go back to their own firmware and Home Assistant is as it was before the installation.

1. **Batteries back to their firmware.** On the Overview, under *Controller*, press *Battery* (*Marstek control*).
2. **Node-RED.** Delete every tab whose name starts with *HBC+* (double-click → *Delete*) and deploy. The *HA System* server node can stay if other flows use it.
3. **Packages.** Delete the folder `packages/hbc_plus/`, `packages/hbc_config.yaml` and `www/hbc-plus/`. If you use no other packages, also remove the `packages:` line from `configuration.yaml`. *Check configuration* and restart.
4. **Dashboard.** Delete the *Home Battery Control Plus* dashboard (*Settings* → *Dashboards*).
5. **Leftover entities.** If HBC+ entities remain as *Unavailable*, delete them under *Settings* → *Devices & services* → *Entities*.
6. **Optional.** Remove the Marketplace items and the palette `node-red-contrib-time-range-switch` if nothing else uses them.

## Installation problems

- **Repairs: *MQTT is not set up correctly*.** The MQTT integration is missing. Install it as in [Home Assistant and MQTT](#home-assistant-and-mqtt) and restart Home Assistant; you do not need to run *apply defaults* again.
- **Node-RED reports an unknown node type `time-range-switch`.** Install the palette `node-red-contrib-time-range-switch` (see [Node-RED](#node-red)) and deploy again.
- **No *Check Node-RED tabs* on the Setup view.** The v1.4 package files are not loaded, or the dashboard is older. Follow the message under *Software versions*; if it still names the old version after a restart, the files are in another folder than the one Home Assistant reads.
- ***Check Node-RED tabs* says that Home Assistant cannot reach the Node-RED app.** Start the app under *Settings* → *Apps*. Is your Node-RED not an app in Home Assistant, then the button cannot work: [install the flows by hand](#installing-the-flows-by-hand).
- ***Check Node-RED tabs* names missing node types.** Install that palette (see [Node-RED](#node-red)) and check again.
- ***Setup of package … failed* after the restart.** The message names the file. Often there is a second copy of an HBC+ file under `packages/`; see [Where the files go](#where-the-files-go).
- **Dashboard without colours or frames, or with an empty round badge next to the clock.** The styling is not loaded. With card-mod: switch to UI eXtension, see [From card-mod to UI eXtension](#from-card-mod-to-ui-extension). With UI eXtension: check that it is listed under *Settings* → *Devices & services* and reload the browser.
- **Empty price chart or no info popups.** Check the five items from [Marketplace](#marketplace-dashboard-and-prices) and reload the browser.

More: [Troubleshooting](user-guide.en.md#troubleshooting) in the user guide. Still stuck? Ask on [Discord](https://discord.com/channels/1422227123925680228/1422227124391252080) or open an issue on [GitHub](https://github.com/CodeRubbere/HASS-HBC-Plus/issues), and say what you saw and at which step.
