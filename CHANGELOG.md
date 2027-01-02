# Changelog

All notable changes to HBC+ (Home Battery Control Plus). The user guide has the details: *What's new* and
*Updating from …* per version ([English](docs/user-guide.en.md), [Nederlands](docs/gebruikershandleiding.nl.md)). Dutch version: [CHANGELOG.nl.md](CHANGELOG.nl.md).

## [1.4.2] – planned (no date yet)

A small release: the dashboard, the flows, `hbc_battery.yaml` (tab names only), `hbc_control.yaml` and `hbc_prices.yaml` change.

### Added
- **Energy overview** — a new view with three charts, opened with a tile under *Settings & details*. Above the zero line: grid import,
  battery discharge and solar. Below it: grid export and battery charge. Home use is purple. The totals in kWh are above and below each
  chart, and show how much of your solar power the house used directly and how much went to the grid.
  - *Power in a day, in W*: per 5 minutes, for today or a day you choose with the arrows or the calendar (needs apexcharts-card 3.0
    or newer). Days older than about 10 days show the average per hour.
  - *Last 30 days, kWh per day* and *Last 12 months, kWh per month*: one bar per day or per month.
  - It reads the statistics Home Assistant already keeps, so earlier days show too, back to the first day HBC+ measured.
- **Hourly prices** — a switch under *Tariff source* (*Details*) for suppliers that bill per hour. Every quarter gets the average
  price of its hour, so Price no longer picks on differences you do not pay. Only with Grid Clock.
- **Own fees** — enter the buy fee (incl. VAT), sell fee and sell bonus of your contract yourself, instead of those of Grid Clock. VAT
  and energy tax come from the feed. Both switches are off by default.
- **Links to the release notes and the changelog** — *Release Notes v1.4* and *Change log v1.4.2* in *Info & guides* on the Overview,
  below *User guide* and *HBC+ for beginners*.
- **Link to the HBC+ Installer app** — the message that a new HBC+ version is available links to the *HBC+ Installer* app, when that app
  is installed.

### Changed
- **Discharging down to 0 %** — *Stop discharging at* (Batteries view, per battery) now goes from 0 to 80 % instead of from 11 %, for
  batteries that may be used completely. For Marstek the advice stays 11 %. Your setting does not change with the update, and a new
  installation still starts at 11 %. Did you lower the minimum in `hbc_control.yaml` yourself? Then a value below 11 % goes back to
  11 % once, at the first start: set it again on the dashboard.
- **Warning for a low discharge limit** — with *Stop discharging at* below 11 %, the Batteries view warns under the settings of that
  battery that discharging below 10 % might damage the battery or shorten its lifetime. Your setting stays as you chose it.

### Fixed
- **Links in notices and cards work again** — *Open Node-RED log*, *Open Phase guard*, *Open Setup* and *Price guard settings* on the
  dashboard did nothing: Home Assistant removed the address. They now open the right view.
- **No HELIOS warning right after a restart** — HELIOS calculates its first plan shortly after Home Assistant has started. Until then
  HBC+ still runs *Full stop*, but the warning *HELIOS has no plan* now comes only when there is still no plan after 3 minutes.

## [1.4.1] – 31 December 2026

### Added
- **Link to *HBC+ for beginners*** — in *Info & guides* on the Overview, under *User guide*. The *for dummies* guides are now called
  *HBC+ for beginners* / *HBC+ voor beginners*.

### Fixed
- **Charge oscillated around its goal** — with *Then switch to* on *Self-consumption* or *Zero import*, the batteries kept flipping
  between charging and discharging around the goal until the Oscillation Guard stepped in. Charge still stops at the goal, but starts
  again only when the usable energy of all batteries together is 3 % of their maximum below it. A new charge block, another goal or a goal
  you raise charges to the full goal again. With *solar forecast*, a higher goal counts once the batteries are more than that margin
  below it.
- **Calmer after a time-out** — when a strategy does not answer within 1 second, the control loop runs at most once every 3 seconds for
  30 seconds, as with a high load. Before, the rate limiter did not notice a time-out.
- **False alarms on a new installation** — the setup check reported *missing input_text.hbc_strategy_arbiter* until you changed the
  strategy for the first time, and did not report it when the helper really was missing. Outside *Full control*, a missing heartbeat is
  now a warning (*not checked yet*) instead of an error, and *Software versions* only says that Node-RED is not running when
  `sensor.hbc_health` has no value either.
- **Clearer logbook entry of *HBC health*** — it now says *in the 10 minutes before this entry* instead of *in the last 10 minutes*. The
  entry is written once, when the status changes, so an older one looked like a current problem.

## [1.4.0] – 30 December 2026

A minor release: every part has the new version.

### Added
- **Update the Node-RED tabs with a button** — *Check Node-RED tabs*, *Update Node-RED tabs* and *Put the previous tabs back* on the
  *Setup* view. The update makes a backup, replaces every HBC+ tab in one request, removes extra copies, checks that the new tabs
  work and otherwise puts the previous ones back. It also removes the tabs of the original HBC (CodeBob), so it can do the Node-RED
  part of a migration. Other tabs, the server node, credentials and the environment variables of the
  HBC+ tabs stay. Only with the Node-RED app in Home Assistant. New `hbc_update_flows.py` and a copy of `hbc-plus-all-flows.json` in
  `packages/hbc_plus/`; scripts `hbc_flows_check`, `hbc_flows_update` and `hbc_flows_restore`, `shell_command.hbc_flows` and two
  sensors in `hbc_control.yaml`. The hints of *HBC+ health* name the button.
- **Setup view shows the next step of an update** — new package files are in the folder but not loaded yet (with a *Restart Home
  Assistant* button), the packages are loaded and the Node-RED flows are next, or everything is up to date. New
  `sensor.hbc_package_files` and `binary_sensor.hbc_restart_needed` in `hbc_control.yaml`.
- **Price: *Add additional quarters when needed*** — with this switch on, Price also charges in regular quarters that fall between cheap
  ones, when the cheap quarters cannot fill the batteries within the import limit. The price decides: at most
  1 ct/kWh above the cheap quarters around it, however long the gap is, cheapest first and no more than needed. Cheap quarters are never removed. Off by
  default. New `input_boolean.house_battery_dynamic_add_regular` in `hbc_control.yaml`, step 3c in *Determine price
  strategy*, attribute `regular_added` on `sensor.hbc_energy_prices_data` and a line in the status box of *Price*.
- **Price: *Save energy for expensive hours*** — with this switch on, the batteries stop supplying the house while HBC+ expects to need
  the stored energy in quarters that cost at least 1 ct/kWh more, and *Sell* only sells what is left over. Uses the learned load
  profile. Off by default. New `input_boolean.house_battery_dynamic_save_energy` in `hbc_control.yaml`, step 3d in *Determine
  price strategy*, attribute `save_energy` on `sensor.hbc_energy_prices_data` and a line in the status box of *Price*.
  *Next quarter* on the Overview follows it (`hbc_dashboard.yaml`).
- **Charge and Sell: *Stop after reaching the goal*** — once the goal is reached, the strategy after it becomes your own choice, so
  Charge or Sell does not start again when the batteries drop below or rise above the goal. Off by default, only with control mode
  *Manual*. It waits until the goal has been reached for 30 seconds with data from every battery. New
  `input_boolean.house_battery_strategy_charge_stop_at_goal` and `…_sell_stop_at_goal` and automation
  `hbc_goal_reached_stop` in `hbc_control.yaml`, HA event `hbc_goal_reached` from the Charge and Sell flows.
- **Average price of the energy in the batteries** — the *Savings* view shows what a stored kWh cost you, losses included, and
  how much of the stored energy is solar: the line *In the batteries* in the first card. *Battery remaining energy* on the
  Overview shows the price too (`hbc_control.yaml`). Grid energy counts at the buy price,
  solar at 0 ct. Every charge changes it, discharging does not. Only with *Tariff data source* Grid Clock. New
  `sensor.hbc_battery_energy_price` and `sensor.hbc_battery_solar_energy` in `hbc_savings.yaml`; information only, HBC+ does
  not steer by it.
- **Warning for duplicate Node-RED tabs** — *HBC+ health* names every HBC+ tab that is in Node-RED more than once and says how to fix
  it, also on the *Setup* view. A second copy stops the battery control. New attribute `duplicate_tabs` on `sensor.hbc_health`.
- **Separate breaker per battery** — for two or more batteries on one phase that each have a breaker of their own. With the switch
  on, the battery no longer counts on *Battery circuit* but gets its own limit in *Breaker value* (W; 0 = the value of
  *Battery circuit*). The grid fuse still counts every battery plus the house. Off by default. Choose *Shared headroom* to let the
  batteries run at the same time. New: `input_boolean.marstek_m1_separate_breaker` … `m6`, `input_number.marstek_m1_breaker_w` … `m6`
  and `sensor.hbc_phase_l1_circuit_power` … `l3` in `hbc_battery.yaml`; the Start, Charge, Sell, Self-consumption and Phase monitor
  flows change with it.

### Changed
- **Setup check: no warning on a single-phase connection** — *P1 power per phase* is now OK when the sensors of phase 2 and 3 do not
  exist, L1 equals the total and every battery is on *L1* or *Own circuit*. In other cases the warning stays and says what to do, because on a
  three-phase connection the phase guard cannot protect a phase without a sensor. *Measure phases* then says *Single-phase
  connection* instead of *Not measured* (`hbc_battery.yaml` and the dashboard).
- **Price: the help for *Select strategy* uses the names from the list** — *Charge PV* is what the rest of the dashboard calls
  *Solar only*, and the help now says per strategy what happens to PV surplus.
- **Dashboard: one Overview instead of seven tabs** — *Batteries*, *Phase guard*, *Peak shaving*, *Savings*, *Tariff & price guard*, *Connections*,
  *PID Control*, *Node-RED log* and *Setup* are sub-views. You open them with three rows of tiles under *Settings & details* on the
  Overview, and each tile shows a status, such as the SoC, the guard mode or the savings this month. The back arrow returns to where
  you were. The addresses of the existing views stay the same, so links keep working.
- **Dashboard: tile icons show the status in color** — *Batteries* by charge level (green from 70 %, yellow from 30 %, red below), *Savings*
  green when positive and red when negative, *Phase guard* and *Tariff Source* (the price guard) yellow on *Monitor* and green on *Enforce* or *On*,
  *Peak shaving* green with a limit on, *PID Control* green while the PID runs, *Node-RED log* green when ok, yellow with warnings
  and red with errors or *not running*, *Setup* green when
  everything is done and ok, yellow with warnings and red with errors.
