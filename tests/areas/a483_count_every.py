"""Area 483. How often each count shows, Every 1, 5 or 10 in Configure view under the count's tick, on the boards ("N left")
and on the statements tab ("12 / 40"), its keys, its buttons greyed with the tick off, kept across a reload, and the marks
the count shows at, the last line, Halfway, Last one and the confetti left as they were (countevery, 15 December 2026,
idg-0kv3)."""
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
    for port in range(9570, 9580):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9570 to 9579")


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
                        raise RuntimeError("count-every server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("count-every server never opened")
            driver = support.source("tests/areas/a483_count_every.mjs")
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


def test_count_every(scratch: Path):
    print("\n483. Every 1, 5 or 10 under the count's tick in Configure view, on the boards and the statements tab "
          "(countevery, idg-0kv3)")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("483: the count's rows in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "count-every-483"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    shots = base / "shots"
    shots.mkdir(parents=True, exist_ok=True)
    report = drive(base, root, cfg, node, chrome, shots)
    if "unreadable" in report:
        check("483: the driver reports its results", False, report["unreadable"])
        return
    check("483: the browser finished without errors",
          report.get("finished") and not report.get("errors"), str(report.get("failure") or report.get("hung") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("483: " + item["name"], item["ok"], str(item["seen"])[:700])
    defaults = server_mod.defaults()
    check("483: both keys are 5 on a new install", defaults.get("es_count_every") == 5 and defaults.get("board_count_every") == 5,
          str({k: defaults.get(k) for k in ("es_count_every", "board_count_every")}))
    was = server_mod.CONFIG_PATH
    try:
        server_mod.CONFIG_PATH = Path(cfg)
        server_mod.api_settings({"es_count_every": 10, "board_count_every": 1})
        saved = json.loads(Path(cfg).read_text(encoding="utf-8"))
        again = server_mod.config()
        server_mod.api_settings({"es_count_every": 7, "board_count_every": "5"})
        odd = server_mod.config()
        server_mod.api_settings({"es_count_every": 5, "board_count_every": 5})
    finally:
        server_mod.CONFIG_PATH = was
    check("483: 1, 5 and 10 are kept and read again", saved.get("es_count_every") == 10 and saved.get("board_count_every") == 1
          and again["es_count_every"] == 10 and again["board_count_every"] == 1, str(saved)[:300])
    check("483: anything but 1, 5 or 10 reads as 5", odd["es_count_every"] == 5 and odd["board_count_every"] == 5, str(odd)[:200])
    keep = os.environ.get("IDIOGRAPH_A483_SHOTS")
    if keep:
        Path(keep).mkdir(parents=True, exist_ok=True)
        for f in shots.glob("*.png"):
            shutil.copy2(f, Path(keep) / f.name)
