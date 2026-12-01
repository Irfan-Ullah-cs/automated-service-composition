'use strict';

const express = require('express');
const path    = require('path');
const fs      = require('fs');

const PORT    = 8080;
const DATA_DIR = path.resolve(__dirname, '..', 'data');

// -- Load Thing Descriptions ----

function loadDomain(file, domain) {
  try {
    const raw = fs.readFileSync(path.join(DATA_DIR, file), 'utf8');
    return JSON.parse(raw).map(td => ({ ...td, domain }));
  } catch (e) {
    console.warn(`[warn] ${file}: ${e.message}`);
    return [];
  }
}

const allThings = [
  ...loadDomain('smart-city.json',     'SmartCity'),
  ...loadDomain('smart-home.json',     'SmartHome'),
  ...loadDomain('smart-hospital.json', 'Hospital'),
  ...loadDomain('smart-campus.json',   'Campus'),
];

const byKey = {};
for (const td of allThings) {
  const k = td.title.toLowerCase();
  byKey[k] = { ...td, base: `http://localhost:${PORT}/things/${k}` };
}

const domainCounts = allThings.reduce((acc, t) => {
  acc[t.domain] = (acc[t.domain] || 0) + 1;
  return acc;
}, {});
console.log(`Loaded ${allThings.length} Things:`, domainCounts);

// -- State ----------------------

const hasOwn = (obj, k) => Object.prototype.hasOwnProperty.call(obj, k);

const eventQueue = {};
const actionLog  = [];
const propStore  = {};
const sseClients = new Set();

function broadcast(obj) {
  const msg = `data: ${JSON.stringify(obj)}\n\n`;
  for (const r of sseClients) {
    try { r.write(msg); } catch (_) { sseClients.delete(r); }
  }
}

// -- App ------------------------

const app = express();
app.use(express.json({ strict: false }));

app.use((_req, res, next) => {
  res.setHeader('Access-Control-Allow-Origin',  '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Accept');
  next();
});
app.options('*', (_req, res) => res.sendStatus(204));

// -- Thing Directory ------------

app.get('/thingdirectory/:device', (req, res) => {
  const td = byKey[req.params.device.toLowerCase()];
  return td
    ? res.json(td)
    : res.status(404).json({ error: `Unknown thing: ${req.params.device}` });
});

// -- Events (polling, consume-once) -------------------------------------------

app.get('/things/:device/events/:event', (req, res) => {
  const k = `${req.params.device.toLowerCase()}:${req.params.event}`;
  if (!hasOwn(eventQueue, k)) return res.status(404).end();
  const payload = eventQueue[k];
  delete eventQueue[k];
  res.json(payload);
});

// -- Actions --------------------

app.post('/things/:device/actions/:action', (req, res) => {
  const entry = {
    id:     `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    ts:     new Date().toISOString(),
    device: req.params.device,
    action: req.params.action,
    params: req.body || {},
  };
  actionLog.unshift(entry);
  if (actionLog.length > 500) actionLog.pop();
  console.log(`[ACTION] ${entry.device}.${entry.action}`, JSON.stringify(entry.params));
  broadcast({ type: 'action', ...entry });
  res.json({ ok: true });
});

// -- Properties -----------------

app.get('/admin/properties', (_req, res) => res.json(propStore));

app.get('/things/:device/properties/:prop', (req, res) => {
  const device = req.params.device.toLowerCase();
  const prop   = req.params.prop;
  const k      = `${device}:${prop}`;

  if (hasOwn(propStore, k)) return res.json({ value: propStore[k] });

  // Property not yet set — return a typed default so the property node doesn't throw
  const td = byKey[device];
  const propDef = td?.properties?.[prop];
  const defaults = { string: '', number: 0, integer: 0, boolean: false, array: [], object: {} };
  const def = propDef ? (defaults[propDef.type] ?? null) : null;
  res.json({ value: def });
});

app.put('/things/:device/properties/:prop', (req, res) => {
  const k = `${req.params.device.toLowerCase()}:${req.params.prop}`;
  propStore[k] = req.body?.value ?? null;
  console.log(`[PROP] ${k} = ${JSON.stringify(propStore[k])}`);
  broadcast({ type: 'property', key: k, value: propStore[k] });
  res.json({ ok: true });
});

// -- Admin: trigger event -------

app.post('/admin/trigger/:device/:event', (req, res) => {
  const dev = req.params.device.toLowerCase();
  const evt = req.params.event;

  if (!byKey[dev])
    return res.status(404).json({ error: `Unknown device: ${dev}` });
  if (!byKey[dev].events?.[evt])
    return res.status(404).json({ error: `Unknown event '${evt}' on ${dev}` });

  const k = `${dev}:${evt}`;
  eventQueue[k] = req.body || {};
  console.log(`[TRIGGER] ${dev}.${evt}`, JSON.stringify(req.body));
  broadcast({ type: 'trigger', device: dev, event: evt });
  res.json({ ok: true });
});

// -- Admin: data ----------------

app.get('/admin/things', (_req, res) => {
  res.json(Object.values(byKey).map(td => ({
    key:    td.title.toLowerCase(),
    title:  td.title,
    domain: td.domain,
    events: Object.entries(td.events    || {}).map(([n, d]) => ({
      name: n, title: d.title || n, description: d.description || '', data: d.data || {},
    })),
    actions: Object.entries(td.actions  || {}).map(([n, d]) => ({
      name: n, title: d.title || n, description: d.description || '', input: d.input || {},
    })),
    props: Object.entries(td.properties || {}).map(([n, d]) => ({
      name: n, title: d.title || n, type: d.type || 'string', readOnly: !!d.readOnly, description: d.description || '',
    })),
  })));
});

app.get('/admin/log',    (_req, res) => res.json(actionLog));
app.delete('/admin/log', (_req, res) => { actionLog.length = 0; broadcast({ type: 'log_cleared' }); res.json({ ok: true }); });

app.get('/admin/pending', (_req, res) => {
  const out = {};
  for (const [k, v] of Object.entries(eventQueue)) out[k] = v;
  res.json(out);
});

// -- SSE ------------------------

app.get('/admin/stream', (req, res) => {
  res.writeHead(200, {
    'Content-Type':  'text/event-stream',
    'Cache-Control': 'no-cache',
    'Connection':    'keep-alive',
  });
  res.write(`data: {"type":"connected","things":${allThings.length}}\n\n`);
  sseClients.add(res);
  req.on('close', () => sseClients.delete(res));
});

// -- Dashboard ------------------

app.get('/', (_req, res) => res.sendFile(path.join(__dirname, 'public/index.html')));

// -- Start ----------------------

app.listen(PORT, () => {
  console.log(`\nMock WoT server   →  http://localhost:${PORT}`);
  console.log(`Dashboard         →  http://localhost:${PORT}`);
  console.log(`Thing Directory   →  http://localhost:${PORT}/thingdirectory/{device}`);
  console.log(`Trigger event     →  POST http://localhost:${PORT}/admin/trigger/{device}/{event}`);
  console.log(`Action log        →  GET  http://localhost:${PORT}/admin/log\n`);
});