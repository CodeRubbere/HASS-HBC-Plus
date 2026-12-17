// HBC+ v2.0 replay end to end (bouwstap 3): the generated library node (tab HBC+ Library) and the node 'Replay engine'
// (tab HBC+ Replay) run against an SQLite database made with the same CREATE TABLE statements as the tab HBC+ History,
// answering like 'Pick database' + 'HBC history DB (SQLite)' through the link call. Needs node:sqlite (Node 22.5+);
// skipped without it. Run: node --test tests/js/*.test.js
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { nodeById } = require('./flow-helpers');
const R = require('../../lib/hbc_replay.js');

let sqlite = null;
try { sqlite = require('node:sqlite'); } catch (e) { sqlite = null; }

function loadLibFromFlow() {
    const n = nodeById('03 library (HBC+).json', 'hbclibfun0000001');
    const g = {};
    const global = { get: (k) => g[k], set: (k, v) => { g[k] = v; } };
    new Function('global', 'node', 'context', 'env', n.initialize)(global, { status() {} }, { get() {}, set() {} }, { get() {} });
    return g.hbc_lib;
}

function createStatements() {
    // the CREATE TABLE statements of 'Create tables' (tab HBC+ History), evaluated as the node does
    const n = nodeById('03 history (HBC+).json', 'hbchistcrt0000001');
    let out = null;
    const states = { 'sensor.hbc_history_backend': { state: 'SQLite' } };
    const g = { homeassistant: { a: { states } } };
    new Function('msg', 'global', 'flow', 'node', n.func.replace(/return \[out\];\s*$/, 'globalThis.__out = out; return null;'))(
        {}, { get: (k) => g[k] }, { set() {} }, { status() {} });
    out = globalThis.__out;
    return out.filter(m => /^CREATE TABLE/.test(m.topic)).map(m => m.topic);
}

// the engine in a small Node-RED sandbox; its first output goes to the 'database'
function harness(db, lib) {
    const eng = nodeById('03 replay (HBC+).json', 'hbcrpleng0000001');
    const ctx = {};
    const statuses = [];
    const days = [];
    let resolveDone;
    const done = new Promise((r) => { resolveDone = r; });
    const node = {
        status() {},
        send(out) {
            const [q, st, dayOut] = out;
            if (st) { statuses.push(st.payload); if (['done', 'error', 'stopped'].includes(st.payload.state)) setTimeout(resolveDone, 20); }
            if (dayOut) { days.push(dayOut.payload); if (['done', 'error'].includes(dayOut.payload.state)) setTimeout(resolveDone, 20); }
            if (q) setTimeout(() => {                    // 'Pick database' -> 'HBC history DB (SQLite)' -> 'Replay answers'
                if (q.hbc_kind === 'replay_read') q.payload = db.prepare(q.topic).all().map(r => Object.assign({}, r));
                else db.exec(q.topic);
                engine(q);
            }, 1);
        },
    };
    const fn = new Function('msg', 'global', 'context', 'node', 'env', eng.func);
    const engine = (msg) => fn(msg, { get: (k) => (k === 'hbc_lib' ? lib : undefined) }, { get: (k) => ctx[k], set: (k, v) => { ctx[k] = v; } }, node, { get() {} });
    return { engine, statuses, days, done };
}

