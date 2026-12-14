"""Area 477: a stack's quote, chosen from any statement in the stack (idg-j9g, 14 December 2026).

Adam, 12 December: "the best quote that represents the whole stack might be on ES 3 or 4 rather than necessarily the top
card ... the ES I've chosen to be on the top card is the best description of that stack, but the quote that best fulfils
it could be on any of the ES cards." On the 14th, from the drawings: the Inspector lists the whole stack under its top,
with one round button for the stack's quote (A), and a Stack's quote button on the top card opens the same list over the
board (C), "almost a shortcut for using the inspector side panel". The chosen quote is the one the top carries, on its
card ("17:58 from ES24"), in the PETs table and in every export, cited with its own statement's place. None chosen is
the top's own, as before. A statement that leaves the stack takes its quote out of the choice, and Undo puts it back.
Agents choose it the same way, `{"op": "stack_quote", "item": "ES24"}`, with a dry run and a revision in History.

What is checked: the board's model (kept, dropped when its statement leaves, carried when another is put on top, moved
with the keys), the outline and the PET draft, print and Word documents carrying the chosen quote with its place, the
agents' op and its dry run, refusals and board show, and in a headless browser on the demo: the Inspector's list and the
card's give the same result, the card and the Inspector's Quote say whose quote it is, the Table carries it, unstacking
and Undo, a save and a reload, and after it the PET draft of the demo board."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

from . import support
from .support import check as said_check, skip, DEMO_QUESTION
from .a214_close_pairs import made_book


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def free_port() -> int:
    """A port of this area's own, 9400 to 9419."""
    for port in range(9400, 9420):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9400 to 9419")


def test_stack_quote(scratch: Path):
    """Runs with the settings file a Path of its own in the scratch folder, put back after, so no area run before it
    can leave this area a CONFIG_PATH that is not one (the full gate, 14 December 2026)."""
    import server as server_mod
    was = server_mod.CONFIG_PATH
    server_mod.CONFIG_PATH = scratch / "477-settings.json"
    try:
        _stack_quote(scratch)
    finally:
        server_mod.CONFIG_PATH = was


