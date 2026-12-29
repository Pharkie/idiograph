"""Area 498: the outside check of the live estate (outsidecheck, 18 December 2026, idg-sp2w, from the two red-team
reports of 17 December).

packaging/outside_check.py asks what a stranger can ask of idiograph.app, its DNS and mail records and the public
repository, and .github/workflows/outside-check.yml runs it from GitHub's machines every day, and a secret scan every
week. Nothing here leaves this computer: every answer is a canned one, a fake fetcher standing in for the network, or a
small server on 127.0.0.1. What this checks, each seen to fail on the wrong answer: a 404 that turns 200, a header that
goes missing or changes, a CORS origin that is reflected, a 401 that stops refusing; a block or a challenge stops its
class and fails the run, and an expected 403 is not a block; the security.txt that has expired; a robots.txt that lists
a path; a DMARC record that goes, loses its rua or takes a policy that is not one; a DNS host beyond the known ones, a
CNAME to a service not in use, a certificate that names another host, and a resolver that does not answer (UNCHECKED,
not a failure); a workflow action not pinned to a 40-character commit, a pull_request_target, a top-level permission
that writes or is missing; a release signed by another key than the app's; an Actions run on a commit no ref holds,
a run on a deleted branch, and the two commits known and let through, and a pull request's branch, merged, closed
or pushed again, let through on GitHub's own answers kept in tests/outside_check/; the pace (one a second, the relay's two), the
User-Agent that names the check and the repository, and a token sent to api.github.com alone; the table's own rules
(a read, https, a source for each row); the report's last line and its exit; the weekly scan's flags on a stub and,
where gitleaks is installed, on a real repository; and that this repository's own workflows, tauri key, gitleaks list
and new workflow pass. Since 22 December: a run made before its pull request (refs/pull/N/head), the public PushEvents
(idg-3l60), the Wayback Machine's captures, an outage of which no run counts (idg-9hyf), and GPS, author and home folder
metadata in binary files (idg-n5w2)."""
from __future__ import annotations

import base64
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import tomllib
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from . import support
from .support import check as _check


def check(name, condition, detail="") -> None:
    _check(name, bool(condition), "" if condition else str(detail)[:700])


