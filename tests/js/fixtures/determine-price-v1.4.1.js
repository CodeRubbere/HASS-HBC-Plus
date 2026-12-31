// logger, usage: log(this, "");
const log = (global.get('logger') || (() => {}));

// 1.  Input
const minDeltaCents = parseInt(RED.util.getMessageProperty(msg, "dynamic.min_delta_cents")) || 0;
// Per-day caps on the number of LOW / HIGH marks, expressed in hours.
// 0 (or missing/invalid/negative) means no limit.
const cheapestHrs = parseFloat(RED.util.getMessageProperty(msg, "dynamic.cheapest_hrs")) || 0;
const expensiveHrs = parseFloat(RED.util.getMessageProperty(msg, "dynamic.expensive_hrs")) || 0;
const dataAll = RED.util.getMessageProperty(msg, "dynamic.data_all");
// HBC+ v1.3: optional - pair on what a kWh bought really earns after the battery's round-trip
// losses: eta x high - low >= minimum spread, with the efficiency measured by HA
// (sensor.hbc_round_trip_efficiency, hbc_savings.yaml). Only when the switch
// input_boolean.house_battery_dynamic_use_efficiency is on AND the efficiency is known (50-100 %);
// otherwise eta stays null and the pairing below is exactly that of v1.2.
const eta = (() => {
    const haAll = global.get('homeassistant');
    const srv = (haAll && typeof haAll === 'object')
        ? Object.values(haAll).find(s => s && s.states && typeof s.states === 'object') : undefined;
    const st = (id) => { const e = srv && srv.states[id]; return e ? String(e.state) : ''; };
    if (st('input_boolean.house_battery_dynamic_use_efficiency') !== 'on') return null;
    const v = parseFloat(st('sensor.hbc_round_trip_efficiency'));
    return (Number.isFinite(v) && v >= 50 && v <= 100) ? v / 100 : null;
})();
// What one kWh bought at 'low' earns when discharged at 'high'.
const pairValue = (high, low) => (eta === null ? high - low : eta * high - low);

const STRATEGY = {
    HIGH: RED.util.getMessageProperty(msg, "dynamic.strategy_expensive") || "Self-consumption",
    LOW: RED.util.getMessageProperty(msg, "dynamic.strategy_cheapest") || "Charge",
    NEUTRAL: RED.util.getMessageProperty(msg, "dynamic.strategy_default") || "Charge PV",
};

if (!dataAll || !Array.isArray(dataAll.list) || dataAll.list.length === 0) {
    // No prices (HBC+ v1.0): publish the empty set with status 'no_data', so the Price
    // intervals chart shows 'No Data Available' and HA raises binary_sensor.hbc_price_data_missing.
    // Without prices there is no basis for 'cheap' or 'expensive', so Dynamic falls back to the
    // baseline strategy instead of staying on the last one (which could be grid charging).
    log(this, `Price list missing or empty - falling back to the baseline strategy **${STRATEGY.NEUTRAL}**`, "warn");
    node.status({ fill: "red", shape: "ring", text: `No price data -> ${STRATEGY.NEUTRAL}` });
    RED.util.setMessageProperty(msg, "dynamic.data_all", { list: [], list_marked: [], average: 0, mark_now: 'No data', start: 'Unknown', datapoints_per_hour: 0, net_spread_avg: 0, gross_spread_avg: 0, status: 'no_data' }, true);
    RED.util.setMessageProperty(msg, "dynamic.strategy", STRATEGY.NEUTRAL);
    flow.set("dynamic_strategy", STRATEGY.NEUTRAL);
    return msg;
}
const priceStatus = msg.dynamic.stale ? 'stale' : 'ok';

// 2.  Build interval timestamps
// Each datapoint covers (hours / datapoints) hours.
const prices = dataAll.list; // cents/kWh — already converted by "Convert price" node
const n = prices.length;
// HBC+ v1.2: the sell price per interval. The HIGH side of a pair is valued at the sell price only
// when the expensive strategy is Sell; otherwise at the buy price it avoids.
// HBC+ v1.3 (2026-12-21): only the Grid Clock feed has sell prices. Every other source gets null
// (unknown) from Price split instead of a copy of the buy price. sellsRaw keeps null for the marks (no export price, no export_negative); sells
// values an unknown sell price at the buy price, exactly how v1.1 valued Sell.
const sellsRaw = (Array.isArray(dataAll.sell) && dataAll.sell.length === n)
    ? dataAll.sell.map(v => (v === null || v === undefined || !Number.isFinite(Number(v))) ? null : Number(v))
    : prices.map(() => null);
const sells = sellsRaw.map((v, i) => v === null ? prices[i] : v);
// HBC+ v1.3: the bare market price per interval (Grid Clock 'spot'), null for other sources. Display and
// other flows (e.g. HELIOS) only: Dynamic does not use it for its marks.
const markets = (Array.isArray(dataAll.market) && dataAll.market.length === n) ? dataAll.market : null;
// HBC+ v1.3 (2026-11-29): while Batterijplan steers (switch.batterijplan_live on, or control mode External +
// Batterijplan), it writes the expensive mode every quarter ('Sell' for a feed-in quarter). The marks must not
// follow that: Batterijplan steers by them. So the HIGH side is then always valued at the buy price (as
// Batterijplan does itself), and the load forecast (3b) is skipped: Batterijplan plans the charging.
const bpSteers = (() => {
    try {
        const haAll = global.get('homeassistant');
        const srv = (haAll && typeof haAll === 'object')
            ? Object.values(haAll).find(s => s && s.states && typeof s.states === 'object') : undefined;
        const st = (id) => (srv && srv.states[id]) ? String(srv.states[id].state) : '';
        return st('switch.batterijplan_live') === 'on'
            || (st('input_select.hbc_control_mode') === 'External' && st('input_select.hbc_external_controller') === 'Batterijplan');
    } catch (e) { return false; }
})();
const highVals = (STRATEGY.HIGH === 'Sell' && !bpSteers) ? sells : prices;
const sellSplit = highVals !== prices && sells.some((v, i) => v !== prices[i]);
const startTime = new Date(dataAll.start);
const intervalMs = (dataAll.hours / dataAll.datapoints) * 3_600_000;

