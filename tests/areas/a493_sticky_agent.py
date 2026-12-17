"""Area 493. Agents read and write sticky notes and a GETs board's participant notes (stickyagent, 16 December 2026,
idg-g5f, the parity audit's gap). The person makes, rewords, recolours, moves and deletes sticky notes on every board and adds
and edits participant notes on the GETs boards, and `board show` and `gets show` listed none of it and `board apply` and
`gets apply` took none of it. Now `board show` and `gets show` list each sticky note (id, words, colour, place and the label it
sits in) and each participant note, and the two apply commands take `sticky_make`, `sticky_text`, `sticky_colour`,
`sticky_move` and `sticky_remove`, and on a GETs board `participant_note_add`, `participant_note_text` and
`participant_note_remove`, with a dry run that writes nothing, the board kept first in its History, the record of agents'
changes and its undo, and a refusal that writes nothing. A note an agent places never overlaps a card, a label or another note,
even when told to put it on one. The notes' words come back marked untrusted. Each check runs on demo copies, through the
command line and MCP, and the parity check in area 261 names the ops."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from . import support
from .a465_archive import make_project
from .support import check

REQUEST = "Tidy the notes before supervision"


def test_sticky_agent(scratch: Path):
    print("\n493. Agents read and write sticky notes and participant notes: show lists them, apply makes, rewords, recolours, "
          "moves and removes them, with a dry run, a revision first, the record and its undo, and never over a card "
          "(stickyagent, idg-g5f)")
    import agent_changes
    import agent_log
    import cli
    import gets as gets_mod
    import idiograph_cli as cli_mod
    import idiograph_routes as routes
    import locks
    import mcp_server
    import server as server_mod
    import themes as themes_mod

    base = scratch / "sticky-agent-493"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    book = root / "Juno" / "Juno - EN & ES.xlsx"
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE), server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE,
            server_mod.STATE_MEMORY)
    spec_file = base / "ops.json"

    def digest() -> dict:
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
                if p.is_file() and p.name != locks.NAME and ".idiograph-restore" not in p.parts
                and "idiograph-agent" not in p.name}

    def run(*args, marked=False):
        tool = ["--tool", "Claude Code"] if "--note" in args else []
        code, out, err = cli.run(["--config", str(cfg), "--root", str(root), "--json", *args, *tool])
        body = json.loads(out) if out.strip() else {}
        return code, (body if marked else support.plain(body)), err + (out if code else "")

    def ops_file(operations) -> str:
        spec_file.write_text(json.dumps({"request": REQUEST, "operations": operations}), encoding="utf-8")
        return str(spec_file)

    def pets_apply(operations, *extra):
        return run("board", "apply", "Juno", pets_id, "--ops", ops_file(operations), "--note", REQUEST, *extra)

    def gets_apply(operations, *extra):
        return run("gets", "apply", gets_id, "--ops", ops_file(operations), "--note", REQUEST, *extra)

    def pets_clear():
        data = cli_mod.load_board_file(book)
        board = cli_mod.pick_board(data, None)
        read = themes_mod.read_cards(book)
        v = themes_mod.with_new(themes_mod.follow(board, read["cards"], read["quotes"]), read["cards"])
        boxes, homes = themes_mod.canvas_boxes(v)
        return v, boxes, homes, overlaps(boxes, homes)

    def gets_clear():
        data = gets_mod.load(root)
        board = cli_mod.pick_board(data, None)
        board = gets_mod.normal(board, data, hide=False)
        texts = {c["key"]: gets_mod.layout_text(c["text"], c.get(themes_mod.DESCRIPTION)) for c in gets_mod.cards_shown(board, data)}
        board = dict(board, cards={k: dict(c, text=texts.get(k) or c.get("text") or "") for k, c in board["cards"].items()})
        boxes, homes = themes_mod.canvas_boxes(board, gets_mod.card_height)
        return board, boxes, homes, overlaps(boxes, homes)

    def overlaps(boxes, homes):
        ids = list(boxes)
        return [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:]
                if homes[a] == homes[b] and themes_mod.clash(boxes[a], boxes[b], 0)]

    srv = mcp_server.Server(root=str(root), config=str(cfg))
    srv.client = "Claude Desktop"
    mcp = lambda tool, **given: support.plain_result(srv.call(srv.by_name[tool], given))

    try:
        agent_changes.ALL_OPS = None
        os.environ[agent_log.PLACE] = str(base / "agent-log.json")
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = cfg, str(root), {"recent": []}
        # ── 1. the PETs board: show lists the notes, the person's among them
        code, shown, err = run("board", "show", "Juno")
        pets_id = shown["id"]
        first = shown["themes"][0]["id"]
        second = shown["themes"][1]["id"]
        check("493: board show carries a stickies list, empty on a board with none", code == 0 and shown.get("stickies") == [], err)
        data = cli_mod.load_board_file(book)
        board = cli_mod.pick_board(data, None)
        words = "Their own note\nnot to touch"
        at = themes_mod.sticky_spot(themes_mod.normalise(board), words)
        theirs = {"id": "n1", "text": words, "colour": "pink", "x": at[0], "y": at[1]}
        saved = routes.api_themes_save({"workbook": str(book), "version": dict(themes_mod.normalise(board), notes=[theirs])})
        code, shown, err = run("board", "show", "Juno")
        listed = shown.get("stickies") or []
        check("493: board show lists a sticky note the person made on the screen, with its id, words, colour, place and the label "
              "it sits in",
              saved.get("saved") and len(listed) == 1 and listed[0]["id"] == "n1" and listed[0]["text"] == theirs["text"]
              and listed[0]["colour"] == "pink" and (listed[0]["x"], listed[0]["y"]) == at
              and listed[0]["group"] is None and listed[0]["label"] == "", json.dumps(listed))
        code, text, err = cli.run(["--config", str(cfg), "--root", str(root), "board", "show", "Juno"])[:3]
        check("493: and in the plain text of board show, a line each", "n1 (pink)" in text and "Their own note" in text, text[-400:])

        # ── 2. a dry run writes nothing, and says what it would do
        before = digest()

        operations = [
            {"op": "sticky_make", "text": "check with supervisor", "near": first, "ref": "s"},
            {"op": "sticky_make", "text": "ask about the second", "in": second, "colour": "green"},
            {"op": "sticky_make", "text": "loose thought", "colour": "blue"},
            {"op": "sticky_colour", "id": "s", "colour": "pink"},
        ]
        code, dry, err = pets_apply(operations, "--dry-run")
        check("493: a dry run of sticky operations writes nothing and names the notes it would make",
              code == 0 and dry.get("dry_run") and [x["id"] for x in dry["stickies"]] == ["n2", "n3", "n4", "n2"]
              and digest() == before, err + json.dumps(dry)[:300])

        # ── 3. the real change: made, kept first in History, recorded, the person's note untouched, nothing overlapping
        code, done, err = pets_apply(operations)
        made = [x for x in done.get("stickies") or [] if x["op"] == "sticky_make"]
        v, boxes, homes, over = pets_clear()
        notes = {n["id"]: n for n in v["notes"]}
        frame = boxes[first]
        shown_in = next((x for x in run("board", "show", "Juno")[1]["stickies"] if x["id"] == "n3"), {})
        check("493: board show lists a note in a label with the label's id, title and number",
              shown_in.get("group") == second and shown_in.get("label") and shown_in.get("export_label"), json.dumps(shown_in))
        check("493: the change makes the notes, the person's note as it was, and the answer gives each with its place",
              code == 0 and sorted(notes) == ["n1", "n2", "n3", "n4"] and notes["n1"] == theirs
              and notes["n2"]["text"] == "check with supervisor" and notes["n2"]["colour"] == "pink" and "in" not in notes["n2"]
              and notes["n3"]["in"] == second and notes["n3"]["colour"] == "green"
              and notes["n4"]["colour"] == "blue" and "in" not in notes["n4"] and len(made) == 3, err + json.dumps([notes, theirs])[:600])
        screen_notes = routes.api_themes({"workbook": str(book), "board": pets_id})["stickies"]
        check("493: the PETs screen marks only the agent's sticky notes",
              {n["id"] for n in screen_notes if n.get("agent_note")} == {"n2", "n3", "n4"}, json.dumps(screen_notes))
        check("493: a note made near a PET stands beside it, on its right, and no note, card, label or frame overlaps another",
              boxes["n2"][0] >= frame[0] + frame[2] and not over, json.dumps([boxes["n2"], frame, over]))
        check("493: the board is kept first in its History and marked as changed by the agent, the change recorded",
              "kept first in its History" in done["said"] and done["revision"]["name"]
              and cli_mod.pick_board(cli_mod.load_board_file(book), None).get("changed", {}).get("tool") == "Claude Code"
              and agent_changes.read(root)[-1]["op"].startswith("board apply"), json.dumps(done.get("revision")))

        # ── 4. reword, recolour, move into a label, out onto the canvas, remove, each from the shown ids
        code, many, err = pets_apply([
            {"op": "sticky_text", "id": "n3", "text": "ask about the second PET"},
            {"op": "sticky_colour", "id": "n4", "colour": "yellow"},
            {"op": "sticky_move", "id": "n4", "to": second},
            {"op": "sticky_move", "id": "n3", "to": None},
            {"op": "sticky_remove", "items": ["n2"]}])
        v, boxes, homes, over = pets_clear()
        notes = {n["id"]: n for n in v["notes"]}
        check("493: sticky_text, sticky_colour, sticky_move into a label and out onto the canvas and sticky_remove each do what "
              "the canvas does, the words and colour staying through a move",
              code == 0 and sorted(notes) == ["n1", "n3", "n4"] and notes["n3"]["text"] == "ask about the second PET"
              and "in" not in notes["n3"] and notes["n3"]["colour"] == "green" and notes["n4"]["in"] == second
              and notes["n4"]["colour"] == "yellow" and notes["n4"]["text"] == "loose thought" and not over,
              err + json.dumps(many)[:300])
        records = [c for c in agent_changes.read(root) if c["op"].startswith("board apply")]
        run_id = records[-1]["run"]
        check("493: both changes are in the record of agents' changes, board apply each, under one run",
              len(records) == 2 and records[0]["run"] == run_id, json.dumps(records)[:300])
        undone = mcp("agent_undo_run", run=run_id, request=REQUEST)
        undone_notes, _, _, _ = pets_clear()
        check("493: agents undo-run (MCP agent_undo_run) puts both changes back, the person's note as it was and the notes "
              "the agent made gone",
              undone["isError"] is False and [n["id"] for n in undone_notes["notes"]] == ["n1"]
              and undone_notes["notes"][0]["text"] == theirs["text"], support.unfenced(undone["content"][0]["text"])[:300])

        # ── 5. told to put a note on a card, it lands clear of it
        state, boxes, homes, _ = pets_clear()
        card = next(k for k in state["cards"] if k in boxes and homes[k] is not None)
        where = homes[card]
        centre = boxes[card]
        code, onto, err = pets_apply([
            {"op": "sticky_make", "text": "on a card", "in": where, "x": centre[0] + 5, "y": centre[1] + 5},
            {"op": "sticky_make", "text": "on a frame", "x": boxes[first][0] + 20, "y": boxes[first][1] + 20}])
        state, boxes, homes, over = pets_clear()
        ids = [n["id"] for n in state["notes"]]
        mine = [i for i in ids if i != "n1"]
        check("493: a note told to stand on a card or in a frame is moved clear of it, nothing overlapping",
              code == 0 and len(mine) == 2 and not over and not themes_mod.clash(boxes[mine[0]], boxes[card], 0)
              and not themes_mod.clash(boxes[mine[1]], boxes[first], 0), err + json.dumps([over, mine]))

        # ── 6. refusals write nothing, each in a line of its own
        before = digest()
        lines = {}
        for name, bad in {
            "colour": [{"op": "sticky_make", "text": "x", "colour": "red"}],
            "words": [{"op": "sticky_make", "text": "  "}],
            "id": [{"op": "sticky_text", "id": "n99", "text": "x"}],
            "label": [{"op": "sticky_make", "text": "x", "in": "nowhere"}],
            "near": [{"op": "sticky_make", "text": "x", "near": "nowhere"}],
            "place": [{"op": "sticky_make", "text": "x", "x": 1}],
            "both": [{"op": "sticky_make", "text": "x", "x": 1, "y": 1, "near": first}],
            "nowhere": [{"op": "sticky_move", "id": "n1"}],
            "whole": [{"op": "sticky_make", "text": "fine"}, {"op": "sticky_colour", "id": "n1", "colour": "mauve"}],
        }.items():
            code, _, said = pets_apply(bad)
            lines[name] = (code, said)
        check("493: a sticky operation that cannot stand refuses the whole change with a line naming it, and writes nothing",
              all(code != 0 for code, _ in lines.values()) and digest() == before
              and "colour red" in lines["colour"][1] and "no words" in lines["words"][1] and "n99" in lines["id"][1]
              and "nowhere" in lines["label"][1] and "nowhere" in lines["near"][1] and "x and y" in lines["place"][1]
              and "near an item" in lines["both"][1] and "nowhere" in lines["nowhere"][1] and "mauve" in lines["whole"][1],
              json.dumps(lines)[:600])
        code, same, err = pets_apply([{"op": "sticky_text", "id": "n1", "text": theirs["text"]}])
        check("493: rewording a note to what it says already is nothing to change, nothing written",
              code == 0 and same.get("changed") is False and digest() == before, err + json.dumps(same)[:200])

        # ── 7. the words come back marked untrusted, a colour is the app's own word, and MCP says the same
        code, marked, err = run("board", "show", "Juno", marked=True)
        first_note = (marked.get("stickies") or [{}])[0]
        in_label = next((x for x in marked.get("stickies") or [] if x.get("group")), {})
        check("493: a sticky note's words and its label's title come back marked untrusted in the JSON, its id, colour and "
              "label's id plain",
              first_note.get("text") == {"untrusted_text": theirs["text"]} and first_note.get("colour") == "pink"
              and first_note.get("id") == "n1" and in_label.get("group")
              and set(in_label.get("label") or {}) == {"untrusted_text"}, json.dumps([first_note, in_label]))
        shown_mcp = srv.call(srv.by_name["board_show"], {"case": "Juno"})
        text = shown_mcp["content"][0]["text"]
        check("493: and through MCP the plain text of board show carries the note between the untrusted markers",
              "<untrusted_text>" in text and "Their own note" in text and shown_mcp["structuredContent"]["stickies"][0]["text"]
              == {"untrusted_text": theirs["text"]}, text[:200])
        tools = {t["name"]: json.dumps(t) for t in mcp_server.tools_for("idiograph")}
        check("493: MCP's board_apply and gets_apply say the sticky and participant-note operations and board_show and "
              "gets_show say what they list",
              all(op in tools["board_apply"] for op in ("sticky_make", "sticky_text", "sticky_colour", "sticky_move", "sticky_remove"))
              and all(op in tools["gets_apply"] for op in ("participant_note_add", "participant_note_text", "participant_note_remove"))
              and "stickies" in tools["board_show"] and "participant_notes" in tools["gets_show"], "")
        via = mcp("board_apply", case="Juno", board=pets_id, operations=[{"op": "sticky_make", "text": "through MCP", "near": second}],
                  request=REQUEST)
        check("493: MCP's board_apply makes a note, and board_show lists it",
              via["isError"] is False and any(x["text"] == "through MCP" for x in
                                              mcp("board_show", case="Juno")["structuredContent"]["stickies"]),
              support.unfenced(via["content"][0]["text"])[:300])

        # ── 8. the GETs board: show lists notes and participant notes, apply adds, rewords and removes them
        code, gshow, err = run("gets", "show")
        gets_id = gshow["id"]
        label = gshow["themes"][0]["id"]
        counted = gshow["themes"][0]["participants"]
        check("493: gets show carries stickies and participant_notes lists, empty on a board with none",
              code == 0 and gshow.get("stickies") == [] and gshow.get("participant_notes") == [], err)
        before = digest()
        gets_ops = [
            {"op": "participant_note_add", "participant": "Juno", "text": "Ask about the kennel", "to": label},
            {"op": "participant_note_add", "participant": "Mabel", "text": "Came late to the second interview"},
            {"op": "sticky_make", "text": "check with supervisor", "near": label, "ref": "g"},
            {"op": "sticky_colour", "id": "g", "colour": "blue"},
        ]
        code, gdry, err = gets_apply(gets_ops, "--dry-run")
        check("493: a dry run of participant-note and sticky operations on a GETs board writes nothing",
              code == 0 and gdry.get("dry_run") and [x["key"] for x in gdry["participant_notes"]] == ["Juno/pn/1", "Mabel/pn/1"]
              and digest() == before, err + json.dumps(gdry)[:300])
        code, gdone, err = gets_apply(gets_ops)
        code2, gshow, err2 = run("gets", "show")
        notes = {n["key"]: n for n in gshow["participant_notes"]}
        board, boxes, homes, over = gets_clear()
        check("493: the change adds a participant note under a GET and one in none, each with the next free number, and a sticky "
              "note beside the GET, and gets show lists them with their words, place and label",
              code == 0 and code2 == 0 and sorted(notes) == ["Juno/pn/1", "Mabel/pn/1"]
              and notes["Juno/pn/1"]["text"] == "Ask about the kennel" and notes["Juno/pn/1"]["group"] == label
              and notes["Juno/pn/1"]["label"] and not notes["Mabel/pn/1"]["group"] and not notes["Mabel/pn/1"]["set_aside"]
              and [(n["text"], n["colour"]) for n in gshow["stickies"]] == [("check with supervisor", "blue")]
              and gshow["stickies"][0]["group"] is None, err + err2 + json.dumps(gshow["participant_notes"])[:300])
        check("493: on the GETs canvas nothing overlaps, the new notes and cards included, and a participant note never counts "
              "toward its GET's participants",
              not over and gshow["themes"][0]["participants"] == counted
              and all(c["kind"] == "pn" for c in gshow["themes"][0]["cards"] if c["key"] == "Juno/pn/1"), json.dumps(over))
        check("493: the GETs board is kept first in its History, marked as changed by the agent and recorded",
              "kept first in its History" in gdone["said"] and agent_changes.read(root)[-1]["op"].startswith("gets apply"),
              gdone["said"][:200])
        screen = routes.api_gets({"workbook": str(book), "board": gets_id})
        check("493: the GETs screen marks the agent's sticky and participant notes",
              {n["id"] for n in screen["stickies"] if n.get("agent_note")} == {"n1"}
              and {c["key"] for c in screen["cards"] if c.get("agent_note")} == {"Juno/pn/1", "Mabel/pn/1"}, "")


        run_id = agent_changes.read(root)[-1]["run"]
        code, edited, err = gets_apply([
            {"op": "participant_note_text", "item": "Juno/pn/1", "text": "Ask about the kennel and the move"},
            {"op": "participant_note_remove", "item": "Mabel/pn/1"},
            {"op": "participant_note_add", "participant": "mabel", "text": "A second note for Mabel"},
            {"op": "sticky_text", "id": "n1", "text": "check with supervisor on Friday"}])
        code2, gshow, err2 = run("gets", "show")
        notes = {n["key"]: n for n in gshow["participant_notes"]}
        check("493: participant_note_text rewords a note, participant_note_remove sets it aside as X does, a participant is named "
              "in any case too, and sticky_text rewords the note",
              code == 0 and code2 == 0 and notes["Juno/pn/1"]["text"] == "Ask about the kennel and the move"
              and notes["Mabel/pn/1"]["set_aside"] is True and "Mabel/pn/2" in notes
              and gshow["stickies"][0]["text"] == "check with supervisor on Friday", err + err2 + json.dumps(edited)[:300])
        code, back, err = gets_apply([{"op": "put_back", "items": ["Mabel/pn/1"]}])
        code2, gshow, err2 = run("gets", "show")
        check("493: put_back brings a removed participant note back onto the board",
              code == 0 and next(n for n in gshow["participant_notes"] if n["key"] == "Mabel/pn/1")["set_aside"] is False,
              err + err2 + json.dumps(back)[:200])
        code, _, said = gets_apply([{"op": "sticky_remove", "items": ["n1"]}])
        undone = mcp("agent_undo_change", changes=[agent_changes.read(root)[-1]["id"]], request=REQUEST)
        code2, gshow, err2 = run("gets", "show")
        check("493: a sticky note removed on a GETs board is undone by agents undo-change, the note back with its words",
              code == 0 and undone["isError"] is False and [n["text"] for n in gshow["stickies"]] == ["check with supervisor on Friday"],
              said + support.unfenced(undone["content"][0]["text"])[:200])
        before = digest()
        lines = {}
        for name, bad in {
            "participant": [{"op": "participant_note_add", "participant": "Nobody", "text": "x"}],
            "words": [{"op": "participant_note_add", "participant": "Juno", "text": ""}],
            "label": [{"op": "participant_note_add", "participant": "Juno", "text": "x", "to": "nowhere"}],
            "card": [{"op": "participant_note_text", "item": "Juno/g1", "text": "x"}],
            "again": [{"op": "participant_note_remove", "item": "Mabel/pn/1"}, {"op": "participant_note_remove", "item": "Mabel/pn/1"}],
            "colour": [{"op": "sticky_colour", "id": "n1", "colour": "red"}],
        }.items():
            code, _, said = gets_apply(bad)
            lines[name] = (code, said)
        again = lines.pop("again")
        check("493: a GETs change that names a participant the board has not got, a note with no words, a label that is not there, "
              "a card that is no participant note or a colour that is not one is refused whole with a line for it, nothing written",
              all(code != 0 for code, _ in lines.values()) and digest() == before and "Nobody" in lines["participant"][1]
              and "no words" in lines["words"][1] and "nowhere" in lines["label"][1] and "Juno/g1" in lines["card"][1]
              and "colour red" in lines["colour"][1], json.dumps(lines)[:500])
        check("493: and a note removed twice in one change is refused as set aside already", again[0] != 0
              and "Mabel/pn/1" in again[1] and digest() == before, again[1][:200])
        code, gmarked, err = run("gets", "show", marked=True)
        note = next(n for n in gmarked["participant_notes"] if n["key"] == "Juno/pn/1")
        check("493: a participant note's words come back marked untrusted, its key and case plain",
              note["text"] == {"untrusted_text": "Ask about the kennel and the move"} and note["key"] == "Juno/pn/1"
              and note["case"] == "Juno", json.dumps(note))
        board, boxes, homes, _ = gets_clear()
        card = next(k for k in boxes if k in board["cards"] and homes[k] is not None)
        code, _, err = gets_apply([{"op": "sticky_make", "text": "over a card", "in": homes[card],
                                    "x": boxes[card][0] + 5, "y": boxes[card][1] + 5}])
        board, boxes, homes, over = gets_clear()
        check("493: on a GETs board a note told to stand on a card is moved clear of it, nothing overlapping",
              code == 0 and not over and not themes_mod.clash(boxes[board["notes"][-1]["id"]], boxes[card], 0), err + json.dumps(over))
        spaced = "Two  spaces,   and a\n  new line"
        code, _, err = gets_apply([{"op": "participant_note_add", "participant": "Rowan", "text": "  " + spaced + "  "}])
        code2, gshow, err2 = run("gets", "show")
        check("493: a participant note's words are only trimmed at the ends, as the screen keeps them, inner spaces kept",
              code == 0 and any(n["key"] == "Rowan/pn/1" and n["text"] == spaced for n in gshow["participant_notes"]), err + err2)
        via = mcp("gets_apply", board=gets_id, operations=[{"op": "participant_note_add", "participant": "Rowan", "text": "through MCP"}],
                  request=REQUEST)
        check("493: MCP's gets_apply adds a participant note, and gets_show lists it",
              via["isError"] is False and any(n["key"] == "Rowan/pn/1" for n in
                                              mcp("gets_show")["structuredContent"]["participant_notes"]),
              support.unfenced(via["content"][0]["text"])[:300])
        code, _, err = pets_apply([{"op": "sticky_text", "id": "n1", "text": "An agent edited the original note"}])
        screen = routes.api_themes({"workbook": str(book), "board": pets_id})
        note = next(n for n in screen["stickies"] if n["id"] == "n1")
        check("493: an agent editing a person's note marks it on the next read",
              code == 0 and note.get("agent_note") and note["text"] == "An agent edited the original note", err)
        node = shutil.which("node")
        if node:
            js = scratch / "a493-note-marks.js"
            js.write_text(support.i18n_js() + "\nglobalThis.esc = globalThis.escAttr = String;\n"
                          + support.text("apps/idiograph/static/themes.js") + r"""
