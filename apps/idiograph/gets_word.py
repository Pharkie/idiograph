#!/usr/bin/env python3
"""A thematic analysis project's table of themes as a Word document (taword, 1 November 2026, Adam: "yes, add it"),
the theme table his Table view shows on the project's board of themes, in the shape `themes_word` gives a table of
PETs: portrait A4, Word's own heading styles, no colour, and no table but the participants table when it is asked
for.

The document opens with the project's name under Heading 1 and under it, smaller in Word's Subtitle style, the
table's name in the method's words, "Table of themes". Then each theme in the order the canvas reads them under
Heading 2, its title in bold capitals by the run's All caps, its description, when the Descriptions tick leaves it
in, a plain grey second line of its heading, and its note in italics. A subtheme sits under its theme under Heading
3, a group inside it under Heading 4 and deeper under Heading 5, each with its description and note the same way.
Under each heading come its codes as the canvas reads them, each followed by whose it is and where, "(Juno, Initial,
00:14)", and on the next line its own extract in double curly quotation marks, set in a little. A code no longer in
the workbook says so in its reference. A participant note comes only with Include participant notes, in italics
after whose it is. Each participant's note for a theme, the row note the theme table keeps, follows the theme's codes
in italics. With Their key extract only, each theme holds every participant's key extract alone, as the printed
table does.

With Participants table ticked on the print card (pbioexport, 11 November 2026) the first page lists each
participant in order under Heading 2, "Participants", a table of their number, pseudonym, label and pen portrait,
a cell empty where they have none and never a picture, and the themes begin on the next page.

The file goes at the project's root, where the theme table's PDF goes, as "<project> - <board> - Theme table.docx",
and never over a file there (`themes_word.free_name`), the date and time in the name when it is taken. With Leave
out the board's name it is "<project> - Theme table.docx". Its author is Your name. The board, the themes file and
the workbooks are only read.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import gets as gt
import gets_print
import i18n
import participants as people_mod
import print_pdf
import themes as th
import themes_word as tw
from themes_print import bare


def run(text: str, **marks) -> dict:
    return tw.run(text, **marks)


def heading(depth: int, group: dict, descriptions: bool) -> list[dict]:
    """A theme's heading at `depth`, 0 a theme, 1 a subtheme, its description as a second line of it and its note
    after it in italics."""
    runs = [run(group.get("label") or th.UNTITLED, bold=True, italic=depth >= 2, caps=depth == 0)]
    said = th.description_of(group) if descriptions else ""
    if said:
        runs.append(dict(run(said), desc=True))
    out = [{"style": min(tw.DEEPEST, depth + 2), "runs": runs}]
    for line in str(group.get("note") or "").splitlines():
        if line.strip():
            out.append({"style": 0, "runs": [run(line.strip(), italic=True)]})
    return out


def reference(who: str, item: dict) -> str:
    """Whose a code is and where, "Juno, Initial, 00:14", or that it is no longer in the workbook."""
    where = ", ".join(x for x in (who, item.get("sheet"), item.get("time")) if x)
    return i18n.t("exports.where_gone", where=where) if item.get("gone") else where


def code_blocks(who: str, item: dict, notes: bool) -> list[dict]:
    """A card under a theme: a code with its reference and its own extract under it, a PET's or a subtheme's card
    by its title, or with `notes` a participant note in italics."""
    if item["kind"] == "pn":
        return [{"style": 0, "runs": [run(f"{who}: {item['text']}", italic=True)]}] if notes and item["text"] else []
    text = item.get("text") if item["kind"] == "es" else item.get("title")
    out = [{"style": tw.STATEMENT, "runs": [run(f"{text} ({reference(who, item)})")]}]
    if item["kind"] == "es":
        said = bare(item["quotes"][0]["text"]) if item.get("quotes") else ""
    else:
        said = bare(item["picks"][0]["text"]) if item.get("picks") else ""
    if said:
        out[0]["keep"] = True
        out.append({"style": tw.QUOTE, "runs": [run(f"“{said}”")]})
    return out


# the width between an A4 page's margins of an inch, in twentieths of a point, and the LPET table's first column,
# which names its rows, State, Key quote and Draws on
PAGE_WIDTH, ROW_HEAD = sum((1100, 1500, 2100, 4326)), 1300


def lpet_blocks(parts: dict, descriptions: bool = True) -> list[dict]:
    """A participant's LPETs as the thesis appendix sets them (drawsbuild, 17 November 2026, Adam's option B, as
    Nizza's Table 8): each LPET under Heading 2 with its description, then a table, a column a timepoint, its rows
    State, Key quote with its cite, and Draws on, each PET, sub-theme or statement a line, then the LPET's note in
    italics; after them the PETs no LPET draws on, with his reasons, in a table of their own."""
    out: list[dict] = []
    table = gets_print.gets_table(parts)
    for g in table:
        a = gets_print.lpet_across(g)
        out.extend(heading(0, dict(g, note=""), descriptions))
        n = max(1, len(a["cols"]))
        each = (PAGE_WIDTH - ROW_HEAD) // n
        widths = [ROW_HEAD] + [each] * (n - 1) + [PAGE_WIDTH - ROW_HEAD - each * (n - 1)]
        quotes = []
        for c in a["cols"]:
            if c["quote"]:
                quotes.append({"lines": [{"text": c["quote"]["text"], "italic": True}, {"text": c["quote"]["cite"], "small": True}]})
            else:
                quotes.append(i18n.t("page_print.lpets.no_key_quote"))
        draws = [{"lines": [f"{d['kind_said']}: {d['words']}" + (f" ({d['time']})" if d["time"] else "") for d in c["draws"]]}
                 if c["draws"] else c["nothing"] for c in a["cols"]]
        out.append({"style": tw.TABLE, "heads": [""] + [c["head"] for c in a["cols"]], "widths": widths,
                    "rows": [[i18n.t("page_print.lpets.state")] + [c["state"] for c in a["cols"]],
                             [i18n.t("page_print.lpets.key_quote")] + quotes,
                             [i18n.t("page_print.lpets.draws_on")] + draws]})
        for line in str(a["note"] or "").splitlines():
            if line.strip():
                out.append({"style": 0, "runs": [run(line.strip(), italic=True)]})
    if not table:
        out.append({"style": 0, "runs": [run(gets_print.gword("page_print.gets.none"))]})
    rows = gets_print.lpet_unplaced(parts)
    if rows:
        out.append({"style": 2, "runs": [run(i18n.t("page_print.lpets.unplaced_head"))]})
        out.append({"style": tw.TABLE, "heads": gets_print.unplaced_heads(), "widths": [1700, 3800, PAGE_WIDTH - 5500],
                    "rows": [[r["head"], f"{r['kind_said']}: {r['title']}", r["why"]] for r in rows]})
    return out


def board_blocks(parts: dict, notes: bool = False, selected: bool = False, descriptions: bool = True) -> list[dict]:
    """The themes of the board `parts` holds (`gets_print.study_parts`), in the canvas's order, as paragraphs, and a
    participant's LPETs timepoints across (`lpet_blocks`)."""
    if gt.in_lpets():
        return lpet_blocks(parts, descriptions)
    data, board = parts["data"], parts["board"]
    kept = gt.normal(th.active_only(board), data)
    shown = gt.named(kept, data)
    drawn = th.layout_boxes(shown, gt.card_height)
    by_id = {g["id"]: g for g in kept["groups"]}
    parents = th.parents_of(kept["groups"])
    thrown = set(shown.get("discarded") or [])
    held = data.get("cases") or {}
    inside = set(parts["inside"])
    table = {g["id"]: g for g in gets_print.gets_table(parts)}
    out: list[dict] = []

    def walk(gid: str, depth: int, seen: frozenset) -> None:
        for m in th.theme_order(shown, gid, drawn):
            if m in by_id:
                if m not in seen:
                    out.extend(heading(depth + 1, by_id[m], descriptions))
                    walk(m, depth + 1, seen | {m})
            elif m in (shown.get("cards") or {}) and m not in thrown:
                case = gt.split_key(m)["case"]
                if case in inside:
                    item = gt.item_of(held.get(case) or {}, m, shown["cards"][m])
                    out.extend(code_blocks(gt.who(case), item, notes))

    tops = th.canvas_order([g["id"] for g in kept["groups"] if g["id"] not in parents], by_id)
    for gid in tops:
        out.extend(heading(0, by_id[gid], descriptions))
        rows = (table.get(gid) or {}).get("rows") or []
        if selected:
            # each participant's key extract alone, as the printed table's Their key extract only
            for row in rows:
                q = row.get("quote") if row["counted"] else None
                if q:
                    out.append({"style": tw.STATEMENT, "keep": True, "runs": [run(reference(row["who"], q), bold=True)]})
                    out.append({"style": tw.QUOTE, "runs": [run(f"“{bare(q['text'])}”")]})
        else:
            walk(gid, 0, frozenset({gid}))
        for row in rows:
            if row.get("note"):
                out.append({"style": 0, "runs": [run(f"{row['who']}: {row['note']}", italic=True)]})
    if not tops:
        out.append({"style": 0, "runs": [run(i18n.t("page_print.gets.none"))]})
    return out


