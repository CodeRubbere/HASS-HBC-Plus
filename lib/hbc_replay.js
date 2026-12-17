// HBC+ v2.0 - strategy replay on the history tables (hbc_lib.replay).
//
// Replays the past with another strategy: consumption, PV and prices stay as table A recorded them, only the
// battery runs differently. Two layers, as in the live control: a planner picks the sub-strategy per quarter
// (lib/hbc_strategy.js: priceMarks, schedulePeriod, the price guard), and the quarter model below turns that
// sub-strategy into charged and discharged kWh, bounded by the settings that were in force (table B).
// The quarter model is for the replay only: live, the sub-strategies regulate every second (PID). It is an
// approximation; the reference 'Werkelijk (model)' runs the sub-strategy that really ran through the same model
// and compares it with what was measured, so every run shows how good the model is.
//
// Pure functions (no Node-RED, no Home Assistant, no clock): the tab 'HBC+ Replay' reads the rows, calls replayDay
// per day and writes the results. Tested with Node.js in tests/js. Source of truth: this file; tools/sync-lib.py
// writes it into node-red/03 library (HBC+).json.
'use strict';
const S = require('./hbc_strategy.js');

const Q_MS = 900000;                    // one quarter
const SKIP_BITS = 1 | 2 | 64;           // quality bits that make a quarter unusable: counter, price or home missing
const DEFAULT_RTE = 0.9;                // round-trip efficiency when table B has none measured yet
const DEFAULT_LF_MARGIN = 0.15;         // load forecast margin (input_number.house_battery_load_forecast_margin default)
const REFERENCES = ['Werkelijk', 'Zonder batterij', 'Werkelijk (model)'];
const PLANNERS = ['Price', 'Schedule'];

