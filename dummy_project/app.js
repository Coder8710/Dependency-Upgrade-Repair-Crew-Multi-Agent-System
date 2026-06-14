const _ = require('lodash');
const { v4: uuidv4 } = require('uuid');
const { check } = require('express-validator');

module.exports = {
    getNames(users) {
        return _.map(users, 'name');
    },
    getTotals(orders) {
        return _.map(orders, 'total');
    },
    hasProduct(products, product) {
        return _.includes(products, product);
    },
    generateUserId() {
        return uuidv4();
    },
    getEmailValidator() {
        return check('email').isEmail();
    }
};