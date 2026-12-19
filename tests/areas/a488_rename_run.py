"""Area 488. A participant folder rename in an agent's run no longer blocks the undo of the run's earlier changes
(renamerun, 16 December 2026, idg-3w0): the rename closes its run, so the next write starts a run of its own; the run records
where each file it moved stood and now stands, so `agents undo-change` of a change made before the rename puts it back in the
folder as it is now named, `agents undo-run` puts every change back, the rename's too, the folder under its old name, byte for
byte, and a file changed since by someone else, or one the rename also rewrote, is still refused, by its new path. On demo
copies whose participant folder holds what a real one does (an `_Archive` with an earlier workbook copy, a document beside
the workbook, a picture named in the project file), one MCP session through the rename, the command line and MCP undoing."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

from . import support
from .a465_archive import make_project
from .support import check

REQUEST = "Tidy Rowan before supervision"


def test_rename_run(scratch: Path):
    print("\n488. A participant's folder renamed in an agent's run: the run closed, its earlier changes still undone alone "
          "at the paths the rename gave their files, the whole run undone with the folder moved back whole, a later change "
          "still refused (renamerun, idg-3w0)")
    import agent_changes
    import agent_log
    import idiograph_routes
    import server as server_mod
    import mcp_server

    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE), server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE)
    agent_changes.ALL_OPS = None
    try:
        # ── A. one MCP session: a turn, a board, the rename with its folder, then another write
        one = scenario(scratch, "whole", "turn", server_mod, agent_changes, agent_log, mcp_server)
        root, lines, runs = one["root"], one["lines"], one["runs"]
        first = runs()[lines()[0]["run"]]
        check("488: the three writes before the rename are one run, and the write after it a run of its own",
              len({lines()[i]["run"] for i in range(3)}) == 1 and lines()[3]["run"] != lines()[2]["run"]
              and lines()[2]["op"] == "participant rename", json.dumps([e["run"] for e in lines()]))
        check("488: the rename closed its run and the run records where each file it moved stood and now stands, the "
              "folder's own move, and the picture's",
              first.get("closed") is True and first.get("renamed") == {"Rowan": "Fern"}
              and first.get("moved", {}).get("Rowan/Rowan - EN & ES.xlsx") == "Fern/Fern - EN & ES.xlsx"
              and first["moved"].get("Rowan/Working/Rowan - EN & ES.progress.json") == "Fern/Working/Fern - EN & ES.progress.json"
              and first["moved"].get("Rowan/Rowan consent.docx") == "Fern/Rowan consent.docx"
              and first["moved"].get("pictures/Rowan.png") == "pictures/Fern.png"
              and all(not k.startswith("Fern/") for k in first["moved"]), json.dumps(first.get("moved"))[:600])
        check("488: the files the rename moved are no copies the run made: none of its folder's _Archive is kept in `archived`",
              not any(k.startswith("Fern/") for k in first.get("archived") or {}), json.dumps(first.get("archived"))[:300])
        rid = first["id"]
        later = runs()[lines()[3]["run"]]
        check("488: the later write is no part of the closed run, so its change is not caught by the rename",
              later["id"] != rid and not later.get("closed") and lines()[3]["id"] not in (first.get("steps") or {}), "")
        check("488: a path under the renamed folder that the rename never saw is read at the new folder (a file an earlier "
              "change took away)", agent_changes.mapped(first, "Rowan/Gone away.json") == "Fern/Gone away.json"
              and agent_changes.mapped(first, "Juno/x.json") == "Juno/x.json", "")
        before = one["digest"]()
        dry = one["mcp"]("agent_undo_run", run=rid, dry_run=True, request=REQUEST)
        check("488: the dry run of the undo of the run names what it would put back and writes nothing",
              dry["isError"] is False and support.plain(dry["structuredContent"]).get("dry_run") is True
              and support.plain(dry["structuredContent"]).get("put_back", 0) > 0 and one["digest"]() == before,
              support.unfenced(dry["content"][0]["text"])[:400])
        from .a380_agent_changes import issued_numbers
        expected = issued_numbers(root / "Fern" / "Fern - EN & ES.xlsx")
        got = one["mcp"]("agent_undo_run", run=rid, request=REQUEST)
        after = one["digest"]()
        start = one["start"]
        mine = {k: v for k, v in start.items() if not k.startswith("Juno/")}
        now = {k: v for k, v in after.items() if not k.startswith("Juno/")}
        extra = sorted(k for k in now if k not in mine)
        check("488: the run undone whole over MCP puts every file back byte for byte under the old name, the participant's own "
              "_Archive and the document beside the workbook with them, the picture under its old name, the project file naming "
              "it, and no Fern left",
              got["isError"] is False and all(now.get(k) == v for k, v in mine.items())
              and (root / "Rowan").is_dir() and not (root / "Fern").exists()
              and not (root / "pictures" / "Fern.png").exists() and (root / "pictures" / "Rowan.png").is_file(),
              support.unfenced(got["content"][0]["text"])[:300]
              + json.dumps(sorted(k for k in mine if now.get(k) != mine[k]))[:400])
        reserved = "Rowan/Working/.idiograph-es-reserved.json"
        check("488: the only additions are the archived copies and exact ES reservation under the original name",
              expected.get("1", 0) > 0 and reserved in extra
              and json.loads((root / reserved).read_text(encoding="utf-8")) == expected and
              all("/_Archive/" in k or k.startswith("_Archive/") for k in extra if k != reserved), json.dumps(extra)[:400])
        # the undo undone in its turn is the same kind of move: the folder renamed again whole, the participant never split
        undo_id = support.plain(got["structuredContent"]).get("undo_run")
        again = one["mcp"]("agent_undo_run", run=undo_id, request=REQUEST)
        back = one["digest"]()
        check("488: the undo undone in its turn puts the rename back whole, Fern with its _Archive and document and picture, no "
              "Rowan left", again["isError"] is False and (root / "Fern").is_dir() and not (root / "Rowan").exists()
              and all(back.get(k) == v for k, v in before.items() if not k.startswith("Juno/"))
              and (root / "pictures" / "Fern.png").is_file() and not (root / "pictures" / "Rowan.png").exists(),
              support.unfenced(again["content"][0]["text"])[:300]
              + json.dumps(sorted(k for k in before if back.get(k) != before[k]))[:400])

        # ── B. a file put in the new folder since: the undo refused in one line, nothing written, the folder not split
        two = scenario(scratch, "extra", "turn", server_mod, agent_changes, agent_log, mcp_server)
        root, lines = two["root"], two["lines"]
        (root / "Fern" / "Fern notes.docx").write_bytes(b"A NOTE PUT THERE AFTER THE RENAME")
        before = two["digest"]()
        got = two["mcp"]("agent_undo_run", run=lines()[0]["run"], request=REQUEST)
        text = support.unfenced(got["content"][0]["text"])
        check("488: a file put in the renamed folder since refuses the undo of the run in one line naming it, nothing written, "
              "Fern and its files where they were", got["isError"] is True and "Fern notes.docx" in text
              and "Nothing was written" in text and two["digest"]() == before and not (root / "Rowan").exists(), text[:300])
        (root / "Fern" / "Fern notes.docx").unlink()
        (root / "Rowan").mkdir()
        (root / "Rowan" / "Other.docx").write_bytes(b"A FOLDER OF THE OLD NAME")
        before = two["digest"]()
        got = two["mcp"]("agent_undo_run", run=lines()[0]["run"], request=REQUEST)
        text = support.unfenced(got["content"][0]["text"])
        check("488: the old name taken refuses the undo in one line, nothing written", got["isError"] is True
              and "taken" in text and "Nothing was written" in text and two["digest"]() == before, text[:300])

        # ── C. one change made before the rename, undone alone, through the command line
        three = scenario(scratch, "alone", "reopen", server_mod, agent_changes, agent_log, mcp_server)
        root, lines = three["root"], three["lines"]
        c1, c2 = lines()[0]["id"], lines()[1]["id"]
        before = three["digest"]()
        dry = three["cli"]("agents", "undo-change", c1, "--dry-run", "--note", REQUEST)
        check("488: the dry run of undo-change of a change made before the rename writes nothing",
              dry[0] == 0 and dry[1].get("put_back") == 1 and three["digest"]() == before, dry[2] + json.dumps(dry[1]))
        refused = three["cli"]("agents", "undo-change", c2, "--note", REQUEST)
        check("488: a change made before the rename whose file the rename rewrote (the board's own words) is refused as "
              "changed since, by its new path, nothing written",
              refused[0] != 0 and "Fern" in refused[2] and "Rowan" not in refused[2] and "changed since" in refused[2]
              and three["digest"]() == before, refused[2])
        done = three["cli"]("agents", "undo-change", c1, "--note", REQUEST)
        moved_progress = "Fern/Working/Fern - EN & ES.progress.json"
        now = three["digest"]()
        check("488: undo-change of a change made before the rename puts its file back in the folder as it is now named, "
              "byte for byte as it was before the change, nothing else changed",
              done[0] == 0 and done[1].get("put_back") == 1
              and now[moved_progress] == three["start"]["Rowan/Working/Rowan - EN & ES.progress.json"]
              and not (root / "Rowan").exists()
              and {k: v for k, v in now.items() if k != moved_progress} == {k: v for k, v in before.items() if k != moved_progress},
              done[2] + json.dumps(done[1])[:300])
        check("488: the same change undone again is refused as undone already",
              three["cli"]("agents", "undo-change", c1, "--note", REQUEST)[0] != 0, "")
        mcp_dry = three["mcp"]("agent_undo_change", changes=[c2], dry_run=True, request=REQUEST)
        check("488: MCP's agent_undo_change reaches the same refusal", mcp_dry["isError"] is True
              and "Fern" in support.unfenced(mcp_dry["content"][0]["text"]), support.unfenced(mcp_dry["content"][0]["text"])[:300])

        # ── D. a change of his own on screen after the change refuses its undo, naming the file at its new path
        four = scenario(scratch, "his", "reopen", server_mod, agent_changes, agent_log, mcp_server)
        root = four["root"]
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = four["config"], None
        try:
            idiograph_routes.api_complete({"workbook": str(root / "Fern" / "Fern - EN & ES.xlsx"), "op": "mark"})
        finally:
            server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = kept[2], kept[3]
        his = four["digest"]()
        code, _out, err = four["cli"]("agents", "undo-change", four["lines"]()[0]["id"], "--note", REQUEST)
        check("488: a file changed on screen after the change is refused whole as changed since, by its new path, nothing written",
              code != 0 and "Fern" in err and "changed since" in err and four["digest"]() == his, err)

        # ── E. the folder renamed again in a later run: the change before is refused, never put back under a name gone
        five = scenario(scratch, "twice", "reopen", server_mod, agent_changes, agent_log, mcp_server)
        root = five["root"]
        again = five["mcp"]("participant_rename", case="Fern", name="Pine", folder=True, request=REQUEST)
        before = five["digest"]()
        code, _out, err = five["cli"]("agents", "undo-change", five["lines"]()[0]["id"], "--note", REQUEST)
        check("488: a change made before a folder was renamed twice is refused in one line, nothing written, neither Rowan nor "
              "Fern made again", again["isError"] is False and code != 0 and "renamed again" in err
              and not (root / "Rowan").exists() and not (root / "Fern").exists() and five["digest"]() == before, err)
    finally:
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = kept[2], kept[3]


def scenario(scratch: Path, name: str, first: str, server_mod, agent_changes, agent_log, mcp_server) -> dict:
    """A demo copy whose Rowan folder holds what a real one does, and one MCP session that makes c1 (a turn, or reopening
    Rowan's statements), c2 (a board), c3 (Rowan renamed Fern with the folder) and c4 (another participant's statements
    reopened, a run of its own), and the means to read and undo them."""
    import cli
    import participants
    base = scratch / f"rename-run-488-{name}"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    # what a participant's folder holds beyond the files a restore point keeps: an earlier copy of the workbook in _Archive,
    # a document beside it, and the picture the project file names for them
    (root / "Rowan" / "_Archive").mkdir()
    shutil.copy2(root / "Rowan" / "Rowan - EN & ES.xlsx", root / "Rowan" / "_Archive" / "Rowan - EN & ES (before 20261201-1000).xlsx")
    (root / "Rowan" / "Rowan consent.docx").write_bytes(b"ROWAN'S SIGNED CONSENT")
    pictures = participants.pictures_of(root)
    pictures.mkdir()
    (pictures / "Rowan.png").write_bytes(b"\x89PNG ROWAN")
    project = json.loads((root / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
    project[participants.KEY] = {"Rowan": {"picture": "Rowan.png"}}
    (root / server_mod.PROJECT_FILE).write_text(json.dumps(project), encoding="utf-8")
    os.environ[agent_log.PLACE] = str(base / "agent-log.json")

    def digest() -> dict:
        return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root.rglob("*")) if p.is_file() and ".idiograph-restore" not in p.parts
                and p.name not in (".idiograph.lock", agent_changes.FILE) and "idiograph-agent" not in p.name
                and p.name != "idiograph-history.json"}

    start = digest()
    srv = mcp_server.Server(root=str(root), config=str(cfg))
    srv.client = "Claude Desktop"

    def mcp(tool, **given):
        return support.plain_result(srv.call(srv.by_name[tool], given))

    def run(*args):
        code, out, err = cli.run(["--config", str(cfg), "--root", str(root), "--json", *args, "--tool", "Claude Code"])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    if first == "turn":
        made = mcp("turn_write", case="Rowan", sheet="Initial", row=15, statements=["A homebody by choice"], quotes=[""],
                   request=REQUEST)
    else:
        made = mcp("participant_complete", case="Rowan", reopen=True, request=REQUEST)
    assert made["isError"] is False, made["content"][0]["text"]
    board = mcp("board_apply", case="Rowan", board="Board 1", operations=[{"op": "retitle", "label": "g1", "title": "A lonely year"}],
                request=REQUEST)
    assert board["isError"] is False, board["content"][0]["text"]
    renamed = mcp("participant_rename", case="Rowan", name="Fern", folder=True, request=REQUEST)
    assert renamed["isError"] is False, renamed["content"][0]["text"]
    # a write after it that touches no file the rename did
    other = mcp("participant_complete", case="Juno", reopen=True, request=REQUEST)
    assert other["isError"] is False, other["content"][0]["text"]
    return {"root": root, "config": cfg, "start": start, "digest": digest, "mcp": mcp, "cli": run,
            "lines": lambda: agent_changes.read(root),
            "runs": lambda: {r["id"]: r for r in agent_changes.all_runs(root)}}