// ---- time zone -------------------------------------------------------------------------------------------------
// The replay works in Home Assistant's time zone (days, Schedule periods), whatever zone Node-RED runs in.
const _fmt = new Map();
function fmt(tz) {
    let f = _fmt.get(tz);
    if (!f) {
        f = new Intl.DateTimeFormat('en-CA', { timeZone: tz, hourCycle: 'h23', year: 'numeric', month: '2-digit',
            day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });
        _fmt.set(tz, f);
    }
    return f;
}
function tzParts(ms, tz) {
    const p = {};
    for (const x of fmt(tz).formatToParts(new Date(ms))) if (x.type !== 'literal') p[x.type] = Number(x.value);
    return p;
}
function tzOffsetMs(ms, tz) {
    const p = tzParts(ms, tz);
    return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) - Math.floor(ms / 1000) * 1000;
}
// UTC ms of local midnight that starts the day 'YYYY-MM-DD' in tz
function localMidnight(day, tz) {
    const [y, m, d] = day.split('-').map(Number);
    const guess = Date.UTC(y, m - 1, d);
    let t = guess - tzOffsetMs(guess, tz);
    t = guess - tzOffsetMs(t, tz);
    return t;
}
function localDate(ms, tz) {
    const p = tzParts(ms, tz);
    return `${p.year}-${String(p.month).padStart(2, '0')}-${String(p.day).padStart(2, '0')}`;
}
function localSeconds(ms, tz) { const p = tzParts(ms, tz); return p.hour * 3600 + p.minute * 60 + p.second; }
function addDays(day, n) {
    const [y, m, d] = day.split('-').map(Number);
    const t = new Date(Date.UTC(y, m - 1, d + n));
    return t.toISOString().slice(0, 10);
}
function isoUtc(ms) { return new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z'); }
function daysBetween(from, to) {   // inclusive list of 'YYYY-MM-DD'
    const out = [];
    for (let d = from; d <= to && out.length < 1000; d = addDays(d, 1)) out.push(d);
    return out;
}

// ---- table B: the settings in force ------------------------------------------------------------------------------
const nz = (v) => (v === null || v === undefined || v === '' ? null : Number(v));
function configAt(cfgRows, tsIso) {
    // cfgRows sorted by valid_from_utc ascending; the last row that started at or before ts (ISO strings compare)
    let lo = 0, hi = cfgRows.length - 1, best = null;
    while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (String(cfgRows[mid].valid_from_utc) <= tsIso) { best = cfgRows[mid]; lo = mid + 1; } else hi = mid - 1;
    }
    return best || cfgRows[0] || null;
}
function params(cfg) {
    if (!cfg) return {};
    if (cfg._params) return cfg._params;
    let p = {};
    try { p = typeof cfg.strategy_params === 'string' ? JSON.parse(cfg.strategy_params) : (cfg.strategy_params || {}); } catch (e) { p = {}; }
    Object.defineProperty(cfg, '_params', { value: p, enumerable: false });
    return p;
}
// Price settings as the live flow reads them (helpers house_battery_strategy_dynamic_*), with optional overrides
function priceSettings(cfg, over) {
    const p = params(cfg);
    const o = over || {};
    const pick = (k, d) => (o[k] !== undefined ? o[k] : (p[k] !== undefined ? p[k] : d));
    const rte = nz(cfg && cfg.rte_pct);
    const useEff = o.use_efficiency !== undefined ? !!o.use_efficiency : Number(cfg && cfg.price_use_efficiency) === 1;
    return {
        minDeltaCents: parseInt(pick('dynamic_threshold_delta', 0)) || 0,
        cheapestHrs: parseFloat(pick('dynamic_cheapest_hrs', 0)) || 0,
        expensiveHrs: parseFloat(pick('dynamic_expensive_hrs', 0)) || 0,
        strategy: {
            HIGH: pick('dynamic_expensive', '') || 'Self-consumption',
            LOW: pick('dynamic_cheapest', '') || 'Charge',
            NEUTRAL: pick('dynamic_default', '') || 'Charge PV',
        },
        eta: useEff && rte !== null && rte >= 50 && rte <= 100 ? rte / 100 : null,
        useLoadForecast: o.use_load_forecast !== undefined ? !!o.use_load_forecast : Number(cfg && cfg.price_use_load_forecast) === 1,
    };
}
// Schedule periods as 'Render settings' builds them (helpers house_battery_strategy_timed_*)
function scheduleConfig(cfg) {
    const p = params(cfg);
    const per = (id, enabled) => ({ id: id.toUpperCase(), enabled,
        start: p[`timed_period_${id}1`], end: p[`timed_period_${id}2`], strat: p[`timed_strat_${id}`] });
    return {
        strat_0: p.timed_strat_0,
        periods: [per('a', true), per('b', p.timed_has_period_b === 'on'), per('c', p.timed_has_period_c === 'on'),
                  per('d', p.timed_has_period_d === 'on'), per('e', p.timed_has_period_e === 'on')],
    };
}
function guard(cfg) {
    const mode = cfg && cfg.price_guard_mode;
    const src = String((cfg && cfg.contract_name) || '');
    return { active: mode === 'On' && src.startsWith('Grid Clock'),
             importCt: nz(cfg && cfg.price_guard_import_ct), exportCt: nz(cfg && cfg.price_guard_export_ct) };
}
function applyGuard(sub, row, cfg) {
    const g = guard(cfg);
    if (!g.active || sub === 'Full stop') return sub;
    const to = S.priceGuardMap(S.priceGuardState(nz(row.price_import), nz(row.price_export), g.importCt, g.exportCt))[sub];
    return to || sub;
}

