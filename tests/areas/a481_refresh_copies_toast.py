"""Area 481. The save line's Refresh copies: when a save's new statement could not be added to a copy, the line says so
without naming an agent's op and carries a Refresh copies button, which runs the copy refresh for that participant and
says what it did (agentonly, 14 December 2026, idg-b9u)."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from . import support
from .a465_archive import make_project
from .support import check, skip


def free_port() -> int:
    for port in range(9530, 9540):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9530 to 9539")


def drive(base: Path, root: Path, cfg: Path, node: str, chrome: Path, shot: Path) -> dict:
    home = base / "home"
    (home / "Documents").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    with (base / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([support.sys.executable, str(support.source("server.py")),
                                   "--port", str(port), "--no-browser", "--root", str(root), "--config", str(cfg)],
                                  env=env, stdout=log, stderr=log)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(url, timeout=2):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("refresh-copies server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("refresh-copies server never opened")
            driver = support.source("tests/areas/a481_refresh_copies_toast.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome), str(root / "idiograph-gets.json"), str(shot)],
                                      timeout=200)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    try:
        return json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"unreadable": (ran.stdout + ran.stderr)[-1000:], "errors": ["no report"]}


def test_refresh_copies_toast(scratch: Path):
    print("\n481. Refresh copies on the save line: a copy that could not take a new statement says so with no agent's op "
          "named, and the button brings the participant's copies in line and says what it did (agentonly, idg-b9u)")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("481: the Refresh copies button in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "refresh-copies-481"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    shot = base / "refresh-copies-toast.png"
    report = drive(base, root, cfg, node, chrome, shot)
    if "unreadable" in report:
        check("481: the driver reports its results", False, report["unreadable"])
        return
    check("481: the browser finished without errors",
          report.get("finished") and not report.get("errors"), str(report.get("failure") or report.get("hung") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("481: " + item["name"], item["ok"], str(item["seen"])[:700])
    # the route never says the copies are whole while one is blocked on keys the workbook lost, and says what was done
    # as well as what is blocked; and the command line names the op, since an agent has no button
    import i18n
    import idiograph_cli
    import idiograph_routes as routes
    from contextlib import nullcontext
    keep_fns = (routes.refresh_copies, routes.case_path, routes.project_root, routes.writing)
    was_config = server_mod.CONFIG_PATH
    try:
        server_mod.CONFIG_PATH = Path(cfg)
        routes.case_path, routes.project_root = (lambda p: Path(p)), (lambda p: None)
        routes.writing = lambda *a, **k: nullcontext()
        routes.refresh_copies = lambda path: {"pets": False, "failed": [], "copies": {"gets": {"added": [], "rekey": ["ES3"]}}}
        blocked = routes.api_copies_refresh({"path": "x"})
        routes.refresh_copies = lambda path: {"pets": False, "failed": [], "copies": {
            "gets": {"added": [{"keys": ["ES9"]}]}, "lpets": {"added": [], "rekey": ["ES3"]}}}
        partial = routes.api_copies_refresh({"path": "x"})
        routes.refresh_copies = lambda path: {"pets": False, "failed": [], "copies": {"gets": {"added": []}}}
        whole = routes.api_copies_refresh({"path": "x"})
    finally:
        routes.refresh_copies, routes.case_path, routes.project_root, routes.writing = keep_fns
    check("481: a copy blocked on keys the workbook lost is never reported as holding every statement",
          "already hold" not in blocked["said"] and blocked["notice"] and "no longer" in blocked["notice"][0], str(blocked))
    check("481: a refresh that added a statement and left a copy blocked says both",
          partial["said"].startswith("Refreshed the copies: 1 statement added.") and partial["notice"], str(partial))
    check("481: copies that all hold the statements are said to", "already hold every statement" in whole["said"]
          and not whole["notice"], str(whole))
    hint = idiograph_cli.followed_copy_lines({"unadded": ["gets"], "failed": ["x"]}, False, "P1 - Ada")
    check("481: the command line's output names copies refresh for the case when a copy could not take the statement",
          any("copies refresh --case \"P1 - Ada\"" in line for line in hint) and
          not idiograph_cli.followed_copy_lines({"failed": []}, False, "P1 - Ada"), str(hint))
    server_mod.CONFIG_PATH = was_config
    keep = os.environ.get("IDIOGRAPH_A481_SHOT")
    if keep and shot.is_file():
        Path(keep).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(shot, keep)
