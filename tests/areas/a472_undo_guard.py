"""Area 472. Undo never writes one passage's fields over another: with the save of the passage in front refused, Undo of an entry on another passage writes nothing there and leaves the words typed (undoguard, 14 December 2026, idg-b43)."""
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
    for port in range(9200, 9220):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9200 to 9219")


def drive(base: Path, root: Path, cfg: Path, node: str, chrome: Path) -> dict:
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
                        raise RuntimeError("undoguard server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("undoguard server never opened")
            driver = support.source("tests/areas/a472_undo_guard.mjs")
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


def test_undo_guard(scratch: Path):
    print("\n472. Undo guard: with the save of the passage in front refused, Undo of an entry on another passage writes nothing there and keeps the words typed (undoguard, idg-b43)")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("472: Undo across passages in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "undoguard-472"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    report = drive(base, root, cfg, node, chrome)
    if "unreadable" in report:
        check("472: the driver reports its results", False, report["unreadable"])
        return
    check("472: the browser finished without errors",
          report.get("finished") and not report.get("errors"), str(report.get("failure") or report.get("hung") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("472: " + item["name"], item["ok"], str(item["seen"])[:700])