// ---- layer 2: the quarter model of the battery -------------------------------------------------------------------
// Energy E = net usable content (kWh above the discharge cutoff, as bat_energy_kwh), 0 <= E <= capacity.
// c = kWh taken in (AC side) this quarter, d = kWh delivered (AC side); the battery stores c x sqrt(rte) and gives
// d for d / sqrt(rte). net = home - pv (kWh, + = the house needs power, - = PV surplus).
function limits(cfg, row) {
    const rte = nz(cfg && cfg.rte_pct);
    const imp = nz(row && row.import_limit_kw) !== null ? nz(row.import_limit_kw) : null;
    const exp = nz(cfg && cfg.export_capacity_kw);
    return {
        cap: Math.max(0, nz(cfg && cfg.bat_capacity_kwh) || 0),
        chMax: Math.max(0, (nz(cfg && cfg.bat_max_charge_w) || 0) / 4000),
        disMax: Math.max(0, (nz(cfg && cfg.bat_max_discharge_w) || 0) / 4000),
        eta: rte !== null && rte >= 50 && rte <= 100 ? rte / 100 : DEFAULT_RTE,
        impQ: imp !== null && imp > 0 ? imp / 4 : null,      // kWh per quarter
        expQ: exp !== null && exp > 0 ? exp / 4 : null,
        wear: nz(cfg && cfg.wear_cost_ct_kwh) || 0,
    };
}
const KNOWN_SUBS = ['Charge', 'Sell', 'Self-consumption', 'Charge PV', 'Zero import', 'Standby / peak shave',
                    'Charge Deadline', 'Full stop'];
function quarterStep(sub, E, net, lim, setpointW) {
    const r = Math.sqrt(lim.eta);
    const room = Math.max(0, lim.cap - E) / r;          // AC kWh that still fit
    const avail = Math.max(0, E) * r;                   // AC kWh that can still come out
    const sp = (setpointW === null || setpointW === undefined || !Number.isFinite(Number(setpointW))) ? null : Number(setpointW);
    let c = 0, d = 0, approx = false;
    const chargeSurplus = () => { if (net < 0) c = Math.min(-net, lim.chMax, room); };
    const coverDemand = (cap) => { if (net > 0) d = Math.min(net, cap, avail); };
    switch (sub) {
        case 'Charge': {
            let cap = sp !== null ? Math.min(lim.chMax, Math.max(0, sp) / 4000) : lim.chMax;
            if (lim.impQ !== null) cap = Math.min(cap, Math.max(0, lim.impQ - net));
            c = Math.max(0, Math.min(cap, room));
            break;
        }
        case 'Sell': {
            let cap = sp !== null ? Math.min(lim.disMax, Math.max(0, -sp) / 4000) : lim.disMax;
            if (lim.expQ !== null) cap = Math.min(cap, Math.max(0, lim.expQ + net));
            d = Math.max(0, Math.min(cap, avail));
            break;
        }
        case 'Self-consumption': coverDemand(lim.disMax); chargeSurplus(); break;
        case 'Charge PV': chargeSurplus(); break;
        case 'Zero import': coverDemand(lim.disMax); break;
        case 'Standby / peak shave':
            if (lim.impQ !== null && net > lim.impQ) d = Math.min(net - lim.impQ, lim.disMax, avail);
            break;
        case 'Charge Deadline':
            // The deadline and target are not in the history: modelled as Charge PV (counted as approximate).
            chargeSurplus(); approx = true; break;
        case 'Full stop': break;
        default: approx = true; break;                 // unknown or empty sub-strategy: battery idle
    }
    const E2 = Math.min(lim.cap, Math.max(0, E + c * r - d / r));
    const grid = net + c - d;
    return { c, d, E: E2, imp: Math.max(0, grid), exp: Math.max(0, -grid), approx };
}

// ---- one day -------------------------------------------------------------------------------------------------------
// in = { day 'YYYY-MM-DD', tz, rows: table A rows of this day AND the next day (ts_utc ascending), cfgRows (table B
//        ascending), strategies: ['Price', 'Schedule'], state: { [strategy]: E } carried from the previous day,
//        overrides?: { Price: {...} } }
// out = { results: [{ strategy, day, cost_ct, import_kwh, export_kwh, charge_kwh, discharge_kwh, wear_ct, quarters,
//         skipped, approx }], state, measuredStart }
const num = (v) => { const x = nz(v); return x === null || !Number.isFinite(x) ? null : x; };

function quarterGrid(day, tz) {
    const t0 = localMidnight(day, tz), t1 = localMidnight(addDays(day, 1), tz);
    const out = [];
    for (let t = t0; t < t1; t += Q_MS) out.push(t);
    return out;
}

