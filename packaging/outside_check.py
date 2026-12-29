#!/usr/bin/env python3
"""The outside check of Idiograph's live estate (outsidecheck, 18 December 2026, idg-sp2w, from the two red-team reports
of 17 December, idg-cuph).

    python3 packaging/outside_check.py                 # every check
    python3 packaging/outside_check.py --only web,dns  # some classes
    python3 packaging/outside_check.py --list          # the table: what each asks and what answer it expects
    python3 packaging/outside_check.py --weekly-scan   # the weekly checks too: the secret scan (needs gitleaks), the
                                                       # Wayback Machine's captures and the binary files' metadata

It runs on a schedule from GitHub's runners (.github/workflows/outside-check.yml), never from the maintainer's address,
and exits 1 with one line per check that failed: its class, the URL and what came back. GitHub then emails the failure
(docs/internals.md, "The outside check"). Everything it asks is an outside question a stranger could ask: a GET, a HEAD
or an OPTIONS, no credential, nothing written. The estate (idiograph.app, www, the feedback host) is asked about one a
second, one request at a time, each with a User-Agent that names the check and the repository. The one relay request,
the operator route with no key, waits two seconds. A 429, a Cloudflare challenge or a block ends the rest of its class
and fails the run as BLOCKED, since a monitor that is turned away sees nothing; an answer the check expects, a 401, a
403 or a 404, is an answer and not a block. The Monday run also asks the Wayback Machine which pages it captured, and
reads the checkout's binary files for metadata. A third party that does not answer (DNS over HTTPS, the certificate log, the
GitHub API) leaves its check UNCHECKED, printed and counted, and does not fail the run.

The standard library only. The expectations were read from the live answers on 18 December 2026 before they were written.

A check is one row of ASKS, DNS_ASKS or one function of the classes below. To add one, add its row (docs/internals.md).
The script's own logic is checked on canned answers by area 498.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import http.client
import io
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "Pharkie/idiograph"
SITE = "https://idiograph.app"
WWW = "https://www.idiograph.app"
PACE = 1.0            # seconds between two requests, any host
PACE_RELAY = 2.0      # the relay's own, a Worker with per-address limits (idg-cuph, Adam, 16 December)
TIMEOUT = 20
WAYBACK_TIMEOUT = 90     # the archive's list has taken 25 s to answer when it answers at all
WAYBACK_RETRY_WAIT = 30  # seconds before the one more try the archive gets
MAX_BODY = 400_000_000   # a log zip is read whole; no answer of the estate is near it
GITHUB = "https://api.github.com"
DOH = "https://cloudflare-dns.com/dns-query"
CT = "https://api.certspotter.com/v1/issuances"
GITLEAKS_VERSION = "8.30.1"
GITLEAKS_IGNORE = ROOT / "packaging" / "outside_check.gitleaksignore"
GITLEAKS_CONFIG = ROOT / "packaging" / "outside_check.gitleaks.toml"
# Added to the config for the scan of the Actions logs alone: the invented wrong operator key of area 459, as the whole
# secret (idg-499d). It takes no path rule, because gitleaks' `dir` mode skips a whole file that a global allowlist's path
# matches, even with condition = "AND". The history scan keeps the tighter rule in the config (tests/areas only).
# The old area 173 throwaway public key in release run 51352605088, job 158651841580 (idg-f6iw).
# Gitleaks decodes its base64 and matches only "key: <public key id>"; that exact match alone is exempt in logs.
# Area 173 no longer prints generated keys.
HISTORICAL_PUBLIC_ID = "E30BFD71561CB8E2"
LOG_ALLOWLIST = f'''
[[allowlists]]
description = "The invented wrong operator key of area 459, as it prints in an Actions log"
regexTarget = "secret"
regexes = ["""^wrong-key-0123456789abcdef$"""]

[[allowlists]]
description = "The exact decoded area 173 throwaway public key id in release run 51352605088"
regexTarget = "match"
regexes = ['^key: {HISTORICAL_PUBLIC_ID}$']
'''
RUN_WINDOW_HOURS = 26   # the daily run looks at the Actions runs made since the last one, with two hours to spare
EVENT_WINDOW_HOURS = 32  # pushes looked at: a day, two hours to spare and the events API's lag, up to six hours
EVENT_PAGES = 3          # GitHub gives at most 300 events
PR_SLACK_MINUTES = 10   # a run and its pull request are made seconds apart, in either order, and closed the same way
DEADLINE_DAILY = 720    # seconds: the daily job's timeout-minutes is 15, and one request can still take TIMEOUT after this
DEADLINE_WEEKLY = 2400  # seconds: the weekly job's timeout-minutes is 45

# what the red-team found nothing in, as classes. Each is one thing a stranger tries.
CLASSES = {
    "web-paths": "paths that must stay 404 (version control, config, source maps, archives, worker sources)",
    "web-auth": "admin and operator routes that must refuse without a key, unknown paths that must 404",
    "web-cors": "no CORS reflection on /api/updates/*",
    "web-robots": "robots.txt names no secret path",
    "web-headers": "the holding site's security headers and its security.txt",
    "dns": "no host beyond the known ones and no CNAME to a service no longer in use",
    "mail": "the DMARC record is there with a report address and a policy",
    "repo-workflows": "every workflow action pinned to a commit, no pull_request_target, read-only permissions",
    "repo-key": "each release's latest.json is signed by the key the app trusts",
    "repo-runs": "no Actions run on a commit that no public ref holds",
    "repo-pushes": "no push whose commit no public ref holds (a force push or a deleted branch)",
    "secrets": "the weekly secret scan: every ref and the week's Actions logs",
    "site-archive": "weekly: each page the Wayback Machine captured is still served",
    "repo-metadata": "weekly: no GPS, author or home folder path in the repository's binary files",
}
WEEKLY_ONLY = {"secrets", "site-archive", "repo-metadata"}
GROUPS = {   # --only takes a class or one of these
    "web": ("web-paths", "web-auth", "web-cors", "web-robots", "web-headers"),
    "repo": ("repo-workflows", "repo-key", "repo-runs", "repo-pushes"),
}

HOLDING_HEADERS = {   # name: what its value must hold (idg-1zh3)
    "strict-transport-security": "max-age=",
    "x-content-type-options": "nosniff",
    "referrer-policy": "-origin",
    "permissions-policy": "camera=()",
    "content-security-policy": "frame-ancestors 'none'",
}

# paths that must stay 404 on the holding site (redteam-web, "Classes tried that found nothing")
PATHS_404 = (
    "/.env", "/.git/config", "/.git/HEAD",
    "/wrangler.jsonc", "/wrangler.toml", "/package.json", "/package-lock.json", "/config.json", "/.vscode/settings.json",
    "/.DS_Store", "/worker.js", "/test-worker.mjs", "/.assetsignore", "/README.md", "/.wrangler", "/_headers",
    "/clips.js.map", "/app.js.map",
    "/backup.zip", "/site.zip", "/idiograph.zip",
    "/definitely-not-a-page-0f3a",
)

# DNS: the names that exist, and the guesses that must not (28 of them, as the red-team tried, and two more)
DNS_KNOWN = ("idiograph.app", "www.idiograph.app", "ses.idiograph.app", "_dmarc.idiograph.app",
             "cf2024-1._domainkey.idiograph.app")
DNS_GUESSES = ("relay", "updates", "api", "download", "downloads", "feedback", "staging", "dev", "test", "mail", "smtp",
               "ftp", "admin", "app", "beta", "cdn", "static", "assets", "docs", "status", "blog", "git", "old", "new",
               "vpn", "portal", "support", "files")
CLOUDFLARE_NETS = tuple(ipaddress.ip_network(n) for n in (   # cloudflare.com/ips, which change rarely and never to a stranger
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18",
    "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22", "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32",
    "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32"))
CNAME_OK = (".cloudflare.net", ".amazonses.com")   # the services in use: Cloudflare's, and SES's DKIM and bounce hosts
CT_OK = {"idiograph.app", "*.idiograph.app", "www.idiograph.app", "*.www.idiograph.app"}   # the names a certificate has held

# Actions runs on a commit that no public ref holds, and that were looked at and found harmless (a branch pushed and
# deleted on 17 November, redteam-public INFO 1). A prefix of the sha each.
KNOWN_ORPHANS = ("316694757f", "fc9af08455")

# Pages the Wayback Machine may have captured that the site dropped on purpose, each with why. A path is added here in
# the commit that removes it. Matched whole.
REMOVED_PATHS = (
    "/email/idiograph-lockup@2x.png", "/email/idiograph-lockup-dark@2x.png",   # renamed to -2x, 23 November (train 362)
    *(f"/features/{n}{d}.webp" for n in ("f1-steps", "f3-import", "f4-tables", "f5-coding", "f6-trajectories")
      for d in ("", "-dark")),                                                 # the Features page's pictures, 11 November
)
NOT_PAGES = ("/api/", "/relay/", "/cdn-cgi/")   # Workers' routes and Cloudflare's own, not files of the site
WAYBACK = ("https://web.archive.org/cdx/search/cdx?url=idiograph.app%2F*&output=json&fl=original"
           "&filter=statuscode%3A200&collapse=urlkey&limit=")
WAYBACK_LIMIT = 500

WORKFLOWS = ".github/workflows"


def feedback_host(root: Path = ROOT) -> str:
    """The feedback collector's address, read where the app has it (family/server.py's FEEDBACK_URL), so there is one."""
    try:
        text = (root / "family" / "server.py").read_text(encoding="utf-8")
    except OSError:
        return ""
    found = re.search(r'FEEDBACK_URL\s*=\s*"(https://[^"/]+)', text)
    return found.group(1) if found else ""


# ───────────────────────────────────────────────────────────────── what each asks, and what it expects ──
@dataclass
class Ask:
    """One outside request and its expected answer: one row of the table."""
    cls: str
    source: str                  # the red-team class or the bead it came from
    asks: str                    # in words
    url: str
    status: tuple = (200,)       # any of these
    method: str = "GET"
    send: dict = field(default_factory=dict)
    has_headers: dict = field(default_factory=dict)   # header name: a text its value holds
    no_headers: tuple = ()                            # header names that must not be there
    body_has: tuple = ()
    body_lacks: tuple = ()
    check: object = None         # a function(response) -> problem text or "", for what a row cannot say

    def expects(self) -> str:
        out = f"{self.method} -> {'/'.join(str(s) for s in self.status)}"
        out += "".join(f", {k} holds {v!r}" for k, v in self.has_headers.items())
        out += "".join(f", no {k}" for k in self.no_headers)
        out += "".join(f", body has {v!r}" for v in self.body_has) + "".join(f", body lacks {v!r}" for v in self.body_lacks)
        return out


def security_txt_problem(response) -> str:
    """security.txt must give a contact and an Expires that is still ahead (RFC 9116)."""
    text = response.text()
    if "Contact:" not in text:
        return "no Contact line"
    found = re.search(r"^Expires:\s*(\S+)", text, re.M)
    if not found:
        return "no Expires line"
    try:
        when = datetime.datetime.fromisoformat(found[1].replace("Z", "+00:00"))
    except ValueError:
        return f"Expires {found[1]!r} is not a date"
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    return "" if when > datetime.datetime.now(datetime.timezone.utc) else f"Expires {found[1]} has passed"


def robots_problem(response) -> str:
    """robots.txt must not list a path (a Disallow or Allow of anything but the whole site): a list of secrets."""
    paths = [m[1] for m in re.finditer(r"^\s*(?:Disallow|Allow)\s*:\s*(\S*)", response.text(), re.M | re.I)]
    named = [p for p in paths if p not in ("", "/")]
    return f"it names {named[:5]}" if named else ""


def asks(feedback: str = "") -> list:
    """The estate's table. `feedback` is the feedback collector's origin."""
    table = []
    for host in (SITE, WWW):
        for path in PATHS_404 if host == SITE else PATHS_404[:3]:
            table.append(Ask("web-paths", "redteam-web: classes tried that found nothing",
                             f"{path} is not served", host + path, status=(404,)))
        table.append(Ask("web-headers", "idg-1zh3",
                         "the holding page carries the security headers", host + "/", has_headers=HOLDING_HEADERS,
                         body_has=("<html",)))
        table.append(Ask("web-headers", "idg-1zh3", "a 404 carries them too", host + "/not-here-0f3a", status=(404,),
                         has_headers=HOLDING_HEADERS))
    table.append(Ask("web-headers", "idg-jdo5", "security.txt is served and in date",
                     SITE + "/.well-known/security.txt", has_headers={"content-type": "text/plain"},
                     body_has=("Contact:",), check=security_txt_problem))
    table.append(Ask("web-robots", "redteam-web: robots.txt", "robots.txt names no path",
                     SITE + "/robots.txt", check=robots_problem))
    for path in ("/admin/count", "/admin/recipients"):
        table.append(Ask("web-auth", "redteam-web: INFO, privileged routes", f"the updates {path} refuses with no key",
                         SITE + "/api/updates" + path, status=(401,), has_headers={"www-authenticate": "Bearer"},
                         body_has=('"token"',)))
    table.append(Ask("web-auth", "redteam-web: unknown paths", "an unknown updates path is a 404",
                     SITE + "/api/updates/not-a-route-0f3a", status=(404,), body_has=('"path"',)))
    table.append(Ask("web-auth", "redteam-web: INFO, privileged routes", "the relay's operator route refuses with no key",
                     SITE + "/relay/v1/operator/usage", status=(403,), body_has=('"operator"',)))
    if feedback:
        table.append(Ask("web-auth", "redteam-web: LOW 2, idg-eh55", "the feedback notes read refuses with no key",
                         feedback + "/v1/notes", status=(401,), has_headers={"www-authenticate": "Bearer"}))
        table.append(Ask("web-auth", "redteam-web: unknown paths", "the feedback host's root is a 404",
                         feedback + "/", status=(404,)))
    evil = {"Origin": "https://evil.example"}
    table.append(Ask("web-cors", "redteam-web: CORS", "a preflight from a stranger's origin is not allowed",
                     SITE + "/api/updates/subscribe", method="OPTIONS", status=(200, 204, 401, 403, 404, 405),
                     send={**evil, "Access-Control-Request-Method": "POST"},
                     no_headers=("access-control-allow-origin", "access-control-allow-credentials")))
    table.append(Ask("web-cors", "redteam-web: CORS", "an answer to a stranger's origin does not reflect it",
                     SITE + "/api/updates/admin/count", status=(401,), send=evil,
                     no_headers=("access-control-allow-origin", "access-control-allow-credentials")))
    return table


# ───────────────────────────────────────────────────────────────── the answers ──
class Response:
    def __init__(self, status=0, headers=None, body=b"", error="", url=""):
        self.status = status
        self.headers = {k.lower(): v for k, v in (headers or {}).items()}
        self.body = body
        self.error = error
        self.url = url

    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    def blocked(self) -> str:
        """Why this answer is a block or a challenge and not an answer, or ''."""
        if self.status == 429:
            return "429 too many requests"
        if "cf-mitigated" in self.headers:
            return f"Cloudflare {self.headers['cf-mitigated']}"
        head = self.text()[:2000].lower()
        if self.status in (403, 503) and any(m in head for m in ("just a moment", "cf-chl", "attention required", "captcha")):
            return "a challenge page"
        return ""


TIME_UP = "the run's time is up"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _FollowWithoutCredential(urllib.request.HTTPRedirectHandler):
    """A redirect that is followed (a download's) leaves the token behind: it goes to api.github.com and nowhere else."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            for name in [h for h in new.headers if h.lower() == "authorization"]:
                del new.headers[name]
            new.unredirected_hdrs.pop("Authorization", None)
        return new


class Fetcher:
    """The only place a request leaves. Paced, one at a time, counted, and named in its User-Agent."""

    def __init__(self, pace: float = PACE, relay_pace: float = PACE_RELAY, clock=time.monotonic, sleep=time.sleep,
                 deadline: float = 0.0):
        self.pace, self.relay_pace, self.clock, self.sleep = pace, relay_pace, clock, sleep
        self.count = 0
        self.last = None
        self.log = []
        self.deadline = clock() + deadline if deadline else 0.0   # the run's own end, in `clock`'s time; 0 is none

    def remaining(self) -> float:
        """Seconds left to the run's deadline (infinite when it has none)."""
        return self.deadline - self.clock() if self.deadline else float("inf")

    def _wait(self, url: str) -> None:
        gap = self.relay_pace if "/relay/" in url else self.pace
        if self.last is not None:
            late = self.last + gap - self.clock()
            if late > 0:
                self.sleep(late)

    def request(self, method: str, url: str, check_id: str, send=None, follow=False, token: str = "",
                timeout: float = TIMEOUT) -> Response:
        if self.remaining() <= 0:
            return Response(error=TIME_UP, url=url)   # nothing is asked after the deadline; each check says UNCHECKED
        self._wait(url)
        headers = {"User-Agent": f"idiograph-outside-check/{check_id} (+https://github.com/{REPO}; scheduled monitor)",
                   **(send or {})}
        if token and url.startswith(GITHUB + "/"):
            headers["Authorization"] = f"Bearer {token}"   # only to the GitHub API, never to a redirect or another host
        req = urllib.request.Request(url, method=method, headers=headers)
        opener = urllib.request.build_opener(_FollowWithoutCredential if follow else _NoRedirect)
        self.count += 1
        try:
            try:
                raw = opener.open(req, timeout=max(1.0, min(timeout, self.remaining())))
                out = Response(raw.status, dict(raw.headers), raw.read(MAX_BODY), url=url)
                if getattr(raw, "length", 0):   # closed short of its Content-Length, which a bounded read does not raise
                    raise http.client.IncompleteRead(out.body, raw.length)
            except urllib.error.HTTPError as err:
                out = Response(err.code, dict(err.headers), err.read(MAX_BODY), url=url)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as err:
            out = Response(error=f"{type(err).__name__}: {err}", url=url)
        self.last = self.clock()
        self.log.append((method, url, out.status))
        return out


# ───────────────────────────────────────────────────────────────── results ──
@dataclass
class Outcome:
    cls: str
    what: str
    status: str          # "ok", "FAIL", "UNCHECKED", "BLOCKED"
    detail: str = ""
    url: str = ""
    soft: bool = False   # an UNCHECKED that no run counts as a failure (a third party that is often down)

    def line(self) -> str:
        return f"{self.status} [{self.cls}] {self.url or self.what}: {self.detail or self.what}"


class Run:
    def __init__(self, fetcher: Fetcher, root: Path = ROOT, token: str = "", now=None):
        self.f, self.root, self.token = fetcher, root, token
        self.now = now or datetime.datetime.now(datetime.timezone.utc)
        self.out: list[Outcome] = []
        self.stopped: dict = {}   # class: why

    def add(self, cls, what, status, detail="", url="", soft=False):
        self.out.append(Outcome(cls, what, status, detail, url, soft))

    def remaining(self) -> float:
        return getattr(self.f, "remaining", lambda: float("inf"))()

    def late(self) -> bool:
        """True once the run's deadline has passed: the checks left are UNCHECKED, never a job that timed out."""
        return self.remaining() <= 0

    def asked(self, cls: str) -> bool:
        """False when the class has been stopped (a block), and a line says it was not asked."""
        return cls not in self.stopped


def judge(ask: Ask, response: Response) -> str:
    """What is wrong with an answer, or ''."""
    if response.error:
        return f"no answer ({response.error})"
    problems = []
    if response.status not in ask.status:
        problems.append(f"status {response.status}, expected {'/'.join(str(s) for s in ask.status)}")
    for name, want in ask.has_headers.items():
        have = response.headers.get(name.lower())
        if have is None:
            problems.append(f"no {name} header")
        elif want.lower() not in have.lower():
            problems.append(f"{name} is {have[:80]!r}, expected it to hold {want!r}")
    for name in ask.no_headers:
        if name.lower() in response.headers:
            problems.append(f"{name} is there: {response.headers[name.lower()][:80]!r}")
    text = response.text()
    for want in ask.body_has:
        if want.lower() not in text.lower():
            problems.append(f"body lacks {want!r}")
    for bad in ask.body_lacks:
        if bad.lower() in text.lower():
            problems.append(f"body holds {bad!r}")
    if ask.check and not problems:
        extra = ask.check(response)
        if extra:
            problems.append(extra)
    return "; ".join(problems)


def run_asks(run: Run, table: list, classes: set) -> None:
    for ask in table:
        if ask.cls not in classes:
            continue
        if not run.asked(ask.cls):
            run.add(ask.cls, ask.asks, "UNCHECKED", "not asked: the class was stopped by a block", ask.url)
            continue
        if run.late():
            run.add(ask.cls, ask.asks, "UNCHECKED", f"not asked: {TIME_UP}", ask.url)
            continue
        response = run.f.request(ask.method, ask.url, ask.cls, send=ask.send)
        why = response.blocked()
        if why:
            run.stopped[ask.cls] = why
            run.add(ask.cls, ask.asks, "BLOCKED", f"{why} (status {response.status}); the class stops here. This is not "
                    "a change in the estate: the checker was turned away", ask.url)
            continue
        problem = judge(ask, response)
        run.add(ask.cls, ask.asks, "FAIL" if problem else "ok", f"{problem}; came back {response.status}" if problem else "", ask.url)


# ───────────────────────────────────────────────────────────────── DNS and mail, over DNS-over-HTTPS ──
TYPES = {1: "A", 5: "CNAME", 15: "MX", 16: "TXT", 28: "AAAA", 2: "NS"}


def doh(run: Run, cls: str, name: str, rtype: str):
    """(rcode, [(type, data)]) or None where the resolver gave no answer (the check is then UNCHECKED)."""
    url = f"{DOH}?name={urllib.parse.quote(name)}&type={rtype}"
    response = run.f.request("GET", url, cls, send={"Accept": "application/dns-json"})
    if response.status != 200:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    answers = [(TYPES.get(a.get("type"), str(a.get("type"))), str(a.get("data", "")).strip('"').rstrip("."))
               for a in data.get("Answer", [])]
    if data.get("Status", -1) not in (0, 3):   # SERVFAIL, REFUSED and the rest are no answer, not "does not exist"
        return None
    return data.get("Status", -1), answers


def in_cloudflare(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in net for net in CLOUDFLARE_NETS if net.version == ip.version)


def cname_problem(answers) -> str:
    bad = [d for t, d in answers if t == "CNAME" and not d.lower().endswith(CNAME_OK)]
    return f"a CNAME to {bad[0]}, a service not in use" if bad else ""


def check_dns(run: Run) -> None:
    cls = "dns"
    unanswered = []

    def ask(name, rtype):
        got = doh(run, cls, name, rtype)
        if got is None:
            unanswered.append(f"{name} {rtype}")
        return got

    # the names that exist answer as they should
    for name, rtype, test, want in (
        ("idiograph.app", "A", lambda ans: all(in_cloudflare(d) for t, d in ans if t == "A") and any(t == "A" for t, d in ans),
         "addresses on Cloudflare's network only"),
        ("www.idiograph.app", "A", lambda ans: all(in_cloudflare(d) for t, d in ans if t == "A") and any(t == "A" for t, d in ans),
         "addresses on Cloudflare's network only"),
        ("idiograph.app", "NS", lambda ans: bool(ans) and all(d.endswith(".ns.cloudflare.com") for t, d in ans if t == "NS"),
         "Cloudflare's name servers only"),
        ("idiograph.app", "MX", lambda ans: bool(ans) and all(d.split()[-1].endswith(".mx.cloudflare.net") for t, d in ans if t == "MX"),
         "Cloudflare Email Routing only"),
        ("idiograph.app", "TXT", lambda ans: any(d.startswith("v=spf1") and "_spf.mx.cloudflare.net" in d for t, d in ans),
         "an SPF record that includes Cloudflare's"),
        ("ses.idiograph.app", "MX", lambda ans: bool(ans) and all(d.split()[-1].endswith(".amazonses.com") for t, d in ans if t == "MX"),
         "SES's bounce host only"),
        ("ses.idiograph.app", "TXT", lambda ans: any(d.startswith("v=spf1") and "amazonses.com" in d for t, d in ans),
         "an SPF record that includes SES"),
        ("cf2024-1._domainkey.idiograph.app", "TXT", lambda ans: any(d.startswith("v=DKIM1") for t, d in ans),
         "Cloudflare's DKIM key"),
    ):
        got = ask(name, rtype)
        if got is None:
            continue
        rcode, answers = got
        run.add(cls, f"{name} {rtype} is {want}", "ok" if test(answers) else "FAIL",
                "" if test(answers) else f"{name} {rtype} answered rcode {rcode}, {answers[:4]}, expected {want}",
                f"dns:{name}/{rtype}")
    # no CNAME to a service no longer in use, on the names that exist
    for name in DNS_KNOWN[:3]:
        got = ask(name, "CNAME")
        if got is not None:
            problem = cname_problem(got[1])
            run.add(cls, f"{name} CNAME", "FAIL" if problem else "ok", problem, f"dns:{name}/CNAME")
    # no host beyond the known ones: the guesses do not resolve, and the certificates name no other host (certspotter)
    for guess in DNS_GUESSES:
        name = f"{guess}.idiograph.app"
        found = []
        for rtype in ("A", "AAAA"):   # a host with an IPv6 address alone is a host too
            got = ask(name, rtype)
            if got is not None:
                found += [(t, d) for t, d in got[1] if t in ("A", "AAAA", "CNAME")]
        if found:
            run.add(cls, f"{name} does not exist", "FAIL", f"{name} answers {found[:3]}: a host beyond the known ones",
                    f"dns:{name}")
        elif not any(u.startswith(name + " ") for u in unanswered):
            run.add(cls, f"{name} does not exist", "ok", "", f"dns:{name}")
    response = run.f.request("GET", f"{CT}?domain=idiograph.app&include_subdomains=true&expand=dns_names", "dns")
    if response.status == 200:
        try:
            names = {n for cert in response.json() for n in cert.get("dns_names", [])}
        except (ValueError, AttributeError, TypeError):
            names = None
        if names is None:
            unanswered.append("certificate log (not JSON)")
        else:
            extra = sorted(names - CT_OK)
            run.add(cls, "the certificates name no other host", "FAIL" if extra else "ok",
                    f"a certificate has held {extra[:5]}, a host beyond the known ones" if extra else "",
                    "certspotter:idiograph.app")
    else:
        unanswered.append(f"certificate log (status {response.status})")
    for what in unanswered:
        run.add(cls, what, "UNCHECKED", f"the third party gave no answer for {what}", "dns")


def dmarc_problem(txt: list) -> str:
    """A DMARC record with a report address and a policy of none, quarantine or reject (idg-qi3w raises it on or after
    24 December, so none is not pinned)."""
    records = [t for t in txt if t.lower().startswith("v=dmarc1")]
    if len(records) != 1:
        return f"{len(records)} DMARC records, expected one"
    tags = {k.strip().lower(): v.strip() for k, _, v in (p.partition("=") for p in records[0].split(";") if "=" in p)}
    if tags.get("p", "").lower() not in ("none", "quarantine", "reject"):
        return f"policy p={tags.get('p', '')!r} is not none, quarantine or reject"
    if not tags.get("rua", "").lower().startswith("mailto:") or "@" not in tags.get("rua", ""):
        return "no rua report address"
    return ""


def check_mail(run: Run) -> None:
    got = doh(run, "mail", "_dmarc.idiograph.app", "TXT")
    if got is None:
        run.add("mail", "DMARC", "UNCHECKED", "the resolver gave no answer", "dns:_dmarc.idiograph.app/TXT")
        return
    problem = dmarc_problem([d for t, d in got[1] if t == "TXT"])
    run.add("mail", "the DMARC record has a rua and a policy", "FAIL" if problem else "ok",
            f"{problem}; the record is {got[1][:2]}" if problem else "", "dns:_dmarc.idiograph.app/TXT")


# ───────────────────────────────────────────────────────────────── the repository ──
SHA40 = re.compile(r"^[0-9a-f]{40}$")


def workflow_problems(text: str, name: str) -> list:
    """What is wrong with one workflow's text: an action not pinned to a 40-character commit, a pull_request_target, a
    top-level permissions that is not read-only. The YAML is read by its lines (no PyYAML here), which suits these
    three questions."""
    out = []
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        found = re.match(r"\s*(?:-\s*)?uses\s*:\s*(\S+)", code)
        if found:
            ref = found[1].strip("'\"")
            if ref.startswith("./"):
                continue
            if ref.startswith("docker://"):
                if "@sha256:" not in ref:
                    out.append(f"{name}:{n} uses {ref}, a container not pinned to a digest")
                continue
            at = ref.rpartition("@")[2] if "@" in ref else ""
            if not SHA40.match(at):
                out.append(f"{name}:{n} uses {ref}, not pinned to a 40-character commit")
        if re.search(r"\bpull_request_target\b", code):
            out.append(f"{name}:{n} runs on pull_request_target")
    top = [i for i, line in enumerate(lines) if re.match(r"permissions\s*:", line)]
    if not top:
        out.append(f"{name} has no top-level permissions")
    else:
        i = top[0]
        value = lines[i].split(":", 1)[1].split("#", 1)[0].strip()
        if value:
            if value not in ("read-all", "{}"):
                out.append(f"{name}:{i + 1} top-level permissions is {value}")
        else:
            for j in range(i + 1, len(lines)):
                body = lines[j].split("#", 1)[0].rstrip()
                if not body.strip():
                    continue
                if not body.startswith((" ", "\t")):
                    break
                level = body.split(":", 1)[1].strip() if ":" in body else ""
                if level not in ("read", "none"):
                    out.append(f"{name}:{j + 1} top-level permissions grants {body.strip()}")
    return out


def check_workflows(run: Run) -> None:
    folder = run.root / WORKFLOWS
    files = sorted(folder.glob("*.y*ml")) if folder.is_dir() else []
    if not files:
        run.add("repo-workflows", "workflows", "FAIL", f"no workflow found in {WORKFLOWS}", WORKFLOWS)
        return
    for path in files:
        problems = workflow_problems(path.read_text(encoding="utf-8"), path.name)
        run.add("repo-workflows", f"{path.name}: pinned, no pull_request_target, read-only", "FAIL" if problems else "ok",
                "; ".join(problems), f"{WORKFLOWS}/{path.name}")


def key_id_of_pubkey(pubkey_b64: str) -> bytes:
    """The 8-byte key id in a minisign public key, which Tauri's config holds as the base64 of the .pub file."""
    lines = base64.b64decode(pubkey_b64).decode("utf-8").splitlines()
    raw = base64.b64decode(lines[1])
    if raw[:2] != b"Ed":
        raise ValueError("not an Ed25519 minisign key")
    return raw[2:10]


def key_id_of_signature(signature_b64: str) -> bytes:
    """The key id a Tauri updater signature (the base64 of a minisig file) was made by."""
    lines = base64.b64decode(signature_b64).decode("utf-8").splitlines()
    raw = base64.b64decode(lines[1])
    if raw[:2] not in (b"Ed", b"ED"):
        raise ValueError("not an Ed25519 minisign signature")
    return raw[2:10]


def find_key(node, name="pubkey"):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == name and isinstance(v, str):
                return v
            got = find_key(v, name)
            if got:
                return got
    elif isinstance(node, list):
        for v in node:
            got = find_key(v, name)
            if got:
                return got
    return ""


def github(run: Run, path: str, cls: str):
    """(Response, problem) for a GitHub API read: a problem string when the API cannot answer (limit, outage)."""
    response = run.f.request("GET", f"{GITHUB}{path}", cls, send={"Accept": "application/vnd.github+json",
                                                                  "X-GitHub-Api-Version": "2022-11-28"}, token=run.token)
    if response.status == 200:
        return response, ""
    if response.status in (403, 429) and response.headers.get("x-ratelimit-remaining") == "0":
        return response, "the GitHub API's rate limit is used up"
    return response, f"the GitHub API answered {response.status or response.error}"


def check_release_keys(run: Run) -> None:
    cls = "repo-key"
    conf = run.root / "packaging" / "tauri" / "src-tauri" / "tauri.conf.json"
    try:
        trusted = key_id_of_pubkey(find_key(json.loads(conf.read_text(encoding="utf-8"))))
    except (OSError, ValueError, IndexError, UnicodeDecodeError) as err:
        run.add(cls, "the app's trusted key", "FAIL", f"cannot read the pubkey in {conf.name}: {err}", str(conf.name))
        return
    listed, problem = github(run, f"/repos/{REPO}/releases?per_page=100", cls)
    if problem:
        run.add(cls, "the releases", "UNCHECKED", problem, f"{GITHUB}/repos/{REPO}/releases")
        return
    try:
        releases = listed.json()
    except ValueError:
        run.add(cls, "the releases", "UNCHECKED", "the release list was not JSON", f"{GITHUB}/repos/{REPO}/releases")
        return
    seen = 0
    for rel in releases:
        if rel.get("draft"):
            continue
        for asset in rel.get("assets", []):
            if asset.get("name") != "latest.json":
                continue
            seen += 1
            url = asset.get("browser_download_url", "")
            got = run.f.request("GET", url, cls, follow=True)
            tag = rel.get("tag_name", "?")
            if got.status != 200:
                run.add(cls, f"{tag}'s latest.json", "UNCHECKED", f"download answered {got.status or got.error}", url)
                continue
            try:
                platforms = got.json().get("platforms", {})
                ids = {name: key_id_of_signature(p["signature"]) for name, p in platforms.items()}
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, UnicodeDecodeError) as err:
                run.add(cls, f"{tag}'s latest.json", "FAIL", f"cannot read its signatures: {err}", url)
                continue
            wrong = sorted(n for n, k in ids.items() if k != trusted)
            if wrong:
                problem = (f"{wrong} signed by key {ids[wrong[0]][::-1].hex().upper()}, "
                           f"not the app's {trusted[::-1].hex().upper()}")
            else:
                problem = "" if ids else "it holds no signature"
            run.add(cls, f"{tag}'s latest.json is signed by the app's key", "FAIL" if problem else "ok", problem, url)
    if not seen:
        run.add(cls, "latest.json", "FAIL", "no release has a latest.json, so the updater has nothing to trust", f"{GITHUB}/repos/{REPO}/releases")


