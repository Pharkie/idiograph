"""Area 378: a card dragged on a large PETs board keeps the frame rate (boardperf, 13 November 2026).

Adam, 13 November, on a participant's PETs board of about 105 statements in the Mac app: "the frame rate seems very
low as I drag it left and right. The tilting seems very clunky in a way it didn't before." On every frame of a drag
the board placed everything again and with it drew the close pairs' lines afresh, none while a drag lasts, as two
SVG layers rebuilt from their markup under a clip the size of the whole board, so WebKit, the Mac window's engine,
painted all of the board on screen again on every frame. The more of the board the screen holds, the longer each
frame: the same 105 cards at 60% took about 25 ms a frame laid out square, as the whole board's Auto-arrange has laid
boards out since 13 November, and 17 laid out as one long column, where the screen gives one every 16.7.
Here, in WebKit through packaging/wk_shot.swift, on an invented participant, Wren, learning to keep bees at fifty,
112 statements with their quotes, 105 cards showing in six PETs of sixteen sub-PETs and seven stacked, the whole
board arranged, served by the app's own handler, at 1587 by 1234 with the scroll bars a mouse brings and the
transitions running, a card dragged left and right across the PETs for two seconds with the pointer emulated in the
page keeps its median frame at 20 ms or less and none over 50 ms, tried once more when the machine's load starves
the window (and up to four times in all when only the frame limits failed and the load average was half the cores
or more, flakes, 19 December 2026: a single frame can wait over 50 ms for a core on a busy Mac while the median stays
at 17), adds or removes nothing in the board after the drag's first frame and reads no layout as the pointer
moves. The lines drawn afresh every frame, as they were, put back on the same board rebuild them, which the watch
sees.

Since perfreview (13 November 2026, Adam's recording of a PET dragged by its title, uneven from frame to frame with
holds and jumps): a PET dragged by its title across the same board, its cards and sub-PETs with it, keeps the same
pace after the frame that picks it up, each thing it carries drawn in a layer of its own while it moves, and both
drags move an even step a frame, each frame's step within 0.7 to 1.35 of an even hand's for eight frames in ten, the
pointer's place taken a moment before each frame from the moves either side of then. Each frame taking the latest
move as it is, as it did, put back on the same board steps unevenly, which the watch sees.

Since dragfix (19 November 2026): a PET dragged by its title is drawn out of the board's world while it moves, in
the carry over it, so WebKit no longer lifts the whole board into a layer of its own as it is picked up, a frame of
75 to 115 ms there, and nothing is left in the carry after Esc, while one card dragged alone stays in the world.

GitHub's hosted macOS runner has no graphics card and draws the same drag of one card at a median of 23 to 27 ms, so
there, and nowhere else, the card drag's limits are the RUNNER_ ones below (idg-823c, 22 December 2026). It also sets
Reduce Motion, which would take away the easing this area is about, so the page is told there is no such wish. With
motion on, the title's drag there has a late frame or two over 50 ms at the same median, so its limit on those is the
runner's own too (23 December 2026).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import openpyxl

from . import support
from .support import check, skip

# The median frame a drag may take. A screen's frame is 16.7 ms and the page's own median sits at 16 to 18 on a
# quiet Mac, so 20 leaves it room against the Mac's load (smallfix19, 19 November 2026), where a drag twice as slow fails
MEDIAN_MS = 20
# A drag whose frame limits fail on a busy machine is measured again, up to this many times in all, where the machine's
# one-minute load average was this share of its cores or more when the failed attempt finished (flakes, 19
# December 2026, idg-gvtq): the limits stay, and a quiet machine has two attempts as before
STARVED_LOAD = 0.5
MAX_LOADED_ATTEMPTS = 4
# GitHub's hosted macOS runner, for the drag of one card alone, measured on runs 50694237282 (20 December 2026),
# 50173005732 (17 December, two attempts) and 50814952219 (21 December, one attempt printed): medians 23, 27, 25 and
# 25 ms, 4, 4, 4 and 5 frames over 50 ms in 64 to 73 frames of the two seconds, the longest 89, 98, 83 and 79 ms.
# A drag about a third slower than the runner's own fails, and the other limits are as on a Mac
RUNNER_MEDIAN_MS = 33       # 23 to 27 ms seen
RUNNER_STALLS = 8           # frames over 50 ms: 4 or 5 seen
RUNNER_LONGEST_MS = 150     # 79 to 98 ms seen
RUNNER_FRAMES = 55          # 64 to 73 frames seen
# The same runner, for the PET dragged by its title, on runs 51203382021 and 51229532218 (23 December 2026, six
# attempts, all with motion on): medians 17 to 19 ms, so that limit stays 20, and 2, 0, 1, 1, 1 and 1 frames
# over 50 ms after the pickup, the longest frame of all, the pickup's among them, 116 to 188 ms
RUNNER_TITLE_LATE = 3
RUNNER_TITLE_LONGEST_MS = 250
RUNNER_TITLE_FRAMES = 70    # 85 to 112 frames seen


def hosted_mac(env=None) -> bool:
    """True on GitHub's own macOS runner, by the three names Actions sets there, and nowhere else."""
    env = os.environ if env is None else env
    return (env.get("GITHUB_ACTIONS") == "true" and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("RUNNER_OS") == "macOS")