// 3.  Mark intervals: pair extremes inward — independently per calendar day
//
// Pairing runs separately within each local calendar day, so today's marks
// don't shift when tomorrow's prices arrive. Pair detection is one-to-one
// (each candidate HIGH is matched against one candidate LOW), but the
// per-day cheapest_hrs / expensive_hrs caps may suppress one side of a
// detected pair — so the final marks can be asymmetric (e.g. 2 LOW + 1 HIGH
// in a day if expensive_hrs caps HIGH at 1). The minDelta threshold
// accounts for round-trip efficiency and other losses, so a pair is only
// considered viable when its spread covers the loss. HBC+ v1.3: with the
// efficiency switch on, the losses are taken out first (eta x high - low)
// and minDelta is the profit wanted per kWh on top of that. Both sides stay
// monotonic while walking inward, so the stop rule below still holds.
//
// Method (Extreme-Pair Matching, O(n log n)):
//   1. Sort intervals by price, keep original time-index for re-mapping.
//   2. Two pointers walk inward from the extremes — `lo` from the cheapest
//      unmatched, `hi` from the most-expensive unmatched.
//   3. If the spread between them clears minDelta: mark them, advance both.
//   4. If it does not clear minDelta: the cheapest unmatched LOW paired
//      with the most-expensive unmatched HIGH yields the largest spread
//      still achievable. If even that fails, no remaining pair can satisfy
//      the threshold, so we stop.
//
// This algorithm prefers to mark the truly extreme
// hours (highest-priced as HIGH, lowest-priced as LOW). On well-behaved
// daily curves this produces the same number of pairs as 
// other algorithm variants; but in tight cases it can produce one or two fewer
// pairs. Why choose this version? It marks the price peaks/troughs the user
// would intuitively expect, which is good for user confidence and acceptance of the strategy. It is also efficient and straightforward to implement, without needing complex data structures or backtracking. 
// The main goal is to identify a set of HIGH and LOW intervals that are economically justified by their price spread, while keeping the logic transparent and explainable to the user.

// Note:
// It is up to the user to set minDelta appropriately for their system's efficiency and other costs, to ensure that marked cycles are truly beneficial.
// Also the user can pick strategies that reflect their preferences for what to do during LOW and HIGH intervals, e.g. prioritising self-consumption during HIGH intervals, or selling back to the grid if allowed and profitable.
// This makes optimisation flexible and user-configurable, while still being based on a clear economic rationale.
// However, the algorithm does not attempt to find the optimal global pairing (which would be more complex), but rather a good local pairing that is computationally efficient and easy to understand.

/**
 * @typedef {{ start: Date, end: Date, price: number, mark: 'high'|'low'|null, is_now: boolean }} Interval
 * @type {Interval[]}
 */
const intervals = new Array(n);
for (let i = 0; i < n; i++) {
    const iStart = new Date(startTime.getTime() + i * intervalMs);
    const iEnd = new Date(iStart.getTime() + intervalMs);
    // neg (HBC+ v1.2): 'import' = paid to take power, 'export' = feeding in costs money.
    const neg = prices[i] < 0 ? 'import' : (sellsRaw[i] !== null && sellsRaw[i] < 0 ? 'export' : null);
    intervals[i] = { start: iStart, end: iEnd, price: prices[i], sell: sellsRaw[i], market: markets ? (markets[i] ?? null) : null, neg, mark: null, is_now: false };
}

// Group interval indices by local calendar day (key = Y-M-D in local TZ).
const dayBuckets = new Map();
for (let i = 0; i < n; i++) {
    const d = intervals[i].start;
    const key = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
    let bucket = dayBuckets.get(key);
    if (!bucket) { bucket = []; dayBuckets.set(key, bucket); }
    bucket.push(i);
}

// Convert per-day hour caps to per-day interval counts.
// intervalsPerHour = datapoints / hours (e.g. 4 for 15-min intervals).
// 0 hrs => Infinity (no cap). Negatives are treated as 0 (no cap).
const intervalsPerHour = dataAll.datapoints / dataAll.hours;
const maxLowPerDay = cheapestHrs > 0 ? Math.round(cheapestHrs * intervalsPerHour) : Infinity;
const maxHighPerDay = expensiveHrs > 0 ? Math.round(expensiveHrs * intervalsPerHour) : Infinity;

