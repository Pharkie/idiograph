"""Area 455: no two cards' outlines ever meet on a board, in any state (nooverlap, 12 December 2026).

Adam, 10 December: "cards do not overlap. It needs to be a much harder rule ... If you drop a card on another card it
stacks, great, but that needs to be an intentional thing", and on 10 December of his GRAVITY board that Put all on the board
and New board each left cards running over the next one's head, and Auto-arrange refusing cards that are in no PET. On
11 December: dragging one card onto another to stack it, the target kept moving.

What is checked, in node on the page's own code: the one layout of loose cards, which New board, Put all on the board and
Auto-arrange of loose cards share, sets cards of any heights, tall ones among them, in rows with no two outlines meeting;
and the room's last word, which moves the lower of two cards that meet, with its neighbours below, down until the margin
stands clear, never a card above, and moves nothing that stands clear. And in a headless browser, on the demo with long
statements, the page itself taken through all loose with none waiting, New board, quotes Off, Short and Full, Auto-arrange of loose
cards selected and with nothing selected, PETs made and arranged, a card of a PET and a loose card gaining lines, a stack
shut, opened and shut, and drops on a card's edge, on a loose card's edge and on a card's middle: after each, no two card
outlines meet, nothing but the dragged card moves during a drag, and the drop on a middle stacks with the target still."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

from . import support
from .support import check as said_check, skip, DEMO_QUESTION


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


STUBS = """
globalThis.$ = () => null;
globalThis.esc = (s) => String(s);
globalThis.escAttr = (s) => String(s);
globalThis.say = () => {};
globalThis.MOD = (e) => !!(e && e.metaKey);
globalThis.api = async () => ({});
"""

HARNESS = r"""
const out = {};
const meets = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
// tall cards among short, as a quote, a long statement and a 2D tag make them
const keys = Array.from({ length: 41 }, (_, i) => `k${i}`);
const sizes = Object.fromEntries(keys.map((k, i) => [k, { w: 200, h: 80 + (i * 37) % 150 }]));
const lay = thLooseSet({ cards: Object.fromEntries(keys.map((k) => [k, { x: 0, y: 0 }])) }, keys, (k) => sizes[k], { x: 100, y: 50 });
const v0 = { cards: Object.fromEntries(keys.map((k) => [k, { x: 0, y: 0 }])), groups: [] };
thLooseSet(v0, keys, (k) => sizes[k], { x: 100, y: 50 });
const boxes = keys.map((k) => ({ k, x: v0.cards[k].x, y: v0.cards[k].y, w: sizes[k].w, h: sizes[k].h }));
let n = 0;
for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) if (meets(boxes[i], boxes[j])) n++;
out.layout = { meeting: n, w: lay.w, h: lay.h, aspect: Math.round((lay.w / lay.h) * 10) / 10, first: [Math.min(...boxes.map((b) => b.x)), Math.min(...boxes.map((b) => b.y))] };
// the room's last word on a column of cards at heights that run into one another
const board = () => ({ cards: { a: { x: 0, y: 0 }, b: { x: 0, y: 100 }, c: { x: 0, y: 150 }, d: { x: 400, y: 0 } }, groups: [], discarded: [], stacks: {}, stickies: [], picks: {} });
const size = (k) => ({ w: 200, h: k === 'a' ? 160 : 90 });
const v = board();
const moves = thRoomClear(v, size);
const bx = Object.keys(v.cards).map((k) => ({ k, x: v.cards[k].x, y: v.cards[k].y, w: 200, h: size(k).h }));
let m = 0;
for (let i = 0; i < bx.length; i++) for (let j = i + 1; j < bx.length; j++) if (meets(bx[i], bx[j])) m++;
out.clear = { meeting: m, ys: [v.cards.a.y, v.cards.b.y, v.cards.c.y, v.cards.d.y], moved: moves.map((s) => s.id) };
const w = board();
w.cards.b.y = 200; w.cards.c.y = 400;
out.clear_still = { moves: thRoomClear(w, size).length };
// one pass on a pile of 120 long cards that all run into one another, timed, and no overlap after
const heavy = { cards: {}, groups: [], discarded: [], stacks: {}, stickies: [], picks: {} };
const hs = {};
for (let i = 0; i < 120; i++) { heavy.cards[`h${i}`] = { x: (i % 4) * 40, y: i * 11 }; hs[`h${i}`] = { w: 200, h: 260 + (i % 5) * 40 }; }
const t0 = Date.now();
const hm = thRoomClear(heavy, (k) => hs[k]);
const hb = Object.keys(heavy.cards).map((k) => ({ x: heavy.cards[k].x, y: heavy.cards[k].y, w: 200, h: hs[k].h }));
let hn = 0;
for (let i = 0; i < hb.length; i++) for (let j = i + 1; j < hb.length; j++) if (meets(hb[i], hb[j])) hn++;
out.heavy = { meeting: hn, ms: Date.now() - t0, moves: hm.length };
// a card lifted out of an open stack, or a drag in hand, leaves the board as it is held
const lifted = board();
TH.lifting = 'c';
out.lifting = thRoomClear(lifted, size).length;
TH.lifting = null;
// two cards side by side at equal tops: the one to the right moves, only as far as it needs
const side = { cards: { a: { x: 0, y: 0 }, b: { x: 150, y: 0 } }, groups: [], discarded: [], stacks: {}, stickies: [], picks: {} };
const sm = thRoomClear(side, () => ({ w: 200, h: 100 }));
out.side = { moved: sm.map((s) => s.id), ys: [side.cards.a.y, side.cards.b.y] };
// After the drop's settle, the room must clear again even when the settle changed no further positions.
TH.v = board();
TH.sizes = Object.fromEntries(Object.keys(TH.v.cards).map((k) => [k, size(k)]));
TH.dropping = true;
thStacksRoom();
const during = TH.v.cards.b.y;
TH.dropping = false;
thRoomFollow();
out.drop = { during, shown: TH.v.cards.b.y, saved: thUnshifted(TH.v).cards.b.y };
console.log(JSON.stringify(out));
"""


def free_port() -> int:
    for port in range(8880, 8900):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 8880 to 8899")


def test_cards_never_overlap(scratch: Path):
    print("\n455. No two cards' outlines ever meet on a board: one layout for loose cards, the room's last word, drops that "
          "settle clear and a drag onto a card's middle moving nothing else (nooverlap, 12 December 2026)")
    import server as server_mod

    base = scratch / "overlap-455"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    if not node:
        skip("455: the page's layouts under node", "node is not on this machine")
        return
    script = support.i18n_js() + STUBS + support.text("apps/idiograph/static/themes.js") + HARNESS
    ran = support.run_node(script, base, "overlap-455.js", timeout=120)
    try:
        o = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("455: the page's own code runs in node", False, (ran.stdout + ran.stderr)[-900:])
        return
    check("455: the one layout of loose cards sets 41 cards of heights from 80 to 229 in rows, no two outlines meeting, "
          "as near the canvas's shape as they go, from the corner it is given (the block's own top-left corner now that the rows are an oval, ovalpile)",
          o["layout"]["meeting"] == 0 and 0.8 <= o["layout"]["aspect"] <= 2.6 and o["layout"]["first"] == [100, 50], o["layout"])
    check("455: the room's last word moves the lower of two cards that meet down until the margin stands clear, a card "
          "above or beside never moving",
          o["clear"]["meeting"] == 0 and o["clear"]["ys"][0] == 0 and o["clear"]["ys"][3] == 0 and o["clear"]["ys"][1] == 170
          and o["clear"]["ys"][2] == 270 and set(o["clear"]["moved"]) == {"b", "c"}, o["clear"])
    check("455: cards already clear of one another are not moved", o["clear_still"]["moves"] == 0, o["clear_still"])
    check("455: the room's last word settles a pile of 120 long cards in one pass, quickly, with no two outlines meeting after, "
          "and stands aside for a card lifted out of an open stack",
          o["heavy"]["meeting"] == 0 and o["heavy"]["ms"] < 3000 and o["heavy"]["moves"] > 0 and o["lifting"] == 0, [o["heavy"], o["lifting"]])
    check("455: of two cards side by side at equal tops the one to the right moves, and only as far as it needs",
          o["side"]["moved"] == ["b"] and o["side"]["ys"] == [0, 110], o["side"])
    check("455: a drop's final view clears overlaps even when the settle left the positions unchanged, while the saved place stays put",
          o["drop"] == {"during": 100, "shown": 170, "saved": 100}, o["drop"])

    exe = support.browser()
    chrome = Path(exe) if exe else None
    if chrome is None or not (support.source("packaging/motion/chrome.mjs")).is_file():
        skip("455: the board's states in a real browser", "no Chrome, Chromium, Brave or Edge on this computer")
        return
    pristine = support.DEMO_SHIPPED
    root = base / "Dogs"
    for name in ("Juno", "Mabel", "Rowan"):
        (root / name / "Working").mkdir(parents=True)
        shutil.copy2(pristine / f"{name} - EN & ES.xlsx", root / name / f"{name} - EN & ES.xlsx")
        for side in (pristine / "Working").glob(f"{name} - *"):
            shutil.copy2(side, root / name / "Working" / side.name)
    shutil.copy2(pristine / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, a canvas project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-12T10:00:00+00:00"}}), encoding="utf-8")
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    cfg = base / "config.json"
    cfg.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                               "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    log = (base / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen([support.sys.executable, str(support.source("server.py")), "--port", str(port), "--no-browser",
                               "--root", str(root), "--config", str(cfg)], env=env, stdout=log, stderr=log)
    try:
        import time
        import urllib.request
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read(10)
                break
            except OSError:
                time.sleep(0.5)
        driver = support.source("tests/areas/a455_overlap_states.mjs")
        ran = support.run_browser([node, str(driver), f"http://127.0.0.1:{port}/"], timeout=170, chrome=exe)
        try:
            states = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("455: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if states.get("hung"):
        check("455: the page's states in a real browser run to the end", False, states)
        return
    counts = {k: v for k, v in states.items() if isinstance(v, dict) and "over" in v}
    check("455: in a real browser, after each state a card's outline can change in, all loose with none waiting, New board, quotes "
          "Off, Short and Full, Auto-arrange of loose cards, PETs made and arranged, a card gaining lines, a stack opened "
          "and shut and a drop on an occupied place, no two card outlines meet, and the places the page saves after opening, New board and "
          "Auto-arrange stand clear without the view's room",
          len(counts) >= 24 and states.get("waiting") == 0 and states.get("loose", 0) >= 30 and all(v["over"] == 0 and v["cards"] >= 30 for v in counts.values()),
          ({k: v for k, v in counts.items() if v["over"] or v["cards"] < 30} or len(counts), states.get("waiting")))
    edges = {k: v for k, v in states.items() if k.endswith("cards moved during the drag") and "edge" in k}
    check("455: during a drag onto a card's edge nothing but the dragged card moves",
          len(edges) == 2 and all(v == 1 for v in edges.values()), edges)
    moved = states.get("a drop on a card's middle, cards moved during the drag")
    check("455: during a drag onto a card's middle nothing but the dragged card moves, and the drop stacks with the target "
          "still", moved == 1 and states.get("stacked") == 1 and states.get("targetMoved") is False,
          {"moved": moved, "stacked": states.get("stacked"), "target": states.get("targetMoved"), "errors": states.get("errors")})
