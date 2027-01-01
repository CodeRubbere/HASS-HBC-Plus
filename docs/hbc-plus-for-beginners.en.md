# HBC+ for beginners

*HBC+ v1.4 — installing, setting up and using Home Battery Control Plus, in plain words.*

This is the short, friendly version. Every chapter ends with a link to the full [user guide](user-guide.en.md) for when you want the details.

> 🇳🇱 Nederlands: [HBC+ voor beginners](hbc-plus-voor-beginners.nl.md)

HBC+ builds on HBC (House Battery Control) by CodeBob — all credit for the foundation goes to him.

---

## 1. What HBC+ does

You have one or more home batteries (Marstek Venus E, up to six) and a smart meter. HBC+ decides, every few seconds, whether each battery charges, discharges or rests, so that:

- the power you take from the grid stays close to 0 W (use your own solar and battery first);
- the batteries charge when electricity is cheap and are used when it is expensive, if you want that;
- no phase of your house is ever overloaded (the **phase guard**);
- you can see what the batteries save you, in euros.

It runs in **Home Assistant** (the screens and settings) and **Node-RED** (the brain that does the steering). You use it through one dashboard: *Home Battery Control Plus*.

**Nothing happens until you say so.** After installing, the batteries keep running on their own firmware until you press **HBC+** on the dashboard.

---

## 2. What you need

Tick these off before you start.

| ✔ | What | Why |
| --- | --- | --- |
| ☐ | **Home Assistant** | Where HBC+ lives |
| ☐ | **Node-RED** (the Home Assistant app/add-on is fine) | Does the steering |
| ☐ | **MQTT** (for example the Mosquitto app) | HBC+ uses it to report that it is alive |
| ☐ | **Marstek Venus E** batteries in Home Assistant, named `marstek_m1_…`, `marstek_m2_…` | The batteries HBC+ steers |
| ☐ | **A P1 smart meter** in Home Assistant with total power and power per phase (a HomeWizard P1 works as is) | HBC+ measures what your house does |
| ☐ | **Five items from the Marketplace** (see step 1 below) | For prices and the dashboard |
| ☐ | **About an hour** | Installing plus a first check |

Not sure about the phases or fuses in your house? Ask an electrician. HBC+ protects your fuses, but it needs the right numbers.

---

## 3. Install in six steps

### Step 1 — Marketplace

In Home Assistant open **Marketplace**, search and **Download** each of these:

