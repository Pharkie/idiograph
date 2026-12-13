"""Area 466. The board menu on real PETs and GETs boards in a disposable copy of the demo."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from . import support
from .a465_archive import free_port, make_project
from .support import check, skip


def test_board_menu(scratch: Path):
    print("\n466. Board menu, editing, Primary, Archive and History on PETs and GETs")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("466: board menu in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "board-menu-466"
    root, cfg = make_project(base, server_mod)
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
                        raise RuntimeError("board menu server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("board menu server never opened")
            driver = support.source("tests/areas/a466_board_menu.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome)], timeout=200)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    try:
        report = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("466: the board menu driver reports its results", False, (ran.stdout + ran.stderr)[-1000:])
        return
    check("466: the browser finished both boards without errors",
          ran.returncode == 0 and report.get("finished") and not report.get("errors"),
          str(report.get("step") or report.get("failure") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("466: " + item["name"], item["ok"], str(item["seen"])[:700])
