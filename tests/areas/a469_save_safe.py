"""Area 469. What is typed or moved on a board or in a statement is saved when the window goes and while a save is on its way (savesafe, 13 December 2026)."""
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
    for port in range(9160, 9180):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9160 to 9179")


def make_allotment(base: Path, server_mod) -> tuple[Path, Path]:
    """One participant of the longitudinal demo in a disposable project, as area 419 makes it."""
    shutil.rmtree(base, ignore_errors=True)
    root = base / "Allotment"
    (root / "Arlo" / "Working").mkdir(parents=True)
    lipa = support.source("demo/lipa")
    held = json.loads((lipa / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
    held["agents"] = {"allowed": True, "at": "2026-12-13T09:00:00+00:00"}
    (root / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
    shutil.copy2(lipa / "pristine" / "Arlo - EN & ES.xlsx", root / "Arlo" / "Arlo - EN & ES.xlsx")
    for one in sorted((lipa / "pristine" / "Working").glob("Arlo - EN & ES.*")):
        shutil.copy2(one, root / "Arlo" / "Working" / one.name)
    shutil.copy2(lipa / "pristine" / "idiograph-lgets.json", root / "idiograph-lgets.json")
    cfg = base / "config.json"
    cfg.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Adam", "corpus": "", "gravity_reference": "",
                               "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    return root, cfg


def drive(base: Path, root: Path, cfg: Path, mode: str, node: str, chrome: Path) -> dict:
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
                        raise RuntimeError("savesafe server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("savesafe server never opened")
            driver = support.source("tests/areas/a469_save_safe.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome), mode], timeout=200)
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


def test_save_safe(scratch: Path):
    print("\n469. Save safe: a board's acts and a statement's words survive the window going, a refused save and typing during a save (idg-9j0, idg-vdc)")
    import server as server_mod

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("469: saving on close in a real browser", "no node or Chromium browser on this computer")
        return
    base = scratch / "savesafe-469"
    shutil.rmtree(base, ignore_errors=True)
    dogs, allotment = (lambda b: make_project(b, server_mod)), (lambda b: make_allotment(b, server_mod))
    for mode, make in (("dogs", dogs), ("big", dogs), ("words", dogs), ("lipa", allotment), ("lpets", allotment)):
        one = base / mode
        root, cfg = make(one)
        report = drive(one, root, cfg, mode, node, chrome)
        if "unreadable" in report:
            check(f"469: the {mode} driver reports its results", False, report["unreadable"])
            continue
        check(f"469: the {mode} browser finished without errors",
              report.get("finished") and not report.get("errors"), str(report.get("step") or report.get("failure") or report.get("errors"))[:1000])
        for item in report.get("checks", []):
            check("469: " + item["name"], item["ok"], str(item["seen"])[:700])
