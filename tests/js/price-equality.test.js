// HBC+ v2.0 equality test (bouwstap 1): 'Determine price strategy' calling hbc_lib.priceMarks must give exactly what
// the node gave before the move to the library (tests/js/fixtures/determine-price-v2.0-before-lib.js), on
// generated prices and settings: the msg, flow context, node status and log lines are compared.
// Run: node --test tests/js/*.test.js
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { runFunction } = require('./nodered-sim');
const lib = require('../../lib/hbc_strategy.js');
const { nodeFunc } = require('./flow-helpers');

const OLD = fs.readFileSync(path.join(__dirname, 'fixtures', 'determine-price-v2.0-before-lib.js'), 'utf8');
const NEW = nodeFunc('02 strategy-price (HBC+).json', '730def7acd7aed8c');

function rng(seed) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

function scenario(seed) {
    const r = rng(seed);
    const pick = (a) => a[Math.floor(r() * a.length)];
    const quarter = r() < 0.7;
    const days = r() < 0.6 ? 2 : 1;
    const dp = (quarter ? 96 : 24) * days;
    const d0 = new Date(2026, 11, 1 + Math.floor(r() * 28), 0, 0, 0);
    const list = [], sell = [], market = [];
    for (let i = 0; i < dp; i++) {
        const h = (i / (quarter ? 4 : 1)) % 24;
        const base = 20 + 12 * Math.sin((h - 7) / 24 * 2 * Math.PI) + (r() - 0.5) * 10 + (r() < 0.05 ? -25 : 0);
        list.push(Math.round(base * 100) / 100);
        sell.push(r() < 0.5 ? Math.round((base - 4 - r() * 6) * 100) / 100 : Math.round(base * 100) / 100);
        market.push(Math.round((base - 15) * 100) / 100);
    }
    const nowMs = d0.getTime() + Math.floor(r() * days * 86400000);
    const dataAll = { list, start: d0.toISOString(), hours: 24 * days, datapoints: dp };
    if (r() < 0.7) dataAll.sell = sell;
    if (r() < 0.5) dataAll.market = market;
    // sources without sell prices: null for every interval (Price split), or for some
    if (dataAll.sell && r() < 0.4) { const all = r() < 0.6; dataAll.sell = sell.map(v => (all || r() < 0.3) ? null : v); }
    const strategies = ['Charge', 'Sell', 'Self-consumption', 'Charge PV', 'Zero import', 'Standby / peak shave'];
    const dynamic = {
        min_delta_cents: pick([0, 3, 5, 8, 12, '7', undefined]),
        cheapest_hrs: pick([0, 1, 2, 3.5, 4, undefined]),
        expensive_hrs: pick([0, 1, 2, 3, 6, undefined]),
        strategy_expensive: pick([...strategies, undefined]),
        strategy_cheapest: pick(['Charge', 'Charge', 'Charge PV', undefined]),
        strategy_default: pick([...strategies, undefined]),
        data_all: dataAll,
    };
    if (r() < 0.2) dynamic.stale = true;
    const states = {};
    const s = (id, state, attributes) => { states[id] = { state: String(state), attributes: attributes || {} }; };
    s('input_boolean.house_battery_dynamic_use_efficiency', r() < 0.5 ? 'on' : 'off');
    s('sensor.hbc_round_trip_efficiency', pick([85, 92.5, 40, 'unknown']));
    if (r() < 0.2) s('switch.batterijplan_live', 'on');
    if (r() < 0.2) { s('input_select.hbc_control_mode', 'External'); s('input_select.hbc_external_controller', pick(['Batterijplan', 'HELIOS'])); }
    s('input_boolean.house_battery_dynamic_use_load_forecast', r() < 0.6 ? 'on' : 'off');
    const prof = () => Array.from({ length: 96 }, (_, q) => Math.round(300 + 900 * Math.max(0, Math.sin((q / 4 - 6) / 24 * 2 * Math.PI)) + r() * 200));
    if (r() < 0.85) s('sensor.hbc_load_profile', 'ok', { wd: prof(), we: prof(), n_wd: pick([6 * 96, 7 * 96, 20 * 96]), n_we: pick([3 * 96, 4 * 96, 9 * 96]) });
    s('input_number.house_battery_total_max_charge_power', pick([0, 2500, 5000]));
    s('input_number.house_battery_load_forecast_margin', pick([15, 0, 70, 'unknown']));
    s('input_number.house_battery_total_available_energy', pick([0, 1.2, 4.8, 'unknown']));
    s('binary_sensor.workday_sensor', pick(['on', 'off']));
    return { msg: { dynamic, payload: 'tick' }, states, nowMs };
}

function run(code, sc) {
    const msg = JSON.parse(JSON.stringify(sc.msg));
    const globals = { homeassistant: { homeAssistant: { states: sc.states } }, hbc_lib: lib };
    const res = runFunction(code, { msg, globals, nowMs: sc.nowMs });
    return JSON.parse(JSON.stringify({ out: res.out, flowSet: res.rec.flowSet, status: res.rec.status, log: res.rec.log, error: res.rec.error }));
}