- **Dashboard: new and renamed views** — *Peak shaving* was part of *Phase guard*. *Setup* (setup steps, setup check, software versions)
  and *Connections* (EV stop trigger, MQTT requests, notifications) were part of *Settings*. What was left of *Settings* is now
  *Tariff & price guard*, and *Logging* is now *Node-RED log*.
- **Dashboard: moved sections** — *Round-trip efficiency*, with the suggested *Minimum spread* and *Wear cost*, moved from *Savings* to
  *Batteries*. *Battery phase test* moved from *Batteries* to *Phase guard*; the messages that point to it (`hbc_battery.yaml`) follow.
  *Calibrate now* is now under *Battery calibration settings*.
- **Dashboard: tariff data source on the *Tariff & price guard* view** — the section *Tariff data source* moved from the Overview to the 1st
  column of the *Tariff & price guard* view, with the price guard settings next to it. It now also shows in *Dashboard mode*. The tile on the
  Overview that opens the view is called *Tariff Source* and shows the chosen source; its icon color follows the price guard.
- **Dashboard: external controller next to *Control mode*** — with control mode *External*, the chosen controller (*HELIOS* or
  *Batterijplan*) shows on the right of the *Control mode* heading.
- **Dashboard: active strategy next to *Strategy*** — with *Full control*, the strategy that runs now shows on the right of the
  *Strategy* heading, with the same name as the *Strategy* badge at the top.
- **Round-trip efficiency: simpler section** — one status box and one card. The table per battery is gone: each battery's card shows its
  efficiency with the energy in and out, and the status box shows the total and explains a ⚠️. *Suggested Minimum spread* with
  *Use* only shows when the suggestion differs from your setting.
- **Node-RED log: errors and warnings listed** — the view lists those of the last 10 minutes, with how often and when, also without
  *Live*. The tile on the Overview shows how many there are, or *ok*.
- **Node-RED log tile says *not running*** — within 2.5 minutes after Node-RED stops. HBC+ now sends its health every minute instead
  of every 5, and `sensor.hbc_health` is unavailable after 2.5 minutes without it instead of 15. Update the Start flow and
  `hbc_control.yaml` together: with an older Start flow the tile says *not running* in between.
- **Price chart: price class always visible** — a quarter in which feeding in costs money has a purple dot below its bar
  instead of a purple bar, so you see whether it is cheap, regular or expensive. Additional quarters are light green.
- **Price chart: sell price visible outside the bars** — where the sell line has no bar behind it (below 0 ct or above the buy price), it has
  the text color of your theme, so it is white on a dark theme. It was black everywhere. Over the bars it stays black.
- **Next quarter shows the price** — under Price the tile gives the buy price of that quarter after the price class, for example
  *regular price (23.4 ct/kWh)*. With a strategy you chose yourself (Manual) it says *unchanged (23.4 ct/kWh)*
  (`hbc_dashboard.yaml`).
- **Overview: *Using Charge* and *Using Sell*** — an info row under both headings opens a popup with every setting, the power used and an
  example, like *Using Charge Deadline*.
- **Overview: *Strategies* starts with the strategy itself** — with Dashboard mode off, the *Strategies* heading and *Using Strategies* are
  hidden; in Dashboard mode they still show.
- **Clearer names for buttons and rows** — *Show onboarding details*, *Show software version details* and *Show setup details* on *Setup*,
  *Show phase details* under *Battery phase test*; each changes to *Hide …* while it is open. The folded
  rows for calibration and load forecast show only their name; tap a row for the values.
- **Every badge visible on the sub-views** — the badge row goes on to a second line instead of scrolling past the right edge. *PID Control*
  and *Node-RED log* have the same badges as the other views.
- **Info & guides without the *Logging* link** — the *Node-RED log* tile opens that view.
- **Info & guides: *Report a problem* and *Request a feature*** — below *Troubleshooting*, open the forms on GitHub. The form for problems is new; both forms are in English and Dutch.
  The number in brackets is how many are open on GitHub, asked at start and every 6 hours; without an answer there is no number.
  Click the number to open that list on GitHub. New
  `sensor.hbc_open_problem_reports` and `sensor.hbc_open_feature_requests` in `hbc_control.yaml`.
- **Info & guides: Ko-fi button in the style of the GitHub stars** — the same small button instead of the large green one,
  with the number of supporters beside it (`assets/ko-fi.json` on GitHub, updated by hand).
  Supporters who agreed to it are listed by name below the button. New `sensor.hbc_supporters` in `hbc_control.yaml`.
- **Dashboard links** — the links between views stay in the dashboard you are in, so its URL no longer has to be
  `home-battery-control-plus`.
- **UI eXtension replaces card-mod** — the dashboard styling now comes from UI eXtension (UIX), which loads before the cards.
  With card-mod the dashboard sometimes missed its colours and frames, with an empty round badge next to the clock, until you
  opened another dashboard. The dashboard keeps its `card_mod:` keys, which UI eXtension reads too, so card-mod still works.
  `sensor.hbc_marketplace` accepts either one; *Software versions* recommends UI eXtension when it finds card-mod. The
  installation guide has the steps.
- **Net metering removed from HBC+** — the texts no longer mention it, and the Grid Clock feed parser has no rule for it any more. HBC+
  uses the sell price of the feed as it is. In Belgium the costs of your *Grid operator* are therefore added to the buy price only: before,
  the market price without a supplier also got them on the sell price. A supplier without a sell price now shows none; Price and
  *Savings* then use the buy price, as with other sources. Prices in the Netherlands do not change.
- **Overload messages name the breaker** — *Battery circuit overloaded* shows per phase the power and the limit of the breaker that is
  over it, and *Shared phase without protection* also looks at the grid fuse and at a battery's own breaker.
- **Docs** — all guides describe v1.4. New in the installation guide: *Installing the flows with the button* and *Installing the flows by
  hand*, with the dashboard now before the flows in every update, and *From card-mod to UI eXtension*, with how to check for an
  `extra_module_url` line, and what to do when the dashboard shows no colours or frames. The user guide says which HBC+ settings
  Batterijplan 2.0 and newer can change.

### Fixed
- **Warning when the prices have expired** — when Node-RED stopped, the tariff card stayed green with yesterday's prices and an empty
  chart. `binary_sensor.hbc_price_data_missing` (`hbc_control.yaml`) now also turns on when the last price is over, with `status`
  *expired*; the tariff card, the warning on the Overview and the notification after 30 minutes then say to check Node-RED.
- **Price guard status box** — *Next negative price* always said *none in the price list*. The box now also says when there are no
  prices yet, and why the guard does not act on *On*.
- **A restart of Home Assistant no longer counts as errors** — *Connection lost*, and an entity that is not found while there is no
  connection, are treated like other short drops: a warning only when the connection stays away for 3 minutes.
- **Dashboard version check** — *Software versions* now takes the release to compare with from the dashboard's own version instead of
  a separate number, so it only says *Dashboard … does not match* when the versions really differ.

## [1.3.2] – 24 December 2026

Changed parts: the Node-RED flows, `hbc_battery.yaml`, `hbc_control.yaml`, `hbc_dashboard.yaml`, `hbc_deadline_charge.yaml`,
`hbc_savings.yaml` and the dashboard (EN/NL).
Only `hbc_prices.yaml` stays 1.3.1.

### Added
- **P1 watchdog** — without P1 data for 30 seconds, or with a grid power that has not changed at all for 2 minutes, HBC+
  now stops every battery and *Health* shows *No P1 data*. Before, the batteries kept their last command for up to about
  6 minutes, without the phase guard. When P1 stays away for 5 minutes, Home Assistant hands the batteries back to their
  firmware, as before. New nodes *every 10 s* and *P1 watchdog* on the Start tab.
- **Battery overload alarm per phase** — new `binary_sensor.hbc_phase_l1_battery_overload` … `l3` in `hbc_battery.yaml`:
  on when the batteries overload that phase for 10 s.
- **Alert: Shared phase without protection** — an orange line under *Status & control* and a *Shared phase* line in the
  setup check, when two or more batteries on one phase can together go above the battery circuit limit and the phase guard
  is not on *Enforce* (new `binary_sensor.hbc_phase_unprotected`).
- **Setup check: Time zone** — a warning when Node-RED runs in another time zone than Home Assistant (often UTC in Docker).
  Price then picked its cheap hours by the wrong day and hour. The installation guide says how to set it.
- **Round-trip efficiency per battery** — a table on the *Savings* view (folded under *Battery details*) and a line on each battery's card, with a ⚠️ for a battery
  5 points or more below the others. The first value comes after 6 days. Information only. New `sensor.hbc_mN_round_trip_efficiency`,
  `sensor.hbc_mN_charge_energy` and `sensor.hbc_mN_discharge_energy`.
- **Notify targets: notify entities work too** — Home Assistant (2026.5 and newer) gives every phone and tablet with the Companion app
  a notify entity (`notify.my_phone`) next to its notify action (`notify.mobile_app_my_phone`). *Notify targets* now accepts both;
  the entity gave the repair *unknown action* and no notification. Changed: `script.hbc_notify` and `script.hbc_notify_send` in `hbc_control.yaml`.
- **Info & guides: link to Troubleshooting** — above *Logging*, straight to that section of the user guide.
- **Info & guides badge** — next to *Strategies*: highlighted, the *Info & guides* block shows in the third column, below *Batteries*,
  *Prices* or *Strategies*, or on its own when all three are closed. Off by default: after every restart and on switching *Dashboard mode* on.
  New `input_boolean.hbc_show_info` in `hbc_dashboard.yaml`.

### Changed
- **Strategy requests over MQTT are off by default** — new switch *Allow MQTT requests* on the *Settings* view
  (`input_boolean.hbc_allow_mqtt_requests`). **Do you use them (`hbc/arbiter/request`)? Switch it on after the update.** While
  it is off, HBC+ refuses every request over MQTT, with an answer on `hbc/arbiter/result`. Requests from Home Assistant itself
  keep working.
- **Price: one name for the strategy choice** — *Default to* (*Regular period*) and *I want to use* (*Cheap periods*,
  *Expensive periods*) are now *Select strategy*. Name only.
- **Batteries view: clearer settings rows** — each battery and the calibration now have one folded line with its own name
  (*Marstek M1 settings*, *Battery calibration settings*); tap the line to open it.
- **Chart legends: same icons as the price marks** — the legends of the HBC+, HELIOS and Batterijplan charts now use the icons of
  the *Price marks* table, in the same size: balls for HBC+, squares for HELIOS and Batterijplan,
  in line with the text. *Sell price* is gone from the HBC+ legend; the line below it already names the sell price line. Display only.
- **Dutch texts in plainer language** — labels and explanations on the Dutch dashboard, and the terms in the Dutch guides. The
  phase guard messages and the elapsed time in error messages on the Dutch dashboard are now in Dutch too. The buttons are
  unchanged. Both dashboards now say nine setup steps instead of six. Text only.
