"""One space between words, the most (idg-nb7, 13 December 2026, Adam: "one space between words should be the
maximum"). The server's one rule for what a person writes: a run of spaces is one space, on save and on paste, and
the page holds the same rule in `family/static/spaces.js`. A line break is not a space and stays. It is never
applied to a transcript as imported (the source), nor to a Find or Replace field.

`one` is for a field of one line, `lines` for a field of several (its line breaks kept, the ends of the whole stripped, and
a run of spaces at the start of a line closed up to one space like any other, so an indent is one space: idg-6z6).
"""
from __future__ import annotations

import re

_RUN = re.compile(r" {2,}")


def one(text) -> str:
    """A one-line field: every run of whitespace, line breaks too, one space, the ends stripped."""
    return " ".join(str(text or "").split())


def lines(text) -> str:
    """A field of several lines: each run of spaces one space, the line breaks kept as they are, the whole stripped at
    its ends."""
    return _RUN.sub(" ", str(text or "")).strip()


def entry(text) -> str:
    """One entry of a cell that keeps its own line breaks (a statement, a quote): runs of spaces one space, line
    breaks and the rest of the text as they are, the ends left to the caller."""
    return _RUN.sub(" ", str(text or ""))