def smooth_title(m: dict, hosted: bool) -> bool:
    """A PET's drag by its title keeps the frame rate: the median the same everywhere, and no frame over 50 ms after
    the pickup but the few the hosted runner may have."""
    late, longest, frames = ((RUNNER_TITLE_LATE, RUNNER_TITLE_LONGEST_MS, RUNNER_TITLE_FRAMES) if hosted
                             else (0, float("inf"), 80))
    return (bool(m) and m.get("dragging") is True and m.get("frames", 0) >= frames and m.get("median", 99) <= MEDIAN_MS
            and m.get("over50late", 99) <= late and m.get("max", 999) <= longest)


OPEN = ["The first hive in the garden", "My hands in the gloves", "The smell of the smoker", "Being stung on the wrist",
        "The queen with her dot of paint", "Lifting a full super", "The cold in February", "Learning to read a frame",
        "My back the day after", "The swarm in the plum tree", "The first jar of honey", "My son watching from the door",
        "The hum when the lid comes off", "Being the slowest in the class", "The rain on the roof of the shed",
        "Talking to them before I open up"]
TAIL = ["felt like being let into a secret nobody had told me about, and I kept it close for weeks.",
        "made me clumsy at first and then, slowly, less so, until my hands knew what to do before I did.",
        "was the part of the week I kept for myself and told nobody about, not even my sister.",
        "showed me how much I had stopped trying new things since the shop closed and the house went quiet.",
        "frightened me more than I let anyone see, and I went back out to them the next morning anyway.",
        "was something I could not explain to the others at work, so I stopped trying to."]
N = 112
TALK = [f"{OPEN[n % len(OPEN)]} {TAIL[(n // len(OPEN)) % len(TAIL)]}" for n in range(N)]
# six PETs: their own statements, then sub-PETs of mixed sizes, 105 in all, and seven more stacked under others
PLAN = [("Becoming someone who keeps bees", 3, [10, 6, 4]), ("The hive as a place of her own", 2, [8, 5, 7, 3]),
        ("A body that learns slowly", 4, [9, 2]), ("Fear, and going back anyway", 0, [6, 6, 5]),
        ("Who she is among the others", 5, [4, 3]), ("Time measured by the seasons", 1, [7, 5])]
SUBS = ["The first weeks", "What the teacher saw", "Others watching", "Mornings alone", "A word for it", "The cold",
        "Hands and back", "Getting it wrong", "The swarm", "Going back", "In the club", "Smoke", "The plum tree",
        "Honey", "The shed", "Stings"]
DESCRIBED = ("What she found she could still learn, slowly and in front of others, when nobody expected her to, and "
             "what it cost her to be seen getting it wrong in the garden, week after week")