- **GitHub workflow** — only the release job may write, and the actions are pinned to a commit. `tools/check-docs.py` also checks
  the version in the title and introduction of the guides.

### Fixed
- **Efficiency and savings used the DC power of the batteries** — so the losses of the inverter were missing: the efficiency read a few
  percent too high and the suggested *Minimum spread* too low. They now use the AC power, as the guide already said. In the first
  week after the update the efficiency moves to its new value step by step. The load forecast uses the same counters.
- **Export peak shaving charged the batteries from the grid** — with *Export peak shaving* on, *Solar only*, *Zero import*
  and *Standby* (also from Schedule and Price) steered grid import up to the export limit. They now keep export below it.
- **Sell and Charge at full power ignored the cutoffs of a single battery** — a battery at its own discharging or charging
  cutoff kept running until all batteries together reached the goal. It now stops, and may run again once its SoC is 2 %
  away from the cutoff. When every battery is at its cutoff the goal counts as reached. *Set Batteries* also refuses any
  setpoint that would take a battery past its cutoff.
- **Overload while another alarm was on** — a phase overloaded by the house load alone hid a second phase overloaded by the
  batteries, so *Full stop* did not follow. Every phase now triggers by itself, and so does switching the phase guard to
  *Enforce* during an overload: the phase guard then gets 20 seconds to solve it before *Full stop*.
- **An offline battery stopped its healthy partner** — on *Enforce*, when they share a phase. The offline battery now counts at
  its full power on the battery circuit, and the partner gets what is left (980 W with a 2500 W battery and a 16 A circuit).
- **Priority battery above the number of batteries** — for example M5 with two batteries stopped the control loop. HBC+ now
  uses M1 and shows a warning.
- **An offline battery left *Health* on ok** — *Battery not driven*, a failed phase planner or phase guard, a stuck write lock
  and unreadable settings only reached the Node-RED log. They now count in *Health*, with a hint, so the Overview shows them;
  repeated errors also reach your phone.
- **The fallback reported every battery as handed over** — when HBC+ stops, Home Assistant now reads back what each battery did,
  tries once more, and says which battery is *NOT CONFIRMED*, with the likely cause (P1 meter, an HBC+ error, Node-RED).
- **EV stop only worked with a sensor that says *on*** — *charging*, *true*, *1* and the like now count too. A sensor that drops
  out keeps the trigger on for 5 minutes. A state HBC+ does not know gives a warning on the Settings view and in the setup check.
- **Phase guard skipped a tick near the grid target** — within 15 W of the target the strategy gives no new setpoints, and the
  phase guard did not look either. On *Enforce* it now checks the last setpoints and lowers them when a phase has no room left.
- **Late replies counted for the wrong write cycle** — a slow answer of an abandoned cycle could complete the next one too early.
- **Impossible Grid Clock prices were accepted** — a price below -200 or above 500 ct/kWh now ends the price list there, with a
  warning. With the price guard on, a wrong negative price could start charging.
- **Charge cutoffs could stay at 100 %** — when Home Assistant restarted while a battery calibration was starting. The saved
  settings are now put back 2 minutes after the restart, and a new calibration never overwrites them.
- ***Health* kept its last value after Node-RED stopped** — it is now unavailable when nothing came in for 15 minutes.
- **Logging view: empty *Flow trace*** — the box stayed empty until *Live* had been on once. It now says what to do.
- **404 warning at every start** — the release check asked GitHub for `versions.json` before it knew the latest version.
- **Charge Deadline on the day the clock changes** — with Price, the cheap hours shifted by one hour on those two days a year, so
  the last cheap hour was missed in March and all of them could be missed in October.
- **Current price after Node-RED stopped** — `sensor.hbc_energy_price_now` kept the last price. It now follows the clock through
  the price list, and is unavailable when the list has no price for now.
- `sensor.deadline_cheap_blocks_tomorrow` gave hours with the unit minutes. It now gives minutes.
- **One wrong notification target blocked the others** — Home Assistant stops a script at an action that does not exist, so later
  targets got nothing and the setup check ended with an error. Every target now gets its own run (new `script.hbc_notify_send`).
- **User guide** — the introduction still said v1.2.

## [1.3.1] – 22 December 2026

Every part is 1.3.1: all six package files, the Node-RED flows and the dashboard (EN/NL).

### Added
- **Self-test: old HBC files** — new check *Old HBC files* looks in `/config/packages` (subfolders too) for package files
  left over from HBC: `house_battery_control.yaml` gives an error that says to delete it, `house_battery_control_config.yaml`
  a warning that says to rename it to `hbc_config.yaml`. New `shell_command.hbc_find_old_files` (read only) in
  `hbc_battery.yaml`.
- **Alert: Self-test found errors / has warnings** — a line under *Status & control* on the Overview when the last
  self-test has something to fix: red with errors (such as *Old HBC files*), orange with only warnings; tap it for the
  list (new `sensor.hbc_self_test_open_errors` and `sensor.hbc_self_test_open_warnings` in `hbc_battery.yaml`).
- **Alert: Marketplace items not found** — an orange line under *Status & control* on the Overview when HBC+ does not find
  a Marketplace item it needs (Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row, browser_mod); tap it to
  see which (`sensor.hbc_marketplace`, new `input_boolean.hbc_show_missing_info` in `hbc_dashboard.yaml`). Replaces the
  separate *Cheapest Energy Hours not installed* alert. User guide: the red *Configuration error* cards are now in the
  troubleshooting table too.
- **Ko-fi support button** — under *Info & guides* on the Overview, a button to support HBC+ on Ko-fi. Display only.

### Changed
- **Overview: at most three columns** — was four. *Batteries*, *Prices* or *Strategies* (one at a time) is the third
  column. Same cards, same order.
- **Settings view: three columns** — *Price guard settings* moved to the top of the 3rd column, above
  *EV stop trigger*; *Notifications* moved to the 2nd column, below *Setup check*.
- **Self-test split in two sections** — *Setup check* (button *Run setup check*) is now on the Settings view, also during
  onboarding; *Battery phase test* (button *Measure phases*, before: *Run full test*) stays on the Batteries view and still
  runs the setup check first. Each has its own result, date and details (new
  `input_boolean.hbc_show_phase_test_details` in `hbc_dashboard.yaml`). Scripts and flow unchanged.
- **Settings view: *Versions* is now *Software versions*** — heading only; Dutch dashboard: *Softwareversies*.
- **Node-RED tab names carry the full version** — *HBC+ Self-test v1.3.1* instead of *… v1.3*, and the
  *How this flow works* / *Part of HBC+* notes too. `tools/set-version.py` now renames the tabs (and the tab names quoted
  in the packages and current docs) on every flows bump, also on a patch; `tools/check-versions.py` checks vX.Y.Z.
  Updating: delete every *HBC+* tab and import `node-red/hbc-plus-all-flows.json`, as always.

### Fixed
- **Self-test: phase result stays after a setup check** — the *Battery phase test* box said *phases not measured* after
  every setup check, also when they had been measured before. It now keeps the last measured result, with its date.
- **Self-test with warnings counts as done** — the setup status (Overview and Settings) and Step 9 looked for `warning`, but
  the sensor says `warnings`, so the self-test stayed an open step.
- **Self-test: strategy options** — the check (now *Strategy options*) tests every v1.3 option of
  `input_select.house_battery_strategy`, not only *Self-test*, and says why one is missing: the old HBC definition
  still active next to HBC+ (with the version `hbc_control.yaml` reports), or a stale `hbc_control.yaml`. Before, it
  always said *copy hbc_control.yaml v1.3*, also when that file was already 1.3.0. User guide (check table,
  troubleshooting) and the *Migrating from HBC* step updated.

## [1.3.0] – 22 December 2026

Includes everything in 1.2.1 and 1.2.2.

### Added
- **Battery SoC on the Overview** — a badge next to *Battery values* switches the battery cards between the battery's
  own SoC (default) and usable SoC (new `input_boolean.hbc_show_usable_soc`,
  badge text `sensor.hbc_battery_soc_shown`). The card fields are now *Usable SoC* / *Battery SoC*, *Power*, *Max charge*,
  *Max discharge* and *Phase*. Usable SoC per battery has 1 decimal, like the battery's own SoC. Display only.
- **Strategy & Control heading** — under *Status & control* on the Overview; its popup explains that this part shows
  warnings, errors and information, and that you click an item for more details. Display only.
- **Newer versions of what HBC+ uses** — a blue line under *Status & control* when a Marketplace item, the
  Mosquitto broker or Node-RED app, or Batterijplan or HELIOS has a newer version; tap it for the list (new
  `sensor.hbc_component_updates`, `input_boolean.hbc_show_update_info`).
- **Quarter budget (CAPTAR)** — *Limit type* *Quarter budget* turns the import limit into an energy budget per
  15-minute quarter, the way the Flemish capacity tariff bills: a new *CAPTAR quarter budget* node in the Start flow
  sets the import limit every strategy reads to what the quarter may still import. Short peaks pass when the quarter
  can absorb them; Charge and Charge Deadline use what is left. Uses the meter's quarter average
  (`sensor.p1_meter_average_demand`) when available. On by default for Fluvius (Flanders), otherwise *Instant* (as
  before). Settings, sensors and the default in `hbc_control.yaml`; badge *Import 15 min* on every view.
- **Export 15 min badge** — with export peak shaving on, a badge on every view, right of *Import 15 min*, shows how
  much of the quarter's export energy (*Limit power to grid* × 15 minutes) is already fed in: green, amber when the
  current export power would end the quarter above 100 %, red at 100 %. New `sensor.hbc_export_quarter_used` and
  `sensor.hbc_grid_export_quarter` (`hbc_savings.yaml`). Display only: export peak shaving still works on instant power.
- **Dutch dashboard** — `dashboards/hbc_plus.nl.yaml`: the same dashboard in Dutch (same views, entities and URL).
  `tools/set-version.py` and `tools/check-versions.py` keep its version numbers in step with `hbc_plus.yaml`.
- **Savings** (F1) — new *Savings* view: what your energy cost with the batteries compared with without them, per day,
  month and year, split into stored PV and charging from the grid. In `hbc_savings.yaml`.
- **Measured round-trip efficiency** (F2) — `sensor.hbc_round_trip_efficiency` over 7 days and a suggested *Minimum
  spread* you can take over with one button. Optionally Price pairs on what a kWh really earns after losses
  (*Price uses measured efficiency*, off by default). The daily snapshots survive a restart of Home Assistant
  (`sensor.hbc_round_trip_efficiency_snapshots`).
