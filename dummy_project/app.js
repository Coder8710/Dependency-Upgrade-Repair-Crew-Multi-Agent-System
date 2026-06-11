const _ = require('lodash');

function processUrlParam(param) {
    return encodeURIComponent(param);
}

module.exports = { processUrlParam };