function planPrice(day, tz, grid, byTs, nextGrid, cfgRows, over) {
    // Marks for the day from the day's prices (per calendar day, as live). With the load forecast on, the marks are
    // re-made every quarter with the energy stored at that moment and tomorrow's prices once they were published.
    const fill = (ts) => {   // contiguous price list: a missing quarter takes the nearest known price
        const list = [], sell = [], lfw = [];
        let lastB = null, lastS = null;
        for (const t of ts) {
            const r = byTs.get(t);
            const b = r ? num(r.price_import) : null, s = r ? num(r.price_export) : null;
            list.push(b); sell.push(s !== null ? s : b);
            lfw.push(r && num(r.load_forecast_kwh) !== null ? num(r.load_forecast_kwh) * 4000 : null);
            if (b !== null) { lastB = b; lastS = s !== null ? s : b; }
        }
        // back-fill leading gaps, forward-fill the rest
        let firstB = list.find(v => v !== null), firstS = sell.find(v => v !== null);
        if (firstB === undefined) return null;
        lastB = firstB; lastS = firstS === undefined ? firstB : firstS;
        for (let i = 0; i < list.length; i++) {
            if (list[i] === null) list[i] = lastB; else lastB = list[i];
            if (sell[i] === null) sell[i] = lastS; else lastS = sell[i];
        }
        return { list, sell, lfw };
    };
    const cfg0 = configAt(cfgRows, isoUtc(grid[0]));
    const ps0 = priceSettings(cfg0, over);
    const base = fill(grid);
    if (!base) return { fixed: grid.map(() => null) };
    const dayKey = (d) => localDate(d.getTime(), tz);
    const dataAllOf = (ts, f) => ({ list: f.list, sell: f.sell, start: new Date(ts[0]).toISOString(), hours: ts.length / 4, datapoints: ts.length });
    const subOf = (mark, ps) => mark === 'high' ? ps.strategy.HIGH : mark === 'low' ? ps.strategy.LOW : ps.strategy.NEUTRAL;
    const lfOn = ps0.useLoadForecast && ps0.strategy.LOW === 'Charge' && ps0.strategy.HIGH !== 'Sell';
    if (!lfOn) {
        const r = S.priceMarks({ minDeltaCents: ps0.minDeltaCents, cheapestHrs: ps0.cheapestHrs, expensiveHrs: ps0.expensiveHrs,
            dataAll: dataAllOf(grid, base), strategy: ps0.strategy, eta: ps0.eta, bpSteers: false, lf: null, nowMs: grid[0], dayKey });
        return { fixed: grid.map((t, i) => subOf(r.intervals[i].mark, ps0)) };
    }
    // load forecast: per quarter, as live (a function the day loop calls with the stored energy at that moment)
    return {
        at: (i, E) => {
            const t = grid[i];
            const nextRow = nextGrid.length ? byTs.get(nextGrid[0]) : null;
            const known = nextRow && nextRow.price_known_utc && String(nextRow.price_known_utc) <= isoUtc(t);
            const ts = known ? grid.concat(nextGrid) : grid;
            const f = known ? (fill(ts) || base) : base;
            const cfg = configAt(cfgRows, isoUtc(t));
            const ps = priceSettings(cfg, over);
            const lfw = f.lfw;
            const watt = (d) => { const k = Math.floor((d.getTime() - ts[0]) / Q_MS); const v = lfw[k]; return v === null || v === undefined ? 0 : v; };
            const r = S.priceMarks({ minDeltaCents: ps.minDeltaCents, cheapestHrs: ps.cheapestHrs, expensiveHrs: ps.expensiveHrs,
                dataAll: dataAllOf(ts, f), strategy: ps.strategy, eta: ps.eta, bpSteers: false,
                lf: { watt, pmax: (num(cfg && cfg.bat_max_charge_w) || 0), margin: DEFAULT_LF_MARGIN, stored: Math.max(0, E) },
                nowMs: t, dayKey });
            return subOf(r.intervals[i].mark, ps);
        },
    };
}