- **One notification setting** (F3) — every HBC+ notification goes through `script.hbc_notify`. Set *Notify targets*
  once on the *Settings* view (comma-separated; empty = `notify.notify`), with a *Send a test notification*
  button. In `hbc_control.yaml`.
- **Battery calibration** (F4) — a battery that has not been full for 14 days is charged to 100 % once, in the
  cheapest block after midnight, with Charge Deadline; its charge cutoff goes to 100 % for that night and back
  afterwards. On by default (*Auto*). In `hbc_battery.yaml`.
- **Strategy requests from Home Assistant** (F5) — `script.hbc_strategy_hold` and `script.hbc_strategy_release` hold
  a strategy through the Strategy arbiter, with a time-out, without Node-RED; also via MQTT (`hbc/arbiter/request`).
  Active holds show on the Overview (`sensor.hbc_strategy_holds`).
- **Power setpoint for Charge and Sell** (F6) — a flow that calls *Charge* or *Sell* can pass a total power in
  `msg.power_setpoint = { for, w, by }`; the batteries then run at that power instead of their maximum, within the
  phase rules and the grid limit. For a HELIOS flow that runs the power Helios planned. Without a setpoint nothing
  changes.
- **Version check** (F7) — every HBC+ tab registers its version and the packages have `sensor.hbc_package_version`;
  *HBC+ health* warns (*HBC+ version mismatch*, `sensor.hbc_health` attributes `version_ok`, `version_issues`) when
  tabs, or flows and packages, are of different HBC+ versions, or a tab is missing.
- **Update check** — the Overview shows *HBC+ vX.Y.Z is available* under *Status & control* when GitHub has a newer
  HBC+ release than your packages, with a link to the release notes. Home Assistant asks GitHub at start and every
  6 hours (`sensor.hbc_latest_version`, `binary_sensor.hbc_update_available`); no token or personal data is sent.
  Copy `packages/hbc_control.yaml` again and paste the dashboard again.
- **Version check per part** — every package file has its own version (`sensor.hbc_version_<file>`) and *HBC+ health*
  also checks those against the flows, so one old or missing package file now gives *HBC+ version mismatch* too.
  The dashboard checks itself: a card on the Overview says when it is of another release than the packages and
  flows. `sensor.hbc_package_version` is now the newest version installed (packages and flows), with the
  attributes `files`, `flows` and `mixed`; new `sensor.hbc_release_number`. A *Versions* list on the Settings
  view shows every part, grouped: the dashboard, *Node-RED flows* with each tab (new attribute `flow_versions` on
  `sensor.hbc_health`), *Package files* with each file, and *Marketplace* with each item. A minor release replaces every part; a patch release only the parts it changed, and its
  notes say which. For maintainers: `tools/set-version.py`, `tools/check-versions.py` and a GitHub Action that
  checks a release tag.
- **Marketplace items in the version check** — `sensor.hbc_marketplace` finds the five Marketplace items HBC+ needs
  (Cheapest Energy Hours, card-mod, apexcharts-card, fold-entity-row, browser_mod) through their Marketplace update entities, by
  repository, so a renamed entity still counts. The *Versions* details on the Settings view list each with the
  installed and the latest version (a newer one in orange, a missing one in red), and the *Versions* status box
  warns when one is missing.
- **Apps in the version check** — `sensor.hbc_apps` checks the apps and services HBC+ needs: MQTT set up and
  connected, Node-RED running (a report from *HBC+ health* within 11 minutes), and with the Supervisor the version of
  the Mosquitto broker and Node-RED apps. They show under *Apps* in the *Versions* list; the *Versions* status box
  warns when MQTT or Node-RED does not work. An external broker or a standalone Node-RED is not a problem.
- **Update notice per part** — a release carries `versions.json` (every part and its version); Home Assistant reads
  it at the release tag (`sensor.hbc_release_manifest`), and the Overview lists each part older than the latest release
  of your version line, the dashboard included (*Not every part of HBC+ vX.Y.Z is installed*;
  `sensor.hbc_outdated_parts`, `sensor.hbc_release_dashboard_number`). The dashboard header takes its version from the
  same constant as the other version cards.
- **Release zip** — a release has `hbc-plus-vX.Y.Z.zip` under *Assets* with only what users install. For maintainers:
  the GitHub Action makes a draft release with the zip, `versions.json` and notes (CHANGELOG entry plus the files to
  copy) on a tag; `tools/release-files.py` lists what changed since the last tag and refuses a changed part without a
  new version; `tools/check-docs.py` checks that the English and Dutch guides are in step; `check-versions.py` also
  checks that every tab is identical in `hbc-plus-all-flows.json` and in its own file; `tools/hooks/pre-commit` runs
  the checks before each commit.
- **Setup self-test** (F8) — one button on the *Batteries* view checks the setup (P1, battery entities,
  master mode, heartbeat, health, the Node-RED flow, price sensor pin, notify targets, EV stop trigger) and
  measures per battery on which phase it is connected (800 W for about 35 s per battery, up to three attempts).
  A phase that differs from the phase map is applied only with *Apply phase map*. In `hbc_battery.yaml`,
  new tab *HBC+ Self-test v1.3*, results in `sensor.hbc_self_test_status` and `sensor.hbc_self_test_phases`.
- **Load forecast** (F9) — HBC+ learns the house use per quarter (working days and weekend days apart) and
  forecasts the next 24 hours (`sensor.hbc_load_forecast`). Optionally (*Price uses load forecast*, off by
  default) Price keeps only the cheap quarters the expensive quarters need, from the cheapest before each.
  In `hbc_savings.yaml`; chart and settings on the Savings view.