// Per dag de markeringen zetten.
let fullPairCount = 0;   // pairs where BOTH sides were marked (a complete cycle)
let lowMarkCount = 0;    // total LOW marks across all days
let highMarkCount = 0;   // total HIGH marks across all days
for (const dayIndices of dayBuckets.values()) {
    if (sellSplit) {
        // HBC+ v1.2, Sell with a separate sell price: lows ranked by buy price, highs by sell
        // price, each interval used once. Same extreme-pair idea and the same per-day caps;
        // stops when the best remaining pair no longer clears the minimum spread.
        const lows = [...dayIndices].sort((a, b) => prices[a] - prices[b]);
        const highs = [...dayIndices].sort((a, b) => highVals[b] - highVals[a]);
        const used = new Set();
        let li = 0, hj = 0, lowMarkedToday = 0, highMarkedToday = 0;
        while (true) {
            while (li < lows.length && used.has(lows[li])) li++;
            while (hj < highs.length && used.has(highs[hj])) hj++;
            if (li >= lows.length || hj >= highs.length) break;
            const loIdx = lows[li];
            const hiIdx = highs[hj];
            if (loIdx === hiIdx) { hj++; continue; }   // one interval cannot be both
            if (pairValue(highVals[hiIdx], prices[loIdx]) < minDeltaCents) break;
            const markLow = lowMarkedToday < maxLowPerDay;
            const markHigh = highMarkedToday < maxHighPerDay;
            if (!markLow && !markHigh) break;
            if (markLow) { intervals[loIdx].mark = 'low'; lowMarkedToday++; lowMarkCount++; }
            if (markHigh) { intervals[hiIdx].mark = 'high'; highMarkedToday++; highMarkCount++; }
            if (markLow && markHigh) fullPairCount++;
            used.add(loIdx); used.add(hiIdx);
            li++; hj++;
        }
        continue;
    }
    // This day's indices sorted ascending by price (stable on ties).
    const sortedIdx = [...dayIndices].sort((a, b) => prices[a] - prices[b]);
    let lo = 0;
    let hi = sortedIdx.length - 1;
    let lowMarkedToday = 0;
    let highMarkedToday = 0;
    while (lo < hi) {
        const loIdx = sortedIdx[lo];
        const hiIdx = sortedIdx[hi];
        if (pairValue(prices[hiIdx], prices[loIdx]) >= minDeltaCents) {
            const markLow = lowMarkedToday < maxLowPerDay;
            const markHigh = highMarkedToday < maxHighPerDay;
            // Both caps reached on this day — no more useful work here.
            if (!markLow && !markHigh) break;
            if (markLow) {
                intervals[loIdx].mark = 'low';
                lowMarkedToday++;
                lowMarkCount++;
            }
            if (markHigh) {
                intervals[hiIdx].mark = 'high';
                highMarkedToday++;
                highMarkCount++;
            }
            if (markLow && markHigh) fullPairCount++;
            lo++; hi--;
        } else {
            // sortedIdx[lo] is the cheapest unmatched within this day,
            // sortedIdx[hi] the most-expensive. Their spread is the largest
            // still possible today — if it falls below minDelta, no further
            // pair on this day can satisfy the threshold.
            break;
        }
    }
}

