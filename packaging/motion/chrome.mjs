// What the motion tools share: headless Chrome driven over the DevTools protocol with node's own WebSocket (node 22
// or later), nothing installed, and Home's mark made ready to play on a virtual clock. From the markplay rounds of
// 23 October 2026, moved into the repo on 26 October (motiontools).
import { spawn, execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, existsSync, openSync, closeSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

// Chrome and Date.now use the Unix epoch. Ignore holds outside active drags.
// At 90 ms without movement the board begins to straighten the carried card.
export function dragCadence(frames, drags, epoch) {
  const times = frames.map((f) => (epoch + f.t) * 1000);
  return drags.map(({ start, end }) => {
    const inside = times.filter((t) => t >= start && t <= end);
    let last = start, gap = 0;
    for (const t of [...inside, end]) {
      gap = Math.max(gap, t - last);
      last = t;
    }
    const fps = inside.length * 1000 / Math.max(1, end - start);
    return { ms: end - start, fps: Math.round(fps), gapMs: Math.round(gap),
      stalled: end - start >= 200 && (gap >= 90 || fps < 30) };
  });
}

export const CHROME = process.env.IDIOGRAPH_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

// --name value and --flag from the command line, with defaults. A value that is a number in the defaults is read as one
export function args(defaults, usage) {
  const out = { ...defaults }, argv = process.argv.slice(2);
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '-h' || a === '--help') { console.log(usage); process.exit(0); }
    if (!a.startsWith('--')) { console.error(`not an option: ${a}\n${usage}`); process.exit(2); }
    const key = a.slice(2);
    if (!(key in defaults)) { console.error(`unknown option --${key}\n${usage}`); process.exit(2); }
    if (typeof defaults[key] === 'boolean') { out[key] = true; continue; }
    const v = argv[++i];
    if (v === undefined) { console.error(`--${key} needs a value\n${usage}`); process.exit(2); }
    out[key] = typeof defaults[key] === 'number' ? Number(v) : v;
  }
  return out;
}

// the server's address from --url or --port. Port 8765 is the one a person's own Idiograph runs on, never recorded
export function serverUrl(o) {
  const url = o.url || `http://127.0.0.1:${o.port}/`;
  if (new URL(url).port === '8765') { console.error('port 8765 is the running app\'s own: start a smoke server on another port'); process.exit(2); }
  return url;
}

// Every Chrome this process started and has not closed, with its profile folder. A run that fails, ends early or is
// stopped (Ctrl-C, kill) must leave no Chrome and no profile behind (diskhygiene, 20 November 2026): the signal
// handlers quit each one cleanly over DevTools, which also removes macOS's code-sign clone, and the exit handler
// ends whatever is left, Chrome and the processes listed below it (watchBelow), and deletes the profile, synchronously
const LIVE = new Set();
const DIRS = new Set();
// every process from one `ps` listing, by pid: its parent and its start time (none where there is no `ps`)
export function processes() {
  let listing = '';
  try {
    listing = execFileSync('ps', ['-A', '-o', 'pid=,ppid=,lstart='], { encoding: 'utf8', timeout: 10000, env: { ...process.env, LC_ALL: 'C' } });
  } catch { return new Map(); }
  const table = new Map();
  for (const line of listing.split('\n')) {
    const m = line.trim().match(/^(\d+)\s+(\d+)\s+(.+)$/);
    if (m) table.set(Number(m[1]), { ppid: Number(m[2]), start: m[3].split(/\s+/).join(' ') });
  }
  return table;
}
// Chrome's crash handler (chrome_crashpad_handler of the Chrome app) is not Chrome's child on the Mac but another
// process of the system's, with pid 1 as its parent, started a moment after Chrome and ended by it only some time
// after Chrome has gone, and no flag leaves it out (--disable-crash-reporter and --disable-breakpad change nothing on
// Chrome 158). Found 13 December 2026 (crashpad): it held the pipe node read Chrome's stderr from, so a driver that had
// closed Chrome never ended. Chrome's stderr now goes to a file, and the handlers this launch started are ended with it
const HANDLER_DIR = join(CHROME, '..', '..', 'Frameworks');
export function crashHandlers() {
  let listing = '';
  try {
    listing = execFileSync('ps', ['-A', '-o', 'pid=,ppid=,lstart=,command='], { encoding: 'utf8', timeout: 10000, env: { ...process.env, LC_ALL: 'C' } });
  } catch { return new Map(); }
  const out = new Map();
  for (const line of listing.split('\n')) {
    const m = line.trim().match(/^(\d+)\s+(\d+)\s+(\w{3} \w{3}\s+\d+ [\d:]{8} \d{4})\s+(.*)$/);
    if (!m || !m[4].includes('chrome_crashpad_handler') || !m[4].startsWith(HANDLER_DIR)) continue;
    out.set(Number(m[1]), { ppid: Number(m[2]), start: m[3].split(/\s+/).join(' '), at: Date.parse(m[3]) });
  }
  return out;
}
// the handlers not there before this launch, the system's own children, begun within seconds of it
function ownHandlers(before, startedAt) {
  const own = new Map();
  for (const [pid, h] of crashHandlers()) {
    if (before.has(pid) || h.ppid !== 1 || !(h.at >= startedAt - 2000 && h.at <= startedAt + 8000)) continue;
    own.set(pid, { ppid: h.ppid, start: h.start });
  }
  return own;
}