- **Steered by Batterijplan** (F10) — when [Batterijplan](https://github.com/satscan1/hbc-batterijplan) (Live) steers
  Price, the dashboard shows it: the *Control mode* badge says *Batterijplan* (the *Controller* badge stays *HBC+*), and its
  plan has its own chart under control mode *External*, below *Price marks Batterijplan uses* (with a legend); the
  chart under *Pricing* shows it too in Dashboard mode while Batterijplan is on, HBC+'s own marks otherwise. The Price modes stay editable; Batterijplan sets them every quarter. In
  `hbc_prices.yaml` (`binary_sensor.hbc_managed_by_batterijplan`, on while `switch.batterijplan_live`
  is on and Batterijplan reports its plan as live); without Batterijplan nothing changes.
- **Batterijplan on and off from HBC+** — control mode *External* (the tile was called *HELIOS*) now asks which
  controller decides (`input_select.hbc_external_controller`): *HELIOS* (strategy Helios) or *Batterijplan*.
  *Batterijplan* sets Price and switches `switch.batterijplan_live` on; any other choice switches it off first, so
  Batterijplan puts your own Price modes back before the new strategy is written. Switching *Live* in Batterijplan
  itself moves the choice along (on: *External* + *Batterijplan*, off: *External* with both buttons off); the *HELIOS*
  and *Batterijplan* buttons are toggles, at most one on (both off: HBC+ runs Price on its own); Batterijplan's own *Charge*
  for a charge block, and *Self-consumption* / *Charge* with a fixed contract, keep it there. Without Batterijplan, or with
  its *Live* off, the batteries stop (*Full stop*, see *External: missing controller*). Under *External* + *Batterijplan* the Overview shows *Min. price difference* and the cheap and
  expensive hours, which still mark the quarters. Both dashboards.
- **Market price** — every entry of `marks` on `sensor.hbc_energy_prices_data` has `market` next to `price` (buy) and
  `sell`: the bare day-ahead price from the Grid Clock feed (its `spot`; no VAT, tax, supplier margin or grid costs),
  `null` with any other source. New `sensor.hbc_energy_market_price_now`; the shared price fetch returns
  `data_all.market`. For flows such as HELIOS; Price itself does not use it.
- **Managed by HELIOS** — with control mode *External* (strategy *Helios*) the *Control mode* badge says *Helios*
  and the *Controller* badge stays *HBC+* (the Overview says *HELIOS has no plan* when no plan is found). Display only.
- **HELIOS plan chart** — with *External* + *HELIOS* chosen, a chart below *Price marks HELIOS uses* colours the
  future bars by the HELIOS strategy planned
  (`input_number.helios_optimizer_energy_plan`, attribute `plan`, `strategy`) in the HELIOS colours, with a legend and the planned strategy in the
  tooltip; past bars show the sub-strategy HELIOS really ran (Recorder history), other past bars are dark grey
  (*Not steered*). The Batterijplan chart colours past bars from the history of `sensor.batterijplan` (attribute
  `actie`; faded while not Live), and before there is any Batterijplan history from the mode HBC+ itself ran. Without a HELIOS plan the future bars show the normal price marks. Display
  only.

- **Follow month peak** — for a capacity tariff that bills the highest 15-minute import peak of the month: once
  this month's peak (`sensor.p1_meter_peak_demand_current_month`, W or kW) is more than *Bandwidth before raising*
  above the import limit, HBC+ raises `input_number.house_battery_control_power_limit_import` to that peak for the
  rest of the month, so the batteries stop spending energy on a peak that is billed anyway; on the 1st the original
  limit (saved in `…_power_limit_import_base`) comes back. Off by default
  (`input_boolean.house_battery_control_power_limit_import_follow_peak`, bandwidth
  `input_number.house_battery_control_power_limit_import_follow_band`, 0–2000 W). On the Phase guard view under the
  import limit, with the month peak and *Raised to … W* while raised. A HomeWizard P1 named *P1 meter* has the month
  peak; other meters: new option C in `hbc_config.yaml`. In `hbc_control.yaml`.
- **Next quarter** — a card under *Now* on the Overview shows the strategy for the next quarter and why (period or
  price class), from `sensor.hbc_next_quarter_strategy`. A hold or the price guard is not foreseen.

### Changed
- **Info & guides at the bottom of the fourth column** — the *Info and guides* block (user guide, Logging, GitHub
  star) is now called *Info & guides* and sits at the bottom of the Overview's fourth column, under *Batteries*,
  *Prices* or *Strategies*, whichever that column shows. Dashboard only, in `hbc_plus.yaml` and `hbc_plus.nl.yaml`.
- **Price list scrolls in its own column** — on wider screens (870 px and up) the Overview price list (*Price marks*)
  is never taller than the screen: the list scrolls inside its column while the rest of the page stays put, and the
  table header stays visible. On phones the list is unchanged. Dashboard only (card-mod), in `hbc_plus.yaml` and
  `hbc_plus.nl.yaml`.
- **Charge Deadline under Price and Schedule** — under Schedule, *Window from* and *Ready by* take *From* and *To* of
  the period set to Charge deadline and are hidden too, and a period past midnight (23:00–06:00) is one slot until
  the next morning instead of being cut at 23:59:59 (`sensor.deadline_pacing`, attribute `slots`). Under Price: when Price runs Charge Deadline in its cheap periods, *Window from* and *Ready by*
  follow the cheap hours by themselves (first cheap block of the day to the end of the last; tomorrow's once today's
  are over) and the dashboard hides them. New automation in `hbc_deadline_charge.yaml`. A cheap block that runs past
  midnight is now one block (23:00–03:00): `sensor.deadline_cheap_blocks` keeps a run that starts today going into
  the next morning (times after midnight read from 24:00:00 up, for example 27:00:00 = 03:00), so the plan paces over
  the whole night instead of trying to finish by 23:59.
- **SoC is usable SoC** — the SoC fields of Charge, Sell and Charge Deadline, the battery cards and the
  *Charge* / *Sell* cards now use usable SoC: 0 % at the discharging cutoff, 100 % at the charging cutoff
  (new `sensor.hbc_battery_fleet_usable_soc` and `sensor.hbc_m1_usable_soc` … `_m6_`). *Sell until SoC* now runs
  0–99 %, *Charge until SoC* and *Deadline target SoC* 1–100 %. **Check your values when updating.** Below the
  discharging cutoff the battery cards and *Battery remaining energy* show a negative percentage; *Battery remaining
  energy* shows the usable SoC after the kWh (*02:10 hours (2.25 kWh · 50%)*).
- **What runs now has a blue frame** — on the Overview: the price class of the current quarter (Price), the active
  period (Schedule; periods A–E and *Rest of the day* now each have a card) and, in the *Strategies* column, the
  strategy that runs (Price, Schedule, External). In Dashboard mode the *Strategies* column shows only that strategy;
  Self-consumption, Solar only, Zero import, Standby and Stop show as one blue card. The *Strategies* column now also
  shows with External. The Schedule status box has bold period labels and grey modes.
- **Controller badge** — says *Battery* or *Manual* when the firmware decides (was *Marstek*;
  `sensor.hbc_steered_by`), with the icon of its button; the *HBC+* button has the steering wheel, Batterijplan the
  battery with a clock. The grey *Batteries*, *Prices* and *Strategies* badges keep a grey icon.
- **Badges and status boxes** — the badges sit in two rows: what HBC+ does on top (*Health*, *Controller*,
  *Control mode*, *Strategy*, *Import 15 min*, *Export 15 min*, *Time*, all blue), the switches below: *Dashboard* / *Configure* (before
  *Dashboard mode* / *Control mode*), *Batteries*, *Prices* and *Strategies*, with a grey border, amber while open.
  The *Strategy* badge always names the sub-strategy with Schedule and Price, also before Node-RED reports it, in
  friendly words (*Charge only*, *Discharge only* and *Peak shave* included; `sensor.hbc_control_state`). In the
  status boxes a label such as *Next cheap:* or *Grid fuse:* is bold with its value in grey. The import peak shaving
  card folds its numbers under *Limits* and *Month peak*, and with *Quarter budget* its status box ends with a
  *Settings* line. The *Versions* list says *Marketplace*.
- **HELIOS flow check** — *No active HELIOS flow in Node-RED* (before: *HELIOS flow is not installed*) shows when
  Node-RED reports its tabs but *HBC+ Strategy Helios* is not active: with strategy *Helios* the batteries would keep
  their last setpoint (`binary_sensor.hbc_helios_flow_missing`, new attribute `reason`).
- **Dynamic is called Price** — every text you see (dashboard, helper names, notifications, self-test, Node-RED tab
  *HBC+ Strategy Price* and its help texts, README and user guide) says *Price*, like the control mode. The strategy
  value stays `Dynamic`, and so do entity ids and link-in names, so automations, Batterijplan and HELIOS keep
  working. The flow file is now `02 strategy-price (HBC+).json` (was `02 strategy-dynamic (HBC+).json`).
- **Timed is called Schedule** — the Node-RED tab is now *HBC+ Strategy Schedule*, like the control mode, and the
  *Flow trace* on the Logging view shows *Price* and *Schedule* (strategy and flow) instead of `Dynamic` and `Timed`.
  The strategy value stays `Timed`, and so do entity ids and link-in names. The flow file is now
  `02 strategy-schedule (HBC+).json` (was `02 strategy-timed (HBC+).json`). Importing
  `hbc-plus-all-flows.json` is unchanged; if you import tab files one by one, use the new names.
- **Savings view** — three figures (today, this month, this year) in green or red replace the tiles; each heading
  (Savings, Round-trip efficiency, Saving per day, Charged per month) has a grey line under it that opens a short
  explanation. One chart *Saving per day, last 30 days* (green saved, red cost more)
  replaces the with/without chart. Round-trip efficiency gets a status box (snapshots collected with a bar, a warning,
  or the efficiency with the suggested *Minimum spread*); *Use the suggested Minimum spread* only shows when there is
  a suggestion and *Wear cost* moved into a folded *Settings* row. *Charged per month* shows this month as one bar
  (stored PV and from the grid) above the 12-month chart.
- **Load forecast chart** — quarters not learned yet are indigo instead of faint grey, so they stand apart from the
  other quarters.
- **Load forecast (Savings view)** — a status box shows how far learning is (working days of 7, weekend days of 4) or
  what Price did with it; the chart starts at 0 W, shows expensive quarters in red and quarters not learned yet in indigo;
  *Margin* and *Forget the learned profile* moved into a folded *Settings* row.
- **Battery cards (Batteries view)** — each battery shows what it does now, a bar of its usable range with how full
  it is (*84 % · 3.7 kWh left*), its max power out and in on a line of its own, and its settings in a folded *Settings* row.
  Clearer names: *Stop discharging at*, *Stop charging at*, *Max discharge power*, *Max charge power*.
- **Battery life** — the charging order is shown in one line (*Order now: M6 → M1 → M2 …*, with what the rotation
  does and how the batteries discharge); battery buttons M1 … M6 replace the number stepper for *Charges first*;
  *Stop after idle* and *Hysteresis* no longer show their value twice.
- **Phase guard view** — one status box replaces the *Guard* and *Phase findings* tiles (*All phases within limits*,
  *HBC+ is keeping a phase within its limits*, *N findings Enforce would correct*). Each phase is one card: what
  happens on it, two bars with 0 W in the centre (*Grid vs fuse*, *Batteries vs circuit*) instead of the six gauges,
  and the batteries with a small SoC bar. The details moved into a popup on the phase heading.
- **Calibrate now** — a button under *Battery calibration* starts a calibration straight away (every battery that is
  due, or else the one longest without a full charge), from the grid at today's prices; the usual start and finish
  automations take over (`script.hbc_calibration_now`, field `batteries` for automations).
- **Batteries view: calibration and phase test** — each starts with a status box that names the outcome (*No
  calibration needed · Next: M1 in 6 days*, *M2 calibrates tonight*, *All checks passed*, *M2 on another phase*). Calibration
  shows a coloured bar per battery with the days left, and its folded *Settings* row shows the current settings.
- **External: missing controller** — the *Control mode* badge names the chosen controller (*Helios* or
  *Batterijplan*; new `sensor.hbc_control_mode_shown`, your choice stays *External*); with both buttons off HBC+ runs
  Price on its own and the badge says *Price*. When the chosen controller cannot steer, the batteries stop and the
  *Controller* badge says *HBC+* (`sensor.hbc_steered_by`): Batterijplan not installed or *Live* off for a minute
  (new `binary_sensor.hbc_batterijplan_issue`) -> HBC+ runs *Full stop*, the *Batterijplan* button gets a red border
  and the Overview shows *Batterijplan is not installed* or *Batterijplan is not steering*; when Batterijplan can steer
  again HBC+ goes back to Price. HELIOS without a plan -> the HELIOS flow runs *Full stop* (*HELIOS has no plan ·
  batteries stop*); no active *HBC+ Strategy Helios* tab -> red border and *No active HELIOS flow in Node-RED*
  (`binary_sensor.hbc_batterijplan_missing`, `binary_sensor.hbc_helios_flow_missing`). The states *Batterijplan
  offline* and *HELIOS offline* are gone.
- **HELIOS strategy flow is part of HBC+** — the tab *HBC+ Strategy Helios* (`02 strategy-helios (HBC+).json`)
  replaces *HBC+ Strategy Helios (placeholder)*. It runs the HELIOS Optimizer plan: the sub-strategy HELIOS writes, with
  the planned power for *Charge* and *Sell* (power setpoint), and *Full stop* while HELIOS has no plan. It is in
  `hbc-plus-all-flows.json` and in the version check like every HBC+ tab; the *HELIOS* button shows the HELIOS
  Optimizer version (*Not installed* without its helpers).
- **Settings view** — *Notifications*, *EV stop trigger*, *Phase guard settings* and *Price guard settings* each start
  with a status box that says how they stand (with the fuse in W and A, the next negative price, the notify targets,
  whether the car charges), and warn about an invalid notify action, an EV sensor without a value, a phase margin of
  0 W, or price guard *On* without Grid Clock. Shorter labels; rarely changed fields folded (*Limits*, *Battery
  choice*, *Planners*, *Thresholds*); the explanations moved into info popups. The *Home Energy Control* card on the Phase guard
  view is gone: its helper no longer exists (peak shaving while the car charges = EV stop trigger strategy *Standby
  / peak shave*).
- **Consistent dashboard design** — every heading that opens an explanation has the same ⓘ icon; status boxes give
  one fact per line; grey explanation notes that a popup already covers are gone (the PID notes moved into its
  popup; *Visit the Batteries tab* became *Settings per battery ›*); rows show short names (*Number of batteries*,
  *Tariff source*, *Charge until*, *Then switch to*, *Import peak shaving*, …) without `[entity_id]`; sentence case
  (*Manual control mode*, *EV stop trigger*, *EV is charging · Full stop*, *Price marks*). New status boxes: PID
  Control (preset and values, amber above the safe range; replaces *High controller sensitivity*), the import and
  export limits on the Phase guard view, and the solar forecast sensors (found, with today's and tomorrow's kWh).
- **More status boxes and examples** — the Overview's control modes say what happens now and next: Price (*Now:
  Regular quarter · Self-consumption*, the next cheap and expensive block), Schedule (the period now and the others),
  Charge, Charge Deadline and Sell (goal, what is left, window and plan, what runs afterwards) and *Tariff data source*
  (supplier, zone, until when prices are in, feed errors). New info popup *Using Charge Deadline*; one *Battery values*
  popup replaces the six identical per-battery ones; popups for control mode, Price, cheap and expensive periods,
  Schedule, the export limit, the phase guard limits and the load forecast got a real-number example and their
  default. *No energy prices* and *No tariff source · Full stop* are one-line alerts that unfold (they were headings
  that led nowhere). *Min. price difference* is *Minimum spread* everywhere, as on the Savings view. Shorter labels
  (*Grid target*, *Battery circuit*, *Solar for batteries*, *Hold until deadline*, *Count on solar*); *(capacity
  tariff)* instead of *(CAPTAR)*.