def load():
    path = support.TOOL / "packaging" / "outside_check.py"
    spec = importlib.util.spec_from_file_location("outside_check", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["outside_check"] = mod   # dataclasses look their module up by name
    spec.loader.exec_module(mod)
    return mod


NOW = datetime.datetime(2026, 12, 18, 12, 0, tzinfo=datetime.timezone.utc)
GOOD_HEADERS = {
    "strict-transport-security": "max-age=31536000", "x-content-type-options": "nosniff",
    "referrer-policy": "strict-origin-when-cross-origin", "permissions-policy": "camera=(), microphone=()",
    "content-security-policy": "default-src 'self'; frame-ancestors 'none'",
}


class FakeFetcher:
    """What the network is, in a check: answers by (method, url), the first a url starts with, and a log of what was asked."""

    def __init__(self, oc, answers):
        self.oc, self.answers, self.count, self.log = oc, answers, 0, []
        self.timeouts, self.slept = [], []
        self.sleep = self.slept.append

    def request(self, method, url, check_id, send=None, follow=False, token="", timeout=None):
        self.count += 1
        self.timeouts.append(timeout)
        self.log.append((method, url, check_id, dict(send or {}), token))
        for (m, prefix), response in self.answers.items():
            if m == method and url.startswith(prefix):
                return response() if callable(response) else response
        return self.oc.Response(error="no canned answer")


def resp(oc, status=200, headers=None, body="", error=""):
    return oc.Response(status, headers, body.encode() if isinstance(body, str) else body, error)


def js(oc, status, data, headers=None):
    return resp(oc, status, headers, json.dumps(data))


def run_of(oc, fetcher, root=None, token=""):
    return oc.Run(fetcher, root=root or support.TOOL, token=token, now=NOW)


def statuses(run):
    return [(o.status, o.cls) for o in run.out]


def doh_answer(oc, name, rtype, answers, rcode=0):
    code = {"A": 1, "CNAME": 5, "MX": 15, "TXT": 16, "AAAA": 28, "NS": 2}
    return js(oc, 200, {"Status": rcode, "Answer": [{"name": name, "type": code[t], "data": d} for t, d in answers]})


def minisign(key_id: bytes, comment="signature") -> tuple:
    """A minisign public key and a signature, in the base64 form Tauri's config and latest.json hold them."""
    pub_raw = b"Ed" + key_id + bytes(32)
    pub = base64.b64encode(f"untrusted comment: minisign public key\n{base64.b64encode(pub_raw).decode()}\n".encode()).decode()
    sig_raw = b"Ed" + key_id + bytes(64)
    sig = base64.b64encode((f"untrusted comment: {comment}\n{base64.b64encode(sig_raw).decode()}\n"
                            "trusted comment: t\nAAAA\n").encode()).decode()
    return pub, sig


def test_outside_check():
    print("\n498. The outside check: what it asks of the live estate and the repository, each check seen to fail on the "
          "wrong answer (outsidecheck)")
    oc = load()

    # ── one row of the table against an answer: a 404 that turns 200, a header gone, CORS reflected ──
    row = oc.Ask("web-paths", "t", "x is not served", "https://idiograph.app/.env", status=(404,))
    check("498: a 404 as expected is clean", oc.judge(row, resp(oc, 404)) == "")
    check("498: a path that turns 200 fails, saying the status",
          "status 200, expected 404" in oc.judge(row, resp(oc, 200, body="SECRET=1")))
    check("498: a request that is not answered fails", "no answer" in oc.judge(row, resp(oc, error="timeout")))
    hdr = oc.Ask("web-headers", "t", "headers", "https://idiograph.app/", has_headers=oc.HOLDING_HEADERS)
    check("498: the full set of security headers is clean", oc.judge(hdr, resp(oc, 200, GOOD_HEADERS)) == "")
    for name in oc.HOLDING_HEADERS:
        short = {k: v for k, v in GOOD_HEADERS.items() if k != name}
        check(f"498: {name} gone fails, naming it", f"no {name} header" in oc.judge(hdr, resp(oc, 200, short)))
    weak = {**GOOD_HEADERS, "content-security-policy": "default-src 'self'"}
    check("498: a CSP with no frame-ancestors none fails", "frame-ancestors" in oc.judge(hdr, resp(oc, 200, weak)))
    cors = oc.Ask("web-cors", "t", "no reflection", "https://idiograph.app/api/updates/admin/count", status=(401,),
                  no_headers=("access-control-allow-origin",))
    check("498: a refusal with no CORS header is clean", oc.judge(cors, resp(oc, 401)) == "")
    check("498: a reflected origin fails",
          "access-control-allow-origin is there" in oc.judge(cors, resp(oc, 401, {"Access-Control-Allow-Origin": "https://evil.example"})))
    auth = oc.Ask("web-auth", "t", "refuses", "u", status=(401,), has_headers={"www-authenticate": "Bearer"}, body_has=('"token"',))
    check("498: a 401 that stops refusing (200 and its data) fails",
          "status 200" in oc.judge(auth, resp(oc, 200, body='{"count":12}')))
    check("498: a 401 with its Bearer header and body is clean",
          oc.judge(auth, resp(oc, 401, {"WWW-Authenticate": "Bearer"}, '{"ok":false,"error":"token"}')) == "")

    # ── security.txt, robots.txt ──
    good_txt = "Contact: mailto:a@example.invalid\nExpires: 2027-12-16T00:00:00Z\n"
    check("498: a security.txt in date is clean", oc.security_txt_problem(resp(oc, 200, body=good_txt)) == "")
    check("498: a security.txt that has expired fails",
          "has passed" in oc.security_txt_problem(resp(oc, 200, body="Contact: x\nExpires: 2026-01-01T00:00:00Z\n")))
    check("498: a security.txt with no Contact fails", "Contact" in oc.security_txt_problem(resp(oc, 200, body="Expires: 2027-01-01T00:00:00Z")))
    check("498: a robots.txt of comments alone is clean", oc.robots_problem(resp(oc, 200, body="# content signals\n")) == "")
    check("498: a robots.txt that lists a path fails",
          "/secret-admin" in oc.robots_problem(resp(oc, 200, body="User-agent: *\nDisallow: /secret-admin/\n")))
    check("498: Disallow of the whole site is not a list", oc.robots_problem(resp(oc, 200, body="Disallow: /\n")) == "")

    # ── a run of rows: the failing line says class, URL and what came back; a block stops its class ──
    table = [oc.Ask("web-paths", "t", "env", "https://idiograph.app/.env", status=(404,)),
             oc.Ask("web-paths", "t", "git", "https://idiograph.app/.git/config", status=(404,)),
             oc.Ask("web-auth", "t", "relay", "https://idiograph.app/relay/v1/operator/usage", status=(403,), body_has=('"operator"',))]
    fake = FakeFetcher(oc, {("GET", "https://idiograph.app/.env"): resp(oc, 200, body="X=1"),
                            ("GET", "https://idiograph.app/.git/config"): resp(oc, 404),
                            ("GET", "https://idiograph.app/relay"): resp(oc, 403, body='{"ok":false,"error":"operator"}')})
    run = run_of(oc, fake)
    oc.run_asks(run, table, {"web-paths", "web-auth"})
    failed = [o for o in run.out if o.status == "FAIL"]
    check("498: only the path that turned 200 fails", len(failed) == 1 and failed[0].url.endswith("/.env"), statuses(run))
    check("498: the failing line names the class, the URL and what came back",
          failed and "[web-paths]" in failed[0].line() and "https://idiograph.app/.env" in failed[0].line()
          and "came back 200" in failed[0].line(), failed[0].line() if failed else "")
    check("498: the relay's expected 403 is an answer, not a block",
          not any(o.status == "BLOCKED" for o in run.out))
    blocked = FakeFetcher(oc, {("GET", "https://idiograph.app/.env"): resp(oc, 429), ("GET", "https://idiograph.app/.git"): resp(oc, 404)})
    run = run_of(oc, blocked)
    oc.run_asks(run, table, {"web-paths"})
    check("498: a 429 stops the class: BLOCKED, then the rest not asked", [o.status for o in run.out] == ["BLOCKED", "UNCHECKED"]
          and len(blocked.log) == 1, statuses(run))
    for what, answer in (("a Cloudflare challenge header", resp(oc, 403, {"cf-mitigated": "challenge"})),
                         ("a challenge page", resp(oc, 403, body="<title>Just a moment...</title>"))):
        run = run_of(oc, FakeFetcher(oc, {("GET", "https://idiograph.app/.env"): answer}))
        oc.run_asks(run, table[:1], {"web-paths"})
        check(f"498: {what} is BLOCKED, not a failed 404", run.out[0].status == "BLOCKED", statuses(run))
    check("498: a block fails the run (exit 1)", oc.report(run, io.StringIO()) == 1)

    # ── DMARC ──
    ok = "v=DMARC1; p=none; rua=mailto:hello@idiograph.app"
    check("498: DMARC p=none with a rua is clean (idg-qi3w raises it later)", oc.dmarc_problem([ok]) == "")
    check("498: DMARC p=quarantine and p=reject are clean",
          all(oc.dmarc_problem([ok.replace("none", p)]) == "" for p in ("quarantine", "reject")))
    check("498: a DMARC record that goes fails", "0 DMARC records" in oc.dmarc_problem(["v=spf1 -all"]))
    check("498: two DMARC records fail", "2 DMARC" in oc.dmarc_problem([ok, ok]))
    check("498: a DMARC record with no rua fails", "rua" in oc.dmarc_problem(["v=DMARC1; p=none;"]))
    check("498: a DMARC policy that is not one fails", "policy" in oc.dmarc_problem(["v=DMARC1; p=maybe; rua=mailto:a@b.example"]))
    check("498: a DMARC record with no policy fails", "policy" in oc.dmarc_problem(["v=DMARC1; rua=mailto:a@b.example"]))
    gone = FakeFetcher(oc, {("GET", oc.DOH): doh_answer(oc, "_dmarc.idiograph.app", "TXT", [])})
    run = run_of(oc, gone)
    oc.check_mail(run)
    check("498: the mail check fails when the record is gone", run.out[0].status == "FAIL", statuses(run))
    run = run_of(oc, FakeFetcher(oc, {("GET", oc.DOH): resp(oc, 503)}))
    oc.check_mail(run)
    check("498: a resolver that does not answer is UNCHECKED, not a failure", run.out[0].status == "UNCHECKED"
          and oc.report(run, io.StringIO()) == 0, statuses(run))

    # ── DNS: the known names, a host beyond them, a CNAME to a service not in use, the certificates ──
    def dns_fake(over=None, **extra):
        known = {
            ("idiograph.app", "A"): [("A", "104.21.12.215"), ("A", "172.67.167.185")],
            ("www.idiograph.app", "A"): [("A", "172.67.167.185")],
            ("idiograph.app", "NS"): [("NS", "uma.ns.cloudflare.com.")],
            ("idiograph.app", "MX"): [("MX", "12 route3.mx.cloudflare.net.")],
            ("idiograph.app", "TXT"): [("TXT", "v=spf1 include:_spf.mx.cloudflare.net ~all")],
            ("ses.idiograph.app", "MX"): [("MX", "10 feedback-smtp.eu-west-2.amazonses.com.")],
            ("ses.idiograph.app", "TXT"): [("TXT", "v=spf1 include:amazonses.com ~all")],
            ("cf2024-1._domainkey.idiograph.app", "TXT"): [("TXT", "v=DKIM1; h=sha256; k=rsa; p=AAAA")],
        }
        known.update(over or {})
        known.update(extra)

        class Dns(FakeFetcher):
            def request(self, method, url, check_id, send=None, follow=False, token=""):
                self.count += 1
                self.log.append((method, url, check_id, dict(send or {}), token))
                if url.startswith(oc.CT):
                    names = known.get("ct", ["*.idiograph.app", "idiograph.app", "www.idiograph.app"])
                    return js(oc, 200, [{"dns_names": names}]) if names is not None else resp(oc, 429)
                query = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
                got = known.get((query["name"].replace("%5F", "_"), query["type"]), [])
                return doh_answer(oc, query["name"], query["type"], got)

        return Dns(oc, {})

    run = run_of(oc, dns_fake())
    oc.check_dns(run)
    check("498: the estate as it is today is clean in DNS", all(o.status == "ok" for o in run.out) and len(run.out) >= 38,
          [o.line() for o in run.out if o.status != "ok"])
    run = run_of(oc, dns_fake({("relay.idiograph.app", "A"): [("A", "203.0.113.9")]}))
    oc.check_dns(run)
    hit = [o for o in run.out if o.status == "FAIL"]
    check("498: a host beyond the known ones (relay.idiograph.app resolving) fails", len(hit) == 1 and "relay.idiograph.app" in hit[0].line(),
          [o.line() for o in hit])
    fake = dns_fake({("relay.idiograph.app", "AAAA"): [("AAAA", "2001:db8::9")]})
    run = run_of(oc, fake)
    oc.check_dns(run)
    hit = [o for o in run.out if o.status == "FAIL"]
    check("498: a guessed host with an IPv6 address alone (an AAAA record, no A) fails", len(hit) == 1 and "relay.idiograph.app" in hit[0].line(),
          [o.line() for o in hit])
    asked_types = {(u.split("name=")[1].split("&")[0], u.split("type=")[1]) for _, u, *_ in fake.log if "dns-query" in u}
    check("498: each of the 28 guesses is asked for A and for AAAA",
          all((f"{g}.idiograph.app", t) in asked_types for g in oc.DNS_GUESSES for t in ("A", "AAAA")), sorted(asked_types)[:5])
    run = run_of(oc, dns_fake({("www.idiograph.app", "CNAME"): [("CNAME", "old-app.herokuapp.com.")]}))
    oc.check_dns(run)
    hit = [o for o in run.out if o.status == "FAIL"]
    check("498: a CNAME to a service no longer in use fails", len(hit) == 1 and "herokuapp" in hit[0].line(), [o.line() for o in hit])
    run = run_of(oc, dns_fake({("idiograph.app", "A"): [("A", "203.0.113.9")]}))
    oc.check_dns(run)
    check("498: an apex that leaves Cloudflare's network fails", any(o.status == "FAIL" and "idiograph.app A" in o.line() for o in run.out),
          [o.line() for o in run.out if o.status != "ok"])
    run = run_of(oc, dns_fake(ct=["*.idiograph.app", "idiograph.app", "staging.idiograph.app"]))
    oc.check_dns(run)
    check("498: a certificate that names another host fails", any(o.status == "FAIL" and "staging.idiograph.app" in o.line() for o in run.out),
          [o.line() for o in run.out if o.status != "ok"])
    run = run_of(oc, dns_fake(ct=None))
    oc.check_dns(run)
    check("498: a certificate log that does not answer is UNCHECKED, the rest still run",
          [o.status for o in run.out if o.cls == "dns"].count("FAIL") == 0 and any(o.status == "UNCHECKED" for o in run.out),
          [o.line() for o in run.out if o.status != "ok"])
    run = run_of(oc, dns_fake({("idiograph.app", "NS"): [("NS", "ns.attacker.example.")]}))
    oc.check_dns(run)
    check("498: name servers that leave Cloudflare fail", any(o.status == "FAIL" and "NS" in o.line() for o in run.out))
    check("498: Cloudflare's own addresses are on its network, others are not",
          oc.in_cloudflare("104.21.12.215") and oc.in_cloudflare("2606:4700:3031::1") and not oc.in_cloudflare("31.14.249.26")
          and not oc.in_cloudflare("not an address"))

    # ── workflows: a tag, a short sha, pull_request_target, permissions that write or are missing ──
    sha = "11d5960a326750d5838078e36cf38b85af677262"
    base = f"name: t\non: [push]\npermissions:\n  contents: read\njobs:\n  a:\n    steps:\n      - uses: actions/checkout@{sha} # v4\n"
    check("498: a workflow pinned to commits with read permissions is clean", oc.workflow_problems(base, "t.yml") == [])
    check("498: an action on a tag fails", any("actions/checkout@v4" in p for p in oc.workflow_problems(base.replace(sha, "v4"), "t.yml")))
    check("498: an action on a 39-character sha fails", bool(oc.workflow_problems(base.replace(sha, sha[:39]), "t.yml")))
    check("498: an action on a branch fails", bool(oc.workflow_problems(base.replace(sha, "main"), "t.yml")))
    check("498: an action with no @ fails", bool(oc.workflow_problems(base.replace("@" + sha, ""), "t.yml")))
    check("498: a local action is left alone", oc.workflow_problems(base.replace("actions/checkout@" + sha, "./.github/a"), "t.yml") == [])
    check("498: a container that is not pinned to a digest fails",
          bool(oc.workflow_problems(base + "      - uses: docker://alpine:3\n", "t.yml")))
    check("498: pull_request_target fails", any("pull_request_target" in p for p in oc.workflow_problems(base.replace("[push]", "[pull_request_target]"), "t.yml")))
    check("498: pull_request_target in a comment is not a use of it",
          oc.workflow_problems("# never pull_request_target\n" + base, "t.yml") == [])
    check("498: no top-level permissions fails", any("no top-level permissions" in p for p in oc.workflow_problems(base.replace("permissions:\n  contents: read\n", ""), "t.yml")))
    check("498: top-level contents: write fails", any("grants" in p for p in oc.workflow_problems(base.replace("read", "write"), "t.yml")))
    check("498: top-level write-all fails", bool(oc.workflow_problems(base.replace("permissions:\n  contents: read\n", "permissions: write-all\n"), "t.yml")))
    check("498: top-level read-all is clean", oc.workflow_problems(base.replace("permissions:\n  contents: read\n", "permissions: read-all\n"), "t.yml") == [])
    check("498: a job's own write permission is not the top level's",
          oc.workflow_problems(base + "    permissions:\n      contents: write\n", "t.yml") == [])
    folder = Path(tempfile.mkdtemp(prefix="idiograph-tests-outside-"))
    try:
        (folder / ".github" / "workflows").mkdir(parents=True)
        (folder / ".github" / "workflows" / "a.yml").write_text(base.replace(sha, "v4"), encoding="utf-8")
        run = run_of(oc, FakeFetcher(oc, {}), root=folder)
        oc.check_workflows(run)
        check("498: check_workflows fails on a folder with an unpinned action", run.out[0].status == "FAIL", statuses(run))
        run = run_of(oc, FakeFetcher(oc, {}), root=Path(tempfile.mkdtemp(prefix="idiograph-tests-outside-")))
        oc.check_workflows(run)
        check("498: check_workflows fails when there are no workflows", run.out[0].status == "FAIL", statuses(run))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    run = run_of(oc, FakeFetcher(oc, {}))
    oc.check_workflows(run)
    check("498: this repository's own workflows all pass", run.out and all(o.status == "ok" for o in run.out) and len(run.out) >= 2,
          [o.line() for o in run.out])

    # ── the release's key ──
    conf = json.loads((support.TOOL / "packaging/tauri/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
    trusted = oc.key_id_of_pubkey(oc.find_key(conf))
    check("498: the app's trusted key id is the one the red-team read", trusted[::-1].hex().upper() == "3CEA6A356EFB3E63", trusted.hex())
    pub, sig_right = minisign(b"\x01\x02\x03\x04\x05\x06\x07\x08")
    _, sig_wrong = minisign(b"\x08\x07\x06\x05\x04\x03\x02\x01")
    check("498: a signature's key id is read from its minisig", oc.key_id_of_signature(sig_right) == oc.key_id_of_pubkey(pub))

    def release_fake(signatures, listing_status=200, download_status=200):
        rels = [{"tag_name": f"v0.9.{i}", "draft": False, "assets": [{"name": "latest.json", "browser_download_url": f"https://dl.example/{i}/latest.json"}]}
                for i in range(len(signatures))] + [{"tag_name": "d", "draft": True, "assets": [{"name": "latest.json", "browser_download_url": "https://dl.example/draft"}]}]
        answers = {("GET", f"{oc.GITHUB}/repos/{oc.REPO}/releases"): js(oc, listing_status, rels, {"x-ratelimit-remaining": "0"} if listing_status == 403 else {})}
        for i, s in enumerate(signatures):
            answers[("GET", f"https://dl.example/{i}/")] = js(oc, download_status, {"platforms": {"darwin-aarch64": {"signature": s}, "windows-x86_64": {"signature": s}}})
        return FakeFetcher(oc, answers)

    run = run_of(oc, release_fake([sig_right, sig_right]))
    key_root = Path(tempfile.mkdtemp(prefix="idiograph-tests-outside-"))
    try:
        (key_root / "packaging/tauri/src-tauri").mkdir(parents=True)
        (key_root / "packaging/tauri/src-tauri/tauri.conf.json").write_text(json.dumps({"plugins": {"updater": {"pubkey": pub}}}), encoding="utf-8")
        for what, sigs, want in (("every release signed by the key is clean", [sig_right, sig_right], ["ok", "ok"]),
                                 ("a release signed by another key fails", [sig_right, sig_wrong], ["ok", "FAIL"])):
            run = run_of(oc, release_fake(sigs), root=key_root)
            oc.check_release_keys(run)
            check(f"498: {what}", [o.status for o in run.out] == want, [o.line() for o in run.out])
        check("498: the failing line names both keys", "0102030405060708" in run.out[1].detail and "0807060504030201" in run.out[1].detail,
              run.out[1].detail)
        run = run_of(oc, release_fake([sig_right], listing_status=403), root=key_root)
        oc.check_release_keys(run)
        check("498: the API's rate limit is UNCHECKED, not a failure", run.out[0].status == "UNCHECKED", [o.line() for o in run.out])
        run = run_of(oc, release_fake([sig_right], download_status=404), root=key_root)
        oc.check_release_keys(run)
        check("498: a latest.json that cannot be downloaded is UNCHECKED", run.out[0].status == "UNCHECKED", [o.line() for o in run.out])
        (key_root / "packaging/tauri/src-tauri/tauri.conf.json").write_text("{}", encoding="utf-8")
        run = run_of(oc, release_fake([sig_right]), root=key_root)
        oc.check_release_keys(run)
        check("498: a config with no pubkey fails", run.out[0].status == "FAIL", [o.line() for o in run.out])
    finally:
        shutil.rmtree(key_root, ignore_errors=True)

    # ── Actions runs on a commit no public ref holds ──
    def runs_fake(runs, compares, listing_status=200):
        answers = {("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs"): js(oc, listing_status, {"workflow_runs": runs})}
        answers[("GET", f"{oc.GITHUB}/repos/{oc.REPO}/pulls?")] = js(oc, 200, [])   # no pull request came from the branch
        for ref_sha, state in compares.items():
            answers[("GET", f"{oc.GITHUB}/repos/{oc.REPO}/compare/{ref_sha}")] = (
                js(oc, 200, {"status": state}) if state else resp(oc, 404, body="{}"))
        return FakeFetcher(oc, answers)

    def one(sha_, branch="feature", **more):
        return {"id": 7, "head_sha": sha_, "head_branch": branch, "created_at": "2026-12-18T01:00:00Z", **more}

    held, orphan, known = "a" * 40, "b" * 40, "316694757f" + "0" * 30
    for what, runs, compares, want in (
        ("a run on a commit main holds is clean", [one(held)], {f"main...{held}": "behind"}, "ok"),
        ("a run on a commit main's tip is clean", [one(held)], {f"main...{held}": "identical"}, "ok"),
        ("a run on a branch's commit, the branch still there, is clean", [one(held)], {f"main...{held}": "ahead", f"feature...{held}": "identical"}, "ok"),
        ("a force-pushed away commit (diverged from main, no other ref) fails", [one(orphan, "main")], {f"main...{orphan}": "diverged"}, "FAIL"),
        ("a run on a deleted branch fails", [one(orphan, "macsmoke/macsmoke")],
         {f"main...{orphan}": "ahead", f"macsmoke%2Fmacsmoke...{orphan}": None}, "FAIL"),
        ("the two commits known and looked at are let through", [one(known)], {}, "ok"),
        ("a compare that cannot be answered is UNCHECKED", [one(held)], {}, "UNCHECKED"),
    ):
        run = run_of(oc, runs_fake(runs, compares))
        oc.check_runs(run)
        check(f"498: {what}", run.out[0].status == want, [o.line() for o in run.out])
    run = run_of(oc, runs_fake([one(orphan, "main")], {f"main...{orphan}": "diverged"}))
    oc.check_runs(run)
    check("498: the failing line names the run, the commit and the branch",
          "run 7" in run.out[0].detail and orphan[:10] in run.out[0].detail and "'main'" in run.out[0].detail, run.out[0].detail)
    run = run_of(oc, runs_fake([], {}, listing_status=500))
    oc.check_runs(run)
    check("498: a run list that does not answer is UNCHECKED", run.out[0].status == "UNCHECKED", [o.line() for o in run.out])
    fake = runs_fake([one(held)], {f"main...{held}": "behind"})
    oc.check_runs(run_of(oc, fake, token="t"), hours=26)
    asked = fake.log[0][1]
    check("498: the run list asks for the window since the last run only (created >= 26 hours ago)",
          "created=%3E%3D2026-12-17T10:00:00Z" in asked, asked)

    # ── round 2: a stranger's fork PR, a pull request's own ref, a log zip of any size or none ──
    fork = one(orphan, "feature", head_repository={"full_name": "stranger/idiograph"})
    run = run_of(oc, runs_fake([fork], {f"main...{orphan}": "diverged"}))
    oc.check_runs(run)
    check("498: a run from a stranger's fork is let through (the fork holds the commit)", run.out[0].status == "ok", [o.line() for o in run.out])
    own = one(orphan, "gone", head_repository={"full_name": oc.REPO})
    run = run_of(oc, runs_fake([own], {f"main...{orphan}": "diverged", f"gone...{orphan}": None}))
    oc.check_runs(run)
    check("498: a branch pushed and deleted on the repository itself still fails", run.out[0].status == "FAIL", [o.line() for o in run.out])

    # ── round 3: a pull request's branch, merged, closed or pushed again, from the shapes GitHub sends ──
    # tests/outside_check/ holds GitHub's own answers of 18 December, trimmed to what is read (no person in them):
    # the run of closed PR #1, whose `pull_requests` GitHub emptied when it closed, the pulls lookup that finds it,
    # the run of open Dependabot PR #2, and the lookup's answer for a branch no pull request came from.
    shapes = support.TOOL / "tests" / "outside_check"

    def shape(name):
        return json.loads((shapes / name).read_text(encoding="utf-8"))

    pulls = f"{oc.GITHUB}/repos/{oc.REPO}/pulls?"
    closed_run, closed_prs, open_run = shape("run_closed_pr.json"), shape("pulls_closed_pr.json"), shape("run_open_pr.json")
    check("498: the closed pull request's run has the shape GitHub sends: pull_requests emptied, the head repository ours",
          closed_run["pull_requests"] == [] and closed_run["head_repository"]["full_name"] == oc.REPO
          and closed_prs[0]["head"]["ref"] == closed_run["head_branch"], closed_run)

    def pr_fake(runs, compares, lookup):
        orphans = {r["head_sha"] for r in runs}
        refs = {f"refs%2Fpull%2F{n}%2Fhead...{s}": "diverged" for n in (1, 2) for s in orphans}
        fake = runs_fake(runs, {**refs, **compares})
        if lookup is not None:
            fake.answers[("GET", pulls)] = js(oc, 200, lookup) if not isinstance(lookup, int) else resp(oc, lookup, body="{}")
        return fake

    c_sha, c_branch = closed_run["head_sha"], urllib.parse.quote(closed_run["head_branch"], safe="")
    fake = pr_fake([closed_run], {f"main...{c_sha}": "diverged", f"{c_branch}...{c_sha}": None}, closed_prs)
    run = run_of(oc, fake)
    oc.check_runs(run)
    check("498: a run on a closed pull request's commit, its branch deleted and pull_requests empty, is let through",
          run.out[0].status == "ok", [o.line() for o in run.out])
    asked = [u for _, u, *_ in fake.log if u.startswith(pulls)]
    check("498: the pull request is looked up by its branch, any state, on the repository's own owner",
          len(asked) == 1 and "state=all" in asked[0] and "head=Pharkie%3Arenovate%2Fconfigure" in asked[0], asked)

    old = "c" * 40   # Dependabot pushed the branch again: the run's commit is no longer its tip nor in refs/pull/2/head
    rebased = dict(open_run, head_sha=old)
    o_branch = urllib.parse.quote(open_run["head_branch"], safe="")
    open_pr = dict(closed_prs[0], number=2, state="open", created_at="2026-12-17T22:27:50Z", closed_at=None,
                   head=dict(closed_prs[0]["head"], ref=open_run["head_branch"]))
    fake = pr_fake([rebased], {f"main...{old}": "diverged", f"{o_branch}...{old}": "diverged"}, [open_pr])
    run = run_of(oc, fake)
    oc.check_runs(run)
    check("498: a commit a pull request's branch was pushed past (a Dependabot rebase) is let through",
          run.out[0].status == "ok", [o.line() for o in run.out])

    gone = dict(closed_run, head_sha=orphan, head_branch="adams-gone", pull_requests=[])
    fake = pr_fake([gone], {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None}, shape("pulls_none.json"))
    run = run_of(oc, fake)
    oc.check_runs(run)
    check("498: a branch pushed and deleted with no pull request still fails, and says no pull request came from it",
          run.out[0].status == "FAIL" and "no pull request" in run.out[0].detail, [o.line() for o in run.out])
    other = dict(closed_prs[0], head=dict(closed_prs[0]["head"], ref="adams-gone-not"))
    run = run_of(oc, pr_fake([gone], {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None}, [other]))
    oc.check_runs(run)
    check("498: a pull request from another branch does not let it through", run.out[0].status == "FAIL", [o.line() for o in run.out])
    # a branch name used again: only a pull request alive when the run was made lets it through (idg-0tzh)
    def window(created_at, closed_at, run_at, state="closed"):
        pr = dict(closed_prs[0], state=state, created_at=created_at, closed_at=closed_at,
                  head=dict(closed_prs[0]["head"], ref="adams-gone"))
        r = dict(gone, created_at=run_at)
        run_ = run_of(oc, pr_fake([r], {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None}, [pr]))
        oc.check_runs(run_)
        return run_.out[0]

    check("498: a run made while its pull request was open is let through",
          window("2026-12-17T08:00:00Z", "2026-12-17T20:00:00Z", "2026-12-17T12:00:00Z").status == "ok")
    check("498: a run made in the seconds before its pull request (the branch pushed first) is let through",
          window("2026-12-17T08:00:00Z", "2026-12-17T20:00:00Z", "2026-12-17T07:59:30Z").status == "ok")
    check("498: a run made in the minutes after its pull request closed is let through",
          window("2026-12-17T08:00:00Z", "2026-12-17T20:00:00Z", "2026-12-17T20:05:00Z").status == "ok")
    check("498: a run on a pull request still open is let through whatever its age",
          window("2026-11-01T08:00:00Z", None, "2026-12-17T12:00:00Z", state="open").status == "ok")
    late = window("2026-12-10T08:00:00Z", "2026-12-10T20:00:00Z", "2026-12-17T12:00:00Z")
    check("498: a branch name used again a week after its pull request closed is not let through, and says so",
          late.status == "FAIL" and "no pull request" in late.detail, late.line())
    early = window("2026-12-18T08:00:00Z", None, "2026-12-17T12:00:00Z", state="open")
    check("498: a run made before the pull request of the same branch name was opened fails", early.status == "FAIL", early.line())
    check("498: a pull request with no readable date is UNCHECKED, not let through",
          window("not a date", "2026-12-17T20:00:00Z", "2026-12-17T12:00:00Z").status == "UNCHECKED")
    check("498: a run with no readable time is UNCHECKED",
          window("2026-12-17T08:00:00Z", "2026-12-17T20:00:00Z", None).status == "UNCHECKED")
    run = run_of(oc, pr_fake([gone], {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None}, 500))
    oc.check_runs(run)
    check("498: a pull request lookup that cannot be answered is UNCHECKED, not a failure", run.out[0].status == "UNCHECKED",
          [o.line() for o in run.out])

    second = dict(closed_run, id=8, head_sha="d" * 40)
    fake = pr_fake([closed_run, second], {f"main...{c_sha}": "diverged", f"main...{'d' * 40}": "diverged"}, closed_prs)
    oc.check_runs(run_of(oc, fake))
    check("498: a branch's pull request is asked once, for two runs on it", sum(u.startswith(pulls) for _, u, *_ in fake.log) == 1, fake.log)
    fake = pr_fake([closed_run], {f"main...{c_sha}": "behind"}, closed_prs)
    oc.check_runs(run_of(oc, fake))
    check("498: no pull request is looked up when main holds the commit", not any(u.startswith(pulls) for _, u, *_ in fake.log), fake.log)

    deleted_fork = dict(closed_run, head_sha=orphan, head_repository=None)
    run = run_of(oc, pr_fake([deleted_fork], {f"main...{orphan}": "diverged"}, shape("pulls_none.json")))
    oc.check_runs(run)
    check("498: a pull request's run from a fork since deleted (head_repository null) is let through", run.out[0].status == "ok",
          [o.line() for o in run.out])
    pushed = dict(gone, event="push", head_repository=None)
    run = run_of(oc, pr_fake([pushed], {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None}, shape("pulls_none.json")))
    oc.check_runs(run)
    check("498: a push run with no head repository is not taken for a fork", run.out[0].status == "FAIL", [o.line() for o in run.out])

    fake = runs_fake([one(held)], {f"main...{held}": "behind"})
    fake.answers[("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs")] = js(oc, 200, {"total_count": 101, "workflow_runs": [one(held)]})
    run = run_of(oc, fake)
    oc.check_runs(run)
    check("498: a run list longer than one page is UNCHECKED, not ok", run.out[0].status == "UNCHECKED" and "1 of 101" in run.out[0].detail,
          [o.line() for o in run.out])

    import io as _io
    import zipfile as _zip
    good = _io.BytesIO()
    with _zip.ZipFile(good, "w") as z:
        z.writestr("1_job.txt", "fine\n")
    runs_list = {"workflow_runs": [{"id": 1, "status": "completed"}, {"id": 2, "status": "completed"},
                                   {"id": 3, "status": "in_progress"}, {"id": 4, "status": "completed"}]}
    logs = FakeFetcher(oc, {("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs?"): js(oc, 200, runs_list),
                            ("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs/1/logs"): resp(oc, 200, body=good.getvalue()),
                            ("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs/2/logs"): resp(oc, 200, body=b"PK\x03\x04 cut short"),
                            ("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs/4/logs"): resp(oc, 404)})
    folder = Path(tempfile.mkdtemp(prefix="idiograph-tests-outside-"))
    try:
        try:
            said = oc.fetch_logs(run_of(oc, logs, token="t"), folder)
            raised = ""
        except Exception as err:
            said, raised = "", f"{type(err).__name__}: {err}"
        check("498: a log zip that cannot be read is said plainly, with its run, and does not raise", not raised and "run 2" in said
              and "1 of 4" in said, (said, raised))
        many = FakeFetcher(oc, {("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs?"): js(oc, 200, {"total_count": 150, "workflow_runs": []})})
        said = oc.fetch_logs(run_of(oc, many, token="t"), folder)
        check("498: a week of runs longer than one page says the runs it did not list", "150 runs past the first 0" in said, said)
        check("498: the readable logs are still unzipped, and a run still going is not asked for",
              (folder / "1" / "1_job.txt").is_file() and not any("runs/3/logs" in u for _, u, *_ in logs.log), logs.log)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    check("498: a SERVFAIL from the resolver is no answer, not 'does not exist'",
          oc.doh(run_of(oc, FakeFetcher(oc, {("GET", oc.DOH): doh_answer(oc, "x.idiograph.app", "A", [], rcode=2)})), "dns", "x.idiograph.app", "A") is None)
    check("498: a security.txt Expires with no zone is read as UTC and does not crash",
          oc.security_txt_problem(resp(oc, 200, body="Contact: x\nExpires: 2099-01-01T00:00:00\n")) == "")

    # ── idg-499d: a run made before its pull request, and a closed pull request with no closing time ──
    pr_of = lambda **over: dict(closed_prs[0], head=dict(closed_prs[0]["head"], ref="adams-gone"), **over)
    before = pr_of(state="closed", created_at="2026-12-17T12:00:00Z", closed_at="2026-12-17T13:00:00Z")
    early_run = dict(gone, created_at="2026-12-17T02:00:00Z")
    base_refs = {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None}
    fake = pr_fake([early_run], {**base_refs, f"refs%2Fpull%2F1%2Fhead...{orphan}": "behind"}, [before])
    run = run_of(oc, fake)
    oc.check_runs(run)
    check("498: a run made hours before its pull request opened passes when refs/pull/N/head holds its commit",
          run.out[0].status == "ok", [o.line() for o in run.out])
    run = run_of(oc, pr_fake([early_run], base_refs, [before]))
    oc.check_runs(run)
    check("498: a run made before a pull request that does not hold its commit still fails", run.out[0].status == "FAIL",
          [o.line() for o in run.out])
    fake = pr_fake([early_run], base_refs, [before])
    fake.answers[("GET", f"{oc.GITHUB}/repos/{oc.REPO}/compare/refs%2Fpull%2F1%2Fhead...{orphan}")] = resp(oc, 500, body="{}")
    run = run_of(oc, fake)
    oc.check_runs(run)
    check("498: a pull request's ref that cannot be asked is UNCHECKED, not a failure", run.out[0].status == "UNCHECKED",
          [o.line() for o in run.out])
    check("498: a closed pull request with no closing time is UNCHECKED, not open for good",
          window("2026-12-17T08:00:00Z", None, "2026-12-17T12:00:00Z").status == "UNCHECKED")

    # ── idg-3l60: the public PushEvents, a force push or a deleted branch with no Actions run ──
    def push(before_, head_, ref="refs/heads/main", at="2026-12-18T01:00:00Z", kind="PushEvent"):
        return {"type": kind, "created_at": at, "payload": {"ref": ref, "before": before_, "head": head_, "push_id": 1,
                                                              "repository_id": 1}}

    def pushes_of(events, compares, lookup=(), status=200, headers=None):
        fake = runs_fake([], compares)
        fake.answers[("GET", f"{oc.GITHUB}/repos/{oc.REPO}/events")] = js(oc, status, events, headers)
        fake.answers[("GET", pulls)] = js(oc, 200, list(lookup))
        run_ = run_of(oc, fake)
        oc.check_pushes(run_)
        return run_.out[0], fake

    zero, tip, older = "0" * 40, "e" * 40, "f" * 40
    on_main = {f"main...{tip}": "identical", f"main...{older}": "behind"}
    out_, fake = pushes_of([push(older, tip)], on_main)
    check("498: pushes whose commits main holds are clean", out_.status == "ok" and "2 commits" in out_.detail, out_.line())
    out_, _ = pushes_of([push(orphan, tip)], {**on_main, f"main...{orphan}": "diverged"})
    check("498: a force push on main (the commit before is held by no ref) fails, naming the ref and commit",
          out_.status == "FAIL" and "refs/heads/main" in out_.detail and orphan[:10] in out_.detail, out_.line())
    out_, _ = pushes_of([push(zero, orphan, "refs/heads/adams-gone")],
                        {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None})
    check("498: a push to a branch since deleted, with no pull request, fails", out_.status == "FAIL", out_.line())
    out_, _ = pushes_of([push(zero, orphan, "refs/heads/adams-gone")],
                        {f"main...{orphan}": "diverged", f"adams-gone...{orphan}": None,
                         f"refs%2Fpull%2F1%2Fhead...{orphan}": "identical"}, [before])
    check("498: a commit a pull request's head holds is fine", out_.status == "ok", out_.line())
    out_, fake = pushes_of([push(known, tip)], on_main)
    check("498: the known commits and a new ref's zeros are not asked about", out_.status == "ok"
          and not any(known in u or zero in u for _, u, *_ in fake.log), fake.log)
    out_, fake = pushes_of([push(orphan, tip, at="2026-12-01T00:00:00Z"), push(older, tip),
                            push(orphan, orphan, kind="CreateEvent")], on_main)
    check("498: only PushEvents since the last run are looked at", out_.status == "ok" and "1 pushes" in out_.detail, out_.line())
    for what, answer in (("a rate limit", dict(status=403, headers={"x-ratelimit-remaining": "0"})),
                         ("an outage", dict(status=502))):
        out_, _ = pushes_of([], {}, **answer)
        check(f"498: the event list under {what} is UNCHECKED", out_.status == "UNCHECKED", out_.line())
    out_, _ = pushes_of([push(older, tip)], {})
    check("498: a push that cannot be looked up is UNCHECKED", out_.status == "UNCHECKED", out_.line())
    out_, _ = pushes_of([{"type": "PushEvent", "created_at": "2026-12-18T01:00:00Z", "payload": {}}], {})
    check("498: a PushEvent with no before or head is UNCHECKED, not ok", out_.status == "UNCHECKED", out_.line())
    out_, fake = pushes_of([push(older, tip)] * 100, on_main)
    check("498: more events than three pages is UNCHECKED, and three pages are read",
          out_.status == "UNCHECKED" and sum("/events?" in u for _, u, *_ in fake.log) == 3, out_.line())

    both = {f"main...{orphan}": "diverged", f"tmp...{orphan}": None, f"feature...{orphan}": "identical"}
    pair = [push(zero, orphan, "refs/heads/tmp"), push(zero, orphan, "refs/heads/feature")]
    for order, events in (("the deleted branch first", pair), ("the branch that holds it first", pair[::-1])):
        out_, _ = pushes_of(events, both)
        check(f"498: a commit on two branches, one deleted, is held by the other ({order})", out_.status == "ok", out_.line())
    out_, _ = pushes_of(pair, {**both, f"feature...{orphan}": None})
    check("498: a commit on two branches that are both gone fails once", out_.status == "FAIL" and out_.detail.count(orphan[:10]) == 1, out_.line())
    out_, _ = pushes_of(pair, {f"main...{orphan}": "diverged", f"tmp...{orphan}": None})
    check("498: a commit one branch lacks and the other cannot be asked about is UNCHECKED", out_.status == "UNCHECKED", out_.line())
    stale = push(older, tip, at="2026-12-01T00:00:00Z")

    class Pages(FakeFetcher):
        def request(self, method, url, check_id, send=None, follow=False, token="", timeout=None):
            if "/events?" in url:
                rows = [stale] + [push(older, tip)] * 99 if url.endswith("page=1") else [push(zero, orphan, "refs/heads/adams-gone")]
                return js(oc, 200, rows)
            if f"compare/main...{orphan}" in url:
                return js(oc, 200, {"status": "diverged"})
            if "/compare/adams-gone" in url:
                return resp(oc, 404, body="{}")
            if "/compare/" in url:
                return js(oc, 200, {"status": "identical"})
            return js(oc, 200, [])

    run = run_of(oc, Pages(oc, {}))
    oc.check_pushes(run)
    check("498: an old event among new ones does not end the reading: the next page is read",
          run.out[0].status == "FAIL", run.out[0].line())

    # ── idg-9hyf: what the Wayback Machine captured is still served ──
    def archive(captured, live=None, status=200, error=""):
        answers = {("GET", "https://web.archive.org/cdx/"): resp(oc, status, body=captured if isinstance(captured, str)
                                                             else json.dumps([["original"]] + [[u] for u in captured]), error=error)}
        for url_, code in (live or {}).items():
            answers[("HEAD", url_)] = resp(oc, code)
        answers[("HEAD", "https://idiograph.app/")] = resp(oc, 200)
        fake = FakeFetcher(oc, answers)
        run_ = run_of(oc, fake)
        oc.check_archive(run_)
        return run_, fake

    captured = ["https://idiograph.app/", "http://idiograph.app:80/style.css?v=2", "https://idiograph.app/api/updates/confirm?t=x",
                "https://idiograph.app/features/f1-steps.webp", "https://www.idiograph.app/favicon.svg"]
    run, fake = archive(captured)
    check("498: captured paths the site still serves are clean; a Worker's route and a removed path are not asked",
          run.out[0].status == "ok" and "3 captured" in run.out[0].detail
          and not any("/api/" in u or "f1-steps" in u or "?" in u for m, u, *_ in fake.log if m == "HEAD"), (run.out[0].line(), fake.log))
    run, _ = archive(["https://idiograph.app/old.html"], {"https://idiograph.app/old.html": 404})
    check("498: a captured path the site no longer serves fails, naming it", run.out[0].status == "FAIL" and "/old.html (404)" in run.out[0].detail,
          run.out[0].line())
    for what, made in (("503", archive([], status=503)), ("no answer", archive([], status=0, error="timeout")),
                       ("an empty list", archive("[]"))):
        run = made[0]
        check(f"498: the archive with {what} is UNCHECKED, and even a Monday run is not failed by it",
              run.out[0].status == "UNCHECKED" and oc.report(run, io.StringIO(), unchecked_fails=True) == 0, run.out[0].line())
    for what, made in (("a 400", archive([], status=400)), ("no JSON", archive("<html>"))):
        run = made[0]
        check(f"498: the archive with {what} is UNCHECKED and counts on a Monday",
              run.out[0].status == "UNCHECKED" and oc.report(run, io.StringIO(), unchecked_fails=True) == 1, run.out[0].line())
    run, fake = archive([], status=503)
    check("498: the archive is given longer than the estate (60 s or more) and one more try, after a wait",
          len(fake.timeouts) == 2 and all(t and t >= 60 for t in fake.timeouts) and fake.slept == [getattr(oc, "WAYBACK_RETRY_WAIT", None)],
          (fake.timeouts, fake.slept))
    tries = [resp(oc, 503), resp(oc, 200, body=json.dumps([["original"], ["https://idiograph.app/"]]))]
    fake = FakeFetcher(oc, {("GET", "https://web.archive.org/cdx/"): lambda: tries.pop(0),
                            ("HEAD", "https://idiograph.app/"): resp(oc, 200)})
    run = run_of(oc, fake)
    oc.check_archive(run)
    check("498: the archive answering on the second try is used", run.out[0].status == "ok", run.out[0].line())
    given = []
    saved_opener = oc.urllib.request.build_opener

    class Opener:
        def open(self, req, timeout=None):
            given.append(timeout)
            raise OSError("not asked")

    oc.urllib.request.build_opener = lambda *a_: Opener()
    try:
        for deadline in (0, 40):
            oc.Fetcher(pace=0, relay_pace=0, clock=lambda: 0.0, deadline=deadline).request("GET", "https://x.invalid/", "x", timeout=90)
    except TypeError as err:
        given.append(str(err))
    finally:
        oc.urllib.request.build_opener = saved_opener
    check("498: a request's own timeout is used, and cut to what the run's deadline has left", given == [90, 40], given)
    run, _ = archive(["https://idiograph.app/slow"], {"https://idiograph.app/slow": 500})
    check("498: a captured path that answers 500 is UNCHECKED", run.out[0].status == "UNCHECKED", run.out[0].line())

    # ── idg-n5w2: GPS, author and home folder metadata in binary files ──
    def tiff(tag, value=b"Sam\0"):
        return (b"II*\0" + (8).to_bytes(4, "little") + (1).to_bytes(2, "little") + tag.to_bytes(2, "little")
                + (2).to_bytes(2, "little") + len(value).to_bytes(4, "little") + value.ljust(4, b"\0")[:4] + bytes(4))

    def png(kind, body):
        return b"\x89PNG\r\n\x1a\n" + len(body).to_bytes(4, "big") + kind + body + bytes(4)

    def zipped(files):
        out_ = io.BytesIO()
        with zipfile.ZipFile(out_, "w", zipfile.ZIP_DEFLATED) as z:
            for name, text in files.items():
                z.writestr(name, text)
        return out_.getvalue()

    core = '<cp:coreProperties><dc:creator>%s</dc:creator></cp:coreProperties>'
    home = "/Us" + "ers/somebody/Pictures/a.png"
    for what, data, want in (
        ("a JPEG with GPS", b"\xff\xd8Exif\0\0" + tiff(0x8825), "GPS"),
        ("a PNG with an Exif artist", png(b"eXIf", tiff(0x013B)), "author"),
        ("a WEBP with GPS", b"RIFF\0\0\0\0WEBPEXIF\x20\0\0\0" + tiff(0x8825), "GPS"),
        ("a PNG with an Author text", png(b"tEXt", b"Author\0Somebody"), "author"),
        ("a PNG with a compressed home path", png(b"zTXt", b"Source\0\0" + zlib.compress(home.encode())), "home folder"),
        ("an MP4 with a place", b"\0\0\0\x18ftypmp42\xa9xyz+51-000/", "GPS"),
        ("an MP4 with an author", b"\0\0\0\x18ftypmp42\0\0\0\x16auth\0\0\0\0\0\0Somebody", "author"),
        ("a workbook with a creator", zipped({"docProps/core.xml": core % "Somebody"}), "author"),
        ("a workbook with a home path inside", zipped({"xl/a.xml": home}), "home folder"),
        ("an XMP creator", b"\0<x:xmpmeta><dc:creator>Somebody</dc:creator>", "author"),
        ("a Matroska artist tag", b"\x1a\x45\xdf\xa3\x45\xa3\x86ARTIST", "author"),
        ("a Windows home path", b"\0C:\\Us" + b"ers\\somebody\\a", "home folder"),
        ("a PNG with a compressed iTXt home path", png(b"iTXt", b"XML:com.adobe.xmp\0\x01\0\0\0" + zlib.compress(home.encode())),
         "home folder"),
        ("a PNG with a compressed iTXt home path, language and translation set",
         png(b"iTXt", b"Comment\0\x01\0en\0Note\0" + zlib.compress(home.encode())), "home folder"),
        ("an iPhone video's place", b"\0\0\0\x18ftypqt  com.apple.quicktime.location.ISO6709+51-000/", "GPS"),
        ("an iPhone video's author", b"\0\0\0\x18ftypqt  com.apple.quicktime.author Sam", "author"),
        ("a home path under file://", b"\0file:///ho" + b"me/somebody/a", "home folder"),
    ):
        found = oc.metadata_of(data)
        check(f"498: {what} is found", any(want in f for f in found), found)
    check("498: openpyxl as a workbook's creator, made-up homes and a plain picture pass",
          oc.metadata_of(zipped({"docProps/core.xml": core % "openpyxl"})) == []
          and oc.metadata_of(b"\0/Users/wren/x /home/runner/work") == [] and oc.metadata_of(png(b"tEXt", b"Software\0x")) == [])
    picture = b"\0<x:xmpmeta><dc:creator>Somebody</dc:creator>"
    made = core % "openpyxl"
    for order, files in (("the picture first", [("xl/media/a.png", picture), ("docProps/core.xml", made)]),
                         ("core.xml first", [("docProps/core.xml", made), ("xl/media/a.png", picture)])):
        found = oc.metadata_of(zipped(dict(files)))
        check(f"498: a picture's author in a workbook is kept, {order}", found == ["author (XMP, PDF or Matroska)"], found)
    check("498: a URL with /home/ in it is no home folder path",
          oc.metadata_of(b"\0https://example.org/ho" + b"me/page/") == [])
    check("498: a blank Exif artist is no author", oc.metadata_of(png(b"eXIf", tiff(0x013B, b" \0"))) == []
          and oc.metadata_of(png(b"eXIf", tiff(0x013B, b""))) == [])
    run = run_of(oc, FakeFetcher(oc, {}))
    by_git = oc.tracked_names
    if not (run.root / ".git").exists():
        # the gate runs the suite in a plain copy of the tree, with no git to ask: every file of the copy, then
        oc.tracked_names = lambda root: [p.relative_to(root).as_posix() for p in sorted(root.rglob("*"))
                                         if p.is_file() and "__pycache__" not in p.parts]
    try:
        oc.check_metadata(run)
    finally:
        oc.tracked_names = by_git
    check("498: this repository's own binary files pass", run.out[0].status == "ok", run.out[0].line())
    meta = Path(tempfile.mkdtemp(prefix="idiograph-tests-outside-"))
    try:
        run = run_of(oc, FakeFetcher(oc, {}), root=meta)
        oc.check_metadata(run)
        check("498: a folder git cannot list is UNCHECKED", run.out[0].status == "UNCHECKED", run.out[0].line())
        subprocess.run(["git", "init", "-q", str(meta)], check=True, capture_output=True)
        (meta / "p.jpg").write_bytes(b"\xff\xd8\0Exif\0\0" + tiff(0x8825))
        subprocess.run(["git", "-C", str(meta), "add", "-A"], check=True, capture_output=True)
        run = run_of(oc, FakeFetcher(oc, {}), root=meta)
        oc.check_metadata(run)
        check("498: a tracked picture with GPS fails, naming the file", run.out[0].status == "FAIL" and "p.jpg: GPS" in run.out[0].detail,
              run.out[0].line())
    finally:
        shutil.rmtree(meta, ignore_errors=True)
    check("498: the weekly checks run with the weekly scan alone, not daily",
          oc.WEEKLY_ONLY <= oc.classes_for("", True) and not oc.WEEKLY_ONLY & oc.classes_for("")
          and "repo-pushes" in oc.classes_for("") and oc.WEEKLY_ONLY <= set(oc.CLASSES))

    # ── whatever a server sends, no check stops the run ──
    def broken(run_):
        raise KeyError("a shape no one expected")

    saved_mail = oc.check_mail
    oc.check_mail = broken
    try:
        run = run_of(oc, FakeFetcher(oc, {}))
        oc.run_checks(run, {"mail", "repo-workflows"}, "")
    except KeyError as err:
        check("498: a check that raises does not end the run", False, err)
    finally:
        oc.check_mail = saved_mail
    mail = [o for o in run.out if o.cls == "mail"]
    check("498: a check that raises is UNCHECKED with why, and the checks after it still run",
          [o.status for o in mail] == ["UNCHECKED"] and "KeyError" in mail[0].detail
          and any(o.cls == "repo-workflows" for o in run.out), [o.line() for o in run.out][:4])
    check("498: such an UNCHECKED fails a Monday run and not a daily one",
          oc.report(run, io.StringIO()) == 0 and oc.report(run, io.StringIO(), unchecked_fails=True) == 1)

    # ── the pace, the User-Agent, no credential: through a real Fetcher on a server on this computer ──
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.command, self.path, dict(self.headers)))
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{self.server.server_address[1]}/there")
                self.end_headers()
                return
            if self.path == "/big":
                self.send_response(200)
                self.send_header("Content-Length", "3000000")
                self.end_headers()
                self.wfile.write(b"x" * 3_000_000)
                return
            if self.path.split("?")[0] in ("/cut", "/cut404"):   # a chunked body that ends part-way through a chunk
                self.send_response(404 if self.path == "/cut404" else 200)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                self.wfile.write(b"100\r\nhalf")
                return
            if self.path == "/short":
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
                self.wfile.write(b"[")
                return
            self.send_response(404)
            self.end_headers()

        do_OPTIONS = do_GET

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        now = [100.0]
        slept = []

        def sleep(s):
            slept.append(round(s, 3))
            now[0] += s

        f = oc.Fetcher(pace=1.0, relay_pace=2.0, clock=lambda: now[0], sleep=sleep)
        a = f.request("GET", f"http://127.0.0.1:{port}/one", "web-paths", token="not-for-here")
        f.request("GET", f"http://127.0.0.1:{port}/relay/v1/operator/usage", "web-auth")
        f.request("OPTIONS", f"http://127.0.0.1:{port}/relay/v1/x", "web-cors", send={"Origin": "https://evil.example"})
        f.request("GET", f"http://127.0.0.1:{port}/two", "web-paths")
        red = f.request("GET", f"http://127.0.0.1:{port}/redirect", "web-paths")
        for path, what in (("/cut", "a chunked answer cut off"), ("/cut404", "a chunked error answer cut off"),
                           ("/short", "an answer shorter than its Content-Length")):
            try:
                got = oc.Fetcher(pace=0, relay_pace=0).request("GET", f"http://127.0.0.1:{port}{path}", "x")
            except Exception as err:   # noqa: BLE001
                check(f"498: {what} is no answer, not a crash", False, err)
                continue
            check(f"498: {what} is no answer, not a crash", got.status == 0 and "IncompleteRead" in got.error, (got.status, got.error))
        saved_wayback, oc.WAYBACK = oc.WAYBACK, f"http://127.0.0.1:{port}/cut?limit="
        try:
            cut = run_of(oc, oc.Fetcher(pace=0, relay_pace=0, sleep=lambda s_: None))
            oc.check_archive(cut)
            check("498: the archive cut off is UNCHECKED, and even a Monday run is not failed by it",
                  cut.out[0].status == "UNCHECKED" and cut.out[0].soft, cut.out[0].line())
        except Exception as err:   # noqa: BLE001
            check("498: the archive cut off is UNCHECKED, and even a Monday run is not failed by it", False, err)
        finally:
            oc.WAYBACK = saved_wayback
        check("498: a body of 3 MB (a log zip) is read whole",
              len(oc.Fetcher(pace=0, relay_pace=0).request("GET", f"http://127.0.0.1:{port}/big", "x").body) == 3_000_000)
        check("498: the answer is read, a 404 as a status", a.status == 404 and f.count == 5)
        check("498: a redirect is not followed on the estate (its own status is the answer)", red.status == 302
              and not any(p == "/there" for _, p, _ in seen))
        check("498: one request a second, and two before the relay's route", slept == [2.0, 2.0, 1.0, 1.0], slept)
        uas = [h.get("User-Agent", "") for _, _, h in seen]
        check("498: each User-Agent names the check and the repository",
              "idiograph-outside-check/web-paths" in uas[0] and "idiograph-outside-check/web-auth" in uas[1] and all(oc.REPO in u for u in uas), uas)
        check("498: no credential goes to a host that is not GitHub's API", all("Authorization" not in h for _, _, h in seen))
        check("498: an OPTIONS is sent as an OPTIONS with the origin asked", any(m == "OPTIONS" and h.get("Origin") == "https://evil.example" for m, _, h in seen))
        saved, oc.GITHUB = oc.GITHUB, f"http://127.0.0.1:{port}"
        try:
            seen.clear()
            f2 = oc.Fetcher(pace=0, relay_pace=0)
            f2.request("GET", f"{oc.GITHUB}/redirect", "repo-runs", follow=True, token="t")
            sent = {p: h for _, p, h in seen}
            check("498: a followed redirect is followed", "/redirect" in sent and "/there" in sent, sent.keys())
            check("498: the token goes with the API request and is dropped on the redirect to another address",
                  sent.get("/redirect", {}).get("Authorization") == "Bearer t" and "Authorization" not in sent.get("/there", {}), sent)
        finally:
            oc.GITHUB = saved
    finally:
        server.shutdown()
    fake = FakeFetcher(oc, {("GET", oc.GITHUB): js(oc, 200, {"workflow_runs": []})})
    oc.github(run_of(oc, fake, token="t"), "/repos/x", "repo-runs")
    check("498: the token goes to the API request", fake.log[0][4] == "t")

    # ── the table's own rules ──
    table = oc.asks("https://idiograph-feedback.example.workers.dev")
    check("498: every row of the table is a read (GET, HEAD or OPTIONS) over https with a source and a class in CLASSES",
          all(a.method in ("GET", "HEAD", "OPTIONS") and a.url.startswith("https://") and a.source and a.cls in oc.CLASSES for a in table))
    check("498: no row sends a credential", all(not any(k.lower() in ("authorization", "cookie", "x-api-key") for k in a.send) for a in table))
    paths = {a.url.split("idiograph.app", 1)[1] for a in table if a.cls == "web-paths" and "//idiograph.app" in a.url}
    check("498: the red-team's 404 classes are all in the table (version control, config, source maps, archives, .DS_Store, worker sources)",
          {"/.env", "/.git/config", "/.git/HEAD", "/wrangler.jsonc", "/package.json", "/.DS_Store", "/worker.js", "/clips.js.map",
           "/backup.zip", "/.assetsignore", "/.vscode/settings.json"} <= paths, sorted(paths))
    urls = {(a.cls, a.url) for a in table}
    check("498: the admin, operator, feedback, CORS, security.txt and robots rows are there",
          ("web-auth", "https://idiograph.app/api/updates/admin/count") in urls and ("web-auth", "https://idiograph.app/api/updates/admin/recipients") in urls
          and ("web-auth", "https://idiograph.app/relay/v1/operator/usage") in urls
          and ("web-auth", "https://idiograph-feedback.example.workers.dev/v1/notes") in urls
          and sum(1 for a in table if a.cls == "web-cors") == 2 and ("web-headers", "https://idiograph.app/.well-known/security.txt") in urls
          and ("web-robots", "https://idiograph.app/robots.txt") in urls)
    check("498: the relay is asked once, in the one row", sum(1 for a in table if "/relay/" in a.url) == 1)
    check("498: the feedback host is read from where the app has it", oc.feedback_host(support.TOOL).startswith("https://idiograph-feedback."))
    check("498: classes_for takes a class or a group, and the weekly scan only when asked",
          oc.classes_for("web") == set(oc.GROUPS["web"]) and "secrets" not in oc.classes_for("") and "secrets" in oc.classes_for("", True))

    # ── the report ──
    run = run_of(oc, FakeFetcher(oc, {}))
    run.add("web-paths", "a", "ok")
    run.add("web-paths", "b", "FAIL", "status 200, expected 404; came back 200", "https://idiograph.app/x")
    run.add("dns", "c", "UNCHECKED", "no answer", "dns")
    out = io.StringIO()
    code = oc.report(run, out)
    lines = out.getvalue().splitlines()
    check("498: a failed run exits 1 and its last line is the verdict with the counts",
          code == 1 and lines[-1] == "OUTSIDE CHECK: FAILED checks=3 failed=1 unchecked=1 requests=0", lines)
    check("498: only what did not pass is printed, unless asked", sum(1 for l in lines if l.startswith(("FAIL", "UNCHECKED"))) == 2
          and not any(l.startswith("ok") for l in lines))
    out = io.StringIO()
    oc.report(run, out, verbose=True)
    check("498: verbose prints every check", any(l.startswith("ok") for l in out.getvalue().splitlines()))
    clean = run_of(oc, FakeFetcher(oc, {}))
    clean.add("dns", "c", "ok")
    out = io.StringIO()
    check("498: a clean run exits 0", oc.report(clean, out) == 0 and "CLEAN" in out.getvalue().splitlines()[-1])
    with contextlib.redirect_stdout(io.StringIO()) as listed:
        code = oc.main(["--list"])
    check("498: --list prints the table and exits 0 with no request", code == 0 and "web-paths" in listed.getvalue() and "expects GET -> 404" in listed.getvalue())

    # ── the weekly scan: a stub gitleaks for its flags and its failure line; the real one where it is installed ──
    work = Path(tempfile.mkdtemp(prefix="idiograph-tests-outside-"))
    try:
        origin = work / "origin"
        subprocess.run(["git", "init", "-q", str(origin)], check=True, capture_output=True)
        (origin / "a.txt").write_text("nothing here\n", encoding="utf-8")
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.invalid", "PATH": __import__("os").environ["PATH"]}
        subprocess.run(["git", "-C", str(origin), "add", "-A"], check=True, capture_output=True, env=env)
        subprocess.run(["git", "-C", str(origin), "commit", "-qm", "one"], check=True, capture_output=True, env=env)
        run = run_of(oc, FakeFetcher(oc, {}))
        oc.check_secrets(run, str(work / "no-gitleaks-here"), logs=False, source=str(origin))
        check("498: a runner with no gitleaks fails, since the scan was not done", run.out[0].status == "FAIL")
        if sys.platform == "win32":
            support.skip("498: the weekly scan on a stub gitleaks", "the stub is a /bin/sh script, and the outside check runs on ubuntu alone")
        else:
            stub = work / "gitleaks"
            argv_log = work / "argv.txt"
            stub.write_text('#!/bin/sh\necho "$@" >> "%s"\nreport=""\nwhile [ $# -gt 0 ]; do if [ "$1" = "--report-path" ]; then report="$2"; fi; shift; done\n'
                            'if [ -f "%s" ]; then echo \'[{"RuleID":"generic-api-key","File":"x.py","StartLine":3,"Fingerprint":"abc:x.py:generic-api-key:3","Secret":"REDACTED"}]\' > "$report"; exit 7; fi\nexit 0\n'
                            % (argv_log, work / "leak"), encoding="utf-8")
            stub.chmod(0o755)
            run = run_of(oc, FakeFetcher(oc, {}))
            oc.check_secrets(run, str(stub), logs=False, source=str(origin))
            flags = argv_log.read_text(encoding="utf-8")
            check("498: the weekly scan reads every ref of a mirror with the fixture list and the config, redacted",
                  run.out and run.out[0].status == "ok" and "--log-opts=--all" in flags and "--redact" in flags
                  and "outside_check.gitleaksignore" in flags and "outside_check.gitleaks.toml" in flags and "--exit-code 7" in flags, flags)
            (work / "leak").write_text("", encoding="utf-8")
            run = run_of(oc, FakeFetcher(oc, {}))
            oc.check_secrets(run, str(stub), logs=False, source=str(origin))
            check("498: a finding fails, printing its rule, file, line and fingerprint and never the secret",
                  run.out[0].status == "FAIL" and "generic-api-key" in run.out[0].detail and "abc:x.py:generic-api-key:3" in run.out[0].detail
                  and "REDACTED" not in run.out[0].detail, run.out[0].detail)
        # the clone fails before any scanner starts, so any program `which` finds will do, on Windows too (gatenits, idg-ngli nit 9)
        run = run_of(oc, FakeFetcher(oc, {}))
        oc.check_secrets(run, sys.executable, logs=False, source=str(work / "no-such-repo"))
        check("498: a clone that fails is UNCHECKED, not a leak", run.out[0].status == "UNCHECKED", run.out[0].line())
        real = shutil.which("gitleaks")
        if real:
            # a real gitleaks on a repository holding a made-up key: it fails and prints a fingerprint; with that
            # fingerprint in the fixture list it passes; and the logs' shape allowlist passes the suite's invented keys
            leaky = work / "leaky"
            subprocess.run(["git", "init", "-q", str(leaky)], check=True, capture_output=True)
            made_up = "".join(["wJalr", "XUtnF", "EMI/K", "7MDEN", "G/bPx", "RfiCY", "zZgyq", "UvRtN"])
            (leaky / "k.py").write_text(f'aws_secret_access_key = "{made_up}"\n', encoding="utf-8")
            subprocess.run(["git", "-C", str(leaky), "add", "-A"], check=True, capture_output=True, env=env)
            subprocess.run(["git", "-C", str(leaky), "commit", "-qm", "k"], check=True, capture_output=True, env=env)
            run = run_of(oc, FakeFetcher(oc, {}))
            oc.check_secrets(run, real, logs=False, source=str(leaky))
            check("498: the real gitleaks fails the made-up key, with a fingerprint and no secret",
                  run.out[0].status == "FAIL" and "fingerprint" in run.out[0].detail and made_up[:9] not in run.out[0].detail, run.out[0].detail)
            fingerprint = re.search(r"fingerprint (\S+)", run.out[0].detail)
            ignore = work / "ignore"
            ignore.write_text((fingerprint[1] if fingerprint else "") + "\n", encoding="utf-8")
            saved = oc.GITLEAKS_IGNORE
            oc.GITLEAKS_IGNORE = ignore
            try:
                run = run_of(oc, FakeFetcher(oc, {}))
                oc.check_secrets(run, real, logs=False, source=str(leaky))
                check("498: with its fingerprint in the fixture list the same repository passes", run.out[0].status == "ok", run.out[0].detail)
            finally:
                oc.GITLEAKS_IGNORE = saved
            logs = work / "logs"
            logs.mkdir()
            invented = ["oa-key-" + "INVENTED7", "pond-key-" + "SECRET791", "b85e8827" + "d35b0af5" + "8bd6adda" + "9a1c3e2f"]
            (logs / "run.txt").write_text(f"held = {{'api_key': '{invented[0]}'}}\nNCBI_API_KEY={invented[1]}\n"
                                          f"{{'zotero-write-token': '{invented[2]}'}}\n", encoding="utf-8")
            ran = subprocess.run([real, "dir", str(logs), "--no-banner", "--config", str(oc.GITLEAKS_CONFIG), "--exit-code", "7",
                                  "--log-level", "error"], capture_output=True, text=True, encoding="utf-8")
            check("498: the suite's invented keys in an Actions log pass the shape allowlist", ran.returncode == 0, ran.stdout + ran.stderr)
            (logs / "run.txt").write_text(f'aws_secret_access_key = "{made_up}"\n', encoding="utf-8")
            ran = subprocess.run([real, "dir", str(logs), "--no-banner", "--config", str(oc.GITLEAKS_CONFIG), "--exit-code", "7",
                                  "--log-level", "error"], capture_output=True, text=True, encoding="utf-8")
            check("498: a made-up key in an Actions log still fails with the allowlist on", ran.returncode == 7, ran.stdout + ran.stderr)
            # the same value in an Actions log, through the scan itself: a canned run whose log zip holds `text` (idg-499d)
            def log_scan(text):
                zipped_log = io.BytesIO()
                with zipfile.ZipFile(zipped_log, "w") as z:
                    z.writestr("1_job.txt", text)
                served = FakeFetcher(oc, {
                    ("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs?"): js(oc, 200, {"workflow_runs": [{"id": 12, "status": "completed"}]}),
                    ("GET", f"{oc.GITHUB}/repos/{oc.REPO}/actions/runs/12/logs"): resp(oc, 200, body=zipped_log.getvalue())})
                scanned = run_of(oc, served, token="t")
                oc.check_secrets(scanned, real, source=str(leaky_free))
                return [o for o in scanned.out if o.what == "the week's Actions logs"][0]

            leaky_free = origin
            printed = "wrong-key-" + "0123456789abcdef"
            outcome = log_scan(f'operator_post(url, route, key="{printed}")\n')
            check("498: the invented wrong operator key in an Actions log passes", outcome.status == "ok", outcome.detail)
            outcome = log_scan(f'key="{printed}ff"\n')
            check("498: a longer value that only starts like it still fails in a log", outcome.status == "FAIL", outcome.detail)
            outcome = log_scan(f'key="{printed}"\nkey = "{made_up}"\n')
            check("498: a real-looking key beside it still fails in a log, alone", outcome.status == "FAIL" and "1 finding" in outcome.detail,
                  outcome.detail)
            # Area 173 no longer prints generated keys. Let through only the verified public key from the old run.
            historical = (
                'dW50cnVzdGVkIGNvbW1lbnQ6'
                'IG1pbmlzaWduIHB1YmxpYyBr'
                'ZXk6IEUzMEJGRDcxNTYxQ0I4'
                'RTIKUldUaXVCeFdjZjBMNHd2'
                'eEcraTRIcFFqT2dsWHEvNmxN'
                'Z2IwcXlzdzR2a3dHTWx1YkNi'
                'VCs4aW0K'
            )
            check("498: the historical public fixture has the verified digest and public key header",
                  hashlib.sha256(historical.encode()).hexdigest() == "a150384180af7054d82b25d7aeace83a190eaea43f1b9f35d75df0c1fa420d51"
                  and base64.b64decode(historical, validate=True).startswith(b"untrusted comment: minisign public key: "))
            log_line = f"2026-12-23T12:34:56.1234567Z {historical}\n"
            outcome = log_scan(log_line)
            check("498: the historical area 173 public key in an Actions log passes", outcome.status == "ok", outcome.detail)
            public_id = base64.b64decode(historical).decode().splitlines()[0][-16:]
            for label, value in (("different", public_id[::-1]), ("longer", public_id + "AC")):
                outcome = log_scan(f"key: {value}\n")
                check(f"498: a {label} identifier still fails in a log",
                      outcome.status == "FAIL" and value not in outcome.detail, outcome.detail)
            outcome = log_scan(log_line + f'key = "{made_up}"\n')
            check("498: another API key next to the old public key still fails alone",
                  outcome.status == "FAIL" and "1 finding" in outcome.detail and made_up not in outcome.detail, outcome.detail)
            secret_comment = "untrusted comment: rsign encrypted secret key"
            secret_body = base64.b64encode(hashlib.sha512(b"synthetic private key").digest()).decode("ascii")
            secret_blob = base64.b64encode(f"{secret_comment}\n{secret_body}\n".encode()).decode("ascii")
            outcome = log_scan(log_line + f'key = "{secret_blob}"\n')
            check("498: an encoded private key next to the old public key still fails alone",
                  outcome.status == "FAIL" and "1 finding" in outcome.detail and secret_blob not in outcome.detail, outcome.detail)
            # the invented wrong operator key of area 459, in a test of the suite: passed by the config alone, with an
            # empty fixture list; the same value elsewhere, a longer one, and a real-looking key in a test still fail (idg-6r18)
            invented_key = "wrong-key-" + "0123456789abcdef"

            def scan_of(files):
                repo = work / f"scan{len(list(work.glob('scan*')))}"
                subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
                for name, text in files.items():
                    (repo / name).parent.mkdir(parents=True, exist_ok=True)
                    (repo / name).write_text(text, encoding="utf-8")
                subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True, env=env)
                subprocess.run(["git", "-C", str(repo), "commit", "-qm", "s"], check=True, capture_output=True, env=env)
                empty = work / "empty-ignore"
                empty.write_text("", encoding="utf-8")
                saved_ignore = oc.GITLEAKS_IGNORE
                oc.GITLEAKS_IGNORE = empty
                try:
                    scanned = run_of(oc, FakeFetcher(oc, {}))
                    oc.check_secrets(scanned, real, logs=False, source=str(repo))
                finally:
                    oc.GITLEAKS_IGNORE = saved_ignore
                return scanned.out[0]

            # The historical RFC nonce is exempt only at its verified commit/file/line fingerprint.
            sample = base64.b64encode(b"the sample nonce").decode("ascii")
            outcome = scan_of({"tests/areas/a900_new.py": f'Sec-WebSocket-Key: {sample}\n'})
            check("498: the RFC sample in a new location still fails with no historical fingerprint",
                  outcome.status == "FAIL" and sample not in outcome.detail, outcome.detail)

            line = f'x = operator_post(url, route, key="{invented_key}")\n'
            outcome = scan_of({"tests/areas/a900_new.py": line})
            check("498: the invented wrong operator key in a test of the suite passes with no fingerprint listed",
                  outcome.status == "ok", outcome.detail)
            outcome = scan_of({"tests/areas/a900_new.py": line, "other/app.py": line})
            check("498: the same value outside tests/areas fails", outcome.status == "FAIL" and "other/app.py" in outcome.detail, outcome.detail)
            outcome = scan_of({"tests/areas/a900_new.py": f'x = call(key="{invented_key}ff")\n'})
            check("498: a longer value that only starts like it fails, in a test file", outcome.status == "FAIL", outcome.detail)
            outcome = scan_of({"tests/areas/a900_new.py": f'key = "{made_up}"\n' + line})
            check("498: a real-looking key in a test file still fails, though the invented value beside it passes",
                  outcome.status == "FAIL" and "1 finding" in outcome.detail and ":1 " in outcome.detail, outcome.detail)
            outcome = scan_of({"tests/areas/sub/a900_new.py": line, "tests/other/b.py": line})
            check("498: the allowlist's path is the suite's areas folder only, not a deeper one or a sibling",
                  outcome.status == "FAIL" and "2 finding" in outcome.detail, outcome.detail)
        else:
            support.skip("498: the real gitleaks on a made-up key", "gitleaks is not installed here")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    # ── a deadline of its own, and an UNCHECKED that is heard of (idg-0tzh) ──
    ticks = [100.0]
    clocked = oc.Fetcher(pace=0, relay_pace=0, clock=lambda: ticks[0], sleep=lambda s_: None, deadline=60)
    check("498: a fetcher has time left until its deadline, and an infinite amount with none",
          clocked.remaining() == 60 and oc.Fetcher().remaining() == float("inf"))
    ticks[0] = 161.0
    late_answer = clocked.request("GET", "https://idiograph.app/.env", "web-paths")
    check("498: past its deadline a fetcher makes no request: it says the time is up, and counts none",
          late_answer.error == oc.TIME_UP and clocked.count == 0 and clocked.log == [], (late_answer.error, clocked.count))

    class Hangs(FakeFetcher):
        """A resolver and a host that never answer: each request costs 20 seconds of a clock that the deadline reads."""

        def __init__(self, deadline):
            super().__init__(oc, {})
            self.t, self.deadline = 0.0, deadline

        def remaining(self):
            return self.deadline - self.t

        def request(self, method, url, check_id, send=None, follow=False, token=""):
            if self.remaining() <= 0:
                return oc.Response(error=oc.TIME_UP, url=url)
            self.count += 1
            self.t += 20.0
            return oc.Response(error="TimeoutError: timed out", url=url)

    hung = Hangs(deadline=300)
    run = run_of(oc, hung)
    oc.check_dns(run)
    oc.check_mail(run)
    oc.run_asks(run, oc.asks("https://feedback.invalid"), {"web-paths", "dns"})
    oc.check_runs(run)
    check("498: a resolver that hangs ends the run at its deadline: 15 requests, the rest asked of nothing",
          hung.count == 15 and hung.t == 300.0, (hung.count, hung.t))
    web_hit = [o for o in run.out if o.cls == "web-paths"]
    check("498: the web checks the deadline cut off are UNCHECKED with the reason, none a failure",
          web_hit and all(o.status == "UNCHECKED" and oc.TIME_UP in o.detail for o in web_hit), [o.line() for o in web_hit[:2]])
    check("498: with a hung resolver and the time up, every DNS, mail and repository check is UNCHECKED, none FAIL",
          not any(o.status in ("FAIL", "BLOCKED") for o in run.out if o.cls in ("dns", "mail", "repo-runs")) and any(o.cls == "dns" for o in run.out),
          [o.line() for o in run.out if o.status in ("FAIL", "BLOCKED")][:3])
    check("498: a run cut off by its deadline exits 0 on a daily run, not a timed-out job", oc.report(run, io.StringIO()) == 0)
    out = io.StringIO()
    code = oc.report(run, out, unchecked_fails=True)
    check("498: the Monday run counts an UNCHECKED as a failure: exit 1 and the last line says so",
          code == 1 and "FAILED" in out.getvalue().splitlines()[-1] and "unchecked counts as failed" in out.getvalue().splitlines()[-1],
          out.getvalue().splitlines()[-1])
    clean = run_of(oc, FakeFetcher(oc, {}))
    clean.add("dns", "c", "ok")
    out = io.StringIO()
    check("498: the Monday run with nothing UNCHECKED is clean, exit 0", oc.report(clean, out, unchecked_fails=True) == 0
          and "CLEAN" in out.getvalue().splitlines()[-1], out.getvalue().splitlines()[-1])
    with contextlib.redirect_stdout(io.StringIO()):
        args_ok = oc.main(["--list", "--unchecked-fails", "--deadline", "30"])
    check("498: --unchecked-fails and --deadline are options of the script", args_ok == 0)
    check("498: the deadlines sit under their jobs' timeouts (daily 15 minutes, weekly 45)",
          oc.DEADLINE_DAILY + oc.TIMEOUT < 15 * 60 and oc.DEADLINE_WEEKLY + oc.TIMEOUT < 45 * 60)
    flow_text = (support.TOOL / ".github/workflows/outside-check.yml").read_text(encoding="utf-8")
    weekly_job = flow_text[flow_text.index("  weekly:"):]
    daily_job = flow_text[flow_text.index("  daily:"):flow_text.index("  weekly:")]
    check("498: the weekly job runs every check with an UNCHECKED counted, the daily job does not",
          "--weekly-scan --unchecked-fails" in weekly_job and "--unchecked-fails" not in daily_job)
    check("498: the workflow's job timeouts are the ones the deadlines were set under",
          "timeout-minutes: 15" in daily_job and "timeout-minutes: 45" in weekly_job)

    # ── the files of the outside check themselves ──
    flow = (support.TOOL / ".github/workflows/outside-check.yml").read_text(encoding="utf-8")
    code_lines = [l.split("#", 1)[0] for l in flow.splitlines()]
    check("498: the workflow runs daily and weekly on a schedule and by hand",
          sum(1 for l in code_lines if re.match(r"\s*- cron:", l)) == 2 and "workflow_dispatch:" in flow
          and re.search(r'cron: "\d+ \d+ \* \* \*"', flow) and re.search(r'cron: "\d+ \d+ \* \* 1"', flow))
    check("498: the workflow's jobs match its two schedules",
          all(re.search(rf"github.event.schedule == '{re.escape(c)}'", flow) for c in re.findall(r'cron: "([^"]+)"', flow)))
    daily_if = re.search(r"  daily:\n\s+if: (.*)", flow)[1]
    weekly_if = re.search(r"  weekly:\n\s+if: (.*)", flow)[1]
    check("498: a manual run of 'all' starts the weekly job alone (which makes the daily checks too): one pass, not two",
          "inputs.which == 'daily'" in daily_if and "inputs.which != 'daily'" in weekly_if, (daily_if, weekly_if))
    check("498: the workflow reads no secret and has read permissions only",
          "secrets." not in "\n".join(code_lines) and "contents: read" in flow and "actions: read" in flow
          and "write" not in "\n".join(l for l in code_lines if "permissions" in l or l.strip().startswith(("contents", "actions"))))
    check("498: the workflow passes the repository's own lint (pinned, no pull_request_target, read permissions)",
          oc.workflow_problems(flow, "outside-check.yml") == [])
    version = re.search(r'VERSION: "([\d.]+)"', flow)
    check("498: the gitleaks the workflow installs is the pinned version, its SHA-256 checked before it runs",
          version and version[1] == oc.GITLEAKS_VERSION and re.search(r'SHA256: "[0-9a-f]{64}"', flow)
          and flow.index("sha256sum -c") < flow.index("tar -xzf"))
    check("498: the workflow runs the script and its secret scan", "packaging/outside_check.py --verbose" in flow and "--weekly-scan" in flow)
    try:
        conf = tomllib.loads(oc.GITLEAKS_CONFIG.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        conf = {}
    check("498: the gitleaks config extends the default rules and allowlists three shapes",
          conf.get("extend", {}).get("useDefault") is True and len(conf.get("allowlists", [{}])[0].get("regexes", [])) == 3,
          conf)
    narrow = [a for a in conf.get("allowlists", []) if a.get("paths")]
    check("498: the one allowlist for an invented test value needs its path and its value together, and each is exact",
          len(narrow) == 1 and narrow[0].get("condition") == "AND" and narrow[0].get("regexTarget") == "secret"
          and len(narrow[0]["paths"]) == 1 and len(narrow[0]["regexes"]) == 1
          and narrow[0]["paths"][0].startswith("^tests/areas/") and narrow[0]["paths"][0].endswith("$")
          and narrow[0]["regexes"][0] == "^wrong-key-0123456789abcdef$", narrow)
    extra = tomllib.loads(oc.LOG_ALLOWLIST)["allowlists"]
    check("498: the logs' own allowlists have two exact values and no path (a path rule would skip a whole file)",
          len(extra) == 2 and extra[0]["regexTarget"] == "secret" and extra[0]["regexes"] == ["^wrong-key-0123456789abcdef$"]
          and extra[1]["regexTarget"] == "match"
          and extra[1]["regexes"] == ["^key: " + "E30BFD71561CB8E2$"] and all("paths" not in a for a in extra))
    fixtures = [l for l in oc.GITLEAKS_IGNORE.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    check("498: the fixture list is fingerprints of tests only, a commit, a file under tests/areas, a rule and a line",
          fixtures and all(re.fullmatch(r"[0-9a-f]{40}:tests/areas/a\d+_\w+\.py:[\w-]+:\d+", l) for l in fixtures), fixtures)
    check("498: the two wrong-key fixtures of 21 December (a459 lines 408 and 452 of 9fbe26fc) are listed",
          all(f"9fbe26fc78252897825be47b59b026501e382a31:tests/areas/a459_relay_approval.py:generic-api-key:{n}" in fixtures
              for n in (408, 452)), fixtures[-3:])
    check("498: the known RFC 6455 sample has its exact historical fixture fingerprint",
          "e148161c" + "a6ba4e965dad8047f05df4f93492b473:tests/areas/a459_relay_approval.py:generic-api-key:202" in fixtures)
    doc = (support.TOOL / "docs/internals.md").read_text(encoding="utf-8")
    check("498: docs/internals.md has the section, 'The outside check'", "### The outside check" in doc
          and "packaging/outside_check.py" in doc and "outside-check.yml" in doc)
