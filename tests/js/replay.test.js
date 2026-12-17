// HBC+ v2.0 replay tests (bouwstap 2): the quarter model and one replayed day on generated history.
// Run: node --test tests/js/*.test.js
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const R = require('../../lib/hbc_replay.js');

const TZ = 'Europe/Amsterdam';
const close = (a, b, eps, what) => assert.ok(Math.abs(a - b) <= eps, `${what}: ${a} vs ${b}`);
const CFG = {
    valid_from_utc: '2026-01-01T00:00:00Z', bat_capacity_kwh: 10, bat_max_charge_w: 2500, bat_max_discharge_w: 2500,
    rte_pct: 81, wear_cost_ct_kwh: 2, export_capacity_kw: 0, contract_name: 'Grid Clock / test', price_guard_mode: 'Off',
    price_use_efficiency: 0, price_use_load_forecast: 0,
    strategy_params: JSON.stringify({ dynamic_threshold_delta: '5.0', dynamic_cheapest_hrs: '3.0', dynamic_expensive_hrs: '3.0',
        dynamic_cheapest: 'Charge', dynamic_expensive: 'Self-consumption', dynamic_default: 'Charge PV',
        timed_strat_0: 'Self-consumption', timed_period_a1: '02:00:00', timed_period_a2: '05:00:00', timed_strat_a: 'Charge',
        timed_has_period_b: 'off', timed_has_period_c: 'off', timed_has_period_d: 'off', timed_has_period_e: 'off' }),
};
const LIM = R.limits(CFG, {});

test('time zone: day grid has 96 quarters, 92 and 100 on the DST days', () => {
    assert.strictEqual(R.quarterGrid('2026-06-01', TZ).length, 96);
    assert.strictEqual(R.quarterGrid('2026-03-29', TZ).length, 92);
    assert.strictEqual(R.quarterGrid('2026-10-25', TZ).length, 100);
    assert.strictEqual(R.isoUtc(R.localMidnight('2026-06-01', TZ)), '2026-05-31T22:00:00Z');
    assert.strictEqual(R.localSeconds(Date.UTC(2026, 0, 1, 12, 0), TZ), 13 * 3600);
});

test('quarter model: bounds, efficiency and energy balance', () => {
    const r = Math.sqrt(0.81);
    let s = R.quarterStep('Charge', 0, 0.2, LIM, null);
    close(s.c, 0.625, 1e-9, 'Charge at max power'); close(s.E, 0.625 * r, 1e-9, 'stored'); close(s.imp, 0.825, 1e-9, 'import');
    s = R.quarterStep('Charge', 9.9, 0, LIM, null);
    close(s.E, 10, 1e-9, 'never above capacity');
    s = R.quarterStep('Charge', 0, 0, LIM, 1000);
    close(s.c, 0.25, 1e-9, 'setpoint 1000 W');
    s = R.quarterStep('Sell', 0.1, -0.3, LIM, null);
    close(s.d, 0.1 * r, 1e-9, 'Sell limited by content'); close(s.E, 0, 1e-9, 'empty');
    s = R.quarterStep('Self-consumption', 5, 0.4, LIM, null);
    close(s.d, 0.4, 1e-9, 'covers demand'); close(s.imp, 0, 1e-9, 'no import');
    s = R.quarterStep('Self-consumption', 5, -0.8, LIM, null);
    close(s.c, 0.625, 1e-9, 'surplus capped by power'); close(s.exp, 0.175, 1e-9, 'rest exported');
    s = R.quarterStep('Zero import', 5, -0.8, LIM, null);
    close(s.c, 0, 1e-9, 'Zero import does not charge'); close(s.exp, 0.8, 1e-9, 'surplus exported');
    s = R.quarterStep('Standby / peak shave', 5, 1.5, Object.assign({}, LIM, { impQ: 1 }), null);
    close(s.d, 0.5, 1e-9, 'shaves above the import limit');
    s = R.quarterStep('Charge', 0, 0.9, Object.assign({}, LIM, { impQ: 1 }), null);
    close(s.c, 0.1, 1e-9, 'Charge inside the import limit');
    s = R.quarterStep('Full stop', 5, 0.4, LIM, null);
    assert.strictEqual(s.c + s.d, 0); close(s.imp, 0.4, 1e-9, 'Full stop imports');
    assert.strictEqual(R.quarterStep('Unknown', 5, 0.4, LIM, null).approx, true);
    for (const sub of R.KNOWN_SUBS) for (const net of [-1.2, -0.1, 0, 0.3, 1.4]) for (const E of [0, 3, 10]) {
        const q = R.quarterStep(sub, E, net, LIM, null);
        close(q.imp - q.exp, net + q.c - q.d, 1e-9, `${sub} balance`);
        assert.ok(q.E >= 0 && q.E <= 10 && q.c >= 0 && q.d >= 0 && !(q.c > 0 && q.d > 0), `${sub} bounds`);
    }
});

