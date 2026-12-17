"""Area 496: an agent's draft in Working together shows as the agent's on the screen's draft rows (agentdraft, 17 December
2026, bead idg-gdp).

A reviewer, or an agent for them, drafts comments and suggestions on a participant they do not own, kept on their computer
until Send review. The record already kept which agent wrote a draft (`tool`, written with it, kept by an edit that is an
agent's, sent with the review so the owner reads "Curt (Claude Code)"), but the screen's draft rows read "You" and "Your
wording" for every draft. Now the review's state gives each draft row and each of their own suggestions `tool`, and the
page's `rvwDraftHtml` names the agent in bold in place of You, the way Project history's By an agent names one.

What is checked, with two scratch installs as areas 343 and 475 run them (Adam's and Curt's, joined as one team over the
loopback transport): an agent's draft comment and draft suggestion through the command line and through MCP carry the
agent in the state, a person's own draft and a draft written before the mark carry none; the page's real rows, drawn in
headless Chrome with the page's own stylesheets at 1280 and 720, say the agent's name in place of You and Your wording and
the person's say You and Your wording as before; an agent's words over a person's draft mark it and a person's words over an
agent's draft clear it; undoing the agent's run takes its drafts away and leaves the person's; and Send review carries the
mark to the owner. The fixture is invented: the demo's three dog owners, copied for each install."""
from __future__ import annotations

import html as html_mod
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import support
from .support import DEMO_SHIPPED, check, skip

ASKED = "Draft a comment for Adam."
ROW_FNS = ("rvwHead", "rvwSuggestHead", "rvwDraftHtml")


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
        "name": "Living with a dog", "agents": {"allowed": True, "at": "2026-12-17T09:00:00+00:00"}}), encoding="utf-8")


def rows_doc(drafts: list, suggested: list, heading: str = "", box: str = "") -> str | None:
    """The page's draft rows as the tray's list draws them: the real stylesheets, the page's `esc`, the catalogue and the
    real `rvwHead`, `rvwSuggestHead` and `rvwDraftHtml`, one note for each draft and each wording, in `#wt-tray-list`.
    `box` names a draft id to draw dashed (the shots); the rows' text is dumped into `#out` as JSON."""
    review = support.text("apps/idiograph/static/review.js")
    parts = []
    for name in ROW_FNS:
        found = re.search(rf"^function {name}\(.*?\n\}}\n", review, re.S | re.M)
        if not found:
            return None
        parts.append(found.group(0))
    css = "\n".join(support.text(p) for p in ("family/static/tokens.css", "family/static/style.css", "family/static/frame.css",
                                              "apps/idiograph/static/distil.css", "apps/idiograph/static/themes.css",
                                              "apps/idiograph/static/review.css"))
    shell = support.text("family/static/shell.js")
    helpers = "\n".join(re.search(rf"^const {n} = .*?;\n", shell, re.S | re.M).group(0) for n in ("esc", "escAttr"))
    run = ("const RVW = { edit: null };\n" + helpers + "\n" + "\n".join(parts) + "\n"
           f"const D = {json.dumps(drafts)}; const S = {json.dumps(suggested)}; const BOX = {json.dumps(box)};\n"
           "document.addEventListener('DOMContentLoaded', () => {\n"
           "  const list = document.getElementById('wt-tray-list');\n"
           "  list.innerHTML = D.map((d) => rvwDraftHtml(d, false, true)).join('') + S.map((s) => rvwDraftHtml(s, true, true)).join('');\n"
           "  if (BOX) { const n = list.querySelector('[data-draft=\"' + BOX + '\"]'); if (n) n.style.outline = '2px dashed #b3261e'; "
           "if (n) n.style.outlineOffset = '3px'; }\n"
           "  const out = [...list.querySelectorAll('.wt-note')].map((n) => ({ id: n.dataset.draft, by: (n.querySelector('.wt-said b') || {}).textContent || '',"
           " text: n.textContent, weight: n.querySelector('.wt-said b') ? getComputedStyle(n.querySelector('.wt-said b')).fontWeight : '' }));\n"
           "  document.getElementById('out').textContent = JSON.stringify(out);\n"
           "});\n")
    head = f"<h2 style=\"font:600 15px system-ui;margin:8px 12px\">{html_mod.escape(heading)}</h2>" if heading else ""
    return ("<!doctype html><html><head><meta charset=\"utf-8\"><style>" + css + "body{margin:0;padding:12px;background:var(--paper)}"
            "</style></head><body>" + head + "<section class=\"wt-tray-list\" id=\"wt-tray-list\" style=\"position:static;max-height:none;overflow:visible\"></section>"
            "<pre id=\"out\" hidden>none</pre><script>" + support.i18n_js("idiograph") + run + "</script></body></html>")