// 3b. HBC+ v1.3 (F9): optional - charge only what the expensive quarters need.
// With input_boolean.house_battery_dynamic_use_load_forecast on, a learned load profile
// (sensor.hbc_load_profile, hbc_savings.yaml: at least 7 working days and 4 weekend days),
// the cheap strategy Charge and an expensive strategy other than Sell, Dynamic keeps only as many
// of the coming LOW marks as it takes to charge the expected house demand of the coming HIGH marks
// (plus the margin, minus the energy already stored), each from the cheapest LOW marks before it.
// The other LOW marks go back to the normal strategy. Charge power: Max. charge power
// (input_number.house_battery_total_max_charge_power). Switch off, or any condition not met: lf stays
// null or skipped and every mark is exactly as above (v1.3).
const lf = (() => {
    const haAll = global.get('homeassistant');
    const srv = (haAll && typeof haAll === 'object')
        ? Object.values(haAll).find(s => s && s.states && typeof s.states === 'object') : undefined;
    const ent = (id) => (srv && srv.states[id]) || null;
    const st = (id) => { const e = ent(id); return e ? String(e.state) : ''; };
    const num = (id, def) => { const v = parseFloat(st(id)); return Number.isFinite(v) ? v : def; };
    if (st('input_boolean.house_battery_dynamic_use_load_forecast') !== 'on') return null;
    if (bpSteers) return { skip: 'Batterijplan steers and plans the charging' };
    if (STRATEGY.LOW !== 'Charge') return { skip: `cheap strategy is ${STRATEGY.LOW}, not Charge` };
    if (STRATEGY.HIGH === 'Sell') return { skip: 'expensive strategy is Sell' };
    const prof = ent('sensor.hbc_load_profile');
    const a = (prof && prof.attributes) || {};
    if (!Array.isArray(a.wd) || a.wd.length !== 96 || !Array.isArray(a.we) || a.we.length !== 96) return { skip: 'no load profile' };
    if ((Number(a.n_wd) || 0) < 7 * 96 || (Number(a.n_we) || 0) < 4 * 96) return { skip: 'load profile still learning' };
    const pmax = num('input_number.house_battery_total_max_charge_power', 0);
    if (pmax <= 0) return { skip: 'Max. charge power unknown' };
    return {
        wd: a.wd, we: a.we, pmax,
        margin: Math.min(50, Math.max(0, num('input_number.house_battery_load_forecast_margin', 15))) / 100,
        stored: Math.max(0, num('input_number.house_battery_total_available_energy', 0)),
        holidayToday: st('binary_sensor.workday_sensor') === 'off',
    };
})();
let lfCapped = 0;
const lfDays = [];
if (lf && !lf.skip) {
    const nowMs = Date.now();
    const today = new Date();
    const sameDay = (d) => d.getFullYear() === today.getFullYear() && d.getMonth() === today.getMonth() && d.getDate() === today.getDate();
    const watt = (d) => {
        const q = d.getHours() * 4 + Math.floor(d.getMinutes() / 15);
        const weekend = d.getDay() === 0 || d.getDay() === 6 || (sameDay(d) && lf.holidayToday);
        const v1 = (weekend ? lf.we : lf.wd)[q], v2 = (weekend ? lf.wd : lf.we)[q];
        return Number.isFinite(v1) ? v1 : (Number.isFinite(v2) ? v2 : 0);
    };
    // expected demand (kWh) of the part of an interval that is still to come, quarter by quarter
    const demand = (iv) => {
        let e = 0;
        for (let t = Math.max(iv.start.getTime(), nowMs); t < iv.end.getTime(); t += 900000) {
            const step = Math.min(900000, iv.end.getTime() - t);
            e += watt(new Date(t)) * step / 3_600_000_000;
        }
        return e;
    };
    const perLow = lf.pmax * (intervalMs / 3_600_000) / 1000;   // kWh one LOW interval can charge
    // Walk the coming intervals in time order with an energy pool (what is stored now). At each HIGH
    // interval the pool must cover its expected demand (+ margin); when it falls short, the cheapest
    // LOW interval BEFORE it that is not used yet is kept and adds one interval of charging.
    // LOW marks that no HIGH needs go back to the normal strategy.
    const coming = intervals.map((iv, i) => i).filter(i => intervals[i].end.getTime() > nowMs);
    const lowsComing = coming.filter(i => intervals[i].mark === 'low');
    const cand = [];
    const kept = new Set();
    let pool = lf.stored, needTotal = 0;
    for (const i of coming) {
        const iv = intervals[i];
        if (iv.mark === 'low') { cand.push(i); continue; }
        if (iv.mark !== 'high') continue;
        const e = demand(iv) * (1 + lf.margin);
        needTotal += e;
        while (pool < e && cand.length) {
            cand.sort((x, y) => prices[x] - prices[y] || x - y);
            kept.add(cand.shift());
            pool += perLow;
        }
        pool = Math.max(0, pool - e);
    }
    for (const i of lowsComing) if (!kept.has(i)) { intervals[i].mark = null; lfCapped++; }
    lowMarkCount -= lfCapped;
    lfDays.push({ need_kwh: Math.round(needTotal * 100) / 100, stored_kwh: Math.round(lf.stored * 100) / 100,
                  per_low_kwh: Math.round(perLow * 100) / 100, low_kept: kept.size, low_dropped: lfCapped });
}
RED.util.setMessageProperty(msg, "dynamic.data_all.load_forecast",
    lf === null ? { used: false } : (lf.skip ? { used: false, reason: lf.skip } : Object.assign({ used: true }, lfDays[0] || {})), true);

if (lfCapped > 0) fullPairCount = Math.min(fullPairCount, intervals.filter(iv => iv.mark === 'low').length);
const lfNote = lf === null ? '' : (lf.skip ? ' | load forecast: off' : ` | load: −${lfCapped} cheap`);

