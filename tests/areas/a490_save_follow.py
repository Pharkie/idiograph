"""Area 490. Three follow-ups to the save fixes on the statements tab: the card that holds their words is not put away unasked,
the moved statement is never written here again, and Assign's and Trim's restore stop over a refused save (savefollow, 16 December 2026)."""
from __future__ import annotations

import json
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
    for port in range(9700, 9710):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9700 to 9709")


def drive(base: Path, root: Path, cfg: Path, node: str, chrome: Path) -> dict:
    home = base / "home"
    (home / "Documents").mkdir(parents=True, exist_ok=True)
    env = dict(support.os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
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
                        raise RuntimeError("savefollow server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("savefollow server never opened")
            driver = support.source("tests/areas/a490_save_follow.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome)], timeout=200)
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


def test_save_follow(scratch: Path):
    print("\n490. Save follow-ups: the card holding their words stays through a move, an Undo and a refused save, Next says why it stays, "
          "the moved statement is found by its quote and never written again, and Assign's and Trim's restore stop over a refused save "
          "(idg-pj8, idg-r8n, idg-c8o)")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("490: the statements tab in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "savefollow-490"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    # Match the shipped demo's interviewer so Juno's adjacent turns are recognised.
    cfg.write_text(json.dumps(dict(json.loads(cfg.read_text(encoding="utf-8")), interviewer="Adam")), encoding="utf-8")
    report = drive(base, root, cfg, node, chrome)
    if "unreadable" in report:
        check("490: the driver reports its results", False, report["unreadable"])
        return
    check("490: the browser finished without errors", report.get("finished") and not report.get("errors"),
          str(report.get("step") or report.get("failure") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("490: " + item["name"], item["ok"], str(item["seen"])[:700])
