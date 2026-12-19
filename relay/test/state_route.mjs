// SPDX-License-Identifier: AGPL-3.0-or-later
/* The relay's request-state route, GET /relay/v1/requests/:id, run on its own in Node with stand-ins for what the
   Worker is bound to, for area 459 (idg-6hp). Miniflare cannot say whether the one Counter object was reached, and
   that is the point of the route's order: what a call can be refused for without the Counter (its headers' shape, its
   key's shape, the key not being the device's, a signature that does not hold, a relay with no approval, an address
   over its rate) is refused before the Counter is asked, and each call that gets as far as the rate limit is counted
   against its address first. Nothing here touches Cloudflare or the network: the Counter is a stand-in that counts
   the calls it is given.

     node relay/test/state_route.mjs      (RELAY_WORKER=<file> runs another copy of the Worker)

   Prints one JSON line, a list of {name, ok, detail}, one entry for each thing it checks, or {skip: reason} where this
   Node's Web Crypto has no Ed25519. */

import * as nodeModule from 'node:module';
import { generateKeyPairSync, sign, randomBytes, createHash } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

// module.register came in Node 20.6; before it there is no way here to stand in for Cloudflare's module
if (typeof nodeModule.register !== 'function') {
  process.stdout.write(JSON.stringify({ skip: `this Node cannot register a module hook (${process.version}, needs 20.6)` }) + '\n');
  process.exit(0);
}
const { register } = nodeModule;

// the Worker imports its Durable Object base class from Cloudflare's own module, which Node has not got
register('data:text/javascript,' + encodeURIComponent(`
  export async function resolve(specifier, context, next) {
    if (specifier === 'cloudflare:workers') {
      return { url: 'data:text/javascript,export class DurableObject {}', shortCircuit: true };
    }
    return next(specifier, context);
  }`));

const here = path.dirname(fileURLToPath(import.meta.url));
// RELAY_WORKER names another copy of the Worker to run, which is how a check is seen to fail with its guard taken out
const source = process.env.RELAY_WORKER || path.join(here, '..', 'src', 'worker.js');
const worker = (await import(pathToFileURL(path.resolve(source)).href)).default;

// Ed25519 is in Node's Web Crypto from 20 on; where it is not, say so and stop
try {
  await crypto.subtle.importKey('raw', randomBytes(32), { name: 'Ed25519' }, false, ['verify']);
} catch (err) {
  process.stdout.write(JSON.stringify({ skip: `this Node has no Ed25519 in Web Crypto (${process.version})` }) + '\n');
  process.exit(0);
}

const b64url = (buf) => Buffer.from(buf).toString('base64url');
const EMPTY = createHash('sha256').update('').digest('hex');

function newDevice() {
  const { publicKey, privateKey } = generateKeyPairSync('ed25519');
  const raw = Buffer.from(publicKey.export({ format: 'jwk' }).x, 'base64url');
  return { privateKey, raw, device: createHash('sha256').update(raw).digest('hex').slice(0, 32) };
}

/* A stand-in environment. `looks` holds every call the Counter was given, `rates` every call a rate binding was given,
   each with the binding's name. `rated` is the verdict a binding gives. */
function environment(extra = {}) {
  const seen = { looks: [], rates: [] };
  const rows = extra.rows || {};
  const counter = { asked: async (id, device) => { seen.looks.push([id, device]); return rows[`${id}:${device}`] || null; } };
  const binding = (name) => ({ limit: async ({ key }) => { seen.rates.push([name, key]); return { success: extra.rated !== false }; } });
  const env = {
    JURISDICTION: '',
    APPROVAL: 'on',
    COUNTER: { idFromName: (n) => n, get: () => counter },
    ...(extra.bindings || ['REQUEST_STATE_LIMIT', 'PROJECT_LIMIT']).reduce((o, n) => ({ ...o, [n]: binding(n) }), {}),
    ...(extra.vars || {}),
  };
  if (extra.approval === false) delete env.APPROVAL;
  return { env, seen };
}

