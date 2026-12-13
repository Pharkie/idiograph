"""Area 467. The board toolbar fills its width before the dots, and the stack menu names the others (toolbar, 13 December 2026)."""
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


def test_toolbar_fill(scratch: Path):
    print("\n467. Board toolbar: as many buttons as fit stay on the bar, the rest under the dots; stack menu words (idg-9de, idg-ij1)")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("467: the toolbar in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "toolbar-467"
    root, cfg = make_project(base, server_mod)
    home = base / "home"
    (home / "Documents").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    shots = os.environ.get("TOOLBAR_SHOTS", "")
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
                        raise RuntimeError("toolbar server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("toolbar server never opened")
            driver = support.source("tests/areas/a467_toolbar_fill.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome)] + ([shots] if shots else []), timeout=200)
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
        check("467: the toolbar driver reports its results", False, (ran.stdout + ran.stderr)[-1000:])
        return
    check("467: the browser finished without errors",
          ran.returncode == 0 and report.get("finished") and not report.get("errors"),
          str(report.get("step") or report.get("failure") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("467: " + item["name"], item["ok"], str(item["seen"])[:700])
