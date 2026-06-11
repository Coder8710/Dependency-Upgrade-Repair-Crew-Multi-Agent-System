const uuid = require('uuid');

function generateId() {
    // In uuid v3, this is valid. 
    // In uuid v8+, it was removed and throws TypeError. Modern is: const { v4: uuidv4 } = require('uuid');
    return uuid.v4();
}

module.exports = { generateId };
