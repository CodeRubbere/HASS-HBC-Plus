// HBC+ v2.0 equality test (bouwstap 1): 'Pick period' calling hbc_lib.schedulePeriod must decide exactly as the
// node did before the move to the library (tests/js/fixtures/pick-period-v2.0-before-lib.js).
// Run: node --test tests/js/*.test.js
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { runFunction } = require('./nodered-sim');
const lib = require('../../lib/hbc_strategy.js');
const { nodeFunc } = require('./flow-helpers');

const OLD = fs.readFileSync(path.join(__dirname, 'fixtures', 'pick-period-v2.0-before-lib.js'), 'utf8');
const NEW = process.env.HBC_NEW_PICK ? fs.readFileSync(process.env.HBC_NEW_PICK, 'utf8') : nodeFunc('02 strategy-schedule (HBC+).json', 'tmd_pick');

function rng(seed) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

function scenario(seed) {
    const r = rng(seed);
    const pick = (a) => a[Math.floor(r() * a.length)];
    const t = () => r() < 0.04 ? pick(['unknown', '', '25:xx']) : `${String(Math.floor(r() * 24)).padStart(2, '0')}:${pick(['00', '15', '30', '45'])}:00`;
    const strats = ['Charge', 'Sell', 'Self-consumption', 'Charge PV', 'Full stop'];
    const periods = ['A', 'B', 'C', 'D', 'E'].map((id, i) => ({ id, enabled: i === 0 ? true : r() < 0.6, start: t(), end: t(), strat: pick(strats) }));
    const nowMs = Date.UTC(2026, 11, 16) + Math.floor(r() * 86400000);
    const cfg = { utc_offset_s: pick([3600, 7200, 0]), strat_0: pick(strats), periods, stamp: nowMs - Math.floor(r() * (r() < 0.1 ? 600000 : 200000)) };
    const msg = { payload: 1 };
    if (r() < 0.4) msg.price_override = { mode: pick(['On', 'Monitor', 'Off']), active: r() < 0.5, map: r() < 0.5 ? { Sell: 'Charge PV', 'Zero import': 'Self-consumption' } : { Sell: 'Charge', Charge: 'Charge', 'Self-consumption': 'Charge' }, applied: '', would: '' };
    const ctx = r() < 0.5 ? {} : { last_run: nowMs - Math.floor(r() * 20000), ui_period: pick(['A', 'Default', 'C']), ui_time: nowMs - Math.floor(r() * 900000), bad_warned: r() < 0.5 ? nowMs - 30000 : 0 };
    return { msg, flowInit: r() < 0.05 ? {} : { timed_cfg: cfg }, contextInit: ctx, nowMs };
}

function run(code, sc) {
    const res = runFunction(code, { msg: JSON.parse(JSON.stringify(sc.msg)), flowInit: JSON.parse(JSON.stringify(sc.flowInit)), contextInit: Object.assign({}, sc.contextInit), globals: { hbc_lib: lib }, nowMs: sc.nowMs });
    // Since v1.3.2 the node sends its warnings through the HBC+ logger (they count in Health): same text, other route.
    const warn = res.rec.warn.concat(res.rec.log.filter(([, level]) => level === 'warn').map(([text]) => text));
    return JSON.parse(JSON.stringify({ out: res.out, status: res.rec.status, warn, error: res.rec.error }));
}

test('Pick period: library version equals the v2.0 node on 5000 generated cases', () => {
    for (let seed = 1; seed <= 5000; seed++) {
        const sc = scenario(seed);
        assert.deepStrictEqual(run(NEW, sc), run(OLD, sc), `seed ${seed} differs`);
    }
});

test('Pick period: without the HBC+ Library tab it takes the old read chain', () => {
    const sc = scenario(3);
    sc.flowInit = { timed_cfg: Object.assign({}, scenario(3).flowInit.timed_cfg || scenario(4).flowInit.timed_cfg, { stamp: sc.nowMs }) };
    const res = runFunction(NEW, { msg: { payload: 1 }, flowInit: sc.flowInit, contextInit: {}, globals: {}, nowMs: sc.nowMs });
    assert.deepStrictEqual(res.out.slice(0, 2), [null, null]);
    assert.ok(res.out[2]);
    assert.match(res.rec.status[0].text, /HBC\+ Library missing/);
});
