# HBC+ - complete Node-RED flow set (v2.0, release planned January 2027)

Everything Node-RED needs for HBC+ (Home Battery Control Plus), a standalone home battery controller with the phase guard for
2 batteries per phase. All tabs are named `HBC+ ... v2.0`. From v2.0 the flows talk to the neutral battery model
(`sensor.hbc_bN_*`, batteries B1-B6), not to Marstek entities; a driver writes each battery in the way its type needs.
Node-RED cannot replace a flow tab on import (it skips it or
imports a copy), so delete the old HBC+ tabs before you import a new version (see *Install*).

**Quickest install:** import `hbc-plus-all-flows.json` (all 17 tabs, HA server config node once).
Or import the files one by one.

**Version check (since v1.3).** Every tab has a node *HBC+ version* (no wires) that registers the tab's HBC+ version when the
flow starts and removes it when the flow stops. *HBC+ health (hbc/health)* on the Start tab compares them with each other,
with the list of expected tabs and with the version of every package file (v2.0: also
`modbus/hbc_driver_marstek.yaml`), and warns *HBC+ version mismatch*. On a release,
bump `VERSION` in every *HBC+ version* node, in *HBC+ health* and in `packages/hbc_plus/hbc_control.yaml`.

## Contents

| File | Tab | HBC+ change |
| --- | --- | --- |
| `00 master-switch-flow (HBC+).json` | HBC+ Home Battery Master Switch v2.0.0 | **changed** - hand-back to firmware: partner on a shared phase stays RS485 + stop (Enforce only); the periodic check skips *Full control* while `binary_sensor.hbc_heartbeat_stale` is on (*Skip while HBC heartbeat is stale*), *HBC heartbeat back* re-applies it once the heartbeat is fresh; v2.0: reads `input_select.hbc_master_mode` (*Firmware control* replaces *Marstek control*) and writes every battery through `script.hbc_battery_command`, so each type is handed back to its firmware in its own way |
| `00 presets-switch-flow (HBC+).json` | HBC+ Home Battery PID presets v2.0.0 | unchanged |
| `01 start-flow (HBC+).json` | HBC+ Home Battery Start v2.0.0 | **changed** - new *HBC+ phase planner* and *HBC+ phase guard* nodes; *Batteries (totals)* per phase (Enforce only); heartbeat only after a good cycle (link *HBC+ cycle result*); *Batteries (totals)* also hands held values to the strategies and marks a battery without data as not driven; *Set Batteries* validates every solution and skips batteries with RS485 off; *Custom logger* always logs warnings and errors; *HBC+ health* publishes `hbc/health`; *Totals to HA (on change)* replaces five *On change* nodes (with a 30-min refresh); Enforce fail-safe and a warning for batteries that ignore commands in *Set Batteries*; v1.3: *HBC+ health* runs the version check (*HBC+ version mismatch*, `version_ok`, `version_issues`); v2.0: *Read HA states (fast)* reads the neutral model `sensor.hbc_bN_*` per slot (*Not used* skipped, *Measure only* counted but never driven, a stale battery gets 0 W), ids B1-B6; new node *Battery driver* after *Set Batteries* writes one neutral command per battery (Marstek: the v1.3 write logic unchanged; Zendure, Anker Solix, Sessy, Hoymiles and Generic: `script.hbc_bN_set`; HomePower: `hbc_plus_drivers.set`) and runs the 120-s watchdog (*Watchdog stop*); *HBC+ health* also expects `hbc_driver_marstek` |
| `02 strategy-charge (HBC+).json` | HBC+ Strategy Charge v2.0.0 | **changed** - *Max power solution* respects phase roles and fuse room (Enforce only); threshold checks fixed for unavailable helpers; v1.3: optional power setpoint (`msg.power_setpoint`, `for: "Charge"`) scales *Max power solution* down, within the import limit; *Import at max power / setpoint* (function, was a switch) sends a setpoint there; ignored while the price guard charges at negative prices |
| `02 strategy-charge-deadline (HBC+).json` | HBC+ Strategy Charge Deadline v2.0.0 | logic unchanged (uses Self-consumption + totals); documentation updated for HBC+ v1.0; *Trace* in JavaScript |
| `02 strategy-full-stop (HBC+).json` | HBC+ Strategy Full stop v2.0.0 | *Trace* in JavaScript, logic unchanged |
| `02 strategy-helios (HBC+).json` | HBC+ Strategy Helios v2.0.0 | **new** - part of HBC+ (replaces the Helios placeholder): runs the HELIOS Optimizer plan, the sub-strategy in `input_select.helios_optimizer_hbc_sub_strategy` with the planned power (`input_number.helios_optimizer_hbc_net_power`) as power setpoint for Sell and Charge, price guard applied; *Full stop* when `binary_sensor.hbc_helios_plan_ok` is off (no plan, an unknown sub-strategy, or nothing written for 45 min; node *HELIOS plan ok?*); link in *Helios*; no price fetch, test or debug nodes |
| `02 strategy-partials (HBC+).json` | HBC+ Strategy Partials v2.0.0 | *Trace* in JavaScript, logic unchanged |
| `02 strategy-price (HBC+).json` | HBC+ Strategy Price v2.0.0 | **changed** - renamed from `02 strategy-dynamic (HBC+).json`; *API call to Data Source* is a link-call section: *Cache check* calls it with a link call and gets the prices back; any other flow can call it too (link call to *Dynamic Fetch from Data Source*, timeout >= 30 s; optional `msg.dynamic.data_source`, `msg.dynamic_use_cache`; reply in `msg.dynamic`); a failed fetch keeps the last valid prices of the same source, falls back to the baseline strategy when none are left, and raises `binary_sensor.hbc_price_data_missing`; an error inside the section is caught (*Catch fetch errors*) and handled the same way, so a caller always gets a reply; `input_text.house_battery_strategy_dynamic_price_sensor` pins the price sensor; test nodes removed (*Test*, *Fetch*, *Debug ON*); *User input* waits 3 s after the last change; *Trace* in JavaScript; v1.3: *Determine price strategy* step 3b, optional load forecast: keeps only the cheap quarters the expensive quarters need (switch off: identical); v1.3: *Data source settings* reads every source name that starts with *Grid Clock* as the Grid Clock feed; v2.0: *Determine price strategy* calls the shared planner `hbc_lib.priceMarks` (tab *HBC+ Library*), same marks as before (tests/js) |
| `02 strategy-schedule (HBC+).json` | HBC+ Strategy Schedule v2.0.0 | **changed** - renamed from `02 strategy-timed (HBC+).json`; test inject *Test* removed; *Trace* in JavaScript; v2.0: *Pick period* calls the shared planner `hbc_lib.schedulePeriod` (tab *HBC+ Library*) |
| `02 strategy-self-consumption (HBC+).json` | HBC+ Strategy Self-consumption v2.0.0 | **changed** - *Load distribution*: standby soft stop, fuse room per phase (Enforce only); a limit or PID output that is not a number counts as 0 W; *PID step* warns once (not every tick) when the output failsafe is inactive; disabled *smooth* nodes removed; v2.0: *Check for custom/auto mode* knows *Firmware control* |
| `02 strategy-sell (HBC+).json` | HBC+ Strategy Sell v2.0.0 | **changed** - *Max power solution*, as Charge (Enforce only); threshold checks fixed for unavailable helpers; v1.3: optional power setpoint (`msg.power_setpoint`, `for: "Sell"`) scales *Max power solution* down, within the export limit; *Export at max power / setpoint* (function, was a switch) sends a setpoint there |
| `03 battery-oscillation-guard (HBC+).json` | HBC+ Battery Oscillation Guard v2.0.0 | **changed** - caught errors go to the HBC+ logger (*Log error (HBC+ logger)*); v2.0: watches `sensor.hbc_b1_power` ... `hbc_b6_power` |
| `03 self-test (HBC+).json` | HBC+ Self-test v2.0.0 | **new (v1.3)** - setup self-test: *Flow check* answers `hbc_selftest_flow_check`; *Self-test controller* measures per battery on which P1 phase its charging power shows up; link in *Self-test* is the strategy used during the test (battery under test charges, the rest stops; a plan older than 2 min = all stop); v2.0: skips batteries that are *Measure only* or that HBC+ does not control (*not tested*, not counted as uncertain) |
| `03 strategy-arbiter (HBC+).json` | HBC+ Strategy arbiter v2.0.0 | **changed** - caught errors go to the HBC+ logger (*Log error (HBC+ logger)*); test inject *TEST: simulate oscillation* removed; v1.3: requester `selftest` (setup self-test) gets priority 90 |
| `03 phase-monitor (HBC+).json` | HBC+ Phase monitor v2.0.0 | **new** - read-only, publishes `hbc/phase/*` for the dashboard; caught errors go to the HBC+ logger; v2.0: reads the neutral model (`sensor.hbc_bN_power`, `input_select.hbc_bN_phase`) |
| `hbc-plus-all-flows.json` | all of the above | one import file |
| `03 history (HBC+).json` | HBC+ History v2.0.0 | **new** - writes the history tables `hbc_history_quarter` and `hbc_history_config` (from `sensor.hbc_history_quarter` / `_config`) to SQLite (`/homeassistant/hbc_history.db`, function node with the npm module `sqlite3`) or MariaDB (database `hbc_history`, function node with the npm module `mysql2`; set `HBC_MARIADB_USER` / `_PASSWORD` in the tab's environment variables), as `sensor.hbc_history_backend` says; connects to MariaDB only when it is chosen; no extra palette (Node-RED installs both modules on deploy); *HBC+ health* expects this tab; *HBC+ Replay database* (link-in, called by name) / *Replay answers* answer the statements of *HBC+ Replay*, and *Create tables* also creates `hbc_replay_run` and `hbc_replay_result` |
| `03 library (HBC+).json` | HBC+ Library v2.0.0 | **new** - the code the live control and the replay share, generated from `lib/hbc_strategy.js` and `lib/hbc_replay.js` by `tools/sync-lib.py`: node *hbc_lib* puts it in global context (`global.get('hbc_lib')`) on start; *HBC+ Strategy Price* and *HBC+ Strategy Schedule* need it; *HBC+ health* expects this tab |
| `03 replay (HBC+).json` | HBC+ Replay v2.0.0 | **new** - strategy replay: *Run* / *Stop* on the History view (`input_button.hbc_replay_run` / `_stop`), *Replay engine* replays the period one day at a time with Price, Schedule and the references Werkelijk, Zonder batterij and Werkelijk (model), reads and writes through *Database (HBC+ History)* (dynamic link call to the link-in *HBC+ Replay database*, no connection of its own), status in `sensor.hbc_replay_status` (event `hbc_replay_status`); *Show day* replays one day per quarter for the dashboard (event `hbc_replay_day`); values the energy left in the battery per day; pauses when the event loop runs late; *HBC+ health* expects this tab |
| `examples/price-fetch-example.json` | HBC+ Example: price fetch | **new** - example of the shared price fetch (dynamic link call, reading the price now); not in the all-flows file |

## Changes in v2.0
- **All tabs:** names end in v2.0; *HBC+ version* nodes and *HBC+ health* say 2.0.0.
- **Strategy replay:** new tabs *HBC+ Library* (shared planners and battery model, `lib/*.js`, `tools/sync-lib.py`) and *HBC+ Replay*; *Determine price strategy* and *Pick period* call the shared planners (`node --test tests/js/*.test.js` checks they decide exactly as before); *HBC+ History* answers the replay's statements.
- **Neutral battery model:** the flows read `sensor.hbc_bN_power`, `_soc`, `_max_charge_power`, ... and
  `input_select.hbc_bN_phase` / `_type` / `_charging_cutoff` (packages/hbc_plus/hbc_battery.yaml) instead of the Marstek
  entities. Battery ids are B1-B6 (were M1-M6) in logs, MQTT and events. The battery count follows the slot types
  (`sensor.hbc_battery_count`).
- **Battery driver (Start):** *Set Batteries* sends one command per battery (`{slot, mode, power_w}`) to the new node
  *Battery driver*, which writes it for the battery's type: *Marstek Venus E (Modbus)* and *Marstek Venus E (RS-485)* with the v1.3 logic, the bridge
  type *Generic* (also the bridge packages) through `script.hbc_bN_set` and *HomePower* through `hbc_plus_drivers.set` (only on a change, at most every 2 s, and every 60 s), *Measure only* and *Not used*
  nothing. A battery that is charging or discharging gets no new command for 120 s: the watchdog stops it through
  `script.hbc_battery_command` (Full control only).
- **Stale batteries:** a battery whose readings are too old (`binary_sensor.hbc_bN_available` off) is not driven
  (0 W, `stale: true`).
- **Master Switch:** `input_select.hbc_master_mode` with *Firmware control*; hand-back through
  `script.hbc_battery_command`.
- **Price (from v1.3.0):** *Price split* gives a source without its own sell prices `null` per interval (unknown) instead of a copy of the buy price; only the Grid Clock feed has sell prices. The planner `hbc_lib.priceMarks` keeps `sell: null` in the marks (no `export` negative) and values an unknown sell price at the buy price. New in group *Grid Clock suppliers*: *Every 2 min* -> *Supplier list empty?* -> *Index request* fetches the index again while the supplier list is empty.
- **Self-test:** skips *Measure only* batteries and batteries HBC+ does not control.
- **Updating from v1.3:** run the migration in Home Assistant first (`script.hbc_migrate_v2`), then replace the
  tabs; see *Updating from v1.3* in the user guide.

## Changes in v1.3
- **All tabs:** names end in v1.3; every tab has a node *HBC+ version* that registers its version for the version check.
- **Start:** *HBC+ health* runs the version check (tabs, flows against every package file: *HBC+ version mismatch*,
  `version_ok`, `version_issues`), adds a *Fix* hint (`hint`) for known problems, and turns a lost Home Assistant
  connection into one warning per outage (*No connection to Home Assistant since HH:MM*, every 5 min); *Once per
  (re)connect* turns on `input_boolean.house_battery_control_has_node_red` on every (re)connect and clears that warning.
- **Charge / Sell:** optional power setpoint `msg.power_setpoint = { for, w, by }` scales *Max power solution* down,
  within the phase rules and the import or export limit; *Import/Export at max power / setpoint* is now a function.
  Charge ignores the setpoint while the price guard charges at negative prices.
- **Price:** *Determine price strategy* step 3b uses the load forecast (optional; switch off: identical marks);
  *Data source settings* reads every source name that starts with *Grid Clock* as the Grid Clock feed.
- **Timed:** new node *HA connected?*: the 30-s settings refresh is skipped without a connection.
- **Strategy arbiter:** requests from Home Assistant (event `hbc_arbiter_request`, MQTT `hbc/arbiter/request` when *Allow MQTT requests* is on, group
  *Requests from Home Assistant*), answers on `hbc_arbiter_result` and `hbc/arbiter/result`; requester `selftest`
  gets priority 90, `calibration` 40.
- **Battery Oscillation Guard:** *Notify phone* calls `script.hbc_notify` (set *Notify targets* on the Settings view).
- **New tab *HBC+ Self-test v2.0.0*:** the setup self-test (flow check and phase detection).
- **New tab *HBC+ Strategy Helios v2.0.0*:** replaces *HBC+ Strategy Helios (placeholder)*; in the version check (*HBC+ health* expects it) like every HBC+ tab. *HELIOS plan ok?* runs *Full stop* when `binary_sensor.hbc_helios_plan_ok` is off; the leftover Dynamic price fetch, timers, test injects and debug nodes of the original HELIOS flow are gone.

## Changes in v1.2
- **Dynamic:** *Data source settings* has a second output for the source *Grid Clock* (the Grid Clock feed): *Grid Clock feed request* -> *Grid Clock feed* (http request, ETag) -> *Grid Clock feed parse* -> *Cleanup*; the status goes to the HA event `hbc_gridclock_status`. New *Price split* (before *Cache data source*) gives every source a sell list (sell = buy without the feed). *Determine dynamic strategy* adds `sell` and `neg` to every mark and values the HIGH side at the sell price when the expensive strategy is *Sell* (otherwise the v1.1 code runs unchanged). New group *Grid Clock suppliers* fills the supplier and grid-operator selects from `index.json`. *Selected* applies the price guard. *Index request* waits for HA's states and never guesses a zone; *HA (re)started* reloads the index after every (re)connect, so the chosen supplier and grid operator show again after a restart. The old *Grid Clock* (integration) case is gone.
- **Start:** *Read HA states (fast)* reads the price-guard entities as optional (a missing one is never a fallback). *Strategy selection* builds `msg.price_override` once per tick and applies it to the top-level strategy; *HBC+ price guard status* fires `hbc_price_guard_status` when it changes.
- **Timed** (*Pick period*), **Charge** (*Set reached strategy*, new *Price goal*), **Sell** (*Strategy after reached*): apply the price guard.
- **All tabs:** names end in v1.2; the *How this flow works* texts of Start, Dynamic, Timed, Charge and Sell describe the v1.2 changes.

## Changes in v1.1
The table above shows each tab's changes compared with HBC. New in v1.1 (details in the user guide, *What's new in HBC+ v1.1*):
- **Robustness (R5-R12):** heartbeat only after a good cycle and no longer undone by the Master Switch; held values and checked
  setpoints, so no NaN reaches the batteries; warnings and errors always logged and published to `sensor.hbc_health`; fail-safe
  on Enforce; a battery that keeps ignoring commands is reported; Charge/Sell threshold fixes, logger fallback, 1 s link-call
  timeouts inside the control loop; the *smooth* nodes are gone.
