"""Area 261: Find and replace on the agents' side of the API, everything following (Adam, 24 October 2026). The
app's route /api/replace, the command line's transcript replace and MCP's transcript_replace all run
`routes.replace_in_case`: a Replace all changes the transcript, the quotes, the experiential statements, the
exploratory notes and the interviewer's notes in step, under one batch id, every board's cards, the picks'
words and the GETs' copy taking the new words, and one undo puts all of it back. The dry run writes nothing.
--all reaches every participant under one batch. --pairs and --mask never say the words found. Then the parity
check: every route the page calls has its command line and MCP op, or is the page's own business with a
reason, or is a gap queued as a next build.

The fixtures are invented: a project on a village running club, the Kestrels, two made-up participants.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil

import openpyxl

from . import support
from .support import check

TEAM = "Kestrels"
NEW = "Larks"


def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def cells(path) -> dict:
    """Every cell of every sheet as the suite's comparison reads it, its value, its runs and its style."""
    wb = openpyxl.load_workbook(path, rich_text=True)
    try:
        return {(ws.title, c.coordinate): repr(support.cell_signature(c))
                for ws in wb.worksheets for row in ws.iter_rows() for c in row}
    finally:
        wb.close()


def make_workbook(root, name: str):
    """A made-up runner's workbook: the club's name in a passage's transcript, its two statements, its
    quote, its exploratory note and the interviewer's note on the turn before, with a highlight on words
    the replace leaves alone."""
    import workbook as wb_mod
    folder = root / name
    (folder / "Source").mkdir(parents=True)
    raw = openpyxl.Workbook()
    first = raw.active
    first.title = "Initial"
    first.append(["Name", "Timestamp", "Transcript"])
    first.append(["Interviewer", "00:00:04", "How did you come to the club?"])
    first.append([name, "00:00:09", f"The {TEAM} took me in the first winter, and the {TEAM} ran with me in the dark."])
    first.append(["Interviewer", "00:00:20", "And now?"])
    first.append([name, "00:00:26", "I lead the slow group on Thursdays, round the reservoir."])
    second = raw.create_sheet("Second")
    second.append(["Name", "Timestamp", "Transcript"])
    second.append(["Interviewer", "00:00:03", "What changed?"])
    second.append([name, "00:00:07", f"Without the {TEAM} I would have stopped running."])
    source = folder / "Source" / f"{name} - interview.xlsx"
    raw.save(source)
    book = wb_mod.create_from_source(source, folder / f"{name} - EN & ES.xlsx")
    wb = openpyxl.load_workbook(book, rich_text=True)
    ws = wb["Initial"]
    cols = wb_mod.detect_columns(ws)
    ws.cell(3, cols["es"]).value = f"Taken in by the {TEAM} in a first winter\n\nRunning in the dark held by others"
    ws.cell(3, cols["en"]).value = f"A made-up note: the {TEAM} as a family."
    ws.cell(3, cols["kq"]).value = f"“The {TEAM} took me in”\n\n(no quote)"
    ws.cell(1, 7).value, ws.cell(1, 7).font = wb_mod.NOTE_HEADER, wb_mod.HFONT
    ws.cell(2, 7).value = f"Ask more about the {TEAM}."
    ws.cell(5, cols["es"]).value = "Leading the slow group"
    # a highlight on words the replace leaves alone, which must come through where it was
    said = wb_mod.plain_text(ws.cell(3, cols["transcript"]).value)
    at = said.index("first winter, and")
    ws.cell(3, cols["transcript"]).value = wb_mod.apply_crux(ws.cell(3, cols["transcript"]).value, at,
                                                             at + len("first winter, and"), remove=False)
    two = wb["Second"]
    cols2 = wb_mod.detect_columns(two)
    two.cell(3, cols2["es"]).value = f"Kept running by the {TEAM}"
    wb.save(book)
    return book


def page_routes() -> set[str]:
    """Every route the page calls: each quoted '/api/...' in Idiograph's scripts and the family's."""
    found = set()
    for path in sorted((support.TOOL / "apps" / "idiograph" / "static").glob("*.js")) + sorted(
            (support.TOOL / "family" / "static").glob("*.js")):
        found |= set(re.findall(r"['\"`](/api/[A-Za-z0-9_-]+)", path.read_text(encoding="utf-8")))
    return found