# The pointer in the page: an offscreen WebKit window takes no mouse moves, so the press goes to the card and the
# moves to the canvas, which holds the pointer while a button is down, as a mouse's do. WebKit keeps :hover on what
# was pressed while the button is down, so nothing else takes it as the card passes. Counted while the drag runs: the
# frames, by requestAnimationFrame, what is added to or taken from the board after its first frame, and the reads
# of the layout made as the pointer moves
DRAG_INIT = r"""
// the drags here are watched with motion on: GitHub's macOS runner sets Reduce Motion (actions/runner-images,
// configure-system.sh), which the page reads before easing what is let go, so a drop there eased nothing
(() => {
  const real = window.matchMedia.bind(window);
  window.matchMedia = (q) => (String(q).includes('prefers-reduced-motion') ? real('not all') : real(q));
})();
window.__bd = {
  reads: 0, inMove: false,
  wrap() {
    if (this.wrapped) return;
    this.wrapped = true;
    const self = this;
    const watch = (fn) => function (...a) { if (self.inMove) self.reads += 1; return fn.apply(this, a); };
    const P = Element.prototype, H = HTMLElement.prototype;
    for (const m of ['getBoundingClientRect', 'getClientRects']) P[m] = watch(P[m]);
    for (const g of ['offsetWidth', 'offsetHeight', 'offsetLeft', 'offsetTop']) {
      const d = Object.getOwnPropertyDescriptor(H, g);
      Object.defineProperty(H, g, { configurable: true, get: watch(d.get) });
    }
    for (const g of ['clientWidth', 'clientHeight', 'scrollWidth', 'scrollHeight']) {
      const d = Object.getOwnPropertyDescriptor(P, g);
      Object.defineProperty(P, g, { configurable: true, get: watch(d.get), set: d.set });
    }
    window.getComputedStyle = watch(window.getComputedStyle);
    const efp = document.elementFromPoint;
    document.elementFromPoint = watch(function (x, y) { return efp.call(document, x, y); });
  },
  pe(type, x, y) {
    return new PointerEvent(type, { bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y, pointerId: 1,
      pointerType: 'mouse', isPrimary: true, button: type === 'pointermove' ? -1 : 0, buttons: 1 });
  },
  sleep(ms) { return new Promise((r) => setTimeout(r, ms)); },
  async settled(carry) {
    const end = performance.now() + 4000;
    while (carry?.childElementCount && performance.now() < end) await this.sleep(25);
  },
  // a card in a PET as near the canvas's middle as leaves room to swing `amp` either way
  pick(amp) {
    const sb = document.getElementById('th-stage').getBoundingClientRect();
    let best = null, bd = Infinity;
    for (const c of document.querySelectorAll('#th-world .th-card.in')) {
      const b = c.getBoundingClientRect(), cx = b.left + b.width / 2, cy = b.top + b.height / 2;
      if (cx - amp < sb.left + 20 || cx + amp > sb.right - 20 || cy < sb.top + 40 || cy > sb.bottom - 40) continue;
      const d = Math.hypot(cx - (sb.left + sb.width / 2), cy - (sb.top + sb.height / 2));
      if (d < bd) { bd = d; best = { el: c, x: Math.round(cx), y: Math.round(cy) }; }
    }
    return best;
  },
  // a PET's title, a label of no parent, as near the canvas's middle as leaves room to swing `amp` either way
  pickTitle(amp) {
    const sb = document.getElementById('th-stage').getBoundingClientRect();
    const parents = thParents(TH.v);
    let best = null, bd = Infinity;
    for (const [id, el] of Object.entries(TH.els.labels)) {
      if (parents[id]) continue;
      const b = el.getBoundingClientRect(), cx = b.left + Math.min(40, b.width / 2), cy = b.top + b.height / 2;
      if (cx - amp < sb.left + 10 || cx + amp > sb.right - 10 || cy < sb.top + 20 || cy > sb.bottom - 20) continue;
      const d = Math.hypot(cx - (sb.left + sb.width / 2), cy - (sb.top + sb.height / 2));
      if (d < bd) { bd = d; best = { el, x: Math.round(cx), y: Math.round(cy) }; }
    }
    return best;
  },
  async drag(ms = 2000, amp = 420, kind = 'card') {
    this.wrap();
    const stage = document.getElementById('th-stage');
    const p = kind === 'title' ? this.pickTitle(amp) : this.pick(amp);
    if (!p) return { error: 'no ' + kind };
    const frames = [];
    const rows = [];
    let stop = false;
    let t0 = null;
    const z = TH.view.z;
    // what each frame drew of what is dragged, read the next frame from its own style, so nothing is laid out
    const tx = () => { const m = /^(-?[\d.]+)px/.exec(p.el.style.translate || ''); return m ? Number(m[1]) * z : 0; };
    const tick = (t) => {
      frames.push(t);
      if (t0 !== null && TH.drag) rows.push({ t, ideal: amp * Math.sin((2 * Math.PI * (t - t0)) / 1400), at: tx() });
      if (!stop) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    await this.sleep(50);
    t0 = performance.now();
    p.el.dispatchEvent(this.pe('pointerdown', p.x, p.y));
    let added = 0, first = true;
    const world = document.getElementById('th-world');
    const count = (list) => { for (const r of list) added += r.addedNodes.length + r.removedNodes.length; };
    const mo = new MutationObserver(count);
    this.reads = 0;
    while (performance.now() - t0 < ms) {
      await this.sleep(8);
      const t = performance.now() - t0;
      const x = Math.round(p.x + amp * Math.sin((2 * Math.PI * t) / 1400));
      const y = Math.round(p.y + 60 * Math.sin((2 * Math.PI * t) / 3780));
      // once the drag is under way, as a move then only hands itself to the next frame
      this.inMove = !!TH.drag;
      stage.dispatchEvent(this.pe('pointermove', x, y));
      this.inMove = false;
      // the drag's first frame draws what a drag shows, and from then on it is watched
      if (first && TH.drag && t > 100) { first = false; mo.observe(world, { subtree: true, childList: true }); }
    }
    stop = true;
    const dragging = !!TH.drag;
    // what the drag carries, drawn out of the world while it moves (dragfix), and what is left there after Esc
    const carry = document.getElementById('th-carry');
    const carried = carry ? carry.querySelectorAll('.dragging').length : -1;
    const inWorld = world.querySelectorAll('.dragging').length;
    count(mo.takeRecords());
    mo.disconnect();
    thDragCancel();
    TH.press = null;
    // what Esc eases back is drawn in the carry while it eases (pickup), so the carry is read once that is done
    await this.settled(carry);
    const carryLeft = carry ? carry.childElementCount : -1;
    const d = [];
    for (let i = 1; i < frames.length; i += 1) if (frames[i] > t0 + 100) d.push(frames[i] - frames[i - 1]);
    const s = d.slice().sort((a, b) => a - b);
    // after the pickup, the frame that lifts what is picked up, which for a theme draws its layers
    const late = [];
    for (let i = 1; i < frames.length; i += 1) if (frames[i - 1] > t0 + 150) late.push(frames[i] - frames[i - 1]);
    // each frame's step of what is dragged against an even hand's over the frame it was drawn for, where the hand
    // moves three pixels or more, the middle eight in ten of them
    const r = [];
    const live = rows.filter((x) => x.t > t0 + 200);
    for (let i = 2; i < live.length; i += 1) {
      const hand = live[i - 1].ideal - live[i - 2].ideal;
      if (Math.abs(hand) >= 3) r.push((live[i].at - live[i - 1].at) / hand);
    }
    r.sort((a, b) => a - b);
    const q = (f) => (r.length ? Math.round(r[Math.min(r.length - 1, Math.floor(f * r.length))] * 100) / 100 : null);
    return { kind, dragging, frames: d.length, median: Math.round(s[Math.floor(s.length / 2)] * 10) / 10,
      max: Math.round(s[s.length - 1] * 10) / 10, over50: d.filter((x) => x > 50).length, over50late: late.filter((x) => x > 50).length,
      added, reads: this.reads, carried, inWorld, carryLeft,
      steps: r.length, even: [q(0.1), q(0.9)] };
  },
  // a PET picked up by its title, moved a little and let go (pickup): what lands is in the carry while it eases,
  // and once it has settled everything is back in the world, the drop one step of undo that puts the board back
  async drop() {
    const stage = document.getElementById('th-stage');
    const p = this.pickTitle(250);
    if (!p) return { error: 'no title' };
    const was = JSON.stringify(TH.v);
    const undo = TH.undo.length;
    p.el.dispatchEvent(this.pe('pointerdown', p.x, p.y));
    for (let i = 1; i <= 12; i += 1) { stage.dispatchEvent(this.pe('pointermove', p.x + 3 * i, p.y + i)); await this.sleep(16); }
    await this.sleep(60);
    stage.dispatchEvent(this.pe('pointerup', p.x + 36, p.y + 12));
    TH.press = null;
    const carry = document.getElementById('th-carry');
    let easing = -1;
    if (carry) {
      easing = 0;
      const motion = new MutationObserver(() => {
        easing = Math.max(easing, carry.querySelectorAll('.th-card.easing, .th-label.easing').length);
      });
      motion.observe(carry, { subtree: true, attributes: true, attributeFilter: ['class'] });
      await this.settled(carry);
      motion.disconnect();
    }
    const world = document.getElementById('th-world');
    const after = { easing, carryLeft: carry ? carry.childElementCount : -1, cards: world.querySelectorAll('.th-card').length,
      steps: TH.undo.length - undo, moved: JSON.stringify(TH.v) !== was, left: document.querySelectorAll('.dragging, .easing, .landing').length };
    thUndo(true);
    await this.settled(carry);
    return Object.assign(after, { back: JSON.stringify(TH.v) === was, carryAfterUndo: carry ? carry.childElementCount : -1,
      cardsAfterUndo: world.querySelectorAll('.th-card').length });
  },
};
"""