def reachable(run: Run, sha: str, refs: list):
    """True when `sha` is in the history of one of `refs` (compare says the ref is ahead of it or the same), False when
    none holds it, None when the API could not say."""
    unsure = False
    for ref in refs:
        got, problem = github(run, f"/repos/{REPO}/compare/{urllib.parse.quote(ref, safe='')}...{sha}", "repo-runs")
        if got.status == 200:
            try:
                if got.json().get("status") in ("behind", "identical"):
                    return True
            except ValueError:
                unsure = True
        elif got.status == 404:
            continue   # the ref is gone, or the commit is not in the repository
        else:
            unsure = True
    return None if unsure else False


def pulls_from(run: Run, branch: str):
    """The pull requests of the repository made from `branch`, in any state (a list of GitHub's own objects), or None
    where the API could not say. GitHub empties a run's `pull_requests` once its pull request is closed, and the
    repository deletes a branch on merge, so the run alone cannot say."""
    owner = REPO.split("/")[0]
    got, problem = github(run, f"/repos/{REPO}/pulls?state=all&per_page=100&head={urllib.parse.quote(f'{owner}:{branch}', safe='')}",
                          "repo-runs")
    if problem:
        return None
    try:
        return [p for p in got.json() if (p.get("head") or {}).get("ref") == branch]
    except (ValueError, AttributeError, TypeError):
        return None


