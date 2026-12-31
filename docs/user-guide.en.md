# HBC+ v2.0 — User guide

*6 December 2026* · 🇳🇱 [Nederlandse versie](gebruikershandleiding.nl.md)

## What HBC+ is

HBC+ (Home Battery Control Plus) v2.0 controls up to six home batteries from Home Assistant and Node-RED, and lets two batteries share one phase without overloading that phase's main fuse. With the phase guard in *Off* or *Monitor* the batteries are controlled without phase rules; only *Enforce* applies them.

Besides the phase guard, HBC+ brings improvements in three areas:

- **Safety and security** — per-phase main-fuse protection, a strict one-battery-per-phase rule when the phase guard fails on *Enforce*, an HA automation that switches to *Full stop* when the batteries keep a phase overloaded (on *Enforce*; on *Monitor* it only notifies), an HA alarm that works without Node-RED, and a heartbeat that hands the batteries back to their firmware when the control loop stops or no longer works, and warnings and errors that always reach the Node-RED log and `sensor.hbc_health`.
- **Performance** — one fast read node instead of ~43 separate reads, the PID step and the Timed period choice merged with settings caches, and fewer Modbus writes per tick.
- **Stability** — bug fixes (among others: total helpers reset to 0 after a restart, a price cache that kept old prices after a source change, the debug board), battery values that never turn into NaN (one unavailable battery no longer stops the others), and one consistent HA server node in every flow file.

It also adds two features:

- **Charge Deadline strategy** — charges to a target (full, SoC or energy reserve) before a deadline, in the cheapest quarter-hours, with optional PV reserve and a follow-up strategy once the deadline has passed. See [Charge Deadline](#charge-deadline).
- **Grid Clock prices** — the tariff source *Grid Clock* reads all-in buy and sell prices per quarter for your own supplier from the public [Grid Clock](https://gridclock.eu) feed: no account, token or registration. Prices refresh automatically after a change of zone or supplier. See [Grid Clock feed](#grid-clock-feed).

All changes are described in full in the section [Improvements in HBC+](#improvements-in-hbc) below; [What's new in HBC+ v1.1](#whats-new-in-hbc-v11) lists what changed since v1.0.

What the phase guard adds:

- **A phase map.** Every battery (B1–B6) is assigned to L1, L2, L3 or *Own circuit*.
- **One active battery per phase** (default). The partner on that phase waits at 1 W idle and then stops, the same way HBC+ parks batteries it does not need.
- **Two limits per phase.** The active battery only gets the room left under both the main (grid) fuse, after the house load on that phase, and the battery circuit the batteries of that phase share (default 16 A ≈ 3680 W each), recomputed every tick from the P1 meter.
- **Correct planner ceiling.** The max power HBC+ reports to Charge Deadline is the sum per phase, not the sum of all batteries, so it books enough charge hours.
- **A Phase guard view** on the dashboard and an independent overload alarm in Home Assistant that works even when Node-RED is down.
- **An optional *Shared headroom* mode** in which both batteries on a phase may run at once, as long as together they stay under the fuse.

Net effect with two batteries per phase (6 × Marstek Venus E, 5.12 kWh each): usable capacity doubles to about 30.7 kWh, peak power stays 7.5 kW (3 × 2500 W).

Why the phase guard works the way it does is explained in [Design background and decisions](#design-background-and-decisions).

### Credits

HBC+ is a standalone version with its own development. It started from House Battery Control (HBC) v4.15.1 by **CodeBob** ([gitcodebob](https://github.com/gitcodebob/marstek-venus-rs485-node-red)), the founding father of HBC: the original control loop, strategies, dashboard and helpers are his work, and all credit for that foundation goes to him. HBC+ has no further link with HBC.

Price and Charge Deadline use the [Cheapest Energy Hours](https://github.com/TheFes/cheapest-energy-hours) macro by **TheFes**.

## Architecture

HBC+ has three parts: Home Assistant packages that hold the settings and an independent alarm, the Node-RED control loop that does the limiting, and a dashboard that shows what happens per phase.

```mermaid
flowchart LR
  subgraph HA["Home Assistant"]
    M["Grid meter and batteries<br/>P1 per phase · B1–B6"]
    P["hbc_battery.yaml<br/>settings · phase map"]:::new
    T["Template sensors, alarm<br/>fuse room per phase · overload 10 s"]:::new
    Q["MQTT status sensors<br/>active battery and reason per phase"]:::new
    D["Phase guard view<br/>HBC+ dashboard"]:::new
    Q --> D
  end
  subgraph NR["Node-RED"]
    R["Read HA states (fast)"] --> B["Batteries (totals)"] --> PL["HBC+ phase planner"]:::new --> S["Strategy selection"] --> G["HBC+ phase guard"]:::new --> W["Set Batteries (Modbus)"]
    S --> ST["Strategy tabs<br/>Self-consumption · Charge · Sell · Schedule · Price"]
    PM["Phase monitor<br/>read-only · 5 s"]:::new
  end
  M -- reads --> R
  W -- writes --> M
  PM -- "MQTT hbc/phase/*" --> Q
  classDef new stroke-width:3px
```

*Thick border = phase guard.* The planner and guard run inside *HBC+ Home Battery Start*, so the limiting never depends on another tab. The Phase monitor tab only reports; the template sensors and the overload alarm run in Home Assistant and keep working when Node-RED is down.

## Functionality

### The control loop

On every update of `sensor.p1_meter_power` (rate limited), *HBC+ Home Battery Start* runs one tick:

1. **Read HA states (fast)** reads every battery slot in use (B1…B6, skipping *Not used*, from the neutral model `sensor.hbc_bN_*`) and settings in one node from the Home Assistant states in global context. If those are missing it falls back to the original chain of current-state nodes.
2. **Batteries (totals)** computes total battery power, max charge/discharge power and usable energy, and writes them to the `input_number.house_battery_total_*` helpers. A briefly unavailable value is held for up to 5 min; the strategies get the held value too. A battery that has no usable SoC or power limit for longer is not driven (R7).
3. **Update battery order** rotates battery priority.
4. **HBC+ phase planner** (new) works out per phase who may run and how much room there is.
5. **Strategy selection** calls the strategy tab named in `input_select.house_battery_strategy`. It returns `msg.solutions`: one `{id, mode, power}` per battery.
6. **HBC+ phase guard** (new) checks the solutions one last time.
7. **Write limiter → Set Batteries** writes power, then mode, per battery, only when a value changed (awaited writes, 60 s keep-alive on mode). Each solution is checked first: the mode must be stop, charge or discharge and the power a number within 0 … max, otherwise *stop*; a battery whose RS485 is off gets no writes (R6, R7).
8. **HBC+ heartbeat** publishes the time to MQTT `hbc/heartbeat`, at most once a minute and only after a good cycle: the strategy returned without an error, and at least one battery was written without an error. If it stops, Home Assistant hands the batteries back to their firmware (see F4, R5 and R6).

Next to the loop, *HBC+ health* publishes the warnings and errors of the last 10 minutes to `hbc/health` → `sensor.hbc_health` (R8).

### Guard modes

`input_select.house_battery_phase_guard_mode` decides whether the phase rules do anything.

| Mode | What HBC+ does | Use it for |
| --- | --- | --- |
| Off | Planner and guard pass every message untouched: no phase rules, and no *Full stop* or notification on a phase overload. | One battery per phase, or to rule HBC+ out while debugging |
| Monitor (default) | Computes and publishes what it *would* do; node status shows `would: …`. Changes nothing: a phase overload only gives a notification, no *Full stop*. | Commissioning; checking the plumbing before batteries share a phase |
| Enforce | Applies the phase rules in the planner, the strategies, the guard and the master switch. A phase that the batteries keep overloaded switches to *Full stop* (R10). | Normal operation with two batteries on a phase |

Every changed node was tested against the original with the same inputs: Off and Monitor give identical output.

### Phase rules (Enforce)

1. **Phase map.** Each battery has a phase from `input_select.hbc_bN_phase`: L1, L2, L3 or *Own circuit* (never shared, no phase rule).
2. **One active battery per shared phase.** The others get the 1 W idle setpoint (relay engaged) and, after the normal idle time, stop. This is the same soft-stop path HBC+ uses for batteries it does not need.
3. **Room per phase.** House net on a phase = P1 phase power minus battery power on that phase (import positive). Charge room = min(grid fuse − margin − house net, battery circuit − margin); discharge room = min(grid fuse − margin + house net, battery circuit − margin). The grid fuse carries house and batteries together; the battery circuit carries only the batteries. Both rooms are also capped at the battery's own max and recomputed every tick.
4. **Selection.** Candidates are batteries on that phase with RS485 `enable`, fresh values, and SoC above min (discharge) or below max (charge).
   - *SoC balance* (default): discharge from the fullest, charge into the emptiest. The current battery is kept until the SoC gap reaches the swap delta (5 %) **and** it has run for the minimum dwell (15 min). A change of direction may re-pick at once.
   - *Fixed order*: lowest M-number first, the partner only as backup.
   - *Rotate daily*: the primary swaps at midnight.
5. **Break-before-make handover.** The old battery goes to idle first; the new one is released only once the old one measures below 100 W. If the old battery's read-back is missing or stale, the partner stays blocked: a Marstek that lost Modbus may still be running its last command.
6. **Last-line guard.** Just before the writes, the guard corrects any phase with more than one active battery or a setpoint above the fuse room, and logs it. This also covers future strategies that ignore the rules.

Example: with grid fuse and battery circuit both at 3680 W and 1800 W of house load on L1, the active L1 battery may charge at 3680 − 200 − 1800 = 1680 W; with 3000 W of PV export on L1 it may discharge only 480 W. With a 7360 W grid fuse the same 1800 W leaves 5360 W under the grid fuse, so the battery circuit decides: 3680 − 200 = 3480 W.

### Shared headroom (option)

With `input_select.house_battery_phase_sharing` = *Shared headroom*, both batteries on a phase may run at once, as long as together they stay inside the fuse room. Rules 1, 3 and 6 stay; rules 2 and 5 are replaced by:

- **Fill order** follows the selection rule: the first battery gets min(its max, room), the partner gets what is left, up to its own max.
- **Minimum share:** the partner starts only when at least 300 W is left and stops again below 100 W.
- **Unknown counts as busy:** a battery with a stale read-back is counted at its last setpoint.

Typical gain: 2500 + 1000 W charging on a phase with no house load. The fallback when HBC+ is down still hands only one battery per phase to firmware.

### What changes per strategy

| Tab | HBC+ change (Enforce only) |
| --- | --- |
| Home Battery Start | New *phase planner* and *phase guard*; *Batteries (totals)* counts max power per phase |
| Self-consumption | *Load distribution* soft-stops standby batteries and caps each phase at its fuse room; anti-windup uses the capped capacity |
| Charge, Sell | *Max power solution* runs only the active battery per phase, at min(its max, fuse room); the partner idles at 1 W |
| Master Switch | On hand-back to firmware only the lowest M-number on a shared phase gets RS485 *disable*; the partner stays RS485 *enable* + forcible *stop* |
| Charge Deadline | Logic unchanged; it plans with the per-phase max power from *Batteries (totals)* |
| Partials, Schedule, Price (price fetch: see below), Full stop, PID presets, Oscillation Guard, Strategy arbiter | No change; whatever they run goes through Self-consumption or Max power, which apply the rules |
| Phase monitor | **New**, read-only: publishes `hbc/phase/*` for the dashboard every 5 s (republished on change, at most every 30 s otherwise) |

### Shared price fetch

The *API call to Data Source* section of *HBC+ Strategy Price* is a link-call subroutine, so any flow can fetch the current price list without its own copy of the data-source logic. Inside the Price tab, *Cache check* calls it on a cache miss; the prices come back and go on to *Determine strategy*, as on a cache hit.

To use it from another flow, add a **link call** node, pick *Dynamic Fetch from Data Source*, and set a timeout of at least 30 s. The first node of the section, *Prepare request*, fills in what the caller leaves out.

| msg property | In / out | Meaning |
| --- | --- | --- |
| `dynamic.data_source` | in, optional | Price source; default = `input_select.house_battery_strategy_dynamic_data_source` |
| `dynamic_use_cache` | in, optional | `true` = return the Price tab's cached prices if still valid (same rule as *Cache check*: after 13:00 they must cover tomorrow), else fetch |
| `dynamic` | out | `{data_source, data_all: {list, list_marked, average, min, max, start, …}, no_data?}` |
| `dynamic_from_cache` | out | `true` when the cache answered |
| `dynamic.stale` | out | `true` when the source failed and the last valid prices of that source came back |
| `target` | in, optional | Only for a link call with a dynamic target: `"Dynamic Fetch from Data Source"` |

- Source *None*, or a source Node-RED cannot read, returns at once with `dynamic.no_data = true` and an empty list, so the caller never waits for the timeout.
- A successful fetch from any caller also refreshes the Price tab's cache.
- The rest of the caller's message comes back unchanged (`msg.template` is used and removed).
- A fetch that delivers no prices returns the last valid list of the same source with `dynamic.stale = true` while it still covers the current interval, otherwise `dynamic.no_data = true` (see R3).
- An error inside the section (for example the template render while HA is disconnected, or a macro error) is caught by *Catch fetch errors* and handled as a fetch without prices, so the caller gets its reply at once instead of a timeout. The *Fetch error* node logs the error as a warning and shows it in its status.

#### Using it from your own flow

The repo has a ready example: `node-red/examples/price-fetch-example.json`. Import it (*Import → select a file to import → Import*), deploy, and click the button of *Every 15 min*; the debug sidebar shows the current price.

To build it yourself:

1. **Trigger.** An inject node, for example every 15 minutes.
2. **Request.** A function or change node. Start with a fresh `msg.dynamic` (`msg.dynamic = {}`): the section reads an existing `msg.dynamic` as the request and replaces it with the reply. Add `msg.dynamic.data_source` only for another source than the Price tab's, and `msg.dynamic_use_cache = true` to reuse the Price tab's prices instead of fetching again.
3. **Link call** with a timeout of 30 s, in one of two ways:
   - *Static:* pick *Dynamic Fetch from Data Source* in the node's list. After a re-import of the Price tab with new node ids, pick it again.
   - *Dynamic:* set the link type to *Dynamic target* and put `msg.target = "Dynamic Fetch from Data Source"` in the request. This keeps working after a re-import. Do not use it on a message HBC+ also uses for control (inside a strategy tab), because there `msg.target` names the strategy.
4. **Read the reply** in the next node. Check `msg.dynamic.no_data` first: then the list is empty. With `msg.dynamic.stale` the list is the last valid one of that source, kept while the source fails.

Fields of `msg.dynamic.data_all`:

| Field | Meaning |
| --- | --- |
| `list` | One price per interval in ct/kWh, from `start` onward |
| `sell`, `market` | Per interval, in the same order: the sell price (equal to `list` without separate sell prices) and the bare market price (v1.3; Grid Clock only, `null` otherwise) |
| `start` | Start time of the first interval |
| `hours` | Number of hours the list covers |
| `datapoints` | Number of intervals in `list` |
| `average`, `weighted_average`, `min`, `max` | In ct/kWh, rounded down to whole cents |

An interval lasts `hours × 60 / datapoints` minutes (15 for quarter-hour prices). The price now is:

```js
const a = msg.dynamic.data_all;
const slotMs = (a.hours / a.datapoints) * 3600000;
const priceNow = a.list[Math.floor((Date.now() - new Date(a.start).getTime()) / slotMs)]; // ct/kWh
```

### Effect on planners

Because *Batteries (totals)* writes the effective max into the existing helpers, Charge Deadline and the PID anti-windup need no code change.

| Value | 3 batteries (today) | 6 batteries, no phase rule | 6 batteries, Enforce |
| --- | --- | --- | --- |
| `house_battery_total_max_charge_power` | 7500 W | 15000 W | 7500 W |
| Usable energy | ~15.4 kWh | ~30.7 kWh | ~30.7 kWh |
| Hours to charge 0→100 % at max | ~2 h | ~2 h (but trips a fuse) | ~4 h |

The planner value follows the fuse room. On *Enforce*, *Batteries (totals)* subtracts the average house load per phase (exponential average over about 15 minutes) from the fuse room, rounds the result to 100 W and only changes the value when it moves by 250 W or more. A heat pump that runs for half an hour lowers the planner value; a kettle for a few seconds does not. Example: with 2 kW of house load on L1 for an hour, the charge ceiling settles at about 6200 W instead of 7500 W, so Charge Deadline books extra cheap quarters. When the load stops, the value returns within about 15 minutes.

### Safety built in

- **Fail-safe on Enforce.** Planner, guard and totals run in try/catch. On *Off* and *Monitor* an error passes the message on unchanged. On *Enforce*, *Set Batteries* then applies the strict rule: per shared phase only the lowest M-number runs, at most battery circuit − margin (R9).
- **No cross-tab dependency** in the control loop: planner and guard live inside *Home Battery Start*. Disabling the Phase monitor tab changes nothing.
- **Independent alarms.** `binary_sensor.hbc_phase_limit_exceeded` turns on when grid power on any phase exceeds the grid fuse for 10 s; `binary_sensor.hbc_phase_circuit_limit_exceeded` when the batteries on any phase draw more than the battery circuit for 10 s. Both are pure Home Assistant and work when Node-RED is down. When the batteries are part of the cause, HA switches to *Full stop* (R10).
- **A heartbeat that means *working*.** The heartbeat only follows a good control cycle (R6). When it goes stale, Home Assistant stops every battery it hands back to its firmware, and the Master Switch flow waits for a fresh heartbeat before it turns RS485 on again (R5).
- **No P1 data, no power.** Without P1 data for 30 s, or with a value that has not changed for 2 minutes, *P1 watchdog* on the Start tab stops every battery until P1 is back. After 5 minutes the heartbeat fallback follows.
- **No NaN towards the batteries.** One unavailable battery value no longer spreads to the other batteries, and *Set Batteries* checks every setpoint before it is written (R7).
- **Errors are visible.** Warnings and errors always reach the Node-RED log and `sensor.hbc_health`, also with *Insights mode* off; HA notifies you when errors keep coming (R8).
- **Changes are announced.** Every change of a phase guard safety setting gives a notification naming who made it (S2). How to keep the Node-RED editor, MQTT and the dashboard closed to others: see *Securing your setup*.

## Strategies and settings

This section explains what each strategy does and which settings steer it. The dashboard's ⓘ links point here.

### Master mode

`input_select.hbc_master_mode` decides who controls the batteries. HBC+ only steers the batteries in **Full control**. On the dashboard this is the *Controller* row on the Overview: **HBC+** sets *Full control*, **Battery** *Firmware control* and **Manual** *Manual control*; the last two ask for confirmation. The *Controller* badge on every view shows who steers the batteries (`sensor.hbc_controller_shown`): *HBC+*, *Battery* (the battery's own firmware, Firmware control) or *Manual* (the battery's own firmware, Manual control). With control mode *External* it stays *HBC+*, because HBC+ still steers the batteries; the *Control mode* badge then names the external controller, *Helios* or *Batterijplan* (see [Steered by Batterijplan](#steered-by-batterijplan)). When that controller cannot steer (not installed, Batterijplan *Live* off, or no HELIOS plan), the batteries stop (*Full stop*) and the dashboard says why under *External* (*Batterijplan is not installed* or *Batterijplan is not steering* with a red border on the button, *No active HELIOS flow in Node-RED*, or *HELIOS has no plan · batteries stop*).

| Master mode | RS485 control | Who controls |
| --- | --- | --- |
| Full control | enable | HBC+ (forcible charge / discharge) |
| Firmware control | disable | The Marstek firmware, in the work mode you chose in the Marstek app |
| Manual control | disable | The Marstek firmware, manual mode |

### Choosing a strategy

Pick the strategy in `input_select.house_battery_strategy`. The *Strategy arbiter* is the only writer of that helper: the Battery Oscillation Guard, and flows of your own (for example a PV limiter), can hold another strategy for a while and give your choice back afterwards (see *Installation*, Step 3).

**On the dashboard** you choose in two steps (`packages/hbc_plus/hbc_dashboard.yaml`). **Control mode** (`input_select.hbc_control_mode`) says who decides: *Manual* (you pick a mode), *Schedule* (= Timed), *Price* (= strategy `Dynamic`) or *External* (an outside controller decides). With *External* you pick the controller below it (`input_select.hbc_external_controller`): **HELIOS** (= Helios) or **Batterijplan** (= strategy `Dynamic`, with Batterijplan's *Live* switched on by HBC+; see [Steered by Batterijplan](#steered-by-batterijplan)). With *Manual*, the mode tiles say what the batteries do (`input_select.hbc_manual_mode`): *Self-consumption*, *Solar only* (Charge PV), *Zero import*, *Standby* (Standby / peak shave), *Charge*, *Charge deadline* (Charge Deadline), *Sell* or *Stop* (Full stop). The dashboard writes the matching strategy to `input_select.house_battery_strategy` as your own choice, and follows it when the strategy is changed elsewhere (the app, an automation, an older dashboard). A hold (calibration, self-test, Oscillation Guard, your own scripts), the EV stop trigger, the price guard or a phase overload does not change control mode or mode: the Overview shows it as an *Override* until it ends. The **Strategy** badge shows what runs now in the same friendly words (`sensor.hbc_control_state`; with Schedule or Price the strategy of the current period).

| Strategy | What it does |
| --- | --- |
| Self-consumption | Keeps grid power at 0 W by charging from PV surplus and discharging into the house load (PID control) |
| Charge PV | Self-consumption without discharging: charges from PV surplus only |
| Zero import | Self-consumption without charging: discharges to keep grid import at 0 W |
| Standby / peak shave | Batteries idle (no relay clicks); with peak shaving on they still act above the grid limits |
| Charge | Charges from the grid until a goal, then hands over |
| Sell | Discharges to the grid until a goal, then hands over |
| Charge Deadline | Charges to a target before a deadline, in the cheapest quarter-hours |
| Timed | A different strategy per time period (A to E) |
| Price (`Dynamic`) | A different strategy for cheap, expensive and normal price periods |
| Full stop | Every battery on stop, 0 W; the relay opens, so no standby draw |
| Self-test | Only for the setup self-test (see [Setup self-test](#setup-self-test)); the dashboard does not offer it. Chosen by hand it stops every battery, like *Full stop* |
| Helios | Runs the plan of the HELIOS Optimizer: the HBC+ tab *HBC+ Strategy Helios* (part of HBC+ since v1.3) reads the sub-strategy and power HELIOS writes (`input_select.helios_optimizer_hbc_sub_strategy`, `input_number.helios_optimizer_hbc_net_power`) and runs that HBC+ strategy; *Charge* and *Sell* run at the power HELIOS planned (power setpoint). Without a usable HELIOS plan (`binary_sensor.hbc_helios_plan_ok` off: HELIOS Optimizer not installed, no or an unknown sub-strategy, or nothing written for more than 45 minutes) it runs *Full stop*, and the *Controller* badge says *HBC+*. On the dashboard it is control mode *External* with *HELIOS* chosen: the HELIOS plan (the HBC+ sub-strategy per quarter, from `input_number.helios_optimizer_energy_plan`) then has its own chart under *External*, below *Price marks HELIOS uses*; in Dashboard mode, while that controller is on, the chart under *Pricing* shows its plan too; otherwise it shows HBC+'s own marks. The *HELIOS* button shows the HELIOS Optimizer version |

**EV stop trigger.** Put the entity id of an "EV is charging" sensor or boolean in `input_text.house_battery_strategy_ev_sensor_entity_id`. While it is `on` or says that the car charges (`charging`, `true`, `1` and the like, upper or lower case, since v1.3.2), HBC+ runs the strategy in `input_select.house_battery_strategy_ev_stop_trigger_strategy` (*Full stop* or *Standby / peak shave*), so the batteries do not discharge into the car. When the sensor has no value for a moment, an active trigger stays on for 5 minutes. A state HBC+ does not know counts as not charging: the EV box on the Settings view and the setup check then warn (attribute `source_status` of `sensor.ev_is_charging`).

### Self-consumption and PID tuning

Self-consumption is the PID controller of HBC+, and most other strategies use it to do the actual work. Each tick it takes the error between grid power and the target (0 W by default), ignores errors under 15 W, and computes a battery power from three terms:

- **P (Kp)** reacts to the error now;
- **I (Ki)** removes the error that remains over time;
- **D (Kd)** damps fast changes.

*Load distribution* then spreads that power over the batteries in priority order, each up to its own maximum. Near full, charging is limited to 1500 W from 95 % and 1000 W from 99 %.

The easiest way to tune is a preset in `input_select.house_battery_control_pid_presets`:

| Preset | Kp | Ki | Kd | Input smoothing | Output smoothing | When |
| --- | --- | --- | --- | --- | --- | --- |
| Very safe | 0.1 | 0.1 | 0 | 0 % | 10 % | A system that oscillates with every other preset |
| Safe | 0.3 | 0.3 | 0.1 | 20 % | 0 % | Good starting point for most |
| Regular | 0.3 | 0.4 | 0.8 | 50 % | 10 % | Faster response; needs a stable meter |
| Custom | — | — | — | — | — | Your own values in the PID helpers |

Start with *Safe*. Grid power that swings back and forth around 0 W means the control is too sharp: go one preset down, or lower Kp and Ki. A slow return to 0 W after a load step means it is too gentle: go one preset up. Change one thing at a time and watch for a few minutes. The *Battery Oscillation Guard* stops the batteries if they start to oscillate.

Other settings (smoothing on the sub-view PID Control, hysteresis on the Batteries view):

- **Hysteresis** (`input_number.house_battery_control_hysteresis_in_w`, 0–200 W): the PID output must pass this before the batteries switch between charging and discharging.
- **Error and output smoothing** (`…_error_signal_dampening`, `…_pid_output_dampening`, 0–90 %): moving averages on the input and output; more smoothing is calmer but slower.

### Charge and Sell

**Charge** charges from the grid until the goal in `input_select.house_battery_strategy_charge_goal` is reached:

| Goal | Reached when |
| --- | --- |
| batteries are full | Every battery is at its maximum SoC |
| state of charge | The usable SoC reaches `input_number.house_battery_strategy_charge_target_soc` |
| energy reserve | Usable energy reaches `input_number.house_battery_strategy_charge_target_energy` |
| solar forecast | Usable energy reaches the maximum minus today's expected PV surplus (the forecast minus `input_number.house_battery_solar_reserved_for_house`) |

**Sell** discharges to the grid until `input_select.house_battery_strategy_sell_goal` is reached: *batteries are empty*, *state of charge* (`…_sell_target_soc`) or *energy reserve* (`…_sell_target_energy`).

**SoC is usable SoC (v1.3).** Every SoC field of Charge, Sell and Charge Deadline uses the usable scale: 0 % at the discharging cutoff of each battery (the reserve it keeps), 100 % at its charging cutoff. It is usable energy divided by the maximum usable energy (`sensor.hbc_battery_fleet_usable_soc`), the same percentage as on the battery cards and in *Battery remaining energy*. *Sell until SoC* 0 % therefore empties the batteries down to their cutoffs; *Charge until SoC* 100 % fills them up to the charging cutoff. Coming from v1.2, where these fields were the batteries' own SoC: check your values (with a 11 % cutoff, an old 50 % is about 44 % usable).

When the goal is reached, the strategy in *Then use* runs (`…_charge_goal_reached` / `…_sell_goal_reached`, default *Charge PV*). On the Overview these settings are in the fourth column (badge *Strategies*): they show with control mode *Schedule* or *Price*, or with *Manual* and that mode chosen. The same goes for Charge Deadline.

**Power.** Without a grid limit, every battery charges or discharges at its maximum. With import (Charge) or export (Sell) peak shaving on, HBC+ regulates to that grid limit instead (see [Advanced settings](#advanced-settings); the limits are on the Phase guard view). On *Enforce* only the active battery per shared phase runs, within the phase's fuse room.

**Power setpoint (v1.3).** A flow that calls *Charge* or *Sell* itself can ask for a total power instead of the maximum, for example a HELIOS flow that runs the power Helios planned. It sets `msg.power_setpoint = { for: "Sell", w: 800, by: "Helios" }` (`for` is *Charge* or *Sell*, `w` the total in W, `by` only shows in the log). *Max power solution* then gives every running battery the same share of its own maximum, so the total is `w`, never more than the maximum and at least 1 W per battery; the phase rules apply as above. With peak shaving on, the grid limit still counts: for *Sell*, export (setpoint minus house load) stays within the export limit; for *Charge*, import (house load plus setpoint) stays within the import limit. The setpoint only applies to the strategy named in `for`, so the strategy after the goal is reached never inherits it. *Charge* ignores it while the price guard is *On* and the import price is below zero, and charges at max. Without `msg.power_setpoint` nothing changes. Choosing *Charge* or *Sell* on the dashboard never sets one.

**Solar forecast.** For the *solar forecast* goal, put the entity ids of your forecast sensors (kWh today and kWh tomorrow, for example from Forecast.Solar or Solcast) in `input_text.house_battery_strategy_solar_forecast_entity_id` and `…_solar_forecast_tomorrow_entity_id`. Set `input_number.house_battery_solar_reserved_for_house` to what the house uses from PV on a typical day.

### Charge Deadline

Charges to a target before a deadline (`input_datetime.house_battery_deadline_start` / `_end`). The goal is in `input_select.house_battery_deadline_goal`: *batteries are full*, *state of charge* (usable SoC, see [Charge and Sell](#charge-and-sell)) or *energy reserve*. When Price runs Charge Deadline in its cheap periods, the window is the cheap hours: from the first cheap block of the day to the end of the last. A cheap block that runs past midnight stays one block (23:00–03:00), so Charge Deadline paces over the whole night instead of trying to finish by midnight. HBC+ then fills *Window from* and *Ready by* with those times itself and the dashboard hides both fields. The same goes for Schedule: when a period is set to Charge deadline, the fields take its *From* and *To* (the period that runs now, else the next one today, else the first of the day). A period that runs past midnight (23:00–06:00) is one slot until the next morning, so Charge Deadline paces over the whole period instead of trying to finish by midnight. Automation *HBC+ Charge Deadline: window follows Price or Schedule*. It prefers the cheapest quarter-hours from the price list of the Price strategy, and paces the power by price (`input_number.house_battery_deadline_price_ratio`: how much harder the cheapest quarter charges than the most expensive one it uses). It also counts on expected PV when `input_boolean.house_battery_deadline_reserve_pv` is on, and keeps the target until the deadline when `…_hold_after_target` is on. After the deadline the strategy in *Then use* (`input_select.house_battery_deadline_reached`) runs. The plan is recomputed every tick from the remaining energy and time. It needs a working price source (see *Price*).

### Battery calibration

*New in v1.3.* In winter a battery may not reach its charge cutoff for weeks, and the SoC its BMS reports drifts. When a battery has not been full for *Calibrate after* days (default 14), HBC+ charges it to 100 % once (`packages/hbc_plus/hbc_battery.yaml`; on the dashboard *Batteries*, *Calibration & phase test*):

1. **15:05**, once tomorrow's prices are in: which batteries are due? On *Notify* you only get a notification.
2. **Sun first.** On *Auto*: if tomorrow's forecast PV surplus (`sensor.solar_forecast_surplus_tomorrow`) covers the missing energy, nothing is planned; a sunny day calibrates by itself.
3. **Plan.** Otherwise HBC+ picks the cheapest block between 00:00 and *Full by* (default 07:00), long enough to charge the missing energy at 60 % of the charge power. You get a notification with the block.
4. **Charge.** At the start of the block HBC+ saves the Charge Deadline settings and the charge cutoffs, sets the cutoff of every battery involved to 100 %, sets the Charge Deadline window to the block with goal *batteries are full*, and holds *Charge Deadline* through the Strategy arbiter (requester `calibration`, priority 40).
5. **Finish.** When every battery involved has been at 99 % or more for 5 minutes, 15 minutes after the block, when you choose another strategy yourself, or after an HA restart: the hold is released, the settings and cutoffs go back, and you get a notification.
6. **Give up.** After three nights without success the calibration stops for those batteries, with a notification. It starts again once the battery has been full.

**Calibrate now.** The button *Calibrate now* (*Batteries*, *Calibration & phase test*; `script.hbc_calibration_now`) starts a calibration straight away instead of waiting for the night: every battery that is due, or else the one that has gone longest without a full charge. It charges from the grid at today's prices, so the button asks to confirm first. It plans a block from now (at least an hour, the time the missing energy needs at 60 % of the charge power, ending at 23:50 at the latest), and the usual steps 4 to 6 take over. It replaces a calibration planned for tonight, and does not start when *Mode* is *Off*, a calibration is running, HBC+ does not steer the batteries, or it is after 23:20. From an automation you can pass the batteries yourself: `batteries: [2]`.

Charge Deadline keeps its window within the current day, so a calibration always runs between 00:00 and *Full by*. *Full stop*, a manual choice and the EV stop trigger always win; the phase guard and price guard keep working. The status is in `sensor.hbc_calibration_status`; days since full per battery in the attributes of `sensor.hbc_calibration_due`. On the sub-view *Calibration & phase test*, *Battery calibration* starts with a status box: green *No calibration needed* (with the next battery and when), blue *B2 calibrates tonight* (with the block) or *waits for the sun*, amber *Calibrating B2* or *due for calibration*, red *gave up*. Below it, per battery a bar of the days since it was last full against *Calibrate after* (green, amber in the last 3 days, red and **due** once it is due), with the days left. The *Settings* row shows the current settings in one line (*Auto · after 14 days · full by 07:00*, attribute `settings` of `sensor.hbc_calibration_due`) and folds out *Mode*, *Calibrate after* and *Full by*.

### Savings and round-trip efficiency

*New in v1.3* (`packages/hbc_plus/hbc_savings.yaml`, *Savings* view). Every quarter HBC+ works out two bills, at that quarter's buy and sell price: what your energy cost **with** the batteries, and what it would have cost **without** them. The difference is your saving.

On the *Savings* view one card shows the saving today, this month and this year side by side, green when the batteries saved money and red (with a minus) when they cost more, with today's two bills below them. Tap the grey line *How savings are counted* under the *Savings* heading for this explanation and today's number of skipped quarters; *Round-trip efficiency*, *Saving per day* and *Charged per month* each have such a line with a short explanation too. The chart *Last 30 days* shows a green bar per day that saved and a red bar per day that cost money, with the net total of the 30 days in its header. *Charged per month* shows this month's stored PV and charging from the grid in the chart header, and the last 12 months as bars.

- **With:** grid import × buy price − grid export × sell price.
- **Without:** the same, but for the grid energy you would have had without batteries: (import − export) − (charge − discharge). Losses in the batteries count automatically.
- **Stored PV** is energy charged while the house would otherwise have exported; the rest is **charged from the grid**. Shown in kWh per month.
- Until 1 January 2027 (net metering) the sell price equals the buy price. Any tariff source other than the Grid Clock feed gives no sell price; savings then value an exported kWh at the buy price.
- Fixed costs (standing charge, grid fees per month, tax credit) are left out: they are the same with and without batteries. A quarter with a gap (HA down for more than 20 minutes, no price) is skipped and counted in `quarters_missing`.

The energy comes from `sensor.p1_meter_power` and `sensor.hbc_bN_power` (for Marstek the AC side, see the Marstek driver; split per battery, so one battery charging while another discharges does not cancel out), counted by four `integration` sensors. Day, month and year come from utility meters.

**Round-trip efficiency.** Once a day (00:05) HBC+ saves the battery energy counters and the stored energy. Over 7 days: (energy out + change in stored energy) / energy in, measured at the battery's AC side. It needs 8 daily snapshots, so after installing (or after a long HA outage) the value stays *unknown* for the first 7 days; the status box on the *Savings* view shows how many snapshots are in (with a bar) and the date the first value comes. A restart of Home Assistant does not reset the count: the snapshots are kept in `sensor.hbc_round_trip_efficiency_snapshots` and restored. With less than 5 kWh charged in the window the value stays *unknown*; above 100 % or below 50 % a warning points to the sign of the power sensors.

**Efficiency per battery** (v2.0). With two or more batteries, the folded *Battery details* row under the status box on the *Savings* view opens a table with, for each battery, the efficiency and the energy in and out over the same 7 days; the battery's card on the *Batteries* view shows it too. Measuring starts at the first 00:05 after installing or updating (until then the table says *starts at 00:05*); the first value comes 6 days later, and the table and the card show that date. *Too little used*: less than 5 kWh charged in that time. ⚠️: the battery is 5 points or more below the other batteries together, or its value is above 100 % or below 50 % (then check its power sensors). A battery that is mostly idle also scores lower, because its standby use counts more. After you replace a battery, the value comes back when the old snapshots are gone (a week). It is information only: HBC+ does not change the battery order or the power because of it.

**Suggested Minimum spread.** A charge/discharge cycle pays when the expensive price minus the cheap price is at least (1 − efficiency) × expensive price + wear cost. HBC+ fills in the average of the quarters Price marks *high* (or the most expensive 25 % of the list) and `input_number.house_battery_wear_cost` (default 0), rounded up to whole cents. It is never applied automatically: *Use the suggested Minimum spread* on the *Savings* view sets *Minimum spread*; the button only shows when there is a suggestion. *Wear cost* is in the folded *Settings* row under the efficiency card.

**Price uses measured efficiency** (`input_boolean.house_battery_dynamic_use_efficiency`, off by default). Price normally pairs a cheap and an expensive quarter when the price gap is at least *Minimum spread*. With this switch on it takes the losses out first: a pair counts when efficiency × expensive price − cheap price is at least *Minimum spread*, which then means the profit you want per kWh after losses. The loss grows with the price level, so at the same 15 ct gap a pair at 10/25 ct still earns 11.25 ct per kWh at 85 % efficiency, a pair at 30/45 ct only 8.25 ct. *Grid cycle profit today* then shows the result after losses too. Because the loss is already counted, the suggested spread becomes the wear cost only. While the efficiency is still *unknown*, or with the switch off, Price pairs exactly as in v1.2. Turn it on once the efficiency has a week or two of data.

### History for strategy replay

*New in v2.0* (`packages/hbc_plus/hbc_history.yaml`, Node-RED tab *HBC+ History*). HBC+ keeps two history tables, so the [strategy replay](#strategy-replay) can play the past again with another strategy and show which one would have saved more. Consumption, PV and prices stay as they were; only the battery (and the EV) would have run differently.

- **Table A, `hbc_history_quarter`:** one row per quarter (key `ts_utc`, the start of the quarter in UTC): buy, sell and market price, when the day-ahead price was published, grid import and export, the quarter peaks, the import limit at the end of the quarter, home, EV charge and discharge, minutes the EV was connected, EV SoC, PV, the solar forecast as it stood when the day-ahead prices were published, the load forecast, charged and discharged energy, `quality` (0 = complete) and, at the end of the quarter, battery SoC and stored energy, the strategy and sub-strategy, the Sell and Charge goals (until, SoC, reserve), *Solar reserved for house*, who steered and the power HELIOS planned for Charge or Sell (`power_setpoint_w`, W averaged over the quarter, + = charge, empty at max power). Up to five extra sensors of your own follow as `extra_1` to `extra_5`.
- **Table B, `hbc_history_config`:** one full row each time a setting changes (key `valid_from_utc`), valid until the next row. The columns come in groups: *Fleet* (count, types, max charge and discharge power, usable capacity, reserve, round-trip efficiency, wear cost); *B1* to *B6*, per battery (type, phase, capacity, max charge and discharge power, charge and discharge cutoff, wear cost; empty for unused slots); *Phase guard* (mode, sharing, battery selection, main fuse, battery circuit and margin, swap SoC difference and dwell time, priority change interval); *Grid* (export limit, capacity tariff limit type, follow the month peak; the import limit is in Table A per quarter, because it can be adjusted during the day); *Control* (PID Kp, Ki, Kd, hysteresis, idle time, output and error dampening); *Calibration* (mode, days); *Contract* (tariff source, type, markups); *Strategy* (default strategy, Price uses efficiency and load forecast, price guard mode and import and export threshold; the strategy settings, such as Minimum spread, in a fold-out); *EV* (limits). The *History* view shows a group row above the headings and only the batteries in use.
- **Where it is stored:** in a database of the same type your recorder uses, apart from the recorder's own tables (the recorder purges quarter data after 10 days). SQLite: the file `/config/hbc_history.db` (tab environment variable `HBC_SQLITE_PATH`). MariaDB: a database `hbc_history` on the MariaDB add-on. `input_select.hbc_history_backend` chooses: *Auto* (MariaDB when the MariaDB add-on is installed, else SQLite), *SQLite* or *MariaDB*.
- **Status:** `sensor.hbc_history_status` is *ok*, *stale* (nothing written for an hour), *error* or *not installed*. The *History* view (*Savings*, *History & replay*) shows it with the newest rows of both tables, read back from the database by Node-RED after each write and every 5 minutes (until the first read it shows the rows Home Assistant keeps), and the history settings.

To turn it on:

1. Nothing to install: both writers are function nodes, and Node-RED installs the npm modules `sqlite3` and `mysql2` itself on deploy (setting `functionExternalModules`, on by default). If a module cannot be loaded, the *History* view shows *writer not loaded*.
2. MariaDB only: add `hbc_history` to `databases` in the MariaDB add-on's configuration, and give a login `rights` on it.
3. The tab comes with `node-red/hbc-plus-all-flows.json` (or import `node-red/03 history (HBC+).json` on its own). MariaDB: open the tab's *Properties* and fill in `HBC_MARIADB_USER` and `HBC_MARIADB_PASSWORD` under *Environment variables* (host `core-mariadb`, port and database are filled in). On SQLite nothing connects to MariaDB.
4. Deploy. The tab creates the tables and writes a row every quarter.
5. Optional, for a better replay: set the EV entities and limits and your contract under *Settings > Devices & services > Helpers* (`input_text.hbc_ev_*`, `input_number.hbc_ev_*`, `input_select.hbc_contract_type`, `input_number.hbc_contract_markup_import` / `_export`). Under *Additional quarter fields* you can add up to five sensors of your own, such as a heat pump energy counter (`input_text.hbc_history_extra_N_entity`, with an optional label): an energy counter stores what it counted in the quarter, any other sensor its value at the end of the quarter.

Without a solar energy counter HBC+ integrates the solar power sensor once a minute. The solar forecast per quarter is read from Solcast (`detailedForecast`) or from a sensor with a `watts` attribute; other forecast sensors give no per-quarter forecast (`quality` 8).

### Strategy replay

*New in v2.0* (Node-RED tabs *HBC+ Replay* and *HBC+ Library*, the *Replay* card on the *History* view). The replay plays a past period again with *Price* and *Schedule* and shows what each would have cost. Consumption, PV and prices stay as the history tables recorded them; only the battery runs differently, quarter by quarter, within the settings that were in force then (table B).

- **Start:** on the *History* view (*Savings*, *History & replay*) choose the period (`input_datetime.hbc_replay_from` / `_to`; empty = the last 30 days, never later than yesterday, at most 400 days) and the strategies (`input_text.hbc_replay_strategies`, e.g. `Price, Schedule`; empty = both), and press *Run* (`input_button.hbc_replay_run`). *Stop* (`input_button.hbc_replay_stop`) ends the run after the day in progress.
- **Two layers, as live:** per quarter the planner picks the sub-strategy. *Price* makes the same marks as live, with the settings, efficiency switch, load forecast and price guard of that moment; *Schedule* takes the period of that moment. A quarter model of the battery then turns the sub-strategy into charged and discharged kWh, bounded by capacity, power, round-trip efficiency (90 % until one is measured) and the import and export limits.
- **References:** *Werkelijk* is what was measured, *Zonder batterij* the costs without a battery (the upper bound), and *Werkelijk (model)* the sub-strategy that really ran, through the same quarter model. Its gap to *Werkelijk* is the **model error** of the run: the smaller it is, the more the other results can be trusted.
- **Costs:** import × buy price − export × sell price + discharged kWh × wear cost, per quarter, with the all-in prices of table A. A quarter without counters, price or home energy (`quality` 1, 2 or 64) counts for no strategy.
- **Energy left in the battery:** per day the change in stored energy is valued at that day's average buy price (× √efficiency), the same way for every strategy. So a run that ends with a fuller battery does not look more expensive, and a short run is fair. The card shows it as *Battery Δ*; `hbc_replay_result` keeps the energy costs (`energy_cost_ct`), the change (`stored_delta_kwh`) and its value (`stored_value_ct`) apart.
- **One day per quarter:** choose a day (`input_datetime.hbc_replay_day`; empty = yesterday) and press *Show day* (`input_button.hbc_replay_day_show`). The card draws the measured battery content next to that of the model and the strategies, lists the settings the model used (capacity, max power, efficiency, start content) and the quarters where model and measurement differ by more than 0.05 kWh, with the sub-strategy that ran (`sensor.hbc_replay_day`). Use it when the model error is large.
- **Results:** the *Replay* card shows the totals per strategy (best on top, with the saving against no battery) and the costs per month; `sensor.hbc_replay_status` has them as attributes. Every run is kept in the history database: `hbc_replay_run` (one row per run, with the model error) and `hbc_replay_result` (per run, strategy and day).
- **Live control first:** the replay runs in the same Node-RED as the live control. It computes at most one day per step (milliseconds), gives Node-RED back between every database step and pauses for a second when Node-RED runs more than 200 ms late. A year takes a few minutes on a Raspberry Pi or HA Green.
- **Limits:** *Charge Deadline* is replayed as *Charge PV* (its target and deadline are not in the history), HELIOS and Batterijplan only as *Werkelijk*, and the load forecast in the replay uses the forecast stored per quarter with a margin of 15 %.

The planners are shared: *Determine price strategy* and *Pick period* call the same functions as the replay (tab *HBC+ Library*, source `lib/hbc_strategy.js`), so live and replay decide alike. Without the tab *HBC+ Library*, Price runs its baseline strategy and Schedule its old read chain, the nodes show *HBC+ Library missing*, and the Versions list on the dashboard shows the tab as missing.

### Timed

Runs a different strategy per time period. Period A is always on; B to E are switched on one after another (`input_boolean.house_battery_strategy_timed_has_period_b` … `_e`). Each period has a start, an end (`input_datetime.house_battery_strategy_timed_period_a1` / `_a2` …) and a strategy (`input_select.house_battery_strategy_timed_strat_a` …). The first enabled period that contains the current time wins; a period whose end is before its start runs past midnight. Outside all periods the baseline strategy (`…_timed_strat_0`) runs. The active period is shown in `input_text.house_battery_strategy_timed_period_selected`. On the dashboard: control mode *Schedule* on the Overview.

### Price

Picks a strategy from the energy prices of today and tomorrow. On the dashboard: control mode *Price* on the Overview. In Home Assistant this strategy is still called `Dynamic` (*House Battery Strategy*), so automations and Batterijplan keep working; before v1.3 it was called *Dynamic* everywhere.

**Setup.**

1. Install the [Cheapest Energy Hours](https://github.com/TheFes/cheapest-energy-hours) macro (Marketplace).
2. Install a price integration and choose it in **Tariff data source** (`input_select.house_battery_strategy_dynamic_data_source`).
3. If you have more than one price integration, pin the sensor in `input_text.house_battery_strategy_dynamic_price_sensor` (see R4).
4. Check the price chart under *Pricing* on the Overview.

**How it decides.** Each day, HBC+ pairs the cheapest and the most expensive intervals, working inward from the extremes. A pair only counts when its price difference is at least **Minimum spread** (`input_number.house_battery_strategy_dynamic_threshold_delta`, in ct). Set that to cover your round-trip losses. **Cheapest hours** and **Expensive hours** cap the number of marked hours per day (0 = no cap). The current interval then decides the strategy:

| Interval | Strategy (helper) | Choices |
| --- | --- | --- |
| Cheap | `…_dynamic_cheapest` | Charge, Charge PV, Charge Deadline, Standby / peak shave |
| Expensive | `…_dynamic_expensive` | Self-consumption, Sell, Zero import, Standby / peak shave |
| Normal | `…_dynamic_default` (*Regular period*) | Charge PV, Self-consumption, Zero import, Standby / peak shave, Full stop |

Prices are refreshed at midnight, at 13:15 and 15:00, after a change of source, and until tomorrow's prices are in. If the source fails, Price keeps the last valid prices or falls back to *Regular period* (see R3). Other flows can fetch the same prices through the link call (see *Shared price fetch*).

### Load forecast

*New in v1.3.* Price charges in the cheap quarters it marks, but does not know how much the house will use in the expensive ones. It may charge more than needed (the rest goes back with losses) or too little. The load forecast (`packages/hbc_plus/hbc_savings.yaml`, *Savings* view, section *Load forecast*) fixes that.

**Learning.** Every quarter HBC+ stores what the house used from the grid and the batteries together (grid import − export − battery charge + discharge, so PV is already subtracted), in a profile of 96 quarters for working days and one for weekend days (`sensor.hbc_load_profile`). Each quarter updates its slot with an exponential average (the new value weighs 0.15): stable after about two weeks, following the seasons slowly. With the Workday integration (`binary_sensor.workday_sensor`) a public holiday today counts as a weekend day. It needs the energy counters of `hbc_savings.yaml`.

**Forecast.** `sensor.hbc_load_forecast` is the expected use for the next 24 hours (attribute `forecast`: 96 values in W, shown in the chart); `sensor.hbc_load_forecast_expensive` the expected use in the coming quarters Price marked expensive.

**In Price** (*Price uses load forecast*, off by default). Price walks the coming quarters in time order, starting with what is stored now. Every expensive quarter must be covered by its expected use plus *Margin* (default 15 %); when the stored energy falls short, the cheapest cheap quarter **before** it is kept, adding one quarter at *Max. charge power*. Cheap quarters that no expensive quarter needs go back to the normal strategy. The section starts with a status box: blue *Still learning your use* with a bar for the learned working days (of 7) and weekend days (of 4), green *Price charges only what the expensive quarters need* with what Price kept and skipped in its last run, the energy needed and stored and the amount with the margin, blue *Forecast ready · not used* with the reason (for example while Batterijplan steers), or *Forecast ready, but switched off*. Below it: a chart per quarter in kW from 0 (expensive quarters red, others blue, quarters not learned yet grey at the average), with the expected use for the next 24 hours and in the expensive quarters in its header, and the switch. *Margin* and *Forget the learned profile* (with a confirmation) are folded under *Settings*. It is used only when:
- at least 7 working days and 4 weekend days are learned;
- the cheap strategy is *Charge* (other strategies do not charge from the grid);
- the expensive strategy is not *Sell* (selling empties the batteries regardless of the house).

Otherwise, and with the switch off, Price works exactly as without the load forecast. A big change in the house (heat pump, EV, someone moving in) makes the old profile wrong: press *Forget the learned profile* and switch off until it has learned again. With *Self-consumption* as the normal strategy the batteries also discharge outside the expensive quarters; a larger margin covers that.

### Steered by Batterijplan

*New in v1.3.* [Batterijplan](https://github.com/satscan1/hbc-batterijplan) is a Home Assistant integration that can steer HBC+. With HBC+ on **Price** and Batterijplan's **Live** switch on, Batterijplan sets the Price mode of the coming quarter's price class every quarter (*Regular period*, the cheap and the expensive strategy), and may replace HBC+'s solar forecast with a charge target. Your own modes come back when Live goes off or you leave Price.

**Turning it on and off.** You switch Batterijplan on and off in HBC+, like HELIOS: choose control mode **External**, then **Batterijplan**. HBC+ then sets the strategy to Price (`Dynamic`) and switches Batterijplan's *Live* on (`switch.batterijplan_live`). Any other choice (another control mode, or *HELIOS*) switches *Live* off first, so Batterijplan puts your own Price modes back, and only then sets the new strategy. The *HELIOS* and *Batterijplan* buttons are toggles, and at most one is on: tap the other one to switch, tap the one that is on to turn it off. With both off, *External* stays chosen and HBC+ runs Price on its own with your Price settings. Under each name the button shows the controller's version: for Batterijplan from its device's software version, for HELIOS the version of the HELIOS Optimizer; *Installed* when it does not report a version, *Not installed* when it is not there. When you switch *Live* in Batterijplan itself, HBC+ follows: on turns the *Batterijplan* button on, off turns it off. While Batterijplan steers, its own short switches (*Charge* for a charge block, or *Self-consumption* and *Charge* with a fixed contract) keep the control mode on *External* + *Batterijplan*. The *Control mode* badge then says *Batterijplan*. When Batterijplan cannot steer — not installed, or *Live* still off a minute after you chose it (`binary_sensor.hbc_batterijplan_issue`) — HBC+ stops the batteries (*Full stop*) and keeps *External* + *Batterijplan* chosen: the *Batterijplan* button gets a red border, the Overview says why (*Batterijplan is not installed* or *Batterijplan is not steering*) and the *Controller* badge says *HBC+*. As soon as Batterijplan can steer again, HBC+ switches back to Price (`Dynamic`) and Batterijplan takes over. Switching *Live* off in Batterijplan itself is not an issue: that turns the *Batterijplan* button off (HBC+ runs Price on its own).

HBC+'s own marks then no longer decide what the batteries do, so the dashboard shows that Batterijplan is in charge (`packages/hbc_plus/hbc_prices.yaml`):

- **Controller badge**: *Batterijplan*, in amber, on every view; tap it to open Batterijplan.
- **Overview**: with control mode *External* + *Batterijplan* there is no separate *Managed by Batterijplan (Live)* line: the *Control mode* badge (*Batterijplan*) and the chosen *Batterijplan* already say who decides; the *Controller* badge says *HBC+*, because HBC+ still steers the batteries. A note under *External* links to Batterijplan's dashboard.
- **Charts**: the chart under *Pricing* in the first column shows HBC+'s own marks (cheap, regular, expensive), except in Dashboard mode while *Batterijplan* is on under control mode *External*: then it shows Batterijplan's plan. Batterijplan's plan has its own chart under control mode *External*, below *Price marks Batterijplan uses*: the coming quarters are coloured by Batterijplan's planned action (blue charge from grid, green discharge, amber hold, pink feed in, grey solar only), with a legend above the chart (the current action in bold); tap or hover a bar to see its action in the tooltip. Past quarters are coloured too, from the Recorder history: Batterijplan's action (`sensor.batterijplan`, attribute `actie`) while it was *Live*; faded, its shadow plan when it was not *Live*, or, before there is any Batterijplan history, the mode HBC+ itself ran (*Standby* shows as hold, *Self-consumption* as discharge, and so on). Only quarters without any history stay dark grey. The current quarter stays light blue.
- **Control mode *External* + *Batterijplan***: a note links to Batterijplan's dashboard. *Minimum spread* and the cheap and expensive hours are shown there too, because they still count: HBC+ uses them to mark the quarters Batterijplan steers by. Your own modes on *Price* are kept and come back when you choose another control mode. While Batterijplan steers, HBC+ values the expensive side of a pair at the buy price even when Batterijplan has just set *Sell* (as Batterijplan itself does), so the marks do not disappear when it feeds in, and *Price uses load forecast* is skipped: Batterijplan plans the charging.

The indicator is `binary_sensor.hbc_managed_by_batterijplan`: on when `switch.batterijplan_live` is on and `sensor.batterijplan` reports its plan as live (Batterijplan only does that while it steers, so a charge block no longer switches the indicator off). Without Batterijplan it stays off and the dashboard looks as before. The package only shows; it changes nothing in the control.

### Grid Clock feed

*Tariff data source* **Grid Clock** (the Grid Clock feed, new in v1.2) reads all-in buy and sell prices per quarter for your own supplier from the public files of [Grid Clock](https://gridclock.eu). Grid Clock computes them from the supplier's formula, VAT and the country's energy tax. In the Netherlands it switches to separate sell prices by itself on 1 January 2027, when net metering ends. HBC+ has no tax or markup settings of its own.

**Setup.**

1. Check that **Tariff data source** (Overview, under *Pricing*; hidden in *Dashboard mode*) is set to *Grid Clock*. It is the default on a new install; after an update from v1.1 your earlier choice stays.
2. Choose your **Zone** (NL or BE) and your **Supplier**. Until you choose one, HBC+ uses the market price, with sell = buy.
3. Belgium: choose your **Grid operator**. Its distribution and transport cost per kWh is added to the buy price.
4. Check the line **Grid Clock feed** under the source: `ok` or `not modified` is good; `error` shows the reason.

**What is sent.** No account, token or registration. HBC+ downloads `v1/hbc/<zone>/index.json` and `v1/hbc/<zone>/<supplier>/latest.json` from `cdn.gridclock.eu`; the zone and the supplier's short name (its *slug*, such as `frank-energie`) are in the address, nothing else. Like any web request it passes Cloudflare, which sees your IP address. Grid Clock stores nothing about HBC+ users. The supplier choice is kept in `input_text.house_battery_gridclock_provider_slug`.

**When.** At the same moments as every other source: after midnight, at 13:15 and 15:00, every 15 minutes until tomorrow's prices are in, and straight after a change of zone or supplier. An unchanged file costs a `304`. If the feed fails, Price keeps the last valid prices, as with every source (R3). The supplier list refreshes at start, after every restart of Home Assistant and daily at 00:10.

**After a restart.** Zone, supplier and grid operator are remembered. Right after a restart of Home Assistant the dashboard may show *Market price (no supplier)* and *None* for a moment; once Node-RED has reloaded the supplier list (usually within seconds) it shows your choice again. Prices use your supplier throughout.

To test against Grid Clock's staging files, set the environment variable `GRIDCLOCK_FEED_URL` on the *HBC+ Strategy Price* tab (default `https://cdn.gridclock.eu/v1/hbc`).

### Buy and sell prices

From v1.2 every quarter has a **buy price** (what an imported kWh costs) and a **sell price** (what an exported kWh earns). With the Grid Clock feed they differ once net metering has ended. Every other source gives **no sell price** (v1.3): `sensor.hbc_energy_export_price_now` is unavailable, the chart shows no sell line, and Price values *Sell* at the buy price, exactly how v1.1 valued a kWh. Choose *Grid Clock* for correct sell prices once Dutch net metering ends. Choosing *Sell* yourself (Manual) works with every source.

- Price pairs cheap and expensive quarters as before. When *Strategy during expensive period* is **Sell**, an expensive quarter is valued at its sell price, so Price only marks a Sell period when the sell price beats the buy price of a cheap quarter by at least *Minimum spread*. Without net metering that is rare, and the dashboard then suggests *Self-consumption*. With any other expensive strategy nothing changes.
- `sensor.hbc_energy_price_now` stays the buy price; `sensor.hbc_energy_export_price_now` is the sell price now. Every entry of the `marks` attribute of `sensor.hbc_energy_prices_data` has `sell` and `neg` (`import`, `export` or null) next to `price`. From v1.3 also `market`: the bare day-ahead price (no VAT, tax, supplier margin or grid costs), from the Grid Clock feed's `spot`; `null` with any other source, never 0. `sensor.hbc_energy_market_price_now` is the market price now (unavailable without Grid Clock). Other flows, such as HELIOS, read all three from `marks`.
- The price chart on the Overview shows the sell price as a black line over the buy bars. Purple bars are quarters where feeding in costs money; dark purple where you are paid to import.

### Price guard

The price guard changes what the batteries do while prices are negative. It is **Off** by default; **Monitor** only shows what it would do; **On** acts.

| State (`sensor.hbc_price_state`) | When | What the guard does |
| --- | --- | --- |
| `export_negative` | Sell price below *Export threshold* (default 0 ct); only with a known sell price (Grid Clock) | Sell → Charge PV, Zero import → Self-consumption, Standby / peak shave → Charge PV: surplus PV goes into the batteries instead of the grid |
| `import_negative` | Buy price below *Import threshold* (default 0 ct) | Every strategy except Full stop → Charge, until the batteries are full |
| `normal` | Otherwise | Nothing |

The guard acts on the strategy that actually runs: the sub-strategy of Price or Timed, and the follow-up after a Charge or Sell goal. Your own choice in `input_select.house_battery_strategy` never changes, and the swap ends at the first quarter with normal prices. `sensor.hbc_price_guard` shows what it did (`override`, `would` or `none`) and why.

**Safety.**

1. **On** only acts with *Tariff data source* = *Grid Clock*: only the feed has the real all-in prices. With another source a market price below zero looks negative while you still pay energy tax, so the guard stays in Monitor.
2. **Full stop** is never changed (Oscillation Guard, phase-overload alarm, manual stop), and nothing changes while the EV stop trigger is on.
3. **Import** at full power only on phase guard *Enforce*, or when no phase carries two batteries (`binary_sensor.hbc_phase_shared`). Otherwise that part stays in Monitor, so two batteries on one 16 A group never charge at full power together.
4. A missing price-guard entity means no price guard: the control loop works as in v1.1.

**For a PV limiter.** `binary_sensor.hbc_export_price_negative`, `binary_sensor.hbc_import_price_negative` and `binary_sensor.hbc_pv_curtail_advised` (feeding in costs money and the batteries are full). HBC+ itself never curtails PV. These are plain Home Assistant sensors and keep working when Node-RED is down.

**Dashboard.** *Price guard settings* on the Settings view hold the mode, thresholds, state and action; while the guard swaps a strategy, the Overview shows *⚡ Price guard* and an *Override* line. Start with **Monitor** for a few days.

### Advanced settings

These settings are on the **Batteries** view, under *Battery life*. *Charging order* starts with the order in effect now (*Order now: B6 → B1 → B2 …*, with what *Rotation* does and in which order the batteries discharge); tap a battery button (B1 … B6, only the batteries you have) to make it charge first, and choose *Rotation* below it. *Stop after idle* and *Hysteresis* are under *Idle and switching*. Peak shaving is on the **Phase guard** view.

- **Battery priority** (`input_select.house_battery_control_priority_change_interval`): Self-consumption uses the batteries in priority order, starting with `input_number.house_battery_control_prioritize_battery`. The priority moves to the next battery every 30 minutes (*Auto balance*), daily at 02:00 (*Daily*), on Sunday at 02:00 (*Weekly*), or not at all (*Never*). Except with *Auto balance*, discharging runs in the reverse order, so the battery that charges first is the last to discharge.
- **Stop after idle** (`input_number.house_battery_control_idle_time`, 0–60 min): a battery that is not needed keeps 1 W (relay closed) for this long before it gets *stop*. This saves relay clicks when the load goes up and down.
- **Peak shaving** (`input_boolean.house_battery_control_has_power_limit_import` / `_export` with `input_number.house_battery_control_power_limit_import` / `_export`): the batteries keep grid import or export below the limit, for example for a capacity tariff. Charge and Sell regulate to these limits instead of running at full power. With export peak shaving on, the *Export 15 min* badge (every view) shows how much of the quarter's export energy (*Limit power to grid* × 15 minutes) is already fed in (`sensor.hbc_export_quarter_used`): amber when the current export power would end the quarter above 100 %, red at 100 %. Display only.
- **Follow month peak** (`input_boolean.house_battery_control_power_limit_import_follow_peak`, off by default, with *Bandwidth before raising* `input_number.house_battery_control_power_limit_import_follow_band`, 0–2000 W): for a capacity tariff that bills the highest 15-minute import peak of the month. Once this month's peak is more than the bandwidth above the import limit, that peak is already on the bill and shaving below it only costs battery energy, so HBC+ raises the import limit to the peak for the rest of the month. On the 1st it puts your own limit back. Example: limit 2500 W, bandwidth 250 W, a month peak of 2900 W → the limit becomes 2900 W until the end of the month; a peak of 2700 W changes nothing. It reads the month peak from `sensor.p1_meter_peak_demand_current_month` (W or kW): a HomeWizard P1 named *P1 meter* has it already; for another meter, map yours with option C in `hbc_config.yaml`. Without that sensor nothing is raised. The switch shows on the Phase guard view once import peak shaving is on. A limit you change by hand while it is raised does not become the new original: change it after the 1st. The Phase guard view shows the month peak under *Month peak*; while it is raised, the status box says *Raised to … W (month peak)* (with *Instant*) or the line *This month* says when the limit goes back (with *Quarter budget*).
- **Limit type** (`input_select.hbc_captar_limit_type`, v1.3): *Instant* keeps grid import below *Limit power from grid* at every moment, as before. *Quarter budget* (CAPTAR) keeps the **average of every 15-minute quarter** (:00, :15, :30, :45) below it, the way the Flemish capacity tariff bills. Each tick HBC+ works out what the quarter may still import: target = the higher of *Limit power from grid* and *Minimum billed peak* (`input_number.hbc_captar_minimum_peak`, default 2500 W), minus the *Safety margin* (`input_number.hbc_captar_margin`, default 5 %); allowed now = (target × 15 min − import so far) / time left, with the time left never under 60 s and, in the last 30 s, never more than the target. That allowed power becomes the import limit for *Standby / peak shave*, *Zero import*, *Charge* and *Charge Deadline* (which plans the coming quarters at the target). Example: limit 2500 W, margin 5 %: each quarter may import 594 Wh. After 3 minutes at 400 W and a 2-minute kettle at 3400 W, 133 Wh is used at 5:00, so 2762 W is allowed for the remaining 10 minutes: the batteries stay idle during the kettle, where *Instant* would have discharged about 900 W. The import so far comes from the meter's own quarter average (`sensor.p1_meter_average_demand`, a HomeWizard P1 has it; other meters: option C in `hbc_config.yaml`) or, without it, from HBC+'s own sum of `sensor.p1_meter_power`; the larger of the two counts. Without P1 data for 60 s HBC+ falls back to the instant limit at the target and *HBC+ health* warns *CAPTAR: no grid power*. Default, set once at the first start of v1.3: *Quarter budget* (with import peak shaving on) when the Grid Clock grid operator is Fluvius (Flanders), *Instant* otherwise (Wallonia and Brussels have no residential capacity charge yet). *Follow month peak* works with both types: the target follows the raised limit. The Phase guard view shows the quarter (*Allowed now*, *This quarter*, *Last quarter*, *This month* with the month peak, the source, and *Settings*: *max 25.000 W · min 2.500 W · margin 5 %*), and the badge *Quarter* shows the share of the budget used on every view.
- **Cutoff capacities** (`input_number.hbc_bN_charging_cutoff` 80–100 %, `…_discharging_cutoff` 11–80 %): the SoC limits HBC+ keeps for each battery. They are not written to the battery, so they only apply while HBC+ controls it. HBC+ treats a battery at its limit as full or empty; *Sell* and *Charge* at full power also stop each battery at its own limit. A battery that stopped there may run again once its SoC is 2 % away from the limit.
- **Phase** (`input_select.hbc_bN_phase`: L1 · L2 · L3 · Own circuit): the phase each battery is physically connected to, used by the phase guard (see [Step 5 — Set your phase map and fuse](#step-5--set-your-phase-map-and-fuse)).

### Setup self-test

*New in v1.3; two sections since v1.3.1.* The self-test has two parts, each with its own section, result and date (`packages/hbc_plus/hbc_battery.yaml` and the Node-RED tab *HBC+ Self-test v2.0.0*):

- **Setup check** — *Settings* view, button **Run setup check**: is everything HBC+ needs there and working (part 1, no charging). Title: *All 17 checks passed* or *2 checks need attention*, with what to do about each. *Show details* lists every check.
- **Battery phase test** — *Batteries*, *Calibration & phase test*, button **Measure phases**: runs the setup check first, then measures on which phase each battery is connected (part 2). Title: *All batteries on the expected phase*, *B2 on another phase*, *Not measured*, *Phase test stopped*. *Show details* opens the phase table (*Phase map*, *Measured*, *Measured rise (W)*). Running only the setup check keeps the last phase result.

**Part 1 — checks** (the batteries do not move). Each check shows ✅, ⚠️ or ❌ with what to do:

| Check | OK when |
| --- | --- |
| P1 grid power | `sensor.p1_meter_power` has a value |
| P1 power per phase | `sensor.p1_meter_power_phase_1..3` have values (a single-phase meter: ignore the warning) |
| Batteries | one line per battery in use, with the checks of its type (Marstek: the device's power, SoC, RS485 control, forcible mode and max powers; Zendure, Anker Solix, Sessy, Hoymiles and Generic: the five `sensor.hbc_bN_src_*` and `script.hbc_bN_set`, plus the bridge package of the type (Zendure: also its IP address); Measure only: power and SoC), then power, SoC and phase; a summary line, and *Battery types* with a hint for a *Not used* slot that looks like a battery |
| Master battery mode | *Full control* |
| Node-RED heartbeat | `binary_sensor.hbc_heartbeat_stale` is off |
| HBC+ health | `sensor.hbc_health` is `ok` |
| Node-RED self-test flow | the tab answers within 10 s and sees the HA states (*Expose to global context* on) |
| Time zone | Node-RED runs in the same time zone as Home Assistant (since v1.3.2). ⚠️: set the time zone of Node-RED, see [Step 3](#step-3--node-red-flows) |
| Price sensor | not pinned, or the pinned sensor has a value |
| Notification targets | every entry looks like `notify.<name>` |
| Strategy arbiter | the hold and release scripts and `input_text.hbc_strategy_arbiter` exist |
| Strategy options | `input_select.house_battery_strategy` has every HBC+ option, including *Self-test*. Options such as *Charge Dynamic*, or no *Charge Deadline* and *Self-test*, mean the old HBC definition is still active: see [Troubleshooting](#troubleshooting) |
| Old HBC files | no old HBC package file in `/config/packages` or its subfolders. `house_battery_control.yaml` ❌: delete it. `house_battery_control_config.yaml` ⚠️: rename it to `hbc_config.yaml` (it holds your own sensors, so do not delete it). If `hbc_config.yaml` exists too, put your sensors in that one and delete the old file. Restart HA afterwards |
| EV stop trigger | not active; a warning too when the sensor does not exist, has no value or says something HBC+ does not know |
| Shared phase | no phase with two or more batteries that together can exceed the battery circuit limit while the phase guard is not on *Enforce* (since v1.3.2) |

**Part 2 — phase detection.** The test holds the strategy *Self-test* through the Strategy arbiter (requester `selftest`, priority 90: above automations and the battery calibration, below the Oscillation Guard). Then, one battery at a time: all batteries stop for 20 s, the P1 power per phase is measured, this battery charges at 800 W for 35 s, and the P1 power per phase is measured again. The phase whose import rises most is the battery's phase, when that rise is at least 60 % of the battery power and at least twice the next largest. When the house load changes during the measurement (a kettle, a washing machine) HBC+ tries again, up to three times; after that the battery is *uncertain*. A battery at its charge cutoff is skipped. A battery that does not charge is *uncertain* at once; its note names the likely cause (RS485 control off, max charge power below 400 W, charge cutoff). With the phase guard on *Enforce*, the battery under test is the charger on its phase during its measurement, also when the phase map puts another battery on that phase: the map may be exactly what the test has to correct. Every other battery is stopped, so the phase stays within its limits. About 1 minute per battery, up to 3 minutes; each battery takes about 9 Wh. Afterwards your own strategy takes over again. Below the table, *Show details* also shows the phase guard mode and *Sharing*.

Phase detection needs: P1 power per phase, all battery entities, *Full control*, a fresh heartbeat, the Node-RED tab, and no active EV stop trigger. Otherwise it is skipped, with the reason. *Run setup check* runs part 1 alone.

**Never automatic.** The test never changes the phase map. When a measured phase differs from *Phase* (`input_select.hbc_bN_phase`), the result line names the battery and the button **Apply phase map** appears (`script.hbc_selftest_apply_phase_map`). Batteries on *Own circuit* are never changed. *Stop test* (`script.hbc_selftest_abort`) stops a running test; choosing another strategy yourself also stops it within 30 s. You get a notification with the result.

The strategy option *Self-test* is only for this test, so the dashboard does not offer it. Chosen by hand anyway (for example in the entity's dialog), it stops every battery, like *Full stop*.

## Design background and decisions

### Why a phase guard is needed

Without the phase guard, the controller has no notion of phases. That only worked because B1, B2 and B3 each sat on their own phase. *Max power solution* (Charge and Sell) puts every battery at its max, and *Load distribution* (Self-consumption) fills the batteries in priority order, each up to its own max. With two Marsteks on L1 that puts 2 × 2500 = 5000 W on that phase, well above a 16 A fuse (3680 W).

On top of that, the planner ceiling would be the sum of all batteries (6 × 2500 = 15000 W) instead of what can really flow per phase (3 × 2500 = 7500 W), so Charge Deadline would book only half the cheap quarters it needs. And the heartbeat fallback would put every battery in firmware anti-feed during an outage, after which two batteries on one phase could each push 2500 W.

### Edge cases

| Situation | Behaviour |
| --- | --- |
| HBC+ stopped (heartbeat stale) | Per shared phase only the battery with the lowest M-number goes to firmware anti-feed. Its partner stays RS485 *enable* + forcible *stop*, so it does nothing, even when Node-RED or HA is down. Every battery handed back first gets forcible *stop*, and the Master Switch flow turns RS485 on again only once the heartbeat is fresh. |
| SoC or power limit of a battery unavailable for more than 5 minutes | That battery is not driven (limits 0 W, `data_ok = false`); the other batteries keep working (R7). |
| Active battery RS485 off, offline or at its SoC limit | The partner takes over at once (no dwell), after break-before-make. Since v1.3.2: a battery that is offline may still run its last command, so it counts at its full power on the battery circuit and its partner gets what is left (for example 3680 - 200 - 2500 = 980 W). |
| Active battery unreachable while it was running | The partner stays blocked, because the old battery may still be running its last command. The phase idles and an alert is raised. |
| Big load switches on while the phase charges at full power | The fuse is briefly above 16 A until the next tick plus the Marstek's response (a few seconds). Fuses tolerate this; the margin covers measurement error, not big steps. If it lasts 10 s the alarm fires. |
| Both batteries on a phase full or empty | The phase idles; nothing changes for the other phases. |
| A strategy returns two active batteries on a phase | The phase guard corrects it and logs it (rule 6). |
| Someone changes a battery in the Marstek app | The read-back differs from the setpoint; *Set Batteries* rewrites it; the HA alarm catches an overload within 10 s. |
| Guard mode *Off* | No phase rules; only safe with one battery per phase. |
| Planner or guard error on *Enforce* | *Set Batteries* applies the strict rule: per shared phase only the lowest M-number runs, at most battery circuit − margin (R9). |
| A phase stays overloaded for 10 s with the batteries part of the cause | On *Enforce* HA switches the strategy to *Full stop* and notifies you; if HBC is not running, HA stops the batteries on that phase itself. On *Monitor* it only notifies you (R10). |

### Design decisions

- **Limits:** a grid fuse and a battery circuit per phase, each the same for L1–L3 (defaults 16 A, 3680 W). The grid room follows the house load on that phase; the battery circuit only counts the batteries.
- **One battery per phase is the default.** *Shared headroom* (both at once within the fuse room) is an option in the settings.
- **Extension with three Marsteks (B4–B6).** Default phase map B1/B4 L1, B2/B5 L2, B3/B6 L3, changeable per battery.
- **Safety over speed.** Handover is break-before-make, and a battery without a fresh read-back counts as busy.
- **Fail-safe on Enforce, fail-open elsewhere.** On *Off* and *Monitor* an error in a new step changes nothing; on *Enforce* it falls back to the strict one-battery-per-phase rule (R9). The HA alarm works independently of Node-RED; when the batteries keep a phase overloaded it switches to *Full stop* on *Enforce* and only notifies on *Monitor* (R10).
- **Signs:** battery power is positive while charging, P1 phase power is positive on import.
- **Monitor first.** The phase guard can run with one battery per phase; then nothing changes and you test the plumbing for free, before a second battery joins a phase.

## What's new in HBC+ v2.0

*In development — release planned for January 2027. A major release: entity names change, so read [Updating from v1.3](#updating-from-v13) before you update.*

- **A battery type per slot.** HBC+ is no longer only for Marstek. Each of the six battery slots, **B1** to **B6**, has its own type: *Marstek Venus E (Modbus)* or *Marstek Venus E (RS-485)* (as before), one of some 40 batteries by name through HomePower's drivers, *Generic* (any other battery Home Assistant can steer, also through a ready bridge package), *Measure only* (counted, never steered) or *Not used*. You choose it on the *Batteries* view (*Settings* per battery) or in *Setup*, *Step 1*, and press *Apply*; that only works in strategy *Full stop*, so no battery changes driver while it runs. Run the self-test afterwards.
- **A driver layer.** Strategies, PID, load distribution, the phase guard and the self-test now read one neutral model per slot (`sensor.hbc_bN_power`, `_soc`, `_capacity`, `_max_charge_power`, `_max_discharge_power`, `_energy`, `_status`, `binary_sensor.hbc_bN_available`, `binary_sensor.hbc_bN_controlled`), whatever the brand. A new Node-RED node, *Battery driver*, turns each command into what the battery's type needs. For Marstek that is the v1.3 write logic, unchanged. On the Home Assistant side each driver has a package file of its own: `packages/hbc_plus/modbus/hbc_driver_marstek.yaml` for Marstek; Zendure and Anker will get theirs in v2.1.
- **Bridge packages for Zendure, Anker Solix, Sessy and Hoymiles.** These four are in the battery type list by name, through HomePower's drivers, without a package. As an alternative, `examples/batteries/` has a ready bridge package per brand: Zendure SolarFlow (local HTTP), Anker SOLIX Solarbank (Modbus TCP), Sessy (local HTTP) and Hoymiles (MQTT). Copy it to `/config/packages/hbc_plus/batteries/` as `hbc_b<nr>_….yaml` (keep that folder when you update), follow the steps in its header (IP address, slot number), restart Home Assistant and set the slot to type *Generic*. The package reads the battery directly, turns its signs into HBC+'s (+ = charging), and hands the battery back to its own control on *Firmware control* (Zendure: idle at 0 W; switch HEMS back on in the Zendure app yourself). These packages have not been tested on real batteries yet: test one with the steps in `examples/batteries/README.md` before HBC+ steers it.
- **Generic batteries.** Give HBC+ the values of a battery of another brand under fixed names (`sensor.hbc_bN_src_*`) and a script `script.hbc_bN_set` that HBC+ calls with a mode and a power. Option D in `packages/hbc_config.yaml` has a ready example. HBC+ writes only when the power moves more than 50 W, at most every 2 s, and repeats the command every 60 s.
- **HomePower battery drivers.** The battery type list offers some 40 more batteries by name (Huawei, Sungrow, SolaX, FoxESS, Sigenergy, AlphaESS, SolarEdge, Victron, EcoFlow, Tesla Powerwall, Indevolt, APsystems, HomeWizard and more) through the drivers of [HomePower](https://github.com/raymondjstone/HomePower), shipped as the integration `custom_components/hbc_plus_drivers` with the brand chosen per slot on the *Batteries* view (extras in option E of `packages/hbc_config.yaml`). Every battery starts monitor only. See [HomePower battery drivers](#homepower-battery-drivers).
- **Measure only.** A battery HBC+ should count but not steer, for example one under its own app control. It counts in the fleet energy sensors, never in the planning.
- **Derived battery count.** You no longer set the number of batteries: `sensor.hbc_battery_count` counts the slots in use (attribute `controllable`). `input_number.house_battery_count` follows it, for flows of others that still read it.
- **Fleet sensors** for other projects such as HELIOS and Batterijplan: `sensor.hbc_battery_fleet_available_energy`, `_max_energy`, `_controllable_available_energy`, `_controllable_max_energy`, `_controllable_usable_soc`, `_max_charge_power` and `_max_discharge_power`. With the phase guard on *Enforce* the max powers respect the headroom per phase, and with *One battery per phase* count one battery per phase (attribute `per_phase`).
- **Energy counters per battery:** `sensor.hbc_bN_energy_charged` and `_discharged` (kWh), for example for the Energy dashboard.
- **Safer when something hangs.** A *watchdog* stops a battery that keeps charging or discharging while the control loop has sent no new command for 120 s (only in *Full control*). A Marstek battery whose power has not been reported for 30 s counts as unavailable (`binary_sensor.hbc_bN_available` off, attribute `age_s`) and gets 0 W.
- **Wear cost per battery.** `input_number.hbc_bN_wear_cost` in the battery's settings (*B1 settings* …); 0 uses the default *Wear cost* on the Savings view. The suggested minimum spread uses the capacity-weighted value of the controllable batteries (`sensor.hbc_battery_fleet_wear_cost`).
- **Self-test per type.** One line per battery with the checks its type needs, and a hint when a slot that is *Not used* looks like a battery (Marstek entities or `hbc_bN_src_*` sensors found). Phase detection skips *Measure only* batteries and batteries HBC+ does not control.
- **History for strategy replay.** HBC+ keeps one row per quarter and one row per change of the settings, so the replay can play the past again with another strategy and show what it would have saved. See [History for strategy replay](#history-for-strategy-replay).
- **Strategy replay.** The *Replay* card on the *History* view replays a period with *Price* and *Schedule*, next to what was measured and the costs without a battery, and shows the model error. Price and Schedule now call shared planners (new tab *HBC+ Library*), the same as the replay. See [Strategy replay](#strategy-replay).
- **Next quarter.** Under *Now* on the Overview (Dashboard mode, *Controller* on *HBC+*), the *Next quarter* tile shows the strategy for the next quarter, from what time, and why: the Schedule period (or *outside the periods*), the price class under Price, or *HELIOS plan* (`sensor.hbc_next_quarter_strategy`). A hold by the Strategy arbiter and the price guard are not foreseen.
- **One Overview instead of tabs.** The dashboard has the layout of v1.4.1: everything besides the Overview is a sub-view, one tap away with the tiles under *Settings & details*, with an arrow at the top left to go back. The *Info & guides* badge shows or hides the guides on the Overview, calibration is on *Batteries*, the phase test on *Phase guard*, and *History* opens from *Savings*. See [Dashboard](#dashboard).
- **New names.** The batteries are **B1–B6** everywhere (logs, dashboards, notifications; were M1–M6). Master mode *Marstek control* is now *Firmware control*. The helpers got neutral names: see the table in [Updating from v1.3](#updating-from-v13).

### Updating from v1.3

v2.0 renames helpers, so do these steps in this order. Your v1.3 values stay readable as *"(v1.x)"* helpers for one release, so the migration can copy them.

1. **Back up** as in [Step 1](#step-1--back-up).
2. **Put HBC+ on *Full stop*** and leave Master mode as it is.
3. **Packages:** delete the folder `packages/hbc_plus/` and copy the new one in its place, as in [Updating HBC+](#updating-hbc) (keep `hbc_plus/batteries/` if you have one). Keep `hbc_config.yaml`. *Check configuration* and restart HA.
4. **Migration, dry run first.** A minute after the restart HBC+ runs the migration as a dry run and shows the result as a notification (after every restart, until you have migrated; a fresh v2.0 install, with no v1.x settings, skips it). You can also run it yourself: *Developer tools* → *Actions* → *HBC+ v2.0 migration (dry run first)* with *apply* off. The notification lists what it will copy: Master mode, a type per slot (*Marstek Venus E (Modbus)* when the battery comes from the Modbus integration, otherwise *Marstek Venus E (RS-485)*, for slots up to your old battery count, *Not used* after), the cutoffs and the phase map. Check it, then run it again with *apply* on.
5. **Marstek device names.** Each Marstek slot reads the entities of its device prefix in `input_text.hbc_bN_device`; empty means `marstek_mN`, as in v1.x. Only if your Marstek entities have another name, fill it in under the battery's settings (*B1 settings* …).
6. **Flows:** delete every tab whose name starts with *HBC+*, import `node-red/hbc-plus-all-flows.json` and deploy, as in [Updating HBC+](#updating-hbc).
7. **Dashboard:** update **apexcharts-card** to 2.3 or newer in the Marketplace, then paste `dashboards/hbc_plus.yaml` (or `hbc_plus.nl.yaml`) again.
8. **Run the self-test** (*Batteries* → *Calibration & phase test* → *Measure phases*), then pick your strategy again.
9. **Do you use strategy requests over MQTT (`hbc/arbiter/request`)?** They are off by default since v1.3.2. Coming from v1.3.0 or v1.3.1, switch on *Allow MQTT requests* on the *Settings* view, or HBC+ refuses them. Requests from Home Assistant itself keep working.
10. **Your own automations and other projects.** Anything that reads the old names breaks. Replace them:

| v1.3 | v2.0 |
| --- | --- |
| `sensor.marstek_mN_battery_power`, `_battery_state_of_charge` (read by HBC+) | `sensor.hbc_bN_power` (now the AC side: size from `sensor.marstek_mN_ac_power`, sign from DC `_battery_power`; DC alone only as fallback), `sensor.hbc_bN_soc` (the Marstek entities themselves keep their names) |
| `input_select.marstek_master_battery_mode` (*Marstek control*) | `input_select.hbc_master_mode` (*Firmware control*) |
| `input_number.marstek_mN_charging_cutoff_capacity`, `_discharging_cutoff_capacity` | `input_number.hbc_bN_charging_cutoff`, `_discharging_cutoff` |
| `input_select.marstek_mN_phase` | `input_select.hbc_bN_phase` |
| `sensor.hbc_mN_usable_soc`, `sensor.hbc_mN_last_full` | `sensor.hbc_bN_usable_soc`, `sensor.hbc_bN_last_full` |
| `input_number.house_battery_count` (set by you) | `sensor.hbc_battery_count` (derived); the old helper follows it until v2.1 |
| Battery ids `M1`–`M6` in logs, MQTT and events | `B1`–`B6` |

HELIOS and Batterijplan read some of these names; use versions of them that support HBC+ v2.0. The *"(v1.x)"* helpers and `input_number.house_battery_count` are removed in v2.1.

## What's new in HBC+ v1.3

*Released 22 December 2026*

- **Six package files instead of sixteen.** The package files now sit in their own folder, `packages/hbc_plus/`: `hbc_control.yaml` (control loop, Strategy arbiter, heartbeat, notifications), `hbc_prices.yaml` (Grid Clock feed, price guard, Batterijplan), `hbc_deadline_charge.yaml`, `hbc_battery.yaml` (phase guard, self-test, calibration), `hbc_savings.yaml` (savings, load forecast) and `hbc_dashboard.yaml` (dashboard helpers, help). `hbc_config.yaml` stays in `packages/` and stays yours. An update replaces the whole `hbc_plus/` folder, so no old file stays behind; *HBC+ health* warns about one that does. Entity ids did not change.
- **F3 — One notification setting.** Every HBC+ notification goes through `script.hbc_notify`. Set where they go once, in *Notify targets* on the *Settings* view: one or more notify actions, comma-separated; empty means `notify.notify`. A *Send a test notification* button sits next to it. Before, you set it in six places.
- **F5 — Strategy requests from Home Assistant.** `script.hbc_strategy_hold` and `script.hbc_strategy_release` let automations and other projects hold a strategy through the Strategy arbiter, with a time-out, without Node-RED (see [Strategy requests from Home Assistant](#strategy-requests-from-home-assistant)). Also via MQTT (`hbc/arbiter/request`); active holds are shown on the Overview (`sensor.hbc_strategy_holds`).
- **F4 — Battery calibration.** A battery that has not been full for 14 days is charged to 100 % once, in the cheapest block after midnight, with Charge Deadline; its charge cutoff goes to 100 % for that night and back afterwards (see [Battery calibration](#battery-calibration)). On by default (*Auto*).
- **F1 — Savings.** A new *Savings* view: what your energy cost with the batteries compared with without them, per day, month and year, split into stored PV and charging from the grid (see [Savings and round-trip efficiency](#savings-and-round-trip-efficiency)).
- **Dashboard.** A new layout (`packages/hbc_plus/hbc_dashboard.yaml`, new): seven views (Overview, Batteries, PID Control, Phase guard, Savings, Settings, Logging). The Overview holds what the *Prices*, *Charge & Sell* and *Timed & Dynamic* views did. You choose in two steps: **Control mode** (*Manual*, *Schedule*, *Price* or *External*, with *HELIOS* or *Batterijplan*) and, with *Manual*, the mode (*Self-consumption*, *Solar only*, *Charge*, …). Every view shows the badges *Health*, *Controller* (who decides now: HBC+, Battery, Manual, Batterijplan or HELIOS), *Control mode*, *Strategy* (what runs now, in friendly words) and *Time*. *Dashboard mode*, on after every restart, shows only the essentials; with it off, the badges *Batteries*, *Prices* and *Strategies* pick what the fourth column shows. Alerts are one line; tap one for the details. An *Override* line says when a hold, the EV stop trigger, the price guard or a phase overload runs another strategy than your choice. *Battery calibration* is on the Batteries view, *Notifications* on the Settings view, *Held by* on the Overview while a hold is active, and the price chart under *Pricing* has a legend: Cheap, Regular, Expensive (the current mark in bold), the negative-price colours when they occur, the current quarter and, with separate sell prices, the sell-price line. The strategy option *Self-test* is only for the setup self-test, so the dashboard does not offer it.
- **Dutch dashboard.** `dashboards/hbc_plus.nl.yaml` is the same dashboard in Dutch: same views, entities and URL. Paste it instead of `hbc_plus.yaml` if you prefer Dutch; mode and strategy names, and entity names from the packages, stay English.
- **Managed by HELIOS.** With control mode *External* (strategy *Helios*), the *Control mode* badge says *Helios* (the *Controller* badge stays *HBC+*), and under *External* a chart below *Price marks HELIOS uses* colours the coming quarters by the HELIOS strategy planned (`input_number.helios_optimizer_energy_plan`, attribute `plan`, `strategy`) in the HELIOS colours (NOM-A/B/Z as NOM, NOM-CS/CN/CZ as NOM-C, NOM-DZ as NOM-D; an unknown strategy is red), with a legend and the planned strategy in the tooltip; past quarters show the sub-strategy HELIOS really ran (Recorder history of `input_select.helios_optimizer_hbc_sub_strategy` while the strategy was *Helios*), other past quarters are dark grey (*Not steered*). Without a HELIOS plan the future bars show the normal price marks. Display only.
- **Clearer *HBC+ is not steering the batteries*.** When `sensor.p1_meter_power` is unavailable or has sent no new value for more than 5 minutes, the alert says so and points to the P1 meter and its integration (HBC+ only runs a control cycle on a P1 update), instead of *Check that Node-RED runs*. While HBC+ is not steering, *Managed by Batterijplan (Live)* and *Managed by HELIOS Optimizer (Live)* are hidden: neither steers then.
- **F2 — Measured round-trip efficiency.** `sensor.hbc_round_trip_efficiency` over 7 days, and a suggested *Minimum spread* you can take over with one button. Optionally Price pairs on what a kWh really earns after losses (*Price uses measured efficiency*, off by default).
- **F6 — Power setpoint for Charge and Sell.** A flow that calls *Charge* or *Sell* can pass a total power in `msg.power_setpoint`; the batteries then run at that power instead of their maximum, within the phase rules and the grid limit (see [Charge and Sell](#charge-and-sell)). For a HELIOS flow that runs the power Helios planned. Without a setpoint nothing changes.
- **F7 — Version check.** Every HBC+ tab now registers its HBC+ version, and the packages have `sensor.hbc_package_version`. *HBC+ health* compares them every 30 s: a tab of another version, a missing tab, or packages of another version give the warning *HBC+ version mismatch* (in `sensor.hbc_health`, so the dashboard alert shows it) and the attributes `version_ok` and `version_issues`. A mix of old and new flows used to look fine and fail in odd ways, for example an old Dynamic tab that found no prices.
- **F8 — Setup self-test.** One button on the *Batteries* view checks the setup (P1, battery entities, master mode, heartbeat, Node-RED, price sensor, notify targets) and measures per battery on which phase it is connected. A measured phase that differs from the phase map is shown, and applied only when you press *Apply phase map* (see [Setup self-test](#setup-self-test)).
- **F9 — Load forecast.** HBC+ learns how much the house uses per quarter (working days and weekend days apart) and forecasts the next 24 hours. Optionally Price charges only what the expensive quarters need, from the cheapest quarters before them (*Price uses load forecast*, off by default; see [Load forecast](#load-forecast)).
- **F10 — Steered by Batterijplan.** When Batterijplan (Live) steers Price, the dashboard says so: the *Control mode* badge, a *Managed by Batterijplan (Live)* line with its action, and the price chart coloured by its plan (see [Steered by Batterijplan](#steered-by-batterijplan)). You switch Batterijplan *Live* on and off in HBC+: control mode *External* (the tile was called *HELIOS*), then *HELIOS* or *Batterijplan*. The indicator is in `hbc_prices.yaml`; without Batterijplan nothing changes.
- **Update check.** When GitHub has a newer HBC+ release than your packages, the Overview shows *HBC+ vX.Y.Z is available* under *Status & control*, with your version and a link to the release notes. Home Assistant asks GitHub for the latest release when it starts and every 6 hours after that (`sensor.hbc_latest_version`); `binary_sensor.hbc_update_available` compares it with `sensor.hbc_package_version`. Only published releases count, not pre-releases. Nothing is sent but the request itself: no account, token or personal data. Without internet the notice simply stays away.
- **Version check per part.** Every package file now has its own version (`sensor.hbc_version_<file>`), and *HBC+ health* checks each of them against the flows: one old or missing package file gives *HBC+ version mismatch*, naming the file. The dashboard checks itself: when it is of another release than your packages and flows, the Overview shows *Dashboard vX does not match HBC+ vY* under *Status & control*. The new *Software versions* box on the Settings view (*Show details*) lists every part and its version, with a part of another release in red. `sensor.hbc_package_version` is now the newest version installed (see [Updating HBC+](#updating-hbc)). The *Software versions* details also list the five Marketplace items HBC+ needs (Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row, browser_mod) with the installed and the latest version; a missing one is listed in the *Software versions* status box (`sensor.hbc_marketplace`). Under *Apps* they also show whether MQTT is set up and connected and whether Node-RED runs, and, with the Supervisor, the version of the Mosquitto broker and Node-RED apps; the *Software versions* status box warns when MQTT or Node-RED does not work (`sensor.hbc_apps`).
- **Strategy & Control heading.** Under *Status & control* on the Overview, the *Strategy & Control* heading opens a popup that says this part shows warnings, errors and information, and that you click an item for more details.
- **Newer versions of what HBC+ uses.** When a Marketplace item, the Mosquitto broker or Node-RED app, or Batterijplan or HELIOS has a newer version, *Status & control* on the Overview shows a blue line; tap it for the list (`sensor.hbc_component_updates`).
- **Charge Deadline follows Price and Schedule.** When Price runs Charge Deadline in its cheap periods, or a Schedule period is set to Charge deadline, *Window from* and *Ready by* fill themselves with the cheap hours or the period's *From* and *To*, and the dashboard hides them. A cheap block or period that runs past midnight (23:00–03:00) now stays one, so the plan paces over the whole night instead of trying to finish by 23:59 (see [Charge Deadline](#charge-deadline)).
- **Clearer problem alert.** The Overview alert *HBC+ keeps logging errors* shows how long ago the latest message was, a *Fix* line for known problems (a missing entity, a version mismatch, a failing Modbus write, a battery that ignores commands, a lost HA connection, a time-out), and turns blue with the time it clears once no new messages arrive. Before, it stayed red for 10 minutes after you fixed the cause. The fix is also in `sensor.hbc_health` (attribute `hint`) and in the notification.
- **Fix: lost connection to Home Assistant.** When Node-RED loses its connection to Home Assistant, every node that calls HA fails with `NoConnectionError`. That used to show as a stream of *Unhandled exception* errors, usually from *HBC+ Strategy Timed >> Render settings*, so the alert pointed at Timed. Now it is one warning, *No connection to Home Assistant since HH:MM*, once the connection has been down for 3 minutes (short drops, such as HA being busy for a moment, give no warning), repeated every 5 minutes while it lasts, with a *Fix* line: check the Home Assistant log and the Node-RED log around that time. HBC+ picks up again by itself once the connection is back. Schedule, Charge deadline and the PID settings skip their settings refresh while there is no connection and keep the last settings.
- **Fix: PID analysis graph.** On the PID Control view the *PID analysis* graph could show *Unable to load history: Invalid start_time*. It asked for only 90 s of history, and Home Assistant refuses a start time later than its own clock, so a phone or computer whose clock ran more than 90 s ahead of the HA server broke the graph. It now shows the last 6 minutes. Paste the dashboard again to get this fix.
- **Fix: Grid Clock under another name.** Every tariff source whose name starts with *Grid Clock* (*Grid Clock feed*, *Grid Clock BE*, …) now reads the Grid Clock feed. Before, such an older name gave no prices.
- **Fix: Node-RED step on a fresh install** (also in v1.2.1). The dashboard could keep showing *Step 3 — Setup Node-RED* after the flows were deployed, because Node-RED was not yet connected to Home Assistant 2 seconds after the first deploy. HBC+ now reports Node-RED as ready each time it connects to Home Assistant.
- **Fix: phase guard on Monitor no longer stops the batteries** (also in v1.2.2). A phase that stayed overloaded with the batteries part of the cause switched the strategy to *Full stop* on *Monitor* too, while Monitor promises to change nothing. That stopped the batteries during commissioning when a limit was set too low, for example with the car and the batteries charging together. On *Monitor* HBC+ now only notifies you what it would have done (*HBC+: phase overload (Monitor)*); *Full stop* only happens on *Enforce*. The note on the Phase guard view says so too.
- **Update notice per part.** Each release carries `versions.json`, the version of every part in it. Home Assistant reads it with the release check, so when a part is older than the latest release of your version line, for example one file of a patch release you did not copy, the Overview says *Not every part of HBC+ vX.Y.Z is installed* and lists the parts, the dashboard included. New: `sensor.hbc_release_manifest`, `sensor.hbc_outdated_parts`.
- **Market price for other flows.** With the tariff source *Grid Clock*, every entry of `marks` on `sensor.hbc_energy_prices_data` has `market` next to `price` (buy) and `sell`: the bare day-ahead price, from the feed's `spot`; `null` with any other source. New `sensor.hbc_energy_market_price_now`; the shared price fetch returns `data_all.market`. For flows such as HELIOS; Price itself does not use it (see [Buy and sell prices](#buy-and-sell-prices)).
- **Fix: package failed to load.** Five packages each had their own `recorder: exclude:`. Home Assistant allows that in one package only and refused `hbc_control.yaml` (*duplicate key 'exclude'*), so its helpers and sensors were missing. All exclusions are now in `hbc_control.yaml`. Have your own `recorder: exclude:` in `configuration.yaml`? See [Troubleshooting](#troubleshooting).
- **Follow month peak.** For a capacity tariff: once this month's 15-minute import peak is more than a set bandwidth above the import limit, HBC+ raises the limit to that peak for the rest of the month, so the batteries stop spending energy on a peak that is already billed; on the 1st your own limit comes back. Off by default, on the Phase guard view under *Grid power import limit* (see [Advanced settings](#advanced-settings)). Needs `sensor.p1_meter_peak_demand_current_month` (a HomeWizard P1 has it; other meters: option C in `hbc_config.yaml`).
- **Quarter budget (CAPTAR).** For the Flemish capacity tariff: *Limit type* *Quarter budget* keeps the average import of every 15-minute quarter within the import limit instead of every instant, so short peaks pass when the quarter can absorb them and Charge uses what the quarter has left. On by default when your Grid Clock grid operator is Fluvius (see [Advanced settings](#advanced-settings)).
- **Info popups with a guide link.** Tapping a grey heading on the dashboard opens a popup with a short explanation, and every popup ends with a link to the matching section of this guide. Needs **browser_mod** from Marketplace (see [Before you start](#before-you-start--install-from-marketplace)).
- **Controller buttons renamed.** The *Controller* row on the Overview now says **HBC+**, **Battery** (*Marstek control*) and **Manual** (*Manual control*), and the *Controller* badge says the same: *Battery* or *Manual* when the firmware decides (it said *Marstek*). Badge and button share an icon: a steering wheel for *HBC+*, a battery with arrows for *Battery*, a pointing hand for *Manual*, a battery with a clock for *Batterijplan* and a robot for *HELIOS*.
- **Usable SoC.** Every SoC HBC+ shows or asks for is now usable SoC: 0 % at the discharging cutoff of a battery (the reserve it keeps), 100 % at its charging cutoff. That goes for the battery cards on the Overview when switched to *Usable SoC* (they show the battery's own SoC by default, see below), *Battery remaining energy* (*02:10 hours (2.25 kWh · 50%)*), the *Charge* and *Sell* status boxes, and the fields *Charge until SoC*, *Sell until SoC* and *Deadline target SoC*, which Node-RED now compares with the usable SoC of all batteries (`sensor.hbc_battery_fleet_usable_soc`). Below the discharging cutoff the battery cards and *Battery remaining energy* show a negative percentage. *Sell until SoC* now runs 0–99 % (was 11–80 %), *Charge until SoC* and *Deadline target SoC* 1–100 % (were 15–100 %). See [Charge and Sell](#charge-and-sell); check your values when you update.
- **Battery SoC on the Overview.** The badge next to *Battery values* (Batteries column) switches the battery cards between the battery's own SoC as the Marstek reports it (*Battery SoC*, the default) and usable SoC (*Usable SoC*), `input_boolean.hbc_show_usable_soc`. Display only: HBC+ always works with usable SoC.
- **What runs now has a blue frame.** On the Overview the card of what runs now has the blue frame of a selected button: the price class of the current quarter (*Price*), the active period (*Schedule*, whose periods A–E and *Rest of the day* now each have their own card) and, in the *Strategies* column, the strategy that runs (with *Price*, *Schedule* or *External*). In *Dashboard mode* the *Strategies* column shows only that strategy; Self-consumption, Solar only, Zero import, Standby and Stop, which have no settings there, show as one blue card with a short explanation. The *Strategies* column now also shows with *External*. The *Schedule* status box has the period labels in bold and their modes in grey.
- **Status boxes everywhere.** Every section of the dashboard starts with a coloured box that says in words how it stands, with *label:* lines in bold and their values in grey: the control modes (*Now: Regular quarter · Self-consumption*, the next cheap and expensive block), Charge, Charge Deadline and Sell (goal, what is left, what runs afterwards), the tariff source, PID Control, the grid limits and *Phase guard settings* on the Phase guard view, and on the Settings view *Setup*, *Software versions*, *Notifications*, *EV stop trigger* and *Price guard settings*. Rarely changed settings are folded (*Limits*, *Gains*, *Settings* per battery, …); unfolded details fold away again after 5 minutes.
- **A missing controller stops the batteries.** With control mode *External*, the *Control mode* badge names the chosen controller (*Helios* or *Batterijplan*). When Batterijplan is not installed or its *Live* stays off, HBC+ runs *Full stop* until Batterijplan can steer (`binary_sensor.hbc_batterijplan_issue`); when HELIOS has no usable plan (not installed, no or an unknown sub-strategy, or nothing written for more than 45 minutes: `binary_sensor.hbc_helios_plan_ok` off), the *HBC+ Strategy Helios* tab runs *Full stop* until HELIOS writes a new plan. The flow and the dashboard use that one sensor, so they always agree. The *Controller* badge then says *HBC+* and the chosen button has a red border (Batterijplan) or the Overview explains it (HELIOS). With both buttons off, HBC+ runs Price on its own and the *Control mode* badge says *Price*.
- **HELIOS strategy flow is part of HBC+.** The tab *HBC+ Strategy Helios* (`02 strategy-helios (HBC+).json`) replaces the HELIOS placeholder and is in `hbc-plus-all-flows.json` and the version check like every HBC+ tab.
- **Units.** Prices are in `ct/kWh` and price differences in `ct` (were `cents/kWh` and `cents`). Home Assistant starts new long-term statistics for the price sensors whose unit changed.
- **Release zip.** From v1.3 a release has **hbc-plus-vX.Y.Z.zip** under *Assets*, with only what you install (see [Installation](#installation)).

### Updating from v1.2

1. **Back up** as in [Step 1](#step-1--back-up).
2. **Packages:** v1.3 has six package files, in a folder of their own: `packages/hbc_plus/`. Delete every HBC+ package file of v1.2 from your HA `packages/` folder (`hbc_control.yaml`, `hbc_deadline_charge.yaml`, `hbc_heartbeat.yaml`, `hbc_phase_guard.yaml`, `hbc_gridclock.yaml`, `hbc_price_guard.yaml`), but **keep `hbc_config.yaml`**: that one is yours. Then copy the folder `hbc_plus/` into your HA `packages/` folder. An old file left next to the new ones gives duplicate keys and *Setup of package … failed* in the configuration check; *HBC+ health* then names it (*old package file: delete it*). New in v1.3: notifications, battery calibration, savings, the setup self-test, the load forecast, the Batterijplan indicator and the dashboard helpers; each file carries its own version. *Check configuration* and restart HA. Your settings stay: the entity ids did not change.
3. **Flows:** delete every tab whose name starts with *HBC+*, import `node-red/hbc-plus-all-flows.json` and deploy, as in [Updating HBC+](#updating-hbc). New tab *HBC+ Self-test v2.0.0*; the Strategy arbiter knows the requester `selftest` (priority 90).
4. **Dashboard:** make it *Admin only* (see [Step 4](#step-4--dashboard)), install **fold-entity-row** and **browser_mod** from Marketplace (see [Before you start](#before-you-start--install-from-marketplace); browser_mod also needs a restart and *Add integration* → *Browser Mod*) and reload the browser, then paste `dashboards/hbc_plus.yaml` again in the raw configuration editor. The layout is new (see [Dashboard](#dashboard)); your strategy carries over as control mode and mode. *Dashboard mode* is on after every restart: switch it off with its badge to see all settings.
5. **Notifications:** had you set your own notify action (for example `notify.mobile_app_<phone>`)? Put it in *Notify targets* on the *Settings* view and press *Send a test notification*.
6. **Run the self-test** once: *Batteries* → *Battery phase test* → *Measure phases* (it runs the setup check of the *Settings* view first).
7. **Check your SoC targets.** *Charge until SoC*, *Sell until SoC* and *Deadline target SoC* are now usable SoC (0 % at the discharging cutoff, 100 % at the charging cutoff). Convert an old value with (old − discharging cutoff) ÷ (charging cutoff − discharging cutoff) × 100: with cutoffs 11–100 %, an old 30 % becomes 21 %.

## What's new in HBC+ v1.2

*20 November 2026*

v1.2 prepares HBC+ for the end of Dutch net metering on 1 January 2027: from then on an exported kWh earns less than an imported kWh costs.

- **F6 — Grid Clock feed.** The *Tariff data source* *Grid Clock* now reads all-in buy and sell prices per quarter for your own supplier from a public feed, without a token (see [Grid Clock feed](#grid-clock-feed)).
- **F7 — Buy and sell prices.** Every quarter carries a sell price next to the buy price; Dynamic values *Sell* at the sell price; new `sensor.hbc_energy_export_price_now` and a sell line in the chart (see [Buy and sell prices](#buy-and-sell-prices)).
- **Grid Clock integration no longer needed.** The option *Grid Clock* no longer reads the Grid Clock integration; it uses the Grid Clock feed instead.
- **F8 — Price guard.** Stops exporting and charges instead while prices are negative, with signals for a PV limiter (see [Price guard](#price-guard)).
- **New dashboard layout.** Nine views in the order you use them: Overview, Prices, Charge & Sell, Timed & Dynamic, Phase guard, PID Control, Batteries, Settings and Logging (see [Dashboard](#dashboard)). The view addresses stay the same, so links and bookmarks keep working.
- **Logo.** HBC+ has a logo, in the dashboard header and at the top of the README. Copy `www/hbc-plus/` into your HA `www/` folder (see [Step 2](#step-2--home-assistant-packages)); all logo files are in `assets/logo/`.
- **v1.2.2 — Phase guard on Monitor no longer stops the batteries.** A phase that stayed overloaded with the batteries part of the cause switched the strategy to *Full stop* on *Monitor* too, while Monitor promises to change nothing. On *Monitor* HBC+ now only notifies you what it would have done (*HBC+: phase overload (Monitor)*); *Full stop* only happens on *Enforce*. To update from v1.2.1: copy `packages/hbc_phase_guard.yaml` again, restart HA and paste the dashboard again; the flows are unchanged.

With default settings v1.2 behaves exactly like v1.1. Checked offline: with sell = buy, Dynamic gives identical marks, strategy and spreads in 96 price lists, and with the guard Off the strategy choice is identical for every strategy.

### Updating from v1.1

1. **Back up** as in [Step 1](#step-1--back-up).
2. **Packages:** copy all files from `packages/` except `hbc_config.yaml` (that one is yours). Two are new (`hbc_gridclock.yaml`, `hbc_price_guard.yaml`); `hbc_control.yaml` changed. New: copy `www/hbc-plus/` into your HA `www/` folder (the logo in the dashboard header). *Check configuration* and restart HA.
3. **Flows:** delete every tab whose name starts with *HBC+*, import `node-red/hbc-plus-all-flows.json` and deploy, as in [Updating HBC+](#updating-hbc).
4. **Dashboard:** paste `dashboards/hbc_plus.yaml` again in the raw configuration editor. The views are new (see [Dashboard](#dashboard)); your settings stay.
5. **Used *Grid Clock* as tariff source?** It stays selected and now reads the Grid Clock feed. Choose your supplier. The Grid Clock integration is no longer needed.
6. **Optional:** choose *Grid Clock* and your supplier, and run the price guard in *Monitor* first.

## What's new in HBC+ v1.1

*16 November 2026*

v1.1 makes HBC+ safer when something goes wrong: the heartbeat now proves that control works, errors are always visible, and Home Assistant steps in when the batteries overload a phase. It also tightens security, lightens the load on Home Assistant, makes the dashboard links consistent and corrects how to update the flows. No settings were added or renamed, so yours stay as they are.

**Safety and robustness** (in full under [Improvements in HBC+](#improvements-in-hbc)):

- **R5, R6** — the heartbeat fallback can no longer be undone, and the heartbeat only follows a good control cycle.
- **R7** — one unavailable battery value no longer stops every battery; every setpoint is checked before it is written.
- **R8** — warnings and errors always reach the Node-RED log and the new `sensor.hbc_health`, which raises an alert.
- **R9** — on *Enforce*, an error in the phase guard falls back to one battery per phase instead of no phase rules.
- **R10** — Home Assistant switches to *Full stop* when the batteries keep a phase overloaded.
- **R11, R12** — a battery that keeps ignoring commands is reported; fixes for the Charge and Sell thresholds, the logger and the link-call timeouts; `node-red-node-smooth` is no longer needed.

**Security.** **S1** — the heartbeat is judged by the time Home Assistant received it. **S2** — a notification when a phase guard safety setting changes. **S3** — test buttons removed from the live flows. The new section [Securing your setup](#securing-your-setup) explains how to keep the Node-RED editor, MQTT and the dashboard closed to others.

**Performance.** **P5** — busy phase sensors out of the HA database. **P6** — the output failsafe warns once instead of every tick. **P7** — a lighter control loop. **P8** — Dynamic recalculates once, 3 s after the last setting change.

**Dashboard.** Every button that opens another view now links to `/home-battery-control-plus/<view>`, and every view has a fixed path (`self-consumption`, `charge-sell`, `timed-dynamic`, `phases`, `problem-solver`, `advanced-settings`). Before, the links used view numbers, which change when a view is added, and two different dashboard addresses. The warnings *No energy prices* and *Dynamic strategy: Full Stop* opened *Self-consumption*; they now open *Timed/Dynamic*, where the tariff source is set.

**Flows.** Every tab name ends in v1.1. Several tabs were tidied up and Charge and Sell lost a junction they did not need, without any change in behaviour. The *How this flow works* texts of Dynamic, Start, Full stop and Self-consumption were brought up to date.

**Updating.** Node-RED cannot replace a flow tab on import: it skips a flow that already exists, or imports a copy. [Updating HBC+](#updating-hbc) therefore now deletes the old HBC+ tabs before the import.

### Updating from v1.0

1. **Back up** as in [Step 1](#step-1--back-up).
2. **Packages:** copy all files from `packages/` over the old ones, except `hbc_config.yaml` (that one is yours); `hbc_control.yaml`, `hbc_heartbeat.yaml` and `hbc_phase_guard.yaml` changed. *Check configuration* and restart HA.
3. **Notifications:** three new automations send a notification: errors in the control loop, a changed safety setting, and *Full stop* after a phase overload. Since v1.3 they go through `script.hbc_notify` (see [Step 6](#step-6--first-start)).
4. **Flows:** delete every tab whose name starts with *HBC+*, import `node-red/hbc-plus-all-flows.json` and deploy, as in [Updating HBC+](#updating-hbc). The HELIOS strategy flow is now one of these HBC+ tabs (*HBC+ Strategy Helios*): did you run a HELIOS flow in a tab of its own, delete it too, so there is only one link in *Helios*.
5. **Palette:** `node-red-node-smooth` is no longer used; you can remove it under *Manage palette*.
6. **Dashboard:** paste `dashboards/hbc_plus.yaml` again in the raw configuration editor. Its links need the dashboard URL `home-battery-control-plus` (see [Step 4](#step-4--dashboard)). Does the address bar show another URL for your dashboard? A URL cannot be changed afterwards, so add a new dashboard named *Home Battery Control Plus*, paste the YAML there, and delete the old one.

## Improvements in HBC+

Besides the phase guard, HBC+ contains the changes below: B1–B8, R1–R4, P1–P4, F1–F5 and E1–E4 came with v1.0, R5–R12, S1–S3 and P5–P8 with v1.1. Eight fix bugs, twelve make the system more robust, eight make the control loop faster or lighter on Modbus and the HA database, five are features, and three tighten security. All of it runs in practice on a three-battery setup (two over RS485, one over Modbus TCP).

| # | Change | Where | Type |
| --- | --- | --- | --- |
| B1 | No `initial: 0` on the five total helpers | `hbc_control.yaml` | Bug fix |
| B2 | Battery power template reads the real entity id | `hbc_control.yaml` | Bug fix |
| B3 | Dynamic price cache tied to the data source | Dynamic – *Cache check* | Bug fix |
| B4 | Dynamic cache refetches until tomorrow is in | Dynamic – *Cache check* | Bug fix |
| B5 | "Now" bar in the price chart based on start/end | Dashboard | Bug fix |
| B6 | Price chart redraws on a source change | Dashboard + template sensor | Bug fix |
| B7 | Debug board shows the trace again | Start – *Set Batteries* | Bug fix |
| B8 | Dynamic *User input* listens to the sub-strategy choices | Dynamic – *User input* | Bug fix |
| R1 | *Batteries (totals)* never sends NaN to HA | Start – *Batteries (totals)* | Robustness |
| R2 | One consistent HA server node in every file | All flows | Robustness |
| R3 | Price fetch failure: last valid prices kept, baseline fallback, alert | Dynamic + `hbc_control.yaml` + dashboard | Robustness |
| R4 | Price sensor can be pinned | Dynamic – *Data source settings* + helper | Robustness |
| R5 | Heartbeat fallback no longer undone by the Master Switch | Master Switch + `hbc_control.yaml` | Robustness |
| R6 | Heartbeat only after a good control cycle | Start – *HBC+ heartbeat*, *Set Batteries* | Robustness |
| R7 | One unavailable battery value no longer stops every battery | Start – *Batteries (totals)*, *Set Batteries*; Self-consumption – *Load distribution* | Robustness |
| R8 | Warnings and errors always logged, `sensor.hbc_health` with alert | Start, arbiter, Oscillation Guard, Phase monitor + `hbc_control.yaml` | Robustness |
| R9 | Fail-safe on *Enforce*: strict one-battery-per-phase rule after an error | Start – planner, guard, *Set Batteries* | Robustness |
| R10 | HA switches to *Full stop* when the batteries keep a phase overloaded | `hbc_battery.yaml` | Robustness |
| R11 | Warning when a battery keeps ignoring commands | Start – *Set Batteries* | Robustness |
| R12 | Charge/Sell thresholds, logger fallback, link-call timeouts, no *smooth* palette | Charge, Sell, all tabs | Robustness |
| S1 | Heartbeat judged by the time HA received it | `hbc_control.yaml` | Security |
| S2 | Notification when a phase guard safety setting changes | `hbc_battery.yaml` | Security |
| S3 | Test buttons removed from the live flows | Dynamic, Timed, Oscillation Guard | Security |
| P1 | *Read HA states (fast)*: one node instead of ~43 reads | Start | Performance |
| P2 | *PID step*: 13 nodes in one, cache for PID settings | Self-consumption | Performance |
| P3 | *Pick period*: fast path for Timed with settings cache | Timed | Performance |
| P4 | Fewer Modbus writes, in order per battery | Start – *Set Batteries* | Performance |
| P5 | Busy phase sensors out of the HA database, PID terms back in | `hbc_battery.yaml`, `hbc_control.yaml` | Performance |
| P6 | Output failsafe warns once instead of every tick | Self-consumption – *PID step* | Performance |
| P7 | *Trace* in JavaScript everywhere; one node writes the totals | Strategy tabs; Start – *Totals to HA (on change)* | Performance |
| P8 | Dynamic waits 3 s after the last setting change | Dynamic – *User input* | Performance |
| F1 | Feed-forward start for regulated charging | Charge – *Regulated power* | Feature |
| F2 | Grid Clock as Dynamic data source | Dynamic + selector | Feature |
| F3 | Charge Deadline strategy | Own tab + package | Feature |
| F4 | Control-loop heartbeat with fallback in HA | Start + package | Feature |
| F5 | Recorder exclusions for busy entities | Packages | Maintenance |
| E1–E4 | Strategy arbiter, Battery Oscillation Guard, Modbus TCP battery, P1 alias | Own tabs and packages | Extension |

### Bug fixes

**B1 — Total helpers reset to 0 after an HA restart.**

- *Problem:* the five total helpers (`house_battery_total_available_energy`, `_max_available_energy`, `_battery_power`, `_max_charge_power`, `_max_discharge_power`) had `initial: 0`. HA applies `initial` again on every restart. The flow writes these values through an *on change* filter, so static values such as the max energy were never rewritten and stayed at 0. Everything that divides by them broke; *Required average power to deadline*, for example, showed 0 W.
- *Fix:* `initial:` was removed from those five helpers, with a comment why. `house_target_grid_consumption_in_w` keeps its `initial: 0`.

**B2 — Battery power template read an entity that does not exist.**

- *Problem:* a template read `sensor.house_total_battery_power_in_w`, but the entity id comes from the sensor's `name:` (*House total battery power*) and is therefore `sensor.house_total_battery_power`. The `unique_id` does not set the entity id, so the template always read `unknown`.
- *Fix:* the template tries both ids and uses the first one with a value.

**B3 — Old prices stayed in use after a source change.**

- *Problem:* *Cache check* in Dynamic treated any cached price list as valid, whatever its source. After changing *Tariff data source*, the old source's prices were used until the next scheduled clear (00:01, 13:15 or 15:00), while the dashboard already showed the new source.
- *Fix:* *Cache data source* stores `data_source` with the cached data; *Cache check* compares it with `msg.dynamic.data_source` and drops the cache when they differ.

**B4 — No prices for tomorrow until 15:01.**

- *Problem:* a list fetched at 13:16, before day-ahead prices were published, was reused until the 15:01 or 00:01 clear. The Timed and Dynamic views then showed no prices for tomorrow although the source already had them.
- *Fix:* after 13:00, *Cache check* only counts a cache hit if `data_all.start + data_all.hours` reaches past midnight. Otherwise it refetches on every run until tomorrow is in. The node status then shows *Waiting for tomorrow (source)*.

**B5 — The "now" bar stuck on an old interval.**

- *Problem:* the price chart coloured the current interval from the stored `is_now` flag, which is only as fresh as the last sensor update.
- *Fix:* the chart's `data_generator` compares each interval's `start` and `end` with `Date.now()` when drawing; the marker follows the clock.

**B6 — The price chart did not redraw on a source change.**

- *Problem:* with `update_interval` set, apexcharts-card stops redrawing on state changes. A new source's prices only appeared after a browser refresh.
- *Fix:* `update_interval` is removed from the *Price intervals* card, and the trigger sensor `update_energy_prices` has an attribute `updated: "{{ now().isoformat() }}"` that changes every time. The card then redraws on a source change and on every 15-minute Dynamic run; the "now" bar moves along. The sensor is excluded from the recorder (F5), so this adds no database rows.

**B7 — The debug board showed a setpoint instead of the trace.**

- *Problem:* the awaited-write path forwards the last write message to the debug board. *Show on debug board* treats `msg.payload.data` as an override for its event data, so HA received the last setpoint (for example `{value: 1733}`) instead of the trace and log.
- *Fix:* the write messages carry the cycle's `strategy.trace` and `log`, and leftover `payload.data` is removed before the board update.

**B8 — Changing a Dynamic sub-strategy took up to 15 minutes.**

- *Problem:* the Dynamic trigger *User input* did not listen to the three sub-strategy choices. A change to *Regular period*, *Cheap periods* or *Expensive periods* only took effect at the next 15-minute run.
- *Fix:* `input_select.house_battery_strategy_dynamic_default`, `_cheapest` and `_expensive` are now in that trigger's entity list; a change takes effect within a few seconds (prices come from the cache).

### Robustness

**R1 — One unavailable battery value broke the totals.**

- *Problem:* *Batteries (totals)* summed `Number(battery.x)` for every battery. When one entity was `unavailable` or `unknown` (reconnect, Modbus hiccup, HA restart), the total became NaN. That reached HA as `null` and raised `HomeAssistantError: expected float at 'value'` every cycle; strategies comparing against these totals got NaN too, and comparisons with NaN are always false.
- *Fix:* a guard per battery and per value. A valid number is used and remembered; a missing value uses the last good one for up to 5 minutes; after that the battery counts as 0, because an offline battery delivers nothing. `msg.batteries` itself was left unchanged; since R7 the strategies get the held values too. The node status is green when all is OK, yellow while a value is held and red once a battery counts as 0. With valid data this gives exactly the same totals as before (14 test cases).

**R2 — The HA server node differed per file.**

- *Problem:* every flow file carries its own copy of server node `176d29a.6f648d6`, and the last file imported overwrites the live node. Importing one strategy file could therefore switch heartbeat and connection delay off.
- *Fix:* every HBC+ file carries the same server node (*HA System*) with *Expose to global context* on (needed for P1), heartbeat (30 s) and connection delay on.

**R3 — A failed price fetch went unnoticed and kept the last strategy.**

- *Problem:* when the tariff source delivered no prices, *Cache data source* threw away the cached list, *Determine dynamic strategy* returned without a new decision, and Dynamic kept running whatever it last chose, also *Charge* from the grid. Nothing told you.
- *Fix:* four layers.
  - *Last valid prices kept:* when a fetch fails and the cached list is from the same source and still covers the current interval, *Cache data source* passes that list on (`dynamic.stale = true`) and keeps it; the next run tries the source again.
  - *Fallback:* with no valid prices at all, Dynamic runs its baseline strategy (*Regular period*) instead of the last one.
  - *Alert:* `sensor.hbc_energy_prices_data` has a `status` attribute (`ok`, `stale`, `no_data`). `binary_sensor.hbc_price_data_missing` turns on with `no_data`; the dashboard shows a warning, and after 30 minutes the automation *HBC+: alert when the tariff source delivers no prices* creates a persistent notification and sends a notification (`script.hbc_notify`). The notification is dismissed when prices are back.
  - *Errors caught:* an error inside *API call to Data Source* goes through *Catch fetch errors* and *Fetch error* to *Cache data source*, so it is handled like a fetch without prices and a link call always gets a reply.

**R4 — The price sensor could be guessed wrong.**

- *Problem:* for EasyEnergy/EnergyZero, ENTSO-E, GE-Spot, Tibber and Nordpool (custom), Amber, Octopus, PVPC and Omie, *Data source settings* names no sensor, so the Cheapest Energy Hours macro auto-detects it. With two price integrations installed it can pick the wrong one.
- *Fix:* the optional helper `input_text.house_battery_strategy_dynamic_price_sensor` (set it in *Settings* → *Devices & services* → *Helpers*) pins the sensor, e.g. `sensor.nordpool_kwh_nl_eur_3_10_021`. It also overrides the built-in sensor for Nordpool and Tibber (core) and Frank Energie. Sources that pass their own list (Zonneplan, Grid Clock) ignore it. The status of *Data source settings* shows which sensor is used, *auto-detected*, or *not found* when the entity does not exist.

**R5 — The heartbeat fallback was undone within 5 minutes.**

- *Problem:* the fallback in `hbc_control.yaml` switched RS485 off but left the forcible charge/discharge command in the battery. The Master Switch flow re-applies *Full control* every 5 minutes and switched RS485 back on without looking at the heartbeat. The battery then resumed HBC's last command (for example discharging at 2500 W) with no control loop running. The fallback did not fire again, because `binary_sensor.hbc_heartbeat_stale` stayed on. A likely trigger: the P1 meter drops off Wi-Fi while Node-RED keeps running.
- *Fix:* two parts. The fallback first sets forcible *stop* on every battery it hands back, then anti-feed, then RS485 off; if RS485 is ever switched on again without HBC running, the battery stays stopped. And the periodic check of the Master Switch flow skips *Full control* while the heartbeat is stale (*Skip while HBC heartbeat is stale*); *HBC heartbeat back* re-applies the master mode as soon as the heartbeat is fresh again. A change of the master mode itself is always applied.

**R6 — The heartbeat only proved that P1 updates arrived.**

- *Problem:* the heartbeat was fed from every P1 tick, before the strategies and the writes. When a strategy failed on every tick, the link call timed out or every Modbus write failed, the heartbeat stayed fresh and the batteries kept their last command.
- *Fix:* the heartbeat is now fed at the end of a cycle, through the link *HBC+ cycle result*: from *Write latency* when a write cycle finished with at least one battery written without an error, and from *solutions present* when the strategy returned without setpoints (a deadband halt) and without an error. One unreachable battery alone does not stop the heartbeat, because the HA fallback cannot reach it either; its errors show up in `sensor.hbc_health` (R8). *Set Batteries* writes nothing to a battery whose RS485 is off (its firmware is in control); that cycle still counts as good, so after a fallback the heartbeat can come back and the Master Switch can hand the batteries back to HBC.

**R7 — One unavailable battery value could stop every battery.**

- *Problem:* R1 protected the totals, but not the per-battery values the strategies use. In *Load distribution*, one battery with an unavailable max power made the power still to assign NaN, and with it the setpoint of every battery after it. HA rejected all those writes on every tick, so the whole fleet kept its previous command, and the PID lost its integral term.
- *Fix:* three layers. *Batteries (totals)* now also writes the held value into `msg.batteries` (up to 5 minutes, as in R1), and a battery that still has no usable SoC or power limit after that gets limits of 0 W and `data_ok = false`: it is not driven, the phase planner does not pick it and *Load distribution* soft-stops it. *Load distribution* counts a limit or PID output that is not a number as 0 W. *Set Batteries*, which every write passes, checks each solution: the mode must be *stop*, *charge* or *discharge* and the power a number, otherwise the battery gets *stop*; the power is clamped to 0 … the battery's max. With valid data the result is the same as before (2000 random cases compared).

**R8 — Errors left no trace.**

- *Problem:* the HBC+ logger did nothing while *Insight mode* was off (it switches itself off after 5 minutes), also for errors. Node-RED does not log errors that a Catch node catches, and every HBC+ tab has one. Failing Modbus writes and strategy errors were therefore invisible.
- *Fix:* the logger always counts warnings and errors and writes them to the Node-RED log, the same message at most once a minute (with the number of repeats); *info* lines still need *Insight mode*. The Catch nodes of the Strategy arbiter, Battery Oscillation Guard and Phase monitor tabs hand their errors to the logger too. *HBC+ health* in the Start flow publishes `hbc/health` (retained JSON) to `sensor.hbc_health`: `ok`, `warning` (a warning or 1–2 errors in 10 minutes) or `error` (3 or more errors in 10 minutes), with the counts and the last error as attributes. The automation *HBC+: alert when the control loop keeps logging errors* in `hbc_control.yaml` creates a persistent notification and sends a notification (`script.hbc_notify`) when the status stays `error` for 5 minutes, and dismisses it when the status is `ok` again.

**R9 — On Enforce, an error in the phase guard removed the phase rules.**

- *Problem:* planner, guard and totals were fail-open: on an error they passed the message on unchanged, i.e. control without phase rules. On *Enforce* with two batteries on one phase, both could then run at full power (2 × 2500 W on a 3680 W battery circuit) until the error went away.
- *Fix:* on *Off* and *Monitor* an error still changes nothing. On *Enforce* it is now fail-safe: the planner and the guard mark the tick (`msg.phase_plus_failed`, `msg.phase_guard_failed`), and *Set Batteries*, the last step before every write, applies the strict rule the heartbeat fallback also uses: per shared phase only the lowest M-number may run, at most battery circuit − margin; the partner idles at 1 W. The rule needs only the phase map and the limits, not P1. It also applies when there is no plan at all on *Enforce*. Every correction is logged as a warning (Node-RED log and `sensor.hbc_health`).

**R10 — The overload alarms only raised an alarm.**

- *Problem:* `binary_sensor.hbc_phase_limit_exceeded` and `binary_sensor.hbc_phase_circuit_limit_exceeded` turned on after 10 s of overload, but nothing acted on them.
- *Fix:* the automation *HBC+: Full stop when a phase stays overloaded by the batteries* in `hbc_battery.yaml` sets the strategy to *Full stop* when one of them turns on and the batteries on that phase are part of the cause: above the battery circuit, or the phase above the grid fuse while the batteries push the same way (charging on import, discharging on export). A house load alone, with the batteries discharging, is not stopped: the batteries are helping. The Strategy arbiter treats the change as a manual choice, so HBC itself stops the batteries. If HBC is not running (heartbeat stale), HA also sets the batteries on that phase to RS485 *enable* + forcible *stop*. It writes to the logbook, creates a persistent notification and sends a notification (`script.hbc_notify`). It only acts in *Full control* with the guard on *Enforce*. On *Monitor* it changes nothing: it writes to the logbook and notifies you what it would have done (title *HBC+: phase overload (Monitor)*), so a limit set too low while commissioning does not stop the batteries. On *Off* it does nothing. Choose your strategy again once the cause is clear. Since v1.3.2, switching the guard to *Enforce* during an overload first gives the phase guard 20 seconds to solve it.

**R11 — A battery that ignored commands went unnoticed.**

- *Problem:* when a battery kept ignoring its commands (for example RS485 switched off in the Marstek app), *Set Batteries* rewrote mode and power every 20 s, for ever, without telling anyone.
- *Fix:* after 5 read-back rewrites in a row, *Set Batteries* logs a warning naming the battery and its read-back; it shows in the Node-RED log and `sensor.hbc_health`. A matching read-back resets the count.

**R12 — Smaller robustness fixes.**

- *Charge and Sell thresholds:* the checks `Number(x) === undefined` were never true, so an unavailable target helper gave NaN and the goal was never reached (charging or selling went on). The fallbacks now work (Charge: full energy or 100 %, Sell: 0 kWh or 11 %), the average SoC only counts batteries with valid data, and with no valid SoC at all the goal counts as reached. *Check if low* (Sell, SoC) compared with `msg.payload` and now uses the threshold itself (the same value). *Check if full* ignores a battery without data.
- *Logger fallback:* the 47 places that use the HBC+ logger fall back to a do-nothing function when it is not set yet, instead of throwing an error (for example right after a restart).
- *Link-call timeouts:* the control loop waits 1 s for a strategy; the link calls inside the strategies waited 3–30 s, which could never be used. They are now 1 s too, so a slow strategy fails in its own tab with a clear error. The price fetch and the Strategy arbiter calls, which run outside the control loop, keep 30 s.
- *Palette:* the two disabled *smooth* nodes and their helper writes are removed, so `node-red-node-smooth` is no longer needed.

### Security

**S1 — The heartbeat trusted the time inside the message.**

- *Problem:* `binary_sensor.hbc_heartbeat_stale` compared the time in the `hbc/heartbeat` message with HA's clock. One retained message with a time in the future, or a Node-RED clock running ahead, kept the fallback off for good; a Node-RED clock running behind made it fire for nothing.
- *Fix:* the sensor now uses the moment Home Assistant last *received* the heartbeat (`last_reported`). Stale means: nothing received for more than 5 minutes, or the sensor is unknown. Who may publish on `hbc/#` is up to your MQTT broker; see *Securing your setup*.

**S2 — Safety settings could change unnoticed.**

- *Problem:* guard mode, sharing, grid fuse, battery circuit, margin and the phase map are ordinary helpers. Any HA user, also a non-admin, and any automation can change them, for example set the guard to *Off*.
- *Fix:* the automation *HBC+: notify when a phase guard safety setting changes* in `hbc_battery.yaml` creates a persistent notification and sends a notification (`script.hbc_notify`) after every change, with the old and new value, who made it (the person linked to the HA user, or *an automation or script*) and the current settings. A burst of changes, such as the defaults script, gives one notification.

**S3 — Test buttons in the live flows.**

- *Problem:* a few inject nodes for testing were left in the live tabs: *TEST: simulate oscillation* (holds *Full stop* and sends a notification), *Test* in Dynamic (switches *Insight mode* on and clears the price cache), *Test* and *Fetch* in Dynamic (read a hard-coded Zonneplan sensor and fire `update_energy_prices`) and *Test* in Timed. One click in the editor changed live behaviour.
- *Fix:* removed, with the nodes that only they fed (17 nodes and the two Dynamic groups *Test area* and *All data*). *Restore now (end pause)* in the Oscillation Guard stays: it is a real operator button.

### Performance

On a busy Node-RED every extra node hop goes through the message queue again, and the Start flow regularly exceeded its 1 s link-call timeout. Every change below keeps the original logic and output, and falls back to the original nodes when the fast path cannot run.

**P1 — Read HA states (fast).** Was: about 43 *current state* nodes in a row (10 per battery + 13 settings), then *Mapping*. Now: one function reads everything from the HA states in global context and builds `msg.batteries` exactly as *Mapping* did. When the global states are missing (option off, HA not connected yet), output 2 sends the message through the original chain and the node shows yellow *fallback to old reads (reason) xN*. Requires *Expose to global context* on (R2).

**P2 — PID step in Self-consumption.** Was: 13 nodes in a row plus 7 reads of PID settings. Now: one *PID step* function; seven of the original bodies are copied verbatim, *Calculate corrections* differs only by the feed-forward block (F1). A template reads Kp, Ki, Kd, idle time, hysteresis and both damping values into flow context every 60 s, at start and whenever a helper changes; if the cache is older than 10 minutes, *PID step* reads straight from HA. Also: five *Max 1 per 10 s* delays before the writes to the PID helpers, and *Trace* is a function node instead of JSONata.

**P3 — Pick period in Timed.** Was: 20 reads, 5 config functions, 5 period switches and ~15 change and switch nodes. Now: one *Pick period* function with the same logic (periods A to E, the first matching window wins, a window may run past midnight, start = end is an empty period). It uses HA's time, so Node-RED's own timezone does not matter. *Timed settings cache* renders all period settings every 30 s and on every change; if the snapshot is older than 5 minutes, the old chain runs instead. Without a connection to Home Assistant the refresh is skipped (*HA connected?*) and the last snapshot stays in use.

**P4 — Fewer Modbus writes.** The write design stays (awaited writes, *Write limiter*, 30 s failsafe, *Collect completions*, *Write latency*). On top of it: the **mode** is written only when it changes, when the read-back differs for more than 20 s, or as a 60 s keep-alive (before, it was written every tick); for **power** only the register of the current mode is written, and nothing in `stop`; *Next write* runs the writes one by one per battery, power first, then mode. Tested with 13 simulated scenarios.

**P5 — The phase sensors filled the HA database.** The six `sensor.hbc_phase_lN_charge/discharge_headroom` sensors follow the P1 phase sensors, so with a meter that reports every second they wrote up to about 500,000 rows a day; the three `sensor.hbc_phase_lN_battery_power` sensors added more. The Phases view only shows their current value, so all nine are now excluded from the recorder (that also drops their long-term statistics, which nothing used). `input_number.house_battery_total_battery_power` is excluded too; `sensor.house_total_battery_power` keeps the history of total battery power. The other way round, the P, I and D terms (`input_number.house_battery_control_*_term`) are recorded again: the *PID analysis* graph on the Self-consumption view draws them, and Node-RED writes them at most once per 10 s.

**P6 — The output failsafe flooded the log.** *PID step* treated a real limit of 0 W (no room left on *Enforce*, or every battery offline for more than 5 minutes) as "unknown" and wrote *Output Failsafe is INACTIVE* on every tick. It now warns once per episode; the behaviour itself is unchanged.

**P7 — A lighter control loop.** The eight remaining *Trace* change nodes (Charge, Charge Deadline, Dynamic, Full stop, Helios, Partials, Sell, Timed) used JSONata on every tick; they are now the same JavaScript function Self-consumption already used (compared with the JSONata result in 40 cases). In the Start flow, *Totals to HA (on change)* replaces five *On change* nodes that each got a full copy of the tick message: it sends a small message to a helper only when its value changed, plus every 30 minutes as a refresh, so a helper no longer stays on an old value after an HA restart (see B1).

**P8 — Dynamic recalculated on every slider step.** Every change of a Dynamic setting re-ran the Cheapest Energy Hours price calculation in Home Assistant, so dragging a slider ran it many times. *wait 3 s after the last change* now runs it once, 3 seconds after the last change.

### Features

**F1 — Feed-forward start for regulated charging.** At the start of regulated charging, the PID reached the import limit only through the integrator, which took a minute or more with a small Ki. Now the power jumps straight to current battery power + (import limit − grid power) − 150 W, capped at the max charge power. That value is held for 10 s, then the PID takes over without a step (the integrator is pre-loaded with it). A pause of more than 30 s counts as a new session. Turn it off with `FF_ENABLED = false` in *Regulated power*.

**F2 — Grid Clock as Dynamic data source.** *Tariff data source* has Grid Clock options that read `sensor.grid_clock_<zone>_prices` from the Grid Clock integration (gridclock.eu); its `prices` attribute holds `startsAt` and `total` in ct/kWh. A `template_prefix` converts the list to `{start, price}` in EUR/kWh for the Cheapest Energy Hours macro. An HA automation in `hbc_config.yaml` refreshes the prices as soon as the Grid Clock default zone changes. Requires the Grid Clock integration.

**F3 — Charge Deadline strategy.** Charges to a target SoC or target energy before a deadline, preferring the cheapest windows from the Dynamic price list and topping up from the grid when PV falls short. It consists of the tab *HBC+ Strategy Charge Deadline*, the package `hbc_deadline_charge.yaml` and a dashboard section (goal, estimate, planned windows, follow-up strategy). *Charge Deadline* can also be chosen as main strategy, in the Timed list, as Dynamic *cheapest* and as the follow-up after *charge/sell goal reached*.

**F4 — Heartbeat with fallback in HA.** *HBC+ heartbeat (max every 60 s)* in the Start flow publishes to MQTT `hbc/heartbeat` (retained), which feeds `sensor.hbc_last_run`. When that sensor is older than 5 minutes while the master mode is *Full control*, an HA automation hands every Marstek back to its firmware (forcible stop, anti-feed, RS485 off) and sends a notification. When the heartbeat is fresh again, the master switch turns RS485 back on. Since R5 and R6 the heartbeat only follows a good control cycle, and the master switch no longer turns RS485 on while the heartbeat is stale. Without this, batteries keep their last setpoint when Node-RED stops. The fallback is phase-aware: on *Enforce*, only the battery with the lowest M-number on a shared phase goes back to firmware; its partner is first set to RS485 *enable* + forcible *stop*, so two batteries in firmware anti-feed can never overload one phase. Batteries alone on their phase or on *Own circuit*, and all batteries on *Off* / *Monitor*, are handed back as before. The automation also checks again 5 minutes after an HA restart, writes to the logbook and notifies through `script.hbc_notify`. Since v1.3.2 it reads back what the batteries did, tries once more for a battery that did not follow, and names each battery as confirmed or *NOT CONFIRMED*, with the likely cause. Battery types other than Marstek give no confirmation; the notification says so.

**F5 — Recorder exclusions.** `sensor.deadline_charged_at`, `sensor.deadline_window`, `sensor.deadline_cheap_blocks`, `sensor.deadline_goal_progress`, `sensor.hbc_energy_prices_data` and `input_number.house_battery_deadline_*_power` are not recorded: they re-render every minute or duplicate other statistics. `sensor.hbc_energy_prices_data` saves the most, because every 15-minute update would otherwise store the whole price list again.

### Extensions

| # | Part | What it does |
| --- | --- | --- |
| E1 | *Strategy arbiter* + `hbc_control.yaml` | Only writer of `input_select.house_battery_strategy`; arbitrates between your own choice, flows of your own (such as a PV limiter) and the Oscillation Guard (see *Functionality*) |
| E2 | *Battery Oscillation Guard* | Detects charge/discharge waves and holds *Full stop* through the arbiter; thresholds in the tab's environment variables, notification through the *Notify phone* node |
| E3 | Marstek over Modbus TCP | A battery over Modbus TCP works with HBC+ unchanged, as long as its entities follow the `marstek_mN_*` pattern |
| E4 | P1 alias disabled in `hbc_config.yaml` | Not needed when your meter already provides `sensor.p1_meter_power` (e.g. HomeWizard); enable it for another meter |

### Known open points

1. **`value_conversion` only reaches *Convert price*.** The macro ranks prices in the source's own unit; Zonneplan therefore converts inside `template_prefix`.

## Requirements

HBC+ is a complete, standalone installation: every package, flow and the dashboard is in this repository. You only need the components below.

- **Home Assistant**: Packages enabled (`homeassistant: packages: !include_dir_named packages`). All HBC+ helpers come as packages.
- **Node-RED**: Add-on or standalone, with `node-red-contrib-home-assistant-websocket` 0.80 or newer. Runs the control loop.
- **Node-RED palette**: `node-red-contrib-time-range-switch`. Used by the Timed tab (fallback path).
- **MQTT**: MQTT integration in HA with a broker. Used for the phase monitor status (`hbc/phase/*`), the HBC+ heartbeat (`hbc/heartbeat`) and HBC+ health (`hbc/health`).
- **Batteries**: Marstek Venus E, up to 6, entities named `marstek_mN_*` (RS485 or Modbus TCP). HBC+ reads SoC, power, limits and RS485 mode per battery. Other brands: some 40 batteries by name through HomePower's drivers in `custom_components/hbc_plus_drivers` (see [HomePower battery drivers](#homepower-battery-drivers)), any other as *Generic* (`sensor.hbc_bN_src_*` and `script.hbc_bN_set`, your own or a bridge package from `examples/batteries/`), or *Measure only*.
- **Grid meter**: Total power `sensor.p1_meter_power` **and** per-phase power `sensor.p1_meter_power_phase_1` … `_3`, positive on import. The fuse room is computed per phase from P1.
- **Dashboard URL**: `home-battery-control-plus`. The buttons that open other views link to that address; the dashboard name itself does not matter (see [Step 4](#step-4--dashboard)).
- **Dashboard**: `custom:apexcharts-card` (2.3 or newer), `card-mod`, `custom:fold-entity-row` and `browser_mod` (all Marketplace). apexcharts-card draws the price and history charts; card-mod styles the dashboard (chart frames, the *Health* badge border); fold-entity-row folds the *Details* under *Tariff data source* (with Grid Clock: zone, supplier and grid operator); browser_mod opens the info popups behind the grey headings.
- **Prices**: [Cheapest Energy Hours](https://github.com/TheFes/cheapest-energy-hours) macro (Marketplace) and a price integration. Needed for Price and Charge Deadline.
- **Optional**: a solar forecast (for example Forecast.Solar or Solcast) for the Charge goal *solar forecast* and the sun check of the [battery calibration](#battery-calibration); the Workday integration (`binary_sensor.workday_sensor`), so the [load forecast](#load-forecast) counts a public holiday as a weekend day; a month-peak sensor `sensor.p1_meter_peak_demand_current_month` for *Follow month peak* (see [Advanced settings](#advanced-settings)).

Sign conventions must match: `sensor.hbc_bN_power` is positive while **charging** (for Marstek the driver takes the size from `sensor.marstek_mN_ac_power` and the sign from `sensor.marstek_mN_battery_power`, positive while charging), `sensor.p1_meter_power_phase_N` is positive on **import**. If your meter uses the opposite sign, fix it with a template sensor before installing, or the fuse room is computed wrongly.

Both limits default to 16 A per phase (3680 W): the main (grid) fuse and the battery circuit, the group the batteries of one phase share. Set your own values after installation (for example a 3 × 32 A connection ≈ 7360 W with the batteries on a 16 A group per phase ≈ 3680 W).

## Installation

Download the latest release from the [Releases page](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest): under *Assets*, choose **hbc-plus-vX.Y.Z.zip** and unzip it. It holds only what you install; *Source code (zip)* holds the whole repository, maintainer tools included (releases before v1.3 only have *Source code*). Each release is a tested version; the files on the repository's main page (*Code* → *Download ZIP*) can include work that is not released yet. Installation takes about 30 minutes and changes nothing about how the batteries behave until you switch the guard to *Enforce*.

New to Home Assistant or Node-RED? [HBC+ for dummies](hbc-plus-for-dummies.en.md) walks through the same steps in plain words.

Pick your route:

- **New installation** — no HBC or HBC+ yet: follow [New installation](#new-installation) below.
- **Migrating from HBC** (House Battery Control by CodeBob): follow [Migrating from HBC](#migrating-from-hbc); your settings carry over.
- **Updating HBC+** (for example v1.2 → v1.3): follow [Updating HBC+](#updating-hbc) and the release notes of the new version.

### Where the files go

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
│       └── hbc_savings.yaml          savings, efficiency, load forecast
└── www/
    └── hbc-plus/
        └── hbc-plus-dashboard.svg    dashboard logo, served as /local/hbc-plus/…

Node-RED    import node-red/hbc-plus-all-flows.json (19 tabs, all named "HBC+ … v2.0.0")
Dashboard   paste dashboards/hbc_plus.yaml (Dutch: hbc_plus.nl.yaml), URL home-battery-control-plus
```

Home Assistant reads packages in subfolders too (`!include_dir_named` looks in every folder under `packages/`), so the six files work from `packages/hbc_plus/`. Do not put a second copy of an HBC+ file anywhere else under `packages/`: two files with the same name or the same ids are refused.

### New installation

The steps at a glance; each links to its details below.

1. **Marketplace:** install Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row and browser_mod, restart Home Assistant, add the *Browser Mod* integration and reload the browser ([Before you start](#before-you-start--install-from-marketplace)).
2. **Back up** Home Assistant and Node-RED ([Step 1](#step-1--back-up)).
3. **Packages:** check the `packages:` line in `configuration.yaml`, copy `packages/hbc_plus/` and `packages/hbc_config.yaml` into your HA `packages/` folder and `www/hbc-plus/` into your HA `www/` folder, set your P1 sensor names in `hbc_config.yaml` if they differ, check the configuration, restart, and run *HBC+ phase guard: apply defaults* ([Step 2](#step-2--home-assistant-packages)).
4. **Node-RED:** import `node-red/hbc-plus-all-flows.json`, check *Expose to global context*, deploy ([Step 3](#step-3--node-red-flows)).
5. **Dashboard:** new dashboard with URL `home-battery-control-plus`, paste `dashboards/hbc_plus.yaml`, make it *Admin only* ([Step 4](#step-4--dashboard)).
6. **Phase map and fuses** ([Step 5](#step-5--set-your-phase-map-and-fuse)).
7. **First start:** the *Setup* checklist, notifications, the self-test, then *Full control* ([Step 6](#step-6--first-start)).
8. **Commission:** phase guard on *Monitor* for a few days, then *Enforce* ([Commissioning](#commissioning-from-monitor-to-enforce)).

### Before you start — install from Marketplace

Install these five from Marketplace (*Marketplace* → search → *Download*) before Step 1. Without them Price and Charge Deadline get no price periods and the price chart on the Overview stays empty.

1. **Cheapest Energy Hours** ([TheFes/cheapest-energy-hours](https://github.com/TheFes/cheapest-energy-hours)), type *Template*: the macro Price and Charge Deadline use to find the cheap and expensive periods. Restart Home Assistant afterwards, so it loads the macro.
2. **card-mod** ([thomasloven/lovelace-card-mod](https://github.com/thomasloven/lovelace-card-mod)), type *Dashboard*: styles the dashboard, such as the frames around the charts and the green or red border of the *Health* badge.
3. **apexcharts-card** ([RomRider/apexcharts-card](https://github.com/RomRider/apexcharts-card)), type *Dashboard*: draws the price and history charts. Version 2.3 or newer is required: on 2.2.x the price charts stay empty.
4. **fold-entity-row** ([thomasloven/lovelace-fold-entity-row](https://github.com/thomasloven/lovelace-fold-entity-row)), type *Dashboard*: folds the *Details* under *Tariff data source* on the Overview, where you choose the Grid Clock zone, supplier and grid operator.
5. **browser_mod** ([thomasloven/hass-browser_mod](https://github.com/thomasloven/hass-browser_mod)), type *Integration*: opens the info popup when you tap a grey heading on the dashboard (headings that open another view or a link keep doing that). After downloading, restart Home Assistant and add it under *Settings* → *Devices & services* → *Add integration* → *Browser Mod*.

After installing card-mod, apexcharts-card, fold-entity-row and browser_mod, reload the browser (in the Home Assistant app: close and reopen it), so the dashboard finds them.

### Step 1 — Back up

1. Node-RED: menu → *Export* → *All flows* → *Download*.
2. Home Assistant: make a full backup, or at least copy your `packages/` folder and dashboard YAML.
3. If you run an earlier version and changed one of its tabs in Node-RED since you last exported it, export that tab first: an update deletes the old HBC+ tabs (see [Updating HBC+](#updating-hbc)).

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

   Coming from HBC by CodeBob? Follow [Migrating from HBC](#migrating-from-hbc) instead: you keep your own config file. Updating HBC+? See [Updating HBC+](#updating-hbc).
3. Check that your P1 sensor names match (`sensor.p1_meter_power`, `sensor.p1_meter_power_phase_1` … `_3`). If not, uncomment option A or B in `hbc_config.yaml` and replace the sensors marked `<< YOUR` (the comments in the file explain both). Want *Follow month peak* and your meter has no `sensor.p1_meter_peak_demand_current_month`? Uncomment option C and point it to your month-peak sensor.
4. *Developer tools* → *Check configuration*, then restart Home Assistant. Any *Setup of package … failed* message names the file; see [Troubleshooting](#troubleshooting).
5. Run the script **HBC+ phase guard: apply defaults** once (*Settings* → *Automations & scenes* → *Scripts*). New helpers without `initial:` start at their minimum or first option; the script sets guard mode *Monitor*, *One battery per phase*, *SoC balance*, 3680 W grid fuse, 3680 W battery circuit, 200 W margin, 5 % swap delta, 15 min dwell, and the phase map B1/B4 = L1, B2/B5 = L2, B3/B6 = L3, and the PID preset *Safe* (Kp 0.3, Ki 0.3, Kd 0.1), without which Self-consumption does nothing. HA restores the values after every later restart.

### Step 3 — Node-RED flows

1. Open the Home Assistant server config node (*HA System*, id `176d29a.6f648d6`) and confirm the server address and access token are right for your setup after import.
2. Menu → *Import* → select `hbc-plus-all-flows.json` → *Import*. Already have HBC+ tabs from an earlier installation? Delete them first, as in [Updating HBC+](#updating-hbc): Node-RED cannot replace a flow tab on import, it skips it or imports a copy. If Node-RED reports that the *HA System* server node already exists, leave it unselected, so your own server node and its access token stay.
3. Check the server node has **Expose to global context** on. *Read HA states (fast)*, the HBC+ planner and guard, and *Prepare request* in Price all need it. The HBC+ files all carry the correct copy.
   Running Node-RED yourself, for example in Docker? Give it the time zone of Home Assistant (environment variable `TZ`, for example `TZ=Europe/Amsterdam`) and restart it: Price takes its days and hours from Node-RED's clock. The Node-RED app follows Home Assistant by itself; *Run setup check* checks it (*Time zone*).
4. *Deploy* → *Modified flows*, at a quiet moment. HBC+ rewrites battery mode and power once after a deploy; that is normal.
5. Nothing to set for notifications here: the *Notify phone* node of *HBC+ Battery Oscillation Guard* calls `script.hbc_notify`. Step 6 says where to set the target.

**Flows of your own** can request a strategy through the *Strategy arbiter*: a link call to *Strategy request* with `msg.arbiter = {requester, action: 'hold' | 'release', strategy, reason}`. Give the requester a priority in the *Arbitrate* node; the Battery Oscillation Guard has 100, the setup self-test (`selftest`) 90, the battery calibration (`calibration`) 40, and any other requester name gets 50, and on equal priority the hold that came first wins. A manual choice always wins and becomes the new base.

### Strategy requests from Home Assistant

*New in v1.3.* Automations and other projects (a PV limiter, an EV charger) can hold a strategy without Node-RED:

```yaml
- action: script.hbc_strategy_hold
  data:
    requester: hpvc
    strategy: Charge PV
    reason: Negative export price
    timeout_min: 60
  response_variable: result
- action: script.hbc_strategy_release
  data:
    requester: hpvc
```

The scripts fire the HA event `hbc_arbiter_request`; the group *Requests from Home Assistant* in the Strategy arbiter tab checks it and answers with `hbc_arbiter_result`, which the script returns (`ok`, `result`). Rules: `requester` is 1–32 characters a–z, 0–9 or _ (`guard` and `manual` are reserved; over MQTT also `selftest` and `calibration`, and the strategy *Self-test* is refused); `strategy` must be an option of the strategy selection; every hold expires after `timeout_min` (default 120, maximum 1440), so a crashed automation never keeps a strategy forever. Requests from HA get priority 50. While HBC+ is not running (`binary_sensor.hbc_heartbeat_stale` on) the script stops with an error instead of failing silently.

**Via MQTT.** Off by default since v1.3.2: first switch on *Allow MQTT requests* on the *Settings* view (`input_boolean.hbc_allow_mqtt_requests`); until then every request is refused, with an answer that says so. Publish the same request as JSON on `hbc/arbiter/request` (not retained), for example `{"requester": "hpvc", "action": "hold", "strategy": "Charge PV", "reason": "Negative export price", "timeout_min": 60}`. Every answer of the arbiter is published on `hbc/arbiter/result`. The client needs write access to `hbc/arbiter/request`, and whoever has it can steer the batteries: give it only to a client you trust (see *Securing your setup* for an ACL example).

**Which holds are active.** `sensor.hbc_strategy_holds` counts the active holds; its attributes show your own choice (`base`) and every hold with requester, strategy, active and expiry time. While a hold is active, the Overview shows *Held by* under the strategy choice.

### Step 4 — Dashboard

1. *Settings* → *Dashboards* → *Add dashboard* → *New dashboard from scratch*, name it *Home Battery Control Plus*. **The URL must be `home-battery-control-plus`.** Home Assistant fills it in from the name; with another name, change the URL field to `home-battery-control-plus` before you save. The buttons that open other views link to that address, so with another URL they lead nowhere. You can rename the dashboard later, but not change its URL.
2. Open it → ⋮ → *Edit dashboard* → ⋮ → *Raw configuration editor*, paste the contents of `dashboards/hbc_plus.yaml` (or `dashboards/hbc_plus.nl.yaml` for the Dutch dashboard), save.
3. Open the **Phase guard** view and check that every card shows values.
4. **Make it admin only.** *Settings* → *Dashboards* → select *Home Battery Control Plus* → switch on *Admin only*. From this dashboard you can hand the batteries to their firmware, change the control mode, run the self-test (it charges at 800 W) and change the phase map; other users of your Home Assistant (family, a wall tablet) should not.

### Step 5 — Set your phase map and fuse

On the **Batteries** view, open *B1 settings* … *B6 settings* under each battery and set *Connected to phase* to the phase the battery is physically connected to. On the **Phase guard** view, under *Phase guard settings*, open *Limits* and set *Grid fuse per phase* to your main fuse and *Battery circuit* to the group the batteries of one phase share (A × 230 V; 16 A → 3680 W, the default for both). No separate battery group? Set both to the main fuse. Not sure which phase a battery is on? Once HBC+ runs (Step 6), the [setup self-test](#setup-self-test) measures it. Then continue with commissioning below.

### Step 6 — First start

1. **Setup.** The **Settings** view has the *Setup* checklist; until you finish it, the Overview shows how many steps are done, with a link to it. Choose a **Battery type** for each battery (B1…B6) and press *Apply* (strategy *Full stop*); the number of batteries follows (`sensor.hbc_battery_count`). Check that *Grid Power Sensor* shows *Configured* and *Node-RED* shows *Configured and script deployed* (the Start flow turns `input_boolean.house_battery_control_has_node_red` on). Optionally enter your solar power sensor (step 3) for *Home power*. When all is done, *Show/Hide onboarding* folds the checklist away; *Setup is finished* then lists the steps, and the same button brings the checklist back.
2. **Battery entities.** A Marstek battery needs its device entities (`marstek_mN_*`, or the name you set in *Marstek device*); a HomePower battery needs its brand and IP address under the slot (extras in option E of `hbc_config.yaml`); a Generic battery needs `sensor.hbc_bN_src_*` and `script.hbc_bN_set` (a bridge package from `examples/batteries/`, or option D in `hbc_config.yaml`); Measure only needs power, SoC and capacity. Check on the Overview, under *Batteries*, that each battery shows SoC and power.
3. **PID preset.** Go to *Settings*, *Advanced*, *PID Control* and choose *Safe* (see *Self-consumption and PID tuning*).
4. **Control mode.** On the Overview, choose *Control mode* **Manual** and the mode **Self-consumption** or **Solar only**: a safe start. *Schedule*, *Price* and *External* come later.
5. **Master mode.** Press **HBC+** under *Controller* on the Overview (*Master Battery Mode* = **Full control**). Only now does HBC+ steer the batteries. To hand them back to their own firmware, press *Battery* (*Firmware control*).
6. **Notifications.** On the *Settings* view, under *Notifications*, put your notify action in *Notify targets* (e.g. `notify.mobile_app_<phone>`; several comma-separated; empty = `notify.notify`; the notify entity of your phone works too) and press *Send a test notification*. A typo in the name gives no notification, only an error in the HA log. All seven places below send through `script.hbc_notify` (`packages/hbc_plus/hbc_control.yaml`).

| Where | Sends a notification when |
| --- | --- |
| Node-RED, *HBC+ Battery Oscillation Guard v2.0.0*, node *Notify phone* | The batteries oscillate and are held on *Full stop* |
| `packages/hbc_plus/hbc_control.yaml`, automation *hand batteries back to firmware when the HBC heartbeat is stale* | The control loop stopped or no longer works, and the batteries went back to their firmware |
| `packages/hbc_plus/hbc_control.yaml`, automation *alert when the control loop keeps logging errors* | HBC+ logged 3 or more errors in 10 minutes, for 5 minutes in a row |
| `packages/hbc_plus/hbc_control.yaml`, automation *alert when the tariff source delivers no prices* | The tariff source delivered no valid prices for 30 minutes |
| `packages/hbc_plus/hbc_battery.yaml`, automation *notify when a phase guard safety setting changes* | Someone or something changed guard mode, sharing, a fuse limit, the margin or the phase map |
| `packages/hbc_plus/hbc_battery.yaml`, automation *Full stop when a phase stays overloaded by the batteries* | A phase stayed overloaded for 10 s with the batteries part of the cause, and HBC+ switched to *Full stop* (on *Monitor*: what it would have done, nothing changed) |
| `packages/hbc_plus/hbc_battery.yaml`, script *HBC+: run the setup self-test* | The self-test is finished, with the result |

### HomePower battery drivers

HBC+ v2.0 can drive some 30 kinds of home battery through the drivers of [HomePower](https://github.com/raymondjstone/HomePower) by Raymond Stone (MIT licence). They ship with HBC+ as a small integration, `custom_components/hbc_plus_drivers`. It talks to the battery itself (Modbus TCP, local HTTP, MQTT or a cloud API) and gives HBC+ the same names as a bridge package: `sensor.hbc_bN_src_power`, `_soc`, `_capacity`, `_max_charge_power`, `_max_discharge_power` and `binary_sensor.hbc_bN_src_controlled`. You choose the battery per slot in its battery type list on the *Batteries* view, and HBC+ sends its commands to the action `hbc_plus_drivers.set`. HomePower plans nothing here: HBC+ decides, the driver only reads and writes.

1. **Copy the integration.** Copy the folder `custom_components/hbc_plus_drivers` from the release to `/config/custom_components/` (create that folder if it is not there) and restart Home Assistant.
2. **Add it.** *Settings* → *Devices & services* → *Add integration* → **HBC+ battery drivers**. There is nothing to fill in.
3. **Choose the battery.** With the strategy on *Full stop*, open the slot's battery type list on the *Batteries* view (or in *Setup*, *Step 1*): after the HBC+ types it lists every HomePower battery by name (the table below). Choose yours and press *Apply*; the slot becomes type HomePower with that battery. Then fill in its **IP address** under the slot. The heading above the battery card shows the battery's name. A battery that needs more than an address (a password, API keys, another port, the Marstek model) gets the rest in option E of `packages/hbc_config.yaml`; use `!secret` there.
4. **Check the readings**: `sensor.hbc_bN_src_power` (+ = charging) and `_soc`, and *HomePower status* under the slot. Capacity and power limits come from the battery where it reports them; when it does not, *HomePower status* and the log say which value to add in option E (`capacity_wh`, `max_charge_w`, `max_discharge_w`). Run the self-test.
5. **Test control.** Switch on **HBC+ may control** under the slot and, with the strategy still on *Full stop*, run *Developer tools* → *Actions* → `hbc_plus_drivers.set` with `slot`, `mode: charge` and `power_w: 300`. `sensor.hbc_bN_src_power` must go positive. Then `discharge` (negative), `stop` and `firmware` (the battery's own control again).
6. **Hand it to HBC+.** Pick your strategy. HBC+ steers the battery like any other slot; *Firmware control* and the heartbeat fallback give it back to its own control.

| Profile | Battery | Connection | Needs | Note |
| --- | --- | --- | --- | --- |
| `anker_solarbank_max_ac` | Anker SOLIX Solarbank Max AC | Modbus TCP | `host` | — |
| `anker_solarbank_max` | Anker SOLIX Solarbank Max | Modbus TCP | `host` | — |
| `anker_xe_ac` | Anker SOLIX XE AC | Modbus TCP | `host` | — |
| `anker_xe` | Anker SOLIX XE | Modbus TCP | `host` | — |
| `anker_e5000_pro` | Anker SOLIX Solarbank 4 E5000 Pro | Modbus TCP | `host` | — |
| `anker_x1` | Anker SOLIX X1 | Modbus TCP | `host` | — |
| `ecoflow_stream_ac` | EcoFlow STREAM AC | EcoFlow cloud API | `region`, `access_key`, `secret_key`, `sn` | charges at its own rate; no discharge |
| `ecoflow_stream_pro` | EcoFlow STREAM Pro | EcoFlow cloud API | `region`, `access_key`, `secret_key`, `sn` | charges at its own rate; no discharge |
| `ecoflow_stream_ultra` | EcoFlow STREAM Ultra | EcoFlow cloud API | `region`, `access_key`, `secret_key`, `sn` | charges at its own rate; no discharge |
| `ecoflow_stream_ultra_x` | EcoFlow STREAM Ultra X | EcoFlow cloud API | `region`, `access_key`, `secret_key`, `sn` | charges at its own rate; no discharge |
| `ecoflow_stream_max` | EcoFlow STREAM Max | EcoFlow cloud API | `region`, `access_key`, `secret_key`, `sn` | charges at its own rate; no discharge |
| `ecoflow_stream_ac_5000` | EcoFlow STREAM AC 5000 / ES5000 (model to confirm) | EcoFlow cloud API | `region`, `access_key`, `secret_key`, `sn` | charges at its own rate; no discharge |
| `ecoflow_stream_5000_local` | EcoFlow STREAM 5000 / AC 5000 (ES5000) - local Modbus | Modbus TCP | `host` | — |
| `apsystems_ezhi` | APsystems EZHI | local HTTP | `host` | firmware = stop (no own mode) |
| `anker_solarbank_cloud` | Anker SOLIX Solarbank 2 / 3 (through the Anker Solix integration) | entities | `entities` (soc, power, mode, set_power) | no grid charging |
| `homewizard_plugin_battery` | HomeWizard Plug-In Battery | local HTTPS (P1 meter) | `host` | charges at its own rate; no discharge; pairing: press the P1 meter's button (tried every read) |
| `tesla_powerwall` | Tesla Powerwall 2 / 3 (through Tesla Fleet or Teslemetry) | entities | `entities` (soc, power, reserve) | charges at its own rate; no discharge |
| `indevolt` | Indevolt SolidFlex / PowerFlex | local HTTP | `host` | firmware = stop |
| `zendure_solarflow` | Zendure SolarFlow (800 / 1600 / 2400 / Mix, local API) | local HTTP | `host` | — |
| `zendure_ha` | Zendure Hub 1200 / 2000, Hyper 2000, ACE 1500, AIO 2400 (through Zendure-HA) | entities | `entities` (soc, charge, discharge, ac_mode, input_limit, output_limit) | a Hub or AIO cannot charge from the grid |
| `marstek_venus` | Marstek Venus E / A / D | Modbus TCP | `host`, `model` | — |
| `sessy` | Sessy home battery | local HTTP | `host`, `username`, `password` | — |
| `hoymiles_ms_a2` | Hoymiles MS-A2 | MQTT | `device_id` | — |
| `hoymiles_hibattery` | Hoymiles HiBattery 1920 AC / 4020 AC / X | MQTT | `device_id` | — |
| `huawei_luna2000` | Huawei SUN2000 with LUNA2000 | Modbus TCP (Smart Dongle) | `host` | — |
| `foxess_h1` | FoxESS H1 / AC1 / AIO-H1 | Modbus TCP | `host`, `model` | — |
| `foxess_h3` | FoxESS H3 / AC3 / AIO-H3 | Modbus TCP | `host`, `model` | — |
| `sungrow_sh` | Sungrow SH hybrid (SH-RS / SH-RT) | Modbus TCP | `host` | — |
| `solax_hybrid` | SolaX hybrid (X1 / X3 Hybrid G4, Gen5) | Modbus TCP | `host` | — |
| `goodwe` | GoodWe ET / EH / BT / BH hybrid (through the GoodWe integration) | entities | `entities` (soc, power, mode, set_power) | power as % of the inverter |
| `victron_gx_ess` | Victron GX with ESS (control) | Modbus TCP (GX) | `host`, `phases` | — |
| `sigenergy` | Sigenergy SigenStor / Sigen hybrid | Modbus TCP | `host` | — |
| `solaredge_storedge` | SolarEdge StorEdge / Home Battery | Modbus TCP | `host` | stop still charges from solar |
| `alphaess` | AlphaESS SMILE (SMILE5, SMILE-G3, Hi5...) | Modbus TCP | `host` | — |
| `solis_hybrid` | Solis hybrid (RHI / S5 / S6) | Modbus TCP (gateway) | `host` | no stop: stop = its own mode |
| `zonneplan_nexus` | Zonneplan Nexus (Solis hybrid) | Modbus TCP (gateway) | `host` | no stop; switch off Zonneplan's own steering |
| `sunsynk_hybrid` | Sunsynk / Deye hybrid inverter (single- or three-phase LV) | Modbus TCP (gateway) | `host`, `model` | charges to the cutoff via program slots |
| `victron_gx` | Victron GX system (read-only) | Modbus TCP (register map) | `host` | read only: use type Measure only |
| `modbus_map` | Other battery via Modbus register map (advanced) | Modbus TCP (register map) | `host`, `map` | control only with setpoint and mode registers |
| `custom` | Other battery (use Home Assistant entities) | entities | `entities` (soc, power, mode, set_power) | — |

- **Monitor only first.** With *HBC+ may control* off (the default) nothing is ever written to the battery, also when HBC+ asks: HomePower starts every battery that way, because sending commands has only been tested against simulators. HomePower has checked readings on real hardware for an Anker E5000 Pro, an EcoFlow STREAM Ultra X and an ES5000.
- **Safety net.** While the battery charges or discharges, the integration hands it back to its own control when HBC+ sends no command for `command_timeout` seconds (default 180), and when Home Assistant stops. Commands that run out on the battery's side (Huawei, AlphaESS, SolaX, Solis) are renewed while HBC+ holds the battery.
- **One controller per battery.** Do not let a bridge package, option D, HBC+'s own Marstek driver or HomePower itself talk to the same battery: an Anker accepts one Modbus client, and two controllers undo each other.
- **HBC+'s cutoffs** (`input_number.hbc_bN_charging_cutoff`, `_discharging_cutoff`) go with a command, the charge cutoff with a charge and the discharge cutoff with a discharge, for the batteries that charge to a target or keep a reserve (EcoFlow, Powerwall, Sunsynk, AlphaESS, Indevolt, SolaX).
- **Updating the drivers.** `tools/sync-homepower.py <HomePower checkout>` copies a newer HomePower version unchanged into `custom_components/hbc_plus_drivers/homepower/`; `VENDORED.md` there names the upstream commit. The tests in `tests/hbc_plus_drivers/` run every profile and a Modbus battery through Home Assistant.

### Securing your setup

HBC+ controls batteries that can draw or deliver several kilowatts per phase, so treat everything that can steer it as a safety matter.

**Node-RED editor.** Whoever can open the Node-RED editor controls Home Assistant and the batteries: they can change or redeploy any flow, and the HA access token sits in the *HA System* server node. The Node-RED add-on is protected by the Home Assistant login; do not open its direct port without a login. With Node-RED in Docker or standalone: switch on `adminAuth` in `settings.js`, set a `credentialSecret` (it encrypts the stored token), and do not expose port 1880 outside your home network (use a VPN or a reverse proxy with HTTPS and a login).

**Dashboard.** Make the *Home Battery Control Plus* dashboard *Admin only* (see [Step 4](#step-4--dashboard)). Any user who can open it can steer the batteries. Leaving HBC+ control (*Battery*, *Manual*) asks for confirmation.

**MQTT.** Leave *Allow MQTT requests* (Settings view, off by default since v1.3.2) off unless another device or program asks HBC+ for strategies: while it is on, every client that may write `hbc/arbiter/request` can hold a strategy. The HA fallback trusts the heartbeat on `hbc/heartbeat`. Since S1 it is judged by the time Home Assistant *received* it, so one fake message no longer switches the fallback off for good, but a device that keeps publishing on `hbc/heartbeat` still could. Allow only Home Assistant's own MQTT user to write `hbc/#`: HBC+ publishes through HA (`mqtt.publish`), so nothing else needs to. With the Mosquitto add-on, set *customize* to `active: true, folder: mosquitto` in its configuration and add two files to `/share/mosquitto/` (see the [add-on documentation](https://github.com/home-assistant/addons/blob/master/mosquitto/DOCS.md)). Example, adapt the user names to yours:

```text
# /share/mosquitto/acl.conf
acl_file /share/mosquitto/accesscontrollist
```

```text
# /share/mosquitto/accesscontrollist
# Home Assistant's own MQTT user: HBC+ publishes hbc/* through HA (mqtt.publish)
user homeassistant
topic readwrite #

# every other MQTT user gets only what it needs, and can only READ hbc/
user zigbee2mqtt
topic readwrite zigbee2mqtt/#
topic readwrite homeassistant/#
topic read hbc/#

# only a client you trust to request strategies (for example a PV limiter) may write the request topic
user pvlimiter
topic read hbc/#
topic write hbc/arbiter/request
```

An ACL file applies to **every** MQTT user: give each user that logs in (Zigbee2MQTT, Tasmota devices, other add-ons) its own lines, or it loses access. Restart the add-on and check that your devices still report. A user with `topic write hbc/arbiter/request` can hold any strategy (*Sell*, *Full stop*) for up to 24 hours; HBC+ only refuses the internal requesters `guard`, `manual`, `selftest` and `calibration`, and the strategy *Self-test*, from MQTT.

**Home Assistant users.** Home Assistant has no permissions per entity: every user, also a non-admin, can change the phase guard mode, the fuse limits and the phase map. Turn on *Admin only* for the HBC+ dashboard (*Settings* → *Dashboards* → the HBC+ dashboard). That hides it from non-admins but does not protect the helpers. What does make every change visible is the automation *HBC+: notify when a phase guard safety setting changes* (S2), which names who made the change.

### Updating HBC+

A new HBC+ version comes as a new release on the [Releases page](https://github.com/CodeRubbere/HASS-HBC-Plus/releases); download it as in [Installation](#installation). Your settings are kept: they live in the helpers, and Home Assistant restores them after a restart.

**Minor and patch releases.** A minor release (1.3 → 1.4) replaces every part: all packages, all flows and the dashboard. A patch release (1.3.0 → 1.3.1) only replaces the parts it changed; its release notes name the files, and you copy only those. HBC+ checks that every part is of the same release: *HBC+ version mismatch* on the Overview and the *Software versions* status box on the Settings view tell you which part is older (*Show details* lists every part). Patch numbers may differ between parts. The update notice compares GitHub with the newest version you have installed, and after a patch release it lists every part you still have to copy.

1. **Back up** as in Step 1.
2. **Read the release notes** for files that were renamed or removed, and delete those from your HA `packages/` folder (in v1.3: the sixteen package files became six in `packages/hbc_plus/`, see [Updating from v1.2](#updating-from-v12); in v1.0: `house_battery_control.yaml`, `house_battery_control_config.yaml`, `house_battery_deadline_charge.yaml` and `nodered_heartbeat.yaml` became `hbc_control.yaml`, `hbc_config.yaml`, `hbc_deadline_charge.yaml` and `hbc_heartbeat.yaml`).
3. **Packages:** delete the folder `hbc_plus/` in your HA `packages/` folder and copy the new one in its place; first move `hbc_plus/batteries/` (your battery files, v2.0) aside and put it back afterwards. Leave `hbc_config.yaml` alone: that one is yours and is never replaced. Replacing the whole folder makes sure no file of an older release stays behind. If you changed a package yourself, carry that change over into the new file. Then *Check configuration* and restart HA.
4. **Flows:** Node-RED cannot replace a flow tab on import (it skips it or imports a copy), so delete the old tabs first. In the Node-RED editor, double-click each tab whose name starts with *HBC+* and choose *Delete*; leave your own flows alone and do not deploy yet. Then *Import* `node-red/hbc-plus-all-flows.json`; if Node-RED reports that the *HA System* server node already exists, leave it unselected. Then *Deploy*. The tabs come back with the same node ids; if a flow of your own links to an HBC+ tab, open its link node and check that it still points to the right target. Changes you made inside HBC+ tabs are gone. From v1.3 the notification targets live in *Notify targets* on the Settings view, outside the flows, so they stay (updating from v1.2 or older: see [Updating from v1.2](#updating-from-v12), step 5).
5. **Dashboard:** if the release changed `dashboards/hbc_plus.yaml`, paste it again in the raw configuration editor. Copy `www/hbc-plus/` again as well when the release changed it.
6. **New settings:** a helper that is new in a release starts at its minimum. Set it right after the update; the release notes name it (for example *Battery circuit per phase*). Running *HBC+ phase guard: apply defaults* also sets it, but resets the phase map too.

### Migrating from HBC

Coming from House Battery Control (HBC) by CodeBob? HBC+ started from HBC v4.15.1 and keeps its helper names, so you do not have to start over. These steps are for HBC v4.x; with an older HBC, update to v4.15.1 first or install HBC+ as new.

**Your files before and after**

```text
Before (HBC)                                   After (HBC+)
packages/                                      packages/
├── house_battery_control.yaml     → delete    ├── hbc_config.yaml       ← your house_battery_control_config.yaml, renamed
└── house_battery_control_config.yaml          └── hbc_plus/             ← copied from the release (six files)
                                               www/hbc-plus/             ← copied from the release (dashboard logo)
Node-RED: tabs "Home Battery …", "Strategy … v4.x"   → deleted, replaced by the 16 tabs "HBC+ … v1.3"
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
| Requirements | apexcharts-card, Cheapest Energy Hours | Also **MQTT**, **card-mod**, **fold-entity-row** and **browser_mod** |
| Dashboard | URL `home-battery` | New dashboard, URL `home-battery-control-plus` |
| Strategy changes from your own flows | Write `input_select.house_battery_strategy` | Through the *Strategy arbiter* (link call *Strategy request*) |

**Step by step**

1. **Back up.** Node-RED: *Export* → *All flows* → *Download*. Home Assistant: a full backup. Keep both until HBC+ has run well for a week: they are your way back.
2. **Write down your PID values.** On the HBC dashboard: Kp, Ki, Kd and output dampening. Step 5 sets the preset *Safe*, which overwrites them.
3. **Hand the batteries to their firmware.** Set *Master Battery Mode* to *Marstek control*. The batteries now run on their own firmware while you switch, and nothing writes to them twice.
4. **Check the requirements** (see [Requirements](#requirements)):
   - MQTT: the MQTT integration with a broker (for example the Mosquitto add-on).
   - Grid meter per phase: HBC only needed `sensor.p1_meter_power`; HBC+ also reads `sensor.p1_meter_power_phase_1` … `_3`, in W, positive on import. A HomeWizard P1 provides these names already.
   - From Marketplace: **card-mod**, **fold-entity-row** and **browser_mod** (new; browser_mod also needs a restart and *Add integration* → *Browser Mod*). apexcharts-card and Cheapest Energy Hours you already have from HBC. Reload the browser afterwards.
5. **Packages.**
   1. **Rename** your own `house_battery_control_config.yaml` to `hbc_config.yaml`, in your HA `packages/` folder. It keeps your P1 alias with its `unique_id: p1_meter_power`, so the entity id stays `sensor.p1_meter_power`. The `hbc_config.yaml` in this repository is for new HBC+ installations: do not copy it over your renamed file.
   2. **Add the phase sensors** to your renamed `hbc_config.yaml`. Take the three *phase* aliases (`P1 meter power phase 1` … `3`) from option A (or option B) of the repository's `hbc_config.yaml`, put them under the `- sensor:` list of your existing `template:` block, and fill in your own sensors. Do not take the first alias of option A (`P1 meter power`): you already have it, and a second one would become `sensor.p1_meter_power_2`.
   3. **Delete** `house_battery_control.yaml` from your HA `packages/` folder. With both HBC and HBC+ packages present, Home Assistant sees duplicate ids and refuses them. Also remove any HBC entities you once copied into `configuration.yaml` or another file (search `/config` for `house_battery_strategy`). Check after the restart: `input_select.house_battery_strategy` (*Developer tools* → *States*) must offer *Self-test* and *Charge Deadline*; does it still show *Charge Dynamic*, the old definition is still active. The setup check (*Settings* view) also looks for the old files: *Old HBC files*.
   4. **Copy** the folder `packages/hbc_plus/` (not `hbc_config.yaml`) and the folder `www/hbc-plus/` as in [Step 2](#step-2--home-assistant-packages). *Check configuration* and restart Home Assistant.
   5. Run the script **HBC+ phase guard: apply defaults** once. Then put back the PID values you wrote down in step 2 (*Settings*, *Advanced*, *PID Control*, preset *Custom*).
6. **Node-RED.**
   1. Delete **every HBC tab**: *Home Battery Master Switch*, *Home Battery PID presets*, *Home Battery Start v4.x* (and *Home Battery Start - deprecated*, if present), and *Strategy Charge / Dynamic / Full stop / Partials / Self-consumption / Sell / Timed v4.x*. Double-click each tab → *Delete*; do not deploy yet. Disabling is not enough: the HBC and HBC+ Start tabs share node ids, so Node-RED would import copies, and two control loops would write to the same batteries.
   2. *Import* `node-red/hbc-plus-all-flows.json` as in [Step 3](#step-3--node-red-flows). Node-RED reports that the HA server node already exists (HBC uses the same id): leave it unselected, so your own server node and its access token stay. Check that **Expose to global context** is on.
   3. *Deploy*. Then, under *Manage palette*, you can remove `node-red-node-smooth`.
   4. Set your notify target once, on the *Settings* view under *Notifications*, and send a test notification (see [Step 6](#step-6--first-start)).
7. **Flows of your own.** Did a flow of your own link to an HBC tab, or set `input_select.house_battery_strategy` itself (for example HBC's *super-strategy* or *custom strategy* examples)? Link it to the HBC+ tab again, and let it request strategies through the *Strategy arbiter* (see [Step 3](#step-3--node-red-flows)). The arbiter is the only writer of the strategy selection; a flow that writes it directly is overruled.
8. **Dashboard.** Add a new dashboard named *Home Battery Control Plus* with **URL `home-battery-control-plus`** and paste `dashboards/hbc_plus.yaml`, as in [Step 4](#step-4--dashboard). HBC's dashboard used another URL, so it cannot be reused. Delete the old HBC dashboard once the new one works.
9. **Phase map and fuses.** Set each battery's phase on the **Batteries** view, and the grid fuse and battery circuit on the **Phase guard** view, as in [Step 5](#step-5--set-your-phase-map-and-fuse).
10. **Back to Full control.** Go through the *Setup* checklist on the Settings view, check on the Overview that every battery shows SoC and power, and press **HBC+** under *Controller* (*Full control*). Your strategy is the one you had in HBC.
11. **Commission.** Leave the phase guard on *Monitor* for a few days, then switch to *Enforce* (see [Commissioning](#commissioning-from-monitor-to-enforce)).

**Good to know**

- **Tariff source.** Your Price data source stays as it was. *Grid Clock* (buy and sell prices for your own supplier, no extra integration) is optional; see [Grid Clock feed](#grid-clock-feed).
- **New strategies.** *Charge Deadline* is added to the strategy lists; nothing uses it until you choose it.
- **Way back to HBC.** Set *Marstek control*, delete the HBC+ tabs, the folder `packages/hbc_plus/` and the HBC+ dashboard, rename `hbc_config.yaml` back to `house_battery_control_config.yaml` (the phase sensors may stay), put back `house_battery_control.yaml` and import your exported HBC flows. Your settings survive both ways.

### What is in the repository

**Root**

| File | Contents |
| --- | --- |
| `README.md` | Short introduction, quick start and credits |
| `README.nl.md` | The same in Dutch |
| `LICENSE` | GPL-3.0 licence |
| `.gitattributes` | Git setting: normalises line endings of text files |
| `.gitignore` | Keeps macOS and editor files out of the repository |

**packages/** — Home Assistant packages. Copy the folder `hbc_plus/` into your HA `packages/` folder as a whole, and `hbc_config.yaml` next to it, once: that file is yours and updates never replace it. Home Assistant also reads packages in subfolders (`!include_dir_named`).

| File | Contents |
| --- | --- |
| `hbc_config.yaml` | Your installation-specific config: P1 aliases to uncomment when your meter uses other sensor names (option A: other names, option B: import and export per phase, option C: the month peak for *Follow month peak*); updates never replace it |
| `hbc_plus/hbc_control.yaml` | Core helpers and sensors: battery count, totals, PID settings, strategy selection, Timed and Price settings, price-data alert. Also the Strategy arbiter state (`input_text.hbc_strategy_arbiter`, `script.hbc_strategy_hold` / `_release` for requests from HA), the phase-aware fallback when HBC+ stops (`sensor.hbc_last_run`, `binary_sensor.hbc_heartbeat_stale`, the automation that hands the batteries back to their firmware, `sensor.hbc_health` with its error alert), and notifications (*Notify targets* and `script.hbc_notify`, used by every HBC+ notification) |
| `hbc_plus/hbc_prices.yaml` | Prices: the Grid Clock feed (zone, supplier and grid-operator choice, feed status, sell price now), the price guard (mode, thresholds, price state, signals for a PV limiter, shared-phase check) and the Batterijplan indicator (`binary_sensor.hbc_managed_by_batterijplan`, display only) |
| `hbc_plus/hbc_deadline_charge.yaml` | Charge Deadline helpers and sensors: target, deadline, plan and cheap windows |
| `hbc_plus/hbc_battery.yaml` | Batteries: the phase guard (settings, phase map B1–B6, per-phase power and fuse headroom, overload alarm, MQTT status sensors, the defaults script and the notification when a safety setting changes), the setup self-test (`script.hbc_selftest_run`, `_abort`, `_apply_phase_map` and the result sensors) and battery calibration (settings, last full per battery, plan, start and finish automations) |
| `hbc_plus/drivers/hbc_driver_homepower.yaml` | The HomePower driver's helpers (v2.0): per slot the brand (HomePower's battery list), IP address and *HBC+ may control* that the HBC+ battery drivers integration reads, and `sensor.hbc_bN_battery_name` for the headings. Written by `tools/sync-homepower.py` |
| `hbc_plus/modbus/hbc_driver_marstek.yaml` | The Marstek driver (v2.0): maps the Marstek Modbus entities of each Marstek slot on the neutral model (`sensor.hbc_bN_marstek_*`, `binary_sensor.hbc_bN_marstek_controlled` / `_fresh`), the device name per slot (`input_text.hbc_bN_device`) and `script.hbc_marstek_command` (stop, control, firmware hand-over). It does not set up Modbus itself |
| `hbc_plus/hbc_savings.yaml` | Savings and round-trip efficiency (split power, energy counters, quarterly settlement, utility meters, efficiency and suggested spread) and the load forecast (learned profile per quarter, forecast sensors, switch and margin for Price, reset script) |
| `hbc_plus/hbc_dashboard.yaml` | Dashboard helpers: *Control mode* and mode with their sync to the strategy, `sensor.hbc_control_state`, `sensor.hbc_steered_by`, *Dashboard mode*, the switches behind the *Batteries*, *Prices* and *Strategies* badges, and the automation that folds unfolded details away after 5 minutes (the info popups themselves are in the dashboard) |

Until v1.3 these were sixteen files directly in `packages/`; each part now has a section in one of the files above, marked `---- <part> ----`. Entity ids did not change.

**dashboards/**

| File | Contents |
| --- | --- |
| `hbc_plus.yaml` | The *Home Battery Control Plus* dashboard: the Overview, with the sub-views Batteries, Phase guard, Peak shaving, Savings, History, Setup, Connections, Tariff & price guard, PID Control and Node-RED log |
| `hbc_plus.nl.yaml` | The same dashboard in Dutch (new in v1.3): use one of the two |

**node-red/** — import `hbc-plus-all-flows.json` (everything at once) or the separate files.

| File | Tab | What it does |
| --- | --- | --- |
| `hbc-plus-all-flows.json` | All 16 below | One import file with every tab and the HA server node |
| `00 master-switch-flow (HBC+).json` | HBC+ Home Battery Master Switch v2.0.0 | Decides who controls the batteries (through `script.hbc_battery_command`; Marstek: RS485, work mode); hands only one battery per shared phase back to the firmware |
| `00 presets-switch-flow (HBC+).json` | HBC+ Home Battery PID presets v2.0.0 | Applies a PID preset (Very safe, Safe, Regular) to the PID helpers |
| `01 start-flow (HBC+).json` | HBC+ Home Battery Start v2.0.0 | The control loop: reads the batteries, sums the totals, runs phase planner, strategy and phase guard, writes the setpoints and publishes the heartbeat |
| `02 strategy-charge (HBC+).json` | HBC+ Strategy Charge v2.0.0 | Charges from the grid up to a target (full, SoC, energy or solar forecast) |
| `02 strategy-charge-deadline (HBC+).json` | HBC+ Strategy Charge Deadline v2.0.0 | Charges to a target before a deadline, in the cheapest quarter-hours |
| `02 strategy-full-stop (HBC+).json` | HBC+ Strategy Full stop v2.0.0 | Sets all batteries to stop |
| `02 strategy-helios (HBC+).json` | HBC+ Strategy Helios v2.0.0 | Runs the HELIOS Optimizer plan (sub-strategy, and the planned power for Charge and Sell) when *Helios* is selected; *Full stop* when `binary_sensor.hbc_helios_plan_ok` is off |
| `02 strategy-partials (HBC+).json` | HBC+ Strategy Partials v2.0.0 | Charge PV, Zero import and Standby / peak shave |
| `02 strategy-price (HBC+).json` | HBC+ Strategy Price v2.0.0 | Picks a strategy per price period (cheap, expensive, normal); contains the shared price fetch |
| `02 strategy-schedule (HBC+).json` | HBC+ Strategy Schedule v2.0.0 | Runs a strategy per time slot (A to E) |
| `02 strategy-self-consumption (HBC+).json` | HBC+ Strategy Self-consumption v2.0.0 | PID controller that keeps grid power at the target; spreads the power over the batteries |
| `02 strategy-sell (HBC+).json` | HBC+ Strategy Sell v2.0.0 | Discharges to the grid down to a target |
| `03 battery-oscillation-guard (HBC+).json` | HBC+ Battery Oscillation Guard v2.0.0 | Detects charge/discharge waves and holds Full stop through the arbiter |
| `03 phase-monitor (HBC+).json` | HBC+ Phase monitor v2.0.0 | Read-only: publishes the phase status over MQTT for the dashboard |
| `03 self-test (HBC+).json` | HBC+ Self-test v2.0.0 | Setup self-test (v1.3): answers the flow check, measures the phase of every battery, runs the strategy *Self-test* |
| `03 strategy-arbiter (HBC+).json` | HBC+ Strategy arbiter v2.0.0 | Sole writer of the strategy selection; chooses between your own choice, flows of your own and the Oscillation Guard |
| `README.md` | — | Overview of the Node-RED files and installation |
| `examples/price-fetch-example.json` | HBC+ Example: price fetch | Example of the shared price fetch; not part of the all-flows file |

**custom_components/hbc_plus_drivers/** — the HBC+ battery drivers integration (v2.0, battery type *HomePower*); copy the folder into `/config/custom_components/` of Home Assistant when you use it.

| File | Contents |
| --- | --- |
| `__init__.py`, `config_flow.py`, `slot.py`, `sensor.py`, `binary_sensor.py`, `entity.py`, `store.py`, `const.py` | HBC+'s own code: adding it under Devices & services, the brand per slot from the Batteries view and option E, one driver per slot, the `hbc_bN_src_*` sensors, `binary_sensor.hbc_bN_src_controlled`, the action `hbc_plus_drivers.set`, the safety net and `sensor.hbc_version_hbc_plus_drivers` |
| `homepower/` | HomePower's battery drivers, copied unchanged (MIT licence in `LICENSE.HomePower`, source commit in `VENDORED.md`); `tools/sync-homepower.py` updates them |
| `manifest.json`, `services.yaml`, `strings.json`, `translations/` | The integration's manifest (its version is part `hbc_plus_drivers` in `versions.json`) and the description of `hbc_plus_drivers.set` |

**www/hbc-plus/** — copy into the `www/` folder of Home Assistant.

| File | Contents |
| --- | --- |
| `hbc-plus-dashboard.svg` | The logo in the header of the dashboard, as `/local/hbc-plus/hbc-plus-dashboard.svg` |

**assets/logo/** — the HBC+ logo for the README, GitHub and your own use (SVG and PNG): on light, on dark, one colour, app icon and GitHub social preview.

**docs/**

| File | Contents |
| --- | --- |
| `user-guide.en.md` | This guide in English |
| `gebruikershandleiding.nl.md` | This guide in Dutch |
| `hbc-plus-for-dummies.en.md` | *HBC+ for dummies*: installing, setting up and using HBC+ in plain words (new in v1.3) |
| `hbc-plus-voor-dummies.nl.md` | *HBC+ voor dummies*: the same in Dutch (new in v1.3) |
| `release-notes/` | Short release notes per version, in English (`v1.3.md`) and Dutch (`v1.3.nl.md`) |

## Configuration reference

The phase guard entities below come from `packages/hbc_plus/hbc_battery.yaml`; their settings and status are on the Phase guard view (under *Phase guard settings*), and the defaults are what *HBC+ phase guard: apply defaults* sets. The other HBC+ entities are listed under *Other HBC+ entities*; the strategy settings are explained in *Strategies and settings*.

### Settings

| Entity | Options / range | Default | What it does |
| --- | --- | --- | --- |
| `input_select.house_battery_phase_guard_mode` | Off · Monitor · Enforce | Monitor | Whether the phase rules act |
| `input_select.house_battery_phase_sharing` | One battery per phase · Shared headroom | One battery per phase | One battery per phase, or both within the fuse room |
| `input_select.house_battery_phase_selection` | SoC balance · Fixed order · Rotate daily | SoC balance | How the active battery is chosen |
| `input_number.house_battery_phase_limit_w` | 1000–17250 W | 3680 W | Grid fuse per phase (main fuse): house and batteries together, import and export, same for L1–L3 |
| `input_number.house_battery_phase_circuit_limit_w` | 500–17250 W | 3680 W | Battery circuit per phase: the group the batteries of one phase share; only the batteries count |
| `input_number.house_battery_phase_margin_w` | 0–1000 W | 200 W | Phase limit margin: kept free under both the grid fuse and the battery circuit, for measurement error and load steps |
| `input_number.house_battery_phase_switch_soc_delta` | 1–30 % | 5 % | SoC gap needed to swap the active battery |
| `input_number.house_battery_phase_min_dwell` | 1–120 min | 15 min | Minimum time a battery stays active before a SoC swap |
| `input_select.hbc_b1_phase` … `b6_phase` | L1 · L2 · L3 · Own circuit | B1/B4 L1, B2/B5 L2, B3/B6 L3 | Which phase each battery is on |
| `input_select.hbc_b1_type` … `b6_type` | Marstek Venus E (Modbus) · Marstek Venus E (RS-485) · Zendure · Anker Solix · Sessy · Hoymiles · Generic · Measure only · Not used | B1 Marstek, B2–B6 Not used (the migration sets your v1.x count) | Battery type per slot (v2.0); changed through `_type_pending` and *Apply*, in *Full stop* only |
| `input_text.hbc_b1_device` … `b6_device` | text | empty (= `marstek_mN`) | Marstek device prefix per slot (v2.0) |
| `input_number.hbc_b1_wear_cost` … `b6_wear_cost` | 0–20 ct/kWh | 0 (= `house_battery_wear_cost`) | Wear cost per battery (v2.0) |

The number of batteries follows from the battery types (`sensor.hbc_battery_count`, max 6); `input_number.house_battery_count` follows it for flows that still read it.

### Sensors

| Entity | Source | What it shows |
| --- | --- | --- |
| `sensor.hbc_phase_l1_active` … `l3` | MQTT `hbc/phase/L1` … `L3` | Active battery (B1, B4 or none); attributes standby, mode, room, setpoint, would, reason, since |
| `sensor.hbc_phase_findings` | MQTT `hbc/phase/summary` | Number of phases where HBC+ would act |
| `sensor.hbc_phase_l1_battery_power` … `l3` | Template | Measured sum of battery power on that phase |
| `sensor.hbc_phase_l1_charge_headroom` … `l3` | Template | Charge room under the grid fuse and the battery circuit (same formula as Node-RED) |
| `sensor.hbc_phase_l1_discharge_headroom` … `l3` | Template | Discharge room under the grid fuse and the battery circuit |
| `sensor.hbc_phase_l1_grid_load` … `l3` | Template | Grid power of the phase in % of the grid fuse, for the gauge |
| `sensor.hbc_phase_l1_circuit_load` … `l3` | Template | Battery power on the phase in % of the battery circuit, for the gauge |
| `sensor.house_battery_installed_max_charge_power` | Template | Plain sum of all batteries' max charge power, for comparison |
| `binary_sensor.hbc_phase_limit_exceeded` | Template | On when grid power on any phase is above the grid fuse for 10 s |
| `binary_sensor.hbc_phase_circuit_limit_exceeded` | Template | On when the batteries on any phase draw more than the battery circuit for 10 s |
| `binary_sensor.hbc_phase_l1_battery_overload` … `l3` | Template | On when the batteries overload that phase for 10 s; triggers *Full stop* on Enforce |
| `binary_sensor.hbc_phase_unprotected` | Template | On when two or more batteries on one phase can together exceed the battery circuit limit and the phase guard is not on *Enforce*; attribute `phases` names them |
| `script.hbc_phase_guard_defaults` | Script | Resets all HBC+ settings and the phase map to the defaults |

The template sensors and the alarm run in Home Assistant only, so they keep working when Node-RED is down. The MQTT status sensors are display-only and excluded from the recorder, and so are the per-phase battery power and headroom sensors: the Phase guard view only shows their current value (P5).

### Other HBC+ entities

| Entity | Package | What it is |
| --- | --- | --- |
| `sensor.hbc_last_run` | `hbc_control.yaml` | Time of the last HBC+ heartbeat (MQTT `hbc/heartbeat`) |
| `binary_sensor.hbc_heartbeat_stale` | `hbc_control.yaml` | On when there was no heartbeat (no good control cycle) for more than 5 minutes; in *Full control* this hands the batteries back to their firmware |
| `sensor.hbc_health` | `hbc_control.yaml` | Health of the control loop from MQTT `hbc/health`: `ok`, `warning` or `error` (3+ errors in 10 minutes); attributes `errors_10m`, `warnings_10m`, totals, `last_error`, `last_warning`; v1.3: `flows_version`, `packages_version`, `version_ok`, `version_issues`, `flow_versions` (every tab and its version, v1.3). Unavailable when nothing came in for 15 minutes (v1.3.2) |
| `sensor.hbc_package_version` | `hbc_control.yaml` | v1.3: the newest HBC+ version installed (package files and flows); attributes `files` (version per package file), `flows` and `mixed` (true when major.minor differs). The update check compares GitHub with it |
| `sensor.hbc_version_<file>` | every package file | v1.3: version of that package file, for example `sensor.hbc_version_hbc_battery`; *HBC+ health* checks each against the flows, and the *Software versions* box on the Settings view (*Show details*) lists them |
| `sensor.hbc_release_number` | `hbc_control.yaml` | v1.3: the installed release as a number (major × 100 + minor: 1.3 = 103), for the dashboard's check of its own version |
| `sensor.hbc_latest_version` | `hbc_control.yaml` | v1.3: tag of the latest published HBC+ release on GitHub, asked at start and every 6 hours; attribute `html_url` (its release notes) |
| `sensor.hbc_release_manifest` | `hbc_control.yaml` | v1.3: the release in `versions.json` at that tag; attribute `parts` (every part and its version) |
| `sensor.hbc_outdated_parts` | `hbc_control.yaml` | v1.3: number of installed parts older than the latest release of your version line; attribute `parts` (`file: installed → release`) |
| `sensor.hbc_marketplace` | `hbc_control.yaml` | v1.3: number of required Marketplace items not found; attribute `items` (per item `name`, `type`, `entity`, `installed`, `latest`, `status`: *ok*, *update* or *not found*), read from each item's Marketplace update entity |
| `sensor.hbc_component_updates` | `hbc_control.yaml` | v1.3: how many Marketplace items, apps (Mosquitto broker, Node-RED) and external controllers (Batterijplan, HELIOS) have a newer version; attribute `items` (name, type, installed, latest). Shown as a blue line under *Status & control* |
| `sensor.hbc_apps` | `hbc_control.yaml` | v1.3: number of required apps and services that do not work (MQTT not set up or not connected, Node-RED not reporting for 11 minutes); attribute `items` (per item `name`, `type`, `installed`, `latest`, `status`: *ok*, *update*, *not set up*, *not connected*, *not running*, *unknown*, or for an app without a Supervisor update entity *not an app* / *standalone*) |
| `sensor.hbc_release_dashboard_number` | `hbc_control.yaml` | v1.3: the dashboard version of that release as a number, for the dashboard's own update notice |
| `binary_sensor.hbc_update_available` | `hbc_control.yaml` | v1.3: on when GitHub has a newer release or a part is outdated; attributes `newer`, `outdated`, `installed`, `latest`, `release_url` |
| `input_boolean.house_battery_control_show_price_list` | `hbc_control.yaml` | The *Prices* badge on the Overview: shows or hides the price list (*Price marks*) in the fourth column |
| `input_text.house_battery_strategy_active_sub_strategy` | `hbc_control.yaml` | The sub-strategy HBC+ runs now, written by Node-RED; `sensor.hbc_control_state` shows it in friendly words |
| `input_select.hbc_control_mode` | `hbc_dashboard.yaml` | *Control mode*: Manual, Schedule (Timed), Price (strategy `Dynamic`) or External; writes and follows `input_select.house_battery_strategy` |
| `input_select.hbc_external_controller` | `hbc_dashboard.yaml` | Controller with *External*: No controller (both buttons off: Price, HBC+ alone), HELIOS (strategy Helios) or Batterijplan (Price, and `switch.batterijplan_live` on); the buttons toggle it with `script.hbc_external_toggle` |
| `input_select.hbc_manual_mode` | `hbc_dashboard.yaml` | The mode with control mode *Manual*: Self-consumption, Solar only, Zero import, Standby, Charge, Charge deadline, Sell, Stop |
| `sensor.hbc_control_state` | `hbc_dashboard.yaml` | What runs now in friendly words (*Strategy* badge). With Schedule and Price it is always the sub-strategy: what Node-RED reports, or, until it does, the one your settings pick for this period or price class. Badge texts: *Self-consumption*, *Solar only*, *Zero import*, *Standby*, *Charge*, *Charge deadline*, *Sell*, *Stop*, *Charge only*, *Discharge only*, *Peak shave*, *HELIOS*, *Self-test*; attributes `control_mode`, `mode`, `reason` and `override` (what overrules your choice now) |
| `binary_sensor.hbc_override_active` | `hbc_dashboard.yaml` | On while a hold, the EV stop trigger, the price guard or a phase overload runs another strategy than your choice (*Override* on the Overview) |
| `sensor.hbc_control_mode_shown` | `hbc_dashboard.yaml` | The control mode as the *Control mode* badge shows it: your choice, but with *External* the chosen controller: *Helios* or *Batterijplan* (also when it cannot steer), or *Price* with both buttons off (attribute `chosen`: your choice) |
| `sensor.hbc_external_version_helios`, `sensor.hbc_external_version_batterijplan` | `hbc_dashboard.yaml` | Version of the external controller, shown under its button and in the *Software versions* list: `v<version>`, *Installed* (no version reported) or *Not installed*; attribute `source` says where it came from. HELIOS: the HELIOS Optimizer version (`input_text.helios_optimizer_version`, else attribute `version` of `input_number.helios_optimizer_energy_plan`, else the version marker of a HELIOS tab outside HBC+: `sensor.hbc_health`, attribute `external_versions`; *Not installed* without the HELIOS Optimizer helpers). Batterijplan: its device's software version, the attribute `versie` of `sensor.batterijplan`, or its HACS update entity |
| `binary_sensor.hbc_helios_plan_ok` | `hbc_dashboard.yaml` | v1.3: on when HELIOS has a plan HBC+ may run: the sub-strategy in `input_select.helios_optimizer_hbc_sub_strategy` is an HBC+ sub-strategy and HELIOS wrote its helpers less than 45 minutes ago (it writes every 15 minutes). Read by the *HBC+ Strategy Helios* flow on every cycle and by the dashboard; off = *Full stop*. Attributes `reason` (`ok`, `not_installed`, `no_plan`, `unknown_strategy`, `stale`) and `age_min` |
| `sensor.hbc_steered_by` | `hbc_dashboard.yaml` | Who decides now: HBC+, Battery (Firmware control), Manual (Manual control), Batterijplan or HELIOS. A chosen external controller that is not there (not installed, *Live* off, no HELIOS plan) counts as HBC+ (the batteries then stop); the price chart of whoever it names has the blue frame |
| `sensor.hbc_controller_shown` | `hbc_dashboard.yaml` | v1.3: the *Controller* badge: *HBC+* whenever HBC+ steers the batteries (*Full control*), also with *External* + *HELIOS* or *Batterijplan* (the *Control mode* badge names those); *Battery* or *Manual* when the battery's own firmware decides |
| `binary_sensor.hbc_helios_flow_missing` | `hbc_dashboard.yaml` | On when Node-RED reports its tabs (`sensor.hbc_health`, attribute `flow_versions`) but the tab *HBC+ Strategy Helios* is not among the active ones (and no HELIOS tab outside HBC+ registers either). Attribute `reason`: `no_flow` or `none`. The *HELIOS* button then gets a red border and the Overview shows *No active HELIOS flow in Node-RED* |
| `sensor.hbc_home_power`, `input_text.hbc_pv_power_entity_id` | `hbc_control.yaml` | *Home power* on the Overview (W): grid (import positive) + batteries (discharging positive) + solar. Set your solar power sensor (W) in *Setup*, step 3 on the Settings view (it shows whether the sensor is found, with its value); without it, power used straight from the panels is not counted. Attribute `solar_included` |
| `input_boolean.hbc_dashboard_mode` | `hbc_dashboard.yaml` | *Dashboard mode*: on after every restart; the Overview shows Status & control, Now, and the column chosen with the *Batteries*, *Prices* or *Strategies* badge (none after a restart or on switching it on). The *Configure* badge turns it off: the 2nd column then shows the settings of the active control mode; the *Dashboard* badge turns it back on |
| `input_boolean.hbc_show_batteries`, `input_boolean.hbc_show_strategy` | `hbc_dashboard.yaml` | The *Batteries* and *Strategies* badges; with *Prices* they share the fourth column, one at a time |
| `input_boolean.hbc_show_alert_info`, `input_boolean.hbc_show_steering_info`, `input_boolean.hbc_show_missing_info` | `hbc_dashboard.yaml` | Tap an alert, or the Batterijplan or HELIOS line, to show or hide its details ; `input_boolean.hbc_show_selftest_details` does the same for the setup check and the self-test alert, `input_boolean.hbc_show_phase_test_details` for the battery phase test (`input_boolean.hbc_show_phase_details` is no longer used by the English dashboard: the phase details are a popup on the phase heading) |
| `sensor.hbc_energy_prices_data` | `hbc_control.yaml` | The current price list for the dashboard; attribute `status` is `ok`, `stale` or `no_data` |
| `binary_sensor.hbc_price_data_missing` | `hbc_control.yaml` | On when a tariff source is chosen but no valid prices are available |
| `input_text.house_battery_strategy_dynamic_price_sensor` | `hbc_control.yaml` | Optional: pins the price sensor for Price (see R4) |
| `input_text.hbc_strategy_arbiter` | `hbc_control.yaml` | State of the Strategy arbiter, restored after a restart |
| `input_boolean.house_battery_control_has_node_red` | `hbc_control.yaml` | Turned on by the Start flow once it runs; used by the *Setup* checklist |
| `sensor.hbc_time` | `hbc_control.yaml` | Local time (HH:MM) for the *Time* badge on the dashboard views |
| `sensor.hbc_self_test_status` | `hbc_battery.yaml` | Self-test: `running`, `ok`, `warnings`, `errors` or `aborted`; attribute `checks` (id, label, result, info) |
| `sensor.hbc_self_test_phases` | `hbc_battery.yaml` | Phase detection: `ok`, `mismatch`, `uncertain`, `skipped`, `not_started`, `timeout`, `aborted`; attribute `batteries` (measured and set phase, rise per phase, note) |
| `sensor.hbc_self_test_open_errors`, `sensor.hbc_self_test_open_warnings` | `hbc_battery.yaml` | v1.3.1: number of errors and warnings of the last self-test shown on the Overview; attribute `items` |
| `sensor.hbc_self_test_phase_changes` | `hbc_battery.yaml` | Number of batteries whose measured phase differs from the phase map now; shows *Apply phase map* |
| `sensor.hbc_load_profile` | `hbc_savings.yaml` | Learned days; attributes `wd` / `we` (96 quarter averages, W), `days_wd`, `days_we` |
| `sensor.hbc_load_forecast` | `hbc_savings.yaml` | Expected use, next 24 h (kWh); attribute `forecast` (96 × W from `start`), `learned` |
| `sensor.hbc_load_forecast_expensive` | `hbc_savings.yaml` | Expected use in the coming expensive quarters (kWh) |
| `binary_sensor.hbc_managed_by_batterijplan` | `hbc_prices.yaml` | On while Batterijplan (Live) steers; attributes `action_now` (L, O, H, V, Z), `solar_override` |
| `binary_sensor.hbc_batterijplan_missing` | `hbc_prices.yaml` | On when Batterijplan is not installed (`switch.batterijplan_live` does not exist). The *Batterijplan* button then gets a red border and the Overview shows *Batterijplan is not installed* |
| `binary_sensor.hbc_batterijplan_issue` | `hbc_prices.yaml` | v1.3: on when *External* + *Batterijplan* is chosen but Batterijplan cannot steer for 1 minute: not installed or *Live* off (attribute `reason`: `not_installed`, `live_off` or `none`). The automation *HBC+ Batterijplan: stop the batteries while Batterijplan cannot steer* (`hbc_dashboard.yaml`) then runs *Full stop*, and back to Price when it turns off; the *Batterijplan* button gets a red border |
| `input_boolean.house_battery_dynamic_use_load_forecast`, `input_number.house_battery_load_forecast_margin`, `script.hbc_load_profile_reset` | `hbc_savings.yaml` | Price uses the forecast (off by default), margin (default 15 %), forget the profile |

### Grid Clock feed and price guard (v1.2)

| Entity | Package | What it is |
| --- | --- | --- |
| `input_select.house_battery_gridclock_zone` | `hbc_prices.yaml` | Zone of the Grid Clock feed (NL, BE) |
| `input_select.house_battery_gridclock_provider` | `hbc_prices.yaml` | Supplier; options filled by Node-RED from `index.json` |
| `input_select.house_battery_gridclock_grid_operator` | `hbc_prices.yaml` | BE grid operator; its ct/kWh is added to the buy price |
| `input_text.house_battery_gridclock_provider_slug`, `…_grid_operator_name` | `hbc_prices.yaml` | The remembered choices (written by Node-RED) |
| `sensor.hbc_grid_clock_feed` | `hbc_prices.yaml` | Last feed fetch: `ok`, `not modified` or `error`; attributes reason, supplier, prices until |
| `sensor.hbc_energy_export_price_now` | `hbc_prices.yaml` | Sell price of the current quarter |
| `sensor.hbc_energy_market_price_now` | `hbc_prices.yaml` | v1.3: bare market price of the current quarter (Grid Clock `spot`); unavailable with other sources |
| `binary_sensor.hbc_sell_prices_separate` | `hbc_prices.yaml` | On when the price list has sell prices that differ from the buy prices |
| `input_select.house_battery_price_guard_mode` | `hbc_prices.yaml` | Off (default) · Monitor · On |
| `input_number.house_battery_price_guard_import_threshold`, `…_export_threshold` | `hbc_prices.yaml` | Thresholds in ct/kWh (0–20, default 0) |
| `sensor.hbc_price_state` | `hbc_prices.yaml` | `normal`, `export_negative` or `import_negative`; attributes `until`, `next_negative`, `buy`, `sell` |
| `sensor.hbc_price_guard` | `hbc_prices.yaml` | What the guard did last cycle: `override`, `would` or `none`; attributes `action`, `reason` |
| `binary_sensor.hbc_export_price_negative`, `binary_sensor.hbc_import_price_negative` | `hbc_prices.yaml` | Price state as on/off, for automations and PV limiters |
| `binary_sensor.hbc_pv_curtail_advised` | `hbc_prices.yaml` | Feeding in costs money and the batteries are full |
| `binary_sensor.hbc_phase_shared` | `hbc_prices.yaml` | A phase carries two batteries in the phase map |
### Notifications, strategy holds, calibration and savings (v1.3)

| Entity | Package | What it is |
| --- | --- | --- |
| `input_text.house_battery_notify_targets` | `hbc_control.yaml` | Where HBC+ notifications go: notify actions or notify entities, comma-separated; empty = `notify.notify` (v1.3) |
| `script.hbc_notify` | `hbc_control.yaml` | Sends an HBC+ notification (`title`, `message`) to every target; used by all HBC+ automations and the Oscillation Guard (v1.3) |
| `script.hbc_notify_send` | `hbc_control.yaml` | One target of `script.hbc_notify`, so a wrong target stops no other notification (v1.3.2) |
| `script.hbc_strategy_hold`, `script.hbc_strategy_release` | `hbc_control.yaml` | Hold or release a strategy through the Strategy arbiter from HA (v1.3); the same over MQTT `hbc/arbiter/request`, answers on `hbc/arbiter/result` (MQTT only with `input_boolean.hbc_allow_mqtt_requests` on) |
| `input_boolean.hbc_allow_mqtt_requests` | `hbc_control.yaml` | Accept strategy requests over MQTT; off by default (v1.3.2) |
| `sensor.hbc_strategy_holds` | `hbc_control.yaml` | Number of active holds; attributes `base` and `holds` (requester, strategy, active, expires) (v1.3) |
| `input_select.house_battery_calibration_mode` | `hbc_battery.yaml` | Off · Notify · Auto (default) |
| `input_number.house_battery_calibration_days`, `input_datetime.house_battery_calibration_deadline` | `hbc_battery.yaml` | Calibrate after (default 14 days), full by (default 07:00) |
| `sensor.hbc_b1_last_full` … `_b6_` | `hbc_battery.yaml` | When the battery last reached its charge cutoff |
| `sensor.hbc_b1_usable_soc` … `_b6_` | `hbc_battery.yaml` | Usable state of charge, shown as *Usable SoC* on the Overview battery cards (badge next to *Battery values*; default is the battery's own SoC, `input_boolean.hbc_show_usable_soc`): 0 % at the discharging cutoff, 100 % at the charging cutoff, negative below the discharging cutoff (attributes `soc`, `cutoff`) |
| `sensor.hbc_battery_fleet_usable_soc` | `hbc_battery.yaml` | Usable SoC of all batteries (usable energy / max usable energy); the scale of the SoC fields of Charge, Sell and Charge Deadline |
| `sensor.hbc_calibration_due`, `sensor.hbc_calibration_status` | `hbc_battery.yaml` | Number of batteries due (attributes `batteries`, `days`); readable status |
| `input_text.hbc_calibration_state`, `…_saved` | `hbc_battery.yaml` | Plan and saved settings, written by the automations |
| `sensor.hbc_savings_total` | `hbc_savings.yaml` | Saving since installation (EUR); attributes `cost_with`, `cost_without`, `pv_stored_kwh`, `grid_charged_kwh`, `last_quarter`, `quarters_missing` |
| `sensor.hbc_savings_today`, `_month`, `_year` | `hbc_savings.yaml` | Saving per day, month, year (utility meters) |
| `sensor.hbc_cost_with_battery_today` / `_month`, `sensor.hbc_cost_without_battery_today` / `_month` | `hbc_savings.yaml` | Energy cost with and without batteries |
| `sensor.hbc_pv_stored_energy_month`, `sensor.hbc_grid_charged_energy_month` | `hbc_savings.yaml` | Stored PV and grid charging per month (kWh) |
| `sensor.hbc_grid_import_energy`, `…_grid_export_energy`, `sensor.hbc_battery_charge_energy`, `…_discharge_energy` | `hbc_savings.yaml` | Energy counters (kWh) |
| `sensor.hbc_round_trip_efficiency` | `hbc_savings.yaml` | Round-trip efficiency over 7 days (%), with `warning` |
| `sensor.hbc_b1_round_trip_efficiency` … `b6` | `hbc_savings.yaml` | v2.0: round-trip efficiency of one battery (%), with `status` (`ok`, `low`, `check`, `little`, `collecting`, `changed`) |
| `sensor.hbc_b1_charge_energy`, `…_discharge_energy` … `b6` | `hbc_savings.yaml` | v2.0: energy counters per battery (kWh, AC side) |
| `sensor.hbc_suggested_minimum_spread`, `input_number.house_battery_wear_cost`, `script.hbc_apply_suggested_spread` | `hbc_savings.yaml` | Suggested *Minimum spread* (attribute `basis`: `loss_in_spread` or `wear_only`), wear cost, and the script that applies the suggestion |
| `input_boolean.house_battery_dynamic_use_efficiency` | `hbc_savings.yaml` | Price pairs on efficiency × high − low (off by default) |
| `input_boolean.house_battery_control_power_limit_import_follow_peak`, `input_number.house_battery_control_power_limit_import_follow_band` | `hbc_control.yaml` | *Follow month peak* (off by default) and *Bandwidth before raising* (0–2000 W, step 50) |
| `input_number.house_battery_control_power_limit_import_base`, `input_text.house_battery_control_power_limit_import_raised_month` | `hbc_control.yaml` | Your own import limit, saved at the first raise of the month, and the month (`YYYY-MM`) while the limit is raised; written by the automations *HBC import limit: raise to month peak* and *restore at new month* |
| `sensor.p1_meter_peak_demand_current_month` | your P1 integration or `hbc_config.yaml` (option C) | Highest 15-minute import average this month (W or kW), read by *Follow month peak* |
| `input_select.hbc_captar_limit_type`, `input_number.hbc_captar_minimum_peak`, `input_number.hbc_captar_margin` | `hbc_control.yaml` | *Limit type* (Instant or Quarter budget; default once per region: Quarter budget for Fluvius), *Minimum billed peak* (0–5000 W, default 2500 W) and *Safety margin* (0–20 %, default 5 %) |
| `sensor.hbc_captar_allowed_power`, `sensor.hbc_captar_quarter_used`, `sensor.hbc_captar_target`, `sensor.hbc_captar_last_quarter` | `hbc_control.yaml` (MQTT `hbc/captar`, `hbc/captar/last_quarter`) | Quarter budget now: allowed import power (all figures as attributes: `target_w`, `budget_wh`, `used_wh`, `used_pct`, `forecast_w`, `quarter_end`, `source`, `status`), share used, target, and the average of the quarter that just ended |
| `input_text.house_battery_captar_default_for` | `hbc_control.yaml` | The region the *Limit type* default was applied for; written by automation `hbc_captar_default`, do not edit |
| `sensor.p1_meter_average_demand` | your P1 integration or `hbc_config.yaml` (option C) | Average import of the current quarter so far (W), read by the quarter budget; optional |

### Choosing values

- **Grid fuse:** your main fuse per phase in A × 230 V (3 × 16 A → 3680 W, the default; 3 × 25 A → 5750 W; 3 × 32 A → 7360 W). A grid connection has the same fuse on every phase, so one value covers L1–L3.
- **Battery circuit:** the breaker of the group the batteries of one phase share (16 A → 3680 W). Anything else on that group is not measured, so raise the margin if there is. No separate battery group? Use the grid fuse value.
- **Margin:** 200 W covers meter error and small steps; it applies to both limits. Raise it if one of the alarms fires while batteries run at full power.
- **Swap delta and dwell:** lower values balance SoC more tightly but cause more handovers (relay clicks). The defaults give at most one swap per 15 min per phase.
- **Own circuit:** use it for a battery on a dedicated group that does not share the main-fuse phase with a partner. It is never limited by the phase rules.

## Commissioning: from Monitor to Enforce

Run HBC+ in *Monitor* for a few days before any two batteries share a phase. With one battery per phase, Enforce changes nothing either, so you can test the plumbing for free.

1. **Check the measurements.** On the Phase guard view, the power of each battery in the list under its phase must match that battery's own power sensor, and *Grid vs fuse* × the fuse must match your meter (for example 10 % of 7360 W = 736 W). Check the signs: charging shows positive battery power, import shows positive grid power.
2. **Watch Monitor for a few days.** In Node-RED, the status of *HBC+ phase planner* and *HBC+ phase guard* shows `would: …`. With one battery per phase, the active battery must always be that battery and `sensor.hbc_phase_findings` should stay at 0 except when the fuse room binds. A notification *HBC+: phase overload (Monitor)* means a phase stayed above its limit with the batteries part of the cause: check the grid fuse and battery circuit first, because on *Enforce* that switches to *Full stop*.
3. **Switch to Enforce** under *Phase guard settings* on the Phase guard view. Nothing should change while each phase has one battery.
4. **Add the second battery on a phase** (for example B4 on L1): create its `marstek_m4_*` entities, set B4's type to *Marstek Venus E (RS-485)* or *Marstek Venus E (Modbus)* and apply it, set `input_select.hbc_b4_phase` = L1.
5. **Test, in this order**, while watching the Phase guard view:
   - [ ] Charge at max power: one battery per phase charges, the partner idles at 1 W, then stops
   - [ ] Sell at max power: the fuller battery discharges
   - [ ] Self-consumption with a 4 kW load on one phase
   - [ ] Charging with a 2 kW load on L1: the cap must drop to about 1480 W
   - [ ] Full stop
   - [ ] RS485 off on the active battery: the partner takes over after break-before-make
   - [ ] Unplug the active battery's network: the partner must stay blocked and the phase idles
6. **After batteries 5 and 6**, check overnight that Charge Deadline books enough cheap slots for the per-phase max power.

Always run the dashboard and the HA alarms while testing: `binary_sensor.hbc_phase_limit_exceeded` and `binary_sensor.hbc_phase_circuit_limit_exceeded` show a red alert on the Phase guard view and the Overview after 10 s above their limit.

## Dashboard

The *Home Battery Control Plus* dashboard opens on the Overview, for everyday use. The other views, *Batteries*, *Phase guard*, *Savings*, *PID Control*, *Node-RED log*, *Tariff & price guard*, *Peak shaving*, *Setup* and *Connections*, are sub-views (*History* too: its tile is on *Savings*): open them with the tiles under *Settings & details* on the Overview, below the controls, and go back with the arrow at the top left. The arrow returns to the page you came from, at the same scroll position; if you opened a sub-view directly, from a bookmark or notification, it opens the Overview at the top. It comes in English (`hbc_plus.yaml`) and Dutch (`hbc_plus.nl.yaml`); this section uses the English names. Every view shows the badges *Health* (`sensor.hbc_health`: green border on *ok*, red otherwise; tap it for its history. The status comes in over MQTT, which carries no cause, so Home Assistant's *What happened* always says *No cause was recorded*; the automation *HBC+: explain health changes in the logbook* therefore adds an entry next to every change in *Activity*, with the counts, the last warning or error, a version problem and the fix hint), *Controller* (who steers the batteries: *HBC+*, *Battery* or *Manual*, `sensor.hbc_controller_shown`; *HBC+* also with control mode *External*, whose controller the *Control mode* badge names. Tap it, like the *Control mode* badge, for Home Assistant's details window: its history and activity show who steered when), *Control mode* (*External* only while HELIOS or Batterijplan really steers; otherwise HBC+ runs Price and the badge says *Price*, `sensor.hbc_control_mode_shown`), *Strategy* (what runs now, in friendly words) and *Time*. The sub-views show the same badges, and Node-RED log has *Live* on a second row. The Overview also has *Dashboard mode* and, with that off, *Batteries*, *Prices* and *Strategies*.

**Info popups.** A heading with an ⓘ or a grey line under it opens a popup when you tap it (browser_mod): what the setting or card is for, and at the end *More in the user guide*, a link to the matching section of this guide. Headings that open another view or a link keep doing that.

| View | What it is for |
| --- | --- |
| Overview · Status & control | Alerts on top, only when there are any; the *Strategy & Control* heading (ⓘ: what the alerts mean), *Controller* (*HBC+* = Full control, *Battery* = Firmware control, *Manual* = Manual control), *Control mode* (Manual, Schedule, Price, External), *Override* and *Held by*, the *Managed by Batterijplan* or *HELIOS* line, and the price chart under *Pricing* with its legend |
| Overview · Settings & details | *About these tiles* (ⓘ: what each tile opens and shows) and three rows of tiles that open the sub-views: *Batteries* (the battery's own SoC, over all batteries), *Phase guard* (the guard mode) and *Peak shaving* (*Import*, *Export*, *Import + export* or *Off*); *Savings* (the amount this month), *Tariff Source* (opens the Tariff & price guard view and shows the chosen source, such as *Grid Clock*) and *Connections*; *PID Control* (the preset in use), *Node-RED log* (*ok*, or the number of errors in the last 10 minutes, or of warnings when there are no errors; *not running* within 2.5 minutes after Node-RED or the *HBC+ Home Battery Start* tab stops, or when the connection with MQTT or Home Assistant is down) and *Setup* (the result of the last setup check). The icons show the status in color: *Batteries* green from 70 %, yellow from 30 %, red below; *Savings* green when positive, red when negative; *Phase guard* yellow on *Monitor*, green on *Enforce*; *Tariff Source* follows the price guard: yellow on *Monitor*, green on *On*; *Peak shaving* green when the import limit, the export limit or both are on; *PID Control* green while the PID runs, that is, it wrote its error signal (`input_number.house_battery_control_error_signal`) in the last 3 minutes while HBC+ steers; *Node-RED log* green when *ok*, yellow with warnings, red with errors or *not running*; *Setup* green when every setup step is done and the check is ok, yellow with warnings, red with errors. In every other case, and for *Connections*, the icon keeps its normal color |
| Overview · control mode | The settings of the chosen control mode: the mode tiles (*Manual*); the periods A–E (*Schedule*), with a status box for the period now and the other periods; the strategies for regular, cheap and expensive periods (*Price*), with a status box for the quarter now and the next cheap and expensive block (*Now: Regular quarter · Self-consumption*, *Next cheap: tomorrow 02:00–05:00 (Charge)*); or the choice *HELIOS* or *Batterijplan* with its status (*External*). *Charge*, *Charge Deadline* and *Sell* each start with a status box: the goal and what is left (*Charging to 90 % · 3.2 kWh to go*), the window, plan and expected time (*Ready by 07:00*), and what runs afterwards. The card of what runs now has a blue frame: the price class of the current quarter (*Price*) or the active period (*Schedule*, one card per period and one for *Rest of the day*) |
| Overview · Now | Only in *Dashboard mode*: battery energy (time left, usable kWh and usable SoC, negative below the discharging cutoff, and with Grid Clock the average price), grid and battery power now, control mode and strategy over 12 hours, the PID output, the last 24 hours and, with *Controller* on *HBC+*, the *Next quarter* tile (the strategy for the next quarter and why) |
| Overview · third column | One of three, chosen with the badges: *Batteries* (usable SoC, power, max power and phase per battery, and the guides), *Prices* (the price list, *Price marks*) or *Strategies* (goals and follow-up strategy for Charge, Charge Deadline and Sell, as far as the control mode uses them; the strategy that runs now has a blue frame, and in *Dashboard mode* it is the only one shown, with Self-consumption, Solar only, Zero import, Standby and Stop as one blue card). Only one is shown: the badge of the open one is highlighted. Turning one on turns the other two off, and HBC+ checks this again when Home Assistant starts. With HELIOS there is no *Strategies* column |
| Batteries (sub-view) | *Round-trip efficiency* (status box, *Price uses measured efficiency*, *Wear cost* and the suggested *Minimum spread*), *Battery calibration* (plan and days since full per battery, *Battery calibration settings* folded, with *Calibrate now*), *Battery life* (charging order, idle and switching), and per battery a card headed with its type: what it does now (*B1 · L1 · discharging 739 W*), a bar of its usable range (discharge cutoff to charge cutoff, with the usable kWh) and how full it is within it (*84 % · 3.7 kWh left*), the max power out and in (*Max power: out 2.5 kW, in 2.5 kW*), its efficiency over 7 days with the energy in and out, and a folded *B1 settings* row (B2, B3 …) with the battery type and *Apply type*, the settings of that type, the phase, the wear cost, *Stop discharging at*, *Stop charging at*, the max discharge and charge power and *Separate breaker* with its *Breaker value* (v1.4) |
| PID Control (sub-view) | A status box with the preset and its values (green within the safe range, amber above it), *PID preset* with *Gains* (Kp, Ki, Kd) and *Smoothing and target* folded below it, and the PID history |
| Phase guard (sub-view) | The L1 · L2 · L3 cards, *Phase guard settings* (overload alerts, one status box with the guard mode, batteries per phase, findings, grid fuse, battery fuse and margin, then the settings) and the *Battery phase test* (one result line, details on tap) |
| Peak shaving (sub-view) | The grid power limits for import and export, each with a status box (*Import limit 2.500 W*, *Raised to 2.900 W (month peak)*, *Export peak shaving is off*). The import card has *Import peak shaving* and *Limit type* on top and the numbers folded under *Limits* and *Month peak* (with *Month peak (15 min)*); with *Quarter budget* its status box ends with *This month* and *Settings* (*max 25.000 W · min 2.500 W · margin 5 %*). W and Wh values in the status boxes use a dot as thousands separator |
| Savings (sub-view) | Three columns. Money: one card with the saving today, this month and this year and today's energy cost with and without batteries, with Grid Clock also the energy in the batteries, its average price and how much of it is solar, then *Last 30 days* (saving per day, net total in the header). Energy: *Charged per month* (this month in the chart header, the last 12 months as bars). The load forecast: status box, chart per quarter in kW (next 24 hours and expensive quarters in the header) and the switch. Numbers use a dot for thousands and a comma for decimals |
| History (sub-view) | Opens from *Savings*, with the tile *History & replay*. Status of the history writer (database, last write, the error if any), the history settings (database, extra columns), tables A and B as HBC+ stored them, and the *Replay* (v2.0) |
| Setup (sub-view) | The *Setup* checklist (once finished: a status box with the nine setup steps and *Show onboarding details*), the *Setup check* ([Setup self-test](#setup-self-test)), then *Software versions* (a status box, green *HBC+ v2.0.0 · all parts in order* with the dashboard, flows, package files, Marketplace items and apps, amber with what to check, blue when a new release is out; *Show software version details* opens the full list: the HBC+ release, then the dashboard, each Node-RED tab, each package file, each Marketplace item and each app with its version, grouped under *Node-RED flows*, *Package files*, *Marketplace* and *Apps*; a part of another release or missing in red, a newer Marketplace version in orange), and below it the next step of an update and the buttons *Check Node-RED tabs*, *Update Node-RED tabs* and *Put the previous tabs back* (v1.4) |
| Connections (sub-view) | *EV stop trigger*, *MQTT requests* and *Notifications*. Like the price guard, each starts with a status box that says in words how it stands (for example *Sending to notify.notify (default)*, *Car not charging · Full stop when it starts*, *Price guard is off · Next negative price: …*), with a warning when something needs a look (an entry that is not a notify action, an EV sensor without a value, price guard *On* without Grid Clock). |
| Tariff & price guard (sub-view, opened with the *Tariff Source* tile; called *Settings* before v1.4) | 1st column: *Tariff data source* (on the Overview before v1.4) with a status box (*Grid Clock · Zonneplan*, the zone, the grid operator in Belgium and until when prices are in; amber when the feed reports an error, red without a source), the source, and *Details* folded below it. 2nd column: *Price guard settings*: a status box (the next negative price, or what the guard does now and, on *On*, why it does not act), the mode, with *Thresholds* folded below it (hidden while it is *Off*). The phase guard settings are on the Phase guard view. |
| Node-RED log (sub-view, called *Logging* before v1.4; elsewhere in this guide *the Node-RED log* means Node-RED's own log) | *Errors & warnings*: the different messages behind the count on the tile, with how often and when each last came, also without *Live* (v1.4); then *Flow trace* and *Insights*: the route the last tick took and the explanations of each node; press the *Live* badge (*Insights mode*, off again after 5 min) |

**Dashboard mode** (`input_boolean.hbc_dashboard_mode`) is on after every restart of Home Assistant: the Overview then shows *Status & control* and *Now*, and as 3rd column whatever you open with *Batteries*, *Prices* or *Strategies* (one at a time; the badge of the open one is highlighted, and after a restart or on switching Dashboard mode on, none is open). With control mode *External* and *HELIOS* or *Batterijplan* on, the chart under *Pricing* is then that controller's plan chart instead of the HBC+ chart. The badges sit in two rows: *Health*, *Controller*, *Control mode*, *Strategy*, *Quarter* and *Time* on top (blue), the switches *Dashboard*/*Configure*, *Batteries*, *Prices*, *Strategies* and *Info & guides* below (grey; amber while open). Switch Dashboard mode off with the *Configure* badge to reach every setting; pressing a *Controller* or *Control mode* button switches it off too (`script.hbc_dashboard_select`), so the settings of your choice show right away: *Now* then makes room for the settings of your control mode (Manual, Schedule, Price or External), and the 3rd column keeps what you had open; switching back to Dashboard mode empties it. The *Info & guides* badge shows or hides the links to the guides at the bottom of that column, in both modes; it is off by default. The *Dashboard* badge switches it back on.

Under the *Status & control* title, the **Strategy & Control** heading (ⓘ) opens a popup that explains this part of the Overview: it shows warnings (orange), errors (red) and information (blue), and you click an item for more details. On the Overview, alerts appear only when something needs attention, each as one line. Tap it to show or hide the details (the full text and, for known problems, a *Fix* line). Every view opens with everything folded: the folded settings rows start closed on every page load, and details you unfolded (alerts, the Batterijplan or HELIOS line, the self-test details) fold away again 5 minutes after your last tap and after a restart of Home Assistant:

- **Setup: N of 6 steps done** — until you finish the *Setup* checklist; the link opens the Settings view.
- **HBC+ is not steering the batteries** — no good control cycle while *Controller* is *HBC+* (*Full control*): Home Assistant has handed the batteries back to their own firmware. HBC+ runs a control cycle on every update of `sensor.p1_meter_power`, so when the P1 meter is unavailable or has sent no new value for more than 5 minutes, the message says so: check the P1 meter and its integration in Home Assistant (reload it). Otherwise, check that Node-RED runs. While this message shows, the Batterijplan and HELIOS lines are hidden.
- **HBC+ logged a problem** or **HBC+ keeps logging errors** — `sensor.hbc_health` is on *warning* or *error*; the alert shows the counts of the last 10 minutes, the latest message with its time (*Latest at 10:53 (58 seconds ago)*), and for known problems a *Fix* line. The counts cover 10 minutes, so after you fix the cause the alert turns blue (*No new HBC+ errors since …*) about 90 s after the last message and disappears 10 minutes after it, with the time when it will clear.
- **Phase fuse overloaded** and **Battery circuit overloaded** — the same alarms as on the Phase guard view.
- **EV is charging** — the EV stop trigger is active and overrules the strategy.
- **Shared phase without protection** — orange, under *Status & control*: two or more batteries share a phase and can together go above the battery circuit limit, while the phase guard is *Off* or on *Monitor* (`binary_sensor.hbc_phase_unprotected`). Set *Guard mode* to *Enforce*, or lower the max power of those batteries. New in v1.3.2.
- **No energy prices** — `binary_sensor.hbc_price_data_missing` is on; Price runs its *Regular period* mode (see R3). Tap it for what to check.
- **No tariff source · Full stop** — Price is chosen while *Tariff data source* is *None*, so every battery stops.
- **Price guard** — the price guard overrides a strategy; the alert names its action.
- **Override** and **Held by** — something runs another strategy than your control mode and mode: a phase overload, the Oscillation Guard, the EV stop trigger, the price guard, or a hold in the Strategy arbiter (who holds which strategy, and until when). Your choice comes back when it ends.
- **Managed by HELIOS Optimizer (Live)** and **Managed by Batterijplan (Live)** — HELIOS or Batterijplan decides what the batteries do (see [Steered by Batterijplan](#steered-by-batterijplan)). Hidden while HBC+ is not steering, and with control mode *External*, where the chosen controller already says it.
- **No active HELIOS flow in Node-RED** — control mode *External* + *HELIOS*, but the tab *HBC+ Strategy Helios* is not active in Node-RED. *Home Battery Start* then has no flow to call and the batteries keep their last setpoint: import `node-red/hbc-plus-all-flows.json` again (delete every HBC+ tab first), or choose another control mode. The *HELIOS* button has a red border.
- **HELIOS has no plan · batteries stop** — control mode *External* + *HELIOS*, but HELIOS has no usable plan (`binary_sensor.hbc_helios_plan_ok` off; its attribute `reason` says why: `not_installed`, `no_plan`, `unknown_strategy` or `stale`, nothing written for more than 45 minutes): the HELIOS flow runs *Full stop* until HELIOS writes a new plan, and the *Controller* badge says *HBC+*. Check HELIOS on its own dashboard, or choose another control mode. Tap the heading to fold the explanation open under it, in the same card.
- **Batterijplan is not installed** — control mode *External* + *Batterijplan*, but Batterijplan is not installed, so the batteries stop (*Full stop*). The *Batterijplan* button has a red border and says *Not installed*.
- **Batterijplan is not steering** — control mode *External* + *Batterijplan*, but Batterijplan does not steer: *Live* is off, or HBC+ is not on Price because a hold or override runs. Tap it for which of these it is. With *Live* off for a minute the batteries stop (*Full stop*) and the *Batterijplan* button gets a red border: switch *Live* on in Batterijplan, or tap *Batterijplan* twice (off and on) so HBC+ tries again.
- **HBC+ vX.Y.Z is available** — under *Status & control*: GitHub has a newer HBC+ release than you installed (`binary_sensor.hbc_update_available`), with a link to its release notes.
- **Not every part of HBC+ vX.Y.Z is installed** — a package file, the flows or the dashboard is older than the latest release of your version line; the alert lists them (`sensor.hbc_outdated_parts`).
- **Dashboard vX does not match HBC+ vY** — the dashboard is of another release than your packages and flows: paste `dashboards/hbc_plus.yaml` of the same release.
- **Self-test found errors** (red) or **Self-test has warnings** (orange) — under *Status & control*: the last self-test has something to fix, such as an old HBC package file, a battery with missing entities, a missing strategy option, a wrong notify target or a battery on another phase than set (`sensor.hbc_self_test_open_errors`, `sensor.hbc_self_test_open_warnings`). One line: red as soon as there is an error; tap it for all errors (❌) and warnings (⚠️). It stays until you run the setup check again (*Settings* view). Left out is what the Overview already watches live (P1 meter, heartbeat, *Controller*, prices, *HBC+ health*, EV stop trigger, shared phase), and the check *P1 power per phase* while the phase guard is *Off* (single-phase). New in v1.3.1.
- **Marketplace items not found** — orange, under *Status & control*: HBC+ does not find one or more of the Marketplace items it needs (Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row, browser_mod; `sensor.hbc_marketplace`). Tap it to see which, install them from the Marketplace and reload the browser. New in v1.3.1.
- **Newer versions of Marketplace items, apps or controllers** — blue, under *Status & control*: a Marketplace item HBC+ uses (Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row, browser_mod), the Mosquitto broker or Node-RED app, or Batterijplan or HELIOS has a newer version (`sensor.hbc_component_updates`). Tap it for the list, with the installed and the newest version. HBC+ installs nothing itself: update under *Settings* → *Updates* or in the Marketplace.

The **Phase guard** view answers three questions at a glance: which battery works on each phase, how close each phase is to its fuse, and why. Top to bottom:

- **Badges** — *Health*, *Controller*, *Control mode*, *Strategy*, *Import 15 min* (with *Quarter budget*), *Export 15 min* (with export peak shaving on) and *Time*.
- **L1 · L2 · L3** — one card per phase: what happens on the phase (*Charging · B1*, *Handing over · B5 → B2* while one battery hands the work to the other (the new one shows *taking over* until it runs), *No battery on this phase*, or *Standby* with the reason: *L2 covers the current demand* when another phase does the work, or *Self-consumption asks no battery power at the moment* when the strategy needs no battery power); an orange line only when HBC+ corrects or would correct something (*limit L1 to 2200 W*, *move L1 from B1 to B4*); two bars, *Grid vs fuse* and *Batteries vs circuit*, with the power in W and the % of the limit; and every battery on the phase with a small SoC bar (red to green as it fills), its SoC and what it does (*charging* or *discharging* with its power, *active*, *waiting* or *idle*). Tap the phase heading (**L1**) for the details: why this battery, since when, the setpoint while a battery works, the room left, the guard mode, and how to read the bars.
- **Phase guard settings** — red alerts, visible only while `binary_sensor.hbc_phase_limit_exceeded` (grid fuse) or `binary_sensor.hbc_phase_circuit_limit_exceeded` (battery circuit) is on; otherwise one status box: green *All phases within limits* (with the guard mode, batteries per phase, the number of *phase findings*: phases where the batteries differ from the phase rules, and the grid fuse, battery fuse and margin), amber *HBC+ is keeping a phase within its limits* or, in *Monitor*, *N findings Enforce would correct* (with what it would change), or *Phase guard is off*; amber *Margin is 0 W* below it when the margin is 0. Then the settings: *Guard mode*, and folded *Limits*, *Battery choice* and *Planners*.
- **Grid power limits & peak shaving** — the grid power limit during import (capacity tariff, with *Follow month peak*, its bandwidth and the month peak) and during export. To keep peak shaving while the car charges, set the EV stop trigger to *Standby / peak shave* (Settings view).

The phase guard settings themselves are on this view, under *Phase guard settings*: guard mode, sharing, grid fuse, battery circuit, limit margin, battery selection, SoC delta, dwell time, the installed max charge and the max charge HBC+ reports to planners. Each battery's phase is set on the Batteries view, under *B1…B6* (only the batteries counted in *Number of batteries* are shown).

The two bars per phase follow the phase guard settings by themselves, in % of the limit, with 0 W in the centre: **Grid vs fuse** shows the phase's grid power against *Grid fuse per phase* (`sensor.hbc_phase_lN_grid_load`; import to the right, export to the left), and **Batteries vs circuit** shows the batteries on the phase against *Battery circuit per phase* (`sensor.hbc_phase_lN_circuit_load`; charging to the right, discharging to the left). Import and charging (right of the centre) are always red; export and discharging (left) are green up to 95 %, orange from 95 % and red from 100 %. The percentage tells how close the fuse or the battery group is to its limit; at 100 % or more it is overloaded. The guard itself already intervenes at the limit minus *Phase limit margin*.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| *External* + *HELIOS* chosen, but the batteries stop (*HELIOS has no plan*) | HELIOS wrote no plan, an unknown sub-strategy, or nothing for more than 45 minutes | Check `binary_sensor.hbc_helios_plan_ok`, attribute `reason`; with `stale`, check that the HELIOS Optimizer runs (every 15 minutes) |
| Phase guard view shows *unknown* for the active battery | MQTT not set up, or Phase monitor tab disabled | Check the MQTT integration; enable *HBC+ Phase monitor v2.0.0* |
| *Read HA states (fast)* yellow: `fallback to old reads` | *Expose to global context* off on the server node | Turn it on in *HA System*, Deploy |
| Planner status shows nothing or `guard off` | Guard mode is Off | Set Monitor or Enforce |
| Charge room always 0 or far too low | Wrong sign on the P1 phase sensors or battery power | Make import and charging positive (Requirements) |
| Both batteries on a phase run at once in *One battery per phase* | Guard on Off or Monitor, or the phase map is wrong | Set Enforce; check `input_select.hbc_bN_phase` |
| Partner never takes over | Old battery's read-back stale (break-before-make blocks on purpose) | Restore the old battery's Modbus connection |
| Overload alarm fires briefly when a big load starts | Load step before the next tick | Normal for a few seconds; raise the margin if it lasts 10 s |
| Health shows *No P1 data* and the batteries are stopped | The P1 meter is offline or hangs | Check the meter's power, network and integration; HBC+ starts again by itself |
| New settings start at their minimum after install | Defaults never applied | Run *HBC+ phase guard: apply defaults* |
| Charge Deadline books too few hours | Guard not on Enforce with 6 batteries, so it counts 15000 W | Set Enforce |
| After an update the HBC+ tabs are still the old version, or appear twice | The old tabs were not deleted before the import: Node-RED skips a flow that already exists, or imports a copy | Delete every HBC+ tab, import `hbc-plus-all-flows.json` again and deploy ([Updating HBC+](#updating-hbc)) |
| A dashboard button does not open the right view | The dashboard URL is not `home-battery-control-plus` | Add a new dashboard named *Home Battery Control Plus*, paste `dashboards/hbc_plus.yaml`, and delete the old one (Step 4) |
| The dashboard header shows a broken image instead of the logo | `www/hbc-plus/` is not in the HA `www/` folder, or that folder was created after the last restart | Copy `www/hbc-plus/` into the HA `www/` folder and restart Home Assistant (Step 2) |
| *PID analysis* (PID Control view) shows *Unable to load history: Invalid start_time* | Dashboard from before v1.3: the graph asks for only 90 s of history, and the clock of your phone or computer runs more than 90 s ahead of the HA server | Paste the dashboard of this release again (it shows 6 minutes); also sync the clocks of the device and the HA server (NTP) |
| Link call to *Dynamic Fetch from Data Source* times out | The timeout is shorter than the fetch, or the link call no longer points to the section (for example after a re-import) | Set the timeout to at least 30 s; open the link call and pick *Dynamic Fetch from Data Source* again |
| Dashboard: *No energy prices*, or `binary_sensor.hbc_price_data_missing` on | The tariff source delivers no prices (integration down, sensor renamed, wrong sensor auto-detected) | Check the price integration; set `input_text.house_battery_strategy_dynamic_price_sensor` to the right sensor; the status of *Data source settings* in the Price tab shows which sensor is used |
| Price status yellow: *(last prices)* | The last fetch failed; the previous prices of the same source are still in use | Nothing to do if it clears on the next run; otherwise as above |
| Batteries suddenly run on their own firmware; notification *HBC stopped - batteries on firmware* | For 5 minutes there was no good control cycle (Node-RED down, deploy error, lost HA connection, P1 meter offline, a strategy failing on every tick, or every battery write failing), so the heartbeat fallback stopped the batteries and handed them back | Find the cause in the Node-RED log and `sensor.hbc_health` and fix it; as soon as the heartbeat is fresh again, the Master Switch flow takes over again in *Full control* |
| Notification *HBC stopped - not every battery confirmed* | The heartbeat fallback ran, but a battery did not confirm it, also after a second try: it may still run its last command | Check the battery named after *NOT CONFIRMED* (power, Modbus or network, app), and the likely cause in the same notification |
| Alert *HBC+ logged a problem* with *HBC+ Node-RED flow version mismatch*, *HBC+ Package file version mismatch* or *HBC+ version mismatch* (more than one kind) | Tabs of different HBC+ versions run together, a tab is missing, or a package file is of another release or missing (`version_issues` on `sensor.hbc_health` names each tab and file; the *Software versions* box on the Settings view (*Show details*) shows every part) | A package file: copy that file from the release your flows are on (or all packages of that release) and restart HA. A tab: delete every tab whose name starts with *HBC+*, import `node-red/hbc-plus-all-flows.json` of the same release and deploy |
| Alert *HBC+ keeps logging errors* with *Entity could not be found in cache for entityId: …* | Home Assistant has no such entity (a package missing or not loaded), or Node-RED has not picked up a new entity yet | Copy all packages of the release, check the configuration and restart HA; if the entity does exist, restart Node-RED. The alert turns blue when no new errors follow and clears 10 minutes later |
| Notification *HBC+: errors in the control loop*, or `sensor.hbc_health` on `error` | HBC+ logged 3 or more errors in 10 minutes, for 5 minutes | The attribute `last_error` and the Node-RED log name the flow and node; a repeated *Modbus write failed* points at the battery connection |
| *Batteries (totals)* red: `not driven: B2` | SoC or a power limit of that battery has been unavailable for more than 5 minutes | Restore the battery's Modbus connection; HBC+ drives it again as soon as the values are back. Since v1.3.2 *Health* shows *Battery not driven: B2* as a warning while it lasts |
| The *Setup* checklist shows *Setup Node-RED* | The Start flow has not run yet | Import and deploy the flows (Step 3); check the *HA System* server node |
| The strategy you choose does not stick, or changes by itself | A hold in the Strategy arbiter (Oscillation Guard or a flow of your own) | Look at `input_text.hbc_strategy_arbiter` and the HA logbook; a manual choice becomes the new base, the hold ends when its requester releases it |
| Strategy suddenly *Full stop*; notification *HBC+: phase overload - Full stop* | A phase stayed overloaded for 10 s with the batteries part of the cause (R10) | Check the Phase guard view and the limits; then choose your strategy again |
| Notification *HBC+: phase overload (Monitor)* | A phase stayed overloaded for 10 s with the batteries part of the cause while the guard is on *Monitor*; nothing was changed | Check the grid fuse and battery circuit under *Phase guard settings*: a limit set too low triggers this, for example when the car and the batteries charge at the same time. On *Enforce* this would switch to *Full stop* |
| Warning *… keeps ignoring commands* | The battery does not follow HBC+ (RS485 switched off in the Marstek app, firmware mode, Modbus problem) | Check RS485 control and the work mode of that battery |
| *Grid Clock feed* shows `error`, reason `HTTP 404` | No feed file for this zone or supplier (yet), or the supplier was removed | Choose another supplier; the list refreshes at start and daily at 00:10 |
| Warning *Grid Clock feed …: impossible price* | A price in the feed is below -200 or above 500 ct/kWh, so it is an error and not a real price (v1.3.2) | Nothing to do: HBC+ uses the prices up to that moment, or keeps the previous ones, and tries again. If it stays, choose another supplier or tariff source |
| The supplier list only shows *Market price (no supplier)* | The supplier index could not be loaded (no internet, or the Price tab not deployed), or Home Assistant reloaded its YAML | Wait a few minutes: *Supplier list empty?* in the *Grid Clock suppliers* group of the Price tab fetches the index again every 2 minutes while the list is empty (less often after failed tries, at most every 30 minutes). Its status shows what happened |
| Price guard on *On*, but it only shows *would* | The tariff source is not *Grid Clock*, or import with a shared phase and the phase guard not on *Enforce* | See the warnings in the *Price guard* section |
| Battery calibration is never planned | Mode *Off*/*Notify*, no battery due yet, or tomorrow's forecast PV surplus covers it | Check `sensor.hbc_calibration_due` and the 15:05 notification |
| Battery calibration not started: *HBC+ not running* | Heartbeat stale, or the Strategy arbiter tab not deployed | Check `binary_sensor.hbc_heartbeat_stale` and the *Requests from Home Assistant* group |
| Charge cutoff stays at 100 % | HA stopped during a calibration and `input_text.hbc_calibration_saved` was cleared | Set the cutoff back by hand; the next finish restores from the saved copy |
| Savings stay at 0 | No prices (`marks` empty) or an energy counter unavailable | Check the tariff source and `sensor.hbc_grid_import_energy` / `sensor.hbc_battery_charge_energy`; `last_quarter` on `sensor.hbc_savings_total` shows why a quarter was skipped |
| Efficiency above 100 % or below 50 % | Wrong sign on `sensor.p1_meter_power` or the battery power sensors | Make import and charging positive (Requirements) |
| Self-test: phase detection *skipped* | A check it needs is not OK (see the reason) | Fix that check; a single-phase meter has no phase detection |
| Self-test: *not_started* | The Oscillation Guard holds the strategy, or the option *Self-test* is missing | Wait for the guard; for the missing option see the next row |
| Self-test: *Strategy options* ❌ although the version check shows `hbc_control.yaml` 2.0.0 | A second definition of `input_select.house_battery_strategy` is still in `/config`, usually the old HBC package `house_battery_control.yaml` (options *Timed*, *Dynamic*, *Charge Dynamic*, …). Home Assistant refuses the duplicate key and keeps the old one; the version sensor from `hbc_control.yaml` still loads | Search `/config` for `house_battery_strategy` (also `configuration.yaml`), delete every definition outside `packages/hbc_plus/hbc_control.yaml`, *Check configuration* and restart HA. *Settings* → *System* → *Repairs* / *Logs* shows the *duplicate key* error until then. Other HBC entities may be affected as well, so the strategy buttons can fail too |
| Self-test: a battery *uncertain* | The house load changed in every attempt, the battery did not charge, or it was full | Run it again when the house is quiet; check the note in the table: for *did not charge* it names the cause (RS485 control off, max charge power below 400 W, charge cutoff) |
| Load forecast: *Not used now: load profile still learning* | Fewer than 7 working days or 4 weekend days learned | Wait; `days_wd` / `days_we` on `sensor.hbc_load_profile` show the progress |
| Load forecast stays at 0 / profile does not grow | An energy counter of `hbc_savings.yaml` is unavailable, or HA was down during the quarter | Check `sensor.hbc_grid_import_energy` and `sensor.hbc_battery_charge_energy`; attribute `last` on `sensor.hbc_load_profile` shows the last quarter (`w` = −1: skipped) |
| The batteries are empty before the end of the expensive hours | Forecast too low (new appliance, cold snap) or normal strategy Self-consumption | Raise *Margin*, or *Forget the learned profile* after a big change |
| No *HBC+ vX.Y.Z is available* notice, although a newer release exists | Home Assistant asks GitHub only at start and every 6 hours, and needs internet for it | Wait for the next check or restart HA; `sensor.hbc_latest_version` shows what GitHub answered (`unknown`: no answer) |
| Red *Configuration error* cards where *Settings* or *Details* should be (for example under *B1* on the Batteries view) | **fold-entity-row** is not installed, or it is downloaded but the browser does not load it; in that last case the Overview shows no alert | Install **fold-entity-row** from the Marketplace. If it is there already, check that `fold-entity-row.js` is listed under *Settings* → *Dashboards* → ⋮ → *Resources*, and reload the browser without its cache (Ctrl+F5, on a Mac Cmd+Shift+R) |
| *N Marketplace items not found* on the Overview or under *Software versions* on the Settings view, although the item is installed | HBC+ finds each item through the update entity the Marketplace makes for it. An item installed by hand has none, and a disabled update entity is not seen | Download the item through the Marketplace, or enable its update entity (*Settings* → *Devices & services* → *Entities*, search for the item's name); the check follows within seconds |
| *MQTT or Node-RED not working* under *Software versions* on the Settings view | *Apps* says what: MQTT *not set up* (no MQTT integration), MQTT *not connected* (broker stopped or unreachable), or Node-RED *not running* (no HBC+ heartbeat for 11 minutes) | Set up the MQTT integration, or start the broker; start Node-RED and check that the HBC+ tabs are deployed. *Not an app here* or *standalone* is not a problem: your broker or Node-RED runs outside Home Assistant |
| Configuration warning *Setup of package 'hbc_…' failed: integration 'recorder' has duplicate key 'exclude'*; that package does not load | Home Assistant allows `recorder: exclude:` in one place only. HBC+ keeps all its exclusions in `hbc_control.yaml`, so a second one comes from an older HBC+ package file or from your own `configuration.yaml` | Copy all HBC+ packages of the same release again. Have your own `recorder: exclude:` in `configuration.yaml`? Move the HBC+ list from `hbc_control.yaml` into it and delete the `recorder:` section from `hbc_control.yaml`; do that again after each update |
| Configuration warning *Setup of package 'hbc_…' failed: integration '…' has duplicate key '…'* after updating to v1.3, or *HBC+ health*: *hbc_….yaml is an old package file: delete it* | A package file of v1.2 or older is still in your HA `packages/` folder. Since v1.3 its content is in one of the six files in `packages/hbc_plus/`, so both define the same helpers | Delete the old HBC+ files from `packages/` (every `hbc_*.yaml` there except `hbc_config.yaml`), check the configuration and restart HA. Your settings stay: the entity ids are the same |
| *Not every part of HBC+ vX.Y.Z is installed* | Not every file of a (patch) release was copied, or the dashboard was not pasted again | Copy the parts the alert lists (the *Software versions* box on the Settings view (*Show details*) shows each) and restart HA; for the dashboard paste `dashboards/hbc_plus.yaml` again |
| Tapping a grey heading opens no popup | browser_mod is not installed, not added as an integration, or the browser has not loaded it yet | Install **browser_mod** from Marketplace, restart Home Assistant, add it under *Settings* → *Devices & services* → *Add integration* → *Browser Mod*, and reload the browser (in the app: close and reopen it) |
| *Follow month peak* is on, but the import limit is never raised | `sensor.p1_meter_peak_demand_current_month` does not exist or is unavailable, the peak is not more than the bandwidth above the limit, or it is the first quarter of the month (the meter resets its peak then) | Check the month peak on the Phase guard view; with another meter than a HomeWizard *P1 meter*, set up option C in `hbc_config.yaml`. The raise is logged in the logbook (*HBC import limit*) |
| *Send a test notification* sends nothing | A wrong name in *Notify targets*, or `hbc_control.yaml` missing | Use the name of a notify action as in *Developer tools* → *Actions* (for example `notify.mobile_app_<phone>`) or the notify entity of your phone, comma-separated; copy `hbc_control.yaml` and restart HA. The self-test checks the targets too |

To see what HBC+ decided and why, open **Logging** (*Settings*, under *Advanced*, or *Info & guides* on the Overview) and press *Live* (*Insights mode*). Warnings and errors do not need *Insights mode*: they are always in the Node-RED log (the same message at most once a minute) and in `sensor.hbc_health`.

Every tab has a **📖 How this flow works – HBC+ v1.3** comment: open it and read the Info sidebar. The last guard result is in Node-RED global context as `hbcplus_guard_last`; corrections also go to the HBC+ debug board.

## Help and feedback

Questions, bugs and ideas: open an issue in [the repository](https://github.com/CodeRubbere/HASS-HBC-Plus/issues). Mention the HBC+ version, what you expected and what happened instead. If you can, add the status of the Node-RED nodes involved and the HA logbook around that time.

## Related

- [HASS-HBC-Plus on GitHub](https://github.com/CodeRubbere/HASS-HBC-Plus) — the repository.
- [Releases](https://github.com/CodeRubbere/HASS-HBC-Plus/releases) — every version with its release notes.
- [Nederlandse handleiding](gebruikershandleiding.nl.md) — the Dutch version of this guide.
- [node-red/README.md](../node-red/README.md) — per-tab overview of the HBC+ changes.