// a generated day whose 'measured' battery follows the quarter model itself
function genDay(day, subs, seed) {
    let s = seed;
    const rnd = () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
    const grid = R.quarterGrid(day, TZ).concat(R.quarterGrid(R.addDays(day, 1), TZ));
    let E = 4;
    return grid.map((t, i) => {
        const h = (i % 96) / 4;
        const home = 0.1 + 0.2 * rnd() + (h > 17 && h < 21 ? 0.3 : 0);
        const pv = Math.max(0, Math.sin((h - 6) / 14 * Math.PI)) * 0.9 * rnd();
        const price = 20 + 10 * Math.sin((h - 9) / 24 * 2 * Math.PI) + rnd() * 3;
        const sub = subs(h);
        const q = R.quarterStep(sub, E, home - pv, LIM, null);
        E = q.E;
        return { ts_utc: R.isoUtc(t), price_import: price, price_export: price - 8, price_known_utc: '2026-01-01T12:00:00Z',
            grid_import_kwh: q.imp, grid_export_kwh: q.exp, home_kwh: home, pv_kwh: pv, load_forecast_kwh: home,
            bat_charge_kwh: q.c, bat_discharge_kwh: q.d, bat_energy_kwh: E, sub_strategy: sub, quality: 0 };
    });
}

test('replayDay: the model reproduces history made by the model, references add up', () => {
    const day = '2026-06-10';
    const rows = genDay(day, (h) => (h < 5 ? 'Charge' : h > 17 ? 'Self-consumption' : 'Charge PV'), 42);
    const out = R.replayDay({ day, tz: TZ, rows, cfgRows: [CFG], strategies: ['Price', 'Schedule'], state: {} });
    const by = Object.fromEntries(out.results.map(r => [r.strategy, r]));
    assert.deepStrictEqual(Object.keys(by).sort(), ['Price', 'Schedule', 'Werkelijk', 'Werkelijk (model)', 'Zonder batterij']);
    close(by['Werkelijk (model)'].cost_ct, by['Werkelijk'].cost_ct, 0.05, 'model check');
    close(by['Werkelijk (model)'].charge_kwh, by['Werkelijk'].charge_kwh, 0.002, 'model charge');
    const dayRows = rows.filter(r => R.localDate(Date.parse(r.ts_utc), TZ) === day);
    const none = dayRows.reduce((a, r) => a + Math.max(0, r.home_kwh - r.pv_kwh) * r.price_import - Math.max(0, r.pv_kwh - r.home_kwh) * r.price_export, 0);
    close(by['Zonder batterij'].cost_ct, none, 0.05, 'no battery = net x price');
    assert.strictEqual(by.Price.quarters, 96); assert.strictEqual(by.Price.quality_share, 1);
    assert.ok(by.Price.charge_kwh > 0 && by.Schedule.charge_kwh > 0, 'planners use the battery');
    assert.ok(out.state.Price >= 0 && out.state.Price <= 10);
    close(by.Werkelijk.saving_vs_none_ct, by['Zonder batterij'].cost_ct - by.Werkelijk.cost_ct, 1e-6, 'saving');
});

test('replayDay: Schedule follows the period, unusable quarters are skipped', () => {
    const day = '2026-06-11';
    const rows = genDay(day, () => 'Full stop', 7);
    rows[10].quality = 2; rows.splice(20, 1);
    const p = JSON.parse(CFG.strategy_params); p.timed_strat_0 = 'Full stop';
    const cfg = Object.assign({}, CFG, { strategy_params: JSON.stringify(p) });
    const out = R.replayDay({ day, tz: TZ, rows, cfgRows: [cfg], strategies: ['Schedule'], state: { Schedule: 0 } });
    const sch = out.results.find(r => r.strategy === 'Schedule');
    assert.strictEqual(sch.skipped, 2); assert.strictEqual(sch.quarters, 94);
    // period A 02:00-05:00 = 12 quarters at 625 Wh, one of them (02:30, quality 2) skipped; outside it Full stop
    close(sch.charge_kwh, 0.625 * 11, 1e-6, 'charges only in period A');
    assert.strictEqual(sch.discharge_kwh, 0);
});