// 3c. HBC+ v1.4: optional - add regular quarters between cheap ones when the cheap quarters cannot fill the batteries.
// With input_boolean.house_battery_dynamic_add_regular on and the cheap strategy Charge. Works on each run of
// coming intervals up to the next HIGH mark:
//   1. Walk through it with an energy pool (what is stored now, minus the expected house demand while a strategy
//      discharges, plus what each LOW mark can charge). A LOW mark charges Max. charge power (phase guard included),
//      or less when import peak shaving is on: import limit (Quarter budget: its target) minus the house demand.
//   2. Goal of Charge reached with the LOW marks alone: nothing is added.
//   3. Otherwise the cheapest regular intervals are added, one by one, until the goal is within reach.
// An interval qualifies on its price: at most 1 ct/kWh above the dearer of the two LOW marks around it, with no HIGH
// mark between those two. The length of the gap does not matter.
// LOW marks are never removed. Added intervals get mark 'low' and joined: true, so everything that reads the marks
// follows. Recalculated on every run with the real battery level; an interval that has started stays added.
const JOIN = { extraCt: 1, minKwh: 0.05 };
const joined = (() => {
    const haAll = global.get('homeassistant');
    const srv = (haAll && typeof haAll === 'object')
        ? Object.values(haAll).find(s => s && s.states && typeof s.states === 'object') : undefined;
    const ent = (id) => (srv && srv.states[id]) || null;
    const st = (id) => { const e = ent(id); return e ? String(e.state) : ''; };
    const num = (id, def) => { const v = parseFloat(st(id)); return Number.isFinite(v) ? v : def; };
    if (st('input_boolean.house_battery_dynamic_add_regular') !== 'on') return { used: false };
    if (bpSteers) return { used: false, reason: 'Batterijplan steers and plans the charging' };
    if (STRATEGY.LOW !== 'Charge') return { used: false, reason: `cheap strategy is ${STRATEGY.LOW}, not Charge` };
    if (intervalMs >= 3_600_000) return { used: false, reason: 'prices are per hour, not per quarter' };
    if (lfCapped > 0) return { used: false, reason: 'the load forecast needs fewer cheap quarters, not more' };
    const pmax = num('input_number.house_battery_total_max_charge_power', 0);
    if (pmax <= 0) return { used: false, reason: 'Max. charge power unknown' };
    const eMax = num('input_number.house_battery_total_max_available_energy', 0);
    const eNow = num('input_number.house_battery_total_available_energy', NaN);
    if (eMax <= 0 || !Number.isFinite(eNow)) return { used: false, reason: 'battery energy unknown' };

    // goal of Charge in kWh (same rules as the Charge flow)
    let goal = eMax;
    const goalMode = st('input_select.house_battery_strategy_charge_goal');
    if (goalMode === 'state of charge') {
        const v = num('input_number.house_battery_strategy_charge_target_soc', 100);
        goal = eMax * (v > 0 ? v : 100) / 100;
    } else if (goalMode === 'energy reserve') {
        const v = num('input_number.house_battery_strategy_charge_target_energy', 0);
        goal = v > 0 ? v : eMax;
    } else if (goalMode === 'solar forecast') {
        goal = eMax - Math.max(0, num('sensor.solar_forecast_today', 0) - num('input_number.house_battery_solar_reserved_for_house', 0));
    }
    goal = Math.max(0, Math.min(eMax, goal));

    // import limit, only with import peak shaving on
    let limitW = Infinity;
    if (st('input_boolean.house_battery_control_has_power_limit_import') === 'on') {
        limitW = num('input_number.house_battery_control_power_limit_import', Infinity);
        if (Number.isFinite(limitW) && st('input_select.hbc_captar_limit_type') === 'Quarter budget') {
            const margin = Math.min(20, Math.max(0, num('input_number.hbc_captar_margin', 5)));
            limitW = Math.max(limitW, Math.max(0, num('input_number.hbc_captar_minimum_peak', 2500))) * (1 - margin / 100);
        }
    }

    // expected house demand (W): the learned profile, else its average, else a slow average of the home power now
    const a = (ent('sensor.hbc_load_profile') || {}).attributes || {};
    const wd = Array.isArray(a.wd) ? a.wd : [], we = Array.isArray(a.we) ? a.we : [];
    const known = [...wd, ...we].filter(v => Number.isFinite(v));
    const homeNow = num('sensor.hbc_home_power', NaN);
    let homeAvg = flow.get('join_home_avg');
    if (Number.isFinite(homeNow)) {
        homeAvg = Number.isFinite(homeAvg) ? 0.8 * homeAvg + 0.2 * homeNow : homeNow;
        flow.set('join_home_avg', homeAvg);
    }
    const fallbackW = known.length ? known.reduce((s, v) => s + v, 0) / known.length : (Number.isFinite(homeAvg) ? homeAvg : 300);
    const today = new Date().toDateString();
    const holiday = st('binary_sensor.workday_sensor') === 'off';
    const watt = (d) => {
        const q = d.getHours() * 4 + Math.floor(d.getMinutes() / 15);
        const weekend = d.getDay() === 0 || d.getDay() === 6 || (holiday && d.toDateString() === today);
        const v1 = (weekend ? we : wd)[q], v2 = (weekend ? wd : we)[q];
        return Number.isFinite(v1) ? v1 : (Number.isFinite(v2) ? v2 : fallbackW);
    };
    // charging losses: the square root of the measured round-trip efficiency, 0.92 (= 85 %) while it is unknown
    const rte = num('sensor.hbc_round_trip_efficiency', NaN);
    const etaCharge = Math.sqrt((rte >= 50 && rte <= 100 ? rte : 85) / 100);
    const nowMs = Date.now();
    const hours = (iv) => Math.max(0, iv.end.getTime() - Math.max(iv.start.getTime(), nowMs)) / 3_600_000;
    const slotKwh = (iv) => Math.max(0, Math.min(pmax, limitW - watt(iv.start))) * etaCharge * hours(iv) / 1000;
    const maxOut = num('input_number.house_battery_total_max_discharge_power', 0);
    const drainKwh = (iv) => {
        const s = iv.mark === 'high' ? STRATEGY.HIGH : STRATEGY.NEUTRAL;
        if (s === 'Sell') return maxOut * hours(iv) / 1000;
        return ['Self-consumption', 'Zero import'].includes(s) ? watt(iv.start) * hours(iv) / 1000 : 0;
    };

    // intervals added earlier that have started: keep them (also on the chart, once they are past)
    const kept = (flow.get('joined_started') || []).filter(t => nowMs - t < 48 * 3_600_000);
    for (const iv of intervals) {
        if (iv.mark === null && iv.start.getTime() <= nowMs && kept.includes(iv.start.getTime())) { iv.mark = 'low'; iv.joined = true; }
    }

    // intervals that qualify: between two LOW marks, on price (no limit on the length of the gap)
    const lows = [];
    intervals.forEach((iv, i) => { if (iv.mark === 'low' && !iv.joined) lows.push(i); });
    const qualifies = new Set();
    for (let g = 1; g < lows.length; g++) {
        const p = lows[g - 1], q = lows[g];
        const top = Math.max(prices[p], prices[q]) + JOIN.extraCt + 1e-9;
        const gap = intervals.slice(p + 1, q);
        if (gap.some(iv => iv.mark === 'high')) continue;
        gap.forEach((iv, x) => { if (iv.mark === null && iv.price <= top && iv.end.getTime() > nowMs) qualifies.add(p + 1 + x); });
    }

    // walk the coming intervals, run by run (a run ends at a HIGH mark)
    const coming = intervals.map((iv, i) => i).filter(i => intervals[i].end.getTime() > nowMs);
    const walk = (run, start) => {
        let pool = start, atLastLow = null;
        for (const i of run) {
            const iv = intervals[i];
            if (iv.mark === 'low') { if (pool < goal) pool = Math.min(goal, pool + slotKwh(iv)); atLastLow = pool; }
            else pool = Math.max(0, pool - drainKwh(iv));
        }
        return { pool, short: atLastLow === null ? null : Math.max(0, goal - atLastLow) };
    };
    const round2 = (v) => Math.round(v * 100) / 100;
    let pool = Math.max(0, eNow), report = null, addedTotal = 0, k = 0;
    while (k < coming.length) {
        const run = [];
        while (k < coming.length && intervals[coming[k]].mark !== 'high') run.push(coming[k++]);
        let r = walk(run, pool);
        if (r.short !== null) {
            const before = r.short;
            const cand = run.filter(i => qualifies.has(i)).sort((x, y) => prices[x] - prices[y] || x - y);
            let added = 0;
            while (r.short > JOIN.minKwh && cand.length) {
                const i = cand.shift();
                if (slotKwh(intervals[i]) <= 0) continue;
                intervals[i].mark = 'low';
                intervals[i].joined = true;
                added++;
                r = walk(run, pool);
            }
            addedTotal += added;
            // for the dashboard: the first run that gets extra quarters, else the first run with cheap ones
            if (!report || (added > 0 && report.added === 0)) report = { added, cheap_short_kwh: round2(before), short_kwh: round2(r.short) };
        }
        pool = r.pool;
        while (k < coming.length && intervals[coming[k]].mark === 'high') pool = Math.max(0, pool - drainKwh(intervals[coming[k++]]));
    }
    const running = intervals.find(iv => iv.joined && iv.start.getTime() <= nowMs && nowMs < iv.end.getTime());
    if (running && !kept.includes(running.start.getTime())) kept.push(running.start.getTime());
    flow.set('joined_started', kept);
    return Object.assign({ used: true, added_total: addedTotal, running: !!running, goal_kwh: round2(goal), stored_kwh: round2(eNow) },
        report || { added: 0, cheap_short_kwh: 0, short_kwh: 0 });
})();
RED.util.setMessageProperty(msg, "dynamic.data_all.regular_added", joined, true);
const joinNote = joined.used && joined.added_total > 0 ? ` | +${joined.added_total} regular` : '';