1. **Cheapest Energy Hours** — finds the cheap and expensive hours
2. **UI eXtension** — dashboard styling. Do you have card-mod? [Remove that first](installation.en.md#from-card-mod-to-ui-extension)
3. **apexcharts-card** (2.3 or newer) — the price and history charts
4. **fold-entity-row** — folds settings away
5. **browser_mod** — the info popups

Restart Home Assistant. Then go to *Settings* → *Devices & services* → *Add integration* → **Browser Mod**. Reload your browser (in the phone app: close and reopen it).

*Exactly how: [Marketplace in the installation guide](installation.en.md#marketplace-dashboard-and-prices).*

### Step 2 — Back up

- Node-RED: menu → *Export* → *All flows* → *Download*.
- Home Assistant: *Settings* → *System* → *Backups* → make a full backup.

This is your way back if anything goes wrong.

*Exactly how: [Step 1 in the installation guide](installation.en.md#step-1--back-up).*

### Step 3 — Copy the files

Download the latest release from the [Releases page](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest): under *Assets*, take **hbc-plus-vX.Y.Z.zip** and unzip it.

Open your Home Assistant config folder (the folder with `configuration.yaml`; the *File editor* or *Studio Code Server* app shows it). Make sure `configuration.yaml` contains:

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Now copy so that it looks like this:

```text
configuration.yaml
packages/
├── hbc_config.yaml      ← from the zip: YOUR file, you may edit it
└── hbc_plus/            ← from the zip: the whole folder, do not edit
www/
└── hbc-plus/            ← from the zip: the dashboard logo
```

Does your meter use other names than `sensor.p1_meter_power` and `sensor.p1_meter_power_phase_1` … `_3`? Open `hbc_config.yaml`: it explains how to point HBC+ to your own sensors (option A or B). Does your house have one phase? Then you only need the total and phase 1; leave out phase 2 and 3.

Then: *Developer tools* → **Check configuration** → **Restart**. After the restart, go to *Settings* → *Automations & scenes* → *Scripts* and run **HBC+ phase guard: apply defaults** once.

*Exactly how: [Step 2 in the installation guide](installation.en.md#step-2--home-assistant-packages).*

### Step 4 — Node-RED

1. In Node-RED: menu → **Import** → choose `node-red/hbc-plus-all-flows.json` → *Import*.
2. Does Node-RED say the *HA System* server node already exists? Leave that one unticked, so your own connection stays.
3. Double-click the *HA System* server node and make sure **Expose to global context** is on.
4. Press **Deploy**.

You now have 16 tabs whose names start with *HBC+*.

*Exactly how: [Step 3 in the installation guide](installation.en.md#step-3--node-red-flows).*

### Step 5 — The dashboard

1. *Settings* → *Dashboards* → *Add dashboard* → *New dashboard from scratch*.
2. Name: **Home Battery Control Plus**. Use the URL **`home-battery-control-plus`** (check it before you save; it cannot be changed later).
3. Open it → ⋮ → *Edit dashboard* → ⋮ → *Raw configuration editor* → paste the whole content of `dashboards/hbc_plus.yaml` (Dutch: `hbc_plus.nl.yaml`) → *Save*.
4. Back in *Settings* → *Dashboards*, switch on **Admin only** for this dashboard: whoever can open it can steer your batteries.

*Exactly how: [Step 4 in the installation guide](installation.en.md#step-4--dashboard).*

### Step 6 — Tell HBC+ about your house

Open the dashboard and tap the **Setup** tile (clipboard icon) under *Settings & details* on the Overview. Work through the **Setup** checklist from top to bottom:

1. **Number of batteries** — how many you have (1–6).
2. **Grid power sensor** — should say *Configured*. If not, go back to step 3 and check `hbc_config.yaml`.
3. **Solar power sensor** — optional: the sensor of your solar panels in W, so *Home power* is right.
4. **Node-RED** — should say *Configured and script deployed*.
5. … and the rest of the list.

Then:

- **Phase of each battery** — on the **Batteries** view, open *Marstek M1 settings* (M2, M3 …) under each battery and choose the phase it is connected to (L1, L2 or L3). Not sure? The self-test below measures it. One phase in your house? Choose L1 for every battery.
- **Fuses** — on the **Phase guard** view, under *Phase guard settings*, open *Limits*: *Grid fuse per phase* is your main fuse, *Battery circuit* the group your batteries are on. Amps × 230 = watts: 25 A → 5750 W, 16 A → 3680 W.
- **Notifications** — under *Notifications*, type your phone's notify action (for example `notify.mobile_app_my_phone`; the notify entity `notify.my_phone` works too) and press **Test**. You should get a message.
- **Self-test** — on the **Phase guard** view, under *Battery phase test*, press **Measure phases**. HBC+ first checks everything, then each battery charges briefly at 800 W, one at a time, to measure the phases. You want green twice: *All batteries on the expected phase* here, and *All 13 checks passed* under *Setup check* on the **Setup** view. With one phase there is nothing to measure: you then see *Single-phase connection* here, also green.

*Exactly how: [Steps 5 and 6 in the installation guide](installation.en.md#step-5--set-your-phase-map-and-fuse).*

### Go!

On the **Overview**, under *Controller*, press **HBC+**. Under *Control mode* choose **Manual** and then **Self-consumption**. HBC+ is now steering.

Leave the phase guard on **Monitor** for a few days (it only watches and tells you what it would do). When everything looks right, switch it to **Enforce** on the Phase guard view.

Full details: [New installation](installation.en.md#new-installation).

---

## 4. Coming from HBC?

Already using HBC by CodeBob? You do not start over: your settings carry over. In short:

1. **Back up**, write down your PID values, and set *Master Battery Mode* to *Marstek control* so the batteries run on their own while you switch.
2. In `packages/`: **delete** `house_battery_control.yaml`, **rename** your own `house_battery_control_config.yaml` to `hbc_config.yaml`, and add the three per-phase sensors to it (copy them from option A in the `hbc_config.yaml` of the zip; with one phase in your house, only phase 1). Do *not* copy the zip's `hbc_config.yaml` over yours.
3. Copy the folder `hbc_plus/` into `packages/` and `www/hbc-plus/` into `www/`, as in step 3 above.
4. In Node-RED, **delete every HBC tab**, then import the HBC+ flows as in step 4. With the Node-RED app a button does both: make the dashboard first (step 5), then press *Check Node-RED tabs* and *Update Node-RED tabs* on the *Setup* view. Never run HBC and HBC+ together.
5. Make the new dashboard as in step 5 (keep the old HBC dashboard until the new one works).
6. Do step 6, then press **HBC+**.

```text
Before                                  After
packages/                               packages/
├── house_battery_control.yaml  ✗      ├── hbc_config.yaml   (your old config, renamed)
└── house_battery_control_config.yaml   └── hbc_plus/         (new)
                                        www/hbc-plus/         (new)
```

Full details: [Migrating from HBC](installation.en.md#migrating-from-hbc).

---

## 5. Using HBC+ every day

### Two questions: who decides, and how?

**Controller — who decides?**

| Button | Means |
| --- | --- |
| **HBC+** | HBC+ steers the batteries |
| **Battery** | The batteries steer themselves (Marstek firmware, as set in the Marstek app) |
| **Manual** | The Marstek firmware in its manual mode |

**Control mode — how does HBC+ decide?** (only with Controller *HBC+*)

| Control mode | In plain words | Example |
| --- | --- | --- |
| **Manual** | You pick one thing the batteries do, all day | *Self-consumption*: use your own solar and battery, keep the grid at 0 W |
| **Schedule** | A different mode per time of day | 23:00–07:00 *Charge*, 17:00–21:00 *Sell*, the rest *Self-consumption* |
| **Price** | A mode per price: cheap, normal or expensive | Charge in the cheapest night hours, use the battery in the evening peak |
| **External** | Another program decides (HELIOS or Batterijplan) | Only if you installed one of them; if it cannot steer, the batteries stop |

**The modes under Manual**

| Mode | What the batteries do |
| --- | --- |
| Self-consumption | Keep the grid at 0 W: store solar surplus, cover your house use |
| Solar only | Only store solar surplus, never discharge |
| Zero import | Only discharge, so you buy nothing from the grid |
| Standby | Rest (and still help when you go over a grid limit) |
| Charge | Charge from the grid until a goal: full, a %, a kWh reserve, or leaving room for today's sun |
| Charge deadline | Charge to a goal before a set time, in the cheapest quarters. Chosen for the cheap periods of Price or for a Schedule period, the time window fills itself (also past midnight) |
| Sell | Discharge to the grid until a goal |
| Stop | Everything off, 0 W |

### Reading the dashboard

**The badges at the top** are on every view:

- **Health** — green border: all well; red: HBC+ logged a problem (tap the alert on the Overview).
- **Controller** — who steers the batteries: *HBC+*, *Battery* or *Manual*. The icon is the same as on the button.
- **Control mode** — Manual, Schedule, Price, or with *External* the program you chose: *Helios* or *Batterijplan*.
- **Strategy** — what the batteries actually do right now, for example *Self-consumption*.

**The coloured boxes** at the top of each section tell you, in words, how it stands:

| Colour | Means |
| --- | --- |
| 🟩 Green | All fine |
| 🟦 Blue | Information: something is planned or off by choice |
| 🟧 Amber | Have a look: something needs your attention |
| 🟥 Red | Something is wrong or unsafe |

**The tiles under *Settings & details*** use colors too: a green icon is good, yellow asks for a look, red is a problem or a low value, such as nearly empty batteries.

**The grey lines with ⓘ** open a short explanation with an example. **Rows with ⌄** fold out settings you rarely change. Anything you fold open folds back by itself after 5 minutes.

**Dashboard mode** (on after every restart) keeps the Overview calm: only what you need to see. The badges sit in two rows: what HBC+ does on top, switches below. Press *Configure* to see all settings and *Dashboard* to go back; the *Batteries*, *Prices* and *Strategies* badges show an extra column (amber while open). *Info & guides* shows or hides the links to the guides.

**Blue frame = what runs now.** The card with a blue frame is what HBC+ does right now: the active period (*Schedule*), the price class of this quarter (*Price*) and the strategy in the *Strategies* column. In Dashboard mode that column shows only the strategy that runs.

### The views

| View | What you find there |
| --- | --- |
| **Overview** | Who decides, the control mode and its settings, prices, alerts, what happens now |
| **Batteries** | Each battery (charge level, power, phase), the round-trip efficiency, battery calibration and the charging order |
| **PID Control** (on the Overview, under *Settings & details*) | How smoothly Self-consumption steers (leave it on preset *Safe*) |
| **Phase guard** | Each phase against its fuse, and the self-test |
| **Peak shaving** | The grid limits, for example for a capacity tariff |
| **Savings** | What the batteries saved you: today, this month, this year, and what the energy in them cost |
| **Energy overview** (on the Overview, under *Settings & details*) | Where your energy comes from and where it goes: grid, batteries, solar and home use, through a day, per day and per month |
| **Setup** | The setup checklist, versions and the setup check |
| **Connections** | EV stop trigger, MQTT requests and notifications |
| **Tariff & price guard** (the *Tariff Source* tile) | Where HBC+ gets its prices, and what the batteries do while prices are negative |
| **Node-RED log** (on the Overview, under *Settings & details*) | For troubleshooting: what HBC+ decided and why |

---

## 6. Good to know

- **Prices.** By default HBC+ gets your real buy and sell prices per quarter from **Grid Clock**, free, without an account. Tap the *Tariff Source* tile on the Overview and choose your country zone and your supplier under *Tariff data source*. Another price source (Frank Energie, Nordpool, Tibber, …) gives no sell price; HBC+ then values selling at the buy price. Choose Grid Clock for correct sell prices.
- **Add additional quarters when needed.** Are the cheap quarters too few to fill the batteries? Then Price also charges in the regular quarters between them that cost at most 1 ct more. Off by default; the switch is under *Cheap periods*.
- **Save energy for expensive hours.** Are your batteries empty before the most expensive hours start? With this switch HBC+ keeps the energy the house will need then. HBC+ first has to learn your use for 7 working days and 4 weekend days. With solar panels, set up the solar forecasts first. Off by default; the switch is under *Expensive periods*.
- **Stop after reaching the goal.** With *Manual*, Charge and Sell start again when the batteries drop below or rise above the goal. Do you want them to run once? Turn on this switch under *Then switch to*. Off by default.
- **Battery calibration.** A battery that has not been full for 14 days is charged to 100 % once, in the cheapest night hours, so its charge reading stays honest. Automatic; you get a notification.
- **Negative prices.** The *price guard* can store your solar instead of paying to export it. Off by default; turn it on under *Price guard settings* (the *Tariff Source* tile).
- **Electric car.** Set the *EV stop trigger* on the Connections view, so the batteries do not empty themselves into your car.
- **Capacity tariff (Belgium).** On the *Peak shaving* view you can cap what you take from the grid, and let the cap *follow the month peak* once that peak is already on your bill.
- **Savings.** The *Savings* view compares your energy bill with and without the batteries. Fixed costs are left out, because they are the same either way.
- **What is in your batteries?** The same view shows how much energy is stored, what a kWh of it cost you on average and how much of it is solar, for example *6,7 kWh at 11,0 ct/kWh, solar 2,6 kWh (38%)*. Is the price now higher? Then using that energy pays. Solar counts as free, grid energy at the price you paid. Only with Grid Clock.

---

## 7. Something wrong?

| You see | Do this |
| --- | --- |
| *HBC+ is not steering the batteries* | Check that Node-RED runs and that your P1 meter still sends values. The batteries went back to their own firmware to be safe |
| *HBC+ logged a problem* | Tap it: it says what went wrong and, for known problems, how to fix it |
| *No energy prices* | Tap the *Tariff Source* tile on the Overview and check *Tariff data source*; with Grid Clock the box says why |
| The supplier list only shows *Market price (no supplier)* | Wait a few minutes: HBC+ loads the list again by itself. Still empty? Check that Home Assistant has internet |
| *No connection to Home Assistant* | Usually Home Assistant is restarting or updating: wait a few minutes. Does it last? Restart the Node-RED app and check in Node-RED that the Home Assistant nodes say *connected* |
| Tapping a grey ⓘ line does nothing | browser_mod is missing: install it, restart, add the *Browser Mod* integration, reload the browser |
| A box says *… to check* under *Software versions* | One part of HBC+ is of another version: copy all files of the same release again |
| No test notification arrives | Check the name in *Notify targets*: it must be exactly your notify action or notify entity |

Still stuck? Tap *User guide* under *Info & guides* at the bottom of the Overview, open **Node-RED log** (on the Overview, under *Settings & details*) and press *Live* to see what HBC+ decides, or look in [Troubleshooting](user-guide.en.md#troubleshooting). Bugs: [report a problem](https://github.com/CodeRubbere/HASS-HBC-Plus/issues/new?template=bug_report.yml). Questions: ask on [Discord](https://discord.com/channels/1422227123925680228/1422227124391252080).

---

## 8. Updating to a new version

1. Back up (step 2).
2. Replace the folder `packages/hbc_plus/` as a whole with the new one. **Keep your `hbc_config.yaml`.** Check the configuration and restart.
3. Paste the new `dashboards/hbc_plus.yaml` (Dutch: `hbc_plus.nl.yaml`) in the raw configuration editor.
4. On the *Setup* view, press *Check Node-RED tabs* and then *Update Node-RED tabs*. Is Node-RED not an app in Home Assistant, then do it by hand: in Node-RED, **first** delete every tab whose name starts with *HBC+*, then import `hbc-plus-all-flows.json` once and deploy. Do not skip the deleting: two copies of a tab stop the battery control.

Your settings stay. The release notes say what is new and whether anything extra is needed. When a new version is out, the Overview tells you. A blue line under *Status & control* also tells you when a Marketplace item, the Mosquitto broker or Node-RED app, or Batterijplan or HELIOS has a newer version; update those under *Settings → Updates* or in the Marketplace.

Full details: [Updating HBC+](installation.en.md#updating-hbc).

---

## 9. Words you will meet

| Word | Means |
| --- | --- |
| **Phase (L1, L2, L3)** | Most houses have three "lines" of power, each with its own fuse |
| **Phase guard** | The part of HBC+ that keeps each phase under its fuse |
| **Monitor / Enforce** | The phase guard only watches / really acts |
| **Strategy** | What the batteries do: Self-consumption, Charge, Sell, … |
| **Cheap / expensive quarter** | A 15-minute block that HBC+ marked as cheap or expensive |
| **Minimum spread** | How much cheaper the cheap price must be than the expensive one before buying and selling back pays |
| **SoC** | State of charge: how full a battery is, in %. For its settings HBC+ means the *usable* part: 0 % when the battery reaches the reserve it keeps (its discharge cutoff, for example 11 %), 100 % at its charge limit. Below the cutoff it shows a negative %. This is what *Charge until SoC* and *Sell until SoC* mean. The battery cards on the Overview show the battery's own SoC; tap the *Battery SoC* badge next to *Battery values* to see the usable SoC |
| **PID** | The math that steers smoothly to 0 W; leave it on *Safe* |
| **P1 meter** | Your smart meter's data port; the sensor HBC+ reads |
| **Node-RED tab** | One flow in Node-RED; HBC+ has 16 |