test('Replay engine runs a period end to end on SQLite', { skip: !sqlite && 'node:sqlite not available' }, async () => {
    const db = new sqlite.DatabaseSync(':memory:');
    for (const s of createStatements()) db.exec(s);
    const TZ = 'Europe/Amsterdam';
    // settings row (table B) and three days of quarters (table A) made with the quarter model
    const cfg = { valid_from_utc: '2026-01-01T00:00:00Z', battery_count: 1, bat_capacity_kwh: 5, bat_max_charge_w: 2500, bat_max_discharge_w: 2500,
        rte_pct: 85, wear_cost_ct_kwh: 1.5, contract_name: 'Grid Clock / x', price_guard_mode: 'Off', price_use_efficiency: 0, price_use_load_forecast: 0,
        strategy_params: JSON.stringify({ dynamic_threshold_delta: '4', dynamic_cheapest: 'Charge', dynamic_expensive: 'Self-consumption', dynamic_default: 'Charge PV',
            timed_strat_0: 'Self-consumption', timed_period_a1: '01:00:00', timed_period_a2: '04:00:00', timed_strat_a: 'Charge', timed_has_period_b: 'off' }) };
    const cols = Object.keys(cfg);
    db.prepare(`INSERT INTO hbc_history_config (${cols.join(', ')}) VALUES (${cols.map(() => '?').join(', ')})`).run(...cols.map(c => cfg[c]));
    const lim = R.limits(cfg, {});
    let E = 2.5, seed = 5;
    const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
    const ins = db.prepare('INSERT INTO hbc_history_quarter (ts_utc, price_import, price_export, price_known_utc, grid_import_kwh, grid_export_kwh, home_kwh, pv_kwh, bat_charge_kwh, bat_discharge_kwh, bat_energy_kwh, sub_strategy, quality, load_forecast_kwh) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)');
    for (const day of ['2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05']) {
        R.quarterGrid(day, TZ).forEach((t, i) => {
            const h = i / 4, home = 0.15 + rnd() * 0.2, pv = Math.max(0, Math.sin((h - 8) / 9 * Math.PI)) * 0.4;
            const price = 22 + 9 * Math.sin((h - 10) / 24 * 2 * Math.PI) + rnd() * 2;
            const sub = h < 4 ? 'Charge' : 'Self-consumption';
            const q = R.quarterStep(sub, E, home - pv, lim, null); E = q.E;
            ins.run(R.isoUtc(t), price, price - 7, '2026-01-01T12:00:00Z', q.imp, q.exp, home, pv, q.c, q.d, E, sub, 0, home);
        });
    }
    const lib = loadLibFromFlow();
    assert.ok(lib && lib.replay && typeof lib.priceMarks === 'function', 'library node publishes hbc_lib');

    const { engine, statuses, done } = harness(db, lib);
    engine({ replay: { from: '2026-11-03', to: '2026-11-04', strategies: '', tz: TZ, backend: 'SQLite' } });
    await done;
    const last = statuses[statuses.length - 1];
    assert.strictEqual(last.state, 'done', JSON.stringify(last));
    assert.strictEqual(last.days, 2);
    const run = db.prepare('SELECT * FROM hbc_replay_run').all();
    assert.strictEqual(run.length, 1); assert.strictEqual(run[0].status, 'done');
    assert.ok(Math.abs(run[0].model_error_pct) < 1, `model error ${run[0].model_error_pct} %`);
    const res = db.prepare('SELECT strategy, COUNT(*) AS n, SUM(cost_ct) AS cost FROM hbc_replay_result GROUP BY strategy ORDER BY strategy').all();
    assert.deepStrictEqual(res.map(r => [r.strategy, r.n]), [['Price', 2], ['Schedule', 2], ['Werkelijk', 2], ['Werkelijk (model)', 2], ['Zonder batterij', 2]]);
    const by = Object.fromEntries(res.map(r => [r.strategy, r.cost]));
    assert.ok(by.Price < by['Zonder batterij'], 'Price saves against no battery');
    assert.ok(Math.abs(by['Werkelijk (model)'] - by.Werkelijk) < 0.5, 'model check');
    assert.ok(Array.isArray(last.totals) && last.totals.length === 5 && last.months.length === 1);
    const money = db.prepare('SELECT energy_cost_ct, stored_delta_kwh, stored_value_ct, cost_ct FROM hbc_replay_result').all();
    assert.ok(money.every(r => Math.abs(r.cost_ct - (r.energy_cost_ct - r.stored_value_ct)) < 0.02), 'cost = energy cost - stored value');

    // Show day: one day per quarter
    const h2 = harness(db, lib);
    h2.engine({ replay: { mode: 'day', day: '2026-11-03', strategies: 'Price', tz: TZ, backend: 'SQLite' } });
    await h2.done;
    const dd = h2.days[h2.days.length - 1];
    assert.strictEqual(dd.state, 'done', JSON.stringify(dd).slice(0, 300));
    assert.strictEqual(dd.t.length, 96); assert.strictEqual(dd.series.Price.e.length, 96);
    assert.strictEqual(dd.model.capacity_kwh, 5); assert.strictEqual(dd.model.max_charge_w, 2500);
    assert.ok(Math.abs(dd.series['Werkelijk (model)'].e[95] - dd.real_e[95]) < 0.01, 'model follows the measurement');
});

test('Replay engine: Stop ends the run after the day in progress; no history = error', { skip: !sqlite && 'node:sqlite not available' }, async () => {
    const db = new sqlite.DatabaseSync(':memory:');
    for (const st of createStatements()) db.exec(st);
    db.exec("INSERT INTO hbc_history_config (valid_from_utc, bat_capacity_kwh, bat_max_charge_w, bat_max_discharge_w) VALUES ('2026-01-01T00:00:00Z', 5, 2000, 2000)");
    const lib = loadLibFromFlow();
    let h = harness(db, lib);
    h.engine({ replay: { from: '2026-10-01', to: '2026-10-20', strategies: 'Price', tz: 'Europe/Amsterdam', backend: 'SQLite' } });
    h.engine({ topic: 'input_button.hbc_replay_stop' });
    await h.done;
    let last = h.statuses[h.statuses.length - 1];
    assert.strictEqual(last.state, 'stopped', JSON.stringify(last));
    assert.match(last.message, /stopped after 1 of 20 days/);
    h = harness(db, lib);
    h.engine({ replay: { from: '2026-10-01', to: '2026-10-02', strategies: 'Price', tz: 'Europe/Amsterdam', backend: 'SQLite' } });
    await h.done;
    last = h.statuses[h.statuses.length - 1];
    assert.strictEqual(last.state, 'error'); assert.match(last.message, /no usable quarters/);
    assert.strictEqual(db.prepare("SELECT COUNT(*) AS n FROM hbc_replay_run WHERE status = 'error'").get().n, 1);
});
