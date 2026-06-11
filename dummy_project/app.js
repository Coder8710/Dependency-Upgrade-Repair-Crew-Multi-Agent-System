const _ = require('lodash');

// FIXED JS API: uses encodeURIComponent() instead of escape()
function processUrlParam(param) {
    return encodeURIComponent(param);
}

module.exports = { processUrlParam };