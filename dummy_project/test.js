const { test } = require('node:test');
const assert = require('node:assert/strict');
const { processUrlParam } = require('./app');

test('processUrlParam correctly encodes + sign', () => {
    // escape('user+name') -> 'user+name' (Bug!)
    // encodeURIComponent('user+name') -> 'user%2Bname' (Fix!)
    assert.strictEqual(processUrlParam('user+name'), 'user%2Bname');
});