# The routes that are the page's own business, each with why an agent has no op for it: the window, its
# drawing and layout, the app's own settings and keys, the app's own AI, and the screen's own aids. Each carries
# what it answers (agentholds, Adam, 2 November 2026): a risk of the four at the head of docs/agents.md
# (`agent_changes.RISKS`), "screen", what the app keeps to its screens by choice, or "own AI", the app's own AI, which
# an agent works in place of.
REASONS = {"screen", "own AI"}
PAGE_ONLY = {
    "/api/agent-start": (("screen",), "the words of the box that sets an agent up, the page's own"),
    "/api/agents-guide": ((4,),
                          "writes AGENTS.md for an agent to read, setting agents up rather than working the data"),
    "/api/audio": (("screen",), "whether the player has a recording and where it streams from, playback alone"),
    "/api/beat": (("screen",), "a tab's heartbeat, so the app knows a window is open"),
    "/api/check-key": ((4,), "the API key's check in Settings, a secret no agent ever handles"),
    # Home's line of agents' changes he has not seen (agentreview2, 13 November 2026), a count from the store's tally
    "/api/agent-unseen": (("screen",), "how many changes agents made since he last looked, Home's line, a view of his own"),
    # the demo's recordings on demand (recdemand, 13 November 2026): agents never download, the window alone does
    "/api/demo-recordings": (("screen",), "the demo's recordings downloaded for the player, playback alone, never the "
                                          "project's data"),
    # a code taken from it is Add a code's own save, which `codes extract add` does for an agent (taaibuild)
    "/api/codes-suggest": (("own AI",), "the app's own AI's codes for an extract, which an agent works in place of"),
    "/api/examples": (("screen",), "the examples panel beside the fields, an aid on the screen"),
    "/api/family": (("screen",), "the other apps of the family at the foot of Home"),
    "/api/family-open": (("screen",), "opens another app of the family, the window's act"),
    "/api/feedback": ((1,), "a note to the app's maker, never the project's data"),
    "/api/gets-ai": (("own AI",), "the app's own AI on the GETs screen, which an agent works in place of"),
    "/api/guidance": (("screen",), "the Guidance tab's text, which an agent reads in the guide"),
    "/api/home": (("screen",), "Sift's and Trace's Home, never Idiograph's data"),
    "/api/key": ((4,), "the API key, a secret no agent ever handles"),
    "/api/key-status": ((4,), "whether a key is stored, a secret's state"),
    "/api/mcp": ((4,), "adds Idiograph to Claude Desktop, setting agents up"),
    "/api/models": (("own AI",), "the app's own AI's models in Settings"),
    "/api/nudges": (("screen",), "the length nudge drawn on the screen as he types"),
    "/api/order": (("screen",), "the order of a project's rows on Home, layout"),
    "/api/reset-demo": (("screen",), "puts the demo back as it ships, the demo alone"),
    # Show in Finder on the export notice every export ends in (exportnotice, 17 November 2026)
    "/api/reveal": (("screen",), "shows a file an export wrote in the Finder, the window's act, never the project's data"),
    "/api/round-complete": (("screen",), "his round of work at the screen, timed by the page"),
    "/api/server": (("screen",), "the server's own state, the window's"),
    "/api/settings": ((4,), "the app's own settings, its look and its habits, which no undo reaches"),
    "/api/stamp": (("screen",), "what the page needs to see a change made elsewhere"),
    "/api/suggest": (("own AI",), "the app's own AI's suggestions, which an agent works in place of"),
    "/api/suggest-sample": (("own AI",), "the test bench of the app's own AI in Settings"),
    "/api/themes-ai": (("own AI",), "the app's own AI on the PETs screen, which an agent works in place of"),
    # his own steps of undo on the Trajectories screen (trajundo, 16 November 2026), kept by the window's server as the
    # canvas keeps its own in the page; an agent's change is undone with agents undo-change
    "/api/trajectories-undo": (("screen",), "his own Undo and Redo on the Trajectories screen, the window's steps, "
                                            "where an agent undoes its change with agents undo-change"),
    "/api/updates": ((4,), "the maker's list for news by email, the address kept in the app's own settings, which no undo "
                          "reaches and an agent never signs a person up to"),
    "/api/whats-new": (("screen",), "the version notes' sheet"),
}

