const test = require('node:test');
const assert = require('node:assert');
const { generateId } = require('./app.js');

test('generates uuid correctly', () => {
    const id = generateId();
    assert.strictEqual(typeof id, 'string');
    assert.strictEqual(id.length > 10, true);
});
