"""CI smoke test of the documented source launchers, before the runner installs test dependencies."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check_launch(folder: Path, upgrade: bool) -> None:
    folder.mkdir(parents=True)
    launcher = "run.bat" if os.name == "nt" else "run.sh"
    python = folder / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python3")
    for name in (launcher, "requirements.txt", "server.py"):
        shutil.copy2(ROOT / name, folder / name)
    # The real server shim imports boot and the app from the checkout. Its --help exits before serving.
    env = dict(os.environ, PYTHONPATH=str(ROOT), PY_PYTHON3="3.11")
    if upgrade:
        subprocess.run([sys.executable, "-m", "venv", folder / ".venv"], check=True)
        old = [p for p in (folder / "requirements.txt").read_text(encoding="utf-8").splitlines()
               if p and not p.startswith(("#", "typst=="))]
        subprocess.run([python, "-m", "pip", "install", "--disable-pip-version-check", "-q", *old], check=True)
    subprocess.run([str(folder / launcher), "--help"], cwd=folder, env=env, stdin=subprocess.DEVNULL, check=True)
    # The export area normally skips when Typst is absent. Make that an error in this environment.
    subprocess.run([python, "-c", "import typst"], check=True)
    subprocess.run([python, "tests/test_idiograph.py", "--area", "367"], cwd=ROOT, check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        for upgrade in (False, True):
            # The launcher also looks two levels up for a shared development environment.
            check_launch(Path(tmp) / "Downloads" / ("Old copy" if upgrade else "Fresh copy"), upgrade)
