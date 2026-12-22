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
// (unknown) from Price split instead of a copy of the buy price, which was wrong once NL net
// metering ends. sellsRaw keeps null for the marks (no export price, no export_negative); sells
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

// 4.  Determine current strategy
const now = new Date();
const currentInterval = intervals.find(iv => now >= iv.start && now < iv.end);
if (currentInterval) currentInterval.is_now = true;
const currentMark = currentInterval ? currentInterval.mark : null;

const strategy =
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
    .filter(iv => iv.mark === 'low')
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
    text: `${priceStatus === 'stale' ? '(last prices) ' : ''}${strategy} | ${fullPairCount} cycle${fullPairCount === 1 ? '' : 's'} | net Σ${avgNetSpread}¢${eta === null ? '' : ` | η ${Math.round(eta * 100)}%`}${lfNote}`
});
log(this, `Strategy: **${strategy}** | cycles=${fullPairCount} low=${lowMarkCount} high=${highMarkCount} unmarked=${n - markedCount} | gross=${grossSpread}¢ net=${avgNetSpread}¢ minDelta=${minDeltaCents}¢ caps=L${cheapestHrs}h/H${expensiveHrs}h${eta === null ? '' : ` eta=${eta}`}${lfNote}`);

return msg;