def _stack_quote(scratch: Path):
    print("\n477. A stack's quote: chosen from any statement in the stack, in the Inspector and from the card, carried by "
          "its top to the card, the PETs table and the exports with its own place, and by agents (idg-j9g, 14 December 2026)")
    import cli
    import mcp_server
    import server as server_mod
    import themes
    import themes_print
    import themes_word

    # ── A. the model, on a small workbook of its own
    root = scratch / "stackquote-root"
    shutil.rmtree(root, ignore_errors=True)
    case = root / "Wren"
    (case / "Working").mkdir(parents=True)
    book = case / "Wren - EN & ES.xlsx"
    made_book(book)
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Bees, a stack's quote project", "agents": {"allowed": True, "at": "2026-12-14T12:00:00+00:00"}}), encoding="utf-8")
    cfg = scratch / "stackquote-config.json"
    cfg.write_text(json.dumps({"root": str(root), "interviewer": "Ivo"}), encoding="utf-8")
    read = themes.read_cards(book)
    keys = [c["key"] for c in read["cards"]]
    A, L, B, C, D = keys[:5]
    sids = themes.short_ids(read["cards"])
    by_key = {c["key"]: c for c in read["cards"]}
    cards = {k: {"x": (i % 3) * 210, "y": (i // 3) * 100, "text": by_key[k]["text"]} for i, k in enumerate(keys)}
    board0 = {"id": "v1", "name": "Board 1", "cards": cards, "discarded": [], "picks": {}, "stacks": {A: [L, B]},
              "groups": [{"id": "g1", "label": "Being trusted by the hive", "members": [A, C, D], "x": 0, "y": -40}]}
    themes.save(book, board0, "Wren")
    themes_file = themes.themes_path(book)

    def board() -> dict:
        return next(b for b in support.board_file(themes_file)["boards"] if b["id"] == "v1")

    v = themes.normalise(board())
    chosen, top = themes.set_stack_quote(v, B)
    check("477: a statement under a top made the stack's quote names it by its top, and the top's own takes the choice back",
          top == A and chosen.get("stack_quotes") == {A: B} and themes.stack_quote_of(chosen, A) == B
          and "stack_quotes" not in themes.set_stack_quote(chosen, A)[0] and themes.set_stack_quote(v, C)[1] is None,
          chosen.get("stack_quotes"))
    check("477: a choice whose statement is not in that top's stack is dropped when the board is read",
          "stack_quotes" not in themes.normalise(dict(v, stack_quotes={A: C, C: B, "gone": B})), "")
    out_of = themes.take_out(chosen, [B])
    check("477: the chosen statement taken out of the stack takes its quote out of the choice", "stack_quotes" not in out_of, "")
    moved = themes.make_top(chosen, L)
    to_b = themes.make_top(chosen, B)
    check("477: another put on top keeps the stack's quote under the new top, and the chosen one put on top carries its own",
          moved.get("stack_quotes") == {L: B} and "stack_quotes" not in to_b, [moved.get("stack_quotes"), to_b.get("stack_quotes")])
    shift = lambda rk: f"{rk.rpartition(':')[0]}:{int(rk.rpartition(':')[2]) + 1}" if rk.startswith("Initial:") else rk
    themes.save(book, chosen, "Wren")
    after_move = themes._moved(board(), shift)
    a2, b2 = (f"Initial:{int(k.split(':')[1]) + 1}:0" for k in (A, B))
    check("477: the stack's quote moves with its rows when rows move", after_move.get("stack_quotes") == {a2: b2},
          after_move.get("stack_quotes"))
    check("477: the stack's quote is part of a revision's state", "stack_quotes" in themes.state_of(themes.normalise(board())), "")
    other = {"id": "v2", "name": "Board 2", "cards": cards, "discarded": [], "picks": {}, "stacks": {},
             "groups": [{"id": "g1", "label": "Elsewhere", "members": [C], "x": 0, "y": 0}]}
    copied, _ = themes.copy_into(chosen, "g1", other)
    plain_copy, _ = themes.copy_into(themes.set_stack_quote(chosen, A)[0], "g1", dict(other, stacks={A: [L, B]}, stack_quotes={A: L}))
    check("477: a theme copied to another board brings each stack's chosen quote with its stack, and a stack with none "
          "chosen there takes none, whatever the target had (review 4)",
          copied.get("stacks", {}).get(A) == [L, B] and copied.get("stack_quotes") == {A: B} and "stack_quotes" not in plain_copy,
          [copied.get("stack_quotes"), plain_copy.get("stack_quotes")])

    # ── B. what the exports carry: the chosen quote with its own place
    tree = themes.outline(read, board())
    top_s = next(s for t in tree["themes"] for s in t["statements"] if s["key"] == A)
    b_quote = themes.own_quote(read["quotes"], B)
    place = ", ".join(x for x in (by_key[B]["sheet"], b_quote.get("time") or by_key[B]["time"]) if x)
    check("477: the outline's top carries the chosen statement's quote, its key and its place",
          top_s["quote"] == b_quote["text"] and top_s.get("quote_key") == B and themes.quote_place(top_s) == place,
          {k: top_s.get(k) for k in ("quote", "quote_key", "quote_time", "quote_sheet")})
    md = "\n".join(themes.said_line(top_s))
    html = themes_print.statement_html(top_s)
    word = json.dumps(themes_word.statement_blocks(top_s), ensure_ascii=False)
    data = themes_print.statement_data(top_s)
    bare = themes.bare(b_quote["text"])
    check("477: the PET draft, the print view, its table's data and the Word document each set the chosen quote with its place",
          bare in md and f"({place})" in md and bare in html and place in html
          and bare in word and f"({place})" in word and f"({place})" in data["quote"], [md, html[-300:]])
    # the canvas PDF and picture: the chosen quote with its own timecode and "from ES" as the card on screen has it,
    # and the top's own when the chosen statement has no quote or its line has gone, as the other exports (review 1, 2)
    import canvas_out
    st = themes.state(book, "Wren")
    item = lambda s: next(k for k in canvas_out.typst_data(s, "Wren", quotes="short")["cards"] if k["key"] == A)
    it = item(st)
    a_bare = themes.bare(themes.own_quote(read["quotes"], A)["text"])
    gone = item(dict(st, cards=[dict(c, missing=True) if c["key"] == B else c for c in st["cards"]]))
    unquoted = item(dict(st, stack_quotes={A: L}))
    check("477: the canvas PDF's top carries the chosen quote with its own timecode and \"from\" its ES number",
          it["quote"] == bare and it.get("qfrom") == f"{by_key[B]['time']} from {sids[B]}", {k: it.get(k) for k in ("quote", "qfrom", "time")})
    try:
        pdf = canvas_out.typeset_canvas(canvas_out.typst_data(st, "Wren", quotes="short"), "pdf")
        check("477: the canvas PDF with a stack's quote from another statement typesets", pdf[:5] == b"%PDF-", pdf[:20])
    except ImportError as e:
        skip("477: the canvas PDF typesets", f"no Typst engine here: {e}")
    check("477: on the canvas PDF a chosen statement whose line has gone, or that has no quote, gives the top its own back",
          gone["quote"] == a_bare and not gone.get("qfrom") and unquoted["quote"] == a_bare and not unquoted.get("qfrom"), [gone, unquoted])
    lone = next(s for t in themes.outline(read, dict(board(), stack_quotes={A: L}))["themes"] for s in t["statements"] if s["key"] == A)
    check("477: the exports' outline agrees: a chosen statement with no quote gives the top its own",
          themes.bare(lone["quote"]) == a_bare and not lone.get("quote_key"), lone)
    own = dict(top_s, quote_key=None)
    check("477: a top's own quote is cited by nothing more than its statement's place, as before",
          themes.quote_place(own) == "" and "(" not in themes.said_line(own)[1], themes.said_line(own))

    # ── C. the agents' op: a dry run, the op, refusals, board show
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY)
    try:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = cfg, str(root)
        server_mod.STATE_MEMORY = {"recent": []}
        # a save from the page sends the field even empty, as the page does, to take a choice off
        themes.save(book, dict(themes.set_stack_quote(board(), A)[0], stack_quotes={}), "Wren")

        def run(*args):
            return cli.run(["--root", str(root), "--config", str(cfg), *args])

        def answer(*args):
            code, out, err = run(*args, "--json")
            return code, (support.plain(json.loads(out)) if out.strip() else {}), err

        def ops(*operations) -> str:
            path = scratch / "stackquote-ops.json"
            path.write_text(json.dumps({"request": "Choose the stack's quote", "operations": list(operations)}), encoding="utf-8")
            return str(path)

        start = themes_file.read_bytes()
        revisions = len(board().get("history") or [])
        code, dry, err = answer("board", "apply", "Wren", "v1", "--ops", ops({"op": "stack_quote", "item": sids[B]}), "--dry-run")
        check("477: stack_quote's dry run says what it would do and writes nothing",
              code == 0 and dry.get("dry_run") is True and themes_file.read_bytes() == start and sids[B] in dry.get("said", ""),
              (str(dry) + err)[:300])
        code, done, err = answer("board", "apply", "Wren", "v1", "--ops", ops({"op": "stack_quote", "item": sids[B]}),
                                 "--note", "Choose the stack's quote", "--tool", "Claude Code")
        after = board()
        check("477: stack_quote makes the statement's quote the stack's, with a revision in History from before it",
              code == 0 and after.get("stack_quotes") == {A: B} and len(after.get("history") or []) == revisions + 1
              and not after["history"][-1]["state"].get("stack_quotes"), (str(done) + err)[:300])
        code, shown, _ = answer("board", "show", "Wren", "v1")
        top_shown = next((s for t in shown.get("themes", []) for s in t["statements"] if s["key"] == A), {})
        _, words, _ = run("board", "show", "Wren", "v1")
        check("477: board show gives the top its stack_quote by id, its quote that one's, and says it in words",
              top_shown.get("stack_quote") == sids[B] and top_shown.get("quote") == b_quote["text"]
              and f"The stack's quote is {sids[B]}'s." in words, {k: top_shown.get(k) for k in ("stack_quote", "quote")})
        held = themes_file.read_bytes()
        code1, said1, err1 = answer("board", "apply", "Wren", "v1", "--ops", ops({"op": "stack_quote", "item": sids[B]}),
                                    "--note", "x", "--tool", "Claude Code")
        code2, said2, err2 = answer("board", "apply", "Wren", "v1", "--ops", ops({"op": "stack_quote", "item": sids[C]}),
                                    "--note", "x", "--tool", "Claude Code")
        check("477: the quote already chosen, or a statement in no stack, is refused with nothing written",
              code1 != 0 and code2 != 0 and themes_file.read_bytes() == held
              and "already" in str(said1.get("error") or "") + err1 and "no stack" in str(said2.get("error") or "") + err2,
              (err1 + err2)[:300])
        code3, said3, err3 = answer("board", "apply", "Wren", "v1", "--ops", ops({"op": "stack_quote", "item": sids[L]}), "--dry-run")
        code4, said4, err4 = answer("board", "apply", "Wren", "v1", "--ops", ops({"op": "stack_quote", "item": sids[L]}),
                                    "--note", "x", "--tool", "Claude Code")
        check("477: a stacked statement with no quote is refused for the stack's quote, in a dry run too, with nothing written "
              "(review 2)",
              code3 != 0 and code4 != 0 and themes_file.read_bytes() == held and board().get("stack_quotes") == {A: B}
              and all("has no quote" in str(x.get("error") or "") + e for x, e in ((said3, err3), (said4, err4))),
              (str(said3) + err3 + str(said4) + err4)[:400])
        code, _, err = answer("board", "apply", "Wren", "v1", "--ops", ops({"op": "stack_quote", "item": sids[A]}),
                              "--note", "Its own again", "--tool", "Claude Code")
        check("477: naming the top gives the stack its own quote again", code == 0 and not board().get("stack_quotes"), err[:200])
        tool = next(x for x in mcp_server.TOOLS if x["name"] == "board_apply")
        check("477: the MCP's board_apply names the op", "stack_quote" in json.dumps(tool), "")
        page = dict(themes.normalise(board()), stack_quotes={A: B})
        themes.save(book, page, "Wren")
        old_page = dict(themes.normalise(board()))
        old_page.pop("stack_quotes")
        themes.save(book, old_page, "Wren")
        check("477: a save from a page before the stack's quote keeps the file's", board().get("stack_quotes") == {A: B}, "")
        themes.save(book, dict(themes.normalise(board()), stack_quotes={}), "Wren")
        check("477: a save that sends none takes it off", not board().get("stack_quotes"), "")
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = kept

    # ── D. in a headless browser on the demo
    node = shutil.which("node")
    exe = support.browser()
    if not node or not exe or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("477: the stack's quote in a real browser", "no node, or no Chrome, Chromium, Brave or Edge on this computer")
        return
    base = scratch / "stack-quote-477"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    pristine = support.DEMO_SHIPPED
    droot = base / "Dogs"
    for name in ("Juno", "Mabel", "Rowan"):
        (droot / name / "Working").mkdir(parents=True)
        shutil.copy2(pristine / f"{name} - EN & ES.xlsx", droot / name / f"{name} - EN & ES.xlsx")
        for side in (pristine / "Working").glob(f"{name} - *"):
            shutil.copy2(side, droot / name / "Working" / side.name)
    shutil.copy2(pristine / "idiograph-gets.json", droot / "idiograph-gets.json")
    (droot / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, a stack's quote project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-14T12:00:00+00:00"}}), encoding="utf-8")
    juno = droot / "Juno" / "Juno - EN & ES.xlsx"
    jread = themes.read_cards(juno)
    jkeys = {c["key"] for c in jread["cards"]}
    top, under, key = "Initial:51:0", ["Initial:47:0", "Initial:49:0", "Initial:53:0"], "Initial:49:0"
    if not {top, *under} <= jkeys:
        check("477: the demo's Juno has the four statements the stack is made of", False, sorted(jkeys)[:12])
        return
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    dcfg = base / "config.json"
    dcfg.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                                "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                                "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    log = (base / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen([support.sys.executable, str(support.source("server.py")), "--port", str(port), "--no-browser",
                               "--root", str(droot), "--config", str(dcfg)], env=env, stdout=log, stderr=log)
    try:
        import time
        import urllib.request
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read(10)
                break
            except OSError:
                time.sleep(0.5)
        driver = support.source("tests/areas/a477_stack_quote.mjs")
        ran = support.run_browser([node, str(driver), f"http://127.0.0.1:{port}/", top, ",".join(under), key],
                                  timeout=200, chrome=exe)
        try:
            s = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("477: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if s.get("hung") or s.get("failed"):
        said_check("477: the page's states in a real browser run to the end", False, json.dumps(s, default=str)[-1400:])
        return
    st, ins, und, crd = s["start"], s["inspector"], s["undone"], s["card"]
    want_list = [top] + sorted(under, key=lambda k: int(k.split(":")[1]))
    check("477: selecting the top lists the stack in the Inspector, the top first then the stacked in transcript order, "
          "the top's own chosen, and the card has its Stack's quote button",
          [x[0] for x in st["list"]] == want_list and st["list"][0][1] == "true" and st["head"] == "Stack of 4"
          and st["button"] and not st["from"] and st["kq"] == f"“{st['own']}”", st)
    check("477: chosen in the Inspector, the card carries that quote with its own timecode and \"from\" its ES number, and "
          "the Inspector's Quote follows",
          ins["chosen"] == key and ins["kq"] == f"“{ins['key']}”" and ins["from"] == f"{ins['time']} from {ins['sid']}"
          and ins["panelFrom"] == f"from {ins['sid']}" and dict(ins["list"])[key] == "true", ins)
    check("477: Undo gives the stack its top's own quote again", und["chosen"] is None and not und["from"], und)
    check("477: the card's Stack's quote opens the same list over the board, the button marked open",
          s["pop"]["rows"] == want_list and s["pop"]["on"], s["pop"])
    same = lambda x: {k: x[k] for k in ("chosen", "kq", "from", "panelQuote", "panelFrom", "list")}
    check("477: chosen from the card, the result is the Inspector's, and the list shows it chosen",
          same(crd) == same(ins) and crd["popChecked"] == "true", [same(crd), same(ins)])
    check("477: Escape puts the list away", s["escaped"] is True, "")
    check("477: the Table's row of the top carries the chosen quote and whose it is",
          crd["key"] in s["table"] and f"from {crd['sid']}" in s["table"], s["table"][:300])
    check("477: the chosen statement taken out of the stack takes its quote out of the choice, and Undo puts it back",
          s["out"]["chosen"] is None and not s["out"]["from"] and s["back"]["chosen"] == key
          and s["back"]["from"] == ins["from"], [s["out"], s["back"]])
    check("477: saved, the choice is there after a reload", s["reloaded"]["chosen"] == key and s["reloaded"]["from"] == ins["from"],
          s["reloaded"])
    text, _ = themes.draft_markdown(juno, "Juno")
    jq = themes.own_quote(jread["quotes"], key)
    jplace = ", ".join(x for x in ("Initial", next(c["time"] for c in jread["cards"] if c["key"] == key)) if x)
    check("477: the demo board's PET draft carries the chosen quote under the top, cited with its own place",
          themes.speech(themes.bare(jq["text"]))[:40] in text and f"({jplace})" in text, jplace)
    check("477: the PET's quotes list the stack by its chosen quote, not the top's own, and a tick on it stays picked",
          s["pet"]["listed"] and not s["pet"]["own"] and s["pet"]["picked"], s["pet"])
    pk = s["picks"]
    check("477: a pick on a stacked statement's quote stays in the PET's panel when the stack's quote goes back to its top's "
          "own, and can be unticked there (review 3)",
          pk["ownBack"]["key"] and pk["ownBack"]["top"] and key in pk["ownBack"]["picked"]
          and key not in pk["unticked"]["picked"] and not pk["unticked"]["key"], pk)
    check("477: a pick on the top's own quote stays in the PET's panel when another statement's quote is chosen, and the "
          "stack's row is named by its top's words (review 3)",
          pk["chosenAgain"]["top"] and pk["chosenAgain"]["key"] and top in pk["chosenAgain"]["picked"]
          and pk["chosenAgain"]["topWords"] in pk["chosenAgain"]["words"]
          and pk["chosenAgain"]["keyWords"] not in pk["chosenAgain"]["words"], pk["chosenAgain"])
    check("477: Show in passage on a stack's quote opens the passage of the statement it is from (review 5)",
          s["go"]["went"] == key, s["go"])
    nq = s["noquote"]
    check("477: on the page a chosen statement whose quote or line has gone gives the top its own quote back, and a "
          "statement with no quote cannot be chosen (review 2)",
          nq["shown"] == top and not nq["from"] and nq["chooses"] is False and nq["gone"] == top and nq["back"] == key, nq)
    check("477: the Table's row of a top reads the board it is given, with the quote's timecode (review 8)",
          f"{ins['time']} from {ins['sid']}" in s["tableV"], s["tableV"][-300:])
    check("477: opening a second top's Stack's quote releases the first one's button (review 7)",
          s["two"]["first"] and not s["two"]["topOn"] and s["two"]["topExpanded"] == "false" and s["two"]["twoOn"], s["two"])
    check("477: no page errors", not s.get("errors"), s.get("errors"))
