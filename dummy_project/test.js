const test = require('node:test');
const assert = require('node:assert');
const { getNames, getTotals, hasProduct, generateUserId, getEmailValidator } = require('./app.js');

test('extracts names from user list', () => {
    const users = [{ name: 'Alice' }, { name: 'Bob' }];
    const names = getNames(users);
    assert.deepStrictEqual(names, ['Alice', 'Bob']);
});

test('extracts totals from order list', () => {
    const orders = [{ total: 100 }, { total: 250 }];
    const totals = getTotals(orders);
    assert.deepStrictEqual(totals, [100, 250]);
});

test('checks if product exists in list', () => {
    assert.strictEqual(hasProduct(['apple', 'banana'], 'apple'), true);
    assert.strictEqual(hasProduct(['apple', 'banana'], 'cherry'), false);
});

test('generates a valid uuid string', () => {
    const id = generateUserId();
    assert.strictEqual(typeof id, 'string');
    assert.strictEqual(id.length, 36);
});

test('builds an email validator', () => {
    const validatorChain = getEmailValidator();
    assert.strictEqual(typeof validatorChain.run, 'function');
});
