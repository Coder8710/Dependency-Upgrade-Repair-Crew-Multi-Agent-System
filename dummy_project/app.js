const _ = require('lodash');
const uuidv4 = require('uuid/v4');
const { check } = require('express-validator/check');

function getNames(users) {
    return _.pluck(users, 'name');
}

function getTotals(orders) {
    return _.pluck(orders, 'total');
}

function hasProduct(products, name) {
    return _.contains(products, name);
}

function generateUserId() {
    return uuidv4();
}

function getEmailValidator() {
    return check('email').isEmail();
}

module.exports = { getNames, getTotals, hasProduct, generateUserId, getEmailValidator };