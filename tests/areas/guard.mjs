// What the browser drivers of areas 457 and 458 share: the guards that make a run end where it stands instead of
// waiting for the suite's 200 seconds (gatefix, 13 December 2026). A step of the page that takes over 25 s, or the whole
// run over 150 s, prints {"hung": true, "step": ..., "out": ...} and ends node, which takes Chrome and its profile with
// it (the exit handler of packaging/motion/chrome.mjs). A run that finishes ends node itself, after Chrome is closed:
// on the Mac, Chrome's crash handler is not Chrome's child but another process of the system's, and it can outlive
// Chrome holding the pipe node reads Chrome's messages from, so node waits for it for ever once its work is done and
// the suite sees a timeout, though every check had run. Found 13 December: areas 457 and 458 timed out in the
// full gate, alone and on a quiet machine, with node idle and no Chrome left.
export function guards(out, { whole = 150000, each = 25000 } = {}) {
  let step = 'launching Chrome';
  const say = (line, code) => {
    // flushed before exit, and exit anyway if the flush never comes
    setTimeout(() => process.exit(code), 5000).unref();
    process.stdout.write(`${line}\n`, () => process.exit(code));
  };
  // never settles, so the code after a hang does not run on while the line is flushed and node ends
  const hang = (what) => { say(JSON.stringify({ hung: true, step: what, out }), 1); return new Promise(() => {}); };
  const timer = setTimeout(() => hang(`the whole run, at: ${step}`), whole);
  // the promise, or an error naming the step once `each` ms have passed; its own timer ends with it, so none is left
  // running after the work is done
  const within = (promise, label, limit = each) => {
    let t;
    const late = new Promise((_, no) => { t = setTimeout(() => no(new Error(`${label} took over ${limit / 1000} s`)), limit); });
    return Promise.race([promise, late]).finally(() => clearTimeout(t));
  };
  // a page whose evaluate, goto and DevTools calls each name their step and give up after `each` ms
  const guarded = (p0) => ({
    ...p0,
    evaluate: (...a) => { step = `evaluate ${String(a[0]).replace(/\s+/g, ' ').slice(0, 70)}`; return within(p0.evaluate(...a), step); },
    goto: (u) => { step = 'loading the app'; return within(p0.goto(u), step); },
    cdp: (...a) => { step = `devtools ${a[0]} ${(a[1] && a[1].type) || ''}`; return within(p0.cdp(...a), step); },
  });
  // the end of a run: Chrome closed (within the same limit), the result as the last line, node ended
  const finish = async (b) => {
    clearTimeout(timer);
    try { step = 'closing Chrome'; await within(b.close(), step); } catch { /* the exit handler ends it */ }
    say(JSON.stringify(out), 0);
  };
  return { hang, within, guarded, finish, at: (what) => { step = what; } };
}
