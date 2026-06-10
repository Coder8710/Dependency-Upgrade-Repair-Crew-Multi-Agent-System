const _ = require('lodash');

// BUGGY JS API: uses deprecated escape() instead of encodeURIComponent()
function processUrlParam(param) {
    return escape(param);
}

module.exports = { processUrlParam };
