"""Area 482. The Table view's Unplaced and Set aside toggles on the status bar, Export and Print starting from them, the
Include wording without "statements", and the count after each placing taken away by a tick in Configure view on the
statements tab and on the boards (tabletoggles, 14 December 2026, idg-iv4, idg-6e0)."""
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
    for port in range(9560, 9570):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9560 to 9569")


def drive(base: Path, root: Path, cfg: Path, node: str, chrome: Path, shots: Path) -> dict:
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
                        raise RuntimeError("table-toggles server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("table-toggles server never opened")
            driver = support.source("tests/areas/a482_table_toggles.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome), str(shots)],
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


def test_table_toggles(scratch: Path):
    print("\n482. Table view's Unplaced and Set aside toggles, Export and Print starting from them, Include without "
          "'statements', and the count's tick in Configure view (tabletoggles, idg-iv4, idg-6e0)")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("482: the toggles in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "table-toggles-482"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    shots = base / "shots"
    shots.mkdir(parents=True, exist_ok=True)
    report = drive(base, root, cfg, node, chrome, shots)
    if "unreadable" in report:
        check("482: the driver reports its results", False, report["unreadable"])
        return
    check("482: the browser finished without errors",
          report.get("finished") and not report.get("errors"),
          str(report.get("failure") or report.get("step") or report.get("errors") or report)[:1000])
    for item in report.get("checks", []):
        check("482: " + item["name"], item["ok"], str(item["seen"])[:700])
    # the keys are on by default, kept, and read back as the page sends them
    defaults = server_mod.defaults()
    check("482: the four keys are on on a new install", all(defaults.get(k) is True for k in
          ("table_unplaced", "table_binned", "es_count", "board_count")), str({k: defaults.get(k) for k in ("table_unplaced",)}))
    was = server_mod.CONFIG_PATH
    try:
        server_mod.CONFIG_PATH = Path(cfg)
        server_mod.api_settings({"table_binned": False, "es_count": False})
        saved = json.loads(Path(cfg).read_text(encoding="utf-8"))
        again = server_mod.config()
        server_mod.api_settings({"table_binned": True, "es_count": True})
    finally:
        server_mod.CONFIG_PATH = was
    check("482: a toggle and a tick are kept in the settings and read again",
          saved.get("table_binned") is False and saved.get("es_count") is False and again["table_binned"] is False
          and again["es_count"] is False and again["table_unplaced"] is True, str(saved)[:300])
    keep = os.environ.get("IDIOGRAPH_A482_SHOTS")
    if keep:
        Path(keep).mkdir(parents=True, exist_ok=True)
        for f in shots.glob("*.png"):
            shutil.copy2(f, Path(keep) / f.name)