- **Security (S3):** test injects removed from Dynamic, Timed and the Oscillation Guard.
- **Performance (P6-P8):** the output failsafe warns once; *Trace* in JavaScript and one node for the totals; Dynamic waits 3 s
  after the last setting change.
- **Layout:** tabs tidied; the junctions in Charge and Sell are gone (same connections).
- **All tabs:** names end in v1.1.

Flows of your own can request a strategy through the *Strategy arbiter* (link call to *Strategy request*, `msg.arbiter = {requester, action: 'hold' | 'release', strategy, reason}`); see the arbiter tab's Info. Priorities: Oscillation Guard 100, `selftest` 90, any other requester 50, `calibration` 40. From v1.3 Home Assistant automations can do the same with `script.hbc_strategy_hold` / `script.hbc_strategy_release`.

## Documentation
Every tab has a **📖 How this flow works - HBC+ v2.0** comment (open it and look in the Info sidebar):
what the flow does, how it runs, and what HBC+ changes or does not change in it.

## Safety rules built in
- **Off / Monitor = no phase rules.** Every changed node was tested against the original with the same inputs:
  identical output in Off and Monitor. Only `input_select.house_battery_phase_guard_mode = Enforce` changes anything.
- **Fail-safe on Enforce.** New code runs in try/catch. On Off / Monitor an error warns and passes the message on unchanged; on Enforce, *Set Batteries* applies the strict rule (per shared phase only the lowest battery number (B1-B6) runs, at most battery circuit - margin).
- **Link calls inside the control loop** time out after 1 s, like the loop itself; the price fetch and the Strategy arbiter calls keep 30 s.
- **Logger fallback.** Every node that uses the HBC+ logger falls back to a do-nothing function when it is not set yet.
- **No dependency on another tab** in the control loop: planner and guard live inside *Home Battery Start*.
- **Heartbeat = working loop.** *HBC+ heartbeat* only publishes after a good cycle (the strategy returned without an error, at least one battery written without an error).
- **No NaN to the batteries.** Held values reach the strategies; *Set Batteries* checks mode and power of every solution before it is written.
- **Errors are visible.** Warnings and errors reach the Node-RED log (the same message at most once a minute) and `hbc/health` -> `sensor.hbc_health`, also with Insight mode off.