// 3d. HBC+ v1.4: optional - save stored energy for the most expensive hours.
// With input_boolean.house_battery_dynamic_save_energy on and a learned load profile (the same one as 3b). For every
// coming interval in which the batteries would discharge:
//   1. reserve = what the more expensive intervals after it (at least 1 ct/kWh more) are expected to use, plus the
//      margin, minus what cheap intervals (strategy Charge) and the expected solar surplus (today, tomorrow) bring in before them.
//   2. When the stored energy would drop below that reserve, the interval saves: Self-consumption -> Charge PV,
//      Zero import -> Standby / peak shave. Solar still charges, import peak shaving still works.
//   3. Sell only runs when a whole interval of selling leaves the reserve intact. Otherwise the interval
//      runs Self-consumption, or saves too when its own buy price is lower than what comes later.
// The marks never change. An interval that runs something else than its price class gets save: '<strategy>'.
// Recalculated on every run with the real battery level. Switch off, or a condition not met: exactly as before.
const SAVE = { extraCt: 1 };
const saving = (() => {
    const haAll = global.get('homeassistant');
    const srv = (haAll && typeof haAll === 'object')
        ? Object.values(haAll).find(s => s && s.states && typeof s.states === 'object') : undefined;
    const ent = (id) => (srv && srv.states[id]) || null;
    const st = (id) => { const e = ent(id); return e ? String(e.state) : ''; };
    const num = (id, def) => { const v = parseFloat(st(id)); return Number.isFinite(v) ? v : def; };
    if (st('input_boolean.house_battery_dynamic_save_energy') !== 'on') return { used: false };
    if (bpSteers) return { used: false, reason: 'Batterijplan steers' };
    const HOLD = { 'Self-consumption': 'Charge PV', 'Zero import': 'Standby / peak shave' };
    if (!HOLD[STRATEGY.NEUTRAL] && !HOLD[STRATEGY.HIGH] && STRATEGY.HIGH !== 'Sell') return { used: false, reason: 'no strategy that discharges' };
    const a = (ent('sensor.hbc_load_profile') || {}).attributes || {};
    if (!Array.isArray(a.wd) || a.wd.length !== 96 || !Array.isArray(a.we) || a.we.length !== 96) return { used: false, reason: 'no load profile' };
    if ((Number(a.n_wd) || 0) < 7 * 96 || (Number(a.n_we) || 0) < 4 * 96) return { used: false, reason: 'load profile still learning' };
    const eMax = num('input_number.house_battery_total_max_available_energy', 0);
    const eNow = num('input_number.house_battery_total_available_energy', NaN);
    if (eMax <= 0 || !Number.isFinite(eNow)) return { used: false, reason: 'battery energy unknown' };

    const nowMs = Date.now();
    const margin = 1 + Math.min(50, Math.max(0, num('input_number.house_battery_load_forecast_margin', 15))) / 100;
    const pIn = num('input_number.house_battery_total_max_charge_power', 0);
    const pOut = num('input_number.house_battery_total_max_discharge_power', 0);
    const rte = num('sensor.hbc_round_trip_efficiency', NaN);
    const etaOne = Math.sqrt((rte >= 50 && rte <= 100 ? rte : 85) / 100);   // one way
    // import limit, only with import peak shaving on (same rule as 3c)
    let limitW = Infinity;
    if (st('input_boolean.house_battery_control_has_power_limit_import') === 'on') {
        limitW = num('input_number.house_battery_control_power_limit_import', Infinity);
        if (Number.isFinite(limitW) && st('input_select.hbc_captar_limit_type') === 'Quarter budget') {
            const m = Math.min(20, Math.max(0, num('input_number.hbc_captar_margin', 5)));
            limitW = Math.max(limitW, Math.max(0, num('input_number.hbc_captar_minimum_peak', 2500))) * (1 - m / 100);
        }
    }
    // goal of Charge (kWh): cheap intervals charge no further than this
    let goal = eMax;
    const goalMode = st('input_select.house_battery_strategy_charge_goal');
    if (goalMode === 'state of charge') {
        const v = num('input_number.house_battery_strategy_charge_target_soc', 100);
        goal = eMax * (v > 0 ? v : 100) / 100;
    } else if (goalMode === 'energy reserve') {
        const v = num('input_number.house_battery_strategy_charge_target_energy', 0);
        goal = v > 0 ? v : eMax;
    } else if (goalMode === 'solar forecast') {
        goal = eMax - Math.max(0, num('sensor.solar_forecast_today', 0) - num('input_number.house_battery_solar_reserved_for_house', 0));
    }
    goal = Math.max(0, Math.min(eMax, goal));

    // expected demand from the grid and the batteries (W): the learned profile, solar already subtracted
    const today = new Date().toDateString();
    const holiday = st('binary_sensor.workday_sensor') === 'off';
    const watt = (ms) => {
        const d = new Date(ms);
        const q = d.getHours() * 4 + Math.floor(d.getMinutes() / 15);
        const weekend = d.getDay() === 0 || d.getDay() === 6 || (holiday && d.toDateString() === today);
        const v1 = (weekend ? a.we : a.wd)[q], v2 = (weekend ? a.wd : a.we)[q];
        return Number.isFinite(v1) ? v1 : (Number.isFinite(v2) ? v2 : 0);
    };
    // solar surplus expected today (what is left of it) and tomorrow, spread evenly over daylight (0 without a forecast)
    const sunAttr = (ent('sun.sun') || {}).attributes || {};
    const at = (iso, day) => {   // the time of day of 'iso', on today + day
        const d = new Date(Date.parse(iso || '')), t = new Date(nowMs);
        return new Date(t.getFullYear(), t.getMonth(), t.getDate() + day, d.getHours(), d.getMinutes()).getTime();
    };
    const suns = [['sensor.solar_forecast_surplus_today', 0], ['sensor.solar_forecast_surplus_tomorrow', 1]].map(([id, day]) => ({
        kwh: Math.max(0, num(id, 0)), from: Math.max(nowMs, at(sunAttr.next_rising, day)), to: at(sunAttr.next_setting, day),
    })).filter(s => s.kwh > 0 && s.to > s.from);
    const sunKwh = (from, to) => suns.reduce((e, s) => e + s.kwh * Math.max(0, Math.min(to, s.to) - Math.max(from, s.from)) / (s.to - s.from), 0);

    // per coming interval, in kWh at the battery: out = the house, sell = Sell at full power, inn = Charge, sun = solar
    const coming = intervals.filter(iv => iv.end.getTime() > nowMs).map(iv => {
        const from = Math.max(iv.start.getTime(), nowMs), to = iv.end.getTime(), h = (to - from) / 3_600_000;
        let house = 0;
        for (let t = from; t < to; t += 900000) house += watt(t) * Math.min(900000, to - t) / 3_600_000_000;
        const cls = iv.mark === 'high' ? STRATEGY.HIGH : (iv.mark === 'low' ? STRATEGY.LOW : STRATEGY.NEUTRAL);
        const avgW = h > 0 ? house * 1000 / h : 0;
        const full = pOut * h / 1000 / etaOne;
        return {
            iv, cls,
            out: Math.min(house / etaOne, pOut > 0 ? full : Infinity),
            sell: full,
            inn: cls === 'Charge' ? Math.max(0, Math.min(pIn, limitW - avgW)) * etaOne * h / 1000 : 0,
            sun: sunKwh(from, to) * etaOne,
            sellPrice: iv.sell === null ? iv.price : iv.sell,
        };
    });
    const uses = (c) => c.cls === 'Sell' || !!HOLD[c.cls];
    // energy that must be left after interval k, for later uses worth at least value + extraCt
    const reserveAfter = (k, value) => {
        const min = value + SAVE.extraCt - 1e-9;
        let r = 0;
        for (let j = coming.length - 1; j > k; j--) {
            const c = coming[j];
            if (uses(c)) {
                const house = c.iv.price >= min ? c.out * margin : 0;
                r += c.cls === 'Sell' && c.sellPrice >= min ? Math.max(c.sell, house) : house;
                r = Math.min(r, eMax);
            }
            if (c.inn > 0 && r <= goal) r = Math.max(0, r - c.inn);   // Charge stops at its goal
            r = Math.max(0, r - c.sun);
        }
        return r;
    };
    const fits = (pool, use, r) => r <= 0 || pool - use >= r;
    let pool = Math.max(0, eNow), count = 0, first = null;
    coming.forEach((c, k) => {
        let run = c.cls, r = 0;
        if (run === 'Sell') {
            r = reserveAfter(k, c.sellPrice);
            if (!fits(pool, c.sell, r)) run = 'Self-consumption';
        }
        if (HOLD[run]) {
            const rh = reserveAfter(k, c.iv.price);
            if (!fits(pool, c.out, rh)) { run = HOLD[run]; r = rh; }
        }
        if (run !== c.cls) { c.iv.save = run; count++; }
        if (k === 0) first = { saving: run !== c.cls, reserve_kwh: r, run };
        // the battery level at the start of the next interval
        if (c.inn > 0) pool = Math.max(pool, Math.min(goal, pool + c.inn));
        else if (run === 'Sell') pool -= c.sell;
        else if (run === 'Self-consumption' || run === 'Zero import') pool -= c.out;
        if (run !== 'Zero import' && run !== 'Standby / peak shave' && run !== 'Full stop' && run !== 'Sell') pool += c.sun;
        pool = Math.max(0, Math.min(eMax, pool));
    });
    const round2 = (v) => Math.round(v * 100) / 100;
    // for the dashboard: until when it saves, and the first coming interval that uses the saved energy
    let until = null, next = null;
    if (first && first.saving) {
        const e = coming.findIndex(c => !c.iv.save);
        if (e > 0) until = coming[e].iv.start.toISOString();
        const u = coming.find((c, k) => k > 0 && uses(c) && !c.iv.save && c.iv.price > coming[0].iv.price);
        if (u) next = u.iv.start.toISOString();
    }
    return { used: true, saving: !!(first && first.saving), run: first ? first.run : null, count,
             reserve_kwh: round2(first ? first.reserve_kwh : 0), stored_kwh: round2(eNow), until, next_use: next };
})();
RED.util.setMessageProperty(msg, "dynamic.data_all.save_energy", saving, true);
const saveNote = saving.used && saving.saving ? ` | saving ${saving.reserve_kwh} kWh` : '';

