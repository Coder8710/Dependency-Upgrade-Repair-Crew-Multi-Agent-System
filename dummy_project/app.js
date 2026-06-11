const _ = require('lodash');

// FIXED JS API: uses encodeURIComponent() instead of deprecated escape()
function processUrlParam(param) {
    return encodeURIComponent(param);
}

module.exports = { processUrlParam };