function call(env, id, { device, key, ip = '203.0.113.7', headers = {}, signIt = true, tamper = false, skew = 0 } = {}) {
  const url = `https://idiograph.app/relay/v1/requests/${id}`;
  const time = String(Math.floor(Date.now() / 1000) + skew);
  const nonce = randomBytes(16).toString('hex');
  const h = { 'CF-Connecting-IP': ip, 'X-Time': time, 'X-Nonce': nonce };
  if (device) h['X-Device'] = device.device;
  if (device && signIt) {
    const text = `GET\n/relay/v1/requests/${id}\n${time}\n${nonce}\n${tamper ? 'f'.repeat(64) : EMPTY}`;
    h['X-Sig'] = b64url(sign(null, Buffer.from(text), device.privateKey));
  }
  if (key) h['X-Key'] = b64url(key);
  return worker.fetch(new Request(url, { method: 'GET', headers: { ...h, ...headers } }), env);
}

const out = [];
const say = (name, ok, detail = '') => out.push({ name, ok: !!ok, detail: String(detail) });
const verdict = async (res) => { const body = await res.json(); return `${res.status} ${body.error || body.state || ''}`.trim(); };

const ID = 'a'.repeat(32);
const ada = newDevice(), bo = newDevice();

// a relay that asks for no approval: refused before anything is asked
{
  const { env, seen } = environment({ approval: false });
  const got = await verdict(await call(env, ID, { device: ada, key: ada.raw }));
  say('no approval: refused with nothing asked of the Counter or a rate binding',
    got === '409 not needed' && !seen.looks.length && !seen.rates.length, `${got} ${JSON.stringify(seen)}`);
}

// shapes a call cannot be signed with, each refused before any rate binding or the Counter
{
  const { env, seen } = environment();
  const cases = {
    'no headers at all': async () => worker.fetch(new Request(`https://idiograph.app/relay/v1/requests/${ID}`, { headers: { 'CF-Connecting-IP': '203.0.113.7' } }), env),
    'a short signature': async () => call(env, ID, { device: ada, key: ada.raw, headers: { 'X-Sig': 'AAAA' } }),
    'a device id that is not hex': async () => call(env, ID, { device: ada, key: ada.raw, headers: { 'X-Device': 'not-a-device' } }),
    'a time that is no number': async () => call(env, ID, { device: ada, key: ada.raw, headers: { 'X-Time': 'later' } }),
    'a time far from now': async () => call(env, ID, { device: ada, key: ada.raw, skew: 100000 }),
  };
  const got = {};
  for (const [name, run] of Object.entries(cases)) got[name] = await verdict(await run());
  say('bad shapes: each refused as unsigned or by the clock, none reaching a rate binding or the Counter',
    Object.values(got).every((v) => /^401 (unsigned|clock)$/.test(v)) && !seen.looks.length && !seen.rates.length,
    `${JSON.stringify(got)} ${JSON.stringify(seen)}`);
}

// what is refused after the rate binding is counted but before the Counter
{
  const { env, seen } = environment();
  const got = {
    'a key that is not base64url': await verdict(await call(env, ID, { device: ada, headers: { 'X-Key': 'not a key!' } })),
    'a key of the wrong length': await verdict(await call(env, ID, { device: ada, headers: { 'X-Key': b64url(randomBytes(8)) } })),
    'another computer\'s key': await verdict(await call(env, ID, { device: ada, key: bo.raw })),
    'a signature that does not hold': await verdict(await call(env, ID, { device: ada, key: ada.raw, tamper: true })),
    'a made-up signature': await verdict(await call(env, ID, { device: ada, key: ada.raw, headers: { 'X-Sig': b64url(randomBytes(64)) } })),
  };
  const want = { 'a key that is not base64url': '400 key', 'a key of the wrong length': '400 key', 'another computer\'s key': '401 device',
    'a signature that does not hold': '401 signature', 'a made-up signature': '401 signature' };
  say('a bad key, another computer\'s key or a signature that does not hold: counted against the address, then refused before the Counter is asked',
    JSON.stringify(got) === JSON.stringify(want) && !seen.looks.length && seen.rates.length === Object.keys(want).length, `${JSON.stringify(got)} ${JSON.stringify(seen)}`);
}