# each frame taking the latest move as it is, as a drag did until perfreview, where the pointer's place is taken a
# moment before the frame from the moves either side of then
OLD_STEP = "(() => { window.thDragAt = () => null; return 1; })()"
# the lines drawn afresh on every frame of a drag, as they were until boardperf
OLD_LINES = ("(() => { const f = thLinksDraw; window.thLinksDraw = (d) => { for (const id of ['th-links', 'th-linkends']) "
             "{ const s = document.getElementById(id); if (s) s.thDrawn = null; } return f(d); }; return 1; })()")


def make_workbook(root: Path, folder: str, speaker: str) -> Path:
    """Wren's annotated workbook, a statement to each of her 112 turns, one line long to four."""
    import workbook as wb_mod
    case = root / folder
    (case / "Source").mkdir(parents=True)
    raw = openpyxl.Workbook()
    first = raw.active
    first.title = "Initial"
    first.append(["Name", "Timestamp", "Transcript"])
    for n, said in enumerate(TALK):
        first.append(["Interviewer", f"00:{(n // 2) % 60:02d}:{(n % 2) * 30 + 4:02d}", "And then?"])
        first.append([speaker, f"00:{(n // 2) % 60:02d}:{(n % 2) * 30 + 20:02d}", said])
    source = case / "Source" / f"{folder} - interview.xlsx"
    raw.save(source)
    return wb_mod.create_from_source(source, case / f"{folder} - EN & ES.xlsx")


