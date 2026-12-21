/**
 * system-event-node.js
 * Subscribes to WoT Thing events using Thing Directory
 */

const http = require('http');
const https = require('https');

module.exports = function(RED) {
    function SystemEventNode(config) {
        RED.nodes.createNode(this, config);
        var node = this;
        
        node.thingDirectoryURI = config.thingDirectoryURI || "http://localhost:8080/thingdirectory";
        node.thingEvent = config.thingEvent;
        node.thingEventValue = config.thingEventValue;
        node.outputToMsg = config.outputToMsg !== "false";
        node.redeploy = config.redeploy;
        node.pollInterval = parseInt(config.pollInterval) || 5000;
        
        var pollTimer = null;
        var eventDef = null;
        var eventUrl = null;
        
        node.status({fill:"yellow", shape:"dot", text:"initializing"});
        
        // Initialize event subscription
        (async function() {
            try {
                // Parse event description
                var eventDesc = {};
                if (node.thingEventValue) {
                    eventDesc = JSON.parse(node.thingEventValue);
                }
                
                // Extract device and event
                var device = eventDesc.device || extractDeviceFromURI(eventDesc.uri) || extractDeviceFromEvent(node.thingEvent) || "unknown";
                var eventName = eventDesc.event || node.thingEvent;
                var output = eventDesc.output || {};
                
                // Get Thing Description
                var td = await fetchThingDescription(node.thingDirectoryURI, device);
                if (!td) {
                    throw new Error(`Thing Description not found for device: ${device}`);
                }
                
                // Find event in TD
                eventDef = td.events && td.events[eventName];
                if (!eventDef) {
                    throw new Error(`Event '${eventName}' not found in Thing Description`);
                }
                
                // Validate output schema matches TD
                if (Object.keys(output).length > 0 && eventDef.data) {
                    validateOutputMatchesTD(output, eventDef.data);
                }
                
                // Get event URL from forms
                eventUrl = eventDef.forms && eventDef.forms[0] && eventDef.forms[0].href;
                if (!eventUrl && td.base) {
                    eventUrl = `${td.base}/events/${eventName}`;
                }
                if (!eventUrl) {
                    throw new Error(`No URL found for event '${eventName}'`);
                }
                
                node.status({fill:"green", shape:"ring", text:"listening"});
                
                // Start polling
                startPolling();
                
            } catch(error) {
                node.error("Event initialization failed: " + error.message);
                node.status({fill:"red", shape:"dot", text:"error"});
            }
        })();
        
        // Manual trigger
        node.on('input', function(msg) {
            if (eventUrl) {
                checkEvent();
            }
        });
        
        node.on('close', function() {
            if (pollTimer) {
                clearInterval(pollTimer);
            }
            node.status({});
        });
        
        function startPolling() {
            if (pollTimer) {
                clearInterval(pollTimer);
            }
            pollTimer = setInterval(checkEvent, node.pollInterval);
        }
        

async function checkEvent() {
    if (!eventUrl) return;
    
    try {
        node.status({fill:"blue", shape:"dot", text:"checking"});
        
        var eventData = await pollEvent(eventUrl);
        
        // Only send if event data exists (not null from 404)
        if (eventData !== null && node.outputToMsg) {
            // Validate event data against TD schema
            if (eventDef && eventDef.data) {
                validateEventData(eventData, eventDef.data);
            }
            
            var msg = {
                payload: eventData,
                event: node.thingEvent,
                timestamp: Date.now()
            };
            node.send(msg);
        }
        
        node.status({fill:"green", shape:"ring", text:"listening"});
        
    } catch(error) {
        node.error("Event check failed: " + error.message);
        node.status({fill:"red", shape:"dot", text:"error"});
    }
}     
        function validateOutputMatchesTD(output, tdData) {
            if (!tdData.type) return;
            
            if (tdData.type === 'object' && output.properties) {
                var tdProps = tdData.properties || {};
                for (var prop in output.properties) {
                    if (!tdProps[prop]) {
                        throw new Error(`Output property '${prop}' not in TD event data schema`);
                    }
                }
            }
        }
        
        function validateEventData(data, schema) {
            if (!schema || !schema.type) return;
            
            // Skip validation for empty objects from server
            if (typeof data === 'object' && !Array.isArray(data) && Object.keys(data).length === 0) {
                return;
            }
            
            var dataType = Array.isArray(data) ? 'array' : typeof data;
            
            if (schema.type === 'object' && dataType !== 'object') {
                throw new Error(`Event data should be object, got ${dataType}`);
            }
            if (schema.type === 'array' && !Array.isArray(data)) {
                throw new Error(`Event data should be array, got ${dataType}`);
            }
            if (schema.type === 'string' && dataType !== 'string') {
                throw new Error(`Event data should be string, got ${dataType}`);
            }
            if (schema.type === 'number' && dataType !== 'number') {
                throw new Error(`Event data should be number, got ${dataType}`);
            }
        }
        
        function extractDeviceFromEvent(eventStr) {
            if (eventStr.includes('.')) {
                return eventStr.split('.')[0].toLowerCase();
            }
            return null;
        }
        
        function extractDeviceFromURI(uri) {
            if (!uri) return null;
            // Extract from http://localhost:8080/emergencyservices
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
        
        async function pollEvent(eventUrl) {
    return new Promise((resolve, reject) => {
        var urlObj = new URL(eventUrl);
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
                if (res.statusCode === 404) {
                    resolve(null);
                    return;
                }
                try {
                    var result = JSON.parse(body);
                    resolve(result);
                } catch(e) {
                    resolve(null);
                }
            });
        });
        
        req.on('error', function(e) {
            reject(new Error("Event poll failed: " + e.message));
        });
        
        req.end();
    });
}
}
    
    RED.nodes.registerType("system-event-node", SystemEventNode);
}