function replayDay(inp) {
    const { day, tz, cfgRows } = inp;
    const strategies = (inp.strategies || []).filter(s => PLANNERS.includes(s));
    const state = Object.assign({}, inp.state || {});
    const grid = quarterGrid(day, tz);
    const nextGrid = quarterGrid(addDays(day, 1), tz);
    const byTs = new Map();
    for (const r of inp.rows || []) { const t = Date.parse(r.ts_utc); if (Number.isFinite(t)) byTs.set(t, r); }

    const acc = {};
    const all = REFERENCES.concat(strategies);
    for (const s of all) acc[s] = { strategy: s, day, energy_cost_ct: 0, import_kwh: 0, export_kwh: 0, charge_kwh: 0, discharge_kwh: 0, wear_ct: 0, quarters: 0, skipped: 0, approx: 0 };

    // measured energy at the start of the day: the first usable row's stored energy before its own quarter
    const firstRow = grid.map(t => byTs.get(t)).find(r => r && num(r.bat_energy_kwh) !== null);
    let measuredStart = null;
    if (firstRow) {
        const cfg = configAt(cfgRows, String(firstRow.ts_utc));
        const lim = limits(cfg, firstRow);
        const rr = Math.sqrt(lim.eta);
        measuredStart = Math.max(0, num(firstRow.bat_energy_kwh) - (num(firstRow.bat_charge_kwh) || 0) * rr + (num(firstRow.bat_discharge_kwh) || 0) / rr);
    }
    const E = {}, E0 = {};
    E['Werkelijk (model)'] = measuredStart !== null ? measuredStart : 0;     // reset daily: the model check per day
    for (const s of strategies) E[s] = state[s] !== undefined ? state[s] : (measuredStart !== null ? measuredStart : 0);
    // the model can never hold more than the capacity of the first quarter's settings
    const cfgFirst = configAt(cfgRows, isoUtc(grid[0]));
    const limFirst = limits(cfgFirst, firstRow || {});
    for (const s of Object.keys(E)) E[s] = Math.min(limFirst.cap, Math.max(0, E[s]));
    for (const s of Object.keys(E)) E0[s] = E[s];

    const plans = {};
    if (strategies.includes('Price')) plans.Price = planPrice(day, tz, grid, byTs, nextGrid, cfgRows, inp.overrides && inp.overrides.Price);

    // detail per quarter (inp.detail): time, price, measured content and sub-strategy, and per strategy content,
    // sub-strategy, charged and discharged
    const det = inp.detail ? { t: [], price: [], real_e: [], real_sub: [], real_c: [], real_d: [], s: {} } : null;
    if (det) for (const s of ['Werkelijk (model)'].concat(strategies)) det.s[s] = { e: [], sub: [], c: [], d: [] };
    const r3 = (x) => (x === null || x === undefined || !Number.isFinite(x) ? null : Math.round(x * 1000) / 1000);
    let lastMeasuredE = null, priceSum = 0, priceN = 0, lastLim = limFirst;

    grid.forEach((t, i) => {
        const row = byTs.get(t);
        const q = row ? (num(row.quality) || 0) : SKIP_BITS;
        const cfg = row ? configAt(cfgRows, String(row.ts_utc)) : null;
        const skip = !row || (q & SKIP_BITS) || !cfg;
        if (det) {
            det.t.push(t); det.price.push(row ? r3(num(row.price_import)) : null);
            det.real_e.push(row ? r3(num(row.bat_energy_kwh)) : null); det.real_sub.push(row ? String(row.sub_strategy || '') : '');
            det.real_c.push(row ? r3(num(row.bat_charge_kwh)) : null); det.real_d.push(row ? r3(num(row.bat_discharge_kwh)) : null);
        }
        if (row && num(row.bat_energy_kwh) !== null) lastMeasuredE = num(row.bat_energy_kwh);
        if (skip) {
            for (const s of all) acc[s].skipped++;
            if (det) for (const s of Object.keys(det.s)) { det.s[s].e.push(r3(E[s])); det.s[s].sub.push(''); det.s[s].c.push(null); det.s[s].d.push(null); }
            return;
        }
        const lim = limits(cfg, row);
        lastLim = lim;
        const home = num(row.home_kwh) || 0, pv = num(row.pv_kwh) || 0;
        const net = home - pv;
        const pi = num(row.price_import), pe = num(row.price_export) !== null ? num(row.price_export) : pi;
        priceSum += pi; priceN++;
        const book = (s, imp, exp, c, d, approx) => {
            const a = acc[s];
            a.import_kwh += imp; a.export_kwh += exp; a.charge_kwh += c; a.discharge_kwh += d;
            a.wear_ct += d * lim.wear; a.energy_cost_ct += imp * pi - exp * pe + d * lim.wear;
            a.quarters++; if (approx) a.approx++;
        };
        const keep = (s, sub, st) => { if (det && det.s[s]) { det.s[s].e.push(r3(st.E)); det.s[s].sub.push(sub); det.s[s].c.push(r3(st.c)); det.s[s].d.push(r3(st.d)); } };
        // references
        book('Werkelijk', num(row.grid_import_kwh) || 0, num(row.grid_export_kwh) || 0, num(row.bat_charge_kwh) || 0, num(row.bat_discharge_kwh) || 0, false);
        book('Zonder batterij', Math.max(0, net), Math.max(0, -net), 0, 0, false);
        const subReal = String(row.sub_strategy || '');
        const sm = quarterStep(subReal, E['Werkelijk (model)'], net, lim, num(row.power_setpoint_w));
        E['Werkelijk (model)'] = sm.E;
        book('Werkelijk (model)', sm.imp, sm.exp, sm.c, sm.d, sm.approx);
        keep('Werkelijk (model)', subReal, sm);
        // planners
        for (const s of strategies) {
            let sub;
            if (s === 'Price') {
                const p = plans.Price;
                sub = p.fixed ? p.fixed[i] : (p.at ? p.at(i, E[s]) : null);
            } else if (s === 'Schedule') {
                sub = S.schedulePeriod(scheduleConfig(cfg), localSeconds(t, tz)).strat;
            }
            sub = applyGuard(sub || '', row, cfg);
            const st = quarterStep(sub, E[s], net, lim, null);
            E[s] = st.E;
            book(s, st.imp, st.exp, st.c, st.d, st.approx);
            keep(s, sub, st);
        }
    });
    for (const s of strategies) state[s] = E[s];

    // Energy left in the battery: what was charged and is still stored at the end of the day is worth something
    // (and what came out of the start content cost something). The change in stored energy is valued at the day's
    // average buy price, times sqrt(efficiency) for the AC side, the same way for every strategy, so a run that ends
    // with a full battery is not counted as more expensive.
    const pRef = priceN ? priceSum / priceN : 0;
    const rEta = Math.sqrt(lastLim.eta);
    const delta = {
        'Werkelijk': measuredStart !== null && lastMeasuredE !== null ? lastMeasuredE - measuredStart : 0,
        'Zonder batterij': 0,
    };
    for (const s of ['Werkelijk (model)'].concat(strategies)) delta[s] = E[s] - E0[s];

    const round = (x, n) => Math.round(x * 10 ** n) / 10 ** n;
    const results = all.map(s => {
        const a = acc[s];
        const d = a.quarters ? delta[s] : 0;
        const value = d * rEta * pRef;
        return Object.assign({}, a, { energy_cost_ct: round(a.energy_cost_ct, 2), import_kwh: round(a.import_kwh, 3), export_kwh: round(a.export_kwh, 3),
            charge_kwh: round(a.charge_kwh, 3), discharge_kwh: round(a.discharge_kwh, 3), wear_ct: round(a.wear_ct, 2),
            stored_delta_kwh: round(d, 3), stored_value_ct: round(value, 2), cost_ct: round(a.energy_cost_ct - value, 2) });
    });
    const none = results.find(r => r.strategy === 'Zonder batterij');
    for (const r of results) {
        r.saving_vs_none_ct = round(none.cost_ct - r.cost_ct, 2);
        r.quality_share = grid.length ? round(r.quarters / grid.length, 3) : 0;
    }
    const out = { results, state, measuredStart, quarters: grid.length };
    if (det) {
        det.model = { capacity_kwh: round(limFirst.cap, 2), max_charge_w: Math.round(limFirst.chMax * 4000), max_discharge_w: Math.round(limFirst.disMax * 4000),
                      rte_pct: Math.round(limFirst.eta * 100), measured_start_kwh: measuredStart === null ? null : round(measuredStart, 2),
                      start_kwh: Object.fromEntries(Object.keys(E0).map(k => [k, round(E0[k], 2)])), price_ref_ct: round(pRef, 2),
                      import_limit_kw: limFirst.impQ === null ? null : round(limFirst.impQ * 4, 2), cfg_from: cfgFirst ? cfgFirst.valid_from_utc : null };
        out.detail = det;
    }
    return out;
}