test('replayDay: Price with the load forecast, price guard and parse helpers', () => {
    const day = '2026-06-12';
    const rows = genDay(day, () => 'Self-consumption', 9);
    const cfg = Object.assign({}, CFG, { price_use_load_forecast: 1, price_guard_mode: 'On', price_guard_import_ct: 0, price_guard_export_ct: 0 });
    rows[50].price_import = -5; rows[50].price_export = -13;
    const out = R.replayDay({ day, tz: TZ, rows, cfgRows: [cfg], strategies: ['Price'], state: {} });
    const p = out.results.find(r => r.strategy === 'Price');
    assert.strictEqual(p.quarters, 96);
    assert.deepStrictEqual(R.parseStrategies(''), ['Price', 'Schedule']);
    assert.deepStrictEqual(R.parseStrategies('timed'), ['Schedule']);
    assert.match(R.sqlResults('r1', out.results, false), /^REPLACE INTO hbc_replay_result \(run_id, strategy, day,/);
    assert.strictEqual(R.sqlEsc("it's", false), "'it''s'");
    const sum = R.summarize(out.results.concat(out.results.map(r => Object.assign({}, r, { day: '2026-07-01' }))));
    assert.strictEqual(sum.months.length, 2);
    assert.ok(Array.isArray(sum.totals) && sum.totals.find(t => t.strategy === 'Price').days === 2);
});

test('configAt picks the settings in force', () => {
    const rows = [{ valid_from_utc: '2026-01-01T00:00:00Z', a: 1 }, { valid_from_utc: '2026-02-01T00:00:00Z', a: 2 }];
    assert.strictEqual(R.configAt(rows, '2026-01-15T00:00:00Z').a, 1);
    assert.strictEqual(R.configAt(rows, '2026-02-01T00:00:00Z').a, 2);
    assert.strictEqual(R.configAt(rows, '2025-12-01T00:00:00Z').a, 1);
});

test('replayDay: energy left in the battery is valued, the same way for every strategy', () => {
    const day = '2026-06-13';
    // history: charge at night, then idle, so the battery ends the day fuller than it began
    const rows = genDay(day, (h) => (h < 3 ? 'Charge' : 'Full stop'), 21);
    const out = R.replayDay({ day, tz: TZ, rows, cfgRows: [CFG], strategies: ['Schedule'], state: {} });
    const by = Object.fromEntries(out.results.map(r => [r.strategy, r]));
    const w = by.Werkelijk;
    assert.ok(w.stored_delta_kwh > 3, `stored more at the end: ${w.stored_delta_kwh}`);
    assert.ok(w.stored_value_ct > 0);
    close(w.cost_ct, w.energy_cost_ct - w.stored_value_ct, 0.011, 'cost = energy cost - value of the stored energy');
    close(by['Werkelijk (model)'].stored_delta_kwh, w.stored_delta_kwh, 0.01, 'model ends where the measurement ends');
    assert.strictEqual(by['Zonder batterij'].stored_value_ct, 0);
    // without the valuation the battery day would look more expensive than no battery
    assert.ok(w.energy_cost_ct > by['Zonder batterij'].energy_cost_ct && w.cost_ct < w.energy_cost_ct);
});

test('replayDay: detail per quarter for one day', () => {
    const day = '2026-06-14';
    const rows = genDay(day, (h) => (h < 4 ? 'Charge' : 'Self-consumption'), 5);
    const out = R.replayDay({ day, tz: TZ, rows, cfgRows: [CFG], strategies: ['Price', 'Schedule'], state: {}, detail: true });
    const d = out.detail;
    assert.strictEqual(d.t.length, 96);
    for (const s of ['Werkelijk (model)', 'Price', 'Schedule']) assert.strictEqual(d.s[s].e.length, 96, s);
    assert.strictEqual(d.real_sub[0], 'Charge');
    assert.strictEqual(d.model.capacity_kwh, 10);
    assert.strictEqual(d.model.max_charge_w, 2500);
    assert.ok(d.model.measured_start_kwh !== null);
    close(d.s['Werkelijk (model)'].e[95], d.real_e[95], 0.01, 'model content follows the measured content');
});