// 4.  Determine current strategy
const now = new Date();
const currentInterval = intervals.find(iv => now >= iv.start && now < iv.end);
if (currentInterval) currentInterval.is_now = true;
const currentMark = currentInterval ? currentInterval.mark : null;

const strategy =
    currentInterval && currentInterval.save ? currentInterval.save :
    currentMark === 'high' ? STRATEGY.HIGH :
        currentMark === 'low' ? STRATEGY.LOW :
            STRATEGY.NEUTRAL;

const strategyMark = 
    currentMark === 'high' ? 'Expensive' :
        currentMark === 'low' ? 'Cheap' :
            'Regular';


// 5.  Store results
RED.util.setMessageProperty(msg,"dynamic.data_all.list_marked",intervals,true);
RED.util.setMessageProperty(msg, "dynamic.data_all.mark_now", strategyMark, true);
RED.util.setMessageProperty(msg, "dynamic.data_all.status", priceStatus, true); // ok | stale (fetch failed, last valid prices in use)
RED.util.setMessageProperty(msg,"dynamic.strategy",strategy);
flow.set("dynamic_strategy", strategy); // this is the strategy executed when dynamic strategy is active, see the 'Execute' section of this flow.

// 6.  Explain
// Extract and sort marked intervals to pair them correctly for profit analysis
const lowPrices = intervals
    .filter(iv => iv.mark === 'low' && !iv.joined)
    .map(iv => iv.price)
    .sort((a, b) => a - b); // Cheapest first