- **Units** — prices are in `ct/kWh` and price differences in `ct` (were `cents/kWh` and `cents`) in the packages and
  on the dashboard. Home Assistant starts new long-term statistics for the price sensors whose unit changed.
- **Setup and Versions (Settings view)** — each starts with an info popup and a status box like the other sections:
  *Setup is finished* lists the six setup steps; *Versions* says *HBC+ v1.3.0 · all parts in order* (dashboard,
  flows, package files, Marketplace items, apps), or what to check, or that a new release is out. The four version
  tiles are gone; *Show details* opens the full list.
- **Strategy chart frame** — the price chart of whoever decides now (`sensor.hbc_steered_by`: HBC+, or the Batterijplan or
  HELIOS plan) has the same blue frame as the selected buttons.
- **Price charts** — the sell price line is black.
- **Six package files instead of seven** — the package files are merged by area and sit in their own folder,
  `packages/hbc_plus/`: `hbc_control.yaml` (with the Strategy arbiter, heartbeat and notifications), `hbc_prices.yaml`
  (Grid Clock feed, price guard, Batterijplan), `hbc_deadline_charge.yaml`, `hbc_battery.yaml` (phase guard, self-test,
  calibration), `hbc_savings.yaml` (with the load forecast) and `hbc_dashboard.yaml` (with the help). `hbc_config.yaml`
  stays in `packages/` and stays yours. Entity ids did not change, so settings and history stay. *HBC+ health*
  warns about an old package file that is still loaded; `tools/` follow the new folder.
- **Problem alert** — the Overview alert *HBC+ keeps logging errors* shows how long ago the latest message
  was and a *Fix* line for known problems (new attribute `hint` on `sensor.hbc_health`, also in the
  notification). About 90 s after the last message it turns blue with the time it clears, instead of staying
  red for the full 10-minute window after the cause is fixed.
- **Dashboard layout** — seven views (v1.2 had nine): Overview, Batteries, PID Control, Phase guard, Savings, Settings
  and Logging. The Overview takes over the *Prices*, *Charge & Sell* and *Timed & Dynamic* views. New package
  `hbc_dashboard.yaml`, required for the dashboard (with the help pop-ups):
  - **Control mode and mode** — you choose in two steps: *Control mode* (`input_select.hbc_control_mode`: Manual,
    Schedule = Timed, Price = Dynamic, External = Helios or Batterijplan) and, with Manual, the mode (`input_select.hbc_manual_mode`:
    Self-consumption, Solar only, Zero import, Standby, Charge, Charge deadline, Sell, Stop). Both write
    `input_select.house_battery_strategy` as your choice through the Strategy arbiter, and follow it when the strategy
    changes elsewhere; Node-RED and the strategy names are unchanged. Holds, the EV stop trigger, the price guard and a
    phase overload do not change your choice: the Overview shows them as *Override*
    (`binary_sensor.hbc_override_active`).
  - **Controller** — the master mode is the *Controller* row on the Overview: *HBC+* (Full control), *Battery*
    (Marstek control), *Manual* (Manual control). When the firmware decides, the *Controller* badge says *Battery* or *Manual*, like the button.
  - **Badges on every view** — *Health*, *Controller* (`sensor.hbc_controller_shown`: HBC+, Battery or Manual; *HBC+*
    also with *External* + HELIOS or Batterijplan), *Control mode* (*Helios* or *Batterijplan* with *External*), *Strategy* (`sensor.hbc_control_state`: what runs now, in friendly words)
    and *Time*.
  - **Home power** — a *Home power* tile next to *Battery remaining energy*, *Battery power* and *Grid power* (four
    equal tiles in two rows): new `sensor.hbc_home_power` = grid + batteries + solar. The solar power sensor (W) is
    optional and set in *Setup*, step 3 on the Settings view (`input_text.hbc_pv_power_entity_id`), which says
    whether the sensor is found, with its value, like the grid power step.
  - **Dashboard mode** — on after every restart: the Overview shows only Status & control, Now and Batteries.
    With
    it off, *Now* is hidden and the badges *Batteries*, *Prices* and *Strategies* choose the fourth
    column, one at a time (turning one on turns the other two off; checked again at Home Assistant start and after
    reloading automations, keeping the one changed last; no *Strategies* column with HELIOS);
    changing a setting yourself brings back *Strategies* (Charge, Charge Deadline and Sell, as far as the control
    mode uses them).
  - **One-line alerts** — every alert, and the Batterijplan and HELIOS lines, is one line; tap it for the details.
  - **New requirement: fold-entity-row** (Marketplace, *Dashboard*) — folds the *Details* under *Tariff data source*
    (Grid Clock zone, supplier and grid operator). Listed in *Requirements* and *Before you start*.
  - **New requirement: browser_mod** (Marketplace, *Integration*; restart and *Add integration* → *Browser Mod*) —
    tapping a grey heading opens an info popup: what the card or setting is for, ending with *More in the user
    guide*, a link to the matching section of the user guide (every popup has one).
  - **Moved** — the load forecast to the Savings view; the price guard settings to the Settings view; *Battery
    calibration* on the Batteries view, *Notifications* on the Settings view, and *Held by* on the Overview while a
    strategy hold is active.
  - **Batteries view** — the self-test result is one line (*13 of 13 checks passed · all batteries on the expected
    phase*, with the time of the last run) that lists only what needs attention; *Show details* opens every check and
    the phase table. Compact *Run full test* and *Check setup only* buttons. *Battery calibration* shows the plan and a
    bar of the days since full per battery, with its settings folded. *Charges first (battery)* and *Rotation* can be
    changed in place; *Idle and switching* explains what 0 and higher values do.
  - **Phase guard view** — per phase one status line (*L1 · charging 1450 W · active M1*) with the room left in W, an
    orange line only when HBC+ would change something, and the batteries on the phase with what they do; *Show
    details* adds why this battery, since when and the setpoint.
  - **Security** — *Battery* and *Manual* (handing the batteries to their firmware) ask for confirmation, and the
    installation steps tell you to make the dashboard *Admin only*. The GitHub stars badge is a plain link: no image
    is loaded from a third party.
- **Hardening** — `sensor.hbc_package_version` reads a fixed list of package files instead of looping over every
  sensor (that loop re-rendered it on every sensor change, P1 included, up to once a second); `tools/set-version.py`
  keeps the list in step and `tools/check-versions.py` checks it. The *Master Switch* and *PID presets* tabs have a
  catch node, so their errors reach `sensor.hbc_health` like every other tab's. Debug nodes that wrote to the
  sidebar are off by default (the status counters under the nodes still work). `sensor.hbc_time` was defined twice.
- **Strategy arbiter** — a new *Fit state (255)* node keeps the saved state within the 255 characters of
  `input_text.hbc_strategy_arbiter`: when too many holds are active it drops expired holds first, then inactive ones,
  then the lowest priority, and logs a warning (before, Home Assistant rejected the whole state). Over MQTT the
  requesters `selftest` and `calibration` and the strategy *Self-test* are refused; the MQTT automation adds a fixed
  `source: mqtt`, and the reason shown starts with *MQTT:*. The guides' Mosquitto ACL example gives a client write
  access to `hbc/arbiter/request` only.
- Dashboard, *Now*: the graph shows one row per configured battery (M1 to the value of `input_number.house_battery_count`)
  instead of six rows with empty ones.
- Strategy option *Self-test* in `input_select.house_battery_strategy` (used only by the self-test; chosen by hand it
  stops every battery). Strategy arbiter: requester `selftest` has priority 90.
- Dashboard: *Self-test* is not offered as a choice.
- Dashboard, *HBC+ is not steering the batteries*: when `sensor.p1_meter_power` is unavailable or has had no new value
  for more than 5 minutes, the message says so and points to the P1 meter and its integration (HBC+ only runs a control
  cycle on a P1 update) instead of *Check that Node-RED runs*.
- Dashboard: *Managed by Batterijplan (Live)* and *Managed by HELIOS Optimizer (Live)* are hidden while the
  heartbeat is stale: HBC+ is not steering then, so neither is Batterijplan or HELIOS.
- Dashboard: the chart under *Pricing* shows HBC+'s own marks (labelled *HBC+*), or, in Dashboard mode while *HELIOS*
  or *Batterijplan* is on under control mode *External*, that controller's plan (also shown under *External*), and *Managed by Batterijplan (Live)* / *Managed by
  HELIOS Optimizer (Live)* are not shown there (the chosen controller says it). The HBC+ chart has a legend like the
  Batterijplan and HELIOS charts: Cheap,
  Regular, Expensive (the current mark in bold), the negative-price colours when they occur, the current quarter and,
  with separate sell prices, the sell-price line. A history graph on the Overview shows control mode and strategy
  over 12 hours.
- Self-test: with the phase guard on *Enforce*, the *HBC+ phase planner* makes the battery under test the charger on its
  phase, also when the phase map puts another battery there (before, that battery could stay idle: *did not charge*).
  *Did not charge* now names the likely cause; the *Phase detection* card shows the phase guard mode.
- Price, *Determine price strategy*: step 3b for the load forecast; with the switch off the marks are identical
  to before. `sensor.hbc_energy_prices_data` has a new attribute `load_forecast`.
- **Health changes explained** — `sensor.hbc_health` arrives over MQTT, which carries no Home Assistant context, so
  the *Health* badge's activity details always said *No cause was recorded for this activity*. The new automation
  *HBC+: explain health changes in the logbook* (`hbc_control.yaml`) adds a logbook entry next to every status
  change: the counts, the last warning or error with its time, a version problem and the fix hint.
- **Controller badge opens its details** — tapping the *Controller* badge (every view) opens Home Assistant's
  details window of `sensor.hbc_controller_shown`, like the *Control mode* badge: its history and activity show who
  steered when. Before, tapping it did nothing.
- **HELIOS plan check** — one rule, `binary_sensor.hbc_helios_plan_ok` (new, `hbc_dashboard.yaml`), now decides
  whether HELIOS has a plan, for the *HBC+ Strategy Helios* flow and the dashboard alike (before, the flow looked at
  the sub-strategy and the dashboard at `input_number.helios_optimizer_energy_plan`, so they could disagree). Off,
  and so *Full stop*, also when the sub-strategy is `unavailable` or not an HBC+ sub-strategy (before: a link call to
  a strategy that does not exist), or when HELIOS wrote nothing for more than 45 minutes (before: the last plan kept
  running). The flow node *HELIOS plan ok?* replaces the switch *Has Helios Sub Strat*; it reads the plan straight
  from Home Assistant and logs a change once instead of every tick. The *HBC+ Strategy Helios* tab lost its leftover
  copy of the old Dynamic price fetch and timers, two test injects (one turned debug mode on), its debug nodes and a
  duplicate 15-minute inject (83 -> 21 nodes); its *Sub-strategy* link call waits 1 s like every strategy tab.