def chrome_rows(doc: str, width: int, tmp: Path, shot: Path | None = None, height: int = 800) -> list:
    exe = support.browser()
    file = tmp / f"rows-{width}.html"
    file.write_text(doc, encoding="utf-8")
    cmd = [str(exe), "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
           "--disable-background-networking", "--password-store=basic", "--use-mock-keychain",
           f"--user-data-dir={tmp / f'profile-{width}-{bool(shot)}'}", f"--window-size={width},{height}",
           "--force-device-scale-factor=1", "--virtual-time-budget=3000"]
    if shot:
        support.run_browser(cmd + [f"--screenshot={shot}", file.as_uri()])
        return []
    try:
        dumped = support.run_browser(cmd + ["--dump-dom", file.as_uri()]).stdout
    except (OSError, subprocess.TimeoutExpired) as err:
        dumped = str(err)
    said = dumped.split('<pre id="out" hidden="">', 1)[1].split("</pre>", 1)[0] if '<pre id="out" hidden="">' in dumped else ""
    try:
        return json.loads(html_mod.unescape(said))
    except ValueError:
        return []


def test_agent_draft(scratch: Path):
    print("\n496. An agent's draft in Working together shows as the agent's on the screen's draft rows, through the command "
          "line and MCP, and the mark follows the words (agentdraft)")
    import agent_changes
    import cli
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import team
    import team_sync
    import themes
    import transport
    import idiograph_cli as icli

    base = scratch / "team-496"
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

    def run(who, *args):
        at(who)
        code, out, err = cli.run(["--config", str(homes[who]["config"]), "--root", str(homes[who]["root"]), "--json", *args])
        got = json.loads(out) if out.strip() else {}
        return code, support.plain(got), err + (json.dumps(got.get("error", "")) if code != 0 else "")

    def state(who="curt"):
        return page(who, {"op": "state", "case": "Juno"})

    def by_text(rows, text, key="text"):
        return next((r for r in rows if r.get(key) == text), {})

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
        at("curt")
        rows, _ = icli.turns_of(homes["curt"]["book"], "Initial")
        usable = [t for t in rows if t["statements"] and t["name"] != "Adam"]
        turn = next(t for t in usable if len(t["statements"]) >= 2)
        other = next(t for t in usable if t["row"] != turn["row"])
        row = turn["row"]
        words = turn["statements"][:2] + other["statements"][:1]
        keys = [themes.card_key("Initial", row, 0), themes.card_key("Initial", row, 1), themes.card_key("Initial", other["row"], 0)]
        on = lambda i: ["--on", "statement", "--key", keys[i], "--words", words[i]]
        page_on = lambda i: {"kind": "statement", "key": keys[i], "words": words[i], "time": turn["time"]}

        # 1. undoing an agent's run takes its drafts away, a person's draft beside them stays
        mine = page("curt", {"op": "comment", "case": "Juno", "text": "My own first thought", "on": page_on(0)})
        n_rec = len(agent_changes.read(C))
        code, a0, err = run("curt", "team", "comment", "Juno", *on(1), "--text", "Aider's thought", "--note", ASKED, "--tool", "Aider")
        code_s, s0, err_s = run("curt", "team", "suggest", "Juno", *on(1), "--text", "Aider's wording", "--note", ASKED, "--tool", "Aider")
        runs = [e for e in agent_changes.read(C)[n_rec:] if e.get("op") in ("team comment", "team suggest")]
        st = state()
        marked = {d["text"]: d.get("tool") for d in st["drafts"]}
        check("496: an agent's draft comment and draft suggestion through the command line carry the agent in the state, the "
              "person's own carries none",
              code == 0 and code_s == 0 and marked.get("Aider's thought") == "Aider" and marked.get("My own first thought") == ""
              and [s.get("tool") for s in st["suggested"]] == ["Aider"], err + err_s + json.dumps([st["drafts"], st["suggested"]])[:500])
        code_u, u, err_u = run("curt", "agents", "undo-run", runs[-1]["run"] if runs else "none", "--note", "Undo the drafts")
        st = state()
        check("496: undoing the agent's run takes its drafts away and leaves the person's",
              code_u == 0 and [d["text"] for d in st["drafts"]] == ["My own first thought"] and not st["suggested"],
              err_u + json.dumps([st["drafts"], st["suggested"]])[:400])

        # 2. an agent's draft and wording through the command line and through MCP, and a person's wording, side by side
        code, a1, err = run("curt", "team", "comment", "Juno", *on(1), "--text", "The agent's reading", "--note", ASKED,
                            "--tool", "Claude Code")
        code_s, s1, err_s = run("curt", "team", "suggest", "Juno", *on(0), "--text", "The agent's wording of the first",
                                "--note", ASKED, "--tool", "Claude Code")
        at("curt")
        mcp = mcp_server.Server(root=str(C), config=str(homes["curt"]["config"]))
        mcp.client = "Gemini"
        via = mcp.call(mcp.by_name["team_comment"], {"on": "statement", "at": keys[2], "words": words[2], "case": "Juno",
                                                     "text": "Gemini's reading", "request": ASKED})
        via_s = mcp.call(mcp.by_name["team_suggest"], {"on": "statement", "at": keys[2], "words": words[2], "case": "Juno",
                                                       "text": "Gemini's wording of the third", "request": ASKED})
        own_s = page("curt", {"op": "suggest", "case": "Juno", "text": "My own wording of the second", "on": page_on(1)})
        st = state()
        tools = {d["text"]: d["tool"] for d in st["drafts"]}
        wording = {s["suggested"]: s["tool"] for s in st["suggested"]}
        check("496: an agent's draft comment and draft suggestion through MCP carry the client's name, a person's wording none, "
              "and the rows keep their ids",
              code == 0 and code_s == 0 and not via.get("isError") and not via_s.get("isError")
              and tools == {"My own first thought": "", "The agent's reading": "Claude Code", "Gemini's reading": "Gemini"}
              and wording == {"The agent's wording of the first": "Claude Code", "Gemini's wording of the third": "Gemini",
                              "My own wording of the second": ""} and a1.get("id") and own_s.get("id"),
              json.dumps([tools, wording, via, via_s])[:600])

        # 3. the page's own rows, in headless Chrome with the page's stylesheets, at 1280 and 720
        exe = support.browser()
        if exe is None:
            skip("496: the page's draft rows name the agent", "no Chrome, Chromium, Brave or Edge on this computer")
        else:
            legacy = {k: v for k, v in dict(by_text(st["drafts"], "My own first thought")).items() if k != "tool"}
            legacy = dict(legacy, id="legacy", text="A draft written before the mark")
            doc = rows_doc(st["drafts"] + [legacy], st["suggested"])
            check("496: the page's row functions are found in review.js", doc is not None)
            if doc:
                with tempfile.TemporaryDirectory(prefix="idiograph-496-") as tmp:
                    for width in (1280, 720):
                        got = chrome_rows(doc, width, Path(tmp))
                        who = {r["id"]: r["by"].rstrip(":") for r in got}
                        ids = {d["text"]: d["id"] for d in st["drafts"]}
                        sids = {s["suggested"]: s["id"] for s in st["suggested"]}
                        check(f"496: at {width}, the rows say the agent's name in bold in place of You and Your wording, and a "
                              "person's own draft and one written before the mark say You and Your wording as before",
                              who.get(ids["The agent's reading"]) == "Claude Code" and who.get(ids["Gemini's reading"]) == "Gemini"
                              and who.get(ids["My own first thought"]) == "You" and who.get("legacy") == "You"
                              and who.get(sids["The agent's wording of the first"]) == "Claude Code's wording"
                              and who.get(sids["Gemini's wording of the third"]) == "Gemini's wording"
                              and who.get(sids["My own wording of the second"]) == "Your wording"
                              and all(r["weight"] in ("600", "bold") for r in got), json.dumps(got)[:700])

        # 4. the mark follows the words: an agent's words over their draft mark it, theirs over an agent's draft clear it
        run("curt", "team", "draft-edit", mine["id"], "--text", "The agent's rewording", "--note", "Reword it", "--tool", "Codex")
        page("curt", {"op": "draft_edit", "case": "Juno", "draft": a1["id"], "text": "Their own words instead"})
        tools = {d["id"]: d["tool"] for d in state()["drafts"]}
        check("496: an agent's words over a person's draft mark it with the agent, and a person's words over an agent's draft "
              "clear the mark, since Send review sends the mark with the words",
              tools[mine["id"]] == "Codex" and tools[a1["id"]] == "", json.dumps(tools))

        # 4b. a Save with the same words, or a change of a wording's reason alone, leaves the agent's name
        gem = support.plain(via.get("structuredContent") or {}).get("id")
        page("curt", {"op": "draft_edit", "case": "Juno", "draft": gem, "text": "Gemini's reading"})
        page("curt", {"op": "draft_edit", "case": "Juno", "draft": s1["id"], "text": "The agent's wording of the first",
                      "reason": "Because the dog is there."})
        page("curt", {"op": "draft_edit", "case": "Juno", "draft": s1["id"], "reason": "Reason alone."})
        st = state()
        check("496: a Save with the same words, and a change of a wording's reason alone, keep the agent's name",
              {d["id"]: d["tool"] for d in st["drafts"]}[gem] == "Gemini"
              and {x["id"]: x["tool"] for x in st["suggested"]}[s1["id"]] == "Claude Code", json.dumps(st["suggested"])[:400])

        # 5. Send review carries the mark to the owner: the agent's comment reads "Curt (Gemini)", the person's "Curt"
        run("curt", "team", "review-send", "Juno", "--note", ASKED, "--tool", "Claude Code")
        sync("curt")
        sync("adam")
        seen = page("adam", {"op": "state", "case": "Juno"})
        said = [c["by"] for th in seen["threads"] for c in th["comments"]]
        offered = [s["by"] for r in seen["reviews"] for s in r["suggestions"]]
        check("496: Send review carries the agent's mark to the owner, who reads the comment and the wording as the agent's "
              "with their teammate's name, and the person's own as plain",
              "Curt (Gemini)" in said and "Curt (Codex)" in said and "Curt" in said and "Curt (Claude Code)" in offered
              and "Curt (Gemini)" in offered and "Curt" in offered, json.dumps([said, offered]))

        # 6. a teammate's sent suggestion reaches the owner's agent with no plain `tool`: it came over the relay and only
        # `by`, marked untrusted, carries it, in `team review` and in MCP's team_review
        at("adam")
        code_r, out_r, err_r = cli.run(["--config", str(homes["adam"]["config"]), "--root", str(A), "--json", "team", "review"])
        raw = json.loads(out_r) if out_r.strip() else {}
        am = mcp_server.Server(root=str(A), config=str(homes["adam"]["config"]))
        mraw = am.call(am.by_name["team_review"], {}).get("structuredContent") or {}
        sent = [x for r in raw.get("reviews", []) for x in r.get("suggestions", [])]
        sent_m = [x for r in mraw.get("reviews", []) for x in r.get("suggestions", [])]
        check("496: a teammate's sent suggestion has no `tool` in `team review` or MCP's team_review, only `by`, marked",
              code_r == 0 and sent and sent_m and all("tool" not in x for x in sent + sent_m)
              and all(isinstance(x["by"], dict) for x in sent + sent_m), err_r + json.dumps(sent)[:400])
    finally:
        (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, team.DEVICE_PATH,
         transport.OVERRIDE, _env, agent_changes.ALL_OPS) = kept
        if env is not None:
            os.environ[transport.ENV] = env
