"""Area 459: starting a project on the relay needs the operator's approval where the relay asks for it (relayprivate,
13 December 2026, Adam's ruling of 12 December that the relay at idiograph.app is private).

The relay in relay/ runs on this computer through Miniflare, as area 342 runs it, once with APPROVAL on and once off.
What matters on the relay: with approval on a computer that was never approved is refused a new project (`approval
needed`); it asks with its name, institution, what it is for and an email, is answered with an id and `waiting`, asking
again gives the same request, and only that computer may read its state; a bad email or an empty name is refused; the
operator's key lists the requests and approves or declines, an approved computer starts a project and the record names
who started it and when, a declined one still cannot, a revoked starter cannot start another while the project it started
stays and works, and no key sees any of it; the relay without approval starts a project as it always did, answers a
request `not needed`, and still keeps the record of who started it.

The request-state route is also run alone in Node with a Counter and rate bindings that count the calls they are given
(relay/test/state_route.mjs): everything a call can be refused for without the one Counter is refused before it, and an
address is counted before the Counter is asked. The operator's usage counts every project the relay has ever known beside
the few it lists, and the starters' list its total.

On the app's side, through its own route, command line and MCP server: `request_state` says none before anything is sent;
a request with a bad email is refused in plain words with nothing sent; a dry run sends nothing; the request goes with
its four fields and the state reads waiting, then approved once the operator approves, and the project is then made by the
same call that was refused before, which carries the code `relay_needs_approval`. Skips where this computer has no node, no
Miniflare or no `cryptography`. Every name, address and key is made up here."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
from pathlib import Path

from . import support
from .support import check as said_check, skip


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900] if not isinstance(detail, str) else detail)

BAD = "made-up-operator-key-0123456789ab"


def start(scratch: Path, node: str, folder: Path, *extra: str, **more):
    from .a342_relay import KEY, free_port
    port = free_port()
    child = subprocess.Popen([node, str(support.source("relay/test/serve.mjs")), "--port", str(port), "--operator-key", KEY,
                              "--invite-limit", "1000", "--miniflare", str(folder),
                              "--test-limits", json.dumps({"projectsPerIp": 100, "projectsPerDay": 100,
                                                           "requestsPerIp": 100, **more}), *extra],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             cwd=str(scratch), encoding="utf-8", errors="replace")
    said, ready = [], threading.Event()

    def read():
        for line in child.stdout:
            said.append(line.rstrip())
            if line.startswith("ready "):
                ready.set()
    threading.Thread(target=read, daemon=True).start()
    return child, said, ready, f"http://127.0.0.1:{port}/relay/v1"


def stop(child) -> None:
    try:
        child.stdin.close()
    except OSError:
        pass
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=10)


def operator_post(url: str, route: str, body: dict | None = None, key: str | None = None) -> tuple:
    import http.client
    from urllib.parse import urlsplit
    from .a342_relay import KEY
    parts = urlsplit(url)
    conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=30)
    try:
        data = json.dumps(body or {}).encode()
        conn.request("POST", parts.path + route, body=data,
                     headers={"Authorization": f"Bearer {KEY if key is None else key}", "Content-Type": "application/json"})
        answer = conn.getresponse()
        return answer.status, json.loads(answer.read() or b"{}")
    finally:
        conn.close()


def state_route(node: str) -> None:
    """The request-state route run alone in Node with a Counter and rate bindings that count the calls they are given
    (relay/test/state_route.mjs, idg-6hp): what a call is refused for is refused before the one Counter is asked, and
    each call that reaches the rate binding is counted against its address first."""
    try:
        ran = subprocess.run([node, str(support.source("relay/test/state_route.mjs"))],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
    except subprocess.TimeoutExpired:
        return check("459: the request-state route runs on its own in Node", False, "no answer in 60 seconds")
    try:
        said = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return check("459: the request-state route runs on its own in Node", False, ran.stderr or ran.stdout)
    if isinstance(said, dict):
        return skip("459: the request-state route's order", said.get("skip", "no reason given"))
    for one in said:
        check(f"459: request state, {one['name']}", one["ok"], one["detail"])


def test_relay_approval(scratch: Path):
    print("\n459. Starting a project on the relay needs the operator's approval where the relay asks: the request, "
          "its state, approve, decline, revoke, the record of who started each, and the app's request flow (relayprivate)")
    node = shutil.which("node")
    if node:
        ui = subprocess.run([node, str(support.source("tests/areas/a459_invite.mjs"))],
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
        check("459: Home waits for approval on the right project through close, disconnect and switch, "
              "resumes once and rolls back only its own cancelled or declined start",
              ui.returncode == 0 and "Home invitation approval passed" in ui.stdout, ui.stderr or ui.stdout)
        state_route(node)
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return skip("459: the relay's approval", "no cryptography in this Python")
    from .a342_relay import miniflare_folder
    folder = miniflare_folder()
    if not node or not folder:
        return skip("459: the relay's approval", "no node or no Miniflare on this machine")
    on = start(scratch, node, folder, "--approval", "on")
    off = start(scratch, node, folder, staleAfter=0, restartKeepDays=0.00001)
    # retention in seconds: a request is kept 0.00005 of a day, about four seconds, after it is let go of
    short = start(scratch, node, folder, "--approval", "on", requestKeepDays=0.00005)
    # the reply email is kept 30 days after a decision, then blanked: here about three seconds
    mail = start(scratch, node, folder, "--approval", "on", emailKeepDays=0.00004)
    paused = start(scratch, node, folder, "--approval", "on", "--paused", "on")
    guarded = start(scratch, node, folder, "--approval", "on", "--require-request-key", "on",
                    "--starts-per-device", "2", "--projects-per-device", "1", "--request-state-limit", "3",
                    requestsWaiting=2, requestsPerIpv6Block=1)
    try:
        for child, said, ready, _url in (on, off, short, mail, guarded, paused):
            if not ready.wait(60):
                return check("459: the relay starts on this computer", False, " | ".join(said[-10:]))
        relay_side(on[3])
        app_side(scratch, on[3], off[3])
        open_side(off[3])
        keeping(short[3])
        email_kept(mail[3])
        request_and_start_guards(guarded[3])
        revoke_and_delete(on[3])
        revoke_delete_stub(node)
        paused_side(paused[3], off[3])
    finally:
        stop(paused[0])
        stop(on[0])
        stop(off[0])
        stop(short[0])
        stop(mail[0])
        stop(guarded[0])


PAUSED_LINE = "Working together is paused. Please contact me for details."


def paused_side(url: str, open_url: str) -> None:
    """The relay with the var PAUSED on (idg-luxb): a route of each kind is refused 503 with the word `paused` and the
    line, a socket upgrade too, the operator's routes still answer, and a relay with the var unset answers as before."""
    import http.client
    import socket
    from urllib.parse import urlsplit
    from .a342_relay import KEY
    parts = urlsplit(url)
    some = "a" * 32

    def call(base: str, method: str, route: str, body: bytes = b"{}", **headers):
        at = urlsplit(base)
        conn = http.client.HTTPConnection(at.hostname, at.port, timeout=30)
        try:
            conn.request(method, at.path + route, body=body if method != "GET" else None, headers=headers)
            answer = conn.getresponse()
            raw = answer.read()
            try:
                return answer.status, json.loads(raw or b"{}")
            except ValueError:
                return answer.status, {"raw": raw[:200].decode("utf-8", "replace")}
        finally:
            conn.close()

    routes = [("POST", "/projects"), ("GET", "/projects"), ("POST", "/requests"), ("GET", f"/requests/{some}"),
              ("POST", f"/invites/{some}"), ("GET", f"/invites/{some}"), ("PUT", f"/p/{some}/devices"),
              ("POST", f"/p/{some}/messages"), ("GET", f"/p/{some}/messages"), ("POST", f"/p/{some}/seen"),
              ("PUT", f"/p/{some}/blobs/{'b' * 20}"), ("GET", f"/p/{some}/blobs/{'b' * 20}")]
    wrong = []
    for method, route in routes:
        got = call(url, method, route)
        if got[0] != 503 or got[1].get("error") != "paused" or got[1].get("message") != PAUSED_LINE:
            wrong.append((method, route, got))
    check("459: paused, a route of each kind (new project, request, its state, invite, devices, messages, seen, blobs) "
          "answers 503 `paused` with the line", not wrong, wrong)
    # a socket upgrade is refused with the same 503, not upgraded
    sock = socket.create_connection((parts.hostname, parts.port), timeout=30)
    try:
        sock.sendall((f"GET {parts.path}/p/{some}/live HTTP/1.1\r\nHost: {parts.hostname}:{parts.port}\r\n"
                      "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                      "Sec-WebSocket-Version: 13\r\n\r\n").encode("ascii"))
        reply = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            reply += chunk
    finally:
        sock.close()
    text = reply.decode("utf-8", "replace")
    check("459: paused, a socket upgrade is refused 503 `paused` and never switched to a socket",
          text.startswith("HTTP/1.1 503") and "101" not in text.split("\r\n", 1)[0] and '"paused"' in text
          and PAUSED_LINE in text, text[:300])
    # the operator's own routes keep answering, with the key and without it
    seen = call(url, "GET", "/operator/usage", Authorization=f"Bearer {KEY}")
    requests = call(url, "GET", "/operator/requests?state=waiting", Authorization=f"Bearer {KEY}")
    nokey = call(url, "GET", "/operator/usage")
    check("459: paused, the operator's routes still answer (usage, requests) and still refuse a call with no key",
          seen[0] == 200 and "projects" in seen[1] and requests[0] == 200 and nokey[0] == 403
          and nokey[1].get("error") == "operator", [seen, requests, nokey])
    # and the same routes with the var unset are not paused
    free = call(open_url, "GET", f"/requests/{some}")
    check("459: with PAUSED unset the same route is not paused", free[1].get("error") != "paused", free)


def relay_side(url: str) -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import relay_transport as rt
    from .a342_relay import KEY, operator_call, refused

    def device():
        return rt.RelayTransport(Ed25519PrivateKey.generate(), url)

    ada, bo, cy = device(), device(), device()
    # nothing asked yet: no new project
    check("459: a computer never approved is refused a new project, `approval needed`",
          refused(ada.make_project) == (403, "approval needed"))
    asked = ada.request_approval("Ada Ames", "Hive University", "A study of beekeepers' winters", "ada@example.org")
    check("459: its request is answered with an id and waiting", asked["state"] == "waiting" and len(asked["request"]) == 32,
          asked)
    again = ada.request_approval("Someone Else", "Elsewhere", "Another purpose", "else@example.org")
    check("459: asking again gives the request it has, and writes no second", again == asked, again)
    check("459: its state reads waiting, and a new project is still refused",
          ada.approval_state(asked["request"]) == "waiting" and refused(ada.make_project) == (403, "approval needed"))
    check("459: another computer cannot read its state", refused(lambda: bo.approval_state(asked["request"])) == (404, "no request"))
    check("459: a relay in compatibility mode still accepts an older app's signed status check",
          ada._call("GET", f"/requests/{asked['request']}")["state"] == "waiting")
    check("459: a bad email and an empty name are refused, nothing kept",
          refused(lambda: bo.request_approval("Bo Bell", "", "Why", "not an address")) == (400, "email")
          and refused(lambda: bo.request_approval("  ", "", "Why", "bo@example.org")) == (400, "name")
          and refused(lambda: bo.request_approval("Bo Bell", "", " ", "bo@example.org")) == (400, "purpose")
          and operator_call(url, "GET", "/operator/requests")[1]["requests"].__len__() == 1)
    status, listed = operator_call(url, "GET", "/operator/requests?state=waiting")
    row = (listed.get("requests") or [{}])[0]
    check("459: the operator's key lists the request with its four fields, and no other key does",
          status == 200 and listed.get("approval") is True and listed.get("fields_source") == "applicant" and row.get("name") == "Ada Ames"
          and row.get("institution") == "Hive University" and row.get("email") == "ada@example.org"
          and row.get("state") == "waiting" and row.get("id") == asked["request"]
          and operator_call(url, "GET", "/operator/requests", key="wrong-key-0123456789abcdef")[0] == 403
          and operator_call(url, "GET", "/operator/requests", key=None)[0] == 403, listed)
    check("459: the operator approves, and the computer's state reads approved",
          operator_post(url, f"/operator/requests/{asked['request']}/approve")[1].get("state") == "approved"
          and ada.approval_state(asked["request"]) == "approved")
    project = ada.make_project()
    check("459: an approved computer starts a project", len(project) == 32, project)
    starters = operator_call(url, "GET", "/operator/starters")[1].get("starters") or []
    mine = next((s for s in starters if s["request"] == asked["request"]), {})
    check("459: the record names who started the project, the request and when",
          [p["project"] for p in mine.get("projects") or []] == [project] and mine.get("name") == "Ada Ames"
          and mine.get("institution") == "Hive University" and mine["projects"][0]["at"] > 1_700_000_000, starters)
    check("459: the reply email is kept after the request is decided, so the operator can write back",
          all(r["email"] for r in operator_call(url, "GET", "/operator/requests")[1]["requests"] if r["state"] != "waiting"),
          "email gone")
    # a restart is a start: recorded for an approved computer, refused for one that is not or no longer is
    operator_call(url, "DELETE", f"/operator/p/{project}")
    check("459: a project deleted leaves no record of who started it in the starters' list",
          next((x for x in operator_call(url, "GET", "/operator/starters")[1]["starters"] if x["request"] == asked["request"]), {})
          .get("projects") == [])
    check("459: an approved computer starts its deleted project again, and the restart is recorded",
          ada.make_project(project=project) == project
          and [p["project"] for x in operator_call(url, "GET", "/operator/starters")[1]["starters"]
               if x["request"] == asked["request"] for p in x["projects"]] == [project])
    # declined stays declined
    cy_asked = cy.request_approval("Cy Cole", "", "Interviews", "cy@example.org")
    operator_post(url, f"/operator/requests/{cy_asked['request']}/decline")
    check("459: a declined request reads declined and starts nothing",
          cy.approval_state(cy_asked["request"]) == "declined" and refused(cy.make_project) == (403, "approval needed"))
    # the project already there works for the lead whatever happens to the starter, and joining is by invite as before
    ada.set_devices(project, [ada.public_key, bo.public_key])
    revoked = operator_post(url, f"/operator/starters/{ada.device}/revoke")
    check("459: the operator revokes a starter: no new project from it, its state reads declined",
          revoked[1].get("revoked") == 1 and refused(ada.make_project) == (403, "approval needed")
          and ada.approval_state(asked["request"]) == "declined", revoked)
    check("459: the project it started stays and works, and the computer let in by invite reaches it",
          bo.send(project, b"sealed") == 1 and ada.fetch(project, 0)[0][2] == b"sealed")
    check("459: the starter's record stays after the revoke",
          any(x["state"] == "revoked" and x["projects"] for x in operator_call(url, "GET", "/operator/starters")[1]["starters"]))
    operator_call(url, "DELETE", f"/operator/p/{project}")
    check("459: a revoked computer cannot start its deleted project again either",
          refused(lambda: ada.make_project(project=project)) == (403, "approval needed"))
    check("459: revoking a computer that never asked is refused",
          operator_post(url, f"/operator/starters/{'0' * 32}/revoke")[0] == 404)
    usage = operator_call(url, "GET", "/operator/usage")[1]
    check("459: usage says approval is on and how many requests wait",
          usage.get("approval") is True and usage.get("requests_waiting") == 0, usage)


def keeping(url: str) -> None:
    """What a request holds is kept as long as it is needed and no longer (a relay whose retention is seconds): a
    declined or revoked request goes after its time from the decision, an approved one while its computer has a project
    and after its last is gone."""
    import time
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import relay_transport as rt
    from .a342_relay import operator_call

    def device():
        return rt.RelayTransport(Ed25519PrivateKey.generate(), url)

    def asking(dev, who):
        got = dev.request_approval(who, "Hive University", "A study", f"{who.lower()}@example.org")
        return got["request"]

    def ids():
        return {r["id"] for r in operator_call(url, "GET", "/operator/requests")[1]["requests"]}

    a, b, c, d = device(), device(), device(), device()
    ra, rb, rc, rd = asking(a, "Ada"), asking(b, "Bo"), asking(c, "Cy"), asking(d, "Dee")
    operator_post(url, f"/operator/requests/{ra}/approve")
    operator_post(url, f"/operator/requests/{rb}/decline")
    operator_post(url, f"/operator/requests/{rc}/approve")
    project = a.make_project()
    project_c = c.make_project()
    operator_post(url, f"/operator/starters/{c.device}/revoke")
    early = {r["id"]: r for r in operator_call(url, "GET", "/operator/requests")[1]["requests"]}
    check("459: waiting and decided requests keep their purpose before the deadline",
          all(early.get(r, {}).get("purpose") == "A study" for r in (ra, rb, rc, rd)), early)
    time.sleep(7)
    now = ids()
    check("459: a declined request goes after its time from the decision, an approved and a revoked one stay while "
          "their computer has a project", rb not in now and rc in now and ra in now, now)
    check("459: a waiting request still expires at its original deadline", rd not in now, now)
    rows = {r["id"]: r for r in operator_call(url, "GET", "/operator/requests")[1]["requests"]}
    check("459: the purpose expires for approved and revoked requests even while their projects stay",
          all(rows.get(r, {}).get("purpose") == "" for r in (ra, rc)), rows)
    check("459: expiring purpose preserves identity, original decision, and approval state",
          all(all(rows.get(r, {}).get(field) == early[r][field]
                  for field in ("name", "institution", "device", "state", "decided"))
              for r in (ra, rc))
          and a.approval_state(ra) == "approved" and c.approval_state(rc) == "declined", rows)
    listed = {x["request"]: x for x in operator_call(url, "GET", "/operator/starters")[1]["starters"]}
    check("459: approved and revoked starters keep their identities and project links",
          listed.get(ra, {}).get("name") == "Ada" and [p["project"] for p in listed[ra]["projects"]] == [project]
          and listed.get(rc, {}).get("name") == "Cy" and [p["project"] for p in listed[rc]["projects"]] == [project_c], listed)
    operator_call(url, "DELETE", f"/operator/p/{project}")
    operator_call(url, "DELETE", f"/operator/p/{project_c}")
    check("459: the record of who started a project goes with the project",
          all(not x["projects"] for x in operator_call(url, "GET", "/operator/starters")[1]["starters"] if x["request"] in (ra, rc)))
    time.sleep(7)
    now = ids()
    check("459: an approved and a revoked request go after their computer's last project is gone", ra not in now and rc not in now, now)


def email_kept(url: str) -> None:
    """The reply email stays for 30 days after a decision (here about three seconds), then is blanked, the request
    itself staying; one still waiting keeps its email."""
    import time
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import relay_transport as rt
    from .a342_relay import operator_call

    def listed():
        return {r["id"]: r for r in operator_call(url, "GET", "/operator/requests")[1]["requests"]}

    devs = [rt.RelayTransport(Ed25519PrivateKey.generate(), url) for _ in range(3)]
    ids = [d.request_approval(n, "Hive University", "A study", f"{n.lower()}@example.org")["request"] for d, n in zip(devs, ("Ada", "Bo", "Cy"))]
    operator_post(url, f"/operator/requests/{ids[0]}/approve")
    operator_post(url, f"/operator/requests/{ids[1]}/decline")
    now = listed()
    check("459: a decided request keeps its reply email at first", now[ids[0]]["email"] == "ada@example.org"
          and now[ids[1]]["email"] == "bo@example.org", now)
    decision = now[ids[0]]["decided"]
    time.sleep(2)
    operator_post(url, f"/operator/starters/{devs[0].device}/revoke")
    withdrawn = listed()[ids[0]]
    check("459: withdrawal keeps the original reply deadline", withdrawn["state"] == "revoked"
          and withdrawn["decided"] == decision, withdrawn)
    time.sleep(3)
    now = listed()
    check("459: after its time the reply email is blanked and the request stays, a waiting one keeping its email",
          now[ids[0]]["email"] == "" and now[ids[1]]["email"] == "" and now[ids[0]]["name"] == "Ada"
          and now[ids[2]]["email"] == "cy@example.org", now)


def open_side(url: str) -> None:
    import time
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import relay_transport as rt
    from .a342_relay import operator_call, refused
    dev = rt.RelayTransport(Ed25519PrivateKey.generate(), url)
    project = dev.make_project()
    check("459: a relay with approval off starts a project with no request, as before", len(project) == 32)
    check("459: it answers a request `not needed`",
          refused(lambda: dev.request_approval("Ada Ames", "", "Why", "ada@example.org")) == (409, "not needed"))
    listed = operator_call(url, "GET", "/operator/starters")[1].get("starters") or []
    check("459: an open project's inventory row has no starter device or request",
          len(listed) == 1 and listed[0]["state"] == "none" and listed[0]["device"] is None
          and listed[0]["request"] is None and listed[0]["projects"][0]["project"] == project, listed)
    time.sleep(1.1)
    second = dev.make_project()
    usage = operator_call(url, "GET", "/operator/usage")[1]
    in_usage = [p["project"] for p in usage["projects"]]
    listed = operator_call(url, "GET", "/operator/starters")[1]["starters"]
    check("459: an open project remains in the inventory after its usage row goes stale",
          usage.get("approval") is False and project not in in_usage and second in in_usage
          and {p["project"] for p in listed[0]["projects"]} == {project, second}, listed)
    check("459: the usage counts every project the relay knows beside the few it lists, and the starters' list its total",
          usage.get("project_count") == 1 and usage.get("known_projects") == 2
          and operator_call(url, "GET", "/operator/starters")[1].get("project_count") == 2, usage)
    final = operator_call(url, "DELETE", f"/operator/p/{project}?final=1")
    check("459: a final deletion removes a project from the inventory and its lead cannot restart it",
          final[0] == 200 and refused(lambda: dev.make_project(project=project)) == (404, "no record")
          and [p["project"] for p in operator_call(url, "GET", "/operator/starters")[1]["starters"][0]["projects"]] == [second]
          and operator_call(url, "GET", "/operator/usage")[1].get("known_projects") == 1, final)
    operator_call(url, "DELETE", f"/operator/p/{second}")
    time.sleep(1.1)
    check("459: a new recoverable deletion has a time limit on its restart record",
          refused(lambda: dev.make_project(project=second)) == (404, "no record"))


def request_and_start_guards(url: str) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timezone
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import relay_transport as rt
    from .a342_relay import operator_call, refused

    ada, bo, cy = (rt.RelayTransport(Ed25519PrivateKey.generate(), url) for _ in range(3))

    def ask(dev, ip):
        fields = {"name": "Andr\u0065\u0301\u202e", "institution": "Research\u200b group",
                  "purpose": "Analysis\nnotes", "email": "research@example.org", "key": rt.b64url(dev.public_key)}
        return dev._call("POST", "/requests", json.dumps(fields).encode(), headers={"CF-Connecting-IP": ip})

    request = ask(ada, "2001:db8:1234:100::1")["request"]
    call = f"/requests/{request}"
    check("459: protected status checks require the signing device's public key and accept its signed look",
          refused(lambda: ada._call("GET", call)) == (400, "key")
          and refused(lambda: ada._call("GET", call, headers={"X-Key": rt.b64url(bo.public_key)})) == (401, "device")
          and ada.approval_state(request) == "waiting"
          and refused(lambda: ada.approval_state(request)) == (429, "slow down"))
    check("459: a second IPv6 subnet within the same /48 shares that block's quota",
          refused(lambda: ask(bo, "2001:db8:1234:200::1")) == (429, "requests from here"))
    row = operator_call(url, "GET", "/operator/requests?state=waiting")[1]["requests"][0]
    check("459: applicant text is normalized and control characters removed before display",
          row["name"] == "André" and row["institution"] == "Research group" and row["purpose"] == "Analysis notes", row)
    operator_post(url, f"/operator/requests/{request}/approve")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: refused(ada.make_project), range(2)))
    check("459: concurrent approved starts share the device's attributed-project cap",
          sorted(results) == [(0, "taken"), (429, "starter limit")], results)
    project = next(p["project"] for s in operator_call(url, "GET", "/operator/starters")[1]["starters"]
                   for p in s["projects"])
    operator_call(url, "DELETE", f"/operator/p/{project}")
    check("459: deleting a project releases its attributed-project place but a restart uses a daily start",
          ada.make_project(project=project) == project and refused(ada.make_project) == (429, "starter limit"))
    ask(bo, "2001:db8:1235::1")
    ask(cy, "2001:db8:1236::1")
    new = rt.RelayTransport(Ed25519PrivateKey.generate(), url)
    day = datetime.now(timezone.utc).date().isoformat()
    route = f"/operator/requests/decline-waiting?day={day}"
    check("459: an authorized, day-specific bulk decline frees the full inbox without discarding requests",
          refused(lambda: ask(new, "2001:db8:1237::1")) == (429, "requests waiting")
          and operator_post(url, route, key="wrong-key-0123456789abcdef")[0] == 403
          and operator_post(url, route)[1].get("declined") == 2
          and ask(new, "2001:db8:1237::1")["state"] == "waiting")
    # the same inbox full again: one call declines every waiting request whatever its day (`?all=1`)
    # waiting now: `new`, left waiting by the check above, and `other`
    other = rt.RelayTransport(Ed25519PrivateKey.generate(), url)
    ask(other, "2001:db8:1240::1")
    more = rt.RelayTransport(Ed25519PrivateKey.generate(), url)
    full = refused(lambda: ask(more, "2001:db8:1241::1"))
    bare = operator_post(url, "/operator/requests/decline-waiting")
    waiting = len(operator_call(url, "GET", "/operator/requests?state=waiting")[1]["requests"])
    check("459: the operator declines every waiting request in one call with `?all=1`, and only with the key and a "
          "plain `all=1`: no key, a wrong key, no choice, both choices and another value change nothing",
          full == (429, "requests waiting") and bare[0] == 400
          and operator_post(url, "/operator/requests/decline-waiting?all=1", key="")[0] == 403
          and operator_post(url, "/operator/requests/decline-waiting?all=1", key="wrong-key-0123456789abcdef")[0] == 403
          and operator_post(url, f"/operator/requests/decline-waiting?all=1&day={day}")[0] == 400
          and operator_post(url, "/operator/requests/decline-waiting?all=yes")[0] == 400
          and len(operator_call(url, "GET", "/operator/requests?state=waiting")[1]["requests"]) == waiting == 2
          and operator_post(url, "/operator/requests/decline-waiting?all=1")[1].get("declined") == 2
          and not operator_call(url, "GET", "/operator/requests?state=waiting")[1]["requests"]
          and ask(more, "2001:db8:1241::1")["state"] == "waiting", (full, bare, waiting))