// the processes below a pid, each with its parent and start time, into `into`. Only while the pid is this process's
// child not yet reaped (exitCode and signalCode null): node reaps it in its own event loop, which a synchronous `ps`
// holds still, so its number cannot be another process's while it is listed
function below(pid, into, table = processes()) {
  const kids = new Map();
  for (const [p, { ppid }] of table) kids.set(ppid, [...(kids.get(ppid) || []), p]);
  const todo = [pid];
  while (todo.length) {
    for (const k of kids.get(todo.pop()) || []) {
      if (into.has(k)) continue;
      into.set(k, table.get(k));
      todo.push(k);
    }
  }
  return into;
}
// SIGKILL each listed process that is still the one listed: the same start time, and the same parent or pid 1 when its
// parent has ended. A number another process has taken since is left alone. Returns the pids killed
export function endListed(listed) {
  if (!listed.size) return [];
  const table = processes(), killed = [];
  for (const [pid, { ppid, start }] of listed) {
    const now = table.get(pid);
    if (!now || now.start !== start || (now.ppid !== ppid && now.ppid !== 1)) continue;
    try { process.kill(pid, 'SIGKILL'); killed.push(pid); } catch { /* gone */ }
  }
  return killed;
}
// The processes below a started browser, listed while it lives (at 100 ms, then every half second, and once more
// before it is killed), because a helper whose parent has ended is handed to pid 1 and no longer shows below it, and
// once the browser is reaped its number may be another process's. `end()` kills the browser and then only those
// listed, each while it is still the same process, so a browser that had ended before it was listed has nothing
// killed for it (diskfix, 20 November 2026). The browser stays in this process's own process group, so a kill of that
// group takes it too
export function watchBelow(proc, extra = () => new Map()) {
  const listed = new Map();
  const alive = () => proc.pid && proc.exitCode === null && proc.signalCode === null;
  const look = () => { if (alive()) below(proc.pid, listed); for (const [p, v] of extra()) if (!listed.has(p)) listed.set(p, v); return listed; };
  // A process scan is synchronous. During a live take it can stall both the
  // pointer and screencast acknowledgements past the board's 90 ms tilt reset.
  // Keep explicit scans on close, including when a take fails.
  const casts = new Set();
  const poll = () => { if (!casts.size) look(); };
  const first = setTimeout(poll, 100), every = setInterval(poll, 500);
  const screencast = async (id, method, send) => {
    const starting = method === 'Page.startScreencast';
    if (starting) casts.add(id);
    try {
      return await send();
    } catch (error) {
      if (starting) casts.delete(id);
      throw error;
    } finally {
      if (method === 'Page.stopScreencast') casts.delete(id);
    }
  };
  first.unref(); every.unref();
  const end = () => {
    clearTimeout(first); clearInterval(every);
    look();
    if (alive()) { try { proc.kill('SIGKILL'); } catch { /* already gone */ } }
    return endListed(listed);
  };
  return { look, end, listed, screencast };
}
function reapAll() {
  for (const h of LIVE) { h.below.end(); try { rmSync(h.profile, { recursive: true, force: true }); rmSync(h.errPath, { force: true }); } catch { /* gone */ } }
  LIVE.clear();
  for (const d of DIRS) { try { rmSync(d, { recursive: true, force: true }); } catch { /* gone */ } }
  DIRS.clear();
}
let handlers = false;
function installHandlers() {
  if (handlers) return;
  handlers = true;
  process.on('exit', reapAll);
  for (const [sig, code] of [['SIGINT', 130], ['SIGTERM', 143], ['SIGHUP', 129]]) {
    process.on(sig, async () => {
      try { await Promise.race([Promise.all([...LIVE].map((h) => h.close())), new Promise((ok) => setTimeout(ok, 8000))]); } catch { /* the exit handler reaps */ }
      process.exit(code);
    });
  }
}