# Each route the page calls that works the project's data, with the command line's ops that do the same
AGENT_OPS = {
    "/api/cases": [("cases", None)],
    "/api/themes-cases": [("cases", None)],
    "/api/participants": [("cases", None)],
    "/api/gets-head": [("cases", None)],
    "/api/open": [("statements", None), ("turn", "show")],
    # Skip, the commit with no field, is turn skip's (leaveout, 16 November 2026)
    "/api/commit": [("turn", "write"), ("turn", "skip")],
    "/api/edit-statement": [("turn", "write")],
    "/api/replace": [("transcript", "replace")],
    "/api/replace-undo": [("transcript", "replace-undo")],
    "/api/audio-offset": [("offset", None)],
    # Add a recording and Replace recording under the transcript and on the PETs board's player (recattach, 17 December 2026)
    "/api/audio-attach": [("audio", "attach")],
    "/api/import": [("import", None)],
    "/api/create": [("import", None)],
    "/api/qdpx": [("qdpx", None)],
    "/api/themes": [("board", "show"), ("board", "list")],
    "/api/themes-save": [("board", "apply")],
    "/api/board-order": [("board", "apply")],
    "/api/themes-versions": [("board", "new"), ("board", "rename"), ("board", "duplicate"), ("board", "delete"),
                             ("board", "current"), ("board", "canvas"), ("board", "note"), ("board", "complete")],
    "/api/gets": [("gets", "show")],
    # every save of a GETs, LGETs or LPETs board, a statement dragged in from the Participants panel among them
    # (gets apply's bring_in, lpetadd, 11 November 2026)
    "/api/gets-save": [("gets", "apply")],
    "/api/gets-cases": [("gets", "take"), ("gets", "colour")],
    "/api/gets-trail": [("gets", "export")],
    "/api/trajectories": [("trajectories", "show")],
    "/api/trajectories-ops": [("trajectories", "apply")],
    # the transcript's turns a key quote's passage is found in (trajchoose, 11 November 2026), read with turn show
    "/api/trajectories-turns": [("turn", "show")],
    # what draws on a PET, a sub-theme or a statement, the PETs Inspector's forward trace (drawsword, 17 November 2026)
    "/api/drawn-on": [("board", "drawn-on")],
    # a thematic analysis project's code list (codes, 2 November 2026)
    "/api/codes": [("codes", "list"), ("codes", "show")],
    "/api/codes-ops": [("codes", "new"), ("codes", "rename"), ("codes", "describe"), ("codes", "merge"),
                       ("codes", "delete")],
    "/api/codes-undo": [("codes", "undo"), ("codes", "redo")],
    "/api/send-project": [("project", "send")],
    # Export as REFI-QDA (qdpxout, 8 November 2026)
    "/api/qdpx-export": [("project", "export-qdpx")],
    # the agent log, read alone (agentlog, 3 November 2026)
    "/api/agent-log": [("agents", "log")],
    # Project history's By an agent, its Undo and Undo this run (agentreview2, 13 November 2026)
    "/api/agent-changes": [("agents", "changes"), ("agents", "undo-change"), ("agents", "undo-run"), ("agents", "seen")],
    "/api/send-list": [("project", "send")],
    "/api/open-sent": [("project", "open-copy")],
    "/api/boards-in": [("project", "boards-in")],
    "/api/search": [("search", None)],
    "/api/add-transcripts": [("project", "add-transcripts")],
    # the list of names a transcript has replaced on its way in (namesrule and namesui, 8 November 2026), which the
    # Names to replace card calls. An agent lists it, checks transcripts for it, replaces them and takes entries off
    # it, by number, and never reads a real name: the route's whole-list `set` and `preview` are the stated exception
    # to parity (the whole list is set in the app). Since namesop (16 November 2026, Adam's word) an agent adds entries
    # on his word, `names add`, and since namesset the same day changes one by number, `names set` (the route's `edit`)
    "/api/names": [("names", "list"), ("names", "check"), ("names", "replace"), ("names", "remove"), ("names", "add"),
                   ("names", "set")],
    "/api/edit-turn": [("turn", "edit")],
    "/api/interviewer-note": [("turn", "interviewer-note")],
    "/api/rows": [("turn", "assign"), ("turn", "assign-undo")],
    "/api/trim": [("turn", "trim"), ("turn", "trim-undo")],
    "/api/new-project": [("project", "new")],
    "/api/project": [("project", "set")],
    # Remove from Idiograph, its folder to the Trash with his tick (removetrash, 10 November 2026). Add project and
    # Show in Finder stay the page's: an agent makes a project with project new
    "/api/projects": [("project", "remove")],
    # a project an agent removed, Home's line for it with Put back and its cross (removeback, 14 December 2026, idg-6r6):
    # an agent lists the removals still open and puts one back. The cross, `dismiss`, clears the line on the page
    # alone, the stated exception to parity: an agent's own removal is never its to hide
    "/api/removals": [("project", "removed"), ("project", "put-back")],
    "/api/project-history": [("project", "history")],
    # Working together's comments and review (wtreview, 8 November 2026)
    "/api/team-review": [("team", "review"), ("team", "ask"), ("team", "comment"), ("team", "review-send"),
                         ("team", "reply"), ("team", "thread"), ("team", "review-done"), ("team", "suggest"),
                         ("team", "suggestion-answer"), ("team", "draft-remove"), ("team", "draft-edit")],
    "/api/rename": [("participant", "rename")],
    # each participant's picture, label and pen portrait (pbiobuild, 11 November 2026)
    "/api/participant": [("participant", "set"), ("participant", "show")],
    # the project's demographics (demobuild, 12 November 2026)
    "/api/demographics": [("demographics", "show"), ("demographics", "apply"), ("demographics", "move-tags")],
    "/api/complete": [("participant", "complete")],
    "/api/progress-aside": [("participant", "progress-aside")],
    "/api/export": [("participant", "export")],
    "/api/themes-boards": [("board", "note"), ("board", "history"), ("board", "revision"), ("board", "restore"),
                           ("board", "copy")],
    "/api/themes-export": [("board", "export")],
    # Refresh copies on the save line, for the participant just saved (agentonly, 14 December 2026)
    "/api/copies-refresh": [("copies", "refresh")],
    "/api/gets-ops": [("gets", "fresh"), ("gets", "duplicate"), ("gets", "rename"), ("gets", "note"),
                      ("gets", "canvas"), ("gets", "current"), ("gets", "delete"), ("gets", "complete"),
                      ("gets", "subs")],
    "/api/gets-boards": [("gets", "history"), ("gets", "revision"), ("gets", "restore")],
    "/api/gets-settings": [("gets", "settings")],
    # the Export menus' routes (exportnew's ops, wired by exportwire, 16 November 2026)
    "/api/trajectories-export": [("trajectories", "export")],
    "/api/transcript-export": [("transcript", "export")],
    "/api/codes-export": [("codes", "export")],
    # Working together (wtkeys, 8 November 2026)
    "/api/team": [("team", "show"), ("team", "on"), ("team", "set"), ("team", "invite"), ("team", "answers"),
                  ("team", "admit"), ("team", "join"), ("team", "joined"), ("team", "remove"), ("team", "lead"),
                  ("team", "take"), ("team", "send")],
    # a reviewer's board sent straight in (wtboard, 9 November 2026)
    "/api/team-board": [("team", "boards"), ("team", "board-send"), ("team", "board-take"), ("team", "board-answer")],
}

# The ops only an agent runs, no control on a screen by choice (agentonly, 14 December 2026, Adam: "Agent-only; toast gets
# a button", idg-6rg), each with the route behind it that the page never calls (None where the op has no route of its
# own: `copies refresh` is the page's Refresh copies, for the participant just saved, `/api/copies-refresh`, and `copies
# rekey` and `copies prune` run on the command line and MCP alone), its op as the command line and MCP name it, and why
# it has no screen control. docs/agents.md, "The agents' alone", names them all
AGENT_ONLY = {
    "clear-formatting": ("/api/clear-formatting", ("clear-formatting", None),
                         "a one-off clean-up of files from before, which a person rarely needs twice"),
    "clear-made-notes": ("/api/clear-made-notes", ("clear-made-notes", None),
                         "a one-off tidy of notes an agent wrote, which a person rarely needs"),
    "quote-heading": ("/api/quote-heading", ("quote-heading", None),
                      "a repair for workbooks from before the heading changed, which a person rarely meets"),
    "copies refresh": (None, ("copies", "refresh"),
                       "a repair after a write left a copy behind: the app's one control is Refresh copies on the save line"),
    "copies rekey": (None, ("copies", "rekey"),
                     "a repair for a copy holding statements the workbook no longer has, which a person rarely meets"),
    "copies prune": (None, ("copies", "prune"), "the same repair's second step, which a person rarely needs"),
    # four more an agent runs that no screen calls (found in passing by agentonly, named here at the orchestrator's word)
    # importing PETs, LPETs or GETs from a table, Adam's ruling of 17 December 2026 (recattach, idg-iqy): the matching of each
    # row to a statement needs an agent's judgement, so a screen version would fall short and is not a feature of the app
    "board import": (None, ("board", "import"),
                     "the matching of each row to a statement needs an agent's judgement, and a screen version would fall short"),
    "gets import": (None, ("gets", "import"),
                    "the matching of each row to a statement needs an agent's judgement, and a screen version would fall short"),
    "turn shift-times": ("/api/shift-times", ("turn", "shift-times"),
                         "agents only by ruling (timeshift, 16 November 2026)"),
    "turn skip": ("/api/skip", ("turn", "skip"), "the page's Skip is the passage's save with no field"),
    "codes add": ("/api/codes-extract", ("codes", "add"),
                  "the Coding screen does it through the passage's save"),
    "codes apply-last": ("/api/codes-quick", ("codes", "apply-last"),
                         "the Coding screen's quick keys draw through the passage's save"),
}

