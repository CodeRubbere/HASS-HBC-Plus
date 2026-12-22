// HBC+ v2.0 - strategy planners as pure functions (hbc_lib).
//
// Shared by the live flows and the replay: the tab 'HBC+ Library' puts these functions in global context as
// global.get('hbc_lib'); 'Determine price strategy' (HBC+ Strategy Price) and 'Pick period' (HBC+ Strategy
// Schedule) call them live, the tab 'HBC+ Replay' calls them on history. Pure: everything comes in as an
// argument - no global.get, flow.get, Date.now() or Home Assistant state in here - so the same input always
// gives the same output, and the functions can be tested with Node.js outside Node-RED (tests/js).
//
// The source of truth is this file; tools/sync-lib.py writes it into node-red/03 library (HBC+).json and the
// all-flows file (the pre-commit hook checks they are equal).
'use strict';

// ---- Price: mark cheap (low) and expensive (high) intervals ----------------------------------------------
//
// Pairing runs separately within each local calendar day, so today's marks don't shift when tomorrow's prices
// arrive. Pair detection is one-to-one (each candidate HIGH is matched against one candidate LOW), but the per-day
// cheapest_hrs / expensive_hrs caps may suppress one side of a detected pair, so the final marks can be asymmetric.
// The minimum spread accounts for round-trip efficiency and other losses, so a pair is only viable when its spread
// covers the loss; with the efficiency switch on the losses are taken out first (eta x high - low) and the minimum
// is the profit wanted per kWh on top of that.
//
// Method (Extreme-Pair Matching, O(n log n)): sort the day's intervals by price, walk two pointers inward from the
// cheapest and the most expensive unmatched interval, mark both while the spread clears the minimum, stop when the
// widest remaining pair no longer does. It marks the price troughs and peaks a user would expect; it is not a
// global optimum (see the user guide, Price).
//
// in = {
//   minDeltaCents, cheapestHrs, expensiveHrs,      numbers (0 = no cap for the hours)
//   dataAll: { list: [ct/kWh], sell?: [ct/kWh or null = unknown], market?: [ct/kWh], start, hours, datapoints },
//   strategy: { HIGH, LOW, NEUTRAL },               sub-strategies for expensive / cheap / regular
//   eta: null | 0.5..1,                              measured round-trip efficiency (null = not used)
//   bpSteers: boolean,                               Batterijplan steers: HIGH valued at the buy price, no 3b
//   lf: null | { skip: 'reason' } | { watt(Date) -> W, pmax W, margin 0..0.5, stored kWh }
//   nowMs,                                           'now' in ms (the interval that contains it is_now)
//   dayKey?(Date) -> string                          calendar day of an interval (default: local day)
// }
// out = { intervals, sellSplit, fullPairCount, lowMarkCount, highMarkCount, lfInfo, lfCapped,
//         currentMark, strategy, strategyMark, grossSpread, netSpread, avgGrossSpread, avgNetSpread }
function localDayKey(d) { return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`; }

function priceMarks(inp) {
    const minDeltaCents = inp.minDeltaCents || 0;
    const cheapestHrs = inp.cheapestHrs || 0;
    const expensiveHrs = inp.expensiveHrs || 0;
    const dataAll = inp.dataAll;
    const STRATEGY = inp.strategy;
    const eta = (inp.eta === undefined) ? null : inp.eta;
    const bpSteers = !!inp.bpSteers;
    const lf = inp.lf === undefined ? null : inp.lf;
    const nowMs = inp.nowMs;
    const dayKey = inp.dayKey || localDayKey;
    const pairValue = (high, low) => (eta === null ? high - low : eta * high - low);

    const prices = dataAll.list;
    const n = prices.length;
    // Only the Grid Clock feed has sell prices (HBC+ v1.3.0); every other source gives null (unknown). sellsRaw keeps
    // null for the marks (no export price, no 'export'); sells values an unknown sell price at the buy price.
    const sellsRaw = (Array.isArray(dataAll.sell) && dataAll.sell.length === n)
        ? dataAll.sell.map(v => (v === null || v === undefined || !Number.isFinite(Number(v))) ? null : Number(v))
        : prices.map(() => null);
    const sells = sellsRaw.map((v, i) => v === null ? prices[i] : v);
    const markets = (Array.isArray(dataAll.market) && dataAll.market.length === n) ? dataAll.market : null;
    const highVals = (STRATEGY.HIGH === 'Sell' && !bpSteers) ? sells : prices;
    const sellSplit = highVals !== prices && sells.some((v, i) => v !== prices[i]);
    const startTime = new Date(dataAll.start);
    const intervalMs = (dataAll.hours / dataAll.datapoints) * 3_600_000;

    const intervals = new Array(n);
    for (let i = 0; i < n; i++) {
        const iStart = new Date(startTime.getTime() + i * intervalMs);
        const iEnd = new Date(iStart.getTime() + intervalMs);
        // neg (HBC+ v1.2): 'import' = paid to take power, 'export' = feeding in costs money.
        const neg = prices[i] < 0 ? 'import' : (sellsRaw[i] !== null && sellsRaw[i] < 0 ? 'export' : null);
        intervals[i] = { start: iStart, end: iEnd, price: prices[i], sell: sellsRaw[i], market: markets ? (markets[i] ?? null) : null, neg, mark: null, is_now: false };
    }

    const dayBuckets = new Map();
    for (let i = 0; i < n; i++) {
        const key = dayKey(intervals[i].start);
        let bucket = dayBuckets.get(key);
        if (!bucket) { bucket = []; dayBuckets.set(key, bucket); }
        bucket.push(i);
    }

    // Per-day hour caps as interval counts; 0 hrs => no cap.
    const intervalsPerHour = dataAll.datapoints / dataAll.hours;
    const maxLowPerDay = cheapestHrs > 0 ? Math.round(cheapestHrs * intervalsPerHour) : Infinity;
    const maxHighPerDay = expensiveHrs > 0 ? Math.round(expensiveHrs * intervalsPerHour) : Infinity;

    let fullPairCount = 0, lowMarkCount = 0, highMarkCount = 0;
    for (const dayIndices of dayBuckets.values()) {
        if (sellSplit) {
            // HBC+ v1.2, Sell with a separate sell price: lows ranked by buy price, highs by sell price, each
            // interval used once; stops when the best remaining pair no longer clears the minimum spread.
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
        const sortedIdx = [...dayIndices].sort((a, b) => prices[a] - prices[b]);
        let lo = 0, hi = sortedIdx.length - 1, lowMarkedToday = 0, highMarkedToday = 0;
        while (lo < hi) {
            const loIdx = sortedIdx[lo];
            const hiIdx = sortedIdx[hi];
            if (pairValue(prices[hiIdx], prices[loIdx]) >= minDeltaCents) {
                const markLow = lowMarkedToday < maxLowPerDay;
                const markHigh = highMarkedToday < maxHighPerDay;
                if (!markLow && !markHigh) break;
                if (markLow) { intervals[loIdx].mark = 'low'; lowMarkedToday++; lowMarkCount++; }
                if (markHigh) { intervals[hiIdx].mark = 'high'; highMarkedToday++; highMarkCount++; }
                if (markLow && markHigh) fullPairCount++;
                lo++; hi--;
            } else {
                break;   // the widest pair left today no longer clears the minimum
            }
        }
    }

    // 3b. HBC+ v1.3 (F9): optional - keep only as many of the coming LOW marks as it takes to charge the expected
    // house demand of the coming HIGH marks (plus the margin, minus the energy already stored), each from the
    // cheapest LOW marks before it. The other LOW marks go back to the normal strategy.
    let lfCapped = 0;
    let lfInfo = null;
    if (lf && !lf.skip) {
        const demand = (iv) => {
            let e = 0;
            for (let t = Math.max(iv.start.getTime(), nowMs); t < iv.end.getTime(); t += 900000) {
                const step = Math.min(900000, iv.end.getTime() - t);
                e += lf.watt(new Date(t)) * step / 3_600_000_000;
            }
            return e;
        };
        const perLow = lf.pmax * (intervalMs / 3_600_000) / 1000;   // kWh one LOW interval can charge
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
        lfInfo = { need_kwh: Math.round(needTotal * 100) / 100, stored_kwh: Math.round(lf.stored * 100) / 100,
                   per_low_kwh: Math.round(perLow * 100) / 100, low_kept: kept.size, low_dropped: lfCapped };
    }
    if (lfCapped > 0) fullPairCount = Math.min(fullPairCount, intervals.filter(iv => iv.mark === 'low').length);

    // 4. The interval we are in now
    const currentInterval = intervals.find(iv => nowMs >= iv.start.getTime() && nowMs < iv.end.getTime());
    if (currentInterval) currentInterval.is_now = true;
    const currentMark = currentInterval ? currentInterval.mark : null;
    const strategy = currentMark === 'high' ? STRATEGY.HIGH : currentMark === 'low' ? STRATEGY.LOW : STRATEGY.NEUTRAL;
    const strategyMark = currentMark === 'high' ? 'Expensive' : currentMark === 'low' ? 'Cheap' : 'Regular';

    // 6. Spread over completed cycles (pairs)
    const lowPrices = intervals.filter(iv => iv.mark === 'low').map(iv => iv.price).sort((a, b) => a - b);
    const highPrices = intervals.filter(iv => iv.mark === 'high').map(iv => (sellSplit && iv.sell !== null ? iv.sell : iv.price)).sort((a, b) => b - a);
    let grossSpread = 0;
    for (let i = 0; i < fullPairCount; i++) grossSpread += pairValue(highPrices[i], lowPrices[i]);
    const netSpread = grossSpread - (fullPairCount * minDeltaCents);
    const avgGrossSpread = fullPairCount > 0 ? Math.round(grossSpread / fullPairCount) : 0;
    const avgNetSpread = fullPairCount > 0 ? Math.round(netSpread / fullPairCount) : 0;

    return { intervals, sellSplit, fullPairCount, lowMarkCount, highMarkCount, lfInfo, lfCapped,
             currentMark, strategy, strategyMark, grossSpread, netSpread, avgGrossSpread, avgNetSpread };
}

// ---- Schedule: which period contains a moment ------------------------------------------------------------
//
// cfg = { strat_0, periods: [{ id, enabled, start 'HH:MM[:SS]', end, strat }] } (period A first), nowS = seconds
// since local midnight. Same rules as the old chain: period A is always checked, B only if it is on, C only if B and
// C are on, ...; the first period whose window contains now wins; a window is [start, end) to the second, end before
// start runs past midnight, start == end is empty; an unreadable time skips that period (bad lists its id).
// out = { period: 'A'..'E' | 'Default', strat, bad: [ids] }
function toSec(v) {
    const m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?/.exec(String(v));
    return m ? Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3] || 0) : null;
}

function schedulePeriod(cfg, nowS) {
    const inRange = (s, e) => s < e ? (nowS >= s && nowS < e) : s > e ? (nowS >= s || nowS < e) : false;
    let period = 'Default';
    let strat = cfg.strat_0;
    const bad = [];
    for (const p of cfg.periods) {
        if (!p.enabled) break;                         // same cascade as the old chain
        const s = toSec(p.start), e = toSec(p.end);
        if (s === null || e === null) { bad.push(p.id); continue; }
        if (inRange(s, e)) { period = p.id; strat = p.strat; break; }
    }
    return { period, strat, bad };
}

// ---- Price guard: the strategy that runs while a price is below its threshold ------------------------------
// state 'export_negative' / 'import_negative' / 'normal' -> map { from: to } (same as 'Strategy selection').
function priceGuardMap(state) {
    const map = {};
    if (state === 'export_negative') {
        Object.assign(map, { 'Sell': 'Charge PV', 'Zero import': 'Self-consumption', 'Standby / peak shave': 'Charge PV' });
    } else if (state === 'import_negative') {
        for (const s of ['Sell', 'Zero import', 'Standby / peak shave', 'Self-consumption', 'Charge PV', 'Charge Deadline', 'Charge']) map[s] = 'Charge';
    }
    return map;
}

// state of one quarter from its buy and sell price (ct/kWh) and the thresholds (as sensor.hbc_price_state)
function priceGuardState(buy, sell, importCt, exportCt) {
    if (Number.isFinite(buy) && Number.isFinite(importCt) && buy < importCt) return 'import_negative';
    if (Number.isFinite(sell) && Number.isFinite(exportCt) && sell < exportCt) return 'export_negative';
    return 'normal';
}

module.exports = { priceMarks, schedulePeriod, toSec, priceGuardMap, priceGuardState, localDayKey };
