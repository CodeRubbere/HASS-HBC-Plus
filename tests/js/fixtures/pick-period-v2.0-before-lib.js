// Pick period (2026-10-16) - replaces, on the hot path, the chain of 20 api-current-state
// reads, 5 config functions, 5 time-range switches and ~15 change/switch nodes that ran in
// series on every P1 update. Same decision, same order:
//   * period A is always checked; B is checked only if 'has period B' is on, C only if B AND
//     C are on, and so on - the old chain stopped at the first period that was switched off;
//   * the first period whose window contains 'now' wins; none -> the baseline strategy;
//   * a window is [start, end) to the second; end before start runs past midnight; start ==
//     end is an empty period (exactly how node-red-contrib-time-range-switch 1.2.0 decides).
// 'now' is Home Assistant's local time (UTC + HA's offset from the settings snapshot), so
// this flow and the HA sensors that describe the Timed periods agree on the clock even when
// the Node-RED container runs in another timezone.
//
// Outputs: 1 -> Sub strategy (the hot path, no fan-out so the msg is not cloned)
//          2 -> Update UI, ONLY when the period changes, after a pause (Timed was not the
//               active strategy and the UI may say 'not timed'), or every 10 min as a repair
//          3 -> the old read chain, used only when there is no fresh settings snapshot
const log = (global.get('logger') || (() => {}));
const cfg = flow.get('timed_cfg');
const MAX_AGE_MS = 5 * 60 * 1000;
const nowMs = Date.now();
const age = (cfg && Number(cfg.stamp)) ? nowMs - Number(cfg.stamp) : Infinity;

if (!cfg || age > MAX_AGE_MS) {
    const lastWarn = Number(context.get('stale_warned')) || 0;
    if (nowMs - lastWarn > 60000) {
        context.set('stale_warned', nowMs);
        node.warn(`[Timed] settings snapshot ${Number.isFinite(age) ? Math.round(age / 1000) + ' s old' : 'missing'} - using the old read chain`);
    }
    node.status({ fill: 'yellow', shape: 'ring', text: 'no fresh settings - old read chain' });
    context.set('last_run', nowMs);
    return [null, null, msg];
}

const toSec = v => {
    const m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?/.exec(String(v));
    return m ? Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3] || 0) : null;
};
const nowS = (((Math.floor(nowMs / 1000) + Number(cfg.utc_offset_s)) % 86400) + 86400) % 86400;
const inRange = (s, e) => s < e ? (nowS >= s && nowS < e)
                        : s > e ? (nowS >= s || nowS < e)
                        : false;

let period = 'Default';
let strat = cfg.strat_0;
for (const p of cfg.periods) {
    if (!p.enabled) break;                         // same cascade as the old chain
    const s = toSec(p.start), e = toSec(p.end);
    if (s === null || e === null) {
        // The old time-range switch errored out on an unreadable time; skip the period instead.
        const lastBad = Number(context.get('bad_warned')) || 0;
        if (nowMs - lastBad > 60000) {
            context.set('bad_warned', nowMs);
            node.warn(`[Timed] period ${p.id} has an unreadable time (${p.start} - ${p.end}) - skipped`);
        }
        continue;
    }
    if (inRange(s, e)) { period = p.id; strat = p.strat; break; }
}

// Same message properties the old chain left behind.
msg.timed_strategy = strat;
msg.target = strat;
// HBC+ v1.2 price guard: swap the strategy about to run while prices are below a threshold.
// msg.price_override is built once per tick in 'Strategy selection' (Home Battery Start).
// No override object = no change; Full stop is never changed. Monitor only records 'would'.
{
    const po = msg.price_override;
    const to = po && po.map && msg.target !== 'Full stop' ? po.map[msg.target] : undefined;
    if (to && to !== msg.target) {
        const step = `${msg.target} → ${to}`;
        if (po.active) { po.applied = step; msg.target = to; }
        else if (po.mode !== 'Off') { po.would = step; }
    }
}

msg.timed_period = period;

// UI write, throttled.
const lastRun = Number(context.get('last_run')) || 0;
const lastUi = Number(context.get('ui_time')) || 0;
const resumed = nowMs - lastRun > 10000;           // Timed was not running for a while
const uiDue = context.get('ui_period') !== period || resumed || (nowMs - lastUi) > 10 * 60 * 1000;
context.set('last_run', nowMs);
let ui = null;
if (uiDue) {
    context.set('ui_period', period);
    context.set('ui_time', nowMs);
    ui = { timed_period: period };
}

const hh = String(Math.floor(nowS / 3600)).padStart(2, '0'), mm = String(Math.floor(nowS / 60) % 60).padStart(2, '0');
node.status({ fill: 'green', shape: 'dot', text: `${hh}:${mm} ${period} -> ${strat}` });
return [msg, ui, null];