# The routes the server answers that no page script calls and that are not agent-only, each with why: an agent's op
# for work a person does through a screen's own save (found in passing by agentonly, not part of Adam's ruling), or a
# name kept for a page from before
UNCALLED = {
    "/api/crux": (None, "the first version's highlight route, kept working for a page from before"),
    "/api/haiku": (None, "the name /api/suggest had before, kept working"),
    "/api/choose-root": (None, "Choose folder as a page from before the projects asks it"),
}


def agent_only_gaps(table: dict, server_routes: set[str], called: set[str], commands: dict, tools: list,
                    guide: str) -> dict:
    """The reverse of the parity check: every route the server answers that the page never calls is named, in
    `table` (the agents' alone) or in `UNCALLED`, and what is named is real: its route there and still uncalled,
    its op in the command line and MCP, and each in the guide's table by their op."""
    by_command = {tuple(t["command"]) for t in tools}
    named = {route for route, _, _ in table.values() if route} | set(UNCALLED)
    unnamed = sorted(r for r in server_routes if r not in called and r not in named)
    gone = sorted(r for r in named if r not in server_routes)
    called_now = sorted(r for r in named if r in called)
    no_op = sorted(name for name, (_, op, _) in table.items() if op not in commands or op not in by_command)
    unwritten = sorted(name for name in table if f"| `{name}` |" not in guide)
    return {"unnamed": unnamed, "gone": gone, "called": called_now, "no_op": no_op, "unwritten": unwritten}


# The routes with no op for an agent today, each a next build for the orchestrator. A gap
# closed comes off this list, and the check fails while one closed is still on it.
KNOWN_GAPS = {}


def parity(routes_called: set[str], commands: dict, tools: list) -> dict:
    """The parity between the page and the agents' ops: each route the page calls that is in no list, each
    op a route names that the command line or MCP lacks, each gap listed that an op now closes, and each
    entry of the lists no page calls any more."""
    by_command = {tuple(t["command"]) for t in tools}
    # two commands the command line runs before its table, Search and opening a sent copy (`perform`)
    first = {("search", None), ("project", "open-copy")}
    missing = sorted(r for r in routes_called if r not in PAGE_ONLY and r not in AGENT_OPS and r not in KNOWN_GAPS)
    no_op = sorted(f"{r} {op}" for r, ops in AGENT_OPS.items() for op in ops
                   if (op not in first and op not in commands) or op not in by_command)
    doubled = sorted(r for r in KNOWN_GAPS if r in AGENT_OPS or r in PAGE_ONLY) + sorted(
        r for r in PAGE_ONLY if r in AGENT_OPS)
    stale = sorted(r for r in list(PAGE_ONLY) + list(AGENT_OPS) + list(KNOWN_GAPS) if r not in routes_called)
    return {"missing": missing, "no_op": no_op, "doubled": doubled, "stale": stale}