// a scratch folder this process removes when it ends, whatever stops it (`rmSync` it earlier when its work is done)
export function tempDir(prefix) {
  installHandlers();
  const d = mkdtempSync(join(tmpdir(), prefix));
  DIRS.add(d);
  return d;
}

// Chrome on a fresh profile asks macOS for its keychain and shows "Keychain Not Found" on the screen unless it is told
// to use a mock one and no store (every launch of Chrome in the repo passes both, area 436 checks)
export const KEYCHAIN_FLAGS = ['--use-mock-keychain', '--password-store=basic'];
const STARTUP_MS = 35000;
const CONNECT_MS = 5000;

export async function launch(viewport = null) {
  const sizeFlags = viewport ? [`--force-device-scale-factor=${viewport.scale}`,
    `--window-size=${viewport.width},${viewport.height}`] : [];
  if (!existsSync(CHROME)) throw new Error(`no Chrome at ${CHROME} (set IDIOGRAPH_CHROME)`);
  installHandlers();
  const profile = mkdtempSync(join(tmpdir(), 'idiograph-motion-'));
  const before = new Set(crashHandlers().keys()), startedAt = Date.now();
  // Chrome's messages go to a file, never a pipe: its crash handler can outlive it holding a pipe's end
  const errPath = `${profile}.stderr`, errFd = openSync(errPath, 'w');
  const proc = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run',
    '--no-default-browser-check', '--hide-scrollbars', '--mute-audio', '--disable-extensions', ...KEYCHAIN_FLAGS, ...sizeFlags, 'about:blank'],
    { stdio: ['ignore', 'ignore', errFd] });
  closeSync(errFd);
  const handle = { proc, profile, errPath, close: null, below: watchBelow(proc, () => ownHandlers(before, startedAt)) };
  LIVE.add(handle);
  let ws = null, id = 0;
  const waiting = new Map(), listeners = [];
  const stderr = () => { try { return readFileSync(errPath, 'utf8'); } catch { return ''; } };
  const failed = (reason) => {
    const detail = stderr().trim().slice(-700);
    return new Error(detail ? `${reason}\n${detail}` : reason);
  };
  const disconnected = () => {
    for (const { fail, method } of waiting.values()) fail(failed(`Chrome closed its DevTools connection during ${method}`));
    waiting.clear();
  };
  const send = (method, params = {}, sessionId) => new Promise((ok, fail) => {
    if (ws.readyState !== WebSocket.OPEN) { fail(failed(`Chrome's DevTools connection is closed (${method})`)); return; }
    const n = ++id;
    ws.send(JSON.stringify({ id: n, method, params, ...(sessionId ? { sessionId } : {}) }));
    waiting.set(n, { ok, fail, method });
  });
  const close = async () => {
    handle.below.look(); // its helpers as they stand before it is asked to quit
    if (ws) { try { await Promise.race([send('Browser.close'), new Promise((ok) => setTimeout(ok, 3000))]); } catch { /* already gone */ } try { ws.close(); } catch { /* closed */ } }
    await new Promise((ok) => {
      if (!proc.pid || proc.exitCode !== null || proc.signalCode !== null) return ok();
      const done = () => { clearTimeout(timer); proc.off('exit', done); ok(); };
      const timer = setTimeout(done, 5000);
      proc.once('exit', done);
      if (!ws) proc.kill('SIGTERM');
    });
    handle.below.end();
    // Windows can still hold Account Web Data briefly after Chrome exits. Retry only
    // removal of this launch's profile, letting a persistent lock fail the check.
    rmSync(profile, { recursive: true, force: true, maxRetries: process.platform === 'win32' ? 5 : 0 });
    rmSync(errPath, { force: true });
    LIVE.delete(handle);
  };
  handle.close = close;
  try {
    const wsUrl = await new Promise((ok, fail) => {
      const clear = () => {
        clearTimeout(timeout);
        clearInterval(poll);
        proc.off('exit', exited);
        proc.off('error', errored);
      };
      const exited = (code, signal) => { clear(); fail(failed(`Chrome quit (${signal || code})`)); };
      const errored = (error) => { clear(); fail(error); };
      const timeout = setTimeout(() => {
        clear();
        fail(failed(`Chrome did not open its DevTools port in ${STARTUP_MS / 1000} s`));
      }, STARTUP_MS);
      const poll = setInterval(() => {
        const m = stderr().match(/DevTools listening on (ws:\/\/\S+)/);
        if (m) { clear(); ok(m[1]); }
      }, 50);
      proc.once('exit', exited);
      proc.once('error', errored);
    });
    ws = new WebSocket(wsUrl);
    await new Promise((ok, fail) => {
      const connected = () => { clearTimeout(timer); ok(); };
      const unavailable = () => { clearTimeout(timer); fail(failed('Could not connect to Chrome DevTools')); };
      const timer = setTimeout(unavailable, CONNECT_MS);
      ws.onopen = connected;
      ws.onerror = unavailable;
      ws.onclose = unavailable;
    });
  } catch (err) { await close(); throw err; }
  ws.onopen = null;
  ws.onerror = disconnected;
  ws.onclose = disconnected;
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && waiting.has(msg.id)) {
      const { ok, fail } = waiting.get(msg.id); waiting.delete(msg.id);
      msg.error ? fail(new Error(`${msg.error.message} ${msg.error.data || ''}`)) : ok(msg.result);
    } else if (msg.method) for (const l of listeners) l(msg);
  };
  // a page of its own size, device scale and colour scheme, motion never reduced
  const newPage = async ({ width, height = 800, scale = 1, scheme = 'light' }) => {
    const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
    const s = (m, p) => send(m, p, sessionId);
    const errors = [], loads = [];
    listeners.push((msg) => {
      if (msg.sessionId !== sessionId) return;
      if (msg.method === 'Runtime.exceptionThrown') { const d = msg.params.exceptionDetails; errors.push(String(d.exception?.description || d.text)); }
      if (msg.method === 'Page.loadEventFired') loads.splice(0).forEach((f) => f());
    });
    await s('Page.enable'); await s('Runtime.enable');
    const size = (h) => s('Emulation.setDeviceMetricsOverride', { width, height: h, deviceScaleFactor: scale, mobile: false });
    await size(height);
    await s('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }, { name: 'prefers-reduced-motion', value: 'no-preference' }] });
    const evaluate = async (fn, arg) => {
      const expression = typeof fn === 'function' ? `(${fn})(${arg === undefined ? '' : JSON.stringify(arg)})` : fn;
      const r = await s('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    };
    return {
      errors, evaluate, resize: size,
      // the page's own DevTools calls and its events, for a tool that drives the page (clip.mjs)
      cdp: (method, params) => method === 'Page.startScreencast' || method === 'Page.stopScreencast'
        ? handle.below.screencast(sessionId, method, () => s(method, params)) : s(method, params),
      on: (method, fn) => listeners.push((msg) => { if (msg.sessionId === sessionId && msg.method === method) fn(msg.params); }),
      initScript: (source) => s('Page.addScriptToEvaluateOnNewDocument', { source }),
      goto: async (url) => { const loaded = new Promise((ok) => loads.push(ok)); await s('Page.navigate', { url }); await loaded; },
      wait: (ms) => new Promise((ok) => setTimeout(ok, ms)),
      waitVisible: async (sel, ms = 20000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
          if (await evaluate((q) => { const e = document.querySelector(q); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; }, sel)) return;
          await new Promise((ok) => setTimeout(ok, 100));
        }
        throw new Error(`${sel} never showed`);
      },
      style: (css) => evaluate((c) => { const st = document.createElement('style'); st.textContent = c; document.head.appendChild(st); }, css),
      shot: async (path, clip) => {
        const r = await s('Page.captureScreenshot', { format: 'png', ...(clip ? { clip: { ...clip, scale: 1 } } : {}) });
        writeFileSync(path, Buffer.from(r.data, 'base64'));
      },
    };
  };
  return { newPage, close };
}

// The page's own requestAnimationFrame held: each __advance(ms) moves a virtual clock on and runs what was queued,
// so a recording takes as long as it needs and every frame is exactly 1/fps apart. The session's mark flag is set so
// Home does not play a way of its own on load
export const CLOCK = `(() => {
  sessionStorage.setItem('idiograph.homeMark', '1');
  let vt = 0, queue = [];
  window.requestAnimationFrame = (cb) => { queue.push(cb); return queue.length; };
  window.__advance = (ms) => { vt += ms; const q = queue; queue = []; for (const cb of q) cb(vt); return queue.length; };
})();`;

// the page's 5 s safety (style.css, home-mark-safe) runs on the wall clock, which a frame by frame recording outruns
export const NO_SAFETY = 'html.home-mark-due .wordmark .pe .lockup > use, html.home-mark-due .wordmark .pe .lockup > path, html.home-mark-due .wordmark .pe .pe-stamp { animation: none !important; }';

// Home open at a width with the mark at rest and the clock held, ready for homeMarkPlay(way)
export async function openHome(browser, url, { width, height = 800, scale = 1, scheme = 'light', clock = true }) {
  const page = await browser.newPage({ width, height, scale, scheme });
  await page.initScript(clock ? CLOCK : "sessionStorage.setItem('idiograph.homeMark', '1');");
  await page.goto(url);
  await page.waitVisible('.wordmark .pe .lockup');
  await page.wait(1200);
  return page;
}

// IDIOGRAPH's ink in the lockup's units: for each x (step 0.05) the topmost and lowest y inside the name's stroke,
// or null over a gap. Run in the page. The bounce solver and the frame checker read it
export function inkProfile() {
  const lock = document.querySelector('.wordmark .pe .lockup'), name = lock.querySelector(':scope > path');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  p.setAttribute('d', name.getAttribute('d')); p.setAttribute('stroke-width', '1.3'); p.setAttribute('stroke', 'black');
  p.setAttribute('stroke-linecap', 'square'); p.setAttribute('stroke-linejoin', 'miter'); p.setAttribute('fill', 'none');
  lock.appendChild(p);
  const out = [];
  for (let x = 18; x <= 108.5; x += 0.05) {
    let top = null, bot = null;
    for (let y = 1.5; y <= 14; y += 0.025) {
      const pt = lock.createSVGPoint(); pt.x = x - 19.2; pt.y = y - 12.5;
      if (p.isPointInStroke(pt)) { if (top === null) top = y; bot = y; }
    }
    out.push([+x.toFixed(2), top === null ? null : +top.toFixed(3), bot === null ? null : +bot.toFixed(3)]);
  }
  p.remove();
  return out;
}