// ---- strategies asked for --------------------------------------------------------------------------------------------
function parseStrategies(text) {
    const want = String(text || '').split(/[,;]+/).map(s => s.trim().toLowerCase()).filter(Boolean);
    const out = PLANNERS.filter(p => want.length === 0 || want.includes(p.toLowerCase()) ||
        (p === 'Price' && want.includes('dynamic')) || (p === 'Schedule' && want.includes('timed')));
    return out.length ? out : PLANNERS.slice();
}

// ---- SQL -------------------------------------------------------------------------------------------------------------
function sqlEsc(v, mysql) {
    if (v === null || v === undefined) return 'NULL';
    if (typeof v === 'boolean') return v ? '1' : '0';
    if (typeof v === 'number') return Number.isFinite(v) ? String(v) : 'NULL';
    let s = (typeof v === 'object') ? JSON.stringify(v) : String(v);
    if (mysql) s = s.replace(/\\/g, '\\\\');
    return "'" + s.replace(/'/g, "''") + "'";
}
const RUN_COLS = ['run_id', 'started_utc', 'finished_utc', 'period_from', 'period_to', 'strategies', 'params', 'status',
                  'message', 'model_error_pct', 'quarters_used', 'quarters_skipped'];
const RESULT_COLS = ['run_id', 'strategy', 'day', 'cost_ct', 'import_kwh', 'export_kwh', 'charge_kwh', 'discharge_kwh',
                     'wear_ct', 'saving_vs_none_ct', 'quality_share', 'quarters', 'approx_quarters',
                     'energy_cost_ct', 'stored_delta_kwh', 'stored_value_ct'];
// columns added after the first v2.0 build: 'Create tables' (tab HBC+ History) adds them to an existing table
const RESULT_COLS_ADDED = [['energy_cost_ct', 'DOUBLE'], ['stored_delta_kwh', 'DOUBLE'], ['stored_value_ct', 'DOUBLE']];
function sqlCreate(mysql) {
    const T = mysql ? 'VARCHAR(255)' : 'TEXT';
    return [
        'CREATE TABLE IF NOT EXISTS hbc_replay_run (run_id VARCHAR(25) NOT NULL PRIMARY KEY, started_utc VARCHAR(25), finished_utc VARCHAR(25), period_from VARCHAR(10), period_to VARCHAR(10), strategies VARCHAR(255), params TEXT, status VARCHAR(16), message ' + T + ', model_error_pct DOUBLE, quarters_used INTEGER, quarters_skipped INTEGER)',
        'CREATE TABLE IF NOT EXISTS hbc_replay_result (run_id VARCHAR(25) NOT NULL, strategy VARCHAR(32) NOT NULL, day VARCHAR(10) NOT NULL, cost_ct DOUBLE, import_kwh DOUBLE, export_kwh DOUBLE, charge_kwh DOUBLE, discharge_kwh DOUBLE, wear_ct DOUBLE, saving_vs_none_ct DOUBLE, quality_share DOUBLE, quarters INTEGER, approx_quarters INTEGER, energy_cost_ct DOUBLE, stored_delta_kwh DOUBLE, stored_value_ct DOUBLE, PRIMARY KEY (run_id, strategy, day))',
    ];
}
function sqlRun(run, mysql) {
    return `REPLACE INTO hbc_replay_run (${RUN_COLS.join(', ')}) VALUES (${RUN_COLS.map(c => sqlEsc(run[c], mysql)).join(', ')})`;
}
function sqlResults(runId, results, mysql) {
    if (!results.length) return null;
    const vals = results.map(r => '(' + RESULT_COLS.map(c => sqlEsc(c === 'run_id' ? runId : c === 'approx_quarters' ? r.approx : r[c], mysql)).join(', ') + ')');
    return `REPLACE INTO hbc_replay_result (${RESULT_COLS.join(', ')}) VALUES ${vals.join(', ')}`;
}
function sqlDayRows(day, tz) {
    const a = isoUtc(localMidnight(day, tz)), b = isoUtc(localMidnight(addDays(day, 2), tz));
    return `SELECT * FROM hbc_history_quarter WHERE ts_utc >= '${a}' AND ts_utc < '${b}' ORDER BY ts_utc`;
}

// ---- totals for the dashboard -----------------------------------------------------------------------------------------
// summary of all day results: per strategy the totals, and per month; model_error_pct = (model - measured) / |measured|
function summarize(dayResults) {
    const tot = {}, months = {};
    const add = (o, r) => {
        o.cost_ct = (o.cost_ct || 0) + r.cost_ct; o.saving_vs_none_ct = (o.saving_vs_none_ct || 0) + r.saving_vs_none_ct;
        o.import_kwh = (o.import_kwh || 0) + r.import_kwh; o.export_kwh = (o.export_kwh || 0) + r.export_kwh;
        o.charge_kwh = (o.charge_kwh || 0) + r.charge_kwh; o.discharge_kwh = (o.discharge_kwh || 0) + r.discharge_kwh;
        o.energy_cost_ct = (o.energy_cost_ct || 0) + (r.energy_cost_ct || 0); o.stored_value_ct = (o.stored_value_ct || 0) + (r.stored_value_ct || 0);
        o.stored_delta_kwh = (o.stored_delta_kwh || 0) + (r.stored_delta_kwh || 0);
        o.quarters = (o.quarters || 0) + r.quarters; o.days = (o.days || 0) + 1;
    };
    for (const r of dayResults) {
        add(tot[r.strategy] = tot[r.strategy] || { strategy: r.strategy }, r);
        const m = r.day.slice(0, 7);
        months[m] = months[m] || {};
        add(months[m][r.strategy] = months[m][r.strategy] || { strategy: r.strategy }, r);
    }
    const err = (o) => (o['Werkelijk'] && o['Werkelijk (model)'] && Math.abs(o['Werkelijk'].cost_ct) > 1e-9)
        ? Math.round((o['Werkelijk (model)'].cost_ct - o['Werkelijk'].cost_ct) / Math.abs(o['Werkelijk'].cost_ct) * 1000) / 10 : null;
    const r2 = (o) => { for (const k of ['cost_ct', 'saving_vs_none_ct', 'energy_cost_ct', 'stored_value_ct']) o[k] = Math.round(o[k]); for (const k of ['import_kwh', 'export_kwh', 'charge_kwh', 'discharge_kwh', 'stored_delta_kwh']) o[k] = Math.round(o[k] * 10) / 10; return o; };
    return {
        totals: Object.values(tot).map(r2),
        months: Object.keys(months).sort().map(m => ({ month: m, model_error_pct: err(months[m]), strategies: Object.values(months[m]).map(r2) })),
        model_error_pct: err(tot),
    };
}

module.exports = {
    REFERENCES, PLANNERS, SKIP_BITS, DEFAULT_RTE,
    tzOffsetMs, localMidnight, localDate, localSeconds, addDays, isoUtc, daysBetween,
    configAt, priceSettings, scheduleConfig, applyGuard, limits, quarterStep, KNOWN_SUBS,
    quarterGrid, replayDay, parseStrategies, summarize,
    sqlEsc, sqlCreate, sqlRun, sqlResults, sqlDayRows, RUN_COLS, RESULT_COLS, RESULT_COLS_ADDED,
};
