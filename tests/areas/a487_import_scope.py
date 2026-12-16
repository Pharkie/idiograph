"""Area 487. An agent's import with two projects open goes through the run's scope (importscope, 16 December 2026, idg-31q):
`import` of a new timepoint's transcript into an existing participant, and `qdpx` joining an existing participant, each run
with no --root and no --project among two projects open to agents, are a line in the record of agents' changes of the project
the file belongs to, undone by `agents undo-run` with the workbook back byte for byte, and a dry run of each writes nothing
and leaves no lock behind (a baseline only: an unscoped dry run writes nothing either, so the record and undo checks are
the ones that fail when the scope is lost). So are a new participant made by a qdpx, undone with its folder and all, an import
with one project open beside one closed to agents, and `project boards-in` of a returned copy. On two copies of the demo's
dogs, both open to agents, through the command line and MCP. The area sets up the server's settings file, its run of one
folder and its recent list itself and puts them back, so it passes after any other area (importscope2)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

from . import support
from .a244_qdpx import atlas
from .a465_archive import make_project
from .support import check

T2_TEXT = "Ada: [00:00:03] Is it helping?\nRowan: [00:00:07] I sleep after a day of digging.\n"
TIMEPOINTS = [{"label": "T1", "description": "Before"}, {"label": "T2", "description": "Later"}]


def snapshot(*folders: Path) -> dict:
    """Every file under the folders by its contents, so a run that changes nothing is seen to."""
    out = {}
    for base in folders:
        for p in sorted(Path(base).rglob("*")):
            if p.is_file():
                out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def tree(base: Path) -> dict:
    """Every file and folder under the project by its contents, the record's and the restore points' own files left out."""
    skip = ("idiograph-agent-changes", ".idiograph-restore", ".idiograph.lock", "idiograph-agent")
    out = {}
    for p in sorted(Path(base).rglob("*")):
        rel = p.relative_to(base).as_posix()
        if not any(x in rel for x in skip):
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
    return out


def locks(*folders: Path) -> list:
    return sorted(str(p) for base in folders for p in Path(base).rglob("*.lock"))


def test_import_scope(scratch: Path):
    print("\n487. An import with two projects open to agents: recorded, undone by undo-run, and its dry run writing "
          "nothing and leaving no lock, as with one project open (importscope, idg-31q)")
    import agent_changes
    import agent_log
    import cli
    import make_demo
    import mcp_server
    import server as server_mod

    # Rowan, the demo's first written case, in a numbered folder in both projects, the label a qdpx's pseudonym
    # joins; built from the demo's own order, never written out, so area 74's names check never reads it as a name
    who = make_demo.WRITTEN[0]
    folder = f"P{make_demo.CASES.index(who) + 1} - {who}"

    base = scratch / "import-scope-487"
    shutil.rmtree(base, ignore_errors=True)
    one, _ = make_project(base / "one", server_mod)
    two, _ = make_project(base / "two", server_mod)
    for root, name in ((one, "Dogs, first"), (two, "Dogs, second")):
        held = json.loads((root / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
        held["name"], held["timepoints"] = name, TIMEPOINTS
        (root / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
        (root / who).rename(root / folder)
    cfg = base / "two-projects.json"
    cfg.write_text(json.dumps({"projects": [{"root": str(one)}, {"root": str(two)}], "interviewer": "Ada", "corpus": "",
                               "gravity_reference": "", "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    store = base / "agent-log.json"
    book = one / folder / f"{who}{make_demo.EN_ES}"
    source = one / folder / "Source"
    source.mkdir(parents=True, exist_ok=True)
    (source / "later.txt").write_text(T2_TEXT, encoding="utf-8")
    (one / "Imports").mkdir()
    (one / "Imports" / "atlas.qdpx").write_bytes(atlas())

    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE))
    # every command here reads the projects of the settings file it names: no run of one folder another area set
    # stands in for them (with ROOT_OVERRIDE set, the settings' projects are that one folder alone)
    held_server = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY)
    server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = None, {"recent": []}
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(store)

    def run(*args):
        code, out, err = cli.run(["--config", str(cfg), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    def record() -> list:
        return agent_changes.read(one)

    try:
        before = snapshot(one, two)
        # ── import into an existing participant, at a new timepoint
        held_locks = locks(one, two)
        args = ("import", str(source / "later.txt"), "--timepoint", "T2", "--speakers", "Ada=Interviewer,Rowan=Participant")
        code, out, err = run(*args, "--dry-run")
        check("487: a dry run of an import into an existing participant with two projects open writes nothing and leaves "
              "no lock, the record kept as it was",
              code == 0 and out.get("dry_run") is True and snapshot(one, two) == before and locks(one, two) == held_locks
              and record() == [], err + json.dumps(out)[:300])
        qargs = ("qdpx", str(one / "Imports" / "atlas.qdpx"), "--sources", "1=Rowan::T2")
        code, out, err = run(*qargs, "--dry-run")
        check("487: a dry run of a qdpx joining an existing participant with two projects open writes nothing and leaves "
              "no lock",
              code == 0 and out.get("dry_run") is True and snapshot(one, two) == before and locks(one, two) == held_locks,
              err + json.dumps(out)[:300] + str([k for k in set(snapshot(one, two)) ^ set(before)][:5]) + str(locks(one, two)))
        wb_before = book.read_bytes()
        code, out, err = run(*args, "--note", "his T2 for Rowan")
        lines = record()
        run_id = lines[-1].get("run") if lines else None
        check("487: the import runs, adds the sheet to Rowan's workbook, and is a line in the record of agents' changes of "
              "the project the file is in, with a run and a restore point",
              code == 0 and book.read_bytes() != wb_before and len(lines) == 1 and lines[0].get("op") == "import"
              and run_id and agent_changes.load_run(one, run_id) and agent_changes.read(two) == [],
              err + json.dumps(lines)[:500])
        code, out, err = run("--project", "Dogs, first", "agents", "undo-run", run_id or "none")
        check("487: agents undo-run takes the import back, Rowan's workbook as it was byte for byte",
              code == 0 and book.read_bytes() == wb_before and agent_changes.load_run(one, run_id).get("undone"),
              err + json.dumps(out)[:400])
        check("487: the other project was never touched", snapshot(two) == {k: v for k, v in before.items() if k.startswith(str(two))},
              "")

        # ── qdpx joining an existing participant
        code, out, err = run(*qargs, "--note", "his ATLAS.ti walk joins Rowan")
        lines = record()
        run_id = lines[-1].get("run") if lines else None
        check("487: the qdpx runs and is a line in the record, with a run and a restore point",
              code == 0 and lines[-1].get("op") == "qdpx" and run_id and book.read_bytes() != wb_before
              and agent_changes.read(two) == [],
              err + json.dumps(lines[-1:])[:500])
        code, out, err = run("--project", "Dogs, first", "agents", "undo-run", run_id or "none")
        check("487: agents undo-run takes the qdpx back, Rowan's workbook as it was byte for byte",
              code == 0 and book.read_bytes() == wb_before, err + json.dumps(out)[:400])

        # ── MCP reaches the same code, with no project named
        wb_before = book.read_bytes()
        held_locks, before = locks(one, two), snapshot(one, two)
        count = len(record())
        srv = mcp_server.Server(None, config=str(cfg))

        def tool(**arguments):
            got = srv.receive(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "import", "arguments": {"file": str(source / "later.txt"), "timepoint": "T2",
                                                "speakers": {"Ada": "Interviewer", "Rowan": "Participant"}, **arguments}}}))
            return got["result"]

        got = tool(request="T2 by MCP", dry_run=True)
        check("487: MCP's import with two projects open is the same call, its dry run writing nothing and leaving no lock",
              got.get("isError") is not True and snapshot(one, two) == before and locks(one, two) == held_locks
              and len(record()) == count, json.dumps(got)[-300:])
        got = tool(request="T2 by MCP")
        lines = record()
        check("487: and its apply is a line in the record with a run, in the project the file is in",
              got.get("isError") is not True and len(lines) == count + 1 and lines[-1].get("op") == "import"
              and book.read_bytes() != wb_before and agent_changes.read(two) == [], json.dumps(got)[-300:])
        code, out, err = run("--project", "Dogs, first", "agents", "undo-run", lines[-1].get("run") or "none")
        check("487: and its undo-run puts Rowan's workbook back byte for byte",
              code == 0 and book.read_bytes() == wb_before, err + json.dumps(out)[:300])

        # ── a new participant made by a qdpx, undone with its folder and all
        before_tree = tree(one)
        code, out, err = run("qdpx", str(one / "Imports" / "atlas.qdpx"), "--sources", "1=Wren", "--note", "a new Wren")
        lines = record()
        made = sorted(set(tree(one)) - set(before_tree))
        run_id = lines[-1].get("run") if lines else None
        check("487: a qdpx that makes a new participant with two projects open is a line in the record, with a run",
              code == 0 and run_id and lines[-1].get("op") == "qdpx" and any("Wren" in m for m in made)
              and agent_changes.read(two) == [], err + json.dumps(lines[-1:])[:300])
        code, out, err = run("--project", "Dogs, first", "agents", "undo-run", run_id or "none")
        after = tree(one)
        check("487: agents undo-run takes the new participant away, folder and all, the project as it was",
              code == 0 and after == before_tree, err + str(sorted(set(after) ^ set(before_tree)))[:400])

        # ── one project open beside one closed to agents
        held_two = (two / server_mod.PROJECT_FILE).read_text(encoding="utf-8")
        shut = json.loads(held_two)
        shut["agents"] = {"allowed": False}
        (two / server_mod.PROJECT_FILE).write_text(json.dumps(shut), encoding="utf-8")
        try:
            wb_before = book.read_bytes()
            count = len(record())
            code, out, err = run(*args, "--note", "T2 with the other project closed")
            lines = record()
            check("487: an import with one project open and the other closed to agents is a line in the record, with a run",
                  code == 0 and len(lines) == count + 1 and lines[-1].get("op") == "import" and lines[-1].get("run")
                  and book.read_bytes() != wb_before, err + json.dumps(lines[-1:])[:300])
            code, out, err = run("agents", "undo-run", lines[-1].get("run") or "none")
            check("487: and its undo-run puts Rowan's workbook back byte for byte",
                  code == 0 and book.read_bytes() == wb_before, err + json.dumps(out)[:300])
        finally:
            (two / server_mod.PROJECT_FILE).write_text(held_two, encoding="utf-8")

        # ── a shared copy coming back, found by its file among the two projects
        agent_changes.ALL_OPS = True
        sent_dir, into = base / "out", base / "into"
        sent_dir.mkdir()
        into.mkdir()
        lone = base / "lone.json"
        lone.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                                    "corpus_exclude": []}), encoding="utf-8")
        plan = base / "plan.json"
        plan.write_text(json.dumps({"pets": [{"title": "A walk", "members": ["ES1", "ES2"]}]}), encoding="utf-8")

        def alone(*more):
            code, out, err = cli.run(["--config", str(lone), "--json", *more])
            return code, (support.plain(json.loads(out)) if out.strip() else {}), err

        code, _, err = alone("--root", str(one), "project", "send", "--to", str(sent_dir), "--participant", "Rowan", "--blind")
        sent = next(iter(sent_dir.glob("*.idiograph")), None)
        code2, _, err2 = alone("project", "open-copy", str(sent), "--into", str(into), "--from-name", "Curt") if sent else (1, 0, "")
        copy = next((d for d in into.iterdir() if d.is_dir()), None)
        code3, _, err3 = alone("--root", str(copy), "board", "new", "Rowan", "--from", str(plan), "--note", "Curt's") if copy else (1, 0, "")
        back = base / "Back.idiograph"
        code4, _, err4 = alone("--root", str(copy), "project", "send", "--to", str(back)) if copy else (1, 0, "")
        agent_changes.ALL_OPS = None
        check("487: a copy sent, opened, given a board and sent back, as the suite makes a returned copy",
              code == code2 == code3 == code4 == 0 and back.is_file(), err + err2 + err3 + err4)
        before_tree, before_two = tree(one), tree(two)
        count = len(record())
        for lock in locks(one):
            Path(lock).unlink()
        code, out, err = run("project", "boards-in", str(back), "--from-name", "Curt", "--dry-run")
        check("487: boards-in of a returned copy with two projects open: its dry run writes nothing, leaves no lock and no record",
              code == 0 and tree(one) == before_tree and locks(one) == [] and len(record()) == count, err + json.dumps(out)[:300])
        code, out, err = run("project", "boards-in", str(back), "--from-name", "Curt", "--note", "Curt's boards in")
        lines = record()
        run_id = lines[-1].get("run") if len(lines) > count else None
        check("487: and its apply is a line in the record of the project it came from, with a run, the other project untouched",
              code == 0 and run_id and tree(one) != before_tree and tree(two) == before_two and agent_changes.read(two) == [],
              err + json.dumps(lines[-1:])[:300])
        code, out, err = run("--project", "Dogs, first", "agents", "undo-run", run_id or "none")
        check("487: and its undo-run puts the project back as it was", code == 0 and tree(one) == before_tree,
              err + str([k for k in set(before_tree) | set(tree(one)) if before_tree.get(k) != tree(one).get(k)])[:400])
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = held_server
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        agent_log.flush()
