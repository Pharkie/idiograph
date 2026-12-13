"""Area 460: a write that merges a passage's two pairs into one keeps the surviving card in place (mergekeep, 13
December 2026)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .support import check
from . import support


def test_merge_keeps(scratch: Path):
    print("\n460. A write that merges a passage's two pairs into one keeps the first pair's card where it was")
    import agent_changes
    import agent_log
    import cli
    import server as server_mod
    import themes

    base = scratch / "merge-keeps-460"
    shutil.rmtree(base, ignore_errors=True)
    root = base / "Dogs at home"
    root.mkdir(parents=True)
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs at home", "research_question": support.DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-13T09:00:00+00:00"}}), encoding="utf-8")
    shipped = support.DEMO_SHIPPED
    for book in sorted(shipped.glob("*.xlsx")):
        who = book.name.split(" - ")[0]
        (root / who / "Working").mkdir(parents=True)
        shutil.copy2(book, root / who / book.name)
        for side in sorted((shipped / "Working").glob(f"{book.stem}.*")):
            shutil.copy2(side, root / who / "Working" / side.name)
    shutil.copy2(shipped / "idiograph-gets.json", root / "idiograph-gets.json")
    config_file = base / "config.json"
    config_file.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Interviewer",
                                       "corpus": "", "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
    log = base / "agent-log.json"
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE))
    was_server = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE)
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(log)

    def run(*args, tool=None, as_text=False):
        given = ["--config", str(config_file), "--root", str(root), *([] if as_text else ["--json"]), *args]
        if tool is not None:
            given += ["--tool", tool]
        code, out, err = cli.run(given)
        if as_text:
            return code, out, err
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    import gets as gets_mod
    book = next((root / "Rowan").glob("*.xlsx"))
    gets_path = root / "idiograph-gets.json"
    k0, k1 = "Initial:5:0", "Initial:5:1"

    def pets() -> dict:
        return json.loads(themes.themes_path(book).read_text(encoding="utf-8"))

    def copy_lines() -> dict:
        return json.loads(gets_path.read_text(encoding="utf-8"))["cases"]["Rowan"]["lines"]

    def member_of(board: dict, key: str) -> list[str]:
        return [g["id"] for g in board["groups"] if key in g["members"]]

    def place(board: dict, key: str):
        c = board["cards"].get(key)
        return (c["x"], c["y"], member_of(board, key)) if c else None

    def write(row, pairs, *more, tool=True):
        spec = base / f"spec-{row}.json"
        spec.write_text(json.dumps({"pairs": pairs}), encoding="utf-8")
        return run("turn", "write", "Rowan", "Initial", str(row), "--from", str(spec), "--note", "Reword the passage",
                   *more, *(["--tool", "Claude Code"] if tool else []))

    def tree() -> dict:
        return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*"))
                if p.is_file() and p.suffix != ".lock" and p != log and not p.name.startswith("spec-")}

    try:
        first = pets()["current"]
        code, out, err = run("board", "duplicate", "Rowan", first, "--name", "Second", "--note", "A second board")
        sets = pets()["boards"]
        stood = [place(b, k) for b in sets for k in (k0, k1)]
        was_lines = copy_lines()
        check("460: the passage has two pairs, each with a card in a PET on two boards and a line in the GETs copy",
              code == 0 and len(sets) == 2 and all(stood) and k0 in was_lines and k1 in was_lines
              and was_lines[k0]["pet"] and was_lines[k1]["pet"], err + str(stood))
        quote0 = ("She was the best company I've ever had, honestly, and she came at a point where I didn't have "
                  "much company.")
        merged = [{"statement": "The dog was his best company, until he found himself taken over by its needs",
                   "quote": quote0}]

        # ── 1. a write that replaces both pairs with unrelated text still takes both cards off and adds one new
        unrelated = [{"statement": "A garden shed with a leaking roof", "quote": quote0}]
        before = tree()
        code, dry, err = write(5, unrelated, "--dry-run", tool=False)
        gone = sorted(m["key"] for c in dry.get("cards") or [] for m in c["removed"])
        check("460: a write of one unrelated pair in place of two still takes both cards off every board and out of the "
              "GETs copy, as before, and says no card stays",
              code == 0 and gone == sorted([k0, k1] * 2) and not any(c.get("kept") for c in dry.get("cards") or [])
              and sorted(dry["copies_followed"]["gets"]["removed"]) == [k0, k1] and tree() == before,
              err + str([k for k in set(tree()) | set(before) if tree().get(k) != before.get(k)]))

        # ── 2. an ordinary reword of one pair is as it was: its card stays and takes the words, in a write
        spec_one = [{"statement": "The dog gone but still spoken of as here", "quote":
                     "She went in the summer, so I keep starting to say it is and then it's was.", "key": "Initial:3:0"}]
        c3 = place(pets()["boards"][0], "Initial:3:0")
        code, out, err = write(3, spec_one)
        after3 = [place(b, "Initial:3:0") for b in pets()["boards"]]
        check("460: an ordinary reword of the one pair in a passage keeps its card in place on both boards and "
              "takes the words into the GETs copy",
              code == 0 and after3 == [c3, c3] and not any(c["removed"] for c in out.get("cards") or [])
              and copy_lines()["Initial:3:0"]["text"] == "The dog gone but still spoken of as here", err + str(after3))

        # ── 3. the merge: one reworded pair in place of two, no key sent
        stood = {b["id"]: place(b, k0) for b in pets()["boards"]}
        code, dry, err = write(5, merged, "--dry-run", tool=False)
        cards = dry.get("cards") or []
        check("460: the dry run of a merge says only the second pair's card would come off, on every board, and the "
              "first stays where it was, the GETs copy losing only the second",
              code == 0 and sorted(m["key"] for c in cards for m in c["removed"]) == [k1, k1]
              and all(c["kept"] == [k0] for c in cards) and len(cards) == 2
              and (dry["copies_followed"]["gets"]["removed"] + dry["copies_followed"]["gets"]["merged"]) == [k1], err + json.dumps(cards)[:600])
        spec_file = base / "spec-5.json"
        code, text, err = run("turn", "write", "Rowan", "Initial", "5", "--from", str(spec_file), "--note", "Merge the two",
                              "--dry-run", as_text=True)
        check("460: the dry run's own words say the first card stays where it was and the second's comes off",
              code == 0 and f"{k0} stays where it was" in text and f"{k1}" in text and "taken off" in text, text[:900])
        code, text, err = run("turn", "write", "Rowan", "Initial", "5", "--from", str(base / "spec-5.json"),
                              "--note", "Merge the two", "--tool", "Claude Code")
        code2, shown, _ = run("turn", "show", "Rowan", "Initial", "5")
        again = pets()["boards"]
        copy = copy_lines()
        check("460: the merge keeps the first pair's id and the workbook holds the one pair",
              code == 0 and [p["key"] for p in shown["turns"][0]["pairs"]] == [k0]
              and shown["turns"][0]["pairs"][0]["statement"] == merged[0]["statement"], err + json.dumps(shown)[:400])
        check("460: the merge keeps the first pair's card where it was on both boards, in its PET, with the new words, "
              "and takes the second's off",
              all(place(b, k0) == stood[b["id"]] and k1 not in b["cards"] and not member_of(b, k1)
                  and b["cards"][k0]["text"] == merged[0]["statement"] for b in again),
              str([(b["name"], place(b, k0), place(b, k1)) for b in again]))
        check("460: the GETs copy is current after the same write, the first pair's line in its PET with the new "
              "words and quote, the second's gone, with no copies refresh",
              copy[k0]["text"] == merged[0]["statement"] and copy[k0]["pet"] == was_lines[k0]["pet"] and k1 not in copy
              and copy[k0]["quotes"] == [themes.quoted(quote0)], str(copy.get(k0)))
        code, refreshed, err = run("copies", "refresh", "--dry-run")
        check("460: copies refresh finds nothing to bring in line after the merge",
              code == 0 and not (refreshed.get("pets") or refreshed.get("copies")), err + json.dumps(refreshed)[:300])
        code, text, err = run("turn", "write", "Rowan", "Initial", "5", "--from", str(base / "spec-5.json"),
                              "--note", "Merge the two", "--tool", "Claude Code")
        check("460: the same write again says there is nothing to write", code == 0, err)

        # ── 4. the page's own save of a passage merges the same way
        import idiograph_routes
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = config_file, None
        juno = next((root / "Juno").glob("*.xlsx"))
        jk0, jk1 = "Initial:17:0", "Initial:17:1"
        jlines = json.loads(gets_path.read_text(encoding="utf-8"))["cases"]["Juno"]["lines"]
        jboards = json.loads(themes.themes_path(juno).read_text(encoding="utf-8"))["boards"]
        j_stood = [place(b, jk0) for b in jboards]
        one = next(t for t in run("turn", "show", "Juno", "Initial", "17")[1]["turns"] if t["row"] == 17)
        a, b = one["pairs"][0], one["pairs"][1]
        text = " ".join(f"{a['statement']} and {b['statement']}".split())
        res = idiograph_routes.api_commit({"path": str(juno), "sheet": "Initial", "row": 17,
                                           "pairs": [{"es": text, "kq": a["quote"]}]})
        jafter = json.loads(themes.themes_path(juno).read_text(encoding="utf-8"))["boards"]
        jcopy = json.loads(gets_path.read_text(encoding="utf-8"))["cases"]["Juno"]["lines"]
        check("460: the page's own save of a passage with one reworded pair in place of two keeps the first card in "
              "place, the second's line out of the GETs copy and the copy current (the page itself, not the save, "
              "lists a board's card of a removed statement as missing)",
              [place(x, jk0) for x in jafter] == j_stood
              and jcopy[jk0]["text"] == text and jk1 not in jcopy and jcopy[jk0]["quotes"] == [a["quote"]],
              str([place(x, jk0) for x in jafter]) + str(j_stood) + str([jk1 in x["cards"] for x in jafter]) + str(jk1 in jcopy) + str(jcopy[jk0]["quotes"]) + "|" + str(a["quote"]))

        # ── 5. the matching itself: delete one pair and reword the other is never a merge, as before the change
        import gets as gets_mod
        not_merges = [
            (["Fear of death", "Fear of dying"], ["Fear of dying now"], {0: None, 1: 0}),
            (["Mother absent in childhood", "Childhood felt lonely without mother"],
             ["Childhood felt so lonely without his mother"], {0: None, 1: 0}),
            (["Ceremony brought fear", "Felt fear during ceremony"], ["Felt real fear during the ceremony"], {0: None, 1: 0}),
            (["Grief for father", "Grief for mother", "Guilt"], ["Grief for mother and guilt"], {0: None, 1: 0, 2: None}),
            (["Being with others", "Being alone", "Silence"], ["Being alone with silence"], {0: None, 1: 0, 2: None})]
        for old, new, expect in not_merges:
            got = themes.passage_lines(old, new)
            check(f"460: {old[0]!r} and the rest, one reworded and the others deleted, is not a merge and matches as before",
                  got == expect and not themes.passage_merged(old, new, got), str(got))
        a_, b_ = "The dog his best company in a lonely time", "Taken over by the dog's needs before he saw it"
        word_only = "The dog was his best company, until he found himself taken over by its needs"
        got = themes.passage_lines([a_, b_], [word_only])
        check("460: a merge only the words rule finds is a merge for the boards and for the copies alike",
              got == {0: 0, 1: None} and gets_mod.merged_into([a_, b_], [word_only], got, 1) == 0
              and gets_mod.passage_map("S", 5, [a_, b_], [word_only], got)[1] == {themes.card_key("S", 5, 1)}, str(got))

        # the copies follow every merge they followed before the change: the dropped line goes to the survivor
        merges = [(["Fear of death", "Fear of dying"], ["Fear of death and dying"]),
                  (["Felt fear", "Felt calm"], ["Felt fear then calm"]),
                  (["Grief for father", "Grief for mother", "Guilt"], ["Grief for mother and guilt"]),
                  (["The dog took over his days", "He had no company before the dog"],
                   ["The dog was his only company, until it took over his days"])]
        for old, new in merges:
            lines_ = themes.passage_lines(old, new)
            _, merged_ = gets_mod.passage_map("S", 5, old, new, lines_)
            gone_ = [i for i, to in lines_.items() if to is None]
            check(f"460: the copies still follow the merge of {old[-1]!r}: the dropped line is merged into the survivor, not removed",
                  gone_ and all(themes.card_key("S", 5, i) in merged_ for i in gone_), str((lines_, merged_)))
        # a statement moved by a merge is compared with the quote it had, and a trailing empty place goes
        spans = []
        real = gets_mod.spans_followed
        gets_mod.spans_followed = lambda rec, wb, key, quote: spans.append((key, quote)) or True
        try:
            rec = {"lines": {"S:5:0": {"sheet": "S", "row": 5, "quotes": ['"one"', '"two"']}}}
            gets_mod.quotes_kept(rec, "S", 5, ['"one"', '"two"'], ['"one"', ""], Path("x.xlsx"), {"S:5:1": "S:5:0"})
            check("460: a line moved by a merge to a place whose quote is unchanged is still read for its span, and "
                  "the quotes left have no trailing empty place",
                  spans == [("S:5:0", '"one"')] and rec["lines"]["S:5:0"]["quotes"] == ['"one"'], str((spans, rec)))
        finally:
            gets_mod.spans_followed = real
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = was_server
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