- **Release tooling** — `tools/check-docs.py` also compares the CHANGELOG entry, the release notes, the READMEs and
  the *for dummies* guides (EN/NL); `tools/check-versions.py` now also reads an Overview heading with a development
  suffix such as *(v1.3.0 - RC3)* (before, it skipped it silently), and with `--tag` refuses that suffix and any doc
  that still calls the release *planned*; `tools/set-version.py --released YYYY-MM-DD` fixes both on release day.
- Manual *Charge*, *Charge deadline* and *Sell* open the *Strategies* column with the running strategy framed in blue.

- **Savings view in three columns** — money (one card with today, this month and this year side by side, and
  today's energy cost with and without batteries; *Last 30 days* with the net total in its header and a € axis),
  energy (*Charged per month* with this month in the chart header, round-trip efficiency) and the load forecast (its
  chart in kW with the next 24 hours and the expensive quarters in its header; the two separate tiles are gone).
  No *N/A* in chart headers any more, one legend line per chart, and numbers with a dot for thousands and a comma for
  decimals. *Measuring round-trip efficiency* and *Forecast ready · not used* are blue (information), no longer amber
  or green. Dashboard only.
- **Phase guard settings on the Phase guard view** — moved from the Settings view, after L1 · L2 · L3. Its overload
  alerts and status are one card: *All phases within limits* with the guard mode, batteries per phase, findings,
  grid fuse, *Battery fuse* (was *Battery circuit*) and margin. The import and export cards are *Grid power import
  limit* and *Grid power export limit*; *Month peak (15 min)* is in the *Month peak* fold. With *Quarter budget* the
  status box shows *This month* (the month peak, and when a raised limit goes back) after *Last quarter*, and
  *Settings: max 25.000 W · min 2.500 W · margin 5 %*. Dashboard only.
- **Thousands separator** — W and Wh values in the green, red and blue status boxes use a dot as thousands separator
  (*22.081 W*). Dashboard only.
- **Price marks list shows the active plan** — the *Plan* column (was *Mark*) shows Batterijplan's or HELIOS's plan per
  quarter when one steers, with its colour legend, otherwise HBC+'s own marks. The table fills the column, the
  current quarter has a frame and opens in view, only the rows scroll under a fixed header, and the plan, range and
  legend lines are easier to read. Dashboard only.
- **Smaller details** — the *Settings* folds under *Battery calibration*, *Price uses measured efficiency* and *Price
  uses load forecast* show only *Settings*; *HELIOS has no plan · batteries stop* folds its explanation open in the same
  card; *HBC+ logged a problem* shows the time of the latest message (*Latest at 10:53*); the *Batteries* view starts with the
  battery cards *Marstek M1…M6*. Dashboard only.
- **Price marks list with Batterijplan** — with control mode *External* + *Batterijplan* and no plan from Batterijplan,
  the *Today & tomorrow per interval* list says *Batterijplan — no plan received* and leaves its *Plan* columns empty,
  instead of silently showing HBC+'s own marks. Dashboard only.

### Fixed
- **Empty supplier list** — the Grid Clock supplier list could stay at *Market price (no supplier)* until 00:10 or
  a zone change: after a YAML reload in Home Assistant (the selects drop back to their YAML option without a restart
  event) or when the index fetch at start failed. A new check in the Price flow (*Every 2 min* → *Supplier list
  empty?*, group *Grid Clock suppliers*) fetches the index again when the list is empty, waiting longer after each
  try that does not fill it (up to 30 minutes).
- **No made-up sell price with other tariff sources** — with any tariff source other than Grid Clock (Frank Energie,
  Nordpool, Tibber, …) the price data carried a sell price that was a copy of the buy price, which is wrong once Dutch
  net metering ends on 1 January 2027. Such sources now give no sell price: `sensor.hbc_energy_export_price_now` is
  unavailable, the chart shows no sell line, and the price guard only checks the buy price (`export_negative` needs a
  known sell price). Price still values *Sell* at the buy price, as before. The tariff-source status box says so and
  points to Grid Clock. Choosing *Sell* yourself works as before.
- **Battery power and Home power use the AC side** — *Battery power* (`sensor.house_total_battery_power`) added up
  the DC power into the cells (`sensor.marstek_mN_battery_power`), while the battery cards show the AC power
  (`sensor.marstek_mN_ac_power`). The difference is the inverter loss and standby use (about 25 W per battery), so
  the tile did not match the cards and *Home power* counted that loss as house use (too high while charging, too low
  while discharging). Battery power, the per-phase battery power (`sensor.hbc_phase_lN_battery_power`), the
  battery cards on the Batteries view, the battery rows on the Phase guard view, the Start flow (battery totals, PID
  feed-forward, phase planner and phase guard on *Enforce*), the Phase monitor and the setup self-test's phase
  detection now use the AC power, which is also what the meter, the battery circuit and the grid fuse see. A battery
  without AC power falls back to its DC power. The Oscillation Guard keeps the DC power: it only looks at the sign.
  The AC power reads positive while charging, so HBC+ takes the size from the AC power and the sign from the DC power
  (positive while charging); the new per-battery sensors `sensor.hbc_mN_battery_power` (positive = discharging) feed
  the battery cards, *Battery power* and the phase sums.
- **Control mode kept flipping between External and Price** — the automation that keeps the Control mode buttons in
  step with the strategy read the Strategy arbiter's saved state, which can be one change behind. After a quick
  change (for example External → HELIOS right after Batterijplan off and on) a stale copy set Price, the next copy
  set External again, and so on every second. It now ignores a saved state that does not match the running strategy
  (unless a hold is active) and also follows the strategy itself. In `hbc_dashboard.yaml`: copy it again and reload
  the automations; turn *HBC+ control mode: follow the chosen strategy* back on if you had switched it off.
- **Self-consumption: "Invalid value for input_number.house_battery_control_error_signal"** — the PID step could write
  an error signal outside the helper's range (target minus grid power can pass ±15000 W), or a non-number when grid
  power or the target was briefly unknown. The error-signal helper now runs ±40000 W, the PID step clamps the error
  signal and P/I/D terms to their helper ranges, and a tick with an unknown grid power or target is skipped (the
  batteries keep their last setpoint). Node-RED and `hbc_control.yaml`.
- **Price charts empty with ApexCharts Card 2.3 and newer** — the card now reads generated data only as
  `[time, value]`. The three price charts return that, and the bar colours come from `apex_config.fill.colors`.
  ApexCharts Card **2.3 or newer is now required**; on 2.2.x the price charts stay empty. Dashboard only.
- **Price colours not the same everywhere** — *Expensive* was orange in the legend and the *Pricing* chart and the
  prices in the *Today & tomorrow per interval* list were coloured orange/green by text colour only. *Expensive* is now
  red everywhere, and the list colours each price like the HBC+ price graph: green cheap, grey regular, red expensive,
  purple when feed-in or import costs money. Dashboard only.
- **Price marks list showed yesterday as Today** — until tomorrow's prices are published, the Grid Clock
  feed still starts at yesterday 00:00, and the *Today & tomorrow per interval* list read the price list by
  position: *Today* showed yesterday and *Tomorrow* showed today (also the current-quarter highlight, Range and
  Spread). The Grid Clock feed parse now starts the price list at today's midnight. In the Price flow.
- **Heartbeat fallback could not hand the batteries back** — the automations that give the batteries back to the
  Marstek firmware (heartbeat fallback, also per phase) built the entity names with `\1`, which a Home Assistant
  template turns into a control character (`select.\x01_forcible_charge_discharge`), so the call failed. The names
  are now built without it. In `hbc_control.yaml` and `hbc_battery.yaml`.
- **Battery calibration state** — the calibration automations failed with *'Wrapper object' has no attribute
  'startswith'* once a calibration had a state: Home Assistant had already turned the saved state into a
  dictionary. Both forms are handled now (`hbc_battery.yaml`).
- **Smaller log errors at start** — the release check no longer logs *value_json is undefined* while GitHub answers
  without JSON; `sensor.hbc_round_trip_efficiency` is *unknown* instead of the text "unknown" until it has 7 days
  of data; *HBC CAPTAR: default per region* no longer stops when the notification script is not ready yet.
- **Phase guard view showed a handover that never came** — the Phase monitor picked its own battery after a phase
  had been idle (the fullest one), while the control loop rightly kept the battery it had (SoC gap under *SoC delta*).
  The monitor now shows the loop's choice (*HBC+ phase planner* shares it in `hbc_phase_plan`), with the matching
  reason (*kept: SoC gap 2 % < 5 %*). Display only; nothing changes in what the batteries do.
- Price with Batterijplan: when Batterijplan set the expensive mode to *Sell* for a feed-in quarter, Price valued
  the expensive side at the sell price and found no pair any more, so all marks disappeared (and with them the price
  classes Batterijplan steers by). While Batterijplan steers, the expensive side is now always valued at the buy price,
  as Batterijplan does itself, and the load forecast step is skipped. Without Batterijplan nothing changes.
- Dashboard: the history graph under *Now* asked for 3 minutes of history and failed (*Invalid start_time*) when the
  browser clock ran more than 3 minutes ahead; it now shows 6 minutes. The *Batteries view* notes linked to a page
  that does not exist, and three headings used an icon that only exists with Batterijplan installed.
- **Package failed to load: duplicate key 'exclude'** — four packages (calibration, load forecast, phase guard and
  savings) each had their own `recorder: exclude:` next to `hbc_control.yaml`.
  Home Assistant allows that key in one package only, so it refused `hbc_control.yaml` (*Setup of package
  'hbc_control' failed: integration 'recorder' has duplicate key 'exclude'*). All HBC+ recorder exclusions are now in
  `hbc_control.yaml`, together with `sensor.hbc_marketplace` and `sensor.hbc_apps`.
- Price: a tariff source named *Grid Clock feed*, *Grid Clock BE* or any other name that starts with *Grid Clock*
  gave no prices; it now reads the Grid Clock feed.
- Lost connection to Home Assistant: every node that calls HA failed with `NoConnectionError` and was logged as an
  *Unhandled exception* error, usually first from *HBC+ Strategy Timed >> Render settings* (its 30-s settings refresh),
  so the alert pointed at Timed. It is now ONE warning per outage, *No connection to Home Assistant since HH:MM*,
  repeated every 5 minutes while it lasts, with a *Fix* hint; *Once per (re)connect* (Start tab) clears it when HA
  runs again. Timed skips its settings refresh while there is no connection (new node *HA connected?*) and keeps
  using the last settings.
- Short drops of the connection to Home Assistant (HA busy for a moment, a websocket reconnect) no longer give a
  warning: *HBC+ health* warns only when the connection has been down for 3 minutes, then every 5 minutes, and names
  the node that saw it first. Charge deadline (*Render settings*, every 30 s) and the PID settings (*Read PID
  settings*, every 60 s) now also skip their refresh while there is no connection (new nodes *HA connected?*).
- Dashboard, PID Control: the *PID analysis* graph could show *Unable to load history: Invalid start_time*. It asked
  for only 90 s of history (`hours_to_show: 0.025`), and Home Assistant refuses a start time later than its own clock,
  so a browser clock more than 90 s ahead of the HA server broke the graph. It now shows 6 minutes
  (`hours_to_show: 0.1`).
- **Control mode did not switch the strategy** — choosing a control mode (for example *Manual – Stop*) wrote the
  strategy only when it differed from the saved base, which can be behind (for example after Node-RED was not
  running); the strategy then stayed on *Self-consumption*. It now also writes when the running strategy differs.

### Documentation
- New: `docs/installation.en.md` and `docs/installatie.nl.md`, a separate installation guide (after feedback from a v1.3 tester): requirements merged into one checklist with how to install each part (MQTT and Node-RED included), shorter steps, and the arbiter, notifications and security sections moved to the user guide.
- Every info popup on the English dashboard ends with a link to the matching section of the user guide.
- New: `docs/hbc-plus-for-dummies.en.md` and `docs/hbc-plus-voor-dummies.nl.md`, *HBC+ for dummies* / *HBC+ voor dummies*: what HBC+ does, what you need, installing in six steps, coming from HBC, daily use (controller, control modes, badges, box colours, views), troubleshooting, updating and a word list, in plain words. Linked from both READMEs and the English user guide.
- Installation in the user guide (English) is split into routes: *New installation* (with the steps at a glance),
  *Migrating from HBC* (with your files before and after) and *Updating HBC+*, and a new section *Where the files
  go* shows the Home Assistant folder layout (`packages/hbc_config.yaml`, `packages/hbc_plus/`, `www/hbc-plus/`).
  Step 2 now starts with the `packages:` line in `configuration.yaml`. The README's quick start shows the same layout.
- README, user guide (English and Dutch) and `node-red/README.md` describe v1.3: the new dashboard layout, parts and alerts, the
  update and version-check entities in the configuration reference, troubleshooting for the update notice and test
  notifications, optional requirements (solar forecast, Workday). New release notes `docs/release-notes/v1.3.md`, also in Dutch
  (`v1.3.nl.md`), a Dutch README (`README.nl.md`, also in the release zip) and this changelog in Dutch
  (`CHANGELOG.nl.md`).

### Updating from 1.2
Delete every HBC+ package file of 1.2 from your HA `packages/` folder except your own `hbc_config.yaml`, and copy the
folder `packages/hbc_plus/` (six files) in its place; delete the old
HBC+ tabs and import `node-red/hbc-plus-all-flows.json`, install **fold-entity-row** and **browser_mod** from Marketplace and paste the
dashboard again (new layout; *Dashboard mode* is
on after a restart, switch it off to see every setting). Had you set your own notify
action? Put it in *Notify targets* and press *Send a test notification*. Full steps: *Updating from v1.2* in the user
guide. Then run the self-test once (*Batteries* → *Battery phase test*).

## [1.2.2] – 24 November 2026

The phase guard on *Monitor* no longer stops the batteries; only *Enforce* does. The Node-RED flows are unchanged
(still v1.2.1): no need to import them again.

### Changed
- Phase guard on *Monitor*: a phase that stayed overloaded with the batteries part of the cause no longer switches
  to *Full stop*. On *Monitor* the automation *HBC+: Full stop when a phase stays overloaded by the batteries* now only
  writes to the logbook and notifies what it would have done (*HBC+: phase overload (Monitor)*); *Full stop* only
  happens on *Enforce*. The note on the Phase guard view says so too.
  Copy `packages/hbc_phase_guard.yaml` again and paste the dashboard again.

## [1.2.1] – 21 November 2026

Fixes for a fresh install, a separate *Pricing List* switch on the Prices view, and clearer installation steps.

### Changed
- Prices view: the *Insights mode* badge is now **Pricing List** (`input_boolean.house_battery_control_show_price_list`,
  new). It only shows or hides the price list (*Price marks visualisation*) and no longer switches Insight mode
  (Logging *Live*) on. Copy `packages/hbc_control.yaml` again and paste the dashboard again.

### Fixed
- Fresh install: Self-consumption logged *Controller disabled — all PID gains are 0* on every tick. The script
  *HBC+ phase guard: apply defaults* now also selects the PID preset *Safe* and sets its gains (Kp 0.3, Ki 0.3,
  Kd 0.1).
- Fresh install: the dashboard kept showing *Step 3 — Setup Node-RED* after the flows were deployed. Node-RED turned
  on `input_boolean.house_battery_control_has_node_red` only once, 2 s after deploy, often before it was connected to
  Home Assistant. It now also does this each time it (re)connects (tab *HBC+ Home Battery Start*).
- Prices view: the price list and the *Using the dynamic strategy* link stayed hidden when the Marketplace reported
  `update.cheapest_energy_hours_update` as unknown or unavailable, as it often does on a fresh install.

### Documentation
- Installation: new section *Before you start — install from Marketplace* (Cheapest Energy Hours, card-mod,
  apexcharts-card); card-mod is now listed as required.
- Requirements as a bullet list, in the user guide and in a new *Requirements* section of the README.
- The dashboard URL must be `home-battery-control-plus`, or the buttons that open other views lead nowhere.

### Updating from 1.2.0
Copy `packages/hbc_control.yaml` and `packages/hbc_phase_guard.yaml` again, check the configuration and restart HA.
Delete the old HBC+ tabs in Node-RED, import `node-red/hbc-plus-all-flows.json` and deploy. Paste
`dashboards/hbc_plus.yaml` again. If Self-consumption logs *Controller disabled*, choose the PID preset *Safe* on the
PID Control view.

## [1.2.0] – 20 November 2026

Ready for the end of Dutch net metering on 1 January 2027: from then on an exported kWh earns less than an
imported kWh costs. With default settings v1.2 behaves exactly like v1.1.

### Added
- **Grid Clock feed** (F6) — the *Tariff data source* *Grid Clock* now has all-in buy and sell prices per quarter for
  your own supplier, from the public files on `cdn.gridclock.eu`. No account, token or registration; only the zone and the
  supplier's short name are in the request. Supplier and (Belgium) grid operator are chosen on the Prices view
  and kept across restarts. New package `hbc_gridclock.yaml`, status in `sensor.hbc_grid_clock_feed`.
- **Buy and sell prices** (F7) — every quarter carries a sell price next to the buy price. Dynamic values *Sell* at
  the sell price; new `sensor.hbc_energy_export_price_now`, *Sell now* tile and a sell line in the price chart.
- **Price guard** (F8) — while prices are negative, stops exporting and charges instead (Off / Monitor / On, Off by
  default), with signals for a PV limiter (`binary_sensor.hbc_pv_curtail_advised`). New package
  `hbc_price_guard.yaml`. *On* only with the tariff source *Grid Clock*; never overrides *Full stop* or the EV stop trigger.
- **Logo** — the HBC+ logo in the dashboard header and the README. New folder `www/hbc-plus/`: copy it into your HA
  `www/` folder. All logo files (SVG and PNG) are in `assets/logo/`.

### Changed
- Dynamic: *Price split* gives every source a sell list (sell = buy without the feed); marks carry `sell` and `neg`.
- Start, Timed, Charge and Sell apply the price guard; Charge has a new *Price goal*.
- All flow tabs are named *v1.2*; the *How this flow works* texts describe the v1.2 changes.
- Dashboard: new tab layout in the order you use it: Overview, Prices, Charge & Sell, Timed & Dynamic, Phase guard,
  PID Control, Batteries, Settings and Logging; the view addresses stay the same. Buy/sell tiles, sell line, price
  guard section and a price-guard alert on the Overview.
- Tariff data source *Grid Clock* reads the Grid Clock feed instead of the Grid Clock integration; the integration and
  its automation in `hbc_config.yaml` are no longer needed.
- Charge Deadline: *Deadline required power* and *HBC battery fleet SoC* show *unknown* without a log error when they
  have no value (before: *Received invalid sensor state: unknown … expected a number*).
- `hbc_config.yaml`: clean P1 alias templates to uncomment (option A: other sensor names, option B: import and export per
  phase, e.g. DSMR in kW); the update steps keep your own copy. Setup step 2 (Settings view) explains both.

### Updating from 1.1
Copy all packages except your own `hbc_config.yaml` (new: `hbc_gridclock.yaml`, `hbc_price_guard.yaml`) and the new folder `www/hbc-plus/` into your HA `www/`
folder, delete the old HBC+ tabs and import
`node-red/hbc-plus-all-flows.json`, paste the dashboard again (new tab layout). Used *Grid Clock* as source? It stays selected and
now reads the feed: choose your supplier. Full steps: *Updating from v1.1* in the user guide.

## [1.1.0] – 16 November 2026

Safer when something goes wrong.

- **Robustness (R5–R12):** heartbeat only after a good control cycle and no longer undone by the Master Switch; held
  values and checked setpoints (no NaN to the batteries); warnings and errors always logged and published to
  `sensor.hbc_health` with an alert; fail-safe phase guard on *Enforce*; Home Assistant switches to *Full stop* when
  the batteries keep a phase overloaded; a battery that ignores commands is reported.
- **Security (S1–S3):** heartbeat judged by when HA received it; a notification when a phase guard safety setting
  changes; test buttons removed from the live flows.
- **Performance (P5–P8):** busy phase sensors out of the database, quieter output failsafe, lighter control loop,
  Dynamic recalculates once 3 s after the last setting change.
- **Dashboard:** fixed view paths and links (`/home-battery-control-plus/<view>`).
- **Flows:** tab names end in v1.1; `node-red-node-smooth` no longer needed.

## [1.0.0]

First standalone release of HBC+, built on HBC by CodeBob: the phase guard for two batteries per phase, the Strategy
arbiter, Battery Oscillation Guard, Charge Deadline, the HA heartbeat fallback and the changes B1–B8, R1–R4, P1–P4,
F1–F5 and E1–E4 (see *Improvements in HBC+* in the user guide).