// a relay that requires the key: a call without one is refused before the Counter, and a legacy one is let through otherwise
{
  const { env, seen } = environment({ vars: { REQUIRE_REQUEST_KEY: 'on' } });
  const got = await verdict(await call(env, ID, { device: ada }));
  say('with REQUIRE_REQUEST_KEY on, a call with no key is refused before the Counter', got === '400 key' && !seen.looks.length, `${got} ${JSON.stringify(seen)}`);
  const open = environment();
  const legacy = await verdict(await call(open.env, ID, { device: ada }));
  say('without it, an older signed call with no key still reaches the Counter, after its rate binding, and is refused there as no request',
    legacy === '404 no request' && open.seen.looks.length === 1 && open.seen.rates.length === 1, `${legacy} ${JSON.stringify(open.seen)}`);
}

// a call that holds: counted once against its address, then the Counter is asked once for this id and device
{
  const row = { key: b64url(ada.raw), state: 'approved' };
  const { env, seen } = environment({ rows: { [`${ID}:${ada.device}`]: row } });
  const got = await verdict(await call(env, ID, { device: ada, key: ada.raw }));
  say('a signed call: counted once against its address, then the Counter asked once for that id and device',
    got === '200 approved' && JSON.stringify(seen.rates) === JSON.stringify([['REQUEST_STATE_LIMIT', '203.0.113.7']])
      && JSON.stringify(seen.looks) === JSON.stringify([[ID, ada.device]]), `${got} ${JSON.stringify(seen)}`);
  const none = await verdict(await call(env, 'b'.repeat(32), { device: ada, key: ada.raw }));
  say('the Counter holds no such request for this device: 404, not another computer\'s state',
    none === '404 no request', none);
  const other = await verdict(await call(env, ID, { device: bo, key: bo.raw }));
  say('the same request asked by another computer, validly signed: 404 and no state', other === '404 no request', other);
}

// over its rate: refused, the Counter not asked
{
  const { env, seen } = environment({ rated: false, rows: { [`${ID}:${ada.device}`]: { key: b64url(ada.raw), state: 'waiting' } } });
  const got = await verdict(await call(env, ID, { device: ada, key: ada.raw }));
  say('an address over its rate is refused 429 and the Counter is never asked', got === '429 slow down' && !seen.looks.length, `${got} ${JSON.stringify(seen)}`);
}

// the binding and the address it counts by
{
  const { env, seen } = environment();
  await call(env, ID, { device: ada, key: ada.raw, ip: '2001:db8:1234:5601::1' });
  await call(env, ID, { device: ada, key: ada.raw, ip: '2001:db8:1234:56ff::9' });
  await call(env, ID, { device: ada, key: ada.raw, ip: '2001:db8:1234:5701::1' });
  const keys = seen.rates.map(([, key]) => key);
  say('an IPv6 address counts by its /56 block: two in one block share a count, a third block has its own',
    keys[0] === keys[1] && keys[0] !== keys[2] && keys[0].endsWith('::/56'), JSON.stringify(keys));
  const fallback = environment({ bindings: ['PROJECT_LIMIT'] });
  await call(fallback.env, ID, { device: ada, key: ada.raw });
  const bare = environment({ bindings: [] });
  const went = await verdict(await call(bare.env, ID, { device: ada, key: ada.raw }));
  say('with no REQUEST_STATE_LIMIT the route uses PROJECT_LIMIT, and with no binding at all it is not limited',
    fallback.seen.rates[0]?.[0] === 'PROJECT_LIMIT' && went === '404 no request' && bare.seen.looks.length === 1, `${JSON.stringify(fallback.seen)} ${went}`);
}

// ids that are not an id never reach the route
{
  const { env, seen } = environment();
  const got = [];
  for (const id of ['A'.repeat(32), 'a'.repeat(31), 'a'.repeat(33), '..%2f' + 'a'.repeat(27), 'a'.repeat(32) + '/x']) {
    got.push(await verdict(await call(env, id, { device: ada, key: ada.raw })));
  }
  say('an id that is not 32 lowercase hex characters is refused before anything is counted or asked',
    got.every((v) => v.startsWith('404')) && !seen.looks.length && !seen.rates.length, `${got} ${JSON.stringify(seen)}`);
}

process.stdout.write(JSON.stringify(out) + '\n');