// The options of v1.4.1 the v2.0 fixture does not know: both must say they were not used, then they are left out.
function dropUnused(x) {
    if (!x || typeof x !== 'object') return;
    for (const k of ['regular_added', 'save_energy']) if (k in x) { assert.strictEqual(x[k].used, false); delete x[k]; }
    Object.values(x).forEach(dropUnused);
}

test('Determine price strategy: library version equals the v2.0 node on 3000 generated cases', () => {
    let marked = 0;
    for (let seed = 1; seed <= 3000; seed++) {
        const sc = scenario(seed);
        const a = run(OLD, sc), b = run(NEW, sc);
        dropUnused(b);   // the v1.4.1 options, off here: the node only adds that they were not used
        assert.deepStrictEqual(b, a, `seed ${seed} differs`);
        marked += (a.out && a.out.dynamic && a.out.dynamic.data_all.list_marked || []).filter(x => x.mark).length;
    }
    assert.ok(marked > 1000, 'the generated cases mark intervals');
});

test('Determine price strategy: empty price list falls back to the baseline strategy', () => {
    const sc = scenario(7);
    sc.msg.dynamic.data_all = { list: [] };
    assert.deepStrictEqual(run(NEW, sc), run(OLD, sc));
});

test('Determine price strategy: without the HBC+ Library tab it runs the baseline strategy and says why', () => {
    const sc = scenario(11);
    const res = runFunction(NEW, { msg: JSON.parse(JSON.stringify(sc.msg)), globals: { homeassistant: { a: { states: sc.states } } }, nowMs: sc.nowMs });
    const base = sc.msg.dynamic.strategy_default || 'Charge PV';
    assert.strictEqual(res.out.dynamic.strategy, base);
    assert.match(res.rec.status[res.rec.status.length - 1].text, /HBC\+ Library missing/);
    assert.strictEqual(res.rec.error.length, 1);
});

test('priceMarks: an unknown sell price stays unknown in the marks and counts as the buy price', () => {
    const d0 = new Date(2027, 0, 5);
    const list = Array.from({ length: 24 }, (_, h) => (h < 4 ? 5 : h > 17 && h < 21 ? 40 : 20));
    const go = (sell) => lib.priceMarks({ minDeltaCents: 5, dataAll: { list, sell, start: d0.toISOString(), hours: 24, datapoints: 24 },
        strategy: { HIGH: 'Sell', LOW: 'Charge', NEUTRAL: 'Self-consumption' }, nowMs: d0.getTime() });
    const unknown = go(list.map(() => null)), copy = go(list.slice());
    assert.ok(unknown.intervals.every(iv => iv.sell === null && iv.neg !== 'export'));
    assert.deepStrictEqual(unknown.intervals.map(iv => iv.mark), copy.intervals.map(iv => iv.mark));
    assert.strictEqual(unknown.avgNetSpread, copy.avgNetSpread);
    assert.ok(unknown.intervals.some(iv => iv.mark === 'high'));
});

test('Determine price strategy: with "add regular quarters" and "save energy" it equals the v1.4.1 node on 3000 generated cases', () => {
    const V141 = fs.readFileSync(path.join(__dirname, 'fixtures', 'determine-price-v1.4.1.js'), 'utf8');
    let added = 0, saved = 0;
    for (let seed = 1; seed <= 3000; seed++) {
        const sc = scenario(seed), r = rng(seed + 100000);
        // v1.4.1 has no null sell prices (Price split leaves the list out): not what is compared here
        if (sc.msg.dynamic.data_all.sell && sc.msg.dynamic.data_all.sell.some(v => v === null)) delete sc.msg.dynamic.data_all.sell;
        const on = (id, p) => { sc.states[id] = { state: r() < p ? 'on' : 'off', attributes: {} }; };
        on('input_boolean.house_battery_dynamic_add_regular', 0.7);
        on('input_boolean.house_battery_dynamic_save_energy', 0.7);
        const n = (id, a) => { sc.states[id] = { state: String(a[Math.floor(r() * a.length)]), attributes: {} }; };
        n('input_number.house_battery_total_max_available_energy', [4.8, 9.6, 14.4]);
        n('input_number.house_battery_total_max_discharge_power', [800, 2500, 5000]);
        n('sensor.hbc_home_power', [150, 600, 'unknown']);
        on('input_boolean.house_battery_control_has_power_limit_import', 0.2);
        n('input_number.house_battery_control_power_limit_import', [1500, 4000]);
        if (r() < 0.8) Object.assign(sc.msg.dynamic, { strategy_cheapest: 'Charge', strategy_expensive: 'Self-consumption' });
        const a = run(V141, sc), b = run(NEW, sc);
        assert.deepStrictEqual(b, a, `seed ${seed} differs`);
        const d = a.out && a.out.dynamic && a.out.dynamic.data_all || {};
        added += d.regular_added && d.regular_added.added_total > 0 ? 1 : 0;
        saved += d.save_energy && d.save_energy.used ? 1 : 0;
    }
    assert.ok(added > 50 && saved > 50, `the generated cases use both options (${added}, ${saved})`);
});
