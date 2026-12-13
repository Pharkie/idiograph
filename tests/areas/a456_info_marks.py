"""Area 456: the (i) info marks open their explanation (infomark, 13 December 2026).

Adam, 10 December: the (i) beside each nudge in the statements tab's View menu turned the pointer into a question mark and a
click did nothing. The causes were two. The tip is `position: fixed`, and the menu kept the transform of its `rise` entrance
(`animation-fill-mode: both`), which makes the menu the containing block of a fixed descendant, so the tip lay in the menu's own
box, offset by the menu's corner and clipped by its scroll, never to be seen; and the tip showed on `:focus` alone, which
Safari and the app's WKWebView never give a button on a click. Now one piece in shell.js, `infoMark` and `infoTipsWire`, draws
and wires every mark: hover and keyboard focus show the tip, a click opens it and a second click shuts it, Escape and a press
elsewhere shut it, and it lies inside the window.

Checked in node on the page's own code (a click toggles, Escape shuts it and is taken, a press outside shuts it), and in
Playwright's Chromium and WebKit on the demo, WebKit being the stand-in for the app's WKWebView."""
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


HARNESS = r"""
const out = {};
const marks = [];
const listeners = {};
const mk = () => {
  const cls = new Set(); const attrs = {};
  const tip = { classList: { contains: (c) => c === 'info-tip' }, offsetWidth: 300, offsetHeight: 60, style: {},
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 0 }) };
  const m = { classList: { add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c),
      toggle: (c, on) => { if (on === undefined ? !cls.has(c) : on) cls.add(c); else cls.delete(c); return cls.has(c); } },
    setAttribute: (k, v) => { attrs[k] = v; }, getAttribute: (k) => attrs[k], nextElementSibling: tip, tip, cls,
    getBoundingClientRect: () => ({ left: 900, right: 920, top: 100, bottom: 120 }), contains: (n) => n === m };
  m.closest = (s) => (s === '.info-mark' ? m : null);
  marks.push(m); return m;
};
globalThis.window = { innerWidth: 1280, innerHeight: 800, addEventListener: (k, f) => { (listeners['w' + k] ||= []).push(f); } };
globalThis.document = { querySelectorAll: () => marks.filter((m) => m.cls.has('open')),
  addEventListener: (k, f) => { (listeners[k] ||= []).push(f); } };
globalThis.esc = (s) => String(s); globalThis.escAttr = (s) => String(s);
infoTipsWire();
const a = mk(), b = mk();
const fire = (k, e) => (listeners[k] || []).forEach((f) => f(e));
const click = (m) => { let stopped = false; fire('click', { target: m, preventDefault() {} }); };
click(a); out.open1 = a.cls.has('open') && a.getAttribute('aria-expanded') === 'true';
click(a); out.shut2 = !a.cls.has('open') && a.getAttribute('aria-expanded') === 'false';
click(a); click(b); out.one_at_a_time = !a.cls.has('open') && b.cls.has('open');
let taken = 0;
fire('wkeydown', { key: 'Escape', preventDefault() { taken++; }, stopImmediatePropagation() { taken++; } });
out.escape = !b.cls.has('open') && taken === 2;
taken = 0;
fire('wkeydown', { key: 'Escape', preventDefault() { taken++; }, stopImmediatePropagation() { taken++; } });
out.escape_free = taken === 0;
click(a); fire('pointerdown', { target: { closest: () => null } });
out.outside = !a.cls.has('open');
click(a); fire('pointerdown', { target: a });
out.on_mark_stays = a.cls.has('open');
console.log(JSON.stringify(out));
"""


def free_port() -> int:
    for port in range(8841, 8860):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 8841 to 8859")


def test_info_marks(scratch: Path):
    print("\n456. The (i) info marks open their explanation: hover, a click and a second click, Escape and a press outside, "
          "inside the window (infomark, 13 December 2026)")
    import server as server_mod

    base = scratch / "infomarks-456"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    if not node:
        skip("456: the info marks under node", "node is not on this machine")
        return
    shell = support.text("family/static/shell.js")
    a = shell.index("const INFO_ICON")
    piece = shell[a:]
    script = "const INFO_ICON = '';\n" + piece[piece.index("/* The (i) info mark"):] + HARNESS
    ran = support.run_node(script, base, "info-456.js", timeout=60)
    try:
        o = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("456: the shared info mark code runs in node", False, (ran.stdout + ran.stderr)[-900:])
        return
    check("456: in node, a click opens a mark's tip and a second click shuts it, one tip is open at a time",
          o["open1"] and o["shut2"] and o["one_at_a_time"], o)
    check("456: in node, Escape shuts an open tip and is taken so the menu stays, and is left alone with none open; a press "
          "elsewhere shuts it and a press on the mark does not", o["escape"] and o["escape_free"] and o["outside"] and o["on_mark_stays"], o)
    check("456: every info mark is drawn by the one piece, infoMark, and no other code writes one",
          "class=\"info-mark\"" not in support.text("apps/idiograph/static/distil.js", "apps/sift/static/sift.js",
                                                    "apps/trace/static/trace.js", "family/static/search.js"), "")

    root = base / "Dogs"
    pristine = support.DEMO_SHIPPED
    for name in ("Juno", "Mabel", "Rowan"):
        (root / name / "Working").mkdir(parents=True)
        shutil.copy2(pristine / f"{name} - EN & ES.xlsx", root / name / f"{name} - EN & ES.xlsx")
        for side in (pristine / "Working").glob(f"{name} - *"):
            shutil.copy2(side, root / name / "Working" / side.name)
    shutil.copy2(pristine / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, a canvas project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-13T10:00:00+00:00"}}), encoding="utf-8")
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
        shot = os.environ.get("IDIOGRAPH_INFOMARK_SHOT", "")
        cmd = [node, str(support.source("tests/areas/a456_info_marks.mjs")), f"http://127.0.0.1:{port}/"] + ([shot] if shot else [])
        ran = support.run_browser(cmd, timeout=170)
        try:
            states = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("456: the page in a real browser runs", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if states.get("none"):
        skip("456: the info marks in a real browser", "Playwright is not installed on this computer")
        return
    for engine in ("chromium", "webkit"):
        s = states.get(engine, {})
        if s.get("none"):
            skip(f"456: the info marks in {engine}", s["none"])
            continue
        check(f"456: in {engine}, hovering a nudge's mark shows its explanation beside the mark, inside the window and not cut "
              "by the menu", bool(s.get("hover", {}).get("shown") and s["hover"]["inside"] and s["hover"]["beside"]
                                   and s["hover"]["seen"]), s.get("hover") or s)
        check(f"456: in {engine}, a click opens the explanation and a second click shuts it, and it lies inside the window",
              bool(s.get("click1", {}).get("shown") and s["click1"]["inside"] and s["click1"]["open"]
                   and not s["click2"]["shown"] and not s["click2"]["open"] and s["click3"]["shown"]), {k: s.get(k) for k in ("click1", "click2", "click3")})
        check(f"456: in {engine}, Escape shuts the explanation and leaves the View menu open, and a press outside shuts it "
              "and the menu", bool(not s.get("escape", {}).get("open") and s["escape"]["menu"] and not s["outside"]["shown"]
                                   and not s["outside"]["menu"]), {k: s.get(k) for k in ("escape", "outside")})
