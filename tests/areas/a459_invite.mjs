// Area 459. Run the page's own Home and approval handlers against a local team API double.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { setImmediate as tick } from 'node:timers/promises';

const source = readFileSync(new URL('../../apps/idiograph/static/team.js', import.meta.url), 'utf8');
const a = { id: 'A', name: 'Project A' }, b = { id: 'B', name: 'Project B' };

async function first(existing = false) {
  const timers = new Map(), nodes = new Map(), calls = [];
  const element = () => ({
    hidden: true, value: '', dataset: {}, parentNode: {}, children: [], textContent: '',
    setAttribute() {}, focus() {}, addEventListener() {}, querySelectorAll() { return []; },
    append(...items) { this.children.push(...items); },
    appendChild(child) { this.append(child); if (child.id) nodes.set(child.id, child); },
    remove() { nodes.delete(this.id); },
    get childElementCount() { return this.children.length; },
  });
  const $ = id => { if (!nodes.has(id)) nodes.set(id, element()); return nodes.get(id); };
  const relay = { state: 'none', on: existing, offline: false, made: 0 };
  const team = () => ({ on: relay.on, first_invite: true, route: 'relay', you_lead: true, people: [], participants: [] });
  const api = async (url, { op, root }) => {
    calls.push([root, op]);
    if (op === 'set') return { team: team() };
    if (op === 'show') return { team: team(), your_name: 'Dee' };
    if (op === 'on' || op === 'off') { relay.on = op === 'on'; return { team: team() }; }
    if (op === 'request') relay.state = 'waiting';
    if (op === 'request' || op === 'request_state') {
      if (relay.offline) throw new Error('Offline');
      return { approval: { state: relay.state } };
    }
    if (op === 'invite') {
      if (!relay.on) throw new Error('Team is off');
      if (relay.state !== 'approved') throw new Error('relay_needs_approval');
      if (relay.delay) await relay.delay;
      relay.made++;
      return { invite: 'made', link: 'demo', words: 'words', team: team() };
    }
    throw new Error(op);
  };
  const S = { home: a.id };
  const env = vm.createContext({
    $, api, S, HOME_PROJECTS: new Map([[a.id, a], [b.id, b]]),
    projectBody: p => ({ root: p.id }), t: key => key, saidIn() {}, say() {},
    needsRestart: () => false, refusedAs: (err, code) => err.message === code,
    show: id => { $(id).hidden = false; }, hide: id => { $(id).hidden = true; },
    document: { createElement: element, addEventListener() {}, querySelectorAll: () => [],
      querySelector: () => ({ dataset: { route: 'relay' } }) },
    setInterval(fn, ms) { timers.set(ms, fn); return ms; }, clearInterval(ms) { timers.delete(ms); },
  });
  $('library').hidden = false;
  $('home-project').hidden = false;
  vm.runInContext(source + '\nthis.WT = WT;', env);
  await env.wtPageInvite(a);
  const done = $('wt-rs-go').onclick();
  await tick();
  assert.equal($('wt-appr-card').hidden, false);
  assert.equal($('wt-invite-card').hidden, true);
  assert.equal(env.WT.busy, false);
  const request = async () => {
    await $('wt-appr-go').onclick();
    assert.equal(relay.on, true, 'waiting must not roll back Home');
    $('wt-appr-done').onclick();
    assert.equal($('wt-appr-card').hidden, true);
  };
  const visit = p => { S.home = p.id; env.WT.p = p; env.wtPageDraw(null); };
  return { $, relay, calls, done, request, visit, call: env.wtCall, invite: env.wtPageInvite, poll: () => timers.get(15000)(), timers };
}

for (const existing of [false, true]) {
  const x = await first(existing);
  await x.request();
  x.relay.offline = true;
  await x.poll();
  assert.equal(x.$('wt-appr-line').children[0], 'Offline');
  x.relay.offline = false;
  x.$('wt-appr-line').children[1].onclick();
  await tick();
  assert.equal(x.$('wt-appr-line').children[0], 'team.approval.waiting');
  x.$('wt-appr-close').onclick();
  x.visit(b);
  x.relay.offline = true;
  await x.poll();
  x.relay.offline = false;
  x.relay.state = 'approved';
  await x.poll();
  assert.equal(x.relay.made, 0, 'do not invite while B is open');
  x.visit(a);
  const resume = x.$('wt-appr-line').children[1];
  assert.equal(resume.textContent, 'team.approval.continue');
  resume.onclick();
  resume.onclick();
  await x.done;
  assert.equal(x.relay.made, 1);
  assert.equal(x.$('wt-link').textContent, 'demo');
  assert.ok(x.calls.every(([root, op]) => root === 'A' && op !== 'off'));
  assert.equal(x.timers.has(15000), false);
  for (const cancel of [false, true]) {
    const y = await first(existing);
    if (cancel) y.$('wt-appr-cancel').onclick();
    else { await y.request(); y.relay.state = 'declined'; await y.poll(); }
    await y.done;
    assert.equal(y.relay.on, existing);
    assert.equal(y.relay.made, 0);
    assert.equal(y.timers.has(15000), false);
  }
}
for (const change of [{ op: 'off' }, { op: 'set', route: 'folder' }]) {
  const changed = await first();
  await changed.request();
  await changed.call(change);
  await changed.done;
  assert.equal(changed.calls.filter(([, op]) => op === 'off').length, change.op === 'off' ? 1 : 0);
  assert.equal(changed.timers.has(15000), false);
}
const board = await first();
await board.request();
board.$('library').hidden = true;
board.relay.state = 'approved';
await board.poll();
assert.equal(board.relay.made, 0, 'a hidden Home must not open an invitation over a board');
board.$('library').hidden = false;
board.visit(a);
board.$('wt-appr-line').children[1].onclick();
await board.done;
assert.equal(board.relay.made, 1);

const here = await first();
await here.request();
here.relay.state = 'approved';
await Promise.all([here.poll(), here.poll()]);
await here.done;
assert.equal(here.relay.made, 1);
// A second project cannot replace the pending action, nor show a late result from A.
const late = await first();
await late.request();
late.visit(b);
await late.invite(b);
await late.$('wt-rs-go').onclick();
assert.equal(late.relay.on, true);
assert.equal(late.timers.has(15000), true);
assert.ok(!late.calls.some(([root, op]) => root === 'A' && op === 'off'));
late.$('wt-rs-cancel').onclick();
late.visit(a);
let deliver;
late.relay.delay = new Promise(resolve => { deliver = resolve; });
late.relay.state = 'approved';
await late.poll();
await tick();
late.visit(b);
deliver();
await late.done;
assert.equal(late.$('wt-invite-card').hidden, true);
assert.equal(late.timers.has(10000), false);
late.visit(a);
late.$('wt-appr-line').children[1].onclick();
assert.equal(late.$('wt-link').textContent, 'demo');
assert.equal(late.relay.made, 1);
console.log('Home invitation approval passed');