def revoke_and_delete(url: str) -> None:
    """The operator ends a starter's approval and deletes every project it started in one call: a dry run lists them and
    changes nothing, and only the key with `confirm=1` deletes (`final=1` as well keeps no restart record)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import relay_transport as rt
    from .a342_relay import operator_call, refused

    def approved(name):
        dev = rt.RelayTransport(Ed25519PrivateKey.generate(), url)
        asked = dev.request_approval(name, "Hive University", "Winter bees", f"{name.lower()}@example.org")
        operator_post(url, f"/operator/requests/{asked['request']}/approve")
        return dev, asked["request"]

    def starters():
        return operator_call(url, "GET", "/operator/starters")[1]

    def known():
        return operator_call(url, "GET", "/operator/usage")[1]["known_projects"]

    taker, taken = approved("Taker")
    keeper, kept = approved("Keeper")
    mine = [taker.make_project(), taker.make_project()]
    theirs = keeper.make_project()
    route = f"/operator/starters/{taker.device}/revoke-delete"
    before, count = starters(), known()
    dry = operator_post(url, route)
    check("459: a dry run lists the projects a starter began and what would end, and changes nothing",
          dry[0] == 200 and dry[1].get("dry_run") is True and dry[1].get("state") == "approved"
          and dry[1].get("would_revoke") == 1
          and sorted(p["project"] for p in dry[1]["would_delete"]) == sorted(mine)
          and starters() == before and known() == count
          and taker.approval_state(taken) == "approved", dry)
    check("459: the revoke-and-delete route needs the operator key, a plain `confirm=1`, and `confirm` before `final`; "
          "refused, nothing changes",
          operator_post(url, route, key="")[0] == 403 and operator_post(url, route + "?confirm=1", key="")[0] == 403
          and operator_post(url, route + "?confirm=1", key="wrong-key-0123456789abcdef")[0] == 403
          and operator_post(url, route + "?confirm=yes")[0] == 400 and operator_post(url, route + "?final=1")[0] == 400
          and operator_post(url, route + "?confirm=1&final=2")[0] == 400
          and operator_post(url, f"/operator/starters/{'0' * 32}/revoke-delete")[0] == 404
          and operator_post(url, f"/operator/starters/{'0' * 32}/revoke-delete?confirm=1")[0] == 404
          and starters() == before and known() == count and taker.approval_state(taken) == "approved")
    done = operator_post(url, route + "?confirm=1")
    after = {x["device"]: x for x in starters()["starters"]}
    check("459: with `confirm=1` the approval ends and every project it started is deleted, another starter's untouched",
          done[0] == 200 and done[1].get("revoked") == 1 and done[1].get("complete") is True and done[1].get("final") is False
          and sorted(d["project"] for d in done[1]["deleted"]) == sorted(mine)
          and after[taker.device]["state"] == "revoked" and not after[taker.device]["projects"]
          and [p["project"] for p in after[keeper.device]["projects"]] == [theirs]
          and known() == count - 2 and refused(taker.make_project) == (403, "approval needed"), done)
    check("459: the same call again deletes nothing more",
          operator_post(url, route + "?confirm=1")[1].get("deleted") == [] and known() == count - 2)
    final = operator_post(url, f"/operator/starters/{keeper.device}/revoke-delete?confirm=1&final=1")
    operator_post(url, f"/operator/requests/{kept}/approve")
    check("459: with `final=1` too the delete keeps no restart record, even for a computer approved again",
          final[1].get("final") is True and [d["project"] for d in final[1]["deleted"]] == [theirs]
          and refused(lambda: keeper.make_project(project=theirs)) == (404, "no record") and known() == count - 3, final)
    softer, softer_request = approved("Softer")
    soft = softer.make_project()
    plain = operator_post(url, f"/operator/starters/{softer.device}/revoke-delete?confirm=1")
    operator_post(url, f"/operator/requests/{softer_request}/approve")
    check("459: without `final` a computer approved again can restart what was deleted, as the single delete allows",
          [d["project"] for d in plain[1]["deleted"]] == [soft] and softer.make_project(project=soft) == soft, plain)


def revoke_delete_stub(node: str) -> None:
    """The revoke-and-delete route run alone in Node with a Counter and project objects that say what they are given
    (relay/test/revoke_delete_route.mjs): a project still being made is never erased and is listed busy, an erase that
    throws is listed failed, and either leaves `complete` false."""
    try:
        ran = subprocess.run([node, str(support.source("relay/test/revoke_delete_route.mjs"))],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        said = json.loads(ran.stdout.strip().splitlines()[-1])
    except (subprocess.TimeoutExpired, ValueError, IndexError):
        return check("459: the revoke-and-delete route runs on its own in Node", False, "no answer")
    if isinstance(said, dict):
        return skip("459: the revoke-and-delete route's stand-ins", said.get("skip", "no reason given"))
    for one in said:
        check(f"459: revoke and delete, {one['name']}", one["ok"], one["detail"])


def app_side(scratch: Path, url: str, off_url: str) -> None:
    import cli
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import team
    from workbook import WorkbookError
    from .a342_relay import operator_call

    base = scratch / "relay-approval-459"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    cfg = base / "config.json"
    cfg.write_text(json.dumps({"projects": [], "interviewer": "Interviewer", "your_name": "Dee", "corpus": "",
                               "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH)
    server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH = cfg, None, None
    try:
        def waiting() -> int:
            return len(operator_call(url, "GET", "/operator/requests")[1].get("requests") or [])

        before = waiting()
        got = routes.api_team({"op": "request_state", "relay_url": url})
        check("459: the app's request_state says none before anything is sent", got["approval"]["state"] == "none", got)
        fields = {"op": "request", "relay_url": url, "name": "Dee Dunn", "institution": "Hive University",
                  "purpose": "Winter bees, a shared study", "email": "dee@example.org"}
        refusal = ""
        try:
            routes.api_team(dict(fields, email="dee at example"))
        except WorkbookError as exc:
            refusal = str(exc)
        check("459: a bad email is refused in plain words with nothing sent", "email address" in refusal and waiting() == before, refusal)
        dry = routes.api_team(dict(fields, dry_run=True))
        check("459: a dry run checks the four and sends nothing", dry.get("dry_run") is True and waiting() == before, dry)
        # the call the page makes first: refused with the code the page reacts to
        dev = team.device(make=True)
        code, said = "", ""
        try:
            team.made_on_relay({"route": "relay", "relay_url": url}, dev)
        except team.TeamError as exc:
            code, said = exc.code, str(exc)
        check("459: a project not yet approved is refused with the code the page reacts to, in plain words",
              code == "relay_needs_approval" and "approved" in said, f"{code} {said}")
        sent = routes.api_team(fields)
        request = sent["approval"]["request"]
        check("459: the request goes with its four fields and reads waiting",
              sent["approval"]["state"] == "waiting" and waiting() == before + 1
              and any(r["email"] == "dee@example.org" and r["name"] == "Dee Dunn" and r["id"] == request
                      for r in operator_call(url, "GET", "/operator/requests")[1]["requests"]), sent)
        check("459: asked about again it still reads waiting, the request kept on this computer",
              routes.api_team({"op": "request_state", "relay_url": url})["approval"] == sent["approval"])
        operator_post(url, f"/operator/requests/{request}/approve")
        check("459: once approved the state reads approved",
              routes.api_team({"op": "request_state", "relay_url": url})["approval"]["state"] == "approved")
        note = team.made_on_relay({"route": "relay", "relay_url": url}, dev)
        check("459: the same call that was refused now makes the project", len(note.get("project", "")) == 32, note)
        # the command line and the MCP server
        code, out, err = cli.run(["--config", str(cfg), "--json", "team", "request-state", "--relay-url", url])
        got = json.loads(out) if out.strip() else {}
        check("459: the command line reads the request's state", code == 0 and got.get("approval_state") == "approved",
              f"{code} {out} {err}")
        code, out, err = cli.run(["--config", str(cfg), "--json", "team", "request", "--name", "Dee Dunn", "--purpose", "Why",
                                  "--email", "nope", "--relay-url", url])
        check("459: the command line's request refuses a bad email and sends nothing",
              code != 0 and waiting() == before + 1, f"{code} {out} {err}")
        names = {t["name"] for t in mcp_server.tools_for("idiograph")}
        check("459: the MCP server has both tools", {"team_request", "team_request_state"} <= names, sorted(names)[:5])
        # characters are counted as the page and the relay count them, in UTF-16 units: 70 emoji are 140
        long_name = ""
        try:
            routes.api_team(dict(fields, name="\U0001F41D" * 70, relay_url=url))
        except WorkbookError as exc:
            long_name = str(exc)
        check("459: a name of 70 astral characters is 140 units and refused as too long, as the relay would",
              "too long" in long_name, long_name)
        # a request the relay has let go of reads none, the held id dropped, so the form comes back instead of a wait
        team.approval_keep(url, {"request": "1" * 32, "at": "x"})
        lost = routes.api_team({"op": "request_state", "relay_url": url})
        check("459: the same with the relay's 404 itself: none, held id dropped", lost["approval"]["state"] == "none"
              and team.approval_held(url) == {}, lost)
        # a relay that asks for no approval is allowed, for a request and for a held id alike
        sent = routes.api_team(dict(fields, relay_url=off_url))
        team.approval_keep(off_url, {"request": "2" * 32, "at": "x"})
        looked = routes.api_team({"op": "request_state", "relay_url": off_url})
        check("459: a relay that asks for no approval reads allowed, so the refused call is made again",
              sent["approval"]["state"] == "allowed" and looked["approval"]["state"] == "allowed", [sent, looked])
        # the request goes to the relay the project uses, not idiograph.app's
        import relay_transport as rt
        kept_url, rt.RELAY_URL = rt.RELAY_URL, "http://127.0.0.1:1/relay/v1"
        try:
            root = base / "Winter bees"
            root.mkdir()
            (root / server_mod.PROJECT_FILE).write_text(json.dumps({"name": "Winter bees"}), encoding="utf-8")
            team.write_team(root, {"on": True, "route": "relay", "relay_url": url})
            cfg.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Interviewer", "your_name": "Dee",
                                       "corpus": "", "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
            # another computer, so its request is a new one
            team.DEVICE_PATH = base / "eve-device.json"
            n = waiting()
            theirs = routes.api_team({"op": "request", "root": str(root), "name": "Eve Ellis", "institution": "",
                                      "purpose": "Own relay", "email": "eve@example.org"})
            check("459: the request of a project goes to that project's relay",
                  theirs["approval"]["state"] == "waiting" and waiting() == n + 1
                  and team.approval_held(url).get("request") == theirs["approval"]["request"]
                  and team.approval_held("") == {}, theirs)
        finally:
            rt.RELAY_URL = kept_url
            team.DEVICE_PATH = None
        from family import i18n
        shown = i18n.fill((Path(__file__).resolve().parents[2] / "apps/idiograph/static/idiograph.html").read_text(encoding="utf-8"))
        line = re.search(r'<p class="fineprint wt-first" id="wt-appr-use">(.*?)</p>', shown, re.S)
        line = line.group(1) if line else ""
        check("459: the form's acceptable use line has its words \"acceptable use policy\" as a link to the site's page, "
              "and reads as one sentence round it",
              'under an <a href="https://idiograph.app/acceptable-use" target="_blank" rel="noopener">acceptable use policy</a>. Who starts a project' in line
              and re.sub(r"<[^>]+>", "", line).startswith("Use of the relay at idiograph.app is under an acceptable use policy. Who starts"), line)
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH = kept
