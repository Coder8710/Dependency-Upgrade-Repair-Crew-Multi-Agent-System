const _ = require('lodash');

function getNames(users) {
    return _.pluck(users, 'name');
}

function getTotals(orders) {
    return _.pluck(orders, 'total');
}

function hasProduct(products, name) {
    return _.contains(products, name);
}

module.exports = { getNames, getTotals, hasProduct };