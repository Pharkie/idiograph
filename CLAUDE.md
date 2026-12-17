# Idiograph

Idiograph is an app for Interpretative Phenomenological Analysis and reflexive thematic analysis. The README says what it does and how to run it from source. Sift and Trace are early apps of their own in the same codebase, for the maintainer alone, each in `apps/<app>/`.

## Where things are

The app is this folder: `server.py` and its modules, `family/` (what the three apps share) and `apps/<app>/` (each app's own), found through `boot.py` (docs/internals.md, The family's folders), `static/` (the page), the suite in `tests/` (`tests/test_idiograph.py`, its areas in `tests/areas/`), `docs/` (manual, internals, agents, design), `packaging/` (the Mac, Windows and Tauri builds and the releases), the demo participants in `demo/`.

The suite's fixture is the demo, so it runs on any machine. The checks on the maintainer's own study data read a local gate file (`docs/internals.md`, "The local gate file") and skip where there is none.

## Rules

The venv is `.venv` at the root (openpyxl, lxml, pytest). Call its python by its path. Never write a symlink or a wrapper script to it.

`./verify` is the gate. Read its last stdout line, never the exit code: `VERIFY: GREEN merge=yes mode=full sha=<sha> tree=<state> snap=<tree>`. `./verify --fast` takes seconds. While building, run the areas a change touches, `.venv/bin/python tests/test_idiograph.py --changed`, and leave the full suite to the gate. The suite's runner and the full `./verify` (so `./land`) queue themselves on the shared Mac through `~/.claude/bin/queue` (points: light 1, medium 2, heavy 4), the full gate as a heavy run that waits its turn before it takes any lock, so run them bare and never wrap them again.

Claude and Codex share the checkout. From clean main run `./land /path/to/reviewed.patch -m "<msg>"` with the patch outside tracked files. It holds `.verify/landing.lock` through the full gate, `./commit` and a push of the verified commit to origin/main. Read the last line for `LAND: GREEN`. If busy, leave the holder's checkout alone. A failed gate reverses unchanged patch paths. If those files changed, inspect the checkout. A failed push leaves the local commit intact. Compare with origin/main before retrying the push.

For a standalone commit after a GREEN full gate, use `./commit -m "<msg>" -- <paths>`. It also takes the landing lock. Let the command manage the lock.

No participant's real name and no case folder's second name in anything tracked (the gate checks both). Idiograph's data is changed only through its own API (the app, the command line and the MCP server, `docs/agents.md`), never by editing its files.

A maintainer's own notes go in `CLAUDE.local.md`, which git ignores.
