// Area 502. Run the page's own team.js while Working together is paused (idg-luxb): the line in place of its buttons
// and screens, and nothing asked of the server.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../../apps/idiograph/static/team.js', import.meta.url), 'utf8');
const LINE = 'Working together is paused. Please contact me for details.';
const CONTACT = 'Use the Feedback button to reach me.';
const words = { 'team.paused': LINE, 'team.paused_contact': CONTACT };

function load(paused, alone = false) {
  const nodes = new Map(), calls = [], asked = [];
  const element = () => ({
    hidden: false, value: '', dataset: {}, parentNode: {}, children: [], textContent: '',
    setAttribute() {}, focus() {}, addEventListener() {}, querySelectorAll() { return []; },
    append(...items) { this.children.push(...items); }, appendChild(child) { this.children.push(child); }, remove() {},
    classList: { toggle() {}, add() {}, remove() {} },
  });
  const $ = id => { if (!nodes.has(id)) nodes.set(id, element()); return nodes.get(id); };
  const api = async (url, body) => {
    calls.push([url, body && body.op, ...(body && body.dry_run ? ['dry'] : [])]);
    if (body && body.op === 'off') { return { changes: ['off'], alone }; }
    const err = new Error(LINE); err.code = 'paused'; throw err;
  };
  const S = { home: 'A', lib: paused ? { team_paused: true } : {} };
  const env = vm.createContext({
    $, api, S, HOME_PROJECTS: new Map([['A', { id: 'A', name: 'Project A' }]]),
    projectBody: p => ({ root: p.id }), t: key => words[key] || key,
    saidIn: (id, text) => { $(id).textContent = text; }, say() {},
    needsRestart: () => false, askSure: async (ask) => { asked.push(ask); return true; }, refusedAs: (err, code) => !!err && err.code === code,
    show: id => { $(id).hidden = false; }, hide: id => { $(id).hidden = true; },
    document: { createElement: element, hidden: false, addEventListener() {}, querySelectorAll: () => [], querySelector: () => element() },
    window: { addEventListener() {} },
    setInterval() { return 1; }, clearInterval() {}, setTimeout() { return 1; }, clearTimeout() {},
  });
  vm.runInContext(source + '\nthis.WT = WT;', env);
  return { env, $, calls, asked };
}

// Home: Join a shared project goes, the line stands in its place, and pressing nothing asks the server anything
{
  const { env, $, calls } = load(true);
  $('hj-open').hidden = false; $('hp-invite').hidden = false;
  env.wtPausedDraw(true);
  assert.equal($('hj-open').hidden, true);
  assert.equal($('hj-paused').hidden, false);
  assert.equal($('hj-paused').textContent, `${LINE} ${CONTACT}`);
  assert.equal($('hp-invite').hidden, true);
  await env.hjOpen();
  await env.wtPageInvite({ id: 'A', name: 'Project A' });
  assert.deepEqual(calls, [], 'Home and the page asked the server while paused');
  env.wtPausedDraw(false);
  assert.equal($('hj-open').hidden, false);
  assert.equal($('hj-paused').hidden, true);
}

// Project settings: the heading and the line, no start rows, no fields, and Stop working together, whose dry run is
// the one thing asked (idg-5g02); pressed, it leaves and reads nothing else of the team
{
  const { env, $, calls, asked } = load(true);
  await env.wtOpen({ id: 'A', name: 'Project A' });
  assert.equal($('wt-block').hidden, false);
  assert.equal($('wt-start').hidden, true);
  assert.equal($('wt-fields').hidden, true);
  assert.equal($('wt-said').hidden, false);
  assert.equal($('wt-said').textContent, `${LINE} ${CONTACT}`);
  assert.deepEqual(calls, [['/api/team', 'off', 'dry']], 'Settings asked the server more than whether to leave');
  assert.equal($('wt-paused-stop').hidden, false);
  calls.length = 0;
  await env.wtStopPaused();
  assert.deepEqual(calls, [['/api/team', 'off'], ['/api/team', 'off', 'dry']]);
  assert.deepEqual(asked, ['team.page.stop_ask_paused']);
}

// a team of one is asked the question that names no others
{
  const { env, asked } = load(true, true);
  await env.wtOpen({ id: 'A', name: 'Project A' });
  await env.wtStopPaused();
  assert.deepEqual(asked, ['team.page.stop_ask_paused_alone']);
}

// a page that has not heard of the pause yet is told by the server's refusal, and says the same
{
  const { env, $, calls } = load(false);
  await env.wtOpen({ id: 'A', name: 'Project A' });
  assert.equal($('wt-block').hidden, false);
  assert.equal($('wt-said').textContent, `${LINE} ${CONTACT}`);
  assert.deepEqual(calls, [['/api/team', 'show'], ['/api/team', 'off', 'dry']]);
  assert.equal($('wt-paused-stop').hidden, false);
}

// a project kept in a team: the line under its question, no timer, no tags
{
  const { env, $ } = load(true);
  env.wtPageDraw({ paused: true, message: LINE });
  assert.equal($('wt-team').hidden, false);
  assert.equal($('wt-team').textContent, `${LINE} ${CONTACT}`);
  assert.equal(env.WT.pageTeam, null);
  assert.equal(env.WT.pageTimer, null);
  env.wtPageDraw(null);
  assert.equal($('wt-team').hidden, true);
}

console.log('Working together pause passed');
