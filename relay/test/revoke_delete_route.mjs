// SPDX-License-Identifier: AGPL-3.0-or-later
/* The operator's revoke-and-delete route, POST /relay/v1/operator/starters/:device/revoke-delete, run on its own in Node
   with stand-ins for the Counter and the projects, for area 459. What it checks is what a real relay cannot be held
   still to show: a project still being made (a `starting` row) is never erased and is listed busy, an erase that
   throws is listed failed, and either leaves `complete` false, the dry run naming the same project as one it would
   leave. Nothing here touches Cloudflare or the network.

     node relay/test/revoke_delete_route.mjs      (RELAY_WORKER=<file> runs another copy of the Worker)

   Prints one JSON line, a list of {name, ok, detail}, or {skip: reason}. */

import * as nodeModule from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

if (typeof nodeModule.register !== 'function') {
  process.stdout.write(JSON.stringify({ skip: `this Node cannot register a module hook (${process.version}, needs 20.6)` }) + '\n');
  process.exit(0);
}
nodeModule.register('data:text/javascript,' + encodeURIComponent(`
  export async function resolve(specifier, context, next) {
    if (specifier === 'cloudflare:workers') {
      return { url: 'data:text/javascript,export class DurableObject {}', shortCircuit: true };
    }
    return next(specifier, context);
  }`));

const here = path.dirname(fileURLToPath(import.meta.url));
const source = process.env.RELAY_WORKER || path.join(here, '..', 'src', 'worker.js');
const worker = (await import(pathToFileURL(path.resolve(source)).href)).default;

const KEY = 'made-up-operator-key-0123456789ab';
const DEVICE = 'd'.repeat(32);
const MADE = 'a'.repeat(32), MAKING = 'b'.repeat(32), BROKEN = 'c'.repeat(32);
const erased = [];
const env = {
  JURISDICTION: '',
  OPERATOR_KEY: KEY,
  COUNTER: { idFromName: (n) => n, get: () => ({
    starterProjects: async () => ({ known: true, state: 'approved', approved: 1, projects: [
      { project: MADE, at: 1, starting: false }, { project: MAKING, at: 2, starting: true }, { project: BROKEN, at: 3, starting: false }] }),
    revoke: async () => ({ ok: true, revoked: 1 }),
  }) },
  PROJECTS: { idFromName: (n) => n, get: (id) => ({ erase: async () => {
    erased.push(id);
    if (id === BROKEN) throw new Error('R2 said no');
    return { files: 1, messages: 2 };
  } }) },
};
const post = (query) => worker.fetch(new Request(`https://idiograph.app/relay/v1/operator/starters/${DEVICE}/revoke-delete${query}`,
  { method: 'POST', headers: { Authorization: `Bearer ${KEY}` } }), env);
const out = [];
const say = (name, ok, detail = '') => out.push({ name, ok: !!ok, detail: String(detail) });

const dry = await (await post('')).json();
say('a dry run names a project still being made as one it would leave busy, not delete',
  dry.dry_run === true && dry.would_delete.map((p) => p.project).join() === [MADE, BROKEN].join()
  && (dry.would_leave_busy || []).map((p) => p.project).join() === MAKING && !erased.length, JSON.stringify(dry));
const real = await (await post('?confirm=1')).json();
say('a project still being made is never erased: it is busy, and the call is not complete',
  !erased.includes(MAKING) && (real.busy || []).join() === MAKING && real.complete === false
  && !real.deleted.some((d) => d.project === MAKING), JSON.stringify(real));
say('an erase that throws is listed failed, the others still deleted, and the call is not complete',
  (real.failed || []).join() === BROKEN && real.deleted.map((d) => d.project).join() === MADE && real.complete === false,
  JSON.stringify(real));
process.stdout.write(JSON.stringify(out) + '\n');
