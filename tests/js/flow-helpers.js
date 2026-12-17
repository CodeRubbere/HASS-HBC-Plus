'use strict';
const fs = require('fs');
const path = require('path');
const FLOWS = path.join(__dirname, '..', '..', 'node-red');
function nodeById(file, id) {
    const n = JSON.parse(fs.readFileSync(path.join(FLOWS, file), 'utf8')).find(x => x.id === id);
    if (!n) throw new Error(`${file}: node ${id} not found`);
    return n;
}
function nodeFunc(file, id) { return nodeById(file, id).func; }
module.exports = { nodeById, nodeFunc, FLOWS };