def statement(n: int, said: str) -> str:
    return " ".join((said.rstrip(".") + ", " + said).split()[:5 + 5 * (n % 4)])


def test_board_drag(scratch: Path):
    print("\n378. A card dragged on a large PETs board keeps the frame rate, 13 November: in WebKit, 105 cards in six "
          "PETs, two seconds of dragging within a screen's frame, nothing drawn afresh, no layout read on a move")
    import platform
    import threading
    from http.server import ThreadingHTTPServer
    import cli
    import locks
    import server as server_mod
    import themes

    actions = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "macOS"}
    check("378: the card drag's wider limits are GitHub's hosted macOS runner's alone, so a Mac, a runner of one's own "
          "or a Linux or Windows runner keeps 20 ms and no frame over 50",
          hosted_mac(actions) and not hosted_mac({}) and not any(
              hosted_mac({**actions, name: other}) for name, other in (
                  ("GITHUB_ACTIONS", "false"), ("RUNNER_ENVIRONMENT", "self-hosted"), ("RUNNER_OS", "Linux"),
                  ("RUNNER_OS", "Windows"))), str(actions))
    seen = {"dragging": True, "frames": 102, "median": 18, "over50late": 1, "max": 116}
    check("378: a PET's drag by its title may have a few late frames on that runner alone, and one slower than the runner's "
          "own still fails there, by its median, its late frames, its longest or too few frames",
          smooth_title(seen, True) and not smooth_title(seen, False) and smooth_title({**seen, "over50late": 0}, False)
          and not any(smooth_title({**seen, **slow}, True) for slow in (
              {"median": 21}, {"over50late": 4}, {"max": 251}, {"frames": 69}, {"dragging": False})), str(seen))

    swiftc = shutil.which("swiftc")
    if platform.system() != "Darwin" or not swiftc:
        skip("378: a card dragged on a large PETs board in the Mac's own window engine", "WebKit's window engine is the Mac's alone")
        return

    base = scratch / "board-drag-378"
    shutil.rmtree(base, ignore_errors=True)
    root = base / "Bees"
    root.mkdir(parents=True)
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Bees", "research_question": "How do adults experience learning to keep bees?",
        "agents": {"allowed": True, "at": "2026-11-13T09:00:00+00:00"}}), encoding="utf-8")
    book = make_workbook(root, "P1 - Wren", "Wren")
    config_file = base / "config-378.json"
    config_file.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Interviewer", "corpus": "",
                                       "gravity_reference": "", "corpus_exclude": [], "card_quotes": True}), encoding="utf-8")

    def run(*args):
        return cli.run(["--config", str(config_file), "--root", str(root), *args])

    # every statement and its quote written as an agent writes a passage's, then the board built and arranged
    wrote = []
    spec = base / "spec.json"
    for n, said in enumerate(TALK):
        quote = " ".join(said.split()[-(6 + 3 * (n % 3)):]).rstrip(".")
        spec.write_text(json.dumps({"pairs": [{"statement": statement(n, said), "quote": quote}]}), encoding="utf-8")
        wrote.append(run("turn", "write", "Wren", "Initial", str(3 + 2 * n), "--from", str(spec), "--note", "Quote",
                         "--tool", "Claude Code")[0])
    made = run("board", "fresh", "Wren", "--start", "empty", "--note", "A board to build", "--tool", "Claude Code")
    f = next((root / "P1 - Wren" / "Working").glob("* - EN & ES.themes.json"))
    name = themes.current_version(json.loads(f.read_text(encoding="utf-8")))["name"]
    ids = iter(range(1, N + 1))
    ops, s_i = [], 0
    for p, (title, own, subs) in enumerate(PLAN, start=1):
        ops.append({"op": "make", "ref": f"p{p}", "title": title, "inside": None, "members": [f"ES{next(ids)}" for _ in range(own)]})
        for s, size in enumerate(subs, start=1):
            ops.append({"op": "make", "ref": f"p{p}s{s}", "title": SUBS[s_i % len(SUBS)], "inside": f"p{p}",
                        "members": [f"ES{next(ids)}" for _ in range(size)]})
            if s_i % 4 == 1:
                ops.append({"op": "describe", "label": f"p{p}s{s}", "description": DESCRIBED})
            s_i += 1
    ops += [{"op": "stack", "items": [f"ES{k}"], "under": u}
            for k, u in zip(range(106, N + 1), ["ES5", "ES20", "ES33", "ES48", "ES61", "ES77", "ES90"])]
    ops.append({"op": "arrange", "way": "grid"})
    spec.write_text(json.dumps({"operations": ops}), encoding="utf-8")
    built = run("board", "apply", "Wren", name, "--ops", str(spec), "--note", "Build", "--tool", "Claude Code")
    if any(wrote) or made[0] or built[0]:
        check("378: the invented board is built through the command line", False, (built[1] + built[2])[-400:])
        return

    tool = next((p for p in (scratch / "a376-wk_shot", scratch / "a192-wk_shot") if p.exists()), None)
    if tool is None:
        tool = scratch / "a378-wk_shot"
        compiled = subprocess.run([swiftc, "-O", str(support.source("packaging/wk_shot.swift")), "-o", str(tool)],
                                  capture_output=True, text=True, encoding="utf-8", timeout=600)
        if compiled.returncode != 0:
            check("378: wk_shot builds for the WebKit check", False, compiled.stderr[-400:])
            return

    hosted = hosted_mac()
    median_ms, stalls_max, longest_ms, frames_min = ((RUNNER_MEDIAN_MS, RUNNER_STALLS, RUNNER_LONGEST_MS, RUNNER_FRAMES)
                                                     if hosted else (MEDIAN_MS, 0, float("inf"), 80))
    if hosted:
        print(f"  note  378 on GitHub's macOS runner: the card drag may take {median_ms} ms a median frame, {stalls_max} frames "
              f"over 50 ms and none over {longest_ms}, over at least {frames_min} frames; the title's {RUNNER_TITLE_LATE} "
              f"frames over 50 ms after the pickup, none over {RUNNER_TITLE_LONGEST_MS}, over at least {RUNNER_TITLE_FRAMES}")

    open_js = f"Promise.resolve(openThemes({json.dumps(str(book))}, 'library')).then(() => document.querySelectorAll('#th-world .th-card').length)"
    steps = [{"js": open_js, "waitFor": "#th-world .th-card", "wait": 1500},
             {"js": "__bd.drag(1000)", "wait": 500},
             {"js": "__bd.drag(2000)", "wait": 500},
             {"js": "__bd.drag(2000, 250, 'title')", "wait": 500},
             {"js": OLD_STEP, "wait": 100},
             {"js": "__bd.drag(2000)", "wait": 500},
             {"js": OLD_LINES, "wait": 100},
             {"js": "__bd.drag(1000)", "wait": 100},
             {"js": "__bd.drop()", "wait": 100}]
    steps_file = base / "steps.json"
    steps_file.write_text(json.dumps(steps), encoding="utf-8")

    def drive():
        kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, locks.WAIT)
        httpd = None
        try:
            server_mod.CONFIG_PATH = config_file
            server_mod.ROOT_OVERRIDE = str(root)
            server_mod.STATE_MEMORY = {"recent": []}
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server_mod.Handler)
            threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
            ran = subprocess.run([str(tool), "--url", f"http://127.0.0.1:{httpd.server_address[1]}/", "--out", str(base / "wk"),
                                  "--steps", str(steps_file), "--width", "1587", "--height", "1234", "--scale", "1",
                                  "--no-still", "--init", DRAG_INIT, "--timeout", "120"],
                                 capture_output=True, text=True, encoding="utf-8", timeout=180)
        finally:
            if httpd:
                httpd.shutdown()
                httpd.server_close()
            server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, locks.WAIT = kept
        said = {}
        for line in ran.stdout.splitlines():
            if line.startswith("js ") and ": " in line:
                try:
                    said[int(line[3:line.index(":")])] = json.loads(line[line.index(":") + 2:])
                except ValueError:
                    pass
        return ran, said

    # the drag of one card, whose limits are the runner's own on GitHub's Mac
    def smooth_card(m: dict) -> bool:
        return (bool(m) and m.get("dragging") is True and m.get("frames", 0) >= frames_min and m.get("median", 99) <= median_ms
                and m.get("over50", 99) <= stalls_max and m.get("max", 999) <= longest_ms)

    # each frame's step of what is dragged against an even hand's, the middle eight in ten, within a band of it
    def even(m: dict) -> bool:
        e = (m or {}).get("even") or [None, None]
        return (m or {}).get("steps", 0) >= 50 and e[0] is not None and e[0] >= 0.7 and e[1] <= 1.35

    def held(said: dict) -> bool:
        return smooth_card(said.get(2)) and smooth_title(said.get(3), hosted) and even(said.get(2)) and even(said.get(3))

    loads: list = []

    def load_now():
        try:
            return os.getloadavg()
        except OSError:
            return None

    def measured(attempt: int):
        before = load_now()
        run, data = drive()
        # the load is read after the drive too, and the retry judged on the one that has just failed
        after = load_now()
        loads.append(after[0] if after else None)
        words = "/".join(f"{value:.2f}" for value in before) if before else "unavailable"
        print(f"  note  378 attempt {attempt}, load average {words}"
              + (f" before and {after[0]:.2f} after" if after else "") + f", WebKit exit {run.returncode}: "
              f"card {data.get(2)}, PET title {data.get(3)}")
        return run, data

    def behaviour_checks(said: dict) -> list:
        m, title, uneven, old, dropped = (said.get(i) or {} for i in (2, 3, 5, 7, 8))
        seen = uneven.get("dragging") is True and not even(uneven)
        # On GitHub's Mac, at its 23 to 27 ms frames, the old way's steps can come out as even as the new way's (run
        # 50173005732 drew them within 0.83 to 1.09), so the watch cannot see it there: None, which is a skip below
        blind = hosted and not seen and uneven.get("dragging") is True
        return [
            ("378: a PET dragged by its title is drawn out of the board's world while it moves, its cards and labels in "
                  "a layer of their own over it, so WebKit never lifts the whole board into a layer as it is picked up, and "
                  "after Esc nothing is left there, and since pickup one card dragged alone goes there too (dragfix, pickup)",
                  title.get("carried", 0) >= 10 and title.get("inWorld") == 0 and title.get("carryLeft") == 0
                  and m.get("carried") == 1 and m.get("inWorld") == 0 and m.get("carryLeft") == 0,
                  f"title {title.get('carried')} carried, {title.get('inWorld')} in the world, {title.get('carryLeft')} left; "
                  f"card {m.get('carried')} carried, {m.get('inWorld')} in the world"),
            ("378: each frame taking the latest move as it is, as a drag did until perfreview, put back on the same board "
                  "steps unevenly, which the watch sees", None if blind else seen, f"{uneven}"),
            ("378: while the card is dragged nothing is added to the board or taken from it after the drag's first frame, "
                  "the close pairs' lines among it, and the pointer's moves read no layout",
                  m.get("added") == 0 and m.get("reads") == 0, f"{m}"),
            ("378: the lines drawn afresh on every frame of a drag, as they were until boardperf, rebuild them on the same "
                  "board, which the watch sees", old.get("dragging") is True and old.get("added", 0) > 0, f"{old}"),
            ("378: a PET let go by its title lands drawn in the carry while it eases, so WebKit never lifts the whole board "
                  "into a layer in the frames after a drop, and once it has settled every card is back in the world and the carry "
                  "is empty; the drop is one step of undo, and Undo puts the board back as it was (pickup)",
                  dropped.get("easing", 0) >= 10 and dropped.get("carryLeft") == 0 and dropped.get("cards") == said.get(0)
                  and dropped.get("steps") == 1 and dropped.get("moved") is True and dropped.get("left") == 0
                  and dropped.get("back") is True and dropped.get("carryAfterUndo") == 0 and dropped.get("cardsAfterUndo") == said.get(0),
                  f"{dropped}"),
        ]

    def stalled(run, said: dict) -> bool:
        """Only the frame limits failed: it exited 0, both drags were under way with frames enough and stepped evenly,
        and what was over was a median or a frame. Any other failure is not given another attempt."""
        both = (said.get(2) or {}, said.get(3) or {})
        return (run.returncode == 0 and all(x.get("dragging") is True and x.get("frames", 0) >= floor
                                            for x, floor in zip(both, (frames_min, RUNNER_TITLE_FRAMES if hosted else 80)))
                and even(both[0]) and even(both[1]) and not held(said))

    def starved() -> bool:
        """The machine was busy when the attempt that has just failed finished: its one-minute load average was half
        its cores or more (the gate's own failures, 19 December, had 8.5 and 7.6 on ten), where one frame in a drag
        can wait over 50 ms for a core while the median stays at 17, as in 4 of 19 attempts at loads of 17 to 80
        (flakes, idg-gvtq)."""
        one = loads[-1] if loads else None
        return one is not None and one >= STARVED_LOAD * (os.cpu_count() or 1)

    ran, said = measured(1)
    # under a full gate's load the offscreen window can be starved of frames, which says nothing of the page: once
    # more, and on a busy machine up to MAX_LOADED_ATTEMPTS, the limits as they were. Attempts beyond the second go
    # only to a failure of the frame limits, never to any other, and a machine quiet when the attempt failed gets the
    # two there always were, so a drag that is slow on a quiet machine still fails.
    attempt = 1
    while (ran.returncode != 0 or not held(said)) and (
            attempt < 2 or (attempt < MAX_LOADED_ATTEMPTS and stalled(ran, said) and starved())):
        # A completed drive's behavioural failures must not be replaced by a later drive's successful checks.
        if ran.returncode == 0 and (said.get(0) != 105 or any(ok is not None and not ok for _, ok, _ in behaviour_checks(said))):
            break
        attempt += 1
        ran, said = measured(attempt)
    m, title = said.get(2) or {}, said.get(3) or {}
    check("378: in WebKit at 1587 by 1234, a card dragged left and right across a board of 105 cards in six PETs for two "
          "seconds keeps its median frame at 20 ms or less, a screen's frame being 16.7, and none over 50 ms",
          ran.returncode == 0 and said.get(0) == 105 and smooth_card(m), f"{said.get(0)} {m} {ran.stdout[-300:]} {ran.stderr[-300:]}")
    check("378: a PET dragged by its title across the same board, fifteen cards and labels with it, keeps its median "
          "frame at 20 ms or less and none over 50 ms after the frame that picks it up (perfreview)",
          ran.returncode == 0 and smooth_title(title, hosted), f"{title}")
    check("378: what is dragged moves an even step a frame, each frame's step within 0.7 to 1.35 of an even hand's for "
          "eight frames in ten, the card and the PET alike (perfreview)", even(m) and even(title),
          f"card {m.get('even')} over {m.get('steps')}, title {title.get('even')} over {title.get('steps')}")
    for name, ok, detail in behaviour_checks(said):
        if ok is None:
            skip(name, "on GitHub's hosted macOS runner the old way's steps came out even, so the watch waits for a Mac "
                 f"that can see it: {detail}")
        else:
            check(name, ok, detail)
