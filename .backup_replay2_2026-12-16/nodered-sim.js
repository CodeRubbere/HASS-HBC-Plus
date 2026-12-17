// Minimal Node-RED function-node sandbox for the HBC+ equality tests (tests/js). Runs a function node's code with
// msg, RED.util, global/flow/context stores, node.status/warn/error and a fixed clock, and records what it did.
'use strict';
function getProp(obj, path) {
    return path.split('.').reduce((o, k) => (o === undefined || o === null ? undefined : o[k]), obj);
}
function setProp(obj, path, val, create) {
    const ks = path.split('.');
    let o = obj;
    for (let i = 0; i < ks.length - 1; i++) {
        if (o[ks[i]] === undefined || o[ks[i]] === null) { if (!create && create !== undefined) return; o[ks[i]] = {}; }
        o = o[ks[i]];
    }
    o[ks[ks.length - 1]] = val;
}
function store(init) {
    const m = Object.assign({}, init || {});
    return { get: (k) => m[k], set: (k, v) => { m[k] = v; }, keys: () => Object.keys(m), _m: m };
}
function runFunction(code, { msg, globals, flowInit, contextInit, nowMs, env }) {
    const rec = { status: [], warn: [], error: [], log: [], flowSet: [] };
    const RealDate = Date;
    class FixedDate extends RealDate {
        constructor(...a) { if (a.length) super(...a); else super(nowMs); }
        static now() { return nowMs; }
    }
    const g = store(Object.assign({ logger: (self, text, level) => rec.log.push([text, level || 'info']) }, globals || {}));
    const f = store(flowInit);
    const fl = { get: f.get, set: (k, v) => { rec.flowSet.push([k, JSON.parse(JSON.stringify(v === undefined ? null : v))]); f.set(k, v); }, _m: f._m };
    const ctx = store(contextInit);
    const node = {
        id: 'test', status: (s) => rec.status.push(s), warn: (w) => rec.warn.push(String(w)),
        error: (e) => rec.error.push(String(e)), send: () => {}, done: () => {},
    };
    const RED = { util: { getMessageProperty: getProp, setMessageProperty: setProp } };
    const envObj = { get: (k) => (env || {})[k] };
    const fn = new Function('msg', 'RED', 'global', 'flow', 'context', 'node', 'env', 'Date', code);
    const out = fn.call(node, msg, RED, g, fl, ctx, node, envObj, FixedDate);
    return { out, rec };
}
module.exports = { runFunction };
