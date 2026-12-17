# SPDX-License-Identifier: AGPL-3.0-or-later
"""The relay route for Working together (working together, build 3, 8 November 2026): the transport
that passes a project's sealed envelopes through the relay in `relay/`, at idiograph.app or a
university's own.

It has the shape every transport has (transport.py, the keys build's):

    send(project_id, sealed) -> int                      the relay's number for the envelope
    fetch(project_id, after) -> [(n, device, sealed)]    every envelope after n, in order
    listen(project_id, on_new) -> stop                   on_new() whenever something may have come

and what only the relay needs: `make_project` (no code since relayopen, 18 November 2026: anyone with the app
starts one, and the relay keeps its limits), `set_devices` (the lead's list), `seen`, blobs and the invite
mailbox. A message that carries a blob names it (`send(..., blob=)`), and the relay frees the blob once every
computer has read that message. It seals nothing: what it is handed is sealed already, and it
signs each call with the device's Ed25519 key, as relay/src/worker.js checks. Only the standard
library, and PyCA `cryptography` for the signature, imported when a transport is made so that a
module importing this one never needs it.

The signature is over "<METHOD>\\n<path and query>\\n<X-Time>\\n<X-Nonce>\\n<SHA-256 of the body,
hex>", sent as X-Device (the device id, the first 16 bytes of SHA-256 of the raw public key, in hex),
X-Time (Unix seconds), X-Nonce (16 random bytes in hex, which the relay takes once) and X-Sig
(base64url).
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import secrets
import socket
import ssl
import struct
import sys
import threading
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

RELAY_URL = "https://idiograph.app/relay/v1"
# the relay's own limits (relay/src/worker.js, LIMITS), checked here first so a refusal says why. A project made
# before the relay was open keeps the old limit for one file (OLD_LIMITS there): its relay note in the list of
# people has no `open`
MAX_MESSAGE = 1536 * 1024
MAX_BLOB = 80 * 1024 * 1024
MAX_BLOB_OLD = 200 * 1024 * 1024
MAX_INVITE = 4096
TIMEOUT = 30
# how long a live socket stays quiet before it pings, and the longest wait between tries after a fault
PING_EVERY = 25
BACKOFF_MOST = 60
CLOSE_WAIT = 1
EMPTY = hashlib.sha256(b"").hexdigest()


# at most three calls a second from this app to the relay (the abuse plan's M6), shared by every project's transport
PACE = 1 / 3
_PACE_LOCK = threading.Lock()
_PACE_LAST = [0.0]


def pace(every: float) -> None:
    """Waits until `every` seconds have passed since this app's last call to the relay began."""
    if every <= 0:
        return
    with _PACE_LOCK:
        wait = _PACE_LAST[0] + every - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _PACE_LAST[0] = time.monotonic()


def not_json(status: int, data: bytes) -> str:
    """The word for an answer that is not the relay's JSON, which Cloudflare sends when it stops a call before the
    relay: "blocked" for its rate rule's 429, "closed" for a 403, error 1027 (the free plan's day used) or 1103 (a
    spending limit), else "not the relay"."""
    text = data[:4096].decode("utf-8", "replace").lower()
    if "1027" in text or "1103" in text or status == 403:
        return "closed"
    if status == 429:
        return "blocked"
    return "not the relay"


class RelayError(Exception):
    """A call the relay refused or could not take: `status` is its HTTP status (0 when it was never
    reached) and `error` its one word, such as "removed", "day", "day files", "day messages", "project full",
    "relay full", "too large", "projects today", "projects from here", "approval needed" (403, a new project on a
    relay that asks the operator to approve it first), "invites today", "slow down", "lists today" or
    "too many removed". `behind`, with "project full", the devices that have not read the oldest message the relay
    holds."""

    def __init__(self, status: int, error: str, behind: list | None = None):
        super().__init__(f"relay {status}: {error}")
        self.status = status
        self.error = error
        self.behind = [str(d) for d in behind or [] if isinstance(d, str)]


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def unb64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def device_id(public_key: bytes) -> str:
    """The device id of a raw 32-byte Ed25519 public key, as the spec and the relay make it."""
    return hashlib.sha256(public_key).digest()[:16].hex()


def _signing_key(key):
    """An Ed25519 private key from `key`: one already (anything with sign and public_key), or its raw
    32-byte seed."""
    if hasattr(key, "sign") and hasattr(key, "public_key"):
        return key
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(bytes(key))


