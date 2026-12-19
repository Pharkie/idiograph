"""Area 475: a draft review comment or suggestion can be taken back (draftwithdraw, 14 December 2026, bead idg-yde).

Working together lets a reviewer, or an agent for him, draft comments and suggestions on a participant he does not own,
kept on his computer until Send review. Until now nobody could take one back: the review ops had no withdraw or edit, the
screen showed the drafts with Send review alone, and an agent's draft, written inside the hidden team folder, was in no
restore point, so Undo this run left it and the project's record of agents' changes had no line for it.

What is checked, with two scratch installs as areas 343 and 368 run them (Adam's and Curt's, joined as one team over the
loopback transport): the gap first, that an agent's draft through the command line has a line in the record and its run's
undo takes the draft away; then Remove and Edit of a comment and of a suggestion from the page, each with a dry run that
writes nothing; the agents' ops `team draft-remove` and `team draft-edit`, through the command line and MCP, each with a
dry run, recorded in the record and undone from Project history alone or with their run, an undo that leaves a draft
sent since as it is; and a sent comment, which is its owner's to keep, refused by both.

The fixture is invented: the demo's three dog owners, copied for each install."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from . import support
from .support import DEMO_SHIPPED, check, skip

ASKED = "Draft a comment for Adam."
# the refusal of an Undo whose file cannot be read at that moment (draftundo3)
UNREAD = "Juno could not be read just now, so the draft was not put back. Try Undo again in a moment."


def make_project(root: Path) -> None:
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    for name in ("Juno", "Rowan", "Mabel"):
        case = root / name
        (case / "Working").mkdir(parents=True)
        shutil.copy2(DEMO_SHIPPED / f"{name} - EN & ES.xlsx", case / f"{name} - EN & ES.xlsx")
        for kind in ("progress", "themes"):
            side = DEMO_SHIPPED / "Working" / f"{name} - EN & ES.{kind}.json"
            if side.exists():
                shutil.copy2(side, case / "Working" / side.name)
    shutil.copy2(DEMO_SHIPPED / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / "idiograph-project.json").write_text(json.dumps({
        "name": "Living with a dog", "agents": {"allowed": True, "at": "2026-12-14T09:00:00+00:00"}}), encoding="utf-8")


def test_draft_withdraw(scratch: Path):
    print("\n475. A draft review comment or suggestion can be removed, edited and undone: from the page, through the "
          "command line and MCP with a dry run, an agent's draft in the record and its run's undo, a sent comment "
          "kept (draftwithdraw)")
    import agent_changes
    import cli
    import idiograph_cli as icli
    import idiograph_routes as routes
    import mcp_server
    import project_history
    import review
    import server as server_mod
    import team
    import team_sync
    import themes
    import transport
    from workbook import WorkbookError

    base = scratch / "team-475"
    shutil.rmtree(base, ignore_errors=True)
    homes = {}
    for who in ("adam", "curt"):
        root = base / who / "Dogs"
        make_project(root)
        cfg = base / who / "config.json"
        cfg.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Adam", "your_name": who.title(),
                                   "corpus": "", "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
        homes[who] = {"root": root, "config": cfg, "book": root / "Juno" / "Juno - EN & ES.xlsx"}
    A, C = homes["adam"]["root"], homes["curt"]["root"]
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, team.DEVICE_PATH,
            transport.OVERRIDE, os.environ.pop(transport.ENV, None), agent_changes.ALL_OPS)
    env = kept[5]
    hub = {"hub": transport.Hub()}
    transport.OVERRIDE = lambda dev, data: transport.Loopback(dev.get("id") or "", hub=hub["hub"])

    def at(who):
        server_mod.CONFIG_PATH = homes[who]["config"]
        server_mod.ROOT_OVERRIDE = None
        server_mod.STATE_MEMORY = {"recent": []}
        team.DEVICE_PATH = None

    def page(who, body):
        at(who)
        return routes.api_team_review(dict(body, root=routes.project_id(homes[who]["root"])))

    def wt(who, **body):
        at(who)
        return routes.api_team(dict(body, root=str(homes[who]["root"])))

    def sync(who):
        at(who)
        return team_sync.sync(homes[who]["root"])

    def run(who, *args, raw=False):
        at(who)
        code, out, err = cli.run(["--config", str(homes[who]["config"]), "--root", str(homes[who]["root"]), "--json",
                                  *args])
        got = json.loads(out) if out.strip() else {}
        return code, (got if raw else support.plain(got)), err + (json.dumps(got.get("error", "")) if code != 0 else "")

    def drafts(who, case="Juno"):
        st = page(who, {"op": "state", "case": case})
        return st["drafts"], st["suggested"]

    def turns(who):
        at(who)
        rows, _ = icli.turns_of(homes[who]["book"], "Initial")
        return rows

    try:
        agent_changes.ALL_OPS = True
        wt("adam", op="on", name="Adam")
        made = wt("adam", op="invite")
        wt("curt", op="on", name="Curt")
        wt("curt", op="join", words=made["words"], name="Curt")
        wt("adam", op="admit", invite=made["invite"], match=True)
        wt("curt", op="joined", invite=made["invite"])
        for who in ("curt", "adam", "curt"):
            sync(who)
        rows = turns("curt")
        turn = next(t for t in rows if len(t["statements"]) >= 2 and t["name"] != "Adam")
        row, first = turn["row"], turn["statements"][0]
        key0 = themes.card_key("Initial", row, 0)
        on = ["--on", "statement", "--key", key0, "--words", first]

        # 1. the gap: an agent's draft comment through the command line has a line in the record, and its run's
        # undo takes the draft away
        n_rec = len(agent_changes.read(C))
        code, w, err = run("curt", "team", "comment", "Juno", *on, "--text", "I do not agree with this reading",
                           "--note", ASKED, "--tool", "Claude Code")
        rec = agent_changes.read(C)
        mine = [e for e in rec[n_rec:] if e.get("op") == "team comment"]
        code_u, u, err_u = run("curt", "agents", "undo-run", mine[-1]["run"] if mine else "none", "--note",
                               "Undo the draft")
        left, _s = drafts("curt")
        check("475: an agent's draft comment through the command line is a line in the record of agents' changes and "
              "Undo this run takes the draft away", code == 0 and len(mine) == 1 and code_u == 0 and not left,
              err + err_u + json.dumps([rec[n_rec:], left])[:600])

        # 2. three drafts on Juno from the page and the command line: two comments and a wording
        key1 = themes.card_key("Initial", row, 1)
        c1 = page("curt", {"op": "comment", "case": "Juno", "text": "First thought",
                           "on": {"kind": "statement", "key": key0, "words": first, "time": turn["time"]}})
        c2 = page("curt", {"op": "comment", "case": "Juno", "text": "Second thought",
                           "on": {"kind": "statement", "key": key1, "words": turn["statements"][1]}})
        s1 = page("curt", {"op": "suggest", "case": "Juno", "text": "Home with the dog in it, never a thought first",
                           "reason": "It reads as her summing up.",
                           "on": {"kind": "statement", "key": key0, "words": first, "time": turn["time"]}})
        code, a1, err = run("curt", "team", "comment", "Juno", "--on", "statement", "--key", key1, "--words",
                            turn["statements"][1], "--text", "An agent's thought", "--note", ASKED, "--tool", "Claude Code")
        ids = {"c1": c1["id"], "c2": c2["id"], "s1": s1["id"], "a1": a1.get("id")}
        some, wording = drafts("curt")
        check("475: the page and the command line keep three comments and a wording as drafts, each with its id",
              code == 0 and len(some) == 3 and len(wording) == 1 and all(ids.values()), err + json.dumps(ids))

        # 3. Remove from the page: a dry run writes nothing, the real one takes that comment alone, with a line in
        # the project's History, and writing it again by the op that wrote it (the foot's Undo) restores it
        drafts_file = C / ".idiograph-team" / "drafts.json"
        before = drafts_file.read_bytes()
        n_hist = len(project_history.load(C))
        dry = page("curt", {"op": "draft_remove", "case": "Juno", "draft": ids["c1"], "dry_run": True})
        same = drafts_file.read_bytes() == before and len(project_history.load(C)) == n_hist
        gone = page("curt", {"op": "draft_remove", "case": "Juno", "draft": ids["c1"]})
        some, wording = drafts("curt")
        check("475: Remove of a draft comment from the page: its dry run writes nothing, the real one takes that "
              "comment alone away and the project's History keeps a line",
              dry.get("dry_run") is True and same and gone.get("dry_run") is False
              and [d["id"] for d in some] == [ids["c2"], ids["a1"]] and len(wording) == 1
              and len(project_history.load(C)) == n_hist + 1 and project_history.load(C)[-1]["op"] == "team draft-remove",
              json.dumps([dry, gone, some])[:600])
        again = page("curt", {"op": "comment", "case": "Juno", "text": "First thought",
                              "on": {"kind": "statement", "key": key0, "words": first, "time": turn["time"]}})
        some, wording = drafts("curt")
        check("475: the foot's Undo of a removal writes the draft again as it was, its words and what it is on",
              [d["text"] for d in some] == ["Second thought", "An agent's thought", "First thought"]
              and some[-1]["key"] == key0 and again.get("id"), json.dumps(some)[:400])
        ids["c1"] = again["id"]

        # 4. Edit from the page: a comment's words and a wording's words and reason, a dry run writing nothing, an
        # empty one, one of no change and a reason on a comment refused
        before = drafts_file.read_bytes()
        dry = page("curt", {"op": "draft_edit", "case": "Juno", "draft": ids["c2"], "text": "Changed", "dry_run": True})
        same = drafts_file.read_bytes() == before
        ec = page("curt", {"op": "draft_edit", "case": "Juno", "draft": ids["c2"], "text": "Second thought, changed"})
        es = page("curt", {"op": "draft_edit", "case": "Juno", "draft": ids["s1"],
                           "text": "Home, with the dog in it, never a thought first", "reason": "Shorter."})
        refused = []
        for body in ({"draft": ids["c2"], "text": "  "}, {"draft": ids["s1"], "text": first},
                     {"draft": ids["c2"], "text": "x", "reason": "why"}, {"draft": ids["c2"]}, {"draft": "nothing"}):
            try:
                page("curt", dict(body, op="draft_edit", case="Juno"))
            except WorkbookError as exc:
                refused.append(str(exc))
        some, wording = drafts("curt")
        sw = wording[0]
        check("475: Edit of a draft from the page changes it in its place, a comment's words and a wording's words "
              "and reason, its op rebuilt, a dry run writing nothing, and empty words, the same words, a reason on a "
              "comment, nothing to change and no such draft refused",
              dry.get("dry_run") is True and same and ec.get("draft") == "comment" and es.get("draft") == "suggestion"
              and next(d["text"] for d in some if d["id"] == ids["c2"]) == "Second thought, changed"
              and sw["suggested"] == "Home, with the dog in it, never a thought first" and sw["reason"] == "Shorter."
              and len(refused) == 5 and len(some) == 3 and project_history.load(C)[-1]["op"] == "team draft-edit",
              json.dumps([refused, sw])[:700])
        sg = json.loads(drafts_file.read_text(encoding="utf-8"))["suggestions"][0]
        check("475: an edited wording keeps its op as the command line would run it, the new words in their place and "
              "the passage's other statements as they are",
              sg["op"]["command"] == "turn" and sg["op"]["from"]["pairs"][0]["statement"]
              == "Home, with the dog in it, never a thought first"
              and [x["statement"] for x in sg["op"]["from"]["pairs"]][1:] == turn["statements"][1:]
              and sg["op"]["from"]["request"] == "Shorter.", json.dumps(sg["op"])[:500])

        # 5. through the command line: a dry run of each writes nothing (no line in the record, no run), the real
        # ones are lines of the record, and Undo this change brings the draft back, Undo this run too
        n_rec = len(agent_changes.read(C))
        runs_dir = C / agent_changes.STORE
        n_files = sum(1 for _f in runs_dir.rglob("*")) if runs_dir.exists() else 0
        before = drafts_file.read_bytes()
        d1, dry_r, err1 = run("curt", "team", "draft-remove", ids["a1"], "--dry-run", "--tool", "Codex")
        d2, dry_e, err2 = run("curt", "team", "draft-edit", ids["a1"], "--text", "Agent's new words", "--dry-run",
                              "--tool", "Codex")
        quiet = (drafts_file.read_bytes() == before and len(agent_changes.read(C)) == n_rec
                 and (sum(1 for _f in runs_dir.rglob("*")) if runs_dir.exists() else 0) == n_files)
        e1, edited, err3 = run("curt", "team", "draft-edit", ids["a1"], "--text", "Agent's new words", "--note",
                               "Reword my draft", "--tool", "Codex")
        r1, removed, err4 = run("curt", "team", "draft-remove", ids["c1"], "--note", "Take the first one back",
                                "--tool", "Codex")
        lines = [e for e in agent_changes.read(C)[n_rec:]]
        some, wording = drafts("curt")
        check("475: team draft-edit and team draft-remove through the command line: each dry run writes nothing, no "
              "line in the record and no run, each real one is a line of the record naming the op and the drafts",
              d1 == 0 and d2 == 0 and dry_r.get("dry_run") is True and dry_e.get("dry_run") is True and quiet
              and e1 == 0 and r1 == 0 and [e["op"] for e in lines] == ["team draft-edit", "team draft-remove"]
              and all(e["files"] == 1 and "drafts" in e["what_changed"] for e in lines)
              and [d["text"] for d in some] == ["Second thought, changed", "Agent's new words"],
              err1 + err2 + err3 + err4 + json.dumps([lines, some])[:700])
        code, dry_r2, err = run("curt", "agents", "undo-run", lines[0]["run"], "--dry-run", "--note", "Undo the run")
        code2, redo, err2 = run("curt", "agents", "undo-run", lines[0]["run"], "--note", "Undo the run")
        some, wording = drafts("curt")
        check("475: Undo this run takes an agent's edit and removal back together, each draft as it was before them",
              code == 0 and code2 == 0 and dry_r2.get("dry_run") is True
              and sorted(d["text"] for d in some) == ["An agent's thought", "First thought", "Second thought, changed"],
              err + err2 + json.dumps([dry_r2, redo, some])[:500])
        n_rec = len(agent_changes.read(C))
        a_id = next(d["id"] for d in some if d["text"] == "An agent's thought")
        run("curt", "team", "draft-remove", a_id, "--note", "Take it back", "--tool", "Codex")
        cid = agent_changes.read(C)[-1]["id"]
        gone_now = [d["text"] for d in drafts("curt")[0]]
        code, dry_u, err = run("curt", "agents", "undo-change", cid, "--dry-run", "--note", "Put it back")
        code2, undone, err2 = run("curt", "agents", "undo-change", cid, "--note", "Put it back")
        some, wording = drafts("curt")
        check("475: Undo this change alone on an agent's removal brings the draft back as it was, its dry run writing "
              "nothing",
              code == 0 and code2 == 0 and "An agent's thought" not in gone_now and dry_u.get("dry_run") is True
              and sorted(d["text"] for d in some) == ["An agent's thought", "First thought", "Second thought, changed"],
              err + err2 + json.dumps([dry_u, undone, some])[:500])

        # 6. through MCP: each with its dry run
        at("curt")
        cm = mcp_server.Server(root=str(C), config=str(homes["curt"]["config"]))
        before = drafts_file.read_bytes()
        n_rec = len(agent_changes.read(C))
        victim = next(d["id"] for d in some if d["text"] == "An agent's thought")
        res_d = cm.call(cm.by_name["team_draft_remove"], {"draft": victim, "dry_run": True, "request": "Take it back."})
        res_e = cm.call(cm.by_name["team_draft_edit"], {"draft": victim, "text": "Through MCP", "dry_run": True,
                                                         "request": "Reword it."})
        quiet = drafts_file.read_bytes() == before and len(agent_changes.read(C)) == n_rec
        res_w = cm.call(cm.by_name["team_draft_edit"], {"draft": victim, "text": "Through MCP", "request": "Reword it."})
        res_r = cm.call(cm.by_name["team_draft_remove"], {"draft": victim, "request": "Take it back."})
        some, wording = drafts("curt")
        check("475: MCP's team_draft_edit and team_draft_remove: a dry run writes nothing and the real ones change and "
              "take back the draft, each a line of the record",
              not res_d.get("isError") and not res_e.get("isError") and quiet and not res_w.get("isError")
              and not res_r.get("isError") and victim not in [d["id"] for d in some]
              and [e["op"] for e in agent_changes.read(C)[n_rec:]] == ["team draft-edit", "team draft-remove"],
              json.dumps([res_d, res_e, res_w, res_r])[:700])

        # 7. an undo of an agent's draft is not held up by what a teammate sends meanwhile: Adam asks for a review,
        # which changes Curt's review file, and the run's undo still takes the draft away
        code, w2, err = run("curt", "team", "comment", "Juno", *on, "--text", "One more", "--note", ASKED, "--tool",
                            "Gemini")
        rid = agent_changes.read(C)[-1]["run"]
        page("adam", {"op": "ask", "case": "Juno", "to": ["Curt"], "line": "Look at Juno."})
        sync("curt")
        code_u, _u, err_u = run("curt", "agents", "undo-run", rid, "--note", "Undo it", "--tool", "Gemini")
        some, wording = drafts("curt")
        st = page("curt", {"op": "state", "case": "Juno"})
        check("475: a review asked for meanwhile does not hold up the undo of an agent's draft, which takes it away "
              "and leaves what came",
              code == 0 and code_u == 0 and "One more" not in [d["text"] for d in some] and len(st["asks"]) == 1,
              err + err_u + json.dumps([some, st["asks"]])[:500])

        # 8. Send review sends what is left, and a sent comment or suggestion cannot be taken back, from the page,
        # the command line or MCP, nor changed
        some, wording = drafts("curt")
        sent_ids = [d["id"] for d in some] + [d["id"] for d in wording]
        page("curt", {"op": "send", "case": "Juno", "line": "Here they are."})
        none, nonew = drafts("curt")
        refusals = []
        for did in sent_ids:
            for body in ({"op": "draft_remove", "draft": did}, {"op": "draft_edit", "draft": did, "text": "Changed after"}):
                try:
                    page("curt", dict(body, case="Juno"))
                    refusals.append("written")
                except WorkbookError as exc:
                    refusals.append(str(exc))
        code, _r, err_c = run("curt", "team", "draft-remove", sent_ids[0], "--note", "Take it back", "--tool", "Claude Code")
        res_s = cm.call(cm.by_name["team_draft_remove"], {"draft": sent_ids[0], "request": "Take it back."})
        sync("adam")
        adam = page("adam", {"op": "state", "case": "Juno"})
        theirs = [c["text"] for th in adam["threads"] for c in th["comments"]]
        check("475: a comment or suggestion that was sent cannot be removed or edited, from the page, the command "
              "line or MCP, and the owner's copy of it is as it was sent",
              not none and not nonew and len(refusals) == 2 * len(sent_ids) and all("was sent" in x for x in refusals)
              and code != 0 and "was sent" in err_c and res_s.get("isError") and "Second thought, changed" in theirs,
              json.dumps([refusals, err_c, theirs])[:700])

        # 9. the review file of before, which still holds the researcher's own drafts: an agent's first draft after the
        # upgrade moved them inside its run, and Undo this run took the drafts file away with all of them (the
        # review's finding 1). Now the move is made before any run's restore point, the drafts file written first
        review_file = C / ".idiograph-team" / "review.json"

        def old_shape():
            """Put Curt's review file as before this build kept it: every draft in review.json, no drafts file."""
            kept_d = json.loads(drafts_file.read_text(encoding="utf-8")) if drafts_file.is_file() else {}
            held = json.loads(review_file.read_text(encoding="utf-8"))
            held["drafts"] = kept_d.get("drafts", [])
            held["suggestions"] = [x for x in held["suggestions"] if x.get("status") != "draft"] + kept_d.get("suggestions", [])
            review_file.write_text(json.dumps(held), encoding="utf-8")
            drafts_file.unlink(missing_ok=True)

        own = page("curt", {"op": "comment", "case": "Juno", "text": "Curt's own earlier draft",
                            "on": {"kind": "statement", "key": key0, "words": first, "time": turn["time"]}})
        own_s = page("curt", {"op": "suggest", "case": "Juno", "text": "Home with the old file's dog in it",
                              "on": {"kind": "statement", "key": key1, "words": turn["statements"][1]}})
        old_shape()
        code, _w, err = run("curt", "team", "comment", "Juno", *on, "--text", "Agent draft", "--note", ASKED, "--tool", "Aider")
        run_id = agent_changes.read(C)[-1]["run"]
        mid, mids = drafts("curt")
        code_u, _u, err_u = run("curt", "agents", "undo-run", run_id, "--note", "Undo the draft")
        left, lefts = drafts("curt")
        check("475: a review file of before that holds the researcher's own drafts: an agent's first draft after it, "
              "then Undo this run, leaves his earlier comment and wording as they were and the drafts file in place",
              code == 0 and code_u == 0 and [d["text"] for d in mid] == ["Curt's own earlier draft", "Agent draft"]
              and [d["text"] for d in left] == ["Curt's own earlier draft"] and len(lefts) == 1 and drafts_file.is_file()
              and not json.loads(review_file.read_text(encoding="utf-8"))["drafts"],
              err + err_u + json.dumps([mid, left, lefts])[:600])
        # and a restore point taken with the drafts file already there never counts it as a file the run made
        old_shape()
        code, _w, err = run("curt", "team", "comment", "Juno", *on, "--text", "Agent draft two", "--note", ASKED, "--tool", "Cursor")
        entry = agent_changes.read(C)[-1]
        check("475: the move to the drafts file is no part of an agent's run: its record line names no file as made",
              code == 0 and not (entry.get("made") or []) and drafts_file.is_file(), err + json.dumps(entry)[:500])
        run("curt", "agents", "undo-run", entry["run"], "--note", "Undo it")

        # the page's first state moves it too, outside any run
        old_shape()
        page("curt", {"op": "state", "case": "Juno"})
        check("475: the page's first state moves the drafts of a review file of before to the drafts file, the drafts "
              "file written whole and the review file without them",
              drafts_file.is_file() and not json.loads(review_file.read_text(encoding="utf-8"))["drafts"]
              and [d["text"] for d in json.loads(drafts_file.read_text(encoding="utf-8"))["drafts"]] == ["Curt's own earlier draft"],
              str(drafts_file.is_file()))

        # 10. the drafts file is written before the review file: a write that fails between them loses no draft
        import review as review_mod
        real = review_mod._write
        st_now = review_mod.load(C)
        st_now["drafts"].append({"id": "x" * 16, "thread": "y" * 16, "participant": "Juno", "on": dict(
            kind="statement", key=key0, words=first, time="", label="", participant="Juno"), "text": "Written second",
            "at": "2026-12-14T10:00:00+00:00", "tool": ""})

        def failing(target, data):
            if Path(target).name == review_mod.STATE:
                raise OSError("disk full")
            return real(target, data)
        review_mod._write = failing
        try:
            try:
                review_mod._save(C, st_now)
            except OSError:
                pass
        finally:
            review_mod._write = real
        in_file = [d["text"] for d in json.loads(drafts_file.read_text(encoding="utf-8"))["drafts"]]
        reread = [d["text"] for d in review_mod.load(C)["drafts"]]
        check("475: a save whose review file fails to write has already kept the drafts: nothing is lost from both",
              "Written second" in in_file and reread.count("Written second") == 1, json.dumps([in_file, reread]))
        review_mod._save(C, review_mod.load(C))
        page("curt", {"op": "draft_remove", "case": "Juno", "draft": "x" * 16})

        # 11. a draft that was sent is not a draft again when the drafts file is put back to before it was sent
        sent_one = page("curt", {"op": "comment", "case": "Juno", "text": "Sent, then the file put back",
                                 "on": {"kind": "statement", "key": key1, "words": turn["statements"][1]}})
        held_file = drafts_file.read_bytes()
        page("curt", {"op": "send", "case": "Juno", "line": "Here."})
        drafts_file.write_bytes(held_file)
        back = [d["text"] for d in review_mod.load(C)["drafts"]]
        check("475: a drafts file put back to before Send review does not bring a sent comment back as a draft",
              "Sent, then the file put back" not in back and sent_one["id"], json.dumps(back))
        review_mod._save(C, review_mod.load(C))

        # 12. an edited wording takes the key of its target as found now, and the words seen; the agent mark follows
        # whoever wrote the words; a removed draft is put back whole
        sug = page("curt", {"op": "suggest", "case": "Juno", "text": "A wording of the second statement",
                            "on": {"kind": "statement", "key": key1, "words": turn["statements"][1]}})
        stored = json.loads(drafts_file.read_text(encoding="utf-8"))
        right = next(x for x in stored["suggestions"] if x["id"] == sug["id"])["on"]["key"]
        for x in stored["suggestions"]:
            if x["id"] == sug["id"]:
                x["on"]["key"] = right.rsplit(":", 1)[0] + ":99"
        drafts_file.write_text(json.dumps(stored), encoding="utf-8")
        page("curt", {"op": "draft_edit", "case": "Juno", "draft": sug["id"], "text": "A reworded second statement"})
        after_e = next(x for x in json.loads(drafts_file.read_text(encoding="utf-8"))["suggestions"] if x["id"] == sug["id"])
        check("475: editing a draft wording writes the key of the statement as found now, so the page draws it under the "
              "right one", after_e["on"]["key"] == right and after_e["seen"] == turn["statements"][1],
              json.dumps([right, after_e["on"], after_e["seen"]]))

        code, ag, err = run("curt", "team", "comment", "Juno", *on, "--text", "The agent's reading", "--note", ASKED,
                            "--tool", "Claude Code")
        page("curt", {"op": "draft_edit", "case": "Juno", "draft": ag["id"], "text": "His own words instead"})
        mine_now = next(x for x in json.loads(drafts_file.read_text(encoding="utf-8"))["drafts"] if x["id"] == ag["id"])
        own_d = page("curt", {"op": "comment", "case": "Juno", "text": "His own draft",
                              "on": {"kind": "statement", "key": key0, "words": first}})
        run("curt", "team", "draft-edit", own_d["id"], "--text", "The agent's rewording", "--note", "Reword it",
            "--tool", "Codex")
        theirs_now = next(x for x in json.loads(drafts_file.read_text(encoding="utf-8"))["drafts"] if x["id"] == own_d["id"])
        check("475: a draft's agent mark follows the words: his own words over an agent's draft are not marked, an agent's "
              "words over his draft are marked with its name",
              mine_now.get("tool") == "" and theirs_now.get("tool") == "Codex", json.dumps([mine_now, theirs_now]))

        code, ag2, err = run("curt", "team", "suggest", "Juno", *on, "--text", "An agent's wording of the first",
                             "--note", ASKED, "--tool", "Claude Code")
        before_file = drafts_file.read_bytes()
        gone = page("curt", {"op": "draft_remove", "case": "Juno", "draft": ag2["id"]})
        was = gone.get("was")
        agent_hist = [e["op"] for e in agent_changes.read(C)]
        back = page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": was})
        try:
            page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": was})
            twice = "written"
        except WorkbookError as exc:
            twice = str(exc)
        check("475: the foot's Undo after Remove puts the draft back exactly as it was, its id and its agent mark kept, "
              "the drafts file the same, and puts it back once",
              was and back.get("id") == ag2["id"] and drafts_file.read_bytes() == before_file
              and was.get("tool") == "Claude Code" and "No draft" in twice and agent_hist,
              json.dumps([was, back, twice])[:500])
        comment_ag = next(d for d in json.loads(drafts_file.read_text(encoding="utf-8"))["drafts"] if d["id"] == ag["id"])
        was_c = page("curt", {"op": "draft_remove", "case": "Juno", "draft": own_d["id"]}).get("was")
        page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "comment", "was": was_c})
        left = next(d for d in json.loads(drafts_file.read_text(encoding="utf-8"))["drafts"] if d["id"] == own_d["id"])
        check("475: a removed comment restored from the page keeps its id and its agent mark, and the restore needs no "
              "screen of the page's to be on", left == was_c and left["tool"] == "Codex" and comment_ag["id"] == ag["id"],
              json.dumps([left, was_c]))

        # 12b. Undo puts a removed draft back in the place it stood, so the drafts file is the same bytes (draftundo,
        # idg-0b0), and refuses, writing nothing, a draft whose target has gone, whose participant has gone, or whose id is
        # back already
        mid = page("curt", {"op": "suggest", "case": "Juno", "text": "A wording for the undo checks",
                            "on": {"kind": "statement", "key": key0, "words": first}})
        page("curt", {"op": "comment", "case": "Juno", "text": "A comment after it",
                      "on": {"kind": "statement", "key": key0, "words": first}})
        file_before = drafts_file.read_bytes()
        out = page("curt", {"op": "draft_remove", "case": "Juno", "draft": mid["id"]})
        was_m, at_m = out.get("was"), out.get("was_at")
        file_removed = drafts_file.read_bytes()
        refusals = []
        for label, tampered in (("target gone", dict(was_m, on=dict(was_m["on"], key="Initial:9999:0"))),
                                ("participant gone", dict(was_m, participant="Nobody"))):
            for dry_run in (True, False):
                try:
                    page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": tampered,
                                  "was_at": at_m, "dry_run": dry_run})
                    refusals.append(f"{label} written")
                except WorkbookError as exc:
                    refusals.append(str(exc))
        # each state a workbook can be in at Undo that will not read, on the demo copy itself (draftundo3, rounds 3 to 5):
        # the line the workbook's own guard or reader gives, as it is and with no code, so the page offers no Undo again,
        # where waiting will not mend it, and `unreadable_now` with the retry only for a state that mends by waiting
        import hashlib
        import threading
        import locks
        import workbook as wb_mod
        book = homes["curt"]["book"]
        whole_book = book.read_bytes()
        kept_copy = wb_mod.recovery_dir(book) / f"{book.stem}.previous-{hashlib.sha256(whole_book).hexdigest()}.bak"
        stand_in = book.with_name(f"{book.stem} 2.xlsx")
        placeholder = book.with_name(f".{book.name}.icloud")
        aside = base / "aside.xlsx"

        def restore_undo():
            got = []
            for dry_run in (True, False):
                try:
                    page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": was_m,
                                  "was_at": at_m, "dry_run": dry_run})
                    got.append("written")
                except WorkbookError as exc:
                    got.append([str(exc), exc.code])
            return got

        def put_back():
            for stray in (stand_in, placeholder, kept_copy):
                stray.unlink(missing_ok=True)
            book.write_bytes(whole_book)
            aside.unlink(missing_ok=True)

        states, wanted = {}, {}
        # a comment needs no workbook: removed now, its Undo goes back while Juno's workbook is a placeholder
        cm = page("curt", {"op": "comment", "case": "Juno", "text": "A comment for the placeholder check",
                           "on": {"kind": "statement", "key": key0, "words": first}})
        cm_was = page("curt", {"op": "draft_remove", "case": "Juno", "draft": cm["id"]})
        comment_back = None
        try:
            # torn, its second half gone, with no copy of its old bytes: Juno drops from the participants and the
            # reader's own line is said
            book.write_bytes(whole_book[: len(whole_book) // 2])
            states["torn"] = restore_undo()
            wanted["torn"] = lambda got: all(g[1] == "" and g[0].startswith(f"{book.name} could not be read") for g in got)
            # torn with the copy a save keeps beside it: train 426's recovery line
            kept_copy.parent.mkdir(parents=True, exist_ok=True)
            kept_copy.write_bytes(whole_book)
            recovery = wb_mod.torn_line(book)
            states["torn, its copy kept"] = restore_undo()
            wanted["torn, its copy kept"] = lambda got: bool(recovery) and "previous copy" in recovery and got == [[recovery, ""]] * 2
            # the same while another writer holds the case's lock: its save may be under way, so busy and the retry
            locks_wait, holding, letgo = locks.WAIT, threading.Event(), threading.Event()

            def hold():
                with locks.held(wb_mod.case_lock(book)):
                    holding.set()
                    letgo.wait(30)
            writer = threading.Thread(target=hold, daemon=True)
            locks.WAIT = 0.3
            writer.start()
            holding.wait(10)
            try:
                states["torn under another writer's lock"] = restore_undo()
            finally:
                letgo.set()
                writer.join(10)
                locks.WAIT = locks_wait
            wanted["torn under another writer's lock"] = lambda got: got == [[UNREAD, "unreadable_now"]] * 2
            put_back()
            # wbguard: the workbook gone from its folder and iCloud's copy `<stem> 2.xlsx` standing in its place
            book.rename(stand_in)
            moved = wb_mod.displaced(stand_in)
            line = wb_mod.displaced_said(moved) if moved else ""
            states["a copy in its place"] = restore_undo()
            wanted["a copy in its place"] = lambda got: "Rename" in line and got == [[line, ""]] * 2
            stand_in.rename(book)
            # an iCloud placeholder, the workbook not yet on this Mac
            book.rename(aside)
            placeholder.write_bytes(b"")
            states["an iCloud placeholder"] = restore_undo()
            wanted["an iCloud placeholder"] = lambda got: got == [[UNREAD, "unreadable_now"]] * 2
            page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "comment", "was": cm_was["was"],
                          "was_at": cm_was["was_at"]})
            comment_back = any(x["id"] == cm["id"] for x in review.load(C)["drafts"])
            placeholder.unlink()
            aside.rename(book)
        finally:
            if aside.exists() and not book.exists():
                aside.rename(book)
            put_back()
        busy = {k: wanted[k](v) for k, v in states.items()}
        busy["a comment back under a placeholder"] = comment_back is True
        if comment_back:
            page("curt", {"op": "draft_remove", "case": "Juno", "draft": cm["id"]})
        busy_same = drafts_file.read_bytes() == file_removed
        file_gone = drafts_file.read_bytes()
        # a PET's suggestion the same, its themes file torn
        at("curt")
        pets = themes.load(book) or {}
        pboard = next(b for b in themes.boards_of(pets) if b.get("id") == themes.chosen_of(pets))
        pet = pboard["groups"][0]
        pet_s = page("curt", {"op": "suggest", "case": "Juno", "text": "A PET title for the undo check",
                              "on": {"kind": "pet", "key": pet["id"], "words": pet["label"], "board": pboard["id"]}})
        pet_out = page("curt", {"op": "draft_remove", "case": "Juno", "draft": pet_s["id"]})
        pet_file = book.parent / "Working" / f"{book.stem}.themes.json"
        whole_pets = pet_file.read_bytes()
        pet_file.write_bytes(whole_pets[: len(whole_pets) // 2])
        try:
            try:
                page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": pet_out["was"],
                              "was_at": pet_out["was_at"]})
                pet_busy = "written"
            except WorkbookError as exc:
                pet_busy = [str(exc), exc.code]
        finally:
            pet_file.write_bytes(whole_pets)
        pet_same = drafts_file.read_bytes() == file_gone
        page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": pet_out["was"],
                      "was_at": pet_out["was_at"]})
        pet_back = any(x["id"] == pet_s["id"] for x in review.load(C)["suggestions"])
        page("curt", {"op": "draft_remove", "case": "Juno", "draft": pet_s["id"]})
        page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": was_m, "was_at": at_m})
        same_bytes = drafts_file.read_bytes() == file_before
        # a read the system refused is said plainly, with no errno and no path (idg-1q83): a permission refusal on
        # Juno's workbook, then on the GETs file, which a fault that mends by waiting (EDEADLK) tells apart from
        import errno
        import board_history
        import gets as gets_mod
        page("curt", {"op": "draft_remove", "case": "Juno", "draft": mid["id"]})
        real_read_bytes = Path.read_bytes

        def refused_read(self):
            if Path(self).resolve() == book.resolve():  # the route reads it by its resolved path, as /var is /private/var here
                raise PermissionError(errno.EACCES, "Permission denied", str(self))
            return real_read_bytes(self)
        try:
            Path.read_bytes = refused_read
            denied_book = restore_undo()
        finally:
            Path.read_bytes = real_read_bytes
        plain = f"{book.name} could not be read."
        denied_book_ok = denied_book == [[plain, ""]] * 2
        gdata = gets_mod.load(C) or {}
        gboards = [b for b in themes.boards_of(gdata) if not b.get(themes.OWN)]
        gboard = next((b for b in gboards if b.get("id") == themes.chosen_of(gdata)), gboards[0] if gboards else {})
        group = next(iter(gboard.get("groups") or []), None)
        if group:
            get_s = page("curt", {"op": "suggest", "text": "A GET title for the undo check",
                                  "on": {"kind": "get", "key": group["id"], "words": group["label"], "board": gboard["id"]}})
            get_out = page("curt", {"op": "draft_remove", "case": "", "draft": get_s["id"]})
            get_file = gets_mod.gets_path(C)
            before_gets = drafts_file.read_bytes()
            real_read = board_history.read_board

            def fails(code):
                def read(path, *args, **more):
                    if Path(path).name == get_file.name:
                        raise OSError(code, os.strerror(code), str(path))
                    return real_read(path, *args, **more)
                return read
            got = {}
            for label, code in (("lasting", errno.EACCES), ("passing", errno.EDEADLK)):
                board_history.read_board = fails(code)
                got[label] = []
                try:
                    for dry_run in (True, False):
                        try:
                            page("curt", {"op": "draft_restore", "case": "", "draft_kind": "suggestion", "was": get_out["was"],
                                          "was_at": get_out["was_at"], "dry_run": dry_run})
                            got[label].append("written")
                        except WorkbookError as exc:
                            got[label].append([str(exc), exc.code])
                finally:
                    board_history.read_board = real_read
            gets_ok = (got["lasting"] == [[f"{get_file.name} could not be read, so nothing was written.", ""]] * 2
                       and [g[1] for g in got["passing"]] == ["unreadable_now"] * 2 and drafts_file.read_bytes() == before_gets)
            page("curt", {"op": "draft_restore", "case": "", "draft_kind": "suggestion", "was": get_out["was"],
                          "was_at": get_out["was_at"]})
            gets_ok = gets_ok and any(x["id"] == get_s["id"] for x in review.load(C)["suggestions"])
            # a GETs file iCloud has evicted (its data not on this Mac) is the retry as a workbook is (idg-gbwu): the read
            # refused for a code that does not mend, and without a filename as a fault from read itself can be, but the
            # file dataless, so waiting will fetch it, nothing written
            get_out2 = page("curt", {"op": "draft_remove", "case": "", "draft": get_s["id"]})
            before_gets2 = drafts_file.read_bytes()
            real_dataless = board_history.dataless
            evicted = {}
            for label, held_file, was in (("get", get_file, get_out2), ("pet", pet_file, pet_out)):
                if label == "pet":
                    page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": pet_out["was"],
                                  "was_at": pet_out["was_at"]})
                    was = page("curt", {"op": "draft_remove", "case": "Juno", "draft": pet_s["id"]})
                    before_gets2 = drafts_file.read_bytes()
                real_read2 = board_history.read_board

                def evicted_read(path, *args, _file=held_file.resolve(), **more):
                    if Path(path).resolve() == _file:
                        raise OSError(errno.EACCES, os.strerror(errno.EACCES))
                    return real_read2(path, *args, **more)
                evicted[label] = []
                try:
                    board_history.read_board = evicted_read
                    board_history.dataless = lambda path, _file=held_file.resolve(): Path(path).resolve() == _file or real_dataless(path)
                    for dry_run in (True, False):
                        try:
                            page("curt", {"op": "draft_restore", "case": "" if label == "get" else "Juno", "draft_kind": "suggestion",
                                          "was": was["was"], "was_at": was["was_at"], "dry_run": dry_run})
                            evicted[label].append("written")
                        except WorkbookError as exc:
                            evicted[label].append(exc.code)
                finally:
                    board_history.read_board, board_history.dataless = real_read2, real_dataless
                evicted[label].append(drafts_file.read_bytes() == before_gets2)
            # a torn PETs file beside another file that is evicted stays lasting: the read never reached the evicted one, so
            # waiting would mend nothing, and the torn file's own line comes with no retry (review of idg-gbwu)
            page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": pet_out["was"],
                          "was_at": pet_out["was_at"]})
            torn_was = page("curt", {"op": "draft_remove", "case": "Juno", "draft": pet_s["id"]})
            whole_themes = pet_file.read_bytes()
            before_torn = drafts_file.read_bytes()
            own_file = themes.own_file(book)
            evicted_files = {pet_file.resolve(), own_file.resolve()}
            torn_beside = []
            try:
                pet_file.write_bytes(whole_themes[: len(whole_themes) // 2])
                board_history.dataless = lambda path: Path(path).resolve() in evicted_files
                for dry_run in (True, False):
                    try:
                        page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": torn_was["was"],
                                      "was_at": torn_was["was_at"], "dry_run": dry_run})
                        torn_beside.append("written")
                    except WorkbookError as exc:
                        torn_beside.append([exc.code, pet_file.name in str(exc)])
            finally:
                board_history.dataless = real_dataless
                pet_file.write_bytes(whole_themes)
            evicted["torn beside evicted"] = torn_beside + [drafts_file.read_bytes() == before_torn]
            gets_dataless_ok = evicted == {"get": ["unreadable_now"] * 2 + [True], "pet": ["unreadable_now"] * 2 + [True],
                                           "torn beside evicted": [["", True]] * 2 + [True]}
            page("curt", {"op": "draft_restore", "case": "", "draft_kind": "suggestion", "was": get_out2["was"],
                          "was_at": get_out2["was_at"]})
        else:
            gets_ok = "no GET to suggest on"
            gets_dataless_ok = "no GET to suggest on"
        page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was": was_m, "was_at": at_m})
        check("475: an Undo of a PET's or a GET's suggestion whose themes or GETs file is an iCloud placeholder (dataless, "
              "its read refused) is unreadable_now and the retry, as a workbook's is, the dry run too and nothing written, "
              "while a torn themes file with its files looking evicted gets its own line and no retry",
              gets_dataless_ok is True, json.dumps(evicted if group else None))
        check("475: a workbook whose read the system refused is said plainly at Undo, with no errno and no path, and no "
              "Undo again; a GETs file refused the same way, but one whose read fails for the moment (EDEADLK) is "
              "unreadable_now and the retry, nothing written either way, the draft back once it reads",
              denied_book_ok and "Errno" not in json.dumps(denied_book) and gets_ok is True,
              json.dumps([denied_book, gets_ok, got if group else None])[:600])
        # a draft that is back already is said so before a target that has gone is, the dry run too
        early = []
        for dry_run in (True, False):
            try:
                page("curt", {"op": "draft_restore", "case": "Juno", "draft_kind": "suggestion", "was_at": at_m,
                              "was": dict(was_m, on=dict(was_m["on"], key="Initial:9999:0")), "dry_run": dry_run})
                early.append("written")
            except WorkbookError as exc:
                early.append(str(exc))
        check("475: a workbook that will not read at Undo, in each of its five states, is refused with the guard's or "
              "reader's own line and no code where waiting will not mend it (torn, torn with its copy, iCloud's copy in "
              "its place) and with unreadable_now where it will (another writer's lock, an iCloud placeholder), nothing "
              "written and the removal's answer still good, a comment going back meanwhile; a draft back already is refused as back already before its "
              "target is looked at, the dry run too",
              len(busy) == 6 and all(busy.values()) and busy_same and same_bytes
              and early == ["No draft of that id in this project."] * 2, json.dumps([busy, states, busy_same, early]))
        check("475: a PET's suggestion whose themes file will not parse at Undo is refused in the themes file's own line "
              "with no code, nothing written, and goes back once it reads",
              pet_busy[1:] == [""] and pet_file.name in pet_busy[0] and "could not be read" in pet_busy[0] and pet_same and pet_back, json.dumps([pet_busy, pet_same, pet_back]))
        check("475: Undo after Remove puts the draft back in the place it stood, the drafts file the same bytes",
              isinstance(at_m, int) and file_gone != file_before and same_bytes, json.dumps([at_m, same_bytes])[:300])
        check("475: Undo refuses, writing nothing and a dry run too, a suggestion whose statement has gone and one whose "
              "participant has gone, each in one plain line",
              len(refusals) == 4 and refusals[0].startswith("That is not on") and refusals[1] == refusals[0]
              and refusals[2] == "No draft of that id in this project." and refusals[3] == refusals[2]
              and file_gone == file_removed,
              json.dumps(refusals)[:400])

        # 13. the page: the box under a passage and the box in the tray's list never share an id, Save reads the box of
        # its own note, Undo after Remove restores by the screen the draft was removed on, and Escape closes what lies
        # over the Drafts list before the list (the review's findings 2 and 7)
        import subprocess
        node = shutil.which("node")
        if node is None:
            skip("475: the page's draft boxes", "no node on this computer")
        else:
            helper = Path(__file__).with_suffix(".mjs")
            res = subprocess.run([node, str(helper), str(support.source("apps/idiograph/static/review.js"))], capture_output=True,
                                 text=True, encoding="utf-8", timeout=60)
            try:
                got = json.loads(res.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                got = {"error": res.stdout[-300:] + res.stderr[-300:]}
            check("475: the page draws a draft being edited with an id for each place, Save reads the words typed in "
                  "its own note, Undo after Remove restores the exact draft by its first screen, and Escape closes the "
                  "card or dialog over the Drafts list before the list",
                  all(got.get(k) is True for k in ("ids", "save", "undo", "escape")), json.dumps(got)[:500])
    except WorkbookError as exc:
        check("475: the page's calls run", False, str(exc))
    finally:
        (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, team.DEVICE_PATH,
         transport.OVERRIDE, _env, agent_changes.ALL_OPS) = kept
        if env is not None:
            os.environ[transport.ENV] = env