# the participants table's columns in twentieths of a point, the number, the pseudonym, the label and the pen
# portrait, together the width between an A4 page's margins of an inch (pbioexport)
PEOPLE_WIDTHS = (1100, 1500, 2100, 4326)


def people_blocks(table: dict) -> list[dict]:
    """The participants table's first page (pbioexport): its heading, the table, then the page's end. `table` is
    `participants.table_of`'s: with the demographics' columns (demobuild) a column for each category after the label,
    sharing the pen portrait's width, and the pen portrait in a row of its own under each participant's across them,
    and with In sum a short table after it of each category's values counted."""
    if table.get("columns"):
        n = len(table["heads"]) - 3
        rest = sum(PEOPLE_WIDTHS) - PEOPLE_WIDTHS[0] - PEOPLE_WIDTHS[1] - 1700
        widths = [PEOPLE_WIDTHS[0], PEOPLE_WIDTHS[1], 1700] + [rest // n] * (n - 1) + [rest - rest // n * (n - 1)]
        rows = []
        for r in table["rows"]:
            rows.append([r["number"], r["pseudonym"], r["label"], *r["values"]])
            if r["portrait"]:
                rows.append(["", {"text": r["portrait"], "span": len(widths) - 1}])
    else:
        widths = list(PEOPLE_WIDTHS)
        rows = [[r["number"], r["pseudonym"], r["label"], r["portrait"]] for r in table["rows"]]
    out = [{"style": 2, "runs": [run(i18n.t("page_print.people.heading"))]},
           {"style": tw.TABLE, "heads": table["heads"], "widths": widths, "rows": rows}]
    if table.get("sums"):
        out.append({"style": 0, "runs": [run("")]})
        out.append({"style": tw.TABLE, "heads": table["sum_heads"], "widths": [2600, sum(PEOPLE_WIDTHS) - 2600],
                    "rows": [[s["name"], s["counts"]] for s in table["sums"]]})
    return out + [{"style": tw.BREAK, "runs": []}]


def table_name() -> str:
    """The table's name as its print view's head names it (exportnew, 16 November 2026): "Table of themes" in a
    thematic analysis project, the GETs', the LGETs' or a participant's LPETs' own in an IPA one."""
    if gt.in_lgets():
        return i18n.t("page_print.gets.lget_table_name")
    if gt.in_lpets():
        return i18n.t("page_print.gets.lpet_table_name")
    return i18n.t("page_print.gets.table_name")


def blocks(project: dict, parts: dict, notes: bool = False, selected: bool = False,
           descriptions: bool = True, people: dict | None = None, heading: str = "",
           binned: bool = False) -> list[dict]:
    """The document as paragraphs: the project, or `heading`, a participant's LPETs' participant, and the table's
    name, with `people` (Participants table ticked) the participants table on the first page, then the themes."""
    name = heading or " ".join(str(project.get("name") or "").split()) or i18n.t("page_print.gets.project")
    first = people_blocks(people_mod.table_of(people, parts["inside"], gt.who)) if people is not None else []
    out = [{"style": 1, "runs": [run(name)]}, {"style": tw.SUBTITLE, "runs": [run(table_name())]}]
    out.extend(first)
    out.extend(board_blocks(parts, notes, selected, descriptions))
    aside = gets_print.aside_appendix(parts, notes, descriptions) if binned else None
    if aside:
        out.append({"style": 2, "runs": [run(aside["heading"])]})
        for row in aside["rows"]:
            out.append({"style": min(tw.DEEPEST, 3 + row["depth"]) if row["group"] else 0,
                        "runs": [run("  " * row["depth"] + row["text"], bold=row["group"])]})
    return out


def write(root: Path, books: list[dict], project: dict, board: dict, detail: str = "full", notes: bool = False,
          sending: bool = False, descriptions: bool = True, author: str = "", dry_run: bool = False,
          now: datetime | None = None, people: dict | None = None, heading: str = "",
          folder: Path | None = None, binned: bool = False) -> dict:
    """Write a board of themes as a Word document at the project's root, never over a file there, named as its PDF
    is with .docx, every code and extract or with `detail` "selected" each participant's key extract alone,
    participant notes only with `notes`, the board's name left out with `sending`, each theme's description under
    its title with `descriptions`, `author` Your name, and with `people`, every participant's set (Participants
    table ticked), the participants table on the first page. With `dry_run` nothing is written and the answer
    names the file it would write. A board no longer there is refused.

    An IPA project's GETs, its LGETs and a participant's LPETs go to Word the same way (exportnew, 16 November
    2026, Adam: Microsoft Word on every table), each under its table's own name (`table_name`), a PET under a GET
    by its title, whose it is and its first chosen quote. A participant's LPETs are named by `heading`, the
    participant, and go beside their workbook, `folder`."""
    root = Path(root)
    where = Path(folder) if folder is not None else root
    now = now or datetime.now().astimezone()
    parts = gets_print.study_parts(root, books, str(board.get("id") or "") or None, th.now_iso())
    shown = parts["board"]
    name = heading or project.get("name") or i18n.t("page_print.gets.project")
    named = "" if sending else f"{shown.get('name') or th.FIRST_NAME} - "
    stem = print_pdf.safe_stem(f"{name} - {named}{gets_print.gword('page_print.gets.table')}")
    path, dated = tw.free_name(where, stem, now)
    kept = gt.normal(th.active_only(shown), parts["data"])
    tops = [g for g in kept["groups"] if g["id"] not in th.parents_of(kept["groups"])]
    codes = sum(1 for k in kept["cards"] if gt.split_key(k)["kind"] == "es" and any(
        k in (g.get("members") or []) for g in kept["groups"]))
    out = {"path": str(path), "name": path.name, "folder": str(where), "dated": dated,
           "counts": {"themes": len(tops), "codes": codes, "participants": len(parts["inside"])},
           "version": {"id": str(shown.get("id") or ""), "name": str(shown.get("name") or "")},
           "detail": "selected" if detail == "selected" else "full", "notes": bool(notes)}
    if dry_run:
        return dict(out, dry_run=True)
    gets_print.TP_HEADS.set(gets_print.tp_heads(project))
    paras = blocks(project, parts, notes, detail == "selected", descriptions, people, heading, binned)
    title = f"{' '.join(str(name).split())}, {table_name()}"
    data = tw.package(paras, title, now, author)
    while True:
        try:
            # opened only when no file has the name, so a file there is never written over
            with open(path, "xb") as handle:
                try:
                    handle.write(data)
                except BaseException:
                    handle.close()
                    path.unlink(missing_ok=True)
                    raise
            break
        except FileExistsError:
            path, dated = tw.free_name(where, stem, now)
    return dict(out, path=str(path), name=path.name, dated=dated)