def _raw_public(key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _request_id(value) -> str:
    """The relay's id for a request, 32 hex or a refusal: what an agent is handed back is always one."""
    text = str(value or "")
    if len(text) != 32 or any(c not in "0123456789abcdef" for c in text):
        raise RelayError(502, "request")
    return text


def _request_state(value) -> str:
    """Where a request stands, one of the three words the relay says, or a refusal."""
    if value not in ("waiting", "approved", "declined"):
        raise RelayError(502, "state")
    return str(value)


class RelayTransport:
    """One device's way to the relay at `url` (RELAY_URL unless a team runs its own), signing with
    `key`, an Ed25519 private key or its 32-byte seed. Thread-safe: each call opens its own
    connection."""

    def __init__(self, key, url: str = RELAY_URL, timeout: float = TIMEOUT):
        self._key = _signing_key(key)
        self.public_key = _raw_public(self._key)
        self.device = device_id(self.public_key)
        parts = urlsplit(url.rstrip("/"))
        if parts.scheme not in ("https", "http") or not parts.hostname:
            raise ValueError("the relay's address starts https://")
        self._scheme, self._host, self._prefix = parts.scheme, parts.hostname, parts.path
        self._port = parts.port or (443 if parts.scheme == "https" else 80)
        self.timeout = timeout

    # the signed call ------------------------------------------------------------------------------

    def _headers(self, method: str, target: str, body_hash: str) -> dict:
        stamp, nonce = str(int(time.time())), secrets.token_hex(16)
        text = f"{method}\n{target}\n{stamp}\n{nonce}\n{body_hash}".encode("utf-8")
        return {"X-Device": self.device, "X-Time": stamp, "X-Nonce": nonce, "X-Sig": b64url(self._key.sign(text))}

    def _connection(self, timeout: float | None = None):
        if self._scheme == "https":
            return http.client.HTTPSConnection(self._host, self._port, timeout=timeout or self.timeout,
                                               context=ssl.create_default_context())
        return http.client.HTTPConnection(self._host, self._port, timeout=timeout or self.timeout)

    def _call(self, method: str, route: str, body=b"", *, signed: bool = True, headers: dict | None = None,
              body_hash: str | None = None, length: int | None = None, raw: bool = False):
        """One call to `route` under the relay's address. `body` is bytes or an open binary file (with
        `body_hash` and `length` given). Answers the JSON, or the bytes when `raw`, and raises RelayError."""
        target = self._prefix + route
        sent = dict(headers or {})
        if signed:
            sent.update(self._headers(method, target, body_hash or hashlib.sha256(body).hexdigest()))
        if body is not None and method in ("POST", "PUT"):
            sent["Content-Length"] = str(length if length is not None else len(body))
            sent.setdefault("Content-Type", "application/octet-stream")
        pace(self.pace)
        conn = self._connection()
        try:
            conn.request(method, target, body=body if method in ("POST", "PUT") else None, headers=sent)
            answer = conn.getresponse()
            data = answer.read()
            status = answer.status
        except (OSError, http.client.HTTPException) as exc:
            raise RelayError(0, type(exc).__name__) from exc
        finally:
            conn.close()
        if status >= 400 or not raw:
            try:
                parsed = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                parsed = {"error": not_json(status, data)}
            if status >= 400:
                behind = parsed.get("behind") if isinstance(parsed, dict) else None
                raise RelayError(status, str(parsed.get("error", "refused")), behind if isinstance(behind, list) else None)
            return parsed
        return data

    def _json(self, method: str, route: str, data: dict):
        return self._call(method, route, json.dumps(data, separators=(",", ":")).encode("utf-8"),
                          headers={"Content-Type": "application/json"})

    # projects and devices --------------------------------------------------------------------------

    def make_project(self, operator_code: str = "", project: str = "") -> str:
        """A new project on the relay, this device its lead. No code is asked since relayopen: `operator_code` is
        for the old relay alone, which area 342 runs beside the new one. Answers the relay's random project id (32
        hex). With `project`, a project the operator deleted started again under that id, this device having led it
        then (relayrestart, 21 November 2026), refused `no record`, `not the lead` or `project there` otherwise."""
        ask = {"key": b64url(self.public_key)}
        if operator_code:
            ask["code"] = operator_code
        if project:
            ask["id"] = project
        return self._json("POST", "/projects", ask)["project"]

    def request_approval(self, name: str, institution: str, purpose: str, email: str) -> dict:
        """A request to start projects on a relay that asks for approval (relayprivate, 13 December 2026): the name,
        institution, what it is for and an email to reply to, signed by this device. Answers `{"request", "state"}`
        with the relay's id for it; the same device asking again gets the request it has. Refused `not needed` (409)
        by a relay that asks for none."""
        ask = {"key": b64url(self.public_key), "name": name, "institution": institution, "purpose": purpose,
               "email": email}
        got = self._json("POST", "/requests", ask)
        return {"request": _request_id(got.get("request")), "state": _request_state(got.get("state"))}

    def approval_state(self, request: str) -> str:
        """Where a request stands, `waiting`, `approved` or `declined`."""
        return _request_state(self._call("GET", f"/requests/{request}",
                                         headers={"X-Key": b64url(self.public_key)}).get("state"))

    def set_devices(self, project_id: str, public_keys: list[bytes], lead: str | None = None) -> dict:
        """The lead's list of every device let in, as raw public keys, this one among them. A device on
        the relay's list and not on this one is refused from now on. `lead` hands the role to another
        device on the list by its id. Answers {devices, removed, lead}."""
        ask = {"devices": [b64url(k) for k in public_keys]}
        if lead is not None:
            ask["lead"] = lead
        return self._json("PUT", f"/p/{project_id}/devices", ask)

    # the transport's shape -------------------------------------------------------------------------

    # a message names the blob it carries, so the relay frees the blob with the message (team_sync reads this)
    names_blobs = True
    # the largest sealed file this relay takes, which TeamRelay narrows to the project's own
    max_blob = MAX_BLOB_OLD
    # seconds between this app's calls to the relay at least, the app's own (team_factory sets PACE)
    pace = 0.0

    def send(self, project_id: str, sealed: bytes, blob: str | None = None) -> int:
        """One sealed envelope to the project's mailbox, naming `blob` when it carries one put before it. Answers
        the relay's number for it."""
        if len(sealed) > MAX_MESSAGE:
            raise RelayError(413, "too large")
        route = f"/p/{project_id}/messages" + (f"?blob={blob}" if blob else "")
        return int(self._call("POST", route, bytes(sealed))["n"])

    def fetch(self, project_id: str, after: int) -> list[tuple[int, str, bytes]]:
        """Every envelope after the relay's number `after`, oldest first, as (n, sender's device id,
        sealed), page by page until there are no more."""
        out: list[tuple[int, str, bytes]] = []
        while True:
            page = self._call("GET", f"/p/{project_id}/messages?after={int(after)}")
            for m in page.get("messages", []):
                out.append((int(m["n"]), str(m["device"]), unb64url(m["body"])))
            if not page.get("more") or not page.get("messages"):
                return out
            after = out[-1][0]

    def seen(self, project_id: str, n: int) -> int:
        """This device has read everything up to `n`. What every device has read is deleted from the
        relay. Answers how many messages that dropped."""
        return int(self._json("POST", f"/p/{project_id}/seen", {"n": int(n)}).get("dropped", 0))

    def listen(self, project_id: str, on_new: Callable[[], None]) -> Callable[[], None]:
        """Calls on_new() when the project's live socket says a message came, and once each time it
        (re)connects, since something may have come while it was away. Reconnects after a fault,
        waiting longer each time up to a minute. Answers a stop, which returns once the thread is
        done."""
        live = _Live(self, project_id, on_new)
        live.start()
        return live.stop

    # blobs ------------------------------------------------------------------------------------------

    def put_blob(self, project_id: str, blob: str, sealed, most: int | None = None) -> int:
        """A sealed blob, bytes or the path of a file holding them, under the name `blob` (16 to 64
        letters, digits, - and _), refused here first when over `most`, `max_blob` unless given. Answers its
        size."""
        most = self.max_blob if most is None else most
        if isinstance(sealed, (str, Path)):
            path = Path(sealed)
            size = path.stat().st_size
            if size > most:
                raise RelayError(413, "too large")
            digest = hashlib.sha256()
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    digest.update(chunk)
            with path.open("rb") as fh:
                return int(self._call("PUT", f"/p/{project_id}/blobs/{blob}", fh, body_hash=digest.hexdigest(), length=size,
                                      headers={"X-Content-SHA256": digest.hexdigest()})["bytes"])
        data = bytes(sealed)
        if len(data) > most:
            raise RelayError(413, "too large")
        digest = hashlib.sha256(data).hexdigest()
        return int(self._call("PUT", f"/p/{project_id}/blobs/{blob}", data, body_hash=digest,
                              headers={"X-Content-SHA256": digest})["bytes"])

    def get_blob(self, project_id: str, blob: str) -> bytes:
        return self._call("GET", f"/p/{project_id}/blobs/{blob}", raw=True)

    # the invite's mailbox, opened signed by a computer on the project, then unsigned -------------

    def invite_open(self, project_id: str, invite: str) -> None:
        """An invite's mailbox opened on the relay by this computer, on the project, so the joiner's answers can be
        taken there (at most 10 a project a day). Refused, no invite can be answered."""
        self._call("POST", f"/p/{project_id}/invites/{invite}", b"{}", headers={"Content-Type": "application/json"})

    def invite_post(self, invite: str, sealed: bytes) -> int:
        """A sealed join answer to the invite's mailbox (its id, 32 hex, from the invite's secret).
        Answers its place in the mailbox."""
        if len(sealed) > MAX_INVITE:
            raise RelayError(413, "too large")
        return int(self._call("POST", f"/invites/{invite}", bytes(sealed), signed=False)["k"])

    def invite_fetch(self, invite: str, after: int = 0) -> list[tuple[int, bytes]]:
        page = self._call("GET", f"/invites/{invite}?after={int(after)}", signed=False)
        return [(int(a["k"]), unb64url(a["body"])) for a in page.get("answers", [])]


class _Live(threading.Thread):
    """The live socket: a WebSocket client of the standard library's alone, enough for the relay's
    one-way "new N" and its ping and pong. Frames from here are masked, as RFC 6455 asks of a client."""

    def __init__(self, relay: RelayTransport, project_id: str, on_new: Callable[[], None]):
        super().__init__(daemon=True, name=f"relay-live-{project_id[:8]}")
        self.relay, self.project_id, self.on_new = relay, project_id, on_new
        self._halt = threading.Event()
        self._sock = None
        self._lock = threading.Lock()
        self._close_sent = False
        self._close_received: tuple[int, str] | None = None
        self._connected_at = 0.0
        self.connects = 0
        # true while the socket is up, so the looks need not ask the relay every few seconds (team_sync.looks)
        self.connected = False

    def stop(self) -> None:
        self._halt.set()
        with self._lock:
            sock = self._sock
            if sock is not None:
                try:
                    if self.connected:
                        self._send_close(sock, struct.pack(">H", 1001))
                    else:
                        sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        if threading.current_thread() is self:
            return
        self.join(timeout=CLOSE_WAIT)
        if self.is_alive() and sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.join(timeout=5)

    def _send_close(self, sock, payload: bytes) -> None:
        """Called with `_lock` held so the ping, pong and close writes stay separate."""
        if not self._close_sent:
            self._close_sent = True
            _send_frame(sock, 0x8, payload)

    def _tell(self) -> None:
        try:
            self.on_new()
        except Exception:
            pass  # a listener's fault is its own, the socket keeps listening

    def run(self) -> None:
        wait = 1
        while not self._halt.is_set():
            before = self.connects
            try:
                self._session()
            except RelayError as exc:
                if exc.status in (401, 403, 404, 410):
                    wait = BACKOFF_MOST  # refused, not broken: try again rarely
            except (OSError, ValueError):
                pass
            finally:
                if self.connects > before:
                    # a socket that was up and then closed, by the relay (it keeps three a device and closes the
                    # oldest) or on the way, is waited on a minute, never tried again at once (review2's N3): the
                    # looks ask every 15 seconds meanwhile
                    wait = BACKOFF_MOST
                    if os.environ.get("IDIOGRAPH_RELAY_LIVE_LOG"):
                        code, reason = self._close_received or (1006, "no close frame")
                        age = time.monotonic() - self._connected_at
                        print(f"Relay live closed: code={code}, reason={reason}, seconds={age:.0f}",
                              file=sys.stderr, flush=True)
                self.connected = False
                with self._lock:
                    if self._sock is not None:
                        try:
                            self._sock.close()
                        except OSError:
                            pass
                    self._sock = None
            if self._halt.wait(wait):
                return
            wait = min(wait * 2, BACKOFF_MOST)

    def _open(self):
        r = self.relay
        raw = socket.create_connection((r._host, r._port), timeout=r.timeout)
        if r._scheme == "https":
            raw = ssl.create_default_context().wrap_socket(raw, server_hostname=r._host)
        return raw

    def _session(self) -> None:
        r = self.relay
        target = f"{r._prefix}/p/{self.project_id}/live"
        sock = self._open()
        with self._lock:
            self._sock = sock
            self._close_sent = False
            self._close_received = None
        if self._halt.is_set():
            return
        nonce = base64.b64encode(os.urandom(16)).decode("ascii")
        head = {"Host": r._host if r._port in (80, 443) else f"{r._host}:{r._port}", "Upgrade": "websocket",
                "Connection": "Upgrade", "Sec-WebSocket-Key": nonce, "Sec-WebSocket-Version": "13"}
        head.update(r._headers("GET", target, EMPTY))
        sock.sendall((f"GET {target} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in head.items()) + "\r\n").encode("ascii"))
        reply = b""
        while b"\r\n\r\n" not in reply:
            chunk = sock.recv(4096)
            if not chunk:
                raise OSError("closed")
            reply += chunk
            if len(reply) > 65536:
                raise ValueError("header")
        header, rest = reply.split(b"\r\n\r\n", 1)
        status = int(header.split(b" ", 2)[1])
        if status != 101:
            raise RelayError(status, "live")
        accept = base64.b64encode(hashlib.sha1((nonce + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        if accept.encode() not in header:
            raise ValueError("handshake")
        frames = _Frames(sock, rest)
        sock.settimeout(PING_EVERY)
        with self._lock:
            if self._halt.is_set():
                return
            self.connects += 1
            self.connected = True
            self._connected_at = time.monotonic()
        self._tell()
        while True:
            try:
                op, payload = frames.next()
            except socket.timeout:
                with self._lock:
                    if self._halt.is_set():
                        return
                    _send_frame(sock, 0x1, b"ping")
                continue
            if op == 0x8:
                code = int.from_bytes(payload[:2], "big") if len(payload) >= 2 else 1005
                try:
                    reason = payload[2:].decode("utf-8")
                except UnicodeError:
                    payload = b"\x00"
                    reason = ""
                if len(payload) == 1 or len(payload) > 125:
                    code, reason = 1002, "invalid close frame"
                    payload = struct.pack(">H", code)
                if reason not in ("", "deleted", "removed", "replaced", "listen only", "bye", "invalid close frame"):
                    reason = "peer-supplied reason"
                self._close_received = (code, reason or "no reason")
                with self._lock:
                    self._send_close(sock, payload)
                return
            if op == 0x9:
                with self._lock:
                    if not self._close_sent:
                        _send_frame(sock, 0xA, payload)
            elif op == 0x1 and not self._halt.is_set() and payload.startswith(b"new "):
                self._tell()


class _Frames:
    """The frames read from a socket, the bytes already read after the handshake first."""

    def __init__(self, sock, start: bytes):
        self.sock, self.buf = sock, bytearray(start)

    def _need(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise OSError("closed")
            self.buf += chunk
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def next(self) -> tuple[int, bytes]:
        b0, b1 = self._need(2)
        size = b1 & 0x7F
        if size == 126:
            size = struct.unpack(">H", self._need(2))[0]
        elif size == 127:
            size = struct.unpack(">Q", self._need(8))[0]
        if size > 1 << 20:
            raise ValueError("frame")
        mask = self._need(4) if b1 & 0x80 else None
        payload = self._need(size)
        if mask:
            payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
        return b0 & 0x0F, payload


def _send_frame(sock, op: int, payload: bytes) -> None:
    mask = secrets.token_bytes(4)
    size = len(payload)
    head = bytes([0x80 | op])
    if size < 126:
        head += bytes([0x80 | size])
    elif size < 1 << 16:
        head += bytes([0x80 | 126]) + struct.pack(">H", size)
    else:
        head += bytes([0x80 | 127]) + struct.pack(">Q", size)
    sock.sendall(head + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(payload)))


# the route as Working together's team module asks for it (transport.py's `register`, glue of 8 November 2026) ----

INVITE_PREFIX = "invite/"


class TeamRelay:
    """The relay as team.py's transport: the project's mailbox through the signed calls, and an invite's
    (`invite/<id>`, as transport.py names it) through the relay's unsigned invite mailbox, where no answer
    names its sender.

    The team layer names a project by its team id, team.json's `team`, which the relay never sees. The relay
    names it by the id it answered when the lead made it there (relaywire, 9 November 2026), kept in the lead's signed list of people as `relay.project`, so every member has it. Here the one
    becomes the other: a call under the team id goes to the relay's project, refused before it leaves while
    the project has none, and any other id goes as it is."""

    def __init__(self, relay: RelayTransport, team: str = "", project: str = "", open_: bool = True):
        self.relay = relay
        self.device = relay.device
        self.team = team
        self.project = project
        # a project the lead made since relayopen takes files up to MAX_BLOB, the pilot made before up to the old limit
        self.max_blob = MAX_BLOB if open_ else MAX_BLOB_OLD

    def __getattr__(self, name):
        return getattr(self.relay, name)

    @staticmethod
    def _invite(project_id: str) -> str | None:
        return project_id[len(INVITE_PREFIX):] if project_id.startswith(INVITE_PREFIX) else None

    def where(self, project_id: str) -> str:
        """The relay's id for a project the team layer names."""
        if self.team and project_id == self.team:
            if not self.project:
                raise RelayError(404, "not started")
            return self.project
        return project_id

    names_blobs = True

    def send(self, project_id: str, sealed: bytes, blob: str | None = None) -> int:
        invite = self._invite(project_id)
        if invite is not None:
            return self.relay.invite_post(invite, sealed)
        return self.relay.send(self.where(project_id), sealed, blob)

    def fetch(self, project_id: str, after: int) -> list[tuple[int, str, bytes]]:
        invite = self._invite(project_id)
        if invite is not None:
            return [(k, "", body) for k, body in self.relay.invite_fetch(invite, after)]
        return self.relay.fetch(self.where(project_id), after)

    def listen(self, project_id: str, on_new: Callable[[], None]) -> Callable[[], None]:
        if self._invite(project_id) is not None:
            return lambda: None
        return self.relay.listen(self.where(project_id), on_new)

    def seen(self, project_id: str, n: int) -> int:
        return self.relay.seen(self.where(project_id), n)

    def set_devices(self, project_id: str, public_keys: list[bytes], lead: str | None = None) -> dict:
        return self.relay.set_devices(self.where(project_id), public_keys, lead)

    def put_blob(self, project_id: str, blob: str, sealed) -> int:
        return self.relay.put_blob(self.where(project_id), blob, sealed, self.max_blob)

    def open_invite(self, project_id: str, invite: str) -> None:
        self.relay.invite_open(self.where(project_id), invite)

    def get_blob(self, project_id: str, blob: str) -> bytes:
        return self.relay.get_blob(self.where(project_id), blob)


def relay_url(team: dict) -> str:
    """The relay a team uses: the address team.json names (`relay_url`, a team running its own), else the one the
    lead's list of people names, else idiograph.app's."""
    team = team or {}
    held = ((team.get("roster") or {}).get("relay") or {}) if isinstance(team.get("roster"), dict) else {}
    return str(team.get("relay_url") or (held.get("url") if isinstance(held, dict) else "") or RELAY_URL)


def team_factory(device: dict, team: dict) -> TeamRelay:
    """`factory(device, team)` for transport.register: the relay at the team's own address or idiograph.app
    (`relay_url`), signed with this install's device key (team.py's `device`, raw seed in standard base64), the team's
    id mapped to the relay's project id the list of people names."""
    team = team or {}
    seed = base64.b64decode(str(device.get("sign") or ""))
    held = ((team.get("roster") or {}).get("relay") or {}) if isinstance(team.get("roster"), dict) else {}
    project = str(held.get("project") or "") if isinstance(held, dict) else ""
    # a note the lead's Idiograph made since relayopen says `open`; the pilot's, made before, does not
    open_ = not project or bool(held.get("open")) if isinstance(held, dict) else True
    relay = RelayTransport(seed, relay_url(team))
    relay.pace = PACE
    return TeamRelay(relay, str(team.get("team") or ""), project, open_)
