"""Area 462: loose cards are laid in a rough oval, not a square block (ovalpile, 13 December 2026).

Adam, 12 December, on New board's shot: "if you're just throwing ES cards onto the canvas they should be in more of a
circle or oblong rather than a square. Square I think is difficult to work with. It's less easy to get started." The one
layout of loose cards (the page's thLooseLayout, themes.py's loose_layout), which New board, Put all on the board and
Auto-arrange of loose cards share, fills rows within an oval wider than tall, in interview order, with a seeded
irregularity of a few pixels.

Checked for 5, 40 and 200 cards, at the heights of quotes off and of quotes full: the rows' card counts rise to the middle
and fall away, the corners of the bounding box are empty, it is wider than tall, no two outlines meet, the cards read row by
row in the order given, the same cards give the same places twice, and the page's places and the server's are the same."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import support
from .support import check as said_check, skip
from .a455_cards_never_overlap import STUBS


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def heights(n: int, full: bool) -> dict:
    return {f"a:{i}:0": (90 + (i * 37) % 70) + ((i * 53) % 190 if full else 0) for i in range(n)}


HARNESS = r"""
const out = {};
for (const full of [false, true]) {
  for (const n of [5, 40, 200]) {
    const keys = Array.from({ length: n }, (_, i) => `a:${i}:0`);
    const hs = Object.fromEntries(keys.map((k, i) => [k, (90 + (i * 37) % 70) + (full ? (i * 53) % 190 : 0)]));
    const size = (k) => ({ w: 200, h: hs[k] });
    const one = thLooseLayout(keys, size);
    const two = thLooseLayout(keys, size);
    const v = { cards: Object.fromEntries(keys.map((k) => [k, { x: 0, y: 0 }])) };
    const set = thLooseSet(v, keys, size, { x: 100, y: 50 });
    out[`${full ? 'full' : 'off'}-${n}`] = {
      places: one.places.map((p) => [p.id, p.x, p.y]), w: one.w, h: one.h, again: JSON.stringify(one) === JSON.stringify(two),
      set: keys.map((k) => [v.cards[k].x, v.cards[k].y]), setw: set.w,
    };
  }
}
out.gaps = {};
for (const n of [1, 2, 3, 4, 12, 120, 500]) {
  const keys = Array.from({ length: n }, (_, i) => `a:${i}:0`);
  const hs = Object.fromEntries(keys.map((k, i) => [k, 90 + (i * 37) % 160]));
  const v = { cards: Object.fromEntries(keys.map((k) => [k, { x: 0, y: 0 }])) };
  const l = thLooseLayout(keys, (k) => ({ w: 200, h: hs[k] }));
  thLooseSet(v, keys, (k) => ({ w: 200, h: hs[k] }), { x: 100, y: 50 });
  out.gaps[n] = { places: l.places.map((p) => [p.id, p.x, p.y]), set: keys.map((k) => [v.cards[k].x, v.cards[k].y]) };
}
{
  const keys = Array.from({ length: 1500 }, (_, i) => `a:${i}:0`);
  const t0 = Date.now();
  thLooseLayout(keys, (k) => ({ w: 200, h: 100 + (Number(k.split(':')[1]) * 37) % 150 }));
  out.ms = Date.now() - t0;
}
console.log(JSON.stringify(out));
"""


def rows_of(places: list, heights_of: dict) -> list:
    """The rows of cards, in the order given: a card starts a new row when it sits well below the one before."""
    rows = []
    for i, (key, x, y) in enumerate(places):
        if rows and y - places[i - 1][2] < 40:
            rows[-1].append(i)
        else:
            rows.append([i])
    return rows


def test_oval_pile(scratch: Path):
    print("\n462. Loose cards are laid in a rough oval wider than tall, in interview order, with no two outlines meeting, "
          "and the page and the agents lay them out the same (ovalpile, 13 December 2026)")
    import themes

    node = shutil.which("node")
    if not node:
        skip("462: the page's oval layout under node", "node is not on this machine")
        return
    base = scratch / "oval-462"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    script = support.i18n_js() + STUBS + support.text("apps/idiograph/static/themes.js") + HARNESS
    ran = support.run_node(script, base, "oval-462.js", timeout=120)
    try:
        page = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("462: the page's own code runs in node", False, (ran.stdout + ran.stderr)[-900:])
        return
    import math
    import time
    verdict = {}
    # the smallest gap between any two outlines, at the sizes given, for the page and for the server, at least the margin
    def tight(places, hs):
        boxes = [(x, y, 200, hs[k]) for k, x, y in places]
        least = 1e9
        for i in range(len(boxes)):
            a = boxes[i]
            for j in range(i + 1, len(boxes)):
                b = boxes[j]
                least = min(least, max(b[0] - (a[0] + a[2]), a[0] - (b[0] + b[2]), b[1] - (a[1] + a[3]), a[1] - (b[1] + b[3])))
        return least
    margins = {}
    for n, got in page["gaps"].items():
        n = int(n)
        hs = {f"a:{i}:0": 90 + (i * 37) % 160 for i in range(n)}
        keys = list(hs)
        sv, _w, _h = themes.loose_layout(keys, {}, lambda k, t, hs=hs: hs[k])
        margins[n] = (round(tight(got["places"], hs), 2) if n > 1 else None, round(tight([(k, *sv[k]) for k in keys], hs), 2) if n > 1 else None,
                      all(got["set"][i][0] == math.floor(100 + sv[k][0] + 0.5) and got["set"][i][1] == math.floor(50 + sv[k][1] + 0.5) for i, k in enumerate(keys)))
    t0 = time.time()
    themes.loose_layout([f"a:{i}:0" for i in range(1500)], {}, lambda k, t: 100 + (int(k.split(":")[1]) * 37) % 150)
    server_ms = int((time.time() - t0) * 1000)
    for name, got in page.items():
        if name in ("gaps", "ms"):
            continue
        full, n = name.split("-")
        n = int(n)
        hs = heights(n, full == "full")
        places = got["places"]
        boxes = [(x, y, 200, hs[k]) for k, x, y in places]
        meet = sum(1 for i in range(n) for j in range(i + 1, n)
                   if boxes[i][0] < boxes[j][0] + 200 and boxes[j][0] < boxes[i][0] + 200
                   and boxes[i][1] < boxes[j][1] + boxes[j][3] and boxes[j][1] < boxes[i][1] + boxes[i][3])
        rows = rows_of(places, hs)
        counts = [len(r) for r in rows]
        peak = counts.index(max(counts))
        rises = all(counts[i] <= counts[i + 1] + 1 for i in range(peak)) and all(counts[i] >= counts[i + 1] - 1 for i in range(peak, len(counts) - 1))
        ends = counts[0] < max(counts) and counts[-1] < max(counts) and 0 < peak < len(counts) - 1
        width = max(b[0] + b[2] for b in boxes) - min(b[0] for b in boxes)
        height = max(b[1] + b[3] for b in boxes) - min(b[1] for b in boxes)
        # the corners of the bounding box, an eighth of each side, hold no card's outline
        cw, ch = width / 8, height / 8
        corner = 0
        for bx, by, bw, bh in boxes:
            for cx0, cy0 in ((0, 0), (width - cw, 0), (0, height - ch), (width - cw, height - ch)):
                if bx < cx0 + cw and cx0 < bx + bw and by < cy0 + ch and cy0 < by + bh:
                    corner += 1
        # in order: within a row each card is to the right of the one before, and each row is wholly below the last
        in_row = all(places[rows[r][k + 1]][1] > places[rows[r][k]][1] - 10 for r in range(len(rows)) for k in range(len(rows[r]) - 1))
        down = all(min(places[i][2] for i in rows[r + 1]) > max(places[i][2] for i in rows[r]) for r in range(len(rows) - 1))
        server, sw, sh = themes.loose_layout([k for k, _, _ in places], {}, lambda k, t, hs=hs: hs[k])
        same = all(abs(server[k][0] - x) < 1e-6 and abs(server[k][1] - y) < 1e-6 for k, x, y in places) and abs(sw - got["w"]) < 1e-6
        verdict[name] = dict(n=n, meet=meet, rows=counts, oval=bool(rises and (ends or n < 5)), wide=round(width / height, 2),
                             corners=corner, order=bool(in_row and down), again=got["again"], same=same,
                             set=abs(got["set"][0][0] - (100 + places[0][1])) <= 0.5 and abs(got["set"][0][1] - (50 + places[0][2])) <= 0.5)
    check("462: for 5, 40 and 200 cards, at the heights of quotes off and of quotes full, the rows hold more cards toward the "
          "middle and fewer at the top and the bottom",
          all(v["oval"] for v in verdict.values()), {k: v["rows"] for k, v in verdict.items()})
    check("462: the corners of the bounding box are empty, and the whole is wider than tall",
          all(v["corners"] == 0 and v["wide"] > 1.05 for v in verdict.values()),
          {k: (v["corners"], v["wide"]) for k, v in verdict.items()})
    check("462: no two outlines meet, at their own heights",
          all(v["meet"] == 0 for v in verdict.values()), {k: v["meet"] for k, v in verdict.items()})
    check("462: the cards read in the order given, row by row from the top, left to right",
          all(v["order"] for v in verdict.values()), {k: v["order"] for k, v in verdict.items()})
    check("462: the same cards come out in the same places each time",
          all(v["again"] for v in verdict.values()), {k: v["again"] for k, v in verdict.items()})
    check("462: the page's places and the server's, for agents, are the same",
          all(v["same"] for v in verdict.values()), {k: v["same"] for k, v in verdict.items()})
    check("462: a statement is placed from the corner it is given", all(v["set"] for v in verdict.values()), {k: v["set"] for k, v in verdict.items()})
    check("462: the smallest gap between two outlines, after the irregularity, is at least the margin (themes.MARGIN, 10) for 1, 2, 3, "
          "4, 12, 120 and 500 cards, on the page and on the server",
          all(g[0] is None or (g[0] >= themes.MARGIN and g[1] >= themes.MARGIN) for g in margins.values()), margins)
    check("462: the places the page rounds and the server's, rounded the same way, are the same cards in the same places",
          all(g[2] for g in margins.values()), {n: g[2] for n, g in margins.items()})
    check("462: 1500 cards are laid out in under a second, on the page and on the server", page["ms"] < 1000 and server_ms < 1000,
          {"page_ms": page["ms"], "server_ms": server_ms})
