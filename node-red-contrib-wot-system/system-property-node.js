/**
 * system-property-node.js
 * Reads or writes WoT Thing properties using Thing Directory with TD validation
 */

const http = require('http');
const https = require('https');

module.exports = function(RED) {
    function SystemPropertyNode(config) {
        RED.nodes.createNode(this, config);
        var node = this;
        
        node.thingDirectoryURI = config.thingDirectoryURI || "http://localhost:8080/thingdirectory";
        node.thingProperty = config.thingProperty;
        node.thingPropertyValue = config.thingPropertyValue;
        node.mode = config.mode || 'read';
        node.redeploy = config.redeploy;
        
        node.status({fill:"green", shape:"dot", text:"ready"});
        
        node.on('input', async function(msg) {
            node.status({fill:"blue", shape:"dot", text:"fetching TD"});
            
            try {
                var propertyDesc = {};
                if (node.thingPropertyValue) {
                    propertyDesc = JSON.parse(node.thingPropertyValue);
                }
                
                var device = propertyDesc.device || extractDeviceFromURI(propertyDesc.uri) || extractDeviceFromProperty(node.thingProperty) || "unknown";
                var propertyName = propertyDesc.property || node.thingProperty;
                var propertyType = propertyDesc.type || null;
                
                var td = await fetchThingDescription(node.thingDirectoryURI, device);
                if (!td) {
                    throw new Error(`Thing Description not found for device: ${device}`);
                }
                
                var propertyDef = td.properties && td.properties[propertyName];
                if (!propertyDef) {
                    throw new Error(`Property '${propertyName}' not found in Thing Description`);
                }
                
                if (propertyType && propertyDef.type && propertyType !== propertyDef.type) {
                    throw new Error(`Property type '${propertyType}' does not match TD type '${propertyDef.type}'`);
                }
                
                var propertyUrl = propertyDef.forms && propertyDef.forms[0] && propertyDef.forms[0].href;
                if (!propertyUrl && td.base) {
                    propertyUrl = `${td.base}/properties/${propertyName}`;
                }
                if (!propertyUrl) {
                    throw new Error(`No URL found for property '${propertyName}'`);
                }
                
                node.status({fill:"blue", shape:"dot", text:"accessing"});
                var result;
                
                if (node.mode === 'read') {
                    result = await readProperty(propertyUrl);
                    validateReadValue(result, propertyDef);
                } else if (node.mode === 'write') {
                    validateWriteValue(msg.payload, propertyDef);
                    result = await writeProperty(propertyUrl, msg.payload);
                }
                
                node.status({fill:"green", shape:"dot", text:"success"});
                
                msg.payload = result;
                msg.thing = td.title;
                msg.property = propertyName;
                node.send(msg);
                
            } catch(error) {
                node.error("Property access failed: " + error.message, msg);
                node.status({fill:"red", shape:"dot", text:"error"});
            }
            
            setTimeout(() => {
                node.status({fill:"green", shape:"dot", text:"ready"});
            }, 2000);
        });
        
        node.on('close', function() {
            node.status({});
        });
        
        // Read validation — never blocks on readOnly
        function validateReadValue(value, propertyDef) {
            if (!propertyDef.type) return;
            var expectedType = propertyDef.type;
            var actualType = Array.isArray(value) ? 'array' : typeof value;
            if (expectedType === 'string'  && actualType !== 'string')  throw new Error(`Property value should be string, got ${actualType}`);
            if (expectedType === 'number'  && actualType !== 'number')  throw new Error(`Property value should be number, got ${actualType}`);
            if (expectedType === 'boolean' && actualType !== 'boolean') throw new Error(`Property value should be boolean, got ${actualType}`);
            if (expectedType === 'array'   && !Array.isArray(value))    throw new Error(`Property value should be array`);
            if (expectedType === 'object'  && (actualType !== 'object' || Array.isArray(value))) throw new Error(`Property value should be object`);
        }

        // Write validation — blocks readOnly properties
        function validateWriteValue(value, propertyDef) {
            if (propertyDef.readOnly) {
                throw new Error(`Property '${propertyDef.title || 'property'}' is read-only`);
            }
            validateReadValue(value, propertyDef);
            if (propertyDef.enum && !propertyDef.enum.includes(value)) {
                throw new Error(`Property value '${value}' not in allowed values: ${propertyDef.enum.join(', ')}`);
            }
            if (typeof propertyDef.minimum === 'number' && value < propertyDef.minimum) {
                throw new Error(`Property value ${value} below minimum ${propertyDef.minimum}`);
            }
            if (typeof propertyDef.maximum === 'number' && value > propertyDef.maximum) {
                throw new Error(`Property value ${value} above maximum ${propertyDef.maximum}`);
            }
        }

        function extractDeviceFromProperty(propertyStr) {
            if (propertyStr && propertyStr.includes('.')) {
                return propertyStr.split('.')[0].toLowerCase();
            }
            return null;
        }

        function extractDeviceFromURI(uri) {
            if (!uri) return null;
            var match = uri.match(/\/([^\/]+)$/);
            return match ? match[1].toLowerCase() : null;
        }
        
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
                    headers: { 'Accept': 'application/json' }
                };
                var req = protocol.request(options, function(res) {
                    var body = '';
                    res.on('data', function(chunk) { body += chunk; });
                    res.on('end', function() {
                        try { resolve(JSON.parse(body)); }
                        catch(e) { reject(new Error("Invalid TD response: " + e.message)); }
                    });
                });
                req.on('error', function(e) { reject(new Error("Directory request failed: " + e.message)); });
                req.end();
            });
        }
        
        async function readProperty(propertyUrl) {
            return new Promise((resolve, reject) => {
                var urlObj = new URL(propertyUrl);
                var protocol = urlObj.protocol === 'https:' ? https : http;
                var options = {
                    hostname: urlObj.hostname,
                    port: urlObj.port || (urlObj.protocol === 'https:' ? 443 : 80),
                    path: urlObj.pathname + urlObj.search,
                    method: 'GET',
                    headers: { 'Accept': 'application/json' }
                };
                var req = protocol.request(options, function(res) {
                    var body = '';
                    res.on('data', function(chunk) { body += chunk; });
                    res.on('end', function() {
                        try {
                            var result = JSON.parse(body);
                            resolve(result.value !== undefined ? result.value : result);
                        } catch(e) { resolve(body); }
                    });
                });
                req.on('error', function(e) { reject(new Error("Property read failed: " + e.message)); });
                req.end();
            });
        }
        
        async function writeProperty(propertyUrl, value) {
            return new Promise((resolve, reject) => {
                var urlObj = new URL(propertyUrl);
                var protocol = urlObj.protocol === 'https:' ? https : http;
                var postData = JSON.stringify({value: value});
                var options = {
                    hostname: urlObj.hostname,
                    port: urlObj.port || (urlObj.protocol === 'https:' ? 443 : 80),
                    path: urlObj.pathname + urlObj.search,
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                        'Content-Length': Buffer.byteLength(postData)
                    }
                };
                var req = protocol.request(options, function(res) {
                    var body = '';
                    res.on('data', function(chunk) { body += chunk; });
                    res.on('end', function() {
                        try { resolve(JSON.parse(body)); }
                        catch(e) { resolve(body); }
                    });
                });
                req.on('error', function(e) { reject(new Error("Property write failed: " + e.message)); });
                req.write(postData);
                req.end();
            });
        }
    }
    
    RED.nodes.registerType("system-property-node", SystemPropertyNode);
}