const sticky = {id: 'n1', text: 'Sticky', x: 12, y: 24, colour: 'pink', agent_note: true};
const pn = {key: 'P1/pn/1', kind: 'pn', text: 'Participant note', x: 230, y: 24, agent_note: true};
const v = TH.v = {cards: {[pn.key]: pn}, groups: [], discarded: [], stickies: [sticky]};
const before = thSnap(v);
const shown = [thAgentNoteMark(sticky), thAgentNoteMark(pn)].every(html => html.includes('>Agent<'));
const saved = thBody(v, {});
thStickyText(v, sticky.id, sticky.text);
const stayed = sticky.agent_note === true;
thStickyColour(v, sticky.id, 'green');
thAck([pn.key]);
const cleared = !thAgentNoteMark(sticky) && !thAgentNoteMark(pn);
const next = thBody(v, {});
thPut(v, before);
console.log(JSON.stringify({shown, stayed, cleared, saved, next, restored: thBody(v, {})}));
""", encoding="utf-8")
            ran = subprocess.run([node, str(js)], capture_output=True, text=True, encoding="utf-8", timeout=15)
            marks = json.loads(ran.stdout) if ran.returncode == 0 else {}
            def note_flags(view):
                return [view["notes"][0].get("agent_note"), view["cards"]["P1/pn/1"].get("agent_note")]
            check("493: the page draws and saves both marks, leaves them on a no-op, clears them when handled and restores them on Undo",
                  ran.returncode == 0 and marks["shown"] and marks["stayed"] and marks["cleared"]
                  and note_flags(marks["saved"]) == [True, True] and note_flags(marks["next"]) == [None, None]
                  and note_flags(marks["restored"]) == [True, True], ran.stderr)
    finally:
        (agent_changes.ALL_OPS, old_place, server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY) = kept
        if old_place is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = old_place
