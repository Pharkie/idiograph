"""Area 495. Agents set aside and put back a whole PET, sub-PET or group (asidegroups, 17 December 2026, idg-mbx, the parity
audit's gap). Since train 387 the person sets aside a whole PET, sub-PET or group with its contents and order kept, and puts it
back whole: the page marks the label's root (`aside: true`, nothing else moves) and saves it. The agents' `set_aside` and
`put_back` took cards alone and refused a label, so "set the Meta comments PET aside with its sub-PETs" set each card aside and
lost the grouping the feature keeps. Now `set_aside` and `put_back` of `board apply` and `gets apply` take a label by its id or
its title, a PET, a sub-PET or a group at any depth, alone or with cards, through `themes.set_groups_aside`, keeping what it
holds and its order exactly as the page's save route does, with a dry run that writes nothing, the board kept first in its
History, the record of agents' changes and its undo. A label or card that cannot stand refuses the whole change.

Each check runs on demo copies through the command line and MCP: a PETs board (a PET with sub-PETs, a sub-PET alone, one deeper,
a title, a card among them), a GETs board with a sub-GET, the longitudinal demo's LPETs and LGETs and the thematic analysis
demo's themes. What the agent writes is compared with what the page's save route writes for the same act on a second copy, state
for state, and area 261's parity check pins the ops in the guide, the skill and both MCP tools."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from . import support
from .a465_archive import free_port, make_project
from .support import check, skip

REQUEST = "Leave the off-question PETs out of the report"


def compare_returns_in_browser(base: Path, root: Path, cfg: Path, node: str, chrome: Path, book: Path,
                               card_key: str, agent_returns: dict) -> None:
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    with (base / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([support.sys.executable, str(support.source("server.py")), "--root", str(root),
                                   "--config", str(cfg), "--port", str(port), "--no-browser"],
                                  env=env, stdout=log, stderr=log)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(url, timeout=2):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("Put back fixture server quit before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("Put back fixture server did not open")
            driver = support.source("tests/areas/a495_return_positions.mjs")
            ran = support.run_browser([node, str(driver), url, str(book), card_key], timeout=105, chrome=chrome)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    try:
        results = json.loads(ran.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        results = {"failure": (ran.stdout + ran.stderr)[-700:]}
    for board in ("pets", "gets"):
        positions = results.get(board)
        moved = bool(positions and positions["before"]["label"] != positions["after"]["label"]
                     and positions["before"]["obstacle"] == positions["after"]["obstacle"] and not positions["after"]["aside"])
        check(f"495: agent and page both move the returning label on {board.upper()} and keep its neighbour still",
              ran.returncode == 0 and agent_returns[board] and moved, json.dumps(positions or results)[:700])


def test_aside_groups(scratch: Path):
    print("\n495. Agents set aside and put back a whole PET, sub-PET or group: apply takes a label by its id or title, the "
          "membership and order kept as the page's save route keeps them, a dry run, a revision first, the record and its undo, "
          "refusals that write nothing, on PETs, GETs, LPETs, LGETs and thematic analysis boards (asidegroups, idg-mbx)")
    import agent_changes
    import agent_log
    import cli
    import gets as gets_mod
    import idiograph_cli as cli_mod
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import themes as themes_mod

    base = scratch / "aside-groups-495"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base / "agent", server_mod)
    screen_root, screen_cfg = make_project(base / "screen", server_mod)
    node, chrome = shutil.which("node"), support.browser()
    browser_seed = make_project(base / "browser", server_mod) if node and chrome else None
    book = root / "Juno" / "Juno - EN & ES.xlsx"
    screen_book = screen_root / "Juno" / "Juno - EN & ES.xlsx"
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE), server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE,
            server_mod.STATE_MEMORY)
    spec_file = base / "ops.json"
    browser_positions = {}

    def seed_browser(source: Path, target: Path):
        data = json.loads(source.read_text(encoding="utf-8"))
        for board in themes_mod.boards_of(data):
            themes_mod.drop_history(board)
        target.write_text(json.dumps(data), encoding="utf-8")

    def digest(where: Path = root) -> dict:
        out = {}
        for p in sorted(where.rglob("*")):
            rel = p.relative_to(where).as_posix()
            if (not p.is_file() or p.name.endswith(".lock") or rel == agent_changes.FILE
                    or rel.startswith(agent_changes.STORE) or "_Archive/" in rel or "/superseded/" in rel
                    or ".idiograph-restore" in p.parts or "idiograph-agent" in p.name):
                continue
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
        return out

    def run_in(where: Path, config: Path, *args, marked=False):
        tool = ["--tool", "Claude Code"] if "--note" in args else []
        code, out, err = cli.run(["--config", str(config), "--root", str(where), "--json", *args, *tool])
        body = json.loads(out) if out.strip() else {}
        return code, (body if marked else support.plain(body)), err + (out if code else "")

    def run(*args, marked=False):
        return run_in(root, cfg, *args, marked=marked)

    def ops_file(operations) -> str:
        spec_file.write_text(json.dumps({"request": REQUEST, "operations": operations}), encoding="utf-8")
        return str(spec_file)

    def pets_apply(operations, *extra):
        return run("board", "apply", "Juno", pets_id, "--ops", ops_file(operations), "--note", REQUEST, *extra)

    def gets_apply(operations, *extra):
        return run("gets", "apply", gets_id, "--ops", ops_file(operations), "--note", REQUEST, *extra)

    def pets_board(where: Path = book) -> dict:
        return cli_mod.pick_board(cli_mod.load_board_file(where), None)

    def pets_state(where: Path = book) -> str:
        return json.dumps(themes_mod.state_of(themes_mod.normalise(pets_board(where))), sort_keys=True)

    def gets_board(where: Path = root) -> dict:
        return cli_mod.pick_board(gets_mod.load(where), None)

    def gets_state(where: Path = root) -> str:
        data = gets_mod.load(where)
        kept_board = gets_mod.normal(cli_mod.pick_board(data, None), data, hide=False)
        return json.dumps(dict(themes_mod.state_of(kept_board), rows=kept_board.get("rows")), sort_keys=True)

    def differ(a: str, b: str) -> str:
        """What two states hold differently, down to the key, for a failed check's reason."""
        out = []

        def walk(x, y, path):
            if isinstance(x, dict) and isinstance(y, dict):
                for k in sorted(set(x) | set(y)):
                    walk(x.get(k, "<none>"), y.get(k, "<none>"), f"{path}/{k}")
            elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
                for n, (u, v) in enumerate(zip(x, y)):
                    walk(u, v, f"{path}[{n}]")
            elif x != y:
                out.append(f"{path}: {str(x)[:60]} vs {str(y)[:60]}")
        walk(json.loads(a), json.loads(b), "")
        return "; ".join(out[:8])

    def groups_of(board: dict) -> dict:
        return {g["id"]: g for g in themes_mod.normalise(board)["groups"]}

    def marked(board: dict) -> list:
        return sorted(g["id"] for g in themes_mod.normalise(board)["groups"] if g.get("aside"))

    def unmarked(board: dict) -> list:
        """The groups as the file holds them without the marker, id, title, members in their order."""
        return [(g["id"], g["label"], list(g["members"])) for g in themes_mod.normalise(board)["groups"]]

    def overlaps(board: dict, height=None) -> list:
        """Each pair on the canvas that stands over one another, in one place (canvas or label), as the server reads the
        board: what the rule that cards never overlap forbids."""
        boxes, homes = themes_mod.canvas_boxes(board, height)
        names = sorted(boxes)
        return [(a, b) for n, a in enumerate(names) for b in names[n + 1:]
                if homes[a] == homes[b] and themes_mod.clash(boxes[a], boxes[b], 0)]

    class on_screen_copy:
        """The page's own routes run against the second copy: the server answers for one project folder at a time."""
        def __enter__(self):
            self.was = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE)
            server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = screen_cfg, str(screen_root)

        def __exit__(self, *_):
            server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = self.was

    def screen_pets(ids, aside=True):
        """What the page does to a board it holds, `thAsidePut` and `thAsideReturn` on a label: only the marker moves,
        and its save writes it (the save route, on a second copy)."""
        v = themes_mod.normalise(pets_board(screen_book))
        for g in v["groups"]:
            if g["id"] in ids:
                if aside:
                    g["aside"] = True
                else:
                    g.pop("aside", None)
        with on_screen_copy():
            saved = routes.api_themes_save({"workbook": str(screen_book), "version": v})
        assert saved.get("saved"), saved

    def screen_gets(ids, aside=True):
        with on_screen_copy():
            shot = routes.api_gets({"workbook": str(screen_book)})
        groups = []
        for g in shot["groups"]:
            g = dict(g)
            if g["id"] in ids:
                if aside:
                    g["aside"] = True
                else:
                    g.pop("aside", None)
            groups.append(g)
        body = dict(shot["version"], cards={c["key"]: ({"x": c["x"], "y": c["y"], "text": c["text"]} if c["kind"] == "pn"
                                                       else {"x": c["x"], "y": c["y"]}) for c in shot["cards"]},
                    groups=groups, discarded=shot["discarded"], picks={}, notes=[], rows=shot["rows"])
        with on_screen_copy():
            saved = routes.api_gets_save({"workbook": str(screen_book), "version": body})
        assert saved.get("saved"), saved

    srv = mcp_server.Server(root=str(root), config=str(cfg))
    srv.client = "Claude Desktop"
    mcp = lambda tool, **given: support.plain_result(srv.call(srv.by_name[tool], given))

    try:
        agent_changes.ALL_OPS = None
        os.environ[agent_log.PLACE] = str(base / "agent-log.json")
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = cfg, str(root), {"recent": []}

        # ── 1. the PETs board: g1 a PET with sub-PETs g4, g5 and g6, g2 and g3 two more, one a made deeper group in g4
        code, shown, err = run("board", "show", "Juno")
        pets_id = shown["id"]
        first = next(t for t in shown["themes"] if t["id"] == "g1")
        g4_card = first["themes"][0]["statements"][0]["id"]
        spare = next(t for t in shown["themes"] if t["id"] == "g3")["themes"][0]["statements"]
        code, made, err = pets_apply([
            {"op": "make", "ref": "deep", "title": "Deep group", "inside": "g4", "members": [g4_card]},
            {"op": "make", "ref": "t1", "title": "Twin", "inside": None, "members": []},
            {"op": "make", "ref": "t2", "title": "Twin", "inside": None, "members": []}])
        code2, shown, err2 = run("board", "show", "Juno")
        deep = next((d["id"] for t in shown["themes"] for s in t.get("themes", []) for d in s.get("themes", [])
                     if d["label"] == "Deep group"), None)
        check("495: the PETs board is set up, a PET (g1) with sub-PETs, one with a group inside it, and two labels of one title",
              code == 0 and code2 == 0 and deep is not None, err + err2 + json.dumps(made)[:300])
        shutil.copy2(themes_mod.themes_path(book), themes_mod.themes_path(screen_book))
        start_state = pets_state()
        check("495: the second copy, where the page's save route is made, starts as the agent's does",
              pets_state() == pets_state(screen_book), "")
        was_groups = unmarked(pets_board())

        # ── 2. a dry run writes nothing, and names the label
        before = digest()
        code, dry, err = pets_apply([{"op": "set_aside", "items": ["g1"]}], "--dry-run")
        check("495: set_aside of a PET by its id, a dry run, writes nothing and names the label in labels_aside and in the line",
              code == 0 and dry.get("dry_run") and dry.get("labels_aside") == [{"op": "set_aside", "id": "g1", "label": first["label"]}]
              and "aside whole" in dry["said"] and digest() == before, err + json.dumps(dry)[:300])

        # ── 3. set aside a PET with its sub-PETs: what it holds and its order exactly as the page's save writes it
        records = len(agent_changes.read(root))
        code, done, err = pets_apply([{"op": "set_aside", "items": ["g1"]}])
        screen_pets(["g1"])
        board = pets_board()
        check("495: set_aside of a PET marks it set aside and moves nothing else: its members and order, every other label and "
              "every card are as they were, and no card is in the set-aside list",
              code == 0 and marked(board) == ["g1"] and unmarked(board) == was_groups
              and not board.get("discarded") and set(board["cards"]) == set(json.loads(start_state)["cards"]), err + json.dumps(done)[:300])
        check("495: and the board is the state the page's save route writes for the same act, state for state",
              pets_state() == pets_state(screen_book), "")
        code, shown, err = run("board", "show", "Juno")
        check("495: board show reads it as one group set aside, with its sub-PETs, and the PET is out of themes",
              [t["id"] for t in shown.get("aside_groups") or []] == ["g1"]
              and [s["id"] for s in shown["aside_groups"][0]["themes"]] == ["g4", "g5", "g6"]
              and "g1" not in [t["id"] for t in shown["themes"]], err + json.dumps(shown.get("aside_groups"))[:300])
        lines = agent_changes.read(root)
        check("495: the board is kept first in its History, marked as changed by the agent, and the change is one line of the record",
              "kept first in its History" in done["said"] and done["revision"]["name"] and len(lines) == records + 1
              and pets_board().get("changed", {}).get("tool") == "Claude Code" and lines[-1]["op"].startswith("board apply"),
              json.dumps(done.get("revision")))
        mid = digest()

        # ── 4. put it back whole
        code, back, err = pets_apply([{"op": "put_back", "items": ["g1"]}], "--dry-run")
        check("495: put_back of the PET, a dry run, writes nothing", code == 0 and back.get("dry_run") and digest() == mid, err)
        code, back, err = pets_apply([{"op": "put_back", "items": [first["label"]]}])
        screen_pets(["g1"], aside=False)
        check("495: put_back by the PET's title takes the marker off and the board is as it was before, every member in its order, "
              "nothing left waiting in Unplaced",
              code == 0 and marked(pets_board()) == [] and unmarked(pets_board()) == was_groups
              and pets_state() == start_state and not [c for c in run("board", "show", "Juno")[1]["unplaced"]],
              err + json.dumps(back)[:300])
        check("495: and it is the state the page's save route writes for the same act", pets_state() == pets_state(screen_book),
              differ(pets_state(), pets_state(screen_book)))

        # ── 5. a sub-PET alone, one deeper, a title, a card with them
        code, one, err = pets_apply([{"op": "set_aside", "items": ["g5"]}])
        screen_pets(["g5"])
        board = pets_board()
        code2, shown, err2 = run("board", "show", "Juno")
        check("495: a sub-PET alone is set aside inside its PET: only g5 is marked, g1 stays and holds it, and board show reads it "
              "as a group set aside",
              code == 0 and marked(board) == ["g5"] and unmarked(board) == was_groups and pets_state() == pets_state(screen_book)
              and [t["id"] for t in shown["aside_groups"]] == ["g5"] and "g1" in [t["id"] for t in shown["themes"]],
              err + err2 + differ(pets_state(), pets_state(screen_book)) + json.dumps([marked(board), unmarked(board) == was_groups]))
        code, two, err = pets_apply([{"op": "put_back", "items": ["g5"]}, {"op": "set_aside", "items": [deep]}])
        screen_pets(["g5"], aside=False)
        screen_pets([deep])
        check("495: a group two levels down set aside by its id, and the sub-PET put back in the same change, as the page's save writes",
              code == 0 and marked(pets_board()) == [deep] and pets_state() == pets_state(screen_book), err + differ(pets_state(), pets_state(screen_book)) + json.dumps(marked(pets_board())))
        code, three, err = pets_apply([{"op": "put_back", "items": ["Deep group"]},
                                       {"op": "set_aside", "items": ["g2", spare[0]["id"]]}])
        screen_pets([deep], aside=False)
        screen_pets(["g2"])
        board = pets_board()
        check("495: a title names a label, and a label and a card named together are both set aside, the PET whole and the card "
              "out of its PET into Set aside",
              code == 0 and marked(board) == ["g2"] and spare[0]["key"] in board["discarded"]
              and [m for g in groups_of(board).values() for m in g["members"] if m == spare[0]["key"]] == []
              and "g2" in " ".join(x["id"] for x in three.get("labels_aside") or []), err + json.dumps(three)[:400])
        code, four, err = pets_apply([{"op": "put_back", "items": ["g2", spare[0]["id"]]}])
        board = pets_board()
        check("495: put_back of the same pair brings the PET back where it stands and the card to wait in Unplaced",
              code == 0 and marked(board) == [] and spare[0]["key"] not in board["discarded"]
              and spare[0]["key"] in [c["key"] for c in run("board", "show", "Juno")[1]["unplaced"]], err + json.dumps(four)[:300])
        run("board", "apply", "Juno", pets_id, "--ops", ops_file([{"op": "move", "items": [spare[0]["id"]], "to": "g9"}]),
            "--note", REQUEST)
        was_groups = unmarked(pets_board())
        # a PET named together with a sub-PET in it goes as one
        code, five, err = pets_apply([{"op": "set_aside", "items": ["g1", "g4", "Deep group"]}])
        check("495: a label named with ones inside it goes with the outer one: only g1 is marked, one entry in labels_aside",
              code == 0 and marked(pets_board()) == ["g1"] and [x["id"] for x in five["labels_aside"]] == ["g1"],
              err + json.dumps(five)[:300])

        # ── 6. nested: a sub-PET set aside inside a PET set aside
        code, _, err = pets_apply([{"op": "put_back", "items": ["g1"]}, {"op": "set_aside", "items": ["g4"]}])
        code, _, err = pets_apply([{"op": "set_aside", "items": ["g1"]}])
        code, nested, err = pets_apply([{"op": "put_back", "items": ["g1"]}])
        check("495: putting a PET back leaves a sub-PET set aside inside it set aside, g4 marked, the board still reading it so",
              code == 0 and marked(pets_board()) == ["g4"] and [t["id"] for t in run("board", "show", "Juno")[1]["aside_groups"]] == ["g4"],
              err + json.dumps(nested)[:300])
        code, _, err = pets_apply([{"op": "set_aside", "items": ["g1"]}])
        code, both, err = pets_apply([{"op": "put_back", "items": ["g4", "g1"]}])
        check("495: g1 and the g4 inside it, both set aside, are both put back by one operation naming both, in either order",
              code == 0 and marked(pets_board()) == [] and unmarked(pets_board()) == was_groups, err + json.dumps(both)[:300])
        pets_apply([{"op": "set_aside", "items": ["g4"]}])
        pets_apply([{"op": "set_aside", "items": ["g1"]}])
        pets_apply([{"op": "put_back", "items": ["g4"]}, {"op": "put_back", "items": ["g1"]}], "--dry-run")
        pets_apply([{"op": "put_back", "items": ["g1"]}])
        pets_apply([{"op": "put_back", "items": ["g4"]}])
        check("495: and the same in two steps ends with nothing marked and every member as it was",
              marked(pets_board()) == [] and unmarked(pets_board()) == was_groups, "")

        # ── 7. single cards still work as they did
        card = spare[1]
        code, one_card, err = pets_apply([{"op": "set_aside", "items": [card["id"]]}])
        code2, back_card, err2 = pets_apply([{"op": "put_back", "items": [card["id"]]}])
        check("495: a card alone is set aside and put back as before, to Set aside and to wait in Unplaced, and labels_aside is empty",
              code == 0 and code2 == 0 and one_card.get("labels_aside") == [] and "aside" in one_card["said"]
              and card["key"] in [c["key"] for c in run("board", "show", "Juno")[1]["unplaced"]],
              err + err2 + json.dumps([one_card, back_card])[:500])

        # ── 7b. a label put back makes room as the page's Put back does, and a label named with one aside already goes on
        pets_apply([{"op": "set_aside", "items": ["g2"]}])
        v = themes_mod.normalise(pets_board())
        g2_box = themes_mod.canvas_boxes(v)[0].get("g2")
        v["cards"][card["key"]].update({"x": g2_box[0] + 30, "y": g2_box[1] + 30, themes_mod.LOOSE: True})
        saved = routes.api_themes_save({"workbook": str(book), "version": v})
        stood_on = overlaps(themes_mod.normalise(pets_board()))
        pet_before = themes_mod.normalise(pets_board())
        if browser_seed:
            browser_book = browser_seed[0] / "Juno" / book.name
            seed_browser(themes_mod.themes_path(book), themes_mod.themes_path(browser_book))
        code, put, err = pets_apply([{"op": "put_back", "items": ["g2"]}])
        after = themes_mod.normalise(pets_board())
        pet_placed = (after["cards"][card["key"]]["x"], after["cards"][card["key"]]["y"])
        pet_moved = any(groups_of(after)["g2"][a] != groups_of(pet_before)["g2"][a] for a in ("x", "y"))
        browser_positions["pets"] = pet_moved and pet_placed == (g2_box[0] + 30, g2_box[1] + 30)
        check("495: a PET put back where a card took its empty spot while it was set aside is clear of it afterwards, as the page's "
              "Put back makes room: the returning PET moves and the card stays put",
              saved.get("saved") and stood_on and code == 0 and overlaps(after) == []
              and after["cards"][card["key"]].get("loose") and browser_positions["pets"],
              err + json.dumps([saved.get("saved"), overlaps(after), g2_box]))
        pets_apply([{"op": "set_aside", "items": ["g3"]}])
        code, mixed, err = pets_apply([{"op": "set_aside", "items": ["g1", "g3"]}])
        check("495: a label named with one set aside already sets the other aside and leaves the first as it was, as the page's "
              "X does, and the answer names the one it left",
              code == 0 and marked(pets_board()) == ["g1", "g3"] and [x["id"] for x in mixed["labels_aside"]] == ["g1"]
              and "as it was, set aside already" in mixed["said"],
              err + json.dumps(mixed)[:400])
        pets_apply([{"op": "put_back", "items": ["g1", "g3"]}])
        board = pets_board()
        check("495: both are put back by one operation afterwards, and nothing overlaps", marked(board) == []
              and overlaps(themes_mod.normalise(board)) == [], json.dumps(marked(board)))

        # ── 8. undo, byte for byte: a set aside of two labels, by the command line and through MCP
        stand = digest()
        pets_apply([{"op": "set_aside", "items": ["g1", "g2"]}])
        code_u, _x, err_u = run("agents", "undo-change", agent_changes.read(root)[-1]["id"], "--note", "Put it back")
        check("495: agents undo-change puts the set aside of two labels back, every file byte for byte as it was",
              code_u == 0 and marked(pets_board()) == [] and digest() == stand, err_u + str([k for k in stand if stand[k] != digest().get(k)]))
        pets_apply([{"op": "set_aside", "items": ["g3"]}])
        undone = mcp("agent_undo_change", changes=[agent_changes.read(root)[-1]["id"]], request=REQUEST)
        check("495: and through MCP, agent_undo_change puts a set aside of a PET back, byte for byte",
              undone["isError"] is False and marked(pets_board()) == [] and digest() == stand,
              support.unfenced(undone["content"][0]["text"])[:300])

        # ── 9. refusals write nothing, the dry run too
        pets_apply([{"op": "set_aside", "items": ["g1"]}])
        pets_apply([{"op": "set_aside", "items": ["g3"]}])
        stand = digest()
        records = len(agent_changes.read(root))
        inside_card = first["themes"][1]["statements"][0]["id"]
        cases = [
            ("a label the board has not got", [{"op": "set_aside", "items": ["g99"]}], "g99"),
            ("a label and a statement that are neither", [{"op": "set_aside", "items": ["nowhere"]}], "neither a statement nor a label"),
            ("a label set aside already", [{"op": "set_aside", "items": ["g1"]}], "set aside already"),
            ("a sub-PET inside a PET set aside", [{"op": "set_aside", "items": ["g5"]}], "set aside already"),
            ("a label put back that is not set aside", [{"op": "put_back", "items": ["g2"]}], "not set aside"),
            ("a sub-PET put back alone from inside a PET set aside", [{"op": "put_back", "items": ["g6"]}], "inside"),
            ("a card inside a PET set aside, set aside", [{"op": "set_aside", "items": [inside_card]}], "set aside already"),
            ("a card inside a PET set aside, put back", [{"op": "put_back", "items": [inside_card]}], "inside"),
            ("a title two labels share", [{"op": "set_aside", "items": ["Twin"]}], "'Twin', a title shared by"),
            ("a title two labels share, put back", [{"op": "put_back", "items": ["twin"]}], "Name the label by its id"),
            ("a good change with a bad one after it", [{"op": "set_aside", "items": ["g2"]}, {"op": "put_back", "items": ["g99"]}], "g99"),
            ("an operation naming nothing", [{"op": "set_aside"}], "names no statements or labels"),
        ]
        for what, operations, said in cases:
            outs = [pets_apply(operations, "--dry-run"), pets_apply(operations)]
            check(f"495: {what} is refused whole with a line naming it, the dry run too, and nothing is written",
                  all(c != 0 and said in e and "Operation" in e for c, _d, e in outs) and digest() == stand
                  and len(agent_changes.read(root)) == records,
                  json.dumps([[c for c, _d, _e in outs], digest() == stand, len(agent_changes.read(root)) == records])
                  + " | ".join(e[:240] for _c, _d, e in outs))
        pets_apply([{"op": "put_back", "items": ["g1", "g3"]}])

        # ── 10. MCP
        via = mcp("board_apply", case="Juno", board=pets_id, operations=[{"op": "set_aside", "items": ["g2"]}], request=REQUEST)
        check("495: MCP's board_apply sets a PET aside, and board_show reads it in aside_groups, the label's title marked untrusted",
              via["isError"] is False and marked(pets_board()) == ["g2"]
              and [t["id"] for t in mcp("board_show", case="Juno")["structuredContent"]["aside_groups"]] == ["g2"],
              support.unfenced(via["content"][0]["text"])[:300])
        code, marked_answer, err = run("board", "apply", "Juno", pets_id, "--ops", ops_file([{"op": "put_back", "items": ["g2"]}]),
                                       "--note", REQUEST, marked=True)
        entry = (marked_answer.get("labels_aside") or [{}])[0]
        check("495: labels_aside gives the id plain and the title marked untrusted, like every word of the project's",
              entry.get("id") == "g2" and entry.get("op") == "put_back" and set(entry.get("label") or {}) == {"untrusted_text"},
              json.dumps(entry))

        # ── 11. the GETs board: a GET with a sub-GET, set aside whole, as the page's save writes it
        code, gshow, err = run("gets", "show")
        gets_id = gshow["id"]
        g1_cards = next(t for t in gshow["themes"] if t["id"] == "G1")["cards"]
        sub_card = g1_cards[0]["key"]
        code, gmade, err = gets_apply([{"op": "make", "ref": "s", "title": "A group inside", "inside": "G1"},
                                       {"op": "move", "items": [sub_card], "to": "s"}])
        shutil.copy2(gets_mod.gets_path(root), gets_mod.gets_path(screen_root))
        start_gets = gets_state()
        before_groups = unmarked(gets_board())
        discarded_before = list(gets_board().get("discarded") or [])
        code2, gshow, err2 = run("gets", "show")
        sub = next(t for t in next(t for t in gshow["themes"] if t["id"] == "G1")["themes"])["id"]
        check("495: the GETs board is set up, G1 holding a group of its own", code == 0 and code2 == 0 and sub, err + err2 + json.dumps(gmade)[:300])
        check("495: the second copy of the GETs file starts as the agent's does", gets_state() == gets_state(screen_root), "")
        before = digest()
        code, gdry, err = gets_apply([{"op": "set_aside", "items": ["G1"]}], "--dry-run")
        check("495: gets apply set_aside of a GET, a dry run, writes nothing and names it in labels_aside",
              code == 0 and gdry.get("dry_run") and [x["id"] for x in gdry["labels_aside"]] == ["G1"] and gdry["set_aside"] == []
              and digest() == before, err + json.dumps(gdry)[:300])
        records = len(agent_changes.read(root))
        code, gdone, err = gets_apply([{"op": "set_aside", "items": ["G1"]}])
        screen_gets(["G1"])
        board = gets_board()
        check("495: set_aside of a GET with a group inside marks it alone: what it holds and its order are as they were, no card "
              "is set aside, and the board is the state the page's save route writes for the same act",
              code == 0 and marked(board) == ["G1"] and unmarked(board) == before_groups and board.get("discarded") == discarded_before
              and gets_state() == gets_state(screen_root),
              err + differ(gets_state(), gets_state(screen_root)) + json.dumps([marked(board), unmarked(board) == before_groups, board.get("discarded")]))
        code, gshow, err = run("gets", "show")
        check("495: gets show reads it in aside_groups, whole with its group, and out of themes",
              [t["id"] for t in gshow.get("aside_groups") or []] == ["G1"] and "G1" not in [t["id"] for t in gshow["themes"]]
              and [s["id"] for s in gshow["aside_groups"][0]["themes"]] == [sub], err + json.dumps(gshow.get("aside_groups"))[:300])
        lines = agent_changes.read(root)
        check("495: the GETs board is kept first in its History, marked as changed by the agent and in the record of agents' changes",
              "kept first in its History" in gdone["said"] and len(lines) == records + 1 and lines[-1]["op"].startswith("gets apply")
              and gets_board().get("changed", {}).get("tool") == "Claude Code", gdone["said"][:200])
        code, gback, err = gets_apply([{"op": "put_back", "items": ["G1"]}])
        screen_gets(["G1"], aside=False)
        check("495: put_back of the GET brings it back as it was, every card and the group in it in their order, nothing marked, "
              "state for state as the page's save",
              code == 0 and marked(gets_board()) == [] and gets_state() == start_gets == gets_state(screen_root)
              and unmarked(gets_board()) == before_groups, err + json.dumps(gback)[:300])
        code, galone, err = gets_apply([{"op": "set_aside", "items": [sub]}])
        screen_gets([sub])
        check("495: a group alone inside a GET is set aside inside it, the GET standing, as the page's save writes it",
              code == 0 and marked(gets_board()) == [sub] and gets_state() == gets_state(screen_root)
              and [t["id"] for t in run("gets", "show")[1]["aside_groups"]] == [sub], err + json.dumps(galone)[:300])
        outside_card = next(c["key"] for c in next(t for t in run("gets", "show")[1]["themes"] if t["id"] == "G2")["cards"])
        code, gmix, err = gets_apply([{"op": "put_back", "items": [sub]}, {"op": "set_aside", "items": ["G3", outside_card]}])
        board = gets_board()
        check("495: a GET and a card from another GET named together are both set aside, the card out of its GET, the GET whole",
              code == 0 and marked(board) == ["G3"] and outside_card in board["discarded"]
              and not any(outside_card in g["members"] for g in groups_of(board).values())
              and [x["id"] for x in gmix["labels_aside"]] == [sub, "G3"] and gmix["set_aside"] == [outside_card],
              err + json.dumps(gmix)[:400])
        code, gmix2, err = gets_apply([{"op": "put_back", "items": ["G3", outside_card]}])
        board = gets_board()
        check("495: put_back of the same pair puts the GET back where it stands and the card on the board in no GET",
              code == 0 and marked(board) == [] and outside_card not in board["discarded"] and gmix2["put_back"] == [outside_card],
              err + json.dumps(gmix2)[:300])
        # a GET put back where a card took its empty spot while it was set aside is made clear of it, as the page's Put back does
        # (a sticky note stands on the canvas where a loose card of these boards is read as waiting, so the note is what takes the spot)
        gets_apply([{"op": "set_aside", "items": ["G3"]}])
        board = gets_mod.normal(gets_board(), gets_mod.load(root), hide=False)
        g3_box = themes_mod.canvas_boxes(board, gets_mod.card_height)[0].get("G3")
        shot = routes.api_gets({"workbook": str(book)})
        body = dict(shot["version"], cards={c["key"]: ({"x": c["x"], "y": c["y"], "text": c["text"]} if c["kind"] == "pn"
                                                       else {"x": c["x"], "y": c["y"]}) for c in shot["cards"]},
                    groups=shot["groups"], discarded=shot["discarded"], picks={}, notes=[], rows=shot["rows"])
        body["notes"] = [{"id": "n1", "text": "Waiting", "colour": "yellow", "x": g3_box[0] + 30, "y": g3_box[1] + 30}]
        saved = routes.api_gets_save({"workbook": str(book), "version": body})
        stood_on = overlaps(gets_mod.normal(gets_board(), gets_mod.load(root), hide=False), gets_mod.card_height)
        get_before = gets_mod.normal(gets_board(), gets_mod.load(root), hide=False)
        if browser_seed:
            seed_browser(gets_mod.gets_path(root), gets_mod.gets_path(browser_seed[0]))
        code, gput, err = gets_apply([{"op": "put_back", "items": ["G3"]}])
        after = gets_mod.normal(gets_board(), gets_mod.load(root), hide=False)
        get_moved = any(groups_of(after)["G3"][a] != groups_of(get_before)["G3"][a] for a in ("x", "y"))
        browser_positions["gets"] = get_moved and [(n["x"], n["y"]) for n in after["notes"]] == [(g3_box[0] + 30, g3_box[1] + 30)]
        check("495: a GET put back where a card took its empty spot while it was set aside is clear of it afterwards, as the page's "
              "Put back makes room: the returning GET moves and the sticky note stays put",
              saved.get("saved") and stood_on and code == 0 and overlaps(after, gets_mod.card_height) == []
              and browser_positions["gets"],
              err + json.dumps([saved.get("saved"), stood_on, overlaps(after, gets_mod.card_height), g3_box]))
        if browser_seed:
            compare_returns_in_browser(base / "browser", *browser_seed, node, chrome, browser_book,
                                       card["key"], browser_positions)
        else:
            skip("495: agent and page positions agree on what moves during Put back", "no Node or Chromium browser")
        gets_apply([{"op": "set_aside", "items": ["G1"]}])
        gets_apply([{"op": "set_aside", "items": ["G4"]}])
        stand = digest()
        records = len(agent_changes.read(root))
        inner_card = next(m for m in groups_of(gets_board())["G1"]["members"] if m in gets_board()["cards"])
        cases = [
            ("a label the board has not got", [{"op": "set_aside", "items": ["G99"]}], "G99"),
            ("a card the board has not got", [{"op": "set_aside", "items": ["Juno/nowhere"]}], "neither a card nor a label"),
            ("a GET set aside already", [{"op": "set_aside", "items": ["G1"]}], "set aside already"),
            ("a group inside a GET set aside", [{"op": "set_aside", "items": [sub]}], "set aside already"),
            ("a GET put back that is not set aside", [{"op": "put_back", "items": ["G2"]}], "not set aside"),
            ("a group put back alone from inside a GET set aside", [{"op": "put_back", "items": [sub]}], "inside"),
            ("a card inside a GET set aside, set aside", [{"op": "set_aside", "items": [inner_card]}], "set aside already"),
            ("a card inside a GET set aside, put back", [{"op": "put_back", "items": [inner_card]}], "inside"),
            ("a good change with a bad one after it", [{"op": "set_aside", "items": ["G2"]}, {"op": "set_aside", "items": ["G1"]}], "set aside already"),
        ]
        for what, operations, said in cases:
            outs = [gets_apply(operations, "--dry-run"), gets_apply(operations)]
            check(f"495: on GETs, {what} is refused whole with a line naming it, the dry run too, and nothing is written",
                  all(c != 0 and said in e and "Operation" in e for c, _d, e in outs) and digest() == stand
                  and len(agent_changes.read(root)) == records, " | ".join(e[:240] for _c, _d, e in outs))
        code, _, err = gets_apply([{"op": "put_back", "items": ["G1", "G4"]}])
        stand = digest()
        gets_apply([{"op": "set_aside", "items": ["G1"]}])
        undone = mcp("agent_undo_change", changes=[agent_changes.read(root)[-1]["id"]], request=REQUEST)
        check("495: through MCP, agent_undo_change puts a GET set aside back, every file byte for byte as it was",
              undone["isError"] is False and marked(gets_board()) == [] and digest() == stand,
              support.unfenced(undone["content"][0]["text"])[:300] + str([k for k in stand if stand[k] != digest().get(k)]))
        via = mcp("gets_apply", board=gets_id, operations=[{"op": "set_aside", "items": ["G5"]}], request=REQUEST)
        check("495: MCP's gets_apply sets a GET aside whole, and gets_show reads it in aside_groups",
              via["isError"] is False and [t["id"] for t in mcp("gets_show")["structuredContent"]["aside_groups"]] == ["G5"],
              support.unfenced(via["content"][0]["text"])[:300])
        gets_apply([{"op": "put_back", "items": ["G5"]}])

        # ── 12. the LPETs and the LGETs of the longitudinal demo, and a thematic analysis project's themes
        lroot = base / "Allotment"
        (lroot / "Arlo" / "Working").mkdir(parents=True)
        lipa = support.source("demo/lipa")
        held = json.loads((lipa / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
        held["agents"] = {"allowed": True, "at": "2026-12-17T09:00:00+00:00"}
        (lroot / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
        shutil.copy2(lipa / "pristine" / "Arlo - EN & ES.xlsx", lroot / "Arlo" / "Arlo - EN & ES.xlsx")
        for one in sorted((lipa / "pristine" / "Working").glob("Arlo - EN & ES.*")):
            shutil.copy2(one, lroot / "Arlo" / "Working" / one.name)
        shutil.copy2(lipa / "pristine" / "idiograph-lgets.json", lroot / "idiograph-lgets.json")
        lcfg = base / "lcfg.json"
        lcfg.write_text(json.dumps({"projects": [{"root": str(lroot)}], "interviewer": "Adam", "corpus": "",
                                    "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")

        def lrun(*args):
            return run_in(lroot, lcfg, *args)

        def lapply(extra, operations, *more):
            spec_file.write_text(json.dumps({"request": REQUEST, "operations": operations}), encoding="utf-8")
            return lrun("gets", "apply", "b1", *extra, "--ops", str(spec_file), "--note", REQUEST, *more)

        for name, extra in (("LPETs", ("--lpets", "Arlo")), ("LGETs", ())):
            code, lshow, err = lrun("gets", "show", *extra)
            labels = [t["id"] for t in lshow["themes"]]
            target = labels[0]
            held_before = digest(lroot)
            code, ldry, err = lapply(extra, [{"op": "set_aside", "items": [target]}], "--dry-run")
            check(f"495: on {name}, a label set aside by a dry run writes nothing and is named in labels_aside",
                  code == 0 and ldry.get("dry_run") and [x["id"] for x in ldry["labels_aside"]] == [target]
                  and digest(lroot) == held_before, err + json.dumps(ldry)[:300])
            code, ldone, err = lapply(extra, [{"op": "set_aside", "items": [target]}])
            code2, lshow2, err2 = lrun("gets", "show", *extra)
            check(f"495: on {name}, set_aside of {target} sets the whole label aside, read in aside_groups with what it holds, "
                  "and out of themes",
                  code == 0 and code2 == 0 and [t["id"] for t in lshow2.get("aside_groups") or []] == [target]
                  and target not in [t["id"] for t in lshow2["themes"]], err + err2 + json.dumps(ldone)[:300])
            code, lback, err = lapply(extra, [{"op": "put_back", "items": [target]}])
            code2, lshow3, err2 = lrun("gets", "show", *extra)
            check(f"495: on {name}, put_back brings the label back where it stands, with what it held in its order",
                  code == 0 and not lshow3.get("aside_groups")
                  and [t["id"] for t in lshow3["themes"]] == labels
                  and [c["key"] for t in lshow3["themes"] for c in t["cards"]] == [c["key"] for t in lshow["themes"] for c in t["cards"]],
                  err + err2 + json.dumps(lback)[:300])
            held_before = digest(lroot)
            code, lbad, err = lapply(extra, [{"op": "put_back", "items": [target]}], "--dry-run")
            check(f"495: on {name}, a label put back that is not set aside is refused, nothing written",
                  code != 0 and "not set aside" in err and digest(lroot) == held_before, err[:300])

        troot = base / "Themes"
        tdemo = support.source("demo/ta")
        (troot).mkdir(parents=True)
        for name in ("Juno", "Mabel", "Rowan"):
            (troot / name / "Working").mkdir(parents=True)
            shutil.copy2(tdemo / "pristine" / f"{name} - EN & ES.xlsx", troot / name / f"{name} - EN & ES.xlsx")
            for one in sorted((tdemo / "pristine" / "Working").glob(f"{name} - *")):
                shutil.copy2(one, troot / name / "Working" / one.name)
        for extra in ("idiograph-gets.json", "idiograph-codes.json"):
            shutil.copy2(tdemo / "pristine" / extra, troot / extra)
        held = json.loads((tdemo / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
        held["agents"] = {"allowed": True, "at": "2026-12-17T09:00:00+00:00"}
        (troot / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
        tcfg = base / "tcfg.json"
        tcfg.write_text(json.dumps({"projects": [{"root": str(troot)}], "interviewer": "Adam", "corpus": "",
                                    "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
        code, tshow, err = run_in(troot, tcfg, "gets", "show")
        tid = tshow["id"]
        ttarget = tshow["themes"][0]["id"]
        spec_file.write_text(json.dumps({"request": REQUEST, "operations": [{"op": "set_aside", "items": [ttarget]}]}), encoding="utf-8")
        before_t = digest(troot)
        code, tdry, err = run_in(troot, tcfg, "gets", "apply", tid, "--ops", str(spec_file), "--note", REQUEST, "--dry-run")
        check("495: in a thematic analysis project a theme set aside by a dry run writes nothing and is named in labels_aside",
              code == 0 and [x["id"] for x in tdry["labels_aside"]] == [ttarget] and digest(troot) == before_t, err + json.dumps(tdry)[:300])
        code, tdone, err = run_in(troot, tcfg, "gets", "apply", tid, "--ops", str(spec_file), "--note", REQUEST)
        code2, tshow2, err2 = run_in(troot, tcfg, "gets", "show")
        check("495: and set aside for real, read in aside_groups with its code cards, out of themes",
              code == 0 and code2 == 0 and [t["id"] for t in tshow2.get("aside_groups") or []] == [ttarget]
              and ttarget not in [t["id"] for t in tshow2["themes"]], err + err2 + json.dumps(tdone)[:300])
        spec_file.write_text(json.dumps({"request": REQUEST, "operations": [{"op": "put_back", "items": [ttarget]}]}), encoding="utf-8")
        code, tback, err = run_in(troot, tcfg, "gets", "apply", tid, "--ops", str(spec_file), "--note", REQUEST)
        code2, tshow3, err2 = run_in(troot, tcfg, "gets", "show")
        check("495: and put back, the theme and its code cards as they were",
              code == 0 and not tshow3.get("aside_groups")
              and [(t["id"], [c["key"] for c in t["cards"]]) for t in tshow3["themes"]]
              == [(t["id"], [c["key"] for c in t["cards"]]) for t in tshow["themes"]], err + err2 + json.dumps(tback)[:300])

        # ── 13. the guide, the skill and both MCP tools say it, and the English catalogue holds the lines
        tools = {t["name"]: json.dumps(t) for t in mcp_server.tools_for("idiograph")}
        guide = support.source("docs/agents.md").read_text(encoding="utf-8")
        skill = support.source("skills/idiograph/SKILL.md").read_text(encoding="utf-8")
        check("495: the guide, the skill and both MCP tools say that set_aside and put_back take a label, a PET, a sub-PET or a "
              "group, and name labels_aside",
              all("Set aside and put back a whole label" in t and "labels_aside" in t for t in (guide, skill))
              and all("PET, sub-PET or group" in tools[n] and "aside_groups" in tools[n] for n in ("board_apply", "gets_apply")), "")
    finally:
        (agent_changes.ALL_OPS, old_place, server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY) = kept
        if old_place is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = old_place
