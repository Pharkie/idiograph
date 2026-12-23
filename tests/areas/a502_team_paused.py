"""Area 502: Working together is paused (idg-luxb, 21 December 2026, Adam: "press pause on the whole idea for now ...
please contact me for details"). One constant, `transport.PAUSED`, switches it off at the one place every route is
made: while it is True nothing connects to a relay or a shared folder, nothing syncs and nothing polls, the page puts
the line where its buttons were, and the command line and the MCP server answer every `team` command with the line
and change nothing. A computer's own files, its team.json and its device file are left exactly as they were, leaving
apart: Stop working together (the `off` op) still works, on this computer alone, and lifts the guards on a teammate's
participants (idg-5g02). The code beneath stays whole: the suite lifts the pause for every other area (tests/test_idiograph.py) and this one puts
it back on, so that one switch is all it takes to bring Working together back. Every fixture is invented."""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import subprocess
from pathlib import Path

from . import support
from .a431_team_start import install, project_files
from .support import check

LINE = "Working together is paused. Please contact me for details."


class Args(argparse.Namespace):
    """The arguments of a `team` command, any one it reads there and none given."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return None


def test_team_paused(scratch: Path):
    print("\n502. Working together is paused: every op of the page, the command line and the MCP server says the one "
          "line and changes nothing, no route is made and nothing syncs, while the code stays whole under one switch "
          "(idg-luxb)")
    import agent_changes
    import cli
    import i18n
    import idiograph_cli as cli_mod
    import idiograph_routes as routes
    import mcp_server
    import review
    import server as server_mod
    import team
    import team_sync
    import transport
    from workbook import WorkbookError

    # the switch, as the source has it: one constant, on
    source = support.text("apps/idiograph/transport.py")
    check("502: the pause is one constant, `PAUSED = True`, in transport.py, which every route is made through",
          source.count("\nPAUSED = True\n") == 1 and "def for_team" in source
          and source.index("if PAUSED:") < source.index("if OVERRIDE is not None:"), "")
    check("502: the paused Stop working together asks its own question, with others on the team and alone",
          i18n.t("team.page.stop_ask_paused") == "Stop working together? The others are not told, and you cannot start "
          "again while it is paused."
          and i18n.t("team.page.stop_ask_paused_alone") == "Stop working together in this project? You cannot start "
          "again while it is paused.", i18n.t("team.page.stop_ask_paused"))
    check("502: the line is `team.paused` in the English catalogue, the contact beside it `team.paused_contact`",
          i18n.t("team.paused") == LINE and i18n.t("team.paused_contact") == "Use the Feedback button to reach me.",
          i18n.t("team.paused"))

    lead = install(scratch, "paused-lead", "Canal towpath walkers", ("Wren",))
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE, transport.PAUSED,
            dict(team_sync._THREAD), dict(transport.FACTORIES))
    hub = transport.Hub()
    made = []

    def loopback(dev, data):
        made.append(1)
        return transport.Loopback(dev.get("id") or "", hub=hub)

    transport.OVERRIDE = loopback
    server_mod.CONFIG_PATH = lead["config"]
    server_mod.ROOT_OVERRIDE = None
    team.DEVICE_PATH = None
    root = str(lead["root"])

    def said(fn):
        """The refusal a call gives: its words and its code, or None when it answered."""
        try:
            fn()
        except WorkbookError as exc:
            return str(exc), getattr(exc, "code", "")
        except cli_mod.cli.Refused as exc:
            return " ".join(str(x) for x in exc.args), "refused"
        return None

    ops_all = routes.TEAM_WRITES + routes.TEAM_READS + routes.TEAM_ASKS
    all_ops, agent_changes.ALL_OPS = agent_changes.ALL_OPS, True
    try:
        # a team that is on, with an invite open, made while the code is whole
        transport.PAUSED = False
        routes.api_team({"op": "on", "name": "Ada", "root": root})
        invite = routes.api_team({"op": "invite", "root": root})
        asked = routes.api_team({"op": "show", "root": root})
        check("502: with the pause lifted Working together still starts and invites, the code under the pause whole",
              asked["team"]["on"] and invite.get("invite"), json.dumps(asked.get("team", {}).get("on")))
        # a member, joined, with the lead's participant come to their computer (idg-5g02)
        member = install(scratch, "paused-member", "Canal towpath walkers, Bo's")

        def at(who):
            server_mod.CONFIG_PATH = who["config"]
            server_mod.ROOT_OVERRIDE = None
            team.DEVICE_PATH = None

        def call(who, **body):
            at(who)
            return routes.api_team(dict(body, root=str(who["root"])))

        made_link = call(lead, op="invite")
        call(member, op="join", words=made_link["link"], name="Bo")
        call(lead, op="admit", invite=made_link["invite"], match=True)
        call(member, op="joined", invite=made_link["invite"])
        call(lead, op="send")
        call(member, op="send")
        at(lead)
        device_file = Path(team.device_path())
        files = project_files(lead["root"])
        device = device_file.read_bytes() if device_file.exists() else b""
        made.clear()

        transport.PAUSED = True
        # 1. the page's route: every op refused with the line and the code, nothing written, no route made
        refused = {op: said(lambda op=op: routes.api_team({"op": op, "root": root})) for op in ops_all if op != "off"}
        wrong = [op for op, got in refused.items() if got != (LINE, "paused")]
        check("502: every op of /api/team (show, on, invite, join, send, request ...) but leaving is refused with the one "
              "line and the code paused", not wrong and "off" in ops_all and len(refused) == len(ops_all) - 1,
              ", ".join(wrong))
        boards = {op: said(lambda op=op: routes.api_team_board({"op": op, "root": root}))
                  for op in routes.TEAM_BOARD_WRITES + routes.TEAM_BOARD_READS}
        reviews = {op: said(lambda op=op: review.api({"op": op, "root": root, "text": "x", "to": []}))
                   for op in ("ask", "comment", "send", "reply", "thread", "done", "suggest", "draft_remove")}
        state = review.api({"op": "state", "root": root})
        check("502: a board's ops and a review's ops are refused the same way, and the review's state reads as off so "
              "the screens draw nothing",
              all(got == (LINE, "paused") for got in boards.values())
              and all(got == (LINE, "paused") for got in reviews.values())
              and state == {"on": False, "paused": True}, json.dumps({"boards": boards, "reviews": reviews}))
        check("502: the refusals changed nothing: the project's files, its team.json and this computer's device file "
              "are the same bytes, and no route was made",
              project_files(lead["root"]) == files
              and (device_file.read_bytes() if device_file.exists() else b"") == device and not made, str(len(made)))

        # 2. nothing connects: no route of either kind is made, nothing syncs, no looks start, a project kept in a
        #    team says the line under its question and reads nothing else
        transport.OVERRIDE = None
        factories = []
        for route in ("relay", "folder"):
            transport.FACTORIES[route] = lambda dev, data, route=route: factories.append(route)
        got = {}
        for route in ("relay", "folder"):
            try:
                transport.for_team(route, {"id": "x"}, {})
            except team.TeamError as exc:
                got[route] = (str(exc), exc.code)
        data = team_sync.team_on(lead["root"])
        asked_for = team_sync.sync(lead["root"], now=True)
        status = team_sync.status(lead["root"])
        team_sync._THREAD.clear()
        team_sync.start(lambda: [lead["root"]])
        started = team_sync._THREAD.get("thread")
        check("502: no relay and no shared folder route is made while paused, a sync asks for nothing, the looks never "
              "start, and a project in a team says the line and nothing more",
              got == {"relay": (LINE, "paused"), "folder": (LINE, "paused")} and not factories and data
              and asked_for == {"applied": [], "sent": [], "waiting": 0, "offline": False}
              and status == {"paused": True, "message": LINE} and not started, json.dumps(got))
        check("502: Home's answer says the pause for the page's buttons",
              routes.api_cases({}).get("team_paused") is True, "")

        # 3. the agents: the command line's and the MCP server's team commands, each the line and nothing changed
        project = cli_mod.Project(lead["root"], False)
        args = Args(dry_run=False, note="Look at Working together", tool="", name="Ada", words="x" * 5, invite="x",
                    route=None, folder=None, relay_url=None, case=None)
        # the command line's own table of commands, every `team` one of them, through the same dispatch an agent's run takes
        said_cli = {"team " + key[1]: said(lambda run=run: run(project, args))
                    for key, run in sorted(cli_mod.COMMANDS.items(), key=lambda kv: str(kv[0])) if key[0] == "team"}
        off = [name for name, got in said_cli.items() if not got or got[0] != LINE]
        check("502: every `team` command of the command line (people, boards, reviews, offers, requests) is refused with "
              f"the line, {len(said_cli)} of them", not off and len(said_cli) >= 30, ", ".join(off))
        # an agent is let into the project first, as the app's tick does, so the answer is the pause's and not that one
        (lead["root"] / "idiograph-project.json").write_text(json.dumps({
            "name": "Canal towpath walkers", "agents": {"allowed": True, "at": "2026-12-21T09:00:00+00:00"}}),
            encoding="utf-8")
        files = project_files(lead["root"])
        mcp = mcp_server.Server(root=lead["root"].as_posix(), config=str(lead["config"]))
        def given(tool: dict) -> dict:
            """The inputs a tool needs, each required one made up, and the request an agent's write is asked for."""
            schema, out = tool["inputSchema"], {}
            for key in schema.get("required") or []:
                spec = schema["properties"][key]
                out[key] = (spec["enum"][0] if "enum" in spec else ["x"] if spec.get("type") == "array"
                            else True if spec.get("type") == "boolean" else "x")
            if "request" in schema["properties"]:
                out["request"] = "Look at Working together"
            return out

        told = {}
        for name, tool in sorted(mcp.by_name.items()):
            if tuple(tool["command"])[0] != "team":
                continue
            answer = mcp.call(tool, given(tool))
            told[name] = (answer.get("isError") is True,
                          LINE in " ".join(c.get("text", "") for c in answer.get("content") or []))
        check(f"502: each of the MCP server's {len(told)} team tools answers an error that says the line",
              len(told) >= 25 and all(v == (True, True) for v in told.values()), json.dumps(told))
        # an agent's own run (the suite's stand-in for the app off): Join into a folder skips the table, and says the
        # pause's line before it says the join is the app's alone
        agent_changes.ALL_OPS = None
        try:
            into = Args(dry_run=False, note="Join", tool="", name="Ada", words="x" * 5, into=str(scratch / "paused-into"),
                        route=None, folder=None, relay_url=None, case=None)
            said_into = said(lambda: cli_mod.cmd_team_join_into(into))
            tool = mcp.by_name["team_join"]
            answer = mcp.call(tool, dict(given(tool), into=str(scratch / "paused-into")))
            said_mcp = LINE in " ".join(c.get("text", "") for c in answer.get("content") or [])
        finally:
            agent_changes.ALL_OPS = True
        check("502: an agent's `team join --into` and MCP's team_join with into say the pause's line, not that the join is "
              "the app's alone, and make no folder",
              said_into == (LINE, "refused") and said_mcp and not (scratch / "paused-into").exists(), f"{said_into} {said_mcp}")
        check("502: and the agents changed nothing either: the project's files and the device file are the same bytes, "
              "and no route was made",
              project_files(lead["root"]) == files
              and (device_file.read_bytes() if device_file.exists() else b"") == device and not made, "")

        # 4. the page: Settings, Home and the project's page say the line and ask nothing, in the page's own script
        node = shutil.which("node")
        if node:
            ran = subprocess.run([node, str(support.source("tests/areas/a502_team_paused.mjs"))],
                                 capture_output=True, text=True, encoding="utf-8", timeout=30)
            check("502: the page puts the line in Settings' Working together, in Home's place of Join a shared project "
                  "and under a team project's question, takes Invite others away, and offers Stop working together in "
                  "Settings, asking only whether there is a team to leave",
                  ran.returncode == 0 and "Working together pause passed" in ran.stdout, ran.stderr or ran.stdout)
        else:
            support.skip("502: the page's pause", "no node on this machine")

        # 5. leaving still works (idg-5g02), on the member's computer, with no network at all
        book = member["root"] / "P1 - Wren" / "P1 Wren - EN & ES.xlsx"
        team_file = member["root"] / team.FILE

        def mark(op="mark"):
            at(member)
            return routes.api_complete({"workbook": str(book), "op": op})

        (member["root"] / "idiograph-project.json").write_text(json.dumps({
            "name": "Canal towpath walkers", "agents": {"allowed": True, "at": "2026-12-21T09:00:00+00:00"}}),
            encoding="utf-8")
        at(member)
        member_device = Path(team.device_path())
        kept_team = team_file.read_bytes()
        for name in ("relay", "folder"):
            transport.FACTORIES[name] = lambda dev, data, name=name: factories.append(name)
        factories.clear()
        real_connect = socket.socket.connect
        reached = []

        def no_network(sock, address):
            reached.append(address)
            raise OSError("no network")

        def off_command():
            return cli.run(["--root", str(member["root"]), "--config", str(member["config"]), "--json",
                            "team", "on", "--off", "--note", "Leave the team"])

        def off_tool(dry=False):
            server = mcp_server.Server(root=member["root"].as_posix(), config=str(member["config"]))
            answer = server.call(server.by_name["team_on"], {"off": True, "request": "Leave the team", "dry_run": dry})
            return answer.get("isError") is True, " ".join(c.get("text", "") for c in answer.get("content") or [])

        socket.socket.connect = no_network
        try:
            guarded = said(mark)
            check("502: while paused and still in the team, a teammate's participant is read-only on a member's computer",
                  bool(guarded) and guarded[1] == "not_yours", str(guarded))
            before = project_files(member["root"])
            device = member_device.read_bytes()
            dry = call(member, op="off", dry_run=True)
            check("502: leaving's dry run says there is a team to leave, that others are on it, and writes nothing",
                  dry["changes"] == [i18n.t("team.history.off")] and dry["alone"] is False
                  and project_files(member["root"]) == before, str(dry))
            # a real agent's run is refused leaving as ever, as the app's alone, not with the pause's line
            agent_changes.ALL_OPS = None
            try:
                agent_cli = off_command()
                agent_mcp = off_tool()
            finally:
                agent_changes.ALL_OPS = True
            check("502: an agent's `team on --off` is still the app's alone, paused or not, and changes nothing",
                  agent_cli[0] != 0 and i18n.t("agentchanges.only.team") in agent_cli[1] + agent_cli[2]
                  and agent_mcp[0] and i18n.t("agentchanges.only.team") in agent_mcp[1]
                  and project_files(member["root"]) == before, f"{agent_cli} {agent_mcp}")

            surfaces = {"the page's route": lambda: call(member, op="off"),
                        "the command line": lambda: (at(member), off_command()),
                        "the MCP server": lambda: (at(member), off_tool())}
            for surface, leave in surfaces.items():
                team_file.write_bytes(kept_team)
                before = project_files(member["root"])
                got = leave()
                after = project_files(member["root"])
                data = team.read_team(member["root"])
                changed = {name for name in set(before) | set(after) if before.get(name) != after.get(name)}
                left = (data["on"] is False and {**data, "on": True} == json.loads(kept_team)
                        and set(before) <= set(after) and changed <= {team.FILE, "idiograph-history.json"}
                        and member_device.read_bytes() == device)
                check(f"502: leaving from {surface} works while paused: the team off, nothing else of the project or this "
                      "computer changed or deleted", left and said(lambda: call(member, op="show")) == (LINE, "paused"),
                      f"{sorted(changed)} {got}")
                wrote = said(mark)
                check(f"502: after leaving from {surface}, the teammate's participant can be worked on", wrote is None,
                      str(wrote))
                mark("reopen")
            again = call(member, op="off")
            check("502: leaving twice changes nothing", again["changes"] == [], str(again["changes"]))
            check("502: and leaving made no route and reached for no network", not factories and not reached,
                  f"{factories} {reached}")
        finally:
            socket.socket.connect = real_connect

        # 6. lifted again, the same call works as before: one switch brings it back
        transport.PAUSED = False
        transport.OVERRIDE = loopback
        at(lead)
        back = routes.api_team({"op": "show", "root": root})
        check("502: with the switch off again the same op answers as it did, the team still there", back["team"]["on"], "")
    finally:
        (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE, transport.PAUSED,
         threads, factories_kept) = kept
        team_sync._THREAD.clear()
        team_sync._THREAD.update(threads)
        transport.FACTORIES.clear()
        transport.FACTORIES.update(factories_kept)
        agent_changes.ALL_OPS = all_ops
