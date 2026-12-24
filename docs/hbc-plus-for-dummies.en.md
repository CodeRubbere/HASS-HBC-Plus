# HBC+ for dummies

*HBC+ v2.0 — installing, setting up and using Home Battery Control Plus, in plain words.*

This is the short, friendly version. Every chapter ends with a link to the full [user guide](user-guide.en.md) for when you want the details.

> 🇳🇱 Nederlands: [HBC+ voor dummies](hbc-plus-voor-dummies.nl.md)

HBC+ builds on HBC (House Battery Control) by CodeBob — all credit for the foundation goes to him.

---

## 1. What HBC+ does

You have one or more home batteries (up to six: Marstek Venus E, or another brand Home Assistant can steer) and a smart meter. HBC+ decides, every few seconds, whether each battery charges, discharges or rests, so that:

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
| ☐ | **Batteries** in Home Assistant: Marstek Venus E (named `marstek_m1_…`, `marstek_m2_…`), or another brand you can steer from Home Assistant | The batteries HBC+ steers |
| ☐ | **A P1 smart meter** in Home Assistant with total power and power per phase (a HomeWizard P1 works as is) | HBC+ measures what your house does |
| ☐ | **Five items from the Marketplace** (see step 1 below) | For prices and the dashboard |
| ☐ | **About an hour** | Installing plus a first check |

Not sure about the phases or fuses in your house? Ask an electrician. HBC+ protects your fuses, but it needs the right numbers.

---

## 3. Install in six steps

### Step 1 — Marketplace

In Home Assistant open **Marketplace**, search and **Download** each of these:

1. **Cheapest Energy Hours** — finds the cheap and expensive hours
2. **card-mod** — dashboard styling
3. **apexcharts-card** — the price and history charts (version 2.3 or newer)
4. **fold-entity-row** — folds settings away
5. **browser_mod** — the info popups

Restart Home Assistant. Then go to *Settings* → *Devices & services* → *Add integration* → **Browser Mod**. Reload your browser (in the phone app: close and reopen it).

### Step 2 — Back up

- Node-RED: menu → *Export* → *All flows* → *Download*.
- Home Assistant: *Settings* → *System* → *Backups* → make a full backup.

This is your way back if anything goes wrong.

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

Does your meter use other names than `sensor.p1_meter_power` and `sensor.p1_meter_power_phase_1` … `_3`? Open `hbc_config.yaml`: it explains how to point HBC+ to your own sensors (option A or B).

Then: *Developer tools* → **Check configuration** → **Restart**. After the restart, go to *Settings* → *Automations & scenes* → *Scripts* and run **HBC+ phase guard: apply defaults** once.

### Step 4 — Node-RED

1. In Node-RED: menu → **Import** → choose `node-red/hbc-plus-all-flows.json` → *Import*.
2. Does Node-RED say the *HA System* server node already exists? Leave that one unticked, so your own connection stays.
3. Double-click the *HA System* server node and make sure **Expose to global context** is on.
4. Press **Deploy**.

You now have 16 tabs whose names start with *HBC+*.

### Step 5 — The dashboard

1. *Settings* → *Dashboards* → *Add dashboard* → *New dashboard from scratch*.
2. Name: **Home Battery Control Plus**. The URL must be exactly **`home-battery-control-plus`** (check it before you save; it cannot be changed later).
3. Open it → ⋮ → *Edit dashboard* → ⋮ → *Raw configuration editor* → paste the whole content of `dashboards/hbc_plus.yaml` (Dutch: `hbc_plus.nl.yaml`) → *Save*.
4. Back in *Settings* → *Dashboards*, switch on **Admin only** for this dashboard: whoever can open it can steer your batteries.

### Step 6 — Tell HBC+ about your house

Open the dashboard and go to the **Settings** view (cog icon). Work through the **Setup** checklist from top to bottom:

1. **Battery types** — for each battery slot, B1 to B6, choose what is there: *Marstek Venus E (Modbus)*, *Marstek Venus E (RS-485)*, one of some 40 batteries by name (through HomePower), *Generic* (another brand), *Measure only* (HBC+ counts it but never steers it) or *Not used*. Press **Apply**; it only works while the strategy is *Full stop*. HBC+ counts the batteries itself.
2. **Grid power sensor** — should say *Configured*. If not, go back to step 3 and check `hbc_config.yaml`.
3. **Solar power sensor** — optional: the sensor of your solar panels in W, so *Home power* is right.
4. **Node-RED** — should say *Configured and script deployed*.
5. … and the rest of the list.

Then:

- **Phase of each battery** — on the **Batteries** view, open *B1 settings* (B2, B3 …) under each battery and choose the phase it is connected to (L1, L2 or L3). Not sure? The self-test below measures it.
- **Fuses** — on the **Phase guard** view, under *Phase guard settings*, open *Limits*: *Grid fuse per phase* is your main fuse, *Battery circuit* the group your batteries are on. Amps × 230 = watts: 25 A → 5750 W, 16 A → 3680 W.
- **Notifications** — under *Notifications*, type your phone's notify action (for example `notify.mobile_app_my_phone`; the notify entity `notify.my_phone` works too) and press **Test**. You should get a message.
- **Self-test** — on the **Batteries** view, open *Calibration & phase test* and press **Measure phases**. HBC+ first checks everything, then each battery charges briefly at 800 W, one at a time, to measure the phases. You want green twice: *All batteries on the expected phase* here, and *All … checks passed* under *Setup check* on the **Settings** view.

### Go!

On the **Overview**, under *Controller*, press **HBC+**. Under *Control mode* choose **Manual** and then **Self-consumption**. HBC+ is now steering.

Leave the phase guard on **Monitor** for a few days (it only watches and tells you what it would do). When everything looks right, switch it to **Enforce** on the Phase guard view.

Full details: [New installation](user-guide.en.md#new-installation).

---

## 4. Coming from HBC?

Already using HBC by CodeBob? You do not start over: your settings carry over. In short:

1. **Back up**, write down your PID values, and set *Master Battery Mode* to *Marstek control* so the batteries run on their own while you switch.
2. In `packages/`: **delete** `house_battery_control.yaml`, **rename** your own `house_battery_control_config.yaml` to `hbc_config.yaml`, and add the three per-phase sensors to it (copy them from option A in the `hbc_config.yaml` of the zip). Do *not* copy the zip's `hbc_config.yaml` over yours.
3. Copy the folder `hbc_plus/` into `packages/` and `www/hbc-plus/` into `www/`, as in step 3 above.
4. In Node-RED, **delete every HBC tab**, then import the HBC+ flows as in step 4. Never run HBC and HBC+ together.
5. Make the new dashboard as in step 5 (HBC's old dashboard has another address and cannot be reused).
6. Do step 6, then press **HBC+**.

```text
Before                                  After
packages/                               packages/
├── house_battery_control.yaml  ✗      ├── hbc_config.yaml   (your old config, renamed)
└── house_battery_control_config.yaml   └── hbc_plus/         (new)
                                        www/hbc-plus/         (new)
```

Full details: [Migrating from HBC](user-guide.en.md#migrating-from-hbc).

---

## 5. Using HBC+ every day

### Two questions: who decides, and how?

**Controller — who decides?**

| Button | Means |
| --- | --- |
| **HBC+** | HBC+ steers the batteries |
| **Battery** | The batteries steer themselves (their own firmware; for a Marstek, as set in the Marstek app) |
| **Manual** | The battery's own firmware in its manual mode |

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

**The grey lines with ⓘ** open a short explanation with an example. **Rows with ⌄** fold out settings you rarely change. Anything you fold open folds back by itself after 5 minutes.

**Dashboard mode** (on after every restart) keeps the Overview calm: only what you need to see. The badges sit in two rows: what HBC+ does on top, switches below. Press *Configure* to see all settings and *Dashboard* to go back; the *Batteries*, *Prices* and *Strategies* badges show an extra column (amber while open). *Info & guides* opens the links to the guides.

**Blue frame = what runs now.** The card with a blue frame is what HBC+ does right now: the active period (*Schedule*), the price class of this quarter (*Price*) and the strategy in the *Strategies* column. In Dashboard mode that column shows only the strategy that runs.

### The views

| View | What you find there |
| --- | --- |
| **Overview** | Who decides, the control mode and its settings, prices, alerts, what happens now |
| **Batteries** | Each battery (charge level, power, phase), with *Calibration & phase test* one tap away |
| **PID Control** (under *Settings*, *Advanced*) | How smoothly Self-consumption steers (leave it on preset *Safe*) |
| **Phase guard** | Each phase against its fuse, and the grid limits for a capacity tariff |
| **Savings** | What the batteries saved you: today, this month, this year; at the bottom *History & replay* |
| **Settings** | Setup, versions, notifications, EV stop trigger, phase guard and price guard |
| **Logging** (under *Settings*, *Advanced*) | For troubleshooting: what HBC+ decided and why |

---

## 6. Good to know

- **Prices.** By default HBC+ gets your real buy and sell prices per quarter from **Grid Clock**, free, without an account. Choose your country zone and your supplier on the Overview under *Tariff data source*.
- **Battery calibration.** A battery that has not been full for 14 days is charged to 100 % once, in the cheapest night hours, so its charge reading stays honest. Automatic; you get a notification.
- **Negative prices.** The *price guard* can store your solar instead of paying to export it. Off by default; turn it on under *Price guard settings*.
- **Electric car.** Set the *EV stop trigger* on the Settings view, so the batteries do not empty themselves into your car.
- **Capacity tariff (Belgium).** On the *Phase guard* view you can cap what you take from the grid, and let the cap *follow the month peak* once that peak is already on your bill.
- **Savings.** The *Savings* view compares your energy bill with and without the batteries. Fixed costs are left out, because they are the same either way.
- **Zendure, Anker Solix, Sessy, Hoymiles.** Choose the battery by name in the list (HomePower, no package needed). Or use its ready package in `examples/batteries/`: copy it, fill in the address as its first lines explain, and choose type *Generic*. Not yet tested on real batteries, so try it first as the README there describes.
- **Other brands.** Any other battery can join as *Generic*: you give HBC+ five sensors (power, charge level, capacity, max charge and max discharge power) and one script that sets the battery. `hbc_config.yaml` has a ready example (option D). A battery HBC+ may not steer can join as *Measure only*. See [What's new in HBC+ v2.0](user-guide.en.md#whats-new-in-hbc-v20).

---

## 7. Something wrong?

| You see | Do this |
| --- | --- |
| *HBC+ is not steering the batteries* | Check that Node-RED runs and that your P1 meter still sends values. The batteries went back to their own firmware to be safe |
| *HBC+ logged a problem* | Tap it: it says what went wrong and, for known problems, how to fix it |
| *No energy prices* | Check *Tariff data source* on the Overview; with Grid Clock the box says why |
| Tapping a grey ⓘ line does nothing | browser_mod is missing: install it, restart, add the *Browser Mod* integration, reload the browser |
| A box says *… to check* under *Software versions* | One part of HBC+ is of another version: copy all files of the same release again |
| No test notification arrives | Check the name in *Notify targets*: it must be exactly your notify action or notify entity |

Still stuck? Open **Logging** (under *Settings*, *Advanced*) and press *Live* to see what HBC+ decides, or look in [Troubleshooting](user-guide.en.md#troubleshooting). Questions or bugs: [open an issue](https://github.com/CodeRubbere/HASS-HBC-Plus/issues).

---

## 8. Updating to a new version

1. Back up (step 2).
2. Replace the folder `packages/hbc_plus/` as a whole with the new one. **Keep your `hbc_config.yaml`.** Check the configuration and restart.
3. In Node-RED, delete every tab whose name starts with *HBC+*, then import `hbc-plus-all-flows.json` again and deploy.
4. Paste the new `dashboards/hbc_plus.yaml` in the raw configuration editor.

Your settings stay. The release notes say what is new and whether anything extra is needed. When a new version is out, the Overview tells you. A blue line under *Status & control* also tells you when a Marketplace item, the Mosquitto broker or Node-RED app, or Batterijplan or HELIOS has a newer version; update those under *Settings → Updates* or in the Marketplace.

**Coming from v1.3?** v2.0 is a big step: helpers got new names and the batteries are now called B1–B6 (were M1–M6). Put HBC+ on *Full stop* first. After the restart HBC+ shows a *migration dry run* as a notification: check it, then run *HBC+ v2.0 migration* with *apply* on, and only then replace the flows and the dashboard. Step by step: [Updating from v1.3](user-guide.en.md#updating-from-v13).

Full details: [Updating HBC+](user-guide.en.md#updating-hbc).

---

## 9. Words you will meet

| Word | Means |
| --- | --- |
| **Phase (L1, L2, L3)** | Most houses have three "lines" of power, each with its own fuse |
| **Phase guard** | The part of HBC+ that keeps each phase under its fuse |
| **B1 … B6** | The six battery slots. Each has a *battery type*: Marstek, a battery by name (HomePower), Generic, Measure only or Not used |
| **Firmware control** | The battery steers itself (was called *Marstek control*); *Full control* means HBC+ steers |
| **Monitor / Enforce** | The phase guard only watches / really acts |
| **Strategy** | What the batteries do: Self-consumption, Charge, Sell, … |
| **Cheap / expensive quarter** | A 15-minute block that HBC+ marked as cheap or expensive |
| **Minimum spread** | How much cheaper the cheap price must be than the expensive one before buying and selling back pays |
| **SoC** | State of charge: how full a battery is, in %. For its settings HBC+ means the *usable* part: 0 % when the battery reaches the reserve it keeps (its discharge cutoff, for example 11 %), 100 % at its charge limit. Below the cutoff it shows a negative %. This is what *Charge until SoC* and *Sell until SoC* mean. The battery cards on the Overview show the battery's own SoC; tap the *Battery SoC* badge next to *Battery values* to see the usable SoC |
| **PID** | The math that steers smoothly to 0 W; leave it on *Safe* |
| **P1 meter** | Your smart meter's data port; the sensor HBC+ reads |
| **Node-RED tab** | One flow in Node-RED; HBC+ has 16 |