def when(text) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def pull_covers(pulls, created_at) -> bool | None:
    """True when one of `pulls` was alive when a run was made at `created_at` (from its creation to its closing or
    merge, ten minutes either side), so its commits were offered in public. False when none was: a branch name reused
    after its pull request ended is a new branch. None when the run's time, or a pull request's, cannot be read."""
    at = when(created_at)
    if pulls is None or at is None:
        return None
    slack = datetime.timedelta(minutes=PR_SLACK_MINUTES)
    unreadable = False
    for pr in pulls:
        born = when(pr.get("created_at"))
        ended = None if pr.get("closed_at") is None else when(pr.get("closed_at"))
        # a closed pull request with no closing time cannot be read; only an open one has none
        if born is None or (ended is None and (pr.get("closed_at") is not None or pr.get("state") == "closed")):
            unreadable = True
        elif born - slack <= at and (ended is None or at <= ended + slack):
            return True
    return None if unreadable else False


def pull_holds(run: Run, prs: dict, branch: str, sha: str, at) -> bool | None:
    """Whether a pull request from `branch` offered `sha` in public: its own ref (refs/pull/N/head) still holds it,
    whenever it was made, or one was alive at `at` (the commit has since been pushed past). None when that cannot be
    said. `prs` keeps each branch's lookup, asked once."""
    if branch not in prs:
        prs[branch] = pulls_from(run, branch)
    if prs[branch] is None:
        return None
    unsure = False
    for pr in prs[branch]:
        if isinstance(pr.get("number"), int):
            held = reachable(run, sha, [f"refs/pull/{pr['number']}/head"])
            if held:
                return True
            unsure = unsure or held is None
    covered = pull_covers(prs[branch], at)
    return None if covered is False and unsure else covered