const highPrices = intervals
    .filter(iv => iv.mark === 'high')
    .map(iv => (sellSplit && iv.sell !== null ? iv.sell : iv.price))
    .sort((a, b) => b - a); // Most expensive first

// Only calculate spread over actual completed cycles (pairs)
let grossSpread = 0;
for (let i = 0; i < fullPairCount; i++) {
    grossSpread += pairValue(highPrices[i], lowPrices[i]);   // after losses when eta is used
}
const netSpread = grossSpread - (fullPairCount * minDeltaCents);
const markedCount = lowMarkCount + highMarkCount;

// 6a. Average spread per full cycle (pair) today
const avgGrossSpread = fullPairCount > 0 ? Math.round(grossSpread / fullPairCount) : 0;
const avgNetSpread = fullPairCount > 0 ? Math.round(netSpread / fullPairCount) : 0;
RED.util.setMessageProperty(msg, "dynamic.data_all.gross_spread_avg", avgGrossSpread, true);
RED.util.setMessageProperty(msg, "dynamic.data_all.net_spread_avg", avgNetSpread, true);

// 6b.
node.status({
    fill: priceStatus === 'stale' ? "yellow" : "blue", shape: "dot",
    text: `${priceStatus === 'stale' ? '(last prices) ' : ''}${strategy} | ${fullPairCount} cycle${fullPairCount === 1 ? '' : 's'} | net Σ${avgNetSpread}¢${eta === null ? '' : ` | η ${Math.round(eta * 100)}%`}${lfNote}${joinNote}${saveNote}`
});
log(this, `Strategy: **${strategy}** | cycles=${fullPairCount} low=${lowMarkCount} high=${highMarkCount} unmarked=${n - markedCount} | gross=${grossSpread}¢ net=${avgNetSpread}¢ minDelta=${minDeltaCents}¢ caps=L${cheapestHrs}h/H${expensiveHrs}h${eta === null ? '' : ` eta=${eta}`}${lfNote}${joinNote}${saveNote}`);

return msg;