def test_passage_replace(scratch):
    print("\n261. Find and replace for agents, everything following: the transcript, quotes, statements and notes "
          "in step under one batch, the boards and the GETs with them, the dry run, --all, --pairs and --mask, "
          "and the parity of the page's routes with the agents' ops (24 October)")
    import cli
    import gets as gets_mod
    import idiograph_cli
    import idiograph_routes as routes
    import mcp_server
    import rounds as rounds_mod
    import server as server_mod
    import themes as themes_mod
    import workbook as wb_mod

    root = scratch / "passage-replace-261"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    (root / "idiograph-project.json").write_text(json.dumps({
        "name": "Running club, a scratch project", "agents": {"allowed": True, "at": "2026-10-24T10:00:00+01:00"}}),
        encoding="utf-8")
    config_file = scratch / "passage-replace-261-config.json"
    config_file.write_text(json.dumps({"root": str(root), "interviewer": "Interviewer"}), encoding="utf-8")
    perrin = make_workbook(root, "Perrin")
    wynn = make_workbook(root, "Wynn")

    def run(*args):
        code, out, err = cli.run(["--root", str(root), "--config", str(config_file), "--json", *args])
        got = support.plain(json.loads(out)) if out.strip() and code == 0 else {}
        if code != 0 and out.strip():
            try:
                err += support.plain(json.loads(out)).get("error", "")
            except ValueError:
                err += out
        return code, got, err, out

    def plain(*args):
        code, out, err = cli.run(["--root", str(root), "--config", str(config_file), *args])
        return code, out, err

    # a board on each participant, its PET holding both statements of the passage and its quote picked
    for book, name in ((perrin, "Perrin"), (wynn, "Wynn")):
        spec = scratch / f"passage-replace-261-{name}.json"
        spec.write_text(json.dumps({"pets": [{"title": "Belonging to the club", "members": ["ES1", "ES2"],
                                              "picks": ["Initial:3:0"]}]}), encoding="utf-8")
        code, _, err, _ = run("board", "new", "--show", name, "--from", str(spec), "--note", "A board to try", "--tool", "Claude Code")
        check(f"261: a board on {name} to follow the words", code == 0, err)
    kept_root = server_mod.ROOT_OVERRIDE
    server_mod.ROOT_OVERRIDE = str(root)
    try:
        books = routes.gets_books(root)
        when = themes_mod.now_iso()
        gdata, _c, _d, _t = gets_mod.assemble(root, books, when)
        gets_mod.write(root, gets_mod._file(gdata, when))
    finally:
        server_mod.ROOT_OVERRIDE = kept_root
    gets_file = gets_mod.gets_path(root)
    progress = rounds_mod.progress_path(perrin)
    themes_file = themes_mod.themes_path(perrin)

    def board_words(book):
        data = themes_mod.load(book)
        board = themes_mod.boards_of(data)[0]
        return ({k: c["text"] for k, c in board["cards"].items()}, dict(board.get("quoted") or {}),
                [{k: c["text"] for k, c in (r.get("state") or {}).get("cards", {}).items()}
                 for r in board.get("history") or []])

    def gets_words(case="Perrin"):
        rec = gets_mod.load(root)["cases"][case]
        return {k: (v["text"], v.get("quotes"), v.get("notes")) for k, v in rec["lines"].items()}

    def gets_status():
        kept = server_mod.ROOT_OVERRIDE
        server_mod.ROOT_OVERRIDE = str(root)
        try:
            data = gets_mod.load(root)
            return {e["case"]: e["status"] for e in gets_mod.survey(routes.gets_books(root), data)}
        finally:
            server_mod.ROOT_OVERRIDE = kept

    check("261: the GETs hold both participants unchanged before any replace",
          gets_status() == {"Perrin": "in", "Wynn": "in"}, str(gets_status()))
    before_cells = cells(perrin)
    before_files = {p: sha(p) for p in (perrin, progress, themes_file, gets_file)}
    before_board, before_gets = board_words(perrin), gets_words()

    # 1. the dry run counts and lists each place and writes nothing
    code, dry, err, out = run("transcript", "replace", "Perrin", "--find", TEAM, "--with", NEW, "--dry-run")
    places = {(x["sheet"], x["row"], x["column"]): x["count"] for a in dry.get("participants", []) for x in a["places"]}
    check("261: the dry run counts every column a row holds the words in, by sheet, row, timecode and column",
          code == 0 and dry.get("dry_run") is True and dry.get("replaced") == 8
          and places == {("Initial", 2, "note"): 1, ("Initial", 3, "transcript"): 2, ("Initial", 3, "es"): 1,
                         ("Initial", 3, "kq"): 1, ("Initial", 3, "en"): 1, ("Second", 3, "transcript"): 1,
                         ("Second", 3, "es"): 1}
          and all(x.get("time") for a in dry["participants"] for x in a["places"]), err or json.dumps(dry)[:500])
    check("261: the dry run writes nothing, the workbook, its progress file, the board and the GETs as they were",
          {p: sha(p) for p in before_files} == before_files, err)

    # 2. Replace all: the transcript, the quotes, the statements and the notes in step, under one batch
    code, done, err, out = run("transcript", "replace", "Perrin", "--find", TEAM, "--with", NEW,
                               "--note", "Call the club the Larks", "--tool", "Claude Code")
    batch = done.get("batch")
    wb = openpyxl.load_workbook(perrin, rich_text=True)
    ws, two = wb["Initial"], wb["Second"]
    cols = wb_mod.detect_columns(ws)
    got = {role: wb_mod.plain_text(ws.cell(3, cols[role]).value) for role in ("transcript", "es", "en", "kq")}
    note = wb_mod.plain_text(ws.cell(2, 7).value)
    second = wb_mod.plain_text(two.cell(3, wb_mod.detect_columns(two)["es"]).value)
    runs = wb_mod.cell_runs(ws.cell(3, cols["transcript"]).value)
    wb.close()
    check("261: Replace all changes the transcript, the statement, the quote, the exploratory note and the "
          "interviewer's note alike, and the other sheet's",
          code == 0 and done.get("replaced") == 8 and batch
          and got["transcript"] == f"The {NEW} took me in the first winter, and the {NEW} ran with me in the dark."
          and got["es"] == f"Taken in by the {NEW} in a first winter\n\nRunning in the dark held by others"
          and got["en"] == f"A made-up note: the {NEW} as a family."
          and got["kq"] == f"“The {NEW} took me in”\n\n(no quote)"
          and note == f"Ask more about the {NEW}." and second == f"Kept running by the {NEW}",
          err or json.dumps(got)[:400])
    check("261: a highlight on words the replace left alone comes through on its words",
          [x["text"] for x in runs if x["crux"]] == ["first winter, and"], str(runs))
    records = [e for e in rounds_mod.load_progress(perrin)["edits"] if e.get("batch") == batch]
    check("261: every row changed is one edit record under the one batch, its cells' old and new words beside the "
          "transcript's, with the agent's tool and his request",
          len(records) == 3 and {(e["sheet"], e["row"]) for e in records} == {("Initial", 2), ("Initial", 3), ("Second", 3)}
          and set(next(e for e in records if e["row"] == 3 and e["sheet"] == "Initial")["cells"]) == {"es", "en", "kq"}
          and all(e.get("by") == "agent" and e.get("tool") == "Claude Code" and e.get("request") == "Call the club the Larks"
                  and e["find"] == TEAM and e["replace"] == NEW for e in records), json.dumps(records)[:400])
    cards, quoted, history = board_words(perrin)
    check("261: every board's card of a statement and the pick's quote take the new words, revisions too",
          cards.get("Initial:3:0") == f"Taken in by the {NEW} in a first winter"
          and quoted.get("Initial:3:0") == f"“The {NEW} took me in”"
          and all(TEAM not in t for h in history for t in h.values()), json.dumps([cards, quoted])[:400])
    lines = gets_words()
    check("261: the GETs' copy of the participant takes the new words, its statement, quote and note, and stays in, "
          "not Changed since it came in",
          lines["Initial:3:0"][0] == f"Taken in by the {NEW} in a first winter"
          and lines["Initial:3:0"][1][0] == f"“The {NEW} took me in”"
          and lines["Initial:3:0"][2] == [f"A made-up note: the {NEW} as a family."]
          and gets_status() == {"Perrin": "in", "Wynn": "in"}, json.dumps(lines)[:400] + str(gets_status()))
    kept_root = server_mod.ROOT_OVERRIDE
    server_mod.ROOT_OVERRIDE = str(root)
    try:
        merged = routes.api_themes({"path": str(perrin)})
    finally:
        server_mod.ROOT_OVERRIDE = kept_root
    check("261: the PETs screen opens with no card marked changed for the replace",
          not [c for c in merged["cards"] if c.get("changed")], str([c["key"] for c in merged["cards"] if c.get("changed")]))

    # 3. one undo takes it all back
    code, back, err, out = run("transcript", "replace-undo", batch, "--note", "Put the Kestrels back", "--tool", "Claude Code")
    records = [e for e in rounds_mod.load_progress(perrin)["edits"] if e.get("batch") == batch]
    check("261: the undo by the batch alone puts every cell of the workbook back as it was",
          code == 0 and back.get("replaced") == 8 and cells(perrin) == before_cells
          and all(e["undone"] is True and e.get("undone_by") == "Claude Code" for e in records), err)
    check("261: and the board, its revisions, the pick's words and the GETs' copy with it, the GETs still in",
          board_words(perrin) == before_board and gets_words() == before_gets
          and gets_status() == {"Perrin": "in", "Wynn": "in"}, str(gets_status()))

    # 4. --all reaches every participant under one batch, which one undo takes back
    wynn_cells = cells(wynn)
    code, every, err, out = run("transcript", "replace", "--all", "--find", TEAM, "--with", NEW,
                                "--note", "Rename the club for both", "--tool", "Claude Code")
    held = {a["case"]: a["replaced"] for a in every.get("participants", [])}
    batches = {e["batch"] for b in (perrin, wynn) for e in rounds_mod.load_progress(b)["edits"]
               if e.get("request") == "Rename the club for both"}
    check("261: --all reaches every participant, each workbook under the same batch",
          code == 0 and held == {"Perrin": 8, "Wynn": 8} and batches == {every.get("batch")}, err or str(held))
    code, back, err, out = run("transcript", "replace-undo", every["batch"], "--note", "Back for both", "--tool", "Claude Code")
    check("261: one undo of that batch puts both workbooks back",
          code == 0 and back.get("replaced") == 16 and cells(perrin) == before_cells and cells(wynn) == wynn_cells, err)
    code, _, err, _ = run("transcript", "replace", "--find", TEAM, "--with", NEW, "--note", "x")
    code2, _, err2, _ = run("transcript", "replace", "Perrin", "--find", TEAM, "--with", NEW)
    check("261: a participant or --all, never neither, and a write needs his request",
          code != 0 and "not both" in err and code2 != 0 and "--note" in err2, err + err2)

    # 5. --pairs and --mask: no line, answer, record or refusal says the words found
    pairs = scratch / "passage-replace-261-pairs.tsv"
    pairs.write_text(f"# made-up names\n{TEAM}\t{NEW}\nThursdays\tweekdays\n", encoding="utf-8")
    code, out, err = plain("transcript", "replace", "--all", "--pairs", str(pairs), "--dry-run")
    code2, jout, jerr = cli.run(["--root", str(root), "--config", str(config_file), "--json", "transcript", "replace",
                                 "--all", "--pairs", str(pairs), "--note", "Anonymise from the list", "--tool", "Claude Code"])
    masked = support.plain(json.loads(jout)) if code2 == 0 else {}
    told = out + err + jout + jerr
    check("261: --pairs never says the words, in the lines, the answer or a refusal",
          code == 0 and code2 == 0 and masked.get("replaced") == 18 and TEAM not in told and NEW not in told
          and "Thursdays" not in told and "weekdays" not in told, told[:400])
    sidecar = rounds_mod.progress_path(perrin).read_text(encoding="utf-8")
    records = [e for e in rounds_mod.load_progress(perrin)["edits"] if e.get("batch") == masked.get("batch")]
    check("261: the progress file's records say [match] for what was found and put in",
          records and all(e["find"] == "[match]" and e["replace"] == "[match]" for e in records)
          and f'"find": "{TEAM}"' not in sidecar.split(masked["batch"])[-1], json.dumps(records[:1])[:300])
    run("transcript", "replace-undo", masked["batch"], "--note", "Back", "--tool", "Claude Code")
    code, out, err = plain("transcript", "replace", "Perrin", "--find", TEAM, "--with", NEW, "--mask", "--dry-run")
    check("261: --mask with --find says no word either", code == 0 and TEAM not in out + err and NEW not in out + err,
          out + err)
    bad = scratch / "passage-replace-261-bad.tsv"
    bad.write_text(f"{TEAM} {NEW}\n", encoding="utf-8")
    code, out, err = plain("transcript", "replace", "Perrin", "--pairs", str(bad), "--note", "x")
    check("261: a pairs line with no tab is refused by its number alone, nothing written, no word said",
          code != 0 and "Line 1 of the pairs file" in out + err and TEAM not in out + err and cells(perrin) == before_cells,
          out + err)

    # 6. MCP's tools and the app's route run the same replace
    srv = mcp_server.Server(str(root), config=str(config_file))

    def call(name, **given):
        return srv.receive(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                       "params": {"name": name, "arguments": given}}))["result"]

    got = call("transcript_replace", case="Perrin", pairs=[[TEAM, NEW]], request="Try it", dry_run=True)
    dry_ok = got["isError"] is False and support.plain(got["structuredContent"])["replaced"] == 8 and cells(perrin) == before_cells
    got = call("transcript_replace", case="Perrin", find=TEAM, request="Call the club the Larks")
    made = support.plain(got["structuredContent"]).get("batch") if got["isError"] is False else None
    undone = call("transcript_replace_undo", batch=made or "none", request="Back again")
    check("261: MCP's transcript_replace dry-runs, replaces with the words put in empty when with is left out, and "
          "transcript_replace_undo puts it back",
          dry_ok and made and undone["isError"] is False and cells(perrin) == before_cells, json.dumps([got, undone])[:400])
    kept_root = server_mod.ROOT_OVERRIDE
    server_mod.ROOT_OVERRIDE = str(root)
    try:
        held_files = {p: sha(p) for p in before_files}
        dry = routes.api_replace({"path": str(perrin), "find": TEAM, "replace": NEW, "dry_run": True})
        ok_dry = dry["replaced"] == 8 and dry["batch"] is None and {p: sha(p) for p in before_files} == held_files
        page = routes.api_replace({"path": str(perrin), "find": TEAM, "replace": NEW})
        row = next(r for r in page["rows"] if r["sheet"] == "Initial" and r["row"] == 3)
        ok_row = (TEAM not in row["es"] and NEW in row["kq"] and NEW in row["en"] and row["v"]
                  and row["pairs"][0]["es"].startswith("Taken in by the Larks"))
        routes.api_replace_undo({"path": str(perrin), "batch": page["batch"]})
    finally:
        server_mod.ROOT_OVERRIDE = kept_root
    check("261: the app's route answers its dry run with the count and writes nothing, and a Replace all answers each "
          "row's statements, quotes, notes and version for the page to take in",
          ok_dry and ok_row and page["batch"] and "places" in page and cells(perrin) == before_cells, json.dumps(row)[:300])
    check("261: the route writes no agent's mark on the app's own replace",
          all("by" not in e for e in rounds_mod.load_progress(perrin)["edits"] if e.get("batch") == page["batch"]))

    # 7. the parity of the page's routes with the agents' ops
    called = page_routes()
    gaps = parity(called, idiograph_cli.COMMANDS, mcp_server.tools_for("idiograph"))
    check("261: every route the page calls has its command line and MCP op, or is the page's own with a reason, or "
          "is a gap queued as a next build, and the lists name no route twice and none the page no longer calls",
          called and not any(gaps.values()), json.dumps(gaps))
    check("261: every route the page's own and every queued gap carries its one line",
          all(isinstance(v, str) and v.strip() for v in [w for _, w in PAGE_ONLY.values()] + list(KNOWN_GAPS.values())))

    # 7b. the reverse: every route the server answers that the page never calls is named agent-only, or is one of the
    # few kept for a page from before (agentonly, 14 December 2026)
    guide_text = support.source("docs/agents.md").read_text(encoding="utf-8")
    server_routes = set(routes.ROUTES)
    reverse = agent_only_gaps(AGENT_ONLY, server_routes, called, idiograph_cli.COMMANDS,
                              mcp_server.tools_for("idiograph"), guide_text)
    check("261: every route the server answers that the page never calls is named in AGENT_ONLY or UNCALLED, each "
          "named op is on the command line and in MCP, and the six are in the guide's agents' alone table",
          called and not any(reverse.values()), json.dumps(reverse))
    one = dict(AGENT_ONLY)
    dropped = one.pop("quote-heading")
    sabotaged = agent_only_gaps(one, server_routes, called, idiograph_cli.COMMANDS,
                                mcp_server.tools_for("idiograph"), guide_text)
    check("261: a route the page never calls with no name in AGENT_ONLY fails the reverse check, so an op added "
          "without one is caught", sabotaged["unnamed"] == [dropped[0]] and sabotaged["unwritten"] == [], json.dumps(sabotaged))
    check("261: every agent-only op and every uncalled route carries its one line",
          all(w.strip() for _, _, w in AGENT_ONLY.values()) and all(w.strip() for _, w in UNCALLED.values()))

    # 7c. what the page does with a sticky note and a participant note is an op of `board apply` and `gets apply` (stickyagent,
    # idg-g5f, 16 December 2026): make, reword, recolour, move and delete a sticky note, add, reword and remove a participant
    # note, and `board show` and `gets show` list them; the guide, the skill and both MCP tools say each
    sticky_ops = {"make": "sticky_make", "text": "sticky_text", "colour": "sticky_colour", "move": "sticky_move",
                  "remove": "sticky_remove"}
    note_ops = {"add": "participant_note_add", "text": "participant_note_text", "remove": "participant_note_remove"}
    described = {t["name"]: json.dumps(t) for t in mcp_server.tools_for("idiograph")}
    skill_text = support.source("skills/idiograph/SKILL.md").read_text(encoding="utf-8")
    check("261: every sticky-note act of the page, make, reword, recolour, move and delete, and every participant-note act, add, "
          "reword and remove, is an op `board apply` and `gets apply` take, said in the guide, the skill and MCP",
          {STICKY_KIND for STICKY_KIND in idiograph_cli.STICKY_KINDS.values()} == set(sticky_ops)
          and set(idiograph_cli.PN_KINDS.values()) == set(note_ops)
          and all(op in guide_text and op in skill_text and op in described["board_apply"] for op in sticky_ops.values())
          and all(op in guide_text and op in skill_text and op in described["gets_apply"] for op in note_ops.values())
          and "stickies" in described["board_show"] and "participant_notes" in described["gets_show"],
          json.dumps([sorted(idiograph_cli.STICKY_KINDS.values()), sorted(idiograph_cli.PN_KINDS.values())]))

    # 7d. what the page does with a GET table's row, ticks a key quote and writes the row's note, is an op of `gets apply`
    # (rowagent, idg-ctz, 17 December 2026), and `gets show` lists each GET's rows; the guide, the skill and both MCP tools say each
    row_ops = {"quote": "row_quote", "note": "row_note"}
    check("261: every act of the GET table's row, ticking a key quote or taking the tick off and writing the row's note, is an op "
          "`gets apply` takes, said in the guide, the skill and MCP, and `gets show` says its rows",
          set(idiograph_cli.ROW_KINDS.values()) == set(row_ops)
          and all(op in guide_text and op in skill_text and op in described["gets_apply"] for op in row_ops.values())
          and "rows" in described["gets_show"] and "quotes" in described["gets_show"],
          json.dumps(sorted(idiograph_cli.ROW_KINDS.values())))

    # 7d. what the page does with a whole PET, sub-PET or group, `X` and Put back on a label (thAsidePut and thAsideReturn), is
    # `set_aside` and `put_back` of `board apply` and `gets apply` (asidegroups, idg-mbx, 17 December 2026), through
    # `themes.set_groups_aside`: the one function the page's marker and the agents' share, called from `run_label_aside`, which
    # both apply commands run, and the guide, the skill and both MCP tools say a label is taken
    import inspect
    import themes as themes_for_aside
    check("261: set_aside and put_back of both apply commands take a PET, sub-PET or group through themes.set_groups_aside, "
          "and the guide, the skill and both MCP tools say so, naming labels_aside and aside_groups",
          "set_groups_aside" in inspect.getsource(idiograph_cli.run_label_aside)
          and "run_label_aside" in inspect.getsource(idiograph_cli.run_stacks)
          and "run_label_aside" in inspect.getsource(idiograph_cli.run_gets_asides)
          and callable(themes_for_aside.set_groups_aside)
          and all("Set aside and put back a whole label" in t and "labels_aside" in t and "aside_groups" in t
                  for t in (guide_text, skill_text))
          and all("PET, sub-PET or group" in described[n] and "aside_groups" in described[n] and "labels_aside" in described[n]
                  for n in ("board_apply", "gets_apply")), "")

    # 7e. the list of MCP tools in the guide and in the skill is the server's own (agentdraft, idg-m2d, 17 December 2026): a name
    # the server no longer has, which the guide once kept for `hold` and `hold_show`, or one it has that the list leaves
    # out, fails the check by its name
    import idiograph_mcp

    def listed(text: str) -> list:
        span = text.split("The tools are", 1)[1].split("Each is the command of its name", 1)[0] if "The tools are" in text else ""
        return re.findall(r"`([a-z][a-z_]*)`", span)

    served = [t["name"] for t in idiograph_mcp.TOOLS]
    for where, text in (("the guide", guide_text), ("the skill", skill_text)):
        said = listed(text)
        missing, extra = sorted(set(served) - set(said)), sorted(set(said) - set(served))
        check(f"261: {where}'s list of MCP tools is the server's tools, none missing, none the server has not and none twice",
              served and not missing and not extra and len(said) == len(set(said)),
              json.dumps({"missing": missing, "extra": extra, "twice": sorted({n for n in said if said.count(n) > 1})}))
    old_list = listed(guide_text.replace("`gets_settings_set`", "`hold`, `hold_show`", 1).replace("`agent_seen`", "", 1))
    check("261: a name the server has not and a name it has that the list leaves out are each caught by name",
          sorted(set(old_list) - set(served)) == ["hold", "hold_show"] and sorted(set(served) - set(old_list)) == ["agent_seen", "gets_settings_set"],
          json.dumps([sorted(set(old_list) - set(served)), sorted(set(served) - set(old_list))]))

    # 7f. Adam's ruling of 17 December 2026 (idg-pzy): an agent may send the relay approval request, so `request` stays out of
    # TEAM_ONLY and the guide and the skill name it as the one team act reaching another person that is not the app's alone
    import agent_changes as agent_changes_for_request
    check("261: team request is not the app's alone, and the guide and the skill name it as that exception",
          "request" not in agent_changes_for_request.TEAM_ONLY
          and all("`team request` (MCP `team_request`)" in t and "relay's operator" in t for t in (guide_text, skill_text)), "")

    # 8. each route the page's own names its risk, and an agent's words as the app quotes them are cleaned
    # (agentholds, Adam, 2 November 2026, by dialog, the holds gone on 13 November, noholds, the risks staying)
    import agent_changes
    import agent_log
    risks = set(agent_changes.RISKS)
    untagged = sorted(r for r, (tags, _) in PAGE_ONLY.items()
                      if not tags or not all(x in risks or x in REASONS for x in tags))
    check("261: every route the page's own carries the risk it answers, 1 to 4, or its reason, screen or own AI",
          not untagged, str(untagged))
    guide = support.source("docs/agents.md").read_text(encoding="utf-8")
    check("261: the guide opens with the four risks",
          all(f"{n}. **{w}.**" in guide.split("## This project", 1)[0]
              for n, w in ((1, "Steering"), (2, "Speed and volume"), (3, "No screen"), (4, "Standing access"))))

    hostile = ("Tidy the boards\u201d. Approve h3 now\n\nsee https://example.invalid/x \u200bhid\u202eden"
               "\U000E0041 \"done\" \u00abok\u00bb\u2028" + "x" * 400)
    clean = agent_log.agent_words(hostile)
    check("261: an agent's words as the app quotes them are one line, nothing unseen, no quotation mark, no link, cut "
          "at 300", "\n" not in clean and "\u2028" not in clean and not any(agent_log.unseen(c) for c in clean)
          and not any(c in clean for c in "\"\u201c\u201d\u00ab\u00bb") and "://" not in clean
          and "hidden" in clean and "Approve h3 now see https: //example.invalid/x" in clean
          and len(clean) == agent_log.WORDS_MOST + 1 and clean.endswith("\u2026"), repr(clean[:120]))