def held_publicly(run: Run, prs: dict, branch: str, sha: str, at, default: str = "main") -> bool | None:
    """True when `sha` is, or was at `at`, offered in public: held by main, by its branch or by a pull request of that
    branch. False when nothing holds it, None when GitHub could not say."""
    held = reachable(run, sha, [default] + ([branch] if branch and branch != default else []))
    if not held and branch and branch != default:
        # a pull request's branch, merged, closed or pushed again (a Dependabot rebase): offered in public
        covered = pull_holds(run, prs, branch, sha, at)
        if covered:
            return True
        if covered is None:
            return None
    return held


def check_runs(run: Run, hours: int = RUN_WINDOW_HOURS) -> None:
    cls = "repo-runs"
    since = (run.now - datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    listed, problem = github(run, f"/repos/{REPO}/actions/runs?per_page=100&created=%3E%3D{since}", cls)
    if problem:
        run.add(cls, "the Actions runs", "UNCHECKED", problem, f"{GITHUB}/repos/{REPO}/actions/runs")
        return
    try:
        data = listed.json()
        runs = data.get("workflow_runs", [])
    except (ValueError, AttributeError):
        run.add(cls, "the Actions runs", "UNCHECKED", "the run list was not JSON", f"{GITHUB}/repos/{REPO}/actions/runs")
        return
    default = "main"
    shas = {}
    for r in runs:
        sha = r.get("head_sha", "")
        if re.fullmatch(r"[0-9a-f]{40}", sha):
            shas.setdefault(sha, r)
    bad = []
    unsure = 0
    prs = {}   # branch -> its pull requests, asked once a branch
    for sha, r in shas.items():
        if sha.startswith(KNOWN_ORPHANS):
            continue
        head_repo = r.get("head_repository")
        if head_repo is None and str(r.get("event", "")).startswith("pull_request"):
            continue   # a pull request from a fork since deleted: GitHub no longer names it, and it was never ours
        if (head_repo or {}).get("full_name", REPO) != REPO:
            continue   # a stranger's fork: the fork holds the commit, and a pull request is theirs to open
        held = held_publicly(run, prs, r.get("head_branch") or "", sha, r.get("created_at"), default)
        if held is None:
            unsure += 1
        elif not held:
            bad.append(f"run {r.get('id')} on {sha[:10]} (branch {r.get('head_branch')!r}, {r.get('created_at')}) "
                       "is held by no public ref and no pull request, open when it ran, was made from its branch")
    total = data.get("total_count", len(runs)) if isinstance(data, dict) else len(runs)
    if bad:
        run.add(cls, "no run on a commit no ref holds", "FAIL", "; ".join(bad[:5]) + ("" if len(bad) <= 5 else f"; and {len(bad) - 5} more"),
                f"{GITHUB}/repos/{REPO}/actions/runs")
    elif unsure:
        run.add(cls, "no run on a commit no ref holds", "UNCHECKED", f"{unsure} of {len(shas)} commits could not be looked up", "repo-runs")
    elif isinstance(total, int) and total > len(runs):
        run.add(cls, "no run on a commit no ref holds", "UNCHECKED", f"only {len(runs)} of {total} runs since {since} were read", "repo-runs")
    else:
        run.add(cls, "no run on a commit no ref holds", "ok", f"{len(shas)} commits in {len(runs)} runs since {since}", "repo-runs")


def recent_pushes(run: Run, since: datetime.datetime):
    """(the PushEvents since `since`, why the list is not whole or ''). The list is None where GitHub gave no answer."""
    pushes = []
    for page in range(1, EVENT_PAGES + 1):
        got, problem = github(run, f"/repos/{REPO}/events?per_page=100&page={page}", "repo-pushes")
        if problem:
            return None, problem
        try:
            events = got.json()
            times = [when(e.get("created_at")) for e in events]
            if None in times:
                return None, "an event has no readable time"
            pushes += [e for e, at in zip(events, times) if at >= since and e.get("type") == "PushEvent"]
        except (ValueError, AttributeError, TypeError):
            return None, "the event list was not the JSON expected"
        if len(events) < 100 or all(at < since for at in times):   # the list is not wholly in time order
            return pushes, ""
    return pushes, f"more than {EVENT_PAGES * 100} events since {since:%Y-%m-%d %H:%M}"


def check_pushes(run: Run, hours: int = EVENT_WINDOW_HOURS) -> None:
    """A force push or a deleted branch leaves a commit no ref holds, with or without an Actions run: the repository's
    public PushEvents say the commit before and after each push (all they have carried since 2025)."""
    cls, what = "repo-pushes", "no push of a commit no ref holds"
    url = f"{GITHUB}/repos/{REPO}/events"
    pushes, partial = recent_pushes(run, run.now - datetime.timedelta(hours=hours))
    if pushes is None:
        run.add(cls, what, "UNCHECKED", partial, url)
        return
    bad, unsure, seen, prs = [], 0, {}, {}   # seen: sha -> each push that named it
    for event in pushes:
        payload = event.get("payload") or {}
        ref = str(payload.get("ref") or "")
        for key in ("before", "head"):
            sha = str(payload.get(key) or "")
            if not SHA40.match(sha):
                unsure += 1
            elif sha.strip("0") and not sha.startswith(KNOWN_ORPHANS):   # all zeros: a new ref, no commit before
                seen.setdefault(sha, []).append((ref, event.get("created_at"), key))
    for sha, named in seen.items():
        unknown = False
        for ref, at, key in named:   # one commit may be on two branches: any one that holds it will do
            branch = ref.removeprefix("refs/heads/") if ref.startswith("refs/heads/") else ""
            held = held_publicly(run, prs, branch, sha, at)
            if held:
                break
            unknown = unknown or held is None
        else:
            if unknown:
                unsure += 1
            else:
                ref, at, key = named[0]
                bad.append(f"the push to {ref!r} at {at} has a `{key}` commit {sha[:10]} that no public ref and no pull "
                           "request holds (force-pushed away, or its branch deleted)")
    if bad:
        run.add(cls, what, "FAIL", "; ".join(bad[:5]) + ("" if len(bad) <= 5 else f"; and {len(bad) - 5} more"), url)
    elif unsure or partial:
        run.add(cls, what, "UNCHECKED", partial or f"{unsure} commit(s) of {len(pushes)} pushes could not be looked up", url)
    else:
        run.add(cls, what, "ok", f"{len(seen)} commits in {len(pushes)} pushes", url)


# ───────────────────────────────────────────────────────────────── what the Wayback Machine kept (weekly) ──
def check_archive(run: Run) -> None:
    """Each page of the site the archive captured is still served. The archive is often down, so its silence is a soft
    UNCHECKED, which the Monday run does not count: a captured page stays captured, and the next Monday looks again. An
    answer that is wrong in another way (a 400, not JSON) counts, so that a changed API is heard of."""
    cls, what = "site-archive", "the captured pages are still served"
    url = f"{WAYBACK}{WAYBACK_LIMIT}"
    for last in (False, True):
        got = run.f.request("GET", url, cls, follow=True, timeout=WAYBACK_TIMEOUT)
        down = not got.status or got.status == 429 or got.status >= 500
        if last or not down or run.remaining() <= WAYBACK_RETRY_WAIT:
            break
        run.f.sleep(WAYBACK_RETRY_WAIT)
    if got.status != 200:
        run.add(cls, what, "UNCHECKED", f"the archive answered {got.status or got.error}", url, soft=down)
        return
    try:
        rows = got.json()
        paths = sorted({urllib.parse.unquote(urllib.parse.urlsplit(row[0]).path) or "/" for row in rows[1:]})
    except (ValueError, TypeError, IndexError, KeyError, AttributeError):
        run.add(cls, what, "UNCHECKED", "the archive's list was not the JSON expected", url)
        return
    if not paths:
        run.add(cls, what, "UNCHECKED", "the archive listed no capture at all", url, soft=True)
        return
    gone, unsure, asked = [], [], 0
    for path in paths:
        if path in REMOVED_PATHS or path.startswith(NOT_PAGES):
            continue
        page = SITE + urllib.parse.quote(path, safe="/:@!$&'()*+,;=-._~")
        response = run.f.request("HEAD", page, cls, follow=True)
        why = response.blocked()
        if why:
            run.stopped[cls] = why
            run.add(cls, what, "BLOCKED", f"{why} (status {response.status}); the class stops here", page)
            return
        asked += 1
        if 400 <= response.status < 500:
            gone.append(f"{path} ({response.status})")
        elif response.status != 200:
            unsure.append(f"{path} ({response.status or response.error})")
    if gone:
        run.add(cls, what, "FAIL", f"{len(gone)} captured path(s) no longer served: " + ", ".join(gone[:8]) +
                " (one removed on purpose goes in REMOVED_PATHS, packaging/outside_check.py)", url)
    elif unsure:
        run.add(cls, what, "UNCHECKED", f"{len(unsure)} captured path(s) not answered: " + ", ".join(unsure[:5]), url)
    elif len(rows) > WAYBACK_LIMIT:
        run.add(cls, what, "UNCHECKED", f"more than {WAYBACK_LIMIT} captures: the list was cut", url)
    else:
        run.add(cls, what, "ok", f"{asked} captured paths served", url)


# ───────────────────────────────────────────────────────────────── metadata in binary files (weekly) ──
HOME_PATH = re.compile(rb"(?:/Users/|(?<!\.org)(?<!\.com)(?<!\.net)(?<!\.app)(?<!\.dev)/home/|[A-Za-z]:\\{1,2}Users\\{1,2})([A-Za-z0-9._ -]{1,32})[/\\]")
MADE_UP_HOMES = {b"him", b"wren", b"ada", b"runner", b"runneradmin", b"Shared"}   # fictional, or GitHub's own machines
XMP = ((re.compile(rb"GPSLatitude|GPSPosition"), "GPS"), (re.compile(rb"<(?:dc:creator|pdf:Author|xmp:Author)\b"), "author"),
       (re.compile(rb"/Author\s*\(\s*[^)\s]"), "author"), (re.compile(rb"\x45\xa3.(?:ARTIST|AUTHOR|LOCATION)", re.S), "author or place tag"))
EXIF_TAGS = {0x8825: "GPS", 0x013B: "author", 0x9C9D: "author", 0xA430: "author"}   # Artist, XPAuthor, CameraOwnerName
MADE_UP_AUTHORS = {"openpyxl"}   # what the library writes in every workbook it saves, the suite's and the demo's
# Metadata a file holds on purpose: (the tracked file, the finding), each with why. Empty on 22 December 2026.
METADATA_OK: set = set()


def exif_findings(tiff: bytes) -> list:
    """GPS and author tags in a TIFF block (Exif's own form): the first directory and the Exif directory it points to."""
    order = {b"II": "little", b"MM": "big"}.get(tiff[:2])
    if not order:
        return []
    number = lambda at, size: int.from_bytes(tiff[at:at + size], order)
    out, todo, done = [], [number(4, 4)], set()
    while todo:
        at = todo.pop()
        if at in done or at + 2 > len(tiff):
            continue
        done.add(at)
        for entry in range(at + 2, min(at + 2 + 12 * number(at, 2), len(tiff) - 11), 12):
            tag = number(entry, 2)
            size = number(entry + 4, 4)
            where = entry + 8 if size <= 4 else number(entry + 8, 4)
            if tag in EXIF_TAGS and (tag == 0x8825 or tiff[where:where + size].strip(b" \0")):   # a blank author is none
                out.append(EXIF_TAGS[tag] + " (Exif)")
            elif tag == 0x8769:
                todo.append(number(entry + 8, 4))
    return out


def metadata_of(data: bytes, depth: int = 0) -> list:
    """The GPS, author and home folder path metadata in one binary file's bytes, those inside a zip (a workbook) and a
    PNG's compressed text too."""
    out = [f"home folder path ({m[0].decode('utf-8', 'replace')})" for m in HOME_PATH.finditer(data)
           if m[1] not in MADE_UP_HOMES]
    out += [f"{kind} (XMP, PDF or Matroska)" for pattern, kind in XMP if pattern.search(data)]
    for found in re.finditer(rb"Exif\x00\x00", data):
        out += exif_findings(data[found.end():found.end() + 65536])
    if data.startswith(b"\x89PNG"):
        at = 8
        while at + 8 <= len(data):
            size, kind = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8]
            body = data[at + 8:at + 8 + size]
            at += 12 + size
            if kind == b"eXIf":
                out += exif_findings(body)
            elif kind in (b"tEXt", b"zTXt", b"iTXt"):
                key, _, rest = body.partition(b"\0")
                if key.lower() in (b"author", b"artist"):
                    out.append(f"author (PNG {key.decode('ascii', 'replace')})")
                # iTXt: a compressed flag and a method byte, then the language and translated keyword, each ended by a 0
                packed = rest[1:] if kind == b"zTXt" else rest[2:].split(b"\0", 2)[-1] if rest[:1] == b"\x01" else b""
                if packed and depth < 2:
                    try:
                        out += metadata_of(zlib.decompressobj().decompress(packed, 10_000_000), depth + 1)
                    except zlib.error:
                        pass
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        for found in re.finditer(rb"EXIF", data):
            out += exif_findings(data[found.end() + 4:found.end() + 4 + 65536])
    elif data[4:8] == b"ftyp":   # MP4 and M4A: the QuickTime user data atoms
        out += [f"{kind} (MP4 atom)" for atom, kind in ((b"\xa9xyz", "GPS"), (b"loci\0\0\0\0", "GPS"),
                                                       (b"auth\0\0\0\0", "author"), (b"\xa9aut", "author"), (b"\xa9ART", "author"),
                                                       (b"com.apple.quicktime.location.ISO6709", "GPS"),
                                                       (b"com.apple.quicktime.author", "author"))
                if atom in data]
    elif data[:4] == b"PK\x03\x04" and depth < 2:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for name in z.namelist():
                    inner = z.read(name)
                    inside = metadata_of(inner, depth + 1)
                    if name == "docProps/core.xml":
                        inside = [f for f in inside if f != "author (XMP, PDF or Matroska)"]   # its dc:creator, judged here
                        for who in re.findall(rb"<(?:dc:creator|cp:lastModifiedBy)[^>]*>([^<]+)<", inner):
                            if who.decode("utf-8", "replace") not in MADE_UP_AUTHORS:
                                out.append("author (workbook properties)")
                    out += inside
        except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, zlib.error):
            out.append("a zip that cannot be read")
    return sorted(set(out))


def tracked_names(root: Path) -> list[str]:
    """The files git tracks in the checkout at `root`. Raises when git cannot say."""
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, timeout=60, check=True)
    return [n for n in listed.stdout.decode("utf-8", "surrogateescape").split("\0") if n]


def check_metadata(run: Run) -> None:
    """Every binary file git tracks in the checkout (one with a NUL byte near its start), read for GPS, author and home
    folder metadata. History is not read."""
    cls, what = "repo-metadata", "the binary files carry no GPS, author or home folder path"
    try:
        names = tracked_names(run.root)
    except (OSError, subprocess.SubprocessError):
        run.add(cls, what, "UNCHECKED", "git could not list the tracked files", REPO)
        return
    bad, unread, scanned = [], [], 0
    for name in names:
        path = run.root / name
        if path.is_symlink() or not path.is_file():
            continue
        try:
            data = path.read_bytes()
        except OSError:
            unread.append(name)
            continue
        if b"\0" not in data[:8000]:
            continue
        scanned += 1
        bad += [f"{name}: {found}" for found in metadata_of(data) if (name, found) not in METADATA_OK]
    if bad:
        run.add(cls, what, "FAIL", "; ".join(bad[:8]) + ("" if len(bad) <= 8 else f"; and {len(bad) - 8} more") +
                " (one kept on purpose goes in METADATA_OK, packaging/outside_check.py)", REPO)
    elif unread or not scanned:
        run.add(cls, what, "UNCHECKED", f"could not read {unread[:5]}" if unread else "no binary file was found", REPO)
    else:
        run.add(cls, what, "ok", f"{scanned} binary files", REPO)


