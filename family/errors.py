"""The family's one error (22 October 2026, the family codebase's second build).

Every app's refusal, a line the person reads and acts on, shown in the interface as written, is one
class, so the server, the command line and the MCP server answer any app's in the same way. It keeps
its old name, `WorkbookError`, which every module and area catches it by and a refusal is named by, and
`AppError` is the same class by the family's name. Each app's own refusals are its subclasses, Sift's
`SiftError`, Trace's `TraceError`, and the screening reader's here, `ScreeningError`.

A refusal that a script reacts to carries a code beside its words (i18ncodes, 31 October 2026), one of
`CODES`, so the page and the server's own modules test what was refused and never how a language words
it. The server's answer gives it as `code` beside `error` (`refusal`), and the words stay for the person,
agents and logs.

The standard library only.
"""
from __future__ import annotations

# Every code a refusal or warning carries, and what it means. A code is a fixed word in the API, never translated and
# never shown: the page tests it (shell.js `refusedAs`), and so does a module of the server's that catches a
# refusal of another's. A refusal no script reacts to carries none.
CODES = {
    "no_endpoint": "the server has no such route, so it is older than the page that asked",
    "unknown_op": "the route has no such op, so the server is older than the page that asked",
    "board_changed_outside": "the board changed in a conversation, so the canvas was kept in its History, not saved",
    "file_not_held": "the file a card sent earlier is no longer held, so it is to be sent whole again",
    "not_an_address": "the updates sign-up's address is not one, as the page's own check or the Worker's 400 says, so the field is marked",
    "progress_unreadable": "a participant's progress file will not read, so the page offers to move it aside and start their progress afresh",
    "busy": "another write holds the files' lock, so nothing was written",
    "unreadable_now": "a file the op reads could not be read at that moment (a file locked by another writer, one iCloud has not fetched yet, or a read that failed for the moment, never a torn file, which will not mend by waiting), so nothing was written and the same op can be tried again",
    "workbook_unreadable": "a wider search could not read this participant's workbook, so its results may be incomplete",
    "workbook_damaged": "a participant's workbook has been found damaged, so its recovery line is shown when a saved screen cannot reopen",
    "not_yours": "in a project worked on together another member works on that participant or GETs board",
    "replace_team": "a join would take the project out of its team into another, so it asks first and goes ahead on replace",
    "paused": "Working together is paused (idg-luxb, 21 December 2026), so nothing of it was done and no relay was asked",
    "relay_needs_approval": "the relay at idiograph.app starts a project only for a computer its operator has approved, so a request is to be sent first",
    "zotero_storage_full": "the Zotero library's file storage is full, so no more PDFs go up",
    # the agent log's (noholds, 13 November 2026): an op only the app does, refused for an agent, and the note of the
    # actions that waited for his yes, cleared when approvals were removed
    "app_only": "only the app does it, since no undo reaches it, so an agent was refused and nothing waits",
    "cleared": "not a refusal but a note that the actions which waited for the researcher's yes were dropped when approvals were removed",
}


class WorkbookError(Exception):
    """Something the person needs to read and act on, shown in the interface as written, and `code`, one of
    `CODES`, where a script reacts to it."""

    code = ""

    def __init__(self, *args, code: str = ""):
        super().__init__(*args)
        if code:
            self.code = code


# the family's name for it, the same class, which an app's own refusals take as their base
AppError = WorkbookError


class ScreeningError(AppError):
    """A screening of Sift's that cannot be read, said in one plain line (`screenings.py`)."""


def refusal(exc: BaseException) -> dict:
    """A refusal as the server answers it: its words as `error`, and its code beside them when it has one."""
    code = getattr(exc, "code", "")
    return {"error": str(exc), "code": code} if code else {"error": str(exc)}