## HA server config node
All files carry the same copy of the *HA System* server node (`176d29a.6f648d6`), with
**Expose to global context** on. The fast read and the HBC+ planner/guard need that.

## Install
1. **Back up first:** Node-RED menu > Export > All flows > Download.
2. These files are built from the repo exports of 23 Oct - 12 Nov 2026. If you changed one of these tabs in
   Node-RED since then, export that tab into `node-red/` and rebuild it first.
3. Updating? First delete every tab whose name starts with *HBC+* (double-click the tab > Delete) and do not deploy yet.
   Then Import (menu > Import); if Node-RED reports that the *HA System* server node already exists, leave it unselected.
   Deploy (Modified flows) at a quiet moment.
   HBC+ rewrites battery mode and power once after a deploy; that is normal.
4. Home Assistant needs the whole folder `packages/hbc_plus/` (with the driver subfolder `modbus/`; restart HA) and
   the HBC+ dashboard (`dashboards/hbc_plus.yaml`). Coming from v1.3: run the migration first (*Updating from v1.3*
   in the user guide). Run *HBC+ phase guard: apply defaults* once.
5. Guard mode **Monitor** first: watch the node status of *HBC+ phase planner* / *HBC+ phase guard*
   (`would: ...`) and the Phase guard view. Switch to **Enforce** only when that looks right.

## Outside Node-RED
- `packages/hbc_plus/hbc_control.yaml` (HA fallback when HBC+ stops) is phase-aware: on Enforce only the lowest
  battery number per shared phase goes back to firmware anti-feed; its partner stays RS485 enable + forcible stop.
  Every battery handed back gets forcible stop first (v2.0: through `script.hbc_battery_command`, which calls
  the battery's driver, for Marstek `script.hbc_marstek_command` in `modbus/hbc_driver_marstek.yaml`). The package also holds `sensor.hbc_health` and the alert
  *HBC+: alert when the control loop keeps logging errors*.