# ───────────────────────────────────────────────────────────────── the weekly secret scan ──
def gitleaks_version(binary: str) -> str:
    try:
        return subprocess.run([binary, "version"], capture_output=True, text=True, encoding="utf-8", timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def check_secrets(run: Run, gitleaks: str = "gitleaks", logs: bool = True, source: str = "") -> None:
    """The anonymous mirror of every ref and the week's Actions logs, through gitleaks. A finding not in the fixture list
    fails and prints its rule, file and fingerprint, never the secret."""
    cls = "secrets"
    if not shutil.which(gitleaks):
        run.add(cls, "gitleaks", "FAIL", "gitleaks is not installed on this runner (the workflow installs a pinned one)", gitleaks)
        return
    work = Path(tempfile.mkdtemp(prefix="idiograph-outside-"))
    try:
        mirror = work / "mirror.git"
        if not source:
            run.f.count += 3   # a clone is a few requests to github.com
        if run.late():
            run.add(cls, "the scan", "UNCHECKED", f"not run: {TIME_UP}", REPO)
            return
        cloned = subprocess.run(
            ["git", "-c", f"http.userAgent=idiograph-outside-check/secrets (+https://github.com/{REPO}; scheduled monitor)",
             "clone", "--mirror", "-q", source or f"https://github.com/{REPO}.git", str(mirror)],
            capture_output=True, text=True, encoding="utf-8", env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            timeout=max(1, min(600, run.remaining())))
        if cloned.returncode:
            run.add(cls, "the mirror", "UNCHECKED", f"the anonymous clone failed: {cloned.stderr.strip()[:200]}", REPO)
            return
        scans = [("every ref of the mirror", ["git", "--log-opts=--all", str(mirror)])]
        if logs:
            folder = work / "logs"
            folder.mkdir()
            problem = fetch_logs(run, folder)
            if problem:
                run.add(cls, "the Actions logs", "UNCHECKED", problem, f"{GITHUB}/repos/{REPO}/actions/runs")
            if any(folder.iterdir()):
                scans.append(("the week's Actions logs", ["dir", str(folder)]))
        for what, args in scans:
            if run.late():
                run.add(cls, what, "UNCHECKED", f"not scanned: {TIME_UP}", "gitleaks")
                continue
            report = work / "report.json"
            config = GITLEAKS_CONFIG
            if args[0] == "dir":
                config = work / "logs.gitleaks.toml"
                config.write_text(GITLEAKS_CONFIG.read_text(encoding="utf-8") + LOG_ALLOWLIST, encoding="utf-8")
            ran = subprocess.run([gitleaks, args[0], *args[1:], "--no-banner", "--redact", "--config", str(config),
                                  "--gitleaks-ignore-path", str(GITLEAKS_IGNORE), "--report-format", "json",
                                  "--report-path", str(report), "--exit-code", "7", "--log-level", "error"],
                                 capture_output=True, text=True, encoding="utf-8", timeout=max(1, min(900, run.remaining())))
            if ran.returncode == 0:
                run.add(cls, what, "ok", "no finding beyond the known fixtures", "gitleaks")
            elif ran.returncode == 7:
                try:
                    found = json.loads(report.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    found = []
                lines = [f"{f.get('RuleID')} {f.get('File', '')[-60:]}:{f.get('StartLine')} fingerprint {f.get('Fingerprint', '')}"
                         for f in found[:8]]
                run.add(cls, what, "FAIL", f"{len(found)} finding(s) not in the fixture list: " + "; ".join(lines) +
                        " (a fixture is added to packaging/outside_check.gitleaksignore by its fingerprint)", "gitleaks")
            else:
                run.add(cls, what, "FAIL", f"gitleaks failed to run, exit {ran.returncode}: {ran.stderr.strip()[:200]}", "gitleaks")
    except subprocess.TimeoutExpired as err:
        # a scan that outran the run's own deadline is a scan not done, not a leak; one that outran its own limit is a failure
        run.add(cls, "the scan", "UNCHECKED" if run.late() else "FAIL",
                f"timed out after {err.timeout:.0f} s: {Path(str(err.cmd[0])).name}", "gitleaks")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def fetch_logs(run: Run, folder: Path, days: int = 7) -> str:
    """The last week's Actions logs, unzipped into `folder`, or why not (the logs need the workflow's token, actions: read)."""
    since = (run.now - datetime.timedelta(days=days)).strftime("%Y-%m-%d")
    listed, problem = github(run, f"/repos/{REPO}/actions/runs?per_page=100&created=%3E%3D{since}", "secrets")
    if problem:
        return problem
    if not run.token:
        return "no GITHUB_TOKEN: GitHub gives a run's logs to a signed-in reader only"
    try:
        data = listed.json()
        runs = data.get("workflow_runs", [])
    except (ValueError, AttributeError):
        return "the run list was not JSON"
    unread = []
    total = data.get("total_count", len(runs))
    unlisted = f"{total - len(runs)} runs past the first {len(runs)} were not listed" if isinstance(total, int) and total > len(runs) else ""
    for r in runs:
        if r.get("status") != "completed":
            continue   # this run's own, or one still going: its log is not whole
        got = run.f.request("GET", f"{GITHUB}/repos/{REPO}/actions/runs/{r['id']}/logs", "secrets", follow=True, token=run.token)
        if got.status == 404:
            continue   # the logs have expired or the run has none
        if got.status != 200:
            unread.append(f"run {r['id']} answered {got.status or got.error}")
            continue
        try:
            with zipfile.ZipFile(io.BytesIO(got.body)) as z:
                z.extractall(folder / str(r["id"]))
        except (zipfile.BadZipFile, ValueError, OSError) as err:
            unread.append(f"run {r['id']}'s log zip ({len(got.body)} bytes) could not be read: {type(err).__name__}")
    said = f"{len(unread)} of {len(runs)} runs' logs not read, the rest scanned: " + "; ".join(unread[:5]) if unread else ""
    return "; ".join(x for x in (said, unlisted) if x)


# ───────────────────────────────────────────────────────────────── the whole run ──
def classes_for(only: str, weekly: bool = False) -> set:
    names = {c.strip() for c in only.split(",") if c.strip()} if only else set(CLASSES) - WEEKLY_ONLY
    out = set()
    for n in names:
        out.update(GROUPS.get(n, (n,)))
    return out | (WEEKLY_ONLY if weekly else set())


def guarded(run: Run, cls: str, what: str, check, *args) -> None:
    """Calls one check. Whatever an outside server sends, a check that raises is UNCHECKED (which a Monday run counts),
    and the checks after it still run."""
    try:
        check(run, *args)
    except Exception as err:   # noqa: BLE001
        run.add(cls, what, "UNCHECKED", f"the check stopped: {type(err).__name__}: {str(err)[:200]}")


def run_checks(run: Run, classes: set, feedback: str, fix_runs: int = RUN_WINDOW_HOURS) -> None:
    for ask in asks(feedback):
        guarded(run, ask.cls, ask.asks, run_asks, [ask], classes)
    for cls, check, *args in (("dns", check_dns), ("mail", check_mail), ("repo-workflows", check_workflows),
                              ("repo-key", check_release_keys), ("repo-runs", check_runs, fix_runs),
                              ("repo-pushes", check_pushes), ("site-archive", check_archive),
                              ("repo-metadata", check_metadata), ("secrets", check_secrets)):
        if cls in classes:
            guarded(run, cls, CLASSES[cls], check, *args)


def report(run: Run, out=sys.stdout, verbose: bool = False, unchecked_fails: bool = False) -> int:
    """Prints the run and returns its exit code. An UNCHECKED never fails a run on its own (a third party's outage is not
    a change in the estate), so a class that stays UNCHECKED would never be heard of: the weekly run passes
    `unchecked_fails`, and one UNCHECKED on a Monday fails it, so the email comes once a week at most."""
    failed = [o for o in run.out if o.status in ("FAIL", "BLOCKED")]
    unchecked = [o for o in run.out if o.status == "UNCHECKED"]
    for o in (run.out if verbose else failed + unchecked):
        print(o.line(), file=out)
    counts = {}
    for o in run.out:
        counts[o.cls] = counts.get(o.cls, 0) + 1
    print("by class: " + ", ".join(f"{c} {n}" for c, n in sorted(counts.items())), file=out)
    fails = bool(failed) or (unchecked_fails and any(not o.soft for o in unchecked))
    verdict = "FAILED" if fails else "CLEAN"
    counted = " (unchecked counts as failed on this run)" if unchecked_fails else ""
    print(f"OUTSIDE CHECK: {verdict} checks={len(run.out)} failed={len(failed)} unchecked={len(unchecked)} "
          f"requests={run.f.count}{counted}", file=out)
    return 1 if fails else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", default="", help="classes or groups (web, repo), comma-separated; default all but the weekly ones")
    ap.add_argument("--list", action="store_true", help="print the table of checks and exit")
    ap.add_argument("--weekly-scan", action="store_true", help="also run the weekly secret scan (gitleaks)")
    ap.add_argument("--secrets-only", action="store_true", help="the weekly scan alone")
    ap.add_argument("-v", "--verbose", action="store_true", help="print every check, not only the ones that did not pass")
    ap.add_argument("--unchecked-fails", action="store_true",
                    help="count a check that stayed UNCHECKED as a failure (the Monday run, so that a class unseen that day is heard of)")
    ap.add_argument("--deadline", type=float, default=0.0,
                    help="seconds the whole run may take, after which what is left is UNCHECKED "
                         f"(default {DEADLINE_DAILY}, or {DEADLINE_WEEKLY} with the weekly scan)")
    ap.add_argument("--hours", type=int, default=RUN_WINDOW_HOURS, help="the window of Actions runs to look at")
    ap.add_argument("--prove-failure", action="store_true",
                    help="fail on purpose, to see that GitHub's failure email arrives (a workflow_dispatch input)")
    args = ap.parse_args(argv)
    feedback = feedback_host()
    if args.list:
        for cls, what in CLASSES.items():
            print(f"{cls}: {what}")
        print()
        for a in asks(feedback):
            print(f"[{a.cls}] {a.asks}: {a.url} expects {a.expects()} (from {a.source})")
        return 0
    classes = {"secrets"} if args.secrets_only else classes_for(args.only, args.weekly_scan)
    weekly = args.secrets_only or args.weekly_scan
    run = Run(Fetcher(deadline=args.deadline or (DEADLINE_WEEKLY if weekly else DEADLINE_DAILY)), token=os.environ.get("GITHUB_TOKEN", ""))
    if "web-auth" in classes and not feedback:
        run.add("web-auth", "the feedback host", "FAIL", "family/server.py no longer names the feedback collector", "family/server.py")
    run_checks(run, classes, feedback, args.hours)
    if args.prove_failure:
        run.add("prove-failure", "a failure on purpose", "FAIL", "this run was started with prove_failure to see GitHub's email", "workflow_dispatch")
    return report(run, verbose=args.verbose, unchecked_fails=args.unchecked_fails)


if __name__ == "__main__":
    sys.exit(main())
