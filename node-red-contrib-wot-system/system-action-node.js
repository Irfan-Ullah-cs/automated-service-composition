/**
 * system-action-node.js
 * Invokes WoT Thing actions using Thing Directory with parameter mapping
 */

const http = require('http');
const https = require('https');

module.exports = function(RED) {
    function SystemActionNode(config) {
        RED.nodes.createNode(this, config);
        var node = this;
        
        node.thingDirectoryURI = config.thingDirectoryURI || "http://localhost:8080/thingdirectory";
        node.thingAction = config.thingAction;
        node.thingActionValue = config.thingActionValue;
        node.outputToMsg = config.outputToMsg !== "false";
        node.redeploy = config.redeploy;
        
        node.status({fill:"green", shape:"dot", text:"ready"});
        
        node.on('input', async function(msg) {
            node.status({fill:"blue", shape:"dot", text:"fetching TD"});
            
            try {
                // Parse action description
                var actionDesc = {};
                if (node.thingActionValue) {
                    actionDesc = JSON.parse(node.thingActionValue);
                }
                
                // Extract device and action from description or config
                var device = actionDesc.device || extractDeviceFromURI(actionDesc.uri) || extractDeviceFromAction(node.thingAction) || "unknown";
                var actionName = actionDesc.action || node.thingAction;
                var params = actionDesc.params || {};
                
                // Get Thing Description from directory
                var td = await fetchThingDescription(node.thingDirectoryURI, device);
                if (!td) {
                    throw new Error(`Thing Description not found for device: ${device}`);
                }
                
                // Find the action in TD
                var actionDef = td.actions && td.actions[actionName];
                if (!actionDef) {
                    throw new Error(`Action '${actionName}' not found in Thing Description`);
                }
                
                // Build action input based on TD schema and params
                var actionInput = buildActionInput(msg.payload, actionDef.input, params);
                
                // Get the action URL from forms
                var actionUrl = actionDef.forms && actionDef.forms[0] && actionDef.forms[0].href;
                if (!actionUrl && td.base) {
                    actionUrl = `${td.base}/actions/${actionName}`;
                }
                if (!actionUrl) {
                    throw new Error(`No URL found for action '${actionName}'`);
                }
                
                // Execute the action
                node.status({fill:"blue", shape:"dot", text:"executing"});
                var result = await executeAction(actionUrl, actionInput);
                
                node.status({fill:"green", shape:"dot", text:"success"});
                
                if (node.outputToMsg) {
                    msg.payload = result;
                    msg.thing = td.title;
                    msg.action = actionName;
                    node.send(msg);
                }
                
            } catch(error) {
                node.error("Action failed: " + error.message, msg);
                node.status({fill:"red", shape:"dot", text:"error"});
            }
            
            setTimeout(() => {
                node.status({fill:"green", shape:"dot", text:"ready"});
            }, 2000);
        });
        
        node.on('close', function() {
            node.status({});
        });
        
        /**
         * Build action input based on Thing Description schema and params mapping
         * @param {*} payload - The msg.payload value
         * @param {Object} inputSchema - The input schema from Thing Description
         * @param {Object} params - The params mapping from thingActionValue
         * @returns {*} - The properly formatted action input
         */
        function buildActionInput(payload, inputSchema, params) {
            if (!inputSchema) {
                // No input schema defined
                return payload;
            }
            
            var inputType = inputSchema.type;
            
            // Case 1: Simple types (string, number, array, boolean)
            if (inputType === 'string' || inputType === 'number' || 
                inputType === 'array' || inputType === 'boolean') {
                
                // Validate params matches TD schema
                if (Object.keys(params).length > 0) {
                    if (params.type !== inputType) {
                        throw new Error(`params.type '${params.type}' does not match TD input type '${inputType}'`);
                    }
                }
                
                // Use payload directly for simple types
                validateSimpleType(payload, inputType);
                return payload;
            }
            
            // Case 2: Object type with properties
            if (inputType === 'object') {
                var schemaProps = inputSchema.properties || {};
                
                // Validate params matches TD schema properties
                if (Object.keys(params).length > 0) {
                    validateParamsMatchSchema(params, schemaProps);
                }
                
                // Build object from payload
                var result = {};
                
                // If payload is an array, map to properties in order
                if (Array.isArray(payload)) {
                    var paramKeys = Object.keys(schemaProps);
                    payload.forEach((value, index) => {
                        if (index < paramKeys.length) {
                            result[paramKeys[index]] = value;
                        }
                    });
                } else if (typeof payload === 'object' && payload !== null) {
                    // If payload is already an object, use it directly
                    result = payload;
                } else {
                    // If payload is a single value and schema has one property, map it
                    var paramKeys = Object.keys(schemaProps);
                    if (paramKeys.length === 1) {
                        result[paramKeys[0]] = payload;
                    } else {
                        throw new Error(`Cannot map single value to ${paramKeys.length} properties`);
                    }
                }
                
                // Validate result against schema
                validateObject(result, schemaProps);
                
                return result;
            }
            
            // Default: return payload as-is
            return payload;
        }
        
        /**
         * Validate params matches Thing Description schema properties
         * @param {Object} params - The params from thingActionValue
         * @param {Object} schemaProps - The properties from TD input schema
         */
        function validateParamsMatchSchema(params, schemaProps) {
            for (var paramKey in params) {
                var paramType = params[paramKey];
                var schemaProp = schemaProps[paramKey];
                
                if (!schemaProp) {
                    throw new Error(`params contains unknown property '${paramKey}' not in TD schema`);
                }
                
                if (schemaProp.type !== paramType) {
                    throw new Error(`params['${paramKey}'] type '${paramType}' does not match TD type '${schemaProp.type}'`);
                }
            }
        }
        
        /**
         * Validate value matches simple type
         * @param {*} value - The value to validate
         * @param {string} expectedType - Expected type (string, number, array, boolean)
         */
        function validateSimpleType(value, expectedType) {
            var actualType = Array.isArray(value) ? 'array' : typeof value;
            
            if (expectedType === 'string' && actualType !== 'string') {
                throw new Error(`Expected string, got ${actualType}`);
            }
            if (expectedType === 'number' && actualType !== 'number') {
                throw new Error(`Expected number, got ${actualType}`);
            }
            if (expectedType === 'array' && !Array.isArray(value)) {
                throw new Error(`Expected array, got ${actualType}`);
            }
            if (expectedType === 'boolean' && actualType !== 'boolean') {
                throw new Error(`Expected boolean, got ${actualType}`);
            }
        }
        
        /**
         * Validate object against schema properties
         * @param {Object} obj - Object to validate
         * @param {Object} schemaProps - Schema properties definition
         */
        function validateObject(obj, schemaProps) {
            // Basic validation - check if required properties exist
            for (var prop in schemaProps) {
                var propDef = schemaProps[prop];
                var value = obj[prop];
                
                if (value === undefined || value === null) {
                    continue; // Skip validation for missing values (optional properties)
                }
                
                // Type validation
                var expectedType = propDef.type;
                var actualType = typeof value;
                
                if (expectedType === 'string' && actualType !== 'string') {
                    throw new Error(`Property '${prop}' should be string, got ${actualType}`);
                }
                if (expectedType === 'number' && actualType !== 'number') {
                    throw new Error(`Property '${prop}' should be number, got ${actualType}`);
                }
                if (expectedType === 'boolean' && actualType !== 'boolean') {
                    throw new Error(`Property '${prop}' should be boolean, got ${actualType}`);
                }
                if (expectedType === 'array' && !Array.isArray(value)) {
                    throw new Error(`Property '${prop}' should be array`);
                }
                if (expectedType === 'object' && (actualType !== 'object' || Array.isArray(value))) {
                    throw new Error(`Property '${prop}' should be object`);
                }
            }
        }
        
        // Helper: Extract device name from action string
        function extractDeviceFromAction(actionStr) {
            if (actionStr.includes('.')) {
                return actionStr.split('.')[0].toLowerCase();
            }
            return null;
        }
        
        // Helper: Extract device name from URI
        function extractDeviceFromURI(uri) {
            if (!uri) return null;
            // Extract from http://localhost:8080/trafficlight
            var match = uri.match(/\/([^\/]+)$/);
            return match ? match[1].toLowerCase() : null;
        }
        
        // Helper: Fetch Thing Description
        async function fetchThingDescription(directoryUri, device) {
            return new Promise((resolve, reject) => {
                var url = directoryUri + '/' + device;
                var urlObj = new URL(url);
                var protocol = urlObj.protocol === 'https:' ? https : http;
                
                var options = {
                    hostname: urlObj.hostname,
                    port: urlObj.port || (urlObj.protocol === 'https:' ? 443 : 80),
                    path: urlObj.pathname + urlObj.search,
                    method: 'GET',
                    headers: {
                        'Accept': 'application/json'
                    }
                };
                
                var req = protocol.request(options, function(res) {
                    var body = '';
                    res.on('data', function(chunk) {
                        body += chunk;
                    });
                    res.on('end', function() {
                        try {
                            var td = JSON.parse(body);
                            resolve(td);
                        } catch(e) {
                            reject(new Error("Invalid TD response: " + e.message));
                        }
                    });
                });
                
                req.on('error', function(e) {
                    reject(new Error("Directory request failed: " + e.message));
                });
                
                req.end();
            });
        }
        
        // Helper: Execute action via HTTP
        async function executeAction(actionUrl, payload) {
            return new Promise((resolve, reject) => {
                var urlObj = new URL(actionUrl);
                var protocol = urlObj.protocol === 'https:' ? https : http;
                var postData = JSON.stringify(payload);
                
                var options = {
                    hostname: urlObj.hostname,
                    port: urlObj.port || (urlObj.protocol === 'https:' ? 443 : 80),
                    path: urlObj.pathname + urlObj.search,
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Content-Length': Buffer.byteLength(postData)
                    }
                };
                
                var req = protocol.request(options, function(res) {
                    var body = '';
                    res.on('data', function(chunk) {
                        body += chunk;
                    });
                    res.on('end', function() {
                        try {
                            var result = JSON.parse(body);
                            resolve(result);
                        } catch(e) {
                            resolve(body);
                        }
                    });
                });
                
                req.on('error', function(e) {
                    reject(new Error("Action request failed: " + e.message));
                });
                
                req.write(postData);
                req.end();
            });
        }
    }
    
    RED.nodes.registerType("system-action-node", SystemActionNode);
}