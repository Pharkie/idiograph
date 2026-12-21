"""Working together's keys (wtkeys, 8 November 2026, the first build of the design of that day, Adam's choices about
19:10 by dialog: all the spec's defaults, PyCA `cryptography` in the server).

Working together is off in every project until it is turned on in Project settings, and while it is off nothing here
is read or written: no key is made, no file is written, and the section shows its one tick alone.

**The device.** Turning it on makes this install's two key pairs once, Ed25519 to sign and X25519 to receive, and
keeps them in `team-device.json` beside the app's settings (`server.CONFIG_PATH`'s folder, the app's data folder in
an installed app, `~/Library/Application Support/Idiograph` on a Mac), mode 600, never in a project and never in a
sent copy. The device's id is the first 16 bytes of SHA-256 of its signing key, in hex. The command line and the MCP
server read the same file, so an agent signs as its user's device. The same file keeps each team's project keys, by
epoch, and the invites this device made, with their secrets.

**The team.** `team.json` at the project's root (left out of a sent copy, `project_pack.LEFT_OUT`) holds whether it
is on, the route (the relay or a shared folder), the folder, whether recordings go, this install's member id and the
roster. The roster lists the members, their devices' public keys, their roles, each participant's owner and the GETs
board's, and the project key of its epoch sealed to every device on it. It is numbered, one higher each time, and
signed by a device of the lead's: a roster signed by any other device, or numbered no higher than the one held, is
refused.

**Sealing.** A message to the team is an envelope `{v, project, epoch, device, seq, sealed}`, `sealed` the inner
message `{id, kind, member, device, sent, body, sig}` padded to 4, 16, 64, 256 KB or 1 MB and sealed under the
epoch's key with the envelope's other fields as associated data. The library has no XChaCha20, so each seal takes a
fresh 24-byte nonce, derives its own key from the epoch's with HKDF-SHA256 over that nonce, and seals with
ChaCha20-Poly1305 (the spec's fallback, section 3). A key sealed to one device is an ephemeral X25519 exchange,
HKDF-SHA256 and ChaCha20-Poly1305. `open_envelope` refuses a tampered envelope, a device not on the roster, a bad
signature, and a roster from anyone but the lead.

**Invite and join.** An invite is a one-time 16-byte secret, shown as twelve words from `team_words.txt` (2,048
plain words, 11 bits each, the last four bits a check) and as a link whose part after `#` is the same words. Its
mailbox id and key come from the secret by HKDF. The lead's install posts its device's keys there, the joiner posts
his name and keys, and both compute the same six digits from SHA-256 of the secret and both devices' keys. They
match adds him to the roster with the project key sealed to his device and posts it back, and They differ throws the
answer away. An invite works once, for seven days, and a second join is refused.

Every message goes through a transport of `transport.py`'s shape. The ops here write the project's files only
through the route in `idiograph_routes.api_team`, under the project's lock, with its History.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import re
import threading
import unicodedata
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boot
import i18n
import locks
import server as srv
import transport as transport_mod

FILE = "team.json"
DEVICE_FILE = "team-device.json"
# where a dropped message is noted, at the project's root, left out of a sent copy
LOG_DIR = ".idiograph-team"
SCHEMA = 1
INVITE_DAYS = 7
LINK_BASE = "https://idiograph.app/join"
ROUTES = ("relay", "folder")
PADS = (4096, 16384, 65536, 262144, 1048576)
WORDS_FILE = "team_words.txt"
NAME_MOST = 60
# an invite's offer, its canonical bytes before sealing, always this long (teambuild2, 19 November 2026), so its
# size says nothing of how many participants the project has: sealed it is 40 bytes more, under the relay's
# 4,096-byte invite post (relay/src/worker.js, LIMITS.invite)
OFFER_BYTES = 3840
# the digests an offer lists, always this many when it lists any, the participants' own and random ones among them,
# so the list says nothing of how many participants there are (teamfix, R4); past this many it is left out
LIST_N = 200
# the kinds of message a member may send, the roster the lead's alone (spec, section 4)
KINDS = ("roster", "version", "gets_version", "review_asked", "comment", "thread_state", "suggestion", "board",
         "review", "answer", "hand_over", "take_over", "seen", "devices", "recording", "stopped")
# and the study's settings, the lead's whole study, a member's change to it and a member's ask (teamsettings)
KINDS += ("study", "study_change", "study_ask")
# where this build's own reading of the team's messages has got to, in the device file's team (wtdevices)
TAKEN = "members_after"
# a stand-in for the device file's place, for the suite's two installs in one process
DEVICE_PATH: Path | None = None


class TeamError(ValueError):
    """A refusal, in the reader's language, with a code a check can test in place of its words."""

    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


def paused() -> bool:
    """Whether Working together is paused (`transport.PAUSED`, idg-luxb), the one switch."""
    return bool(transport_mod.PAUSED)


def paused_error() -> TeamError:
    """The pause's refusal, in the one line every surface says: `team.paused`, with the code `paused`."""
    return TeamError(i18n.t("team.paused"), "paused")


# ------------------------------------------------------------------ the library

def lib():
    """PyCA `cryptography`'s parts this module uses, imported only when Working together is used, so a setup from
    before it was pinned starts as it always did and says what it needs when Working together is turned on."""
    try:
        from cryptography.exceptions import InvalidSignature, InvalidTag
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    except ImportError:
        raise TeamError(i18n.t("team.refused.needs_library"), "needs_library") from None
    return {"InvalidSignature": InvalidSignature, "InvalidTag": InvalidTag, "hashes": hashes,
            "serialization": serialization, "ed25519": ed25519, "x25519": x25519, "aead": ChaCha20Poly1305,
            "HKDF": HKDF}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(text) -> bytes:
    try:
        return base64.b64decode(str(text or ""), validate=True)
    except (ValueError, TypeError):
        raise TeamError(i18n.t("team.refused.tampered"), "tampered") from None


def canon(obj) -> bytes:
    """The one byte form a signature and associated data are taken over."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hkdf(ikm: bytes, salt: bytes, info: bytes, n: int = 32) -> bytes:
    c = lib()
    return c["HKDF"](algorithm=c["hashes"].SHA256(), length=n, salt=salt, info=info).derive(ikm)


def raw_public(key) -> bytes:
    s = lib()["serialization"]
    return key.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)


def raw_private(key) -> bytes:
    s = lib()["serialization"]
    return key.private_bytes(s.Encoding.Raw, s.PrivateFormat.Raw, s.NoEncryption())


# ------------------------------------------------------------------ sealing

def aead_seal(key: bytes, plain: bytes, aad: bytes = b"") -> bytes:
    """`plain` sealed under `key`: a fresh 24-byte nonce, a key of its own from HKDF over it, ChaCha20-Poly1305."""
    nonce = secrets.token_bytes(24)
    sub = hkdf(key, nonce, b"idiograph v1 seal")
    return nonce + lib()["aead"](sub).encrypt(bytes(12), plain, aad)


def aead_open(key: bytes, sealed: bytes, aad: bytes = b"") -> bytes:
    c = lib()
    if len(sealed) < 24 + 16:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered")
    sub = hkdf(key, sealed[:24], b"idiograph v1 seal")
    try:
        return c["aead"](sub).decrypt(bytes(12), sealed[24:], aad)
    except c["InvalidTag"]:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered") from None


def seal_to(box_public: str, plain: bytes) -> bytes:
    """`plain` sealed to one device's X25519 key: an ephemeral key's exchange, HKDF, ChaCha20-Poly1305."""
    c = lib()
    them = unb64(box_public)
    eph = c["x25519"].X25519PrivateKey.generate()
    eph_pub = raw_public(eph)
    shared = eph.exchange(c["x25519"].X25519PublicKey.from_public_bytes(them))
    key = hkdf(shared, eph_pub + them, b"idiograph v1 sealed to a device")
    return eph_pub + c["aead"](key).encrypt(bytes(12), plain, b"")


def open_sealed(dev: dict, sealed: bytes) -> bytes:
    c = lib()
    if len(sealed) < 32 + 16:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered")
    mine = c["x25519"].X25519PrivateKey.from_private_bytes(unb64(dev["box"]))
    shared = mine.exchange(c["x25519"].X25519PublicKey.from_public_bytes(sealed[:32]))
    key = hkdf(shared, sealed[:32] + raw_public(mine), b"idiograph v1 sealed to a device")
    try:
        return c["aead"](key).decrypt(bytes(12), sealed[32:], b"")
    except c["InvalidTag"]:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered") from None


def sign(dev: dict, data: bytes) -> str:
    c = lib()
    return b64(c["ed25519"].Ed25519PrivateKey.from_private_bytes(unb64(dev["sign"])).sign(data))


def verify(sign_public: str, data: bytes, sig: str) -> bool:
    c = lib()
    try:
        c["ed25519"].Ed25519PublicKey.from_public_bytes(unb64(sign_public)).verify(unb64(sig), data)
        return True
    except (c["InvalidSignature"], TeamError, ValueError):
        return False


def signed(dev: dict, obj: dict) -> dict:
    """`obj` with its `sig`, this device's signature over the rest."""
    body = {k: v for k, v in obj.items() if k != "sig"}
    return dict(body, sig=sign(dev, canon(body)))


def signed_by(sign_public: str, obj: dict) -> bool:
    return isinstance(obj, dict) and verify(sign_public, canon({k: v for k, v in obj.items() if k != "sig"}),
                                            str(obj.get("sig") or ""))


def pad(data: bytes) -> bytes:
    """The bytes with their length first, padded to the next of 4, 16, 64, 256 KB or 1 MB, so a size says little."""
    whole = len(data) + 4
    size = next((p for p in PADS if p >= whole), None)
    if size is None:
        raise TeamError(i18n.t("team.refused.too_large"), "too_large")
    return len(data).to_bytes(4, "big") + data + bytes(size - whole)


def unpad(data: bytes) -> bytes:
    if len(data) < 4:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered")
    n = int.from_bytes(data[:4], "big")
    if n > len(data) - 4:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered")
    return data[4:4 + n]


# ------------------------------------------------------------------ the device

def device_path() -> Path:
    return Path(DEVICE_PATH) if DEVICE_PATH else Path(srv.CONFIG_PATH).parent / DEVICE_FILE


def load_device_file() -> dict | None:
    """The device file, None when there is none. One there that will not read is refused as busy
    (`locks.read_json`), never taken as none, which would make new keys or drop the team's (teamflake)."""
    data = locks.read_json(device_path())
    return data if isinstance(data, dict) and isinstance(data.get("device"), dict) else None


# the device file's reads and writes as one, across this server's threads (the looks and a request each number
# their messages) and, by a lock file beside it, across the command line and the MCP server (teamflake)
_DEVICE_RUN = threading.RLock()
_DEVICE_DEPTH = [0]


@contextlib.contextmanager
def device_held():
    with _DEVICE_RUN:
        _DEVICE_DEPTH[0] += 1
        try:
            if _DEVICE_DEPTH[0] > 1:
                yield
            else:
                with locks.held(device_path().with_name(device_path().name + ".lock")):
                    yield
        finally:
            _DEVICE_DEPTH[0] -= 1


def save_device_file(data: dict) -> None:
    """The device file written whole through a new name renamed into place, readable by its owner alone."""
    target = device_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = locks.new_tmp(target)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, target)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass


def device_id(sign_public: bytes) -> str:
    return hashlib.sha256(sign_public).digest()[:16].hex()


def device(make: bool = False) -> dict | None:
    """This install's device: `{"id", "sign", "box", "sign_pub", "box_pub", "made"}`, made once with `make` and kept,
    or None when it has none."""
    data = load_device_file()
    if data is not None:
        return data["device"]
    if not make:
        return None
    dev = new_device()
    save_device_file({"schema": SCHEMA, "device": dev, "teams": {}})
    return dev


def new_device() -> dict:
    """A device's two key pairs, made in memory and not kept: `device(make=True)` keeps one at once, and turning on
    through the relay keeps it only once the relay has made the project (relaywire, relayopen)."""
    c = lib()
    sk = c["ed25519"].Ed25519PrivateKey.generate()
    bk = c["x25519"].X25519PrivateKey.generate()
    pub = raw_public(sk)
    return {"id": device_id(pub), "sign": b64(raw_private(sk)), "box": b64(raw_private(bk)),
            "sign_pub": b64(pub), "box_pub": b64(raw_public(bk)), "made": now_iso(), "computer": computer_name()}


def computer_name() -> str:
    """This computer's own name as the system has it, "Ada's MacBook Air" for Ada-s-MacBook-Air.local, so a member
    with two can tell them apart in People. It travels sealed, inside the list of people, never to the relay."""
    import socket
    try:
        name = socket.gethostname().split(".")[0]
    except OSError:
        name = ""
    return one_line(name.replace("-s-", "'s ").replace("-", " ").replace("_", " "))[:NAME_MOST]


def public(dev: dict) -> dict:
    out = {"id": dev["id"], "sign": dev["sign_pub"], "box": dev["box_pub"]}
    name = dev.get("computer") or computer_name()
    return dict(out, name=name) if name else out


def held_team(team: str) -> dict:
    data = load_device_file() or {}
    return dict((data.get("teams") or {}).get(team) or {})


def keep_team(team: str, held: dict) -> None:
    with device_held():
        data = load_device_file()
        if data is None:
            raise TeamError(i18n.t("team.refused.no_device"), "no_device")
        data.setdefault("teams", {})[team] = held
        save_device_file(data)


def keep_key(team: str, epoch: int, key: bytes) -> None:
    with device_held():
        held = held_team(team)
        held.setdefault("keys", {})[str(int(epoch))] = b64(key)
        keep_team(team, held)


def project_key(team: str, epoch: int | None = None) -> bytes | None:
    keys = held_team(team).get("keys") or {}
    if epoch is None:
        epoch = max((int(k) for k in keys), default=0)
    got = keys.get(str(int(epoch)))
    return unb64(got) if got else None


def project_keys(team: str) -> dict:
    return {int(k): unb64(v) for k, v in (held_team(team).get("keys") or {}).items()}


# ------------------------------------------------------------------ the roster

def roster_members(roster: dict) -> list[dict]:
    return [m for m in (roster or {}).get("members") or [] if isinstance(m, dict)]


def member_of(roster: dict, member: str) -> dict | None:
    return next((m for m in roster_members(roster) if m.get("id") == member), None)


def device_on(roster: dict, dev_id: str) -> tuple[dict, dict] | tuple[None, None]:
    for m in roster_members(roster):
        for d in m.get("devices") or []:
            if d.get("id") == dev_id:
                return m, d
    return None, None


def lead_devices(roster: dict) -> dict:
    lead = member_of(roster, str((roster or {}).get("lead") or "")) or {}
    return {d["id"]: d for d in lead.get("devices") or [] if isinstance(d, dict) and d.get("id")}


def sign_roster(dev: dict, roster: dict) -> dict:
    """The roster signed by this device, which must be the lead's."""
    body = dict(roster, signed_by=dev["id"])
    body.pop("sig", None)
    return signed(dev, body)


def check_roster(roster: dict, lead_keys: dict | None = None, held_n: int = 0) -> dict:
    """The roster when it is signed by a device of its lead, numbered higher than `held_n`, and, given the lead's
    devices as this install knew them (`lead_keys`, {id: device}), signed by one of those. Refused otherwise."""
    if not isinstance(roster, dict) or not isinstance(roster.get("n"), int):
        raise TeamError(i18n.t("team.refused.tampered"), "tampered")
    signer = str(roster.get("signed_by") or "")
    leads = lead_keys if lead_keys is not None else lead_devices(roster)
    d = leads.get(signer)
    if d is None or not signed_by(d["sign"], roster):
        raise TeamError(i18n.t("team.refused.roster_not_lead"), "roster_not_lead")
    if lead_keys is None and signer not in lead_devices(roster):
        raise TeamError(i18n.t("team.refused.roster_not_lead"), "roster_not_lead")
    if roster["n"] <= held_n:
        raise TeamError(i18n.t("team.refused.roster_old"), "roster_old")
    return roster


def seal_keys(key: bytes, roster: dict) -> dict:
    """The epoch's key sealed to every device on the roster."""
    return {d["id"]: b64(seal_to(d["box"], key)) for m in roster_members(roster) for d in m.get("devices") or []}


def open_key(dev: dict, roster: dict) -> bytes | None:
    got = (roster.get("keys") or {}).get(dev["id"])
    return open_sealed(dev, unb64(got)) if got else None


# ------------------------------------------------------------------ envelopes

def seal_envelope(team: str, epoch: int, key: bytes, dev: dict, member: str, seq: int, kind: str, body) -> bytes:
    """One message to the team as the bytes a transport carries."""
    inner = signed(dev, {"id": uuid.uuid4().hex, "kind": kind, "member": member, "device": dev["id"],
                         "sent": now_iso(), "body": body})
    head = {"v": 1, "project": team, "epoch": int(epoch), "device": dev["id"], "seq": int(seq)}
    sealed = aead_seal(key, pad(canon(inner)), canon(head))
    return canon(dict(head, sealed=b64(sealed)))


def open_envelope(raw: bytes, roster: dict, keys: dict) -> dict:
    """The inner message of one envelope, when its seal holds under its epoch's key, its device is on the roster, its
    signature is that device's, and its member may send its kind (a roster the lead's alone). Refused otherwise."""
    try:
        env = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
    except (ValueError, UnicodeDecodeError):
        raise TeamError(i18n.t("team.refused.tampered"), "tampered") from None
    if not isinstance(env, dict) or env.get("v") != 1:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered")
    head = {k: env.get(k) for k in ("v", "project", "epoch", "device", "seq")}
    key = keys.get(int(env.get("epoch") or 0)) if isinstance(env.get("epoch"), int) else None
    if key is None:
        raise TeamError(i18n.t("team.refused.no_key"), "no_key")
    inner = json.loads(unpad(aead_open(key, unb64(env.get("sealed")), canon(head))).decode("utf-8"))
    member, d = device_on(roster, str(env.get("device") or ""))
    if d is None or inner.get("device") != env.get("device") or inner.get("member") != member.get("id"):
        raise TeamError(i18n.t("team.refused.not_on_roster"), "not_on_roster")
    if not signed_by(d["sign"], inner):
        raise TeamError(i18n.t("team.refused.bad_signature"), "bad_signature")
    if inner.get("kind") not in KINDS or (inner.get("kind") == "roster" and member.get("id") != roster.get("lead")):
        raise TeamError(i18n.t("team.refused.kind_not_allowed"), "kind_not_allowed")
    return inner


def note_dropped(root: Path, why: str, device_from: str = "") -> None:
    """A message dropped, noted in `.idiograph-team/log.jsonl` at the project's root."""
    folder = Path(root) / LOG_DIR
    try:
        folder.mkdir(exist_ok=True)
        with open(folder / "log.jsonl", "a", encoding="utf-8", newline="\n") as out:
            out.write(json.dumps({"at": now_iso(), "dropped": why, "device": device_from}) + "\n")
    except OSError:
        pass


# ------------------------------------------------------------------ the words and the check code

def word_list() -> list[str]:
    words = boot.resource(WORDS_FILE).read_text(encoding="utf-8").split()
    if len(words) != 2048:
        raise TeamError(i18n.t("team.refused.tampered"), "tampered")
    return words


def secret_words(secret: bytes) -> list[str]:
    """Sixteen bytes as twelve words: 128 bits, then the first four bits of their SHA-256 as a check."""
    words = word_list()
    bits = int.from_bytes(secret, "big") << 4 | hashlib.sha256(secret).digest()[0] >> 4
    return [words[(bits >> (11 * (11 - i))) & 0x7FF] for i in range(12)]


def words_secret(text: str) -> bytes:
    """The secret from the twelve words, or from a link whose part after # holds them. Refused when a word is not on
    the list, there are not twelve, or the check fails."""
    text = str(text or "").strip()
    if "#" in text:
        text = text.split("#", 1)[1]
    given = [w for w in text.replace("-", " ").replace(",", " ").lower().split() if w]
    index = {w: i for i, w in enumerate(word_list())}
    if len(given) != 12 or any(w not in index for w in given):
        raise TeamError(i18n.t("team.refused.bad_words"), "bad_words")
    bits = 0
    for w in given:
        bits = bits << 11 | index[w]
    secret = (bits >> 4).to_bytes(16, "big")
    if bits & 0xF != hashlib.sha256(secret).digest()[0] >> 4:
        raise TeamError(i18n.t("team.refused.bad_words"), "bad_words")
    return secret


def invite_link(words: list[str], relay: str = "", via: str = "") -> str:
    """The invite's link, its words after #, and before them, for a team running its own relay, that relay's address,
    so the one joining reaches the invite there (relaywire), and `via`, the route the invite went by, relay or
    folder, so the joiner's app asks for a shared folder only for a folder invite (teamjoin, 20 November 2026)."""
    from urllib.parse import quote
    query = ([f"relay={quote(relay, safe='')}"] if relay else []) + ([f"via={via}"] if via in ROUTES else [])
    return f"{LINK_BASE}{'?' + '&'.join(query) if query else ''}#{'-'.join(words)}"


def link_via(text: str) -> str:
    """The route a link says its invite went by, relay or folder, "" for twelve typed words or a link made before
    links said it (teamjoin)."""
    from urllib.parse import parse_qs, urlsplit
    head = str(text or "").strip().split("#", 1)[0]
    if "?" not in head:
        return ""
    got = (parse_qs(urlsplit(head).query).get("via") or [""])[0].strip()
    return got if got in ROUTES else ""


def link_relay(text: str) -> str:
    """The relay's address a link carries before its #, "" when it carries none."""
    from urllib.parse import parse_qs, urlsplit
    head = str(text or "").strip().split("#", 1)[0]
    if "?" not in head:
        return ""
    got = (parse_qs(urlsplit(head).query).get("relay") or [""])[0].strip()
    return got if got.startswith(("https://", "http://")) else ""


def invite_id(secret: bytes) -> str:
    return hkdf(secret, b"", b"idiograph v1 invite id", 16).hex()


def invite_key(secret: bytes) -> bytes:
    return hkdf(secret, b"", b"idiograph v1 invite key")


def mailbox(inv: str) -> str:
    """An invite's mailbox as a transport names it (see transport.py)."""
    return f"{transport_mod.INVITE_PREFIX}{inv}"


def check_code(secret: bytes, a: dict, b: dict) -> str:
    """The six digits both screens show, from SHA-256 of the secret and both devices' public keys, the same on
    either side whichever is first."""
    pair = sorted([canon({"sign": a["sign"], "box": a["box"]}), canon({"sign": b["sign"], "box": b["box"]})])
    digest = hashlib.sha256(b"idiograph v1 check code" + secret + pair[0] + pair[1]).digest()
    n = int.from_bytes(digest[:8], "big") % 1_000_000
    return f"{n:06d}"[:3] + " " + f"{n:06d}"[3:]


# ------------------------------------------------------------------ team.json

def team_path(root: Path) -> Path:
    return Path(root) / FILE


def read_team(root: Path) -> dict | None:
    """team.json, None when there is none. One there that will not read is refused as busy (`locks.read_json`),
    never taken as Working together off (teamflake)."""
    data = locks.read_json(team_path(root))
    if not isinstance(data, dict):
        return None
    # Send through is the lead's choice alone: a member's install goes by the route in the lead's signed list
    roster = data.get("roster") if isinstance(data.get("roster"), dict) else {}
    if roster.get("route") in ROUTES and str(data.get("member") or "") != str(roster.get("lead") or ""):
        data["route"] = roster["route"]
    return data


def write_team(root: Path, data: dict) -> None:
    target = team_path(root)
    tmp = locks.new_tmp(target)
    tmp.write_text(json.dumps(dict(data, schema=SCHEMA), indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                   newline="\n")
    os.replace(tmp, target)


def is_on(root: Path) -> bool:
    data = read_team(root)
    return bool(data and data.get("on") is True)


def one_line(text) -> str:
    return " ".join(str(text or "").split())


def name_given(text) -> str:
    name = one_line(text)[:NAME_MOST]
    if not name:
        raise TeamError(i18n.t("team.refused.no_name"), "no_name")
    return name


def transport_for(data: dict, dev: dict):
    return transport_mod.for_team(data.get("route") or "relay", dev, data)


def owner_here(data: dict, folder: str) -> str:
    """Who works on a participant: the one the lead named, else the member who added it (team.json's `added`, kept
    on each computer until the lead's names them), else the lead. One added by someone no longer on the list goes
    back to the lead (landwt, 9 November 2026)."""
    roster = (data or {}).get("roster") or {}
    named = (roster.get("owners") or {}).get(folder)
    if named:
        return str(named)
    added = str(((data or {}).get("added") or {}).get(folder) or "")
    if added and member_of(roster, added) is not None:
        return added
    return str(roster.get("lead") or "")


# ------------------------------------------------------------------ what the page and the agents read

def first_invite_of(data: dict, held: dict) -> bool:
    """The lead's first invite of a team, when the page asks how its updates travel (inviteroute). Only a team that has
    never been anything but one member on one computer: no invite ever made or tried (team.json's `invited`, and the
    device's own record, which a Finder copy of the folder does not carry), no later epoch (a member or computer
    removed), no change asked of the lead, no one stopped, and no project on the relay yet. A team whose route is
    already in use, from before this was asked, is never asked."""
    roster = (data or {}).get("roster") or {}
    if not roster or str(data.get("member") or "") != str(roster.get("lead") or ""):
        return False
    return (by_itself(roster) and not data.get("invited") and not (held or {}).get("invited")
            and not (held or {}).get("invites") and int(roster.get("epoch") or 1) <= 1
            and not data.get("asked") and not data.get("stopped") and not relay_note(data).get("project"))


def mark_invited(root: Path, data: dict) -> dict:
    """The first invite attempted: recorded in team.json and on this device before anything is sent or made on the
    relay, so a refusal at the relay never brings the question back to choose the folder over a relay project made
    for it (inviteroute, review M6). Answers team.json's data with the mark."""
    if data.get("invited"):
        return data
    data = dict(data, invited=True)
    write_team(root, data)
    team = str(data.get("team") or "")
    with device_held():
        held = held_team(team)
        held["invited"] = True
        keep_team(team, held)
    return data


def folder_there(folder: str) -> None:
    """A shared folder that is not there is refused before anything is written. Asked by the first invite's card
    (`folder_must_exist`); Project settings keeps taking a folder that has not synced here yet."""
    if folder and not Path(folder).expanduser().is_dir():
        raise TeamError(i18n.t("team.page.folder_missing"), "folder_missing")


def view(root: Path, participants: list[dict] | None = None) -> dict:
    """Working together as Project settings and `team show` read it. Off, `{"on": false}` and nothing more, with
    nothing read but team.json and nothing written."""
    data = read_team(root)
    if not data or data.get("on") is not True:
        return {"on": False}
    dev = device() or {}
    roster = data.get("roster") or {}
    me = str(data.get("member") or "")
    lead = str(roster.get("lead") or "")
    # the roster names the person but not this computer: a second Mac on the same synced folder, a computer whose
    # device file was lost or a Finder copy of the folder. The team is still the project's, so it is shown as it
    # stands, with `unlisted` for the page to offer Join alone (teamfix2, finding 1)
    unlisted = unlisted_here(data)
    people = []
    for m in roster_members(roster):
        devices = [d for d in m.get("devices") or [] if isinstance(d, dict)]
        people.append({"id": m.get("id"), "name": m.get("name") or "", "lead": m.get("id") == lead,
                       "you": m.get("id") == me, "computers": len(devices),
                       "this_computer": any(d.get("id") == dev.get("id") for d in devices),
                       "heard": m.get("heard") or "",
                       "stopped": bool(((data.get("stopped") or {}) if isinstance(data.get("stopped"), dict) else {}).get(m.get("id"))),
                       "devices": [{"id": d.get("id") or "", "name": one_line(d.get("name"))[:NAME_MOST],
                                    "added": d.get("added") or "", "this": d.get("id") == dev.get("id")}
                                   for d in devices]})
    rows = [{"folder": p["folder"], "label": p["label"], "owner": owner_here(data, p["folder"])}
            for p in participants or []]
    pending = []
    held_all = held_team(str(data.get("team") or ""))
    kept_invites = held_all.get("invites") or {}
    for inv, held in kept_invites.items():
        if not held.get("used") and not expired(held):
            pending.append({"invite": inv, "own": bool(held.get("own")), "expires": held.get("expires") or ""})
    state, unopened = folder_state(data)
    return {"on": True, "route": data.get("route") or "relay", "folder": data.get("folder") or "",
            "folder_state": state, "unopened": unopened,
            "recordings": data.get("recordings") is True, "member": me, "lead": lead, "you_lead": me == lead,
            "epoch": roster.get("epoch") or 1, "n": roster.get("n") or 0, "people": people, "participants": rows,
            "gets_owner": roster.get("gets_owner") or lead, "alone": len(people) <= 1, "invites": pending,
            "device": dev.get("id") or "", "unlisted": unlisted,
            # the lead's first invite ever: the page asks how the project's updates travel before it makes the link
            "first_invite": first_invite_of(data, held_all),
            "removed": bool(me) and member_of(roster, me) is None,
            "asked": [a for a in data.get("asked") or [] if isinstance(a, dict)],
            "on_relay": bool(relay_note(data).get("project"))}


def unlisted_here(data: dict) -> bool:
    """The roster names the person this project's team.json says it is, but not this computer."""
    roster = (data or {}).get("roster") or {}
    return (bool(roster) and member_of(roster, str((data or {}).get("member") or "")) is not None
            and device_on(roster, str((device() or {}).get("id") or ""))[0] is None)


def folder_state(data: dict) -> tuple[str, int]:
    """The shared folder as the page says it (wtfolder): "" with nothing to say, `none` when none is chosen, `missing`
    when the one chosen is not there, `unopened` when files in it would not open at the last look (a placeholder
    still syncing), with how many. Reads no file in it: only whether the folder is there."""
    if (data.get("route") or "relay") != "folder":
        return "", 0
    folder = str(data.get("folder") or "").strip()
    if not folder:
        return "none", 0
    path = Path(folder).expanduser()
    if not path.is_dir():
        return "missing", 0
    import folder_transport
    n = int(folder_transport.UNOPENED.get(str(path)) or 0)
    return ("unopened", n) if n else ("", 0)


def expired(held: dict) -> bool:
    try:
        return datetime.fromisoformat(str(held.get("expires"))) < datetime.now(timezone.utc)
    except ValueError:
        return True


def held_on(root: Path) -> dict:
    """team.json of a project where Working together is on, or a refusal."""
    data = read_team(root)
    if not data or data.get("on") is not True:
        raise TeamError(i18n.t("team.refused.off"), "off")
    return data


def must_lead(data: dict, dev: dict) -> None:
    if str(data.get("member") or "") != str((data.get("roster") or {}).get("lead") or "") \
            or dev["id"] not in lead_devices(data.get("roster") or {}):
        raise TeamError(i18n.t("team.refused.lead_only"), "lead_only")


def next_seq(team: str) -> int:
    with device_held():
        held = held_team(team)
        held["seq"] = int(held.get("seq") or 0) + 1
        keep_team(team, held)
    return held["seq"]


# ------------------------------------------------------------------ the project on the relay (relaywire, 9 November 2026)
#
# The relay answers its own random id for a project it makes. Since relayopen (18 November 2026, Adam's ruling: anyone
# with the app starts a project at idiograph.app, invites still decide who joins) it asks no code: the lead's
# Idiograph makes the project when Working together is turned on through the relay, when the lead changes Send through
# to the relay, or, for a team turned on before then with no project there, at its first invite. The relay's id goes
# into the list of people as `relay`, `{"project"}` and, for a relay the team runs itself, its `url`, so every member
# has it from the lead's signature, and the relay route maps the team's id to it (relay_transport.TeamRelay). A
# refusal there (no more new projects today, the relay full, no connection) writes nothing.

RELAY = "relay"


def relay_note(data: dict) -> dict:
    held = ((data or {}).get("roster") or {}).get(RELAY)
    return held if isinstance(held, dict) else {}


def own_relay(data: dict) -> str:
    """The address of a relay the team runs itself, "" for idiograph.app's."""
    return one_line((data or {}).get("relay_url") or relay_note(data).get("url") or "")


def loopback() -> bool:
    """The suite's or a smoke run's loopback in place of every route, which needs no project made anywhere."""
    return transport_mod.OVERRIDE is not None or bool(os.environ.get(transport_mod.ENV, "").strip())


def needs_project(data: dict) -> bool:
    """Sent through the relay with no project there yet, so the lead's Idiograph makes one when it is needed."""
    return ((data or {}).get("route") or "relay") == "relay" and not relay_note(data).get("project") and not loopback()


def by_itself(roster: dict) -> bool:
    """One member on one computer: nothing to send anyone, so nothing is made on the relay yet (relayfix, A8)."""
    members = roster_members(roster or {})
    return len(members) <= 1 and sum(len([d for d in m.get("devices") or [] if isinstance(d, dict)])
                                     for m in members) <= 1


def relay_refusal(exc, made: bool = False) -> TeamError:
    """The relay's refusal to make a project, open an invite or read its mailbox, in plain words: no more new
    projects today (from anyone, or from this address), no more new invites today, too many calls from this address
    in the minute (the relay's `slow down`, or Cloudflare's own rate rule), the relay full, no connection, or anything
    else it refused. With `made`, the refusal of a first invite that came after its project was made on the relay,
    whose line says so where the others say nothing changed (review2)."""
    status, said = getattr(exc, "status", None), str(getattr(exc, "error", "") or "")
    slow = status == 429 and said in ("slow down", "blocked")
    if made:
        if status == 429 and said == "invites today":
            return TeamError(i18n.t("team.refused.made_no_invites"), "relay_no_invites")
        if slow:
            return TeamError(i18n.t("team.refused.made_slow_down"), "relay_slow_down")
        if not status:
            return TeamError(i18n.t("team.refused.made_unreached"), "relay_unreached")
        return TeamError(i18n.t("team.refused.made_refused"), "relay_refused")
    if status == 404 and said == "no project":
        # the project is gone from the relay (only the operator's delete does it): say so, as the page's hold does
        return TeamError(i18n.t("team.refused.relay_gone"), "relay_gone")
    if status == 429 and said in ("projects today", "projects from here"):
        return TeamError(i18n.t("team.refused.relay_no_projects"), "relay_no_projects")
    if status == 429 and said == "starter limit":
        return TeamError(i18n.t("team.refused.relay_starter_limit"), "relay_starter_limit")
    if status == 403 and said == "approval needed":
        # the relay at idiograph.app starts a project only for a computer its operator has approved (relayprivate)
        return TeamError(i18n.t("team.refused.relay_needs_approval"), APPROVAL_CODE)
    if status == 429 and said in ("requests from here", "requests waiting"):
        return TeamError(i18n.t("team.refused.relay_no_requests"), "relay_no_requests")
    if status == 409 and said == "not needed":
        return TeamError(i18n.t("team.refused.relay_no_approval"), "relay_no_approval")
    if status == 429 and said == "invites today":
        return TeamError(i18n.t("team.refused.relay_no_invites"), "relay_no_invites")
    if slow:
        return TeamError(i18n.t("team.refused.relay_slow_down"), "relay_slow_down")
    if status == 503 and said == "relay full":
        return TeamError(i18n.t("team.refused.relay_full"), "relay_full")
    if not status:
        return TeamError(i18n.t("team.refused.relay_unreached"), "relay_unreached")
    return TeamError(i18n.t("team.refused.relay_refused"), "relay_refused")


# ------------------------------------------------------------------ approval to start projects (relayprivate)
#
# The relay at idiograph.app is private since 12 December 2026 (Adam's ruling): a computer starts a new project there
# only once its operator has approved a request. The relay says so with 403 `approval needed`, and the app then asks
# for the four things the operator needs (name, institution, what it is for, an email to reply to), keeps the relay's
# id for the request in the device file (`approval`), asks its state quietly and carries on when it is approved. A relay
# of a team's own asks for none, and joining a project stays by invite. The request is this computer's, not a project's.

APPROVAL = "approval"
APPROVAL_CODE = "relay_needs_approval"
APPROVAL_MOST = {"name": 120, "institution": 160, "purpose": 1000, "email": 200}
EMAIL = re.compile(r'^[^@\s<>"]+@[^@\s<>"]+\.[^@\s<>"]+$')


def units(text: str) -> int:
    """A text's length in UTF-16 code units, as the page's fields and the relay count it, so an astral character is two
    on every side."""
    return len(text.encode("utf-16-le")) // 2


def approval_fields(body: dict) -> dict:
    """The four things of a request, on one line each, refused in plain words when one is missing, too long, or the
    email is not one. Nothing is sent before."""
    def field(value: str) -> str:
        text = "".join(" " if c in "\r\n\t" else c for c in value
                       if c in "\r\n\t" or unicodedata.category(c) not in {"Cc", "Cf", "Co", "Cs"})
        return one_line(unicodedata.normalize("NFC", text))

    raw = {key: str((body or {}).get(key) or "") for key in APPROVAL_MOST}
    out = {key: field(value) for key, value in raw.items()}
    for key, most in APPROVAL_MOST.items():
        if units(out[key]) > most:
            names = {"name": i18n.t("team.approval.field_name"), "institution": i18n.t("team.approval.field_institution"),
                     "purpose": i18n.t("team.approval.field_purpose"), "email": i18n.t("team.approval.field_email")}
            raise TeamError(i18n.t("team.refused.approval_too_long", field=names[key], most=most), "approval_too_long")
    if not out["name"]:
        raise TeamError(i18n.t("team.refused.approval_no_name"), "approval_no_name")
    if not out["purpose"]:
        raise TeamError(i18n.t("team.refused.approval_no_purpose"), "approval_no_purpose")
    if not EMAIL.fullmatch(out["email"]) or out["email"] != unicodedata.normalize("NFC", raw["email"].strip()):
        raise TeamError(i18n.t("team.refused.approval_bad_email"), "approval_bad_email")
    return out


def approval_held(url: str = "") -> dict:
    """The relay's id for this computer's request to the relay at `url` ("" for idiograph.app's), kept per relay."""
    held = ((load_device_file() or {}).get(APPROVAL) or {})
    got = held.get(url) if isinstance(held, dict) else None
    return dict(got) if isinstance(got, dict) else {}


def approval_keep(url: str, entry: dict | None) -> None:
    """The request kept for a relay, or let go with None."""
    with device_held():
        data = load_device_file() or {}
        held = data.get(APPROVAL) if isinstance(data.get(APPROVAL), dict) else {}
        if entry is None:
            held.pop(url, None)
        else:
            held[url] = entry
        data[APPROVAL] = held
        save_device_file(data)


def approval_way(url: str):
    """This computer's way to the relay at `url` (idiograph.app's when empty) and its device, made when it has none."""
    dev = device(make=True)
    data = {"route": "relay", **({"relay_url": url} if url else {})}
    return transport_for(data, dev), dev


def ask_approval(body: dict) -> dict:
    """The request sent to the relay (the project's own when the body names one, see the route): `{"approval":
    {"state", "request"}}`. A computer that has asked before gets the request it has, whatever its state. A relay that
    asks for none answers state `allowed`. A dry run checks the fields and sends nothing. Refused in plain words, with
    nothing kept, as `relay_refusal` says."""
    fields = approval_fields(body)
    url = one_line((body or {}).get("relay_url"))
    if (body or {}).get("dry_run") is True:
        return {"changes": [i18n.t("team.history.approval_asked")], "dry_run": True}
    way, _dev = approval_way(url)
    asker = getattr(way, "request_approval", None)
    if asker is None:
        raise TeamError(i18n.t("team.refused.no_route"), "no_route")
    try:
        got = asker(fields["name"], fields["institution"], fields["purpose"], fields["email"])
    except TeamError:
        raise
    except Exception as exc:  # noqa: BLE001 - the relay's refusal, or no connection
        if getattr(exc, "status", None) == 409 and getattr(exc, "error", "") == "not needed":
            return {"approval": {"state": "allowed"}, "changes": [], "dry_run": False}
        raise relay_refusal(exc) from None
    held = approval_held(url)
    at = held.get("at") if held.get("request") == got["request"] else None
    at = at or now_iso()
    approval_keep(url, {"request": got["request"], "at": at})
    approval = {"state": got["state"], "request": got["request"]}
    if got["state"] == "waiting":
        approval["at"] = at
    return {"approval": approval, "changes": [], "dry_run": False}


def approval_look(body: dict | None = None) -> dict:
    """Where this computer's request to the relay stands: `none` when it has made none or the relay has let it go (the
    held id is then dropped), else the relay's word, `waiting`, `approved` or `declined`, or `allowed` when the relay
    asks for no approval. Writes nothing but that."""
    url = one_line((body or {}).get("relay_url"))
    held = approval_held(url)
    if not held.get("request"):
        return {"approval": {"state": "none"}}
    way, _dev = approval_way(url)
    looker = getattr(way, "approval_state", None)
    if looker is None:
        raise TeamError(i18n.t("team.refused.no_route"), "no_route")
    try:
        state = looker(str(held["request"]))
    except TeamError:
        raise
    except Exception as exc:  # noqa: BLE001 - the relay's refusal, or no connection
        status, said = getattr(exc, "status", None), str(getattr(exc, "error", "") or "")
        if status == 404 and said == "no request":
            approval_keep(url, None)
            return {"approval": {"state": "none"}}
        if status == 409 and said == "not needed":
            return {"approval": {"state": "allowed"}}
        raise relay_refusal(exc) from None
    approval = {"state": state, "request": str(held["request"])}
    if state == "waiting" and held.get("at"):
        approval["at"] = held["at"]
    return {"approval": approval}


def made_on_relay(data: dict, dev: dict) -> dict:
    """The project made on the relay, this computer its lead there. Answers the list of people's `relay` note.
    Refused in plain words, with nothing written, as `relay_refusal` says."""
    maker = getattr(transport_for(data, dev), "make_project", None)
    if maker is None:
        raise TeamError(i18n.t("team.refused.no_route"), "no_route")
    try:
        project = str(maker())
    except TeamError:
        raise
    except Exception as exc:  # noqa: BLE001 - the relay's refusal, or no connection
        raise relay_refusal(exc) from None
    url = own_relay(data)
    # `open`: made under the open relay's limits, so this copy checks a file against them (relay_transport.MAX_BLOB)
    return dict({"project": project, "open": True}, **({"url": url} if url else {}))


def put_on_relay(root: Path, data: dict, dry_run: bool = False) -> dict:
    """A team with no project on the relay yet put there by its lead: the project made, its id in the list of people,
    signed one higher, sent, and the relay told which computers may send."""
    dev = device() or {}
    must_lead(data, dev)
    changes = [i18n.t("team.history.relay_made")]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    roster = deep(data.get("roster"))
    roster[RELAY] = made_on_relay(data, dev)
    signed_out(root, data, dev, roster)
    return {"changes": changes, "dry_run": False}


def restart_refusal(exc, made: bool = False) -> TeamError:
    """The relay's refusal to start a project again (`restart`), in plain words, each its own line and none swallowed:
    a project deleted before the relay kept its record, another computer than the one that led it, no more new
    projects today, too many calls, no connection, or anything else. With `made`, the refusal of the list of
    computers after the project was started again, whose line says the project is back."""
    status, said = getattr(exc, "status", None), str(getattr(exc, "error", "") or "")
    if made:
        if status == 403 and said == "not the lead":
            return TeamError(i18n.t("team.refused.restart_led_elsewhere"), "restart_led_elsewhere")
        if not status:
            return TeamError(i18n.t("team.refused.restart_half_unreached"), "restart_half")
        return TeamError(i18n.t("team.refused.restart_half_refused"), "restart_half")
    if status == 404 and said == "no record":
        return TeamError(i18n.t("team.refused.restart_no_record"), "restart_no_record")
    if status == 403 and said == "not the lead":
        return TeamError(i18n.t("team.refused.restart_not_lead_computer"), "restart_not_lead_computer")
    if status == 429 and said in ("projects today", "projects from here"):
        return TeamError(i18n.t("team.refused.restart_no_projects"), "relay_no_projects")
    return relay_refusal(exc)


RESTART_OPEN = "restart_open"


def restart_unfinished(data: dict) -> bool:
    """Start it again begun and not finished for the project the list of people names: the relay made the project
    again, and the list of computers or the stamped list of people has not gone yet. The mark is kept in this
    device's file (`restart_open`, the relay's project id) until the stamped list is written, so the page's Start it
    again stands after the hold for the project gone has lapsed (the review's M1)."""
    project = str(relay_note(data).get("project") or "")
    return bool(project) and held_team(str((data or {}).get("team") or "")).get(RESTART_OPEN) == project


def mark_restart(team: str, project: str) -> None:
    """The not-finished mark set to the relay's project id, or taken away with ""."""
    with device_held():
        held = held_team(team)
        if project:
            held[RESTART_OPEN] = project
        else:
            held.pop(RESTART_OPEN, None)
        keep_team(team, held)


def relay_lost(root: Path, data: dict) -> bool:
    """Whether the relay answered `no project` for the project the list of people names, as this computer's looks
    keep it in sync.json's hold (lapsed or not), or a Start it again of it is not finished."""
    import team_sync  # noqa: PLC0415 - team_sync imports this module
    project = str(relay_note(data).get("project") or "")
    hold = team_sync.load_state(root, strict=False).get("hold") or {}
    return bool(project) and ((hold.get("word") == "gone" and hold.get("project") == project)
                              or restart_unfinished(data))


def restart(root: Path, dry_run: bool = False) -> dict:
    """A project the relay no longer holds (the operator's delete) started again there by its lead, with the same
    people (relayrestart, 21 November 2026, Adam's yes that day). Refused unless the relay has answered `no project`
    for it, or a Start it again of it is not finished, so a healthy project is never stamped (the review's L1). The
    relay makes it again under the same id only for the key that led it when it was deleted, and carries its
    numbering on, so every member's count of what it has read still holds; an id answered that is not the one asked
    for is a relay that does not start projects again, and nothing more is done (M4). Then the mark that it is not
    finished, then the relay told every computer on the list, never swallowed: a project live already ("project
    there") is let through only when the relay then takes the lead's list. Then the list of people signed one higher,
    its relay note marked made open and stamped `restarted`, sent under the present epoch and, above epoch 1, under
    the one before too, so a computer that missed the last key opens it (M2), and only then kept and the mark taken
    away. Each computer's next look that sees the new stamp lets its hold for the project gone go and sends its
    member's own latest versions and the GETs board when his again (team_sync.restarted_now). A recording nobody
    fetched before the delete goes again only once it changes, and boards sent for review, threads, a change of the
    study and a "stopped" are not sent again. A project the relay kept no record of (deleted before relayrestart)
    loses its relay note instead, so the lead's next invite makes a new project there, and the answer's `said` says
    to invite each person again (M3). Lead only, through the relay only, the app's alone, and a dry run says what
    would happen and calls nothing."""
    data = held_on(root)
    dev = device() or {}
    must_lead(data, dev)
    project = str(relay_note(data).get("project") or "")
    if (data.get("route") or "relay") != "relay" or not project:
        raise TeamError(i18n.t("team.refused.restart_not_on_relay"), "restart_not_on_relay")
    if not relay_lost(root, data):
        raise TeamError(i18n.t("team.refused.restart_not_gone"), "restart_not_gone")
    changes = [i18n.t("team.history.restarted")]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    team = str(data.get("team") or "")
    way = transport_for(data, dev)
    maker, setter = getattr(way, "make_project", None), getattr(way, "set_devices", None)
    if maker is None or setter is None:
        raise TeamError(i18n.t("team.refused.no_route"), "no_route")
    roster = data.get("roster") or {}
    try:
        answered = str(maker(project=project) or "")
    except TeamError:
        raise
    except Exception as exc:  # noqa: BLE001 - the relay's refusal, or no connection
        status, said = getattr(exc, "status", None), str(getattr(exc, "error", "") or "")
        if status == 404 and said == "no record":
            # deleted before the relay kept a record: the lost project's note let go, its address kept, so the
            # lead's next invite makes a new project on the relay
            after = deep(roster)
            url = str(relay_note(data).get("url") or "")
            after.pop(RELAY, None)
            if url:
                after[RELAY] = {"url": url}
            after["n"] = int(after.get("n") or 0) + 1
            write_team(root, dict(data, roster=sign_roster(dev, after)))
            mark_restart(team, "")
            return {"changes": [i18n.t("team.history.restart_no_record")], "dry_run": False,
                    "said": i18n.t("team.refused.restart_no_record")}
        if not (status == 409 and said == "project there"):
            raise restart_refusal(exc) from None
    else:
        if answered != project:
            # a relay that does not start a project again made a new one of its own: nothing more is done
            raise TeamError(i18n.t("team.refused.restart_relay_old"), "restart_relay_old")
    mark_restart(team, project)
    keys = [unb64(d["sign"]) for m in roster_members(roster) for d in m.get("devices") or [] if d.get("sign")]
    try:
        setter(team, keys)
    except Exception as exc:  # noqa: BLE001 - the relay's refusal, or no connection, said and never swallowed
        raise restart_refusal(exc, made=True) from None
    note_list_refused(root, "")
    after = deep(roster)
    after[RELAY] = dict(relay_note(data), open=True, restarted=now_iso())
    after["n"] = int(after.get("n") or 0) + 1
    out = dict(data, roster=sign_roster(dev, after))
    epoch = int(after.get("epoch") or 1)
    # sent before it is kept, so a list that did not go leaves team.json as it was and the mark standing: pressed
    # again, the relay answers "project there", takes the list and the list goes
    try:
        send_roster(out, dev)
        if epoch > 1:
            send_roster(out, dev, under=epoch - 1)
    except TeamError:
        raise
    except Exception:  # noqa: BLE001 - the relay's refusal, or no connection: the others are let in, the list not sent
        raise TeamError(i18n.t("team.refused.restart_list_unsent"), "restart_half") from None
    write_team(root, out)
    mark_restart(team, "")
    return {"changes": changes, "dry_run": False}


# ------------------------------------------------------------------ turning it on and off, and its settings

def turn_on(root: Path, name: str, route: str = "relay", folder: str = "", dry_run: bool = False,
            relay_url: str = "", must_exist: bool = False) -> dict:
    """Working together on for this project. The first time, this device's keys (made once and kept), a random
    16-byte team id, epoch 1's project key and a roster with this member as its lead, signed. Once made, on again
    keeps the team as it was. Through the relay nothing is made there yet: the lead's first invite makes the project
    (relayfix, 18 November 2026, the review's A8), so a tick alone spends none of the relay's new projects."""
    route = route if route in ROUTES else "relay"
    data = read_team(root)
    if data and data.get("on") is True and not data.get("roster"):
        return {"changes": [], "dry_run": dry_run}
    # a roster that lists this person or this computer is the project's team, whichever computer opens it, and is
    # never replaced from here: a second Mac, or one whose device file was lost, writes nothing. Only a roster that
    # lists neither, a removed member's project, makes a new team (teamfix2, finding 1)
    if data and data.get("roster") and (
            member_of(data["roster"], str(data.get("member") or "")) is not None
            or device_on(data["roster"], (device() or {}).get("id") or "")[0] is not None):
        changes = [] if data.get("on") is True else [i18n.t("team.history.on_again")]
        if changes and not dry_run:
            data = dict(data, on=True)
            write_team(root, data)
            tell_stopped_soon(data, True)
        return {"changes": changes, "dry_run": dry_run}
    if route == "folder" and must_exist:
        folder_there(one_line(folder))
    who = name_given(name)
    changes = [i18n.t("team.history.on_relay", name=who) if route == "relay"
               else i18n.t("team.history.on_folder", name=who)]
    url = one_line(relay_url)
    base = dict({"route": route}, **({"relay_url": url} if url else {}))
    if dry_run:
        lib()
        return {"changes": changes, "dry_run": True}
    dev = device()
    fresh = dev is None
    if fresh:
        dev = new_device()
    note = {}
    if fresh:
        save_device_file({"schema": SCHEMA, "device": dev, "teams": {}})
    team = secrets.token_bytes(16).hex()
    member = secrets.token_bytes(8).hex()
    key = secrets.token_bytes(32)
    roster = {"n": 1, "team": team, "epoch": 1, "lead": member,
              "members": [{"id": member, "name": who, "role": "lead",
                           "devices": [dict(public(dev), added=now_iso())]}],
              "owners": {}, "gets_owner": member}
    if note:
        roster[RELAY] = note
    roster["keys"] = seal_keys(key, roster)
    keep_key(team, 1, key)
    after = dict({"on": True, "team": team, "member": member, "route": route, "folder": one_line(folder),
                  "recordings": False, "roster": sign_roster(dev, roster)}, **base)
    write_team(root, after)
    if note:
        tell_relay(after, transport_for(after, dev), after["roster"], root=root)
    return {"changes": changes, "dry_run": False}


STOP_WAIT = 3


def turn_off(root: Path, dry_run: bool = False) -> dict:
    """Off: nothing more sent or taken in. team.json keeps the team, so on again picks it up."""
    data = read_team(root)
    if not data or data.get("on") is not True:
        return {"changes": [], "dry_run": dry_run}
    if not dry_run:
        # a member who stops tells the lead, who then knows to remove them (teamsmall, friction 10). Written first,
        # and the line waited on for STOP_WAIT seconds at most, so Stop never waits on the route when offline
        write_team(root, dict(data, on=False))
        tell_stopped_soon(data, False)
    return {"changes": [i18n.t("team.history.off")], "dry_run": dry_run}


def tell_stopped_soon(data: dict, on: bool) -> None:
    """`tell_stopped` on a thread of its own, waited on for STOP_WAIT seconds at most, so Stop working together and
    Start working together again never wait on the route's timeout when this computer is offline."""
    telling = threading.Thread(target=tell_stopped, args=(data, on), daemon=True)
    telling.start()
    telling.join(STOP_WAIT)


def tell_stopped(data: dict, on: bool) -> None:
    """A member's line to the lead that this computer has stopped working together, or has started again. The
    lead's install marks the person in People, and a person who started again is no longer marked. Sent once and
    not tried again: with no connection the lead is not told. Nothing is sent by the lead, by a team of one or by
    a computer the list does not name."""
    roster = (data or {}).get("roster") or {}
    me = str((data or {}).get("member") or "")
    dev = device() or {}
    if not roster or not me or me == str(roster.get("lead") or "") or device_on(roster, str(dev.get("id") or ""))[0] is None:
        return
    team = str(data.get("team") or "")
    epoch = int(roster.get("epoch") or 1)
    key = project_key(team, epoch)
    if key is None:
        return
    try:
        way = transport_for(data, dev)
        way.send(team, seal_envelope(team, epoch, key, dev, me, next_seq(team), "stopped", {"on": bool(on)}))
    except Exception:  # noqa: BLE001 - no connection or a refusal: the lead is not told, and nothing else changes
        pass


def note_stopped(root: Path, data: dict, dev: dict, inner: dict) -> list[str]:
    """A member's line that he stopped, or started again, taken in by the lead's computer: the person marked in
    People as having stopped, or not marked any more. Answers its History line, empty when nothing changed. Anyone
    else's install, and a line from someone not on the list, change nothing."""
    roster = data.get("roster") or {}
    if str(data.get("member") or "") != str(roster.get("lead") or "") or dev.get("id") not in lead_devices(roster):
        return []
    who = member_of(roster, str(inner.get("member") or ""))
    body = inner.get("body") if isinstance(inner.get("body"), dict) else {}
    if who is None or who.get("id") == roster.get("lead"):
        return []
    marks = dict(data.get("stopped") or {}) if isinstance(data.get("stopped"), dict) else {}
    if body.get("on") is True:
        if who["id"] not in marks:
            return []
        marks.pop(who["id"])
        line = ""
    else:
        if who["id"] in marks:
            return []
        marks[who["id"]] = now_iso()
        line = i18n.t("team.history.stopped", name=who.get("name") or "")
    write_team(root, dict(data, stopped=marks))
    return [line] if line else []


def set_team(root: Path, body: dict, participants: list[dict], dry_run: bool = False) -> dict:
    """The route, the shared folder, whether recordings go, and, by the lead, who works on each participant and on the
    GETs board. Each left out stays as it is."""
    data = held_on(root)
    roster = dict(data.get("roster") or {})
    changes, after = [], dict(data)
    if "route" in body:
        route = str(body.get("route") or "")
        if route not in ROUTES:
            raise TeamError(i18n.t("team.refused.bad_route"), "bad_route")
        if route != (data.get("route") or "relay"):
            if str(data.get("member") or "") != str(roster.get("lead") or ""):
                raise TeamError(i18n.t("team.refused.route_lead"), "route_lead")
            must_lead(data, device() or {})
            after["route"] = route
            changes.append(i18n.t("team.history.route_relay") if route == "relay"
                           else i18n.t("team.history.route_folder"))
            # the members follow at once, unless the relay has no project yet: then with the project made below. One
            # member on one computer has no one to tell and no project yet, so the list just takes the route
            if (not needs_project(after) or by_itself(roster)) and not dry_run:
                listed = deep(roster)
                listed["route"] = route
                listed["n"] = int(listed.get("n") or 0) + 1
                roster = listed
                after["roster"] = sign_roster(device() or {}, listed)
    if "folder" in body:
        folder = one_line(body.get("folder"))
        if folder != (data.get("folder") or ""):
            if body.get("folder_must_exist") is True:
                folder_there(folder)
            after["folder"] = folder
            changes.append(i18n.t("team.history.folder", folder=folder) if folder else i18n.t("team.history.no_folder"))
    if "recordings" in body:
        rec = body.get("recordings") is True
        if rec != (data.get("recordings") is True):
            after["recordings"] = rec
            changes.append(i18n.t("team.history.recordings_on") if rec else i18n.t("team.history.recordings_off"))
    owners_asked = body.get("owners") if isinstance(body.get("owners"), dict) else {}
    gets_asked = body.get("gets_owner")
    if owners_asked or gets_asked:
        dev = device() or {}
        must_lead(data, dev)
        owners = dict(roster.get("owners") or {})
        by_folder = {p["folder"]: p for p in participants}
        by_label = {p["label"].lower(): p for p in participants}
        for who, member in owners_asked.items():
            p = by_folder.get(who) or by_label.get(str(who).lower())
            m = member_of(roster, str(member)) or next(
                (x for x in roster_members(roster) if (x.get("name") or "").lower() == str(member).lower()), None)
            if p is None:
                raise TeamError(i18n.t("team.refused.no_participant", who=one_line(who)), "no_participant")
            if m is None:
                raise TeamError(i18n.t("team.refused.no_member", who=one_line(member)), "no_member")
            if (owners.get(p["folder"]) or roster.get("lead")) != m["id"]:
                owners[p["folder"]] = m["id"]
                changes.append(i18n.t("team.history.owner", participant=p["label"], name=m.get("name") or ""))
        if gets_asked:
            m = member_of(roster, str(gets_asked)) or next(
                (x for x in roster_members(roster) if (x.get("name") or "").lower() == str(gets_asked).lower()), None)
            if m is None:
                raise TeamError(i18n.t("team.refused.no_member", who=one_line(gets_asked)), "no_member")
            if (roster.get("gets_owner") or roster.get("lead")) != m["id"]:
                roster["gets_owner"] = m["id"]
                changes.append(i18n.t("team.history.gets_owner", name=m.get("name") or ""))
        was = data.get("roster") or {}
        if owners != (roster.get("owners") or {}) or roster.get("gets_owner") != was.get("gets_owner"):
            roster["owners"] = owners
            roster["n"] = int(roster.get("n") or 0) + 1
            if not dry_run:
                after["roster"] = sign_roster(dev, roster)
    made = "route" in body and needs_project(after) and str(data.get("member") or "") == str(roster.get("lead") or "") \
        and not by_itself(roster)
    if made:
        # the project made on the relay (relaywire, relayopen) before anything here is written
        dev = device() or {}
        must_lead(after, dev)
        changes.append(i18n.t("team.history.relay_made"))
        if not dry_run:
            listed = deep(after.get("roster"))
            listed[RELAY] = made_on_relay(after, dev)
            if after.get("roster") is data.get("roster") or listed.get("route") != after.get("route"):
                listed["n"] = int(listed.get("n") or 0) + 1
            listed["route"] = after.get("route") or "relay"
            after["roster"] = sign_roster(dev, listed)
    if changes and not dry_run:
        write_team(root, after)
        if after.get("roster") is not data.get("roster"):
            if (data.get("route") or "relay") != (after.get("route") or "relay") and not made:
                # the members still on the old route hear of the new one there
                try:
                    send_roster(dict(after, route=data.get("route")), device() or {})
                except Exception:  # noqa: BLE001 - the old route has no project any more, or cannot be reached
                    pass
                try:
                    send_roster(after, device() or {})
                except Exception:  # noqa: BLE001 - the new route not reached yet: the next list carries it
                    pass
            else:
                send_roster(after, device() or {})
        if made:
            tell_relay(after, transport_for(after, device() or {}), after["roster"], root=root)
            if (data.get("route") or "relay") != "relay":
                # the members still on the old route hear of the relay's project there
                send_roster(dict(after, route=data.get("route")), device() or {})
    return {"changes": changes, "dry_run": dry_run}


def send_roster(data: dict, dev: dict, under: int | None = None) -> None:
    """A new roster to the team, sealed under its epoch's key, or under the epoch before (`under`) when it brings a
    new key, which the devices left open from the roster itself. A transport that is not there yet sends nothing:
    the next roster carries it."""
    roster = data.get("roster") or {}
    team = str(data.get("team") or "")
    epoch = int(under or roster.get("epoch") or 1)
    key = project_key(team, epoch)
    if key is None or sum(len(m.get("devices") or []) for m in roster_members(roster)) <= 1:
        return
    try:
        way = transport_for(data, dev)
    except TeamError:
        return
    way.send(team, seal_envelope(team, epoch, key, dev, str(data.get("member") or ""), next_seq(team), "roster",
                                 roster))


def take_roster(root: Path, roster: dict) -> dict:
    """A roster come in, taken when the lead signed it and its number is higher, and this device's key for its epoch
    opened and kept. Answers the changes, or refuses."""
    data = held_on(root)
    held = data.get("roster") or {}
    check_roster(roster, lead_devices(held), int(held.get("n") or 0))
    dev = device() or {}
    key = open_key(dev, roster) if dev else None
    if key is not None:
        keep_key(str(data.get("team") or ""), int(roster.get("epoch") or 1), key)
    write_team(root, dict(data, roster=roster, **({"route": roster["route"]} if roster.get("route") in ROUTES else {})))
    return {"changes": [], "epoch": roster.get("epoch")}


# ------------------------------------------------------------------ invite, answer, match

def invite(root: Path, own: bool = False, dry_run: bool = False, participants: list[dict] | None = None) -> dict:
    """An invite: a one-time secret, its words and link, posted to its mailbox with this device's keys, kept on this
    device for seven days. With `own`, for another computer of this member's. The offer, sealed under the invite's
    key, lists a keyed digest of each of the project's participant folders, of any kind, so a join from a project
    holding participants that are not the team's is refused (teambuild, 19 November 2026), and is padded to one
    size whatever their number (`offer_body`)."""
    data = held_on(root)
    dev = device() or {}
    if not own:
        must_lead(data, dev)
    changes = []
    made = needs_project(data)
    if made:
        # the project made on the relay at the lead's first invite (relayfix, A8), a tick alone having made none
        if str(data.get("member") or "") != str((data.get("roster") or {}).get("lead") or ""):
            raise TeamError(i18n.t("team.refused.no_relay"), "no_relay")
        changes += put_on_relay(root, data, dry_run)["changes"]
        data = held_on(root) if not dry_run else data
    changes.append(i18n.t("team.history.invite_own") if own else i18n.t("team.history.invite"))
    if dry_run:
        return {"changes": changes, "dry_run": True}
    if not own and not data.get("invited"):
        # recorded once the relay has made the project (or none is needed) and before the invite is posted: a relay out
        # of reach writes nothing, and a refused post never brings the question back over a project made for it
        data = mark_invited(root, data)
    way = transport_for(data, dev)
    secret = secrets.token_bytes(16)
    inv = invite_id(secret)
    # the relay counts each new invite against its day's (relayfix, W6): a refusal is said, with nothing kept here
    expires = (datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)).isoformat(timespec="seconds")
    team = str(data.get("team") or "")
    roster = data.get("roster") or {}
    me = member_of(roster, str(data.get("member") or "")) or {}
    # an invite for a member's own computer lists none: the computer inviting may hold fewer participants than the
    # team's, and a copy of the team's project must join it (teamfix, review 5)
    entries = None if own else [dict(p, folder=str(p["folder"])) for p in participants or []]
    # the project as the lead named it, so a join from Home makes its folder under that name (teamjoin)
    offer = offer_body(dev, dict({"kind": "invite", "device": public(dev), "lead": roster.get("lead"),
                                  "from": me.get("name") or "", "own": bool(own), "expires": expires,
                                  "team_digest": team_digest(secret, team)}, **project_said(root)), secret, entries)
    try:
        # the relay takes a joiner's answers only in a mailbox a computer on the project opened (the abuse plan's
        # M4), so it is opened first, and a refusal gives no invite
        opener = getattr(way, "open_invite", None)
        if callable(opener):
            opener(team, inv)
        way.send(mailbox(inv), aead_seal(invite_key(secret), canon(offer)))
    except TeamError:
        raise
    except Exception as exc:  # noqa: BLE001 - the relay's refusal, or no connection
        if getattr(exc, "status", None) is None:
            raise
        # a first invite refused after its project was made says the project is there now (review2)
        raise relay_refusal(exc, made=made) from None
    held = held_team(team)
    held.setdefault("invites", {})[inv] = {"secret": b64(secret), "made": now_iso(), "expires": expires,
                                           "own": bool(own), "used": False, "thrown": []}
    keep_team(team, held)
    words = secret_words(secret)
    relay = own_relay(data) if (data.get("route") or "relay") == "relay" else ""
    return {"changes": changes, "dry_run": False, "invite": inv, "words": " ".join(words),
            "link": invite_link(words, relay, data.get("route") or "relay"), "expires": expires}


def cancel(root: Path, inv: str, dry_run: bool = False) -> dict:
    """An open invite cancelled by the computer that made it: it is dropped from this device's invites, so an answer
    to it is never taken in, and a closing line goes into its mailbox, so someone who has not answered yet is told
    it is closed. The lead cancels a lead's invite and any member an invite for one of his own computers. Nothing
    changes on the team's list (teamsmall, friction 3)."""
    data = held_on(root)
    team = str(data.get("team") or "")
    tm = held_team(team)
    held = (tm.get("invites") or {}).get(inv)
    if not held:
        raise TeamError(i18n.t("team.refused.no_invite"), "no_invite")
    dev = device() or {}
    if not held.get("own"):
        must_lead(data, dev)
    changes = [i18n.t("team.history.invite_cancelled")]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    try:
        way = transport_for(data, dev)
        way.send(mailbox(inv), aead_seal(invite_key(unb64(held["secret"])), canon(signed(dev, {"kind": "closed"}))))
    except Exception:  # noqa: BLE001 - no connection: the invite is dropped here all the same
        pass
    with device_held():
        tm = held_team(team)
        (tm.get("invites") or {}).pop(inv, None)
        keep_team(team, tm)
    return {"changes": changes, "dry_run": False}


def mailbox_items(way, inv: str, key: bytes) -> list[tuple[str, dict]]:
    """An invite mailbox's messages that open under its key, each `(sender device, message)`, in order."""
    out = []
    try:
        got = way.fetch(mailbox(inv), 0)
    except TeamError:
        raise
    except Exception as exc:  # noqa: BLE001 - the relay's refusal (`slow down` among them), or no connection
        if getattr(exc, "status", None) is None:
            raise
        if getattr(exc, "status", None) == 404 and str(getattr(exc, "error", "") or "") != "no project":
            # a mailbox no computer on a project opened, or one gone after its seven days
            raise TeamError(i18n.t("team.refused.no_invite"), "no_invite") from None
        raise relay_refusal(exc) from None
    for _seq, sender, sealed in got:
        try:
            out.append((sender, json.loads(aead_open(key, sealed).decode("utf-8"))))
        except (TeamError, ValueError, UnicodeDecodeError):
            continue
    return out


def answers(root: Path, inv: str) -> dict:
    """An invite as its maker's install sees it: answered or not, and when answered the joiner's name and the six
    digits."""
    data = held_on(root)
    team = str(data.get("team") or "")
    held = (held_team(team).get("invites") or {}).get(inv)
    if not held:
        raise TeamError(i18n.t("team.refused.no_invite"), "no_invite")
    if held.get("used"):
        raise TeamError(i18n.t("team.refused.invite_used"), "invite_used")
    if expired(held):
        raise TeamError(i18n.t("team.refused.invite_expired"), "invite_expired")
    dev = device() or {}
    secret = unb64(held["secret"])
    answer = first_answer(transport_for(data, dev), inv, secret, held)
    if answer is None:
        return {"invite": inv, "answered": False}
    return {"invite": inv, "answered": True, "name": answer["name"],
            "code": check_code(secret, public(dev), answer["device"]), "own": bool(held.get("own"))}


def first_answer(way, inv: str, secret: bytes, held: dict) -> dict | None:
    """The first answer to an invite, signed by the device it names, not one thrown away."""
    for _sender, msg in mailbox_items(way, inv, invite_key(secret)):
        d = msg.get("device") if isinstance(msg.get("device"), dict) else None
        if msg.get("kind") != "answer" or d is None or not signed_by(str(d.get("sign") or ""), msg):
            continue
        if d.get("id") in (held.get("thrown") or []) or d.get("id") != device_id(unb64(d.get("sign"))):
            continue
        return msg
    return None


def admit(root: Path, inv: str, match: bool, dry_run: bool = False) -> dict:
    """They match: the joiner on the roster, a member or, for an invite of one's own, another computer of this
    member's, the project key sealed to his device, the roster signed and numbered one higher, posted back to the
    mailbox, and the invite closed. They differ: the answer thrown away, the invite still open."""
    data = held_on(root)
    team = str(data.get("team") or "")
    tm = held_team(team)
    held = (tm.get("invites") or {}).get(inv)
    if not held:
        raise TeamError(i18n.t("team.refused.no_invite"), "no_invite")
    if held.get("used"):
        raise TeamError(i18n.t("team.refused.invite_used"), "invite_used")
    if expired(held):
        raise TeamError(i18n.t("team.refused.invite_expired"), "invite_expired")
    dev = device() or {}
    own = bool(held.get("own"))
    if not own:
        must_lead(data, dev)
    secret = unb64(held["secret"])
    way = transport_for(data, dev)
    answer = first_answer(way, inv, secret, held)
    if answer is None:
        raise TeamError(i18n.t("team.refused.no_answer"), "no_answer")
    name = one_line(answer.get("name"))[:NAME_MOST]
    if not match:
        changes = [i18n.t("team.history.thrown", name=name)]
        if not dry_run:
            held.setdefault("thrown", []).append(answer["device"]["id"])
            tm["invites"][inv] = held
            keep_team(team, tm)
        return {"changes": changes, "dry_run": dry_run}
    me = str(data.get("member") or "")
    roster = json.loads(json.dumps(data.get("roster") or {}))
    joined = dict(answer["device"], added=now_iso())
    if device_on(roster, joined["id"])[1] is not None:
        raise TeamError(i18n.t("team.refused.already_on"), "already_on")
    if own and me != roster.get("lead"):
        # a member's own computer, from a computer of his not the lead's: the lead's install signs it on (wtdevices)
        return admit_own(root, data, dev, way, inv, secret, held, joined, dry_run)
    if own:
        target = member_of(roster, me)
        target["devices"] = list(target.get("devices") or []) + [joined]
        member, changes = me, [i18n.t("team.history.computer_added", name=target.get("name") or "")]
    else:
        member = secrets.token_bytes(8).hex()
        roster["members"] = roster_members(roster) + [{"id": member, "name": name, "role": "member",
                                                       "devices": [joined]}]
        changes = [i18n.t("team.history.joined", name=name)]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    key = project_key(team, int(roster.get("epoch") or 1))
    roster["keys"] = dict(roster.get("keys") or {}, **{joined["id"]: b64(seal_to(joined["box"], key))})
    roster["n"] = int(roster.get("n") or 0) + 1
    roster = sign_roster(dev, roster)
    welcome = signed(dev, {"kind": "welcome", "to": joined["id"], "member": member, "team": team,
                           "route": data.get("route") or "relay", "roster": roster})
    way.send(mailbox(inv), aead_seal(invite_key(secret), canon(welcome)))
    way.send(mailbox(inv), aead_seal(invite_key(secret), canon(signed(dev, {"kind": "closed"}))))
    held["used"] = True
    tm = held_team(team)
    tm.setdefault("invites", {})[inv] = held
    keep_team(team, tm)
    after = dict(data, roster=roster)
    write_team(root, after)
    send_roster(after, dev)
    tell_relay(after, way, roster, root=root)
    return {"changes": changes, "dry_run": False}


def digest_of(secret: bytes, text: str) -> str:
    key = hkdf(secret, b"", b"idiograph v1 participant digest")
    return b64(hmac.new(key, str(text).encode("utf-8"), hashlib.sha256).digest()[:8])


def workbook_made(book) -> str:
    """When a participant's workbook was made, as its own properties say (`dcterms:created` in docProps/core.xml),
    which a copy keeps and a namesake made elsewhere does not. Empty when it has none or will not read."""
    try:
        with zipfile.ZipFile(book) as z:
            text = z.read("docProps/core.xml").decode("utf-8", "replace")
    except (OSError, KeyError, zipfile.BadZipFile):
        return ""
    found = re.search(r"<dcterms:created[^>]*>([^<]+)</dcterms:created>", text)
    return found.group(1).strip() if found else ""


def participant_digest(secret: bytes, folder: str, made: str = "") -> str:
    """A participant as an invite's offer names it: the first 8 bytes of an HMAC-SHA256 under a key of the invite's
    own secret, so neither the relay nor a shared folder, nor anyone without the invite, can test a name against
    it, and the same folder gives another digest in each invite. The folder's name is taken as NFC, so a name
    composed another way, by a zip or a sync between a Mac and Windows, is the same one (teamfix, R3), and the
    workbook's made time is part of it, so a namesake that is not a copy of the lead's participant is another
    (review 8): folders alone were all an offer named before."""
    name = unicodedata.normalize("NFC", str(folder))
    return digest_of(secret, name + ("\0" + str(made) if made else ""))


def folder_digests(secret: bytes, folder: str) -> set:
    """The forms of a bare folder name an offer made before the made time may hold: its own bytes, which a lead of
    0.9.32 digested, and its NFC and NFD forms (teamfix, R3)."""
    return {digest_of(secret, unicodedata.normalize(form, str(folder))) for form in ("NFC", "NFD")} | {
        digest_of(secret, str(folder))}


def offer_body(dev: dict, body: dict, secret: bytes, entries: list[dict] | None) -> dict:
    """The invite's offer, signed, with each participant (`{"folder", "made"}`) as its digest, the list made up with
    random digests to LIST_N so its length says nothing, and padded with `pad` to OFFER_BYTES exactly. When the
    participants will not fit, the list is left out, and a joiner then joins with no check, as with an offer made
    before the list; `entries` None leaves it out on purpose. `v` 2 says the digests carry the made time. An older
    app ignores the fields it does not know."""
    digests = {participant_digest(secret, e["folder"], e.get("made") or "") for e in entries or []}
    plain = None
    if entries is not None and len(digests) <= LIST_N:
        while len(digests) < LIST_N:
            digests.add(b64(secrets.token_bytes(8)))
        listed = dict(body, v=2, participants=sorted(digests), pad="")
        plain = signed(dev, listed)
        # a long name in a script of four bytes a character leaves the list no room: the project's name is cut
        # until it fits, or left out, before the list is (lowsW)
        while len(canon(plain)) > OFFER_BYTES and listed.get("project"):
            cut = max(1, (len(canon(plain)) - OFFER_BYTES) // 4)
            shorter = listed["project"][:-cut].rstrip()
            listed = {k: v for k, v in listed.items() if k != "project"}
            if shorter:
                listed["project"] = shorter
            plain = signed(dev, listed)
        if len(canon(plain)) > OFFER_BYTES:
            plain = None
    if plain is None:
        listed = dict(body, pad="")
        plain = signed(dev, listed)
    room = OFFER_BYTES - len(canon(plain))
    return signed(dev, dict(listed, pad="0" * room)) if room > 0 else plain


def not_in_offer(secret: bytes, offer: dict, participants: list[dict] | None) -> bool:
    """Whether the project holds a participant the offer does not list. An offer with no list lists nothing to check
    against. A version 2 offer lists each participant by folder and made time; an earlier one, by folder alone, in
    whichever composition its lead's computer had (teamfix)."""
    if not isinstance(offer.get("participants"), list):
        return False
    theirs = {str(f) for f in offer["participants"]}
    for p in participants or []:
        folder = str(p["folder"])
        if offer.get("v") == 2:
            mine = {participant_digest(secret, folder, p.get("made") or "")}
        else:
            mine = folder_digests(secret, folder)
        if not mine & theirs:
            return True
    return False


def holds_others(data: dict, copy: bool = False) -> bool:
    """A project whose roster lists this computer, or the person but not this computer, and someone else, another
    member or another computer of the member's. One rule, on or off. A project whose roster lists neither, a removed
    member's, holds no team of this computer's, and one that lists the person but not this computer holds the team
    as ever unless the join says it is a copy of the project, a Finder copy of the lead's folder (teamfix2,
    finding 1)."""
    roster = (data or {}).get("roster") or {}
    if not roster or by_itself(roster):
        return False
    if device_on(roster, (device() or {}).get("id") or "")[0] is not None:
        return True
    return not copy and member_of(roster, str((data or {}).get("member") or "")) is not None


def may_join(data: dict, copy: bool = False) -> None:
    """A project in a team with others, or keeping one from before with others on it, joins no other: its own
    team's people would keep a lead who has left (teambuild2). Refused with nothing written. `copy`, from the
    Join beside the line "This computer is not on this project's list", lets a project whose roster does not list
    this computer join."""
    if not holds_others(data, copy):
        return
    if data.get("on") is True:
        raise TeamError(i18n.t("team.refused.already_team"), "already_team")
    raise TeamError(i18n.t("team.refused.kept_team"), "kept_team")


def kept_with_others(root: Path) -> bool:
    """Working together off with a team kept from before that has someone else on it, or another computer, so
    starting again picks that team up (teambuild, 19 November 2026). Reads team.json alone."""
    data = read_team(root) or {}
    return data.get("on") is not True and holds_others(data)


def forget_joining(inv: str, keep_device: bool = False) -> None:
    """A join given up or failed: its entry on this computer dropped, and the device file with it when the join made
    it and nothing else is in it, no team's keys and no other join, so a refused join leaves no keys behind
    (teamfix, review 7). `keep_device` leaves the file whole in any case, for a join the lead has already let in:
    the lead's list names this computer, and its keys are what the lead counts on (teamfix2, finding 6). Held under
    the device file's lock, as every other write to it is (finding 5)."""
    with device_held():
        data = load_device_file()
        if data is None:
            return
        (data.get("joining") or {}).pop(inv, None)
        if not data.get("joining"):
            data.pop("joining", None)
        if not keep_device and not data.get("teams") and not data.get("joining"):
            with contextlib.suppress(OSError):
                device_path().unlink()
            return
        save_device_file(data)


def asking_here(root: Path, inv: str) -> dict | None:
    """This project's own unfinished asking for an invite, as the device file holds it, whether or not it has
    lapsed. Reads and writes nothing else."""
    ask = ((load_device_file() or {}).get("joining") or {}).get(inv)
    if isinstance(ask, dict) and str(ask.get("root") or "") == str(Path(root)):
        return ask
    return None


def joining_here(root: Path) -> list[dict]:
    """The joins begun from this project and not finished, each `{"invite", "from", "code"}`, as Working together
    offers to finish them. One whose invite has lapsed is left out, never deleted by reading: Stop joining and
    `joined` forget it (teamfix2, finding 4). An asking kept by 0.9.32 has no name for the lead, so `from` is empty
    and the page says it without one (finding 5)."""
    data = load_device_file() or {}
    dev = data.get("device") or {}
    out = []
    for inv, ask in list((data.get("joining") or {}).items()):
        if str(ask.get("root") or "") != str(Path(root)):
            continue
        if ask.get("expires") and expired({"expires": ask["expires"]}):
            continue
        try:
            code = check_code(unb64(ask["secret"]), ask["lead"], public(dev))
        except (TeamError, KeyError, TypeError):
            continue
        out.append({"invite": inv, "from": ask.get("from") or "", "own": bool(ask.get("own")),
                    "project": ask.get("project") or "", "code": code})
    return out


def unjoin(root: Path, inv: str, dry_run: bool = False) -> dict:
    """Stop a join begun from this project: its entry, and the keys it made, dropped. Writes nothing to the project.
    Once the lead has sent They match, the lead's list names this computer, so its keys stay and only the asking
    goes: the lead removes such a member (teamfix2, finding 6). A welcome that cannot be looked for just now counts
    as come."""
    ask = asking_here(root, inv)
    if ask is None:
        raise TeamError(i18n.t("team.refused.no_invite"), "no_invite")
    if not dry_run:
        try:
            came = find_welcome(root, ask) is not None
        except Exception:
            came = True
        forget_joining(inv, keep_device=came)
    return {"changes": [], "dry_run": dry_run}


def join(root: Path, words: str, name: str, dry_run: bool = False, relay_url: str = "", route: str = "",
         folder: str = "", participants: list[dict] | None = None, copy: bool = False,
         replace: bool = False, home: str = "", home_sha: str = "") -> dict:
    """The joiner's side: the invite read from its mailbox, refused when it is closed, expired or not there, this
    device's name and keys posted as the answer, and the six digits to read on the call. Joined once the lead's
    They match comes back (`joined`). Nothing is written to the project until then, so a project that joins from
    Working together off never becomes the lead of a team of one first (teambuild, 19 November 2026). `route` and
    `folder` say how the invite came, a shared folder or the relay, when the project has no route of its own yet,
    kept with the asking for `joined`. A project that holds a participant the invite does not list (its folder from
    the root) is refused, with nothing sent: it would become the lead's, refused to this computer, and never reach
    the lead. A copy of the lead's own project joins as before. The dry run reads no invite, so it cannot say this.
    A project whose list names others but not this computer, joined as a copy to an invite that is not its own team's,
    would leave its team and take the other's, so it is refused with nothing sent until `replace` says yes
    (smallfix20, 19 November 2026). An invite from a computer the project's list names, an "Add a computer of mine"
    invite among them, is the same team and asks nothing."""
    secret = words_secret(words)
    inv = invite_id(secret)
    data = read_team(root) or {}
    may_join(data, copy)
    route = str(route or "")
    if route and route not in ROUTES:
        raise TeamError(i18n.t("team.refused.bad_route"), "bad_route")
    # a link says the route its invite went by (teamjoin), taken when the join asks none
    route = route or link_via(words) or data.get("route") or "relay"
    folder = one_line(folder) or (data.get("folder") or "")
    who = name_given(name)
    if dry_run:
        lib()
        return {"changes": [i18n.t("team.history.join_asked", name=who)], "dry_run": True}
    had = load_device_file()
    dev = device(make=True)
    try:
        # a team's own relay, as its link or the joiner names it (relaywire)
        relay = one_line(relay_url) or link_relay(words)
        base = dict(data, folder=folder)
        way = transport_mod.for_team(route, dev, dict(base, relay_url=relay) if relay else base)
        offer = read_offer(way, inv, secret)
        # an offer with no list, made before it or too long to fit, joins with no check (teambuild2)
        if not_in_offer(secret, offer, participants):
            raise TeamError(i18n.t("team.refused.has_participants"), "has_participants")
        if copy and not replace and replaces_team(data, offer, secret):
            raise TeamError(replace_words(data, offer), "replace_team")
        answer = signed(dev, {"kind": "answer", "name": who, "device": public(dev)})
        way.send(mailbox(inv), aead_seal(invite_key(secret), canon(answer)))
    except Exception:
        # a refused or failed join leaves no keys it made behind (teamfix, review 7)
        if had is None:
            forget_joining(inv)
        raise
    with device_held():
        data_dev = load_device_file() or {}
        data_dev.setdefault("joining", {})[inv] = dict({"secret": b64(secret), "lead": offer["device"], "name": who,
                                                        "asked": now_iso(), "root": str(Path(root)), "route": route,
                                                        "from": offer.get("from") or "",
                                                        "project": offer_project(offer),
                                                        "own": bool(offer.get("own")),
                                                        "expires": offer.get("expires") or ""},
                                                       **({"relay_url": relay} if relay else {}),
                                                       **({"folder": folder} if folder else {}),
                                                       **({"copy": True} if copy else {}),
                                                       **({"replace": True} if replace else {}),
                                                       **({"home": home, "home_sha": str(home_sha)}
                                                          if home in ("new", "empty") else {}))
        save_device_file(data_dev)
    return {"changes": [], "dry_run": False, "invite": inv, "from": offer.get("from") or "",
            "own": offer.get("own") is True, "project": offer_project(offer),
            "code": check_code(secret, offer["device"], public(dev))}


def team_digest(secret: bytes, team: str) -> str:
    """A team as an invite's offer names it: a keyed digest under the invite's own secret, as a participant's is, so
    no one without the invite can test a team id against it. An offer made before it carries none (smallfix20, round 2)."""
    return digest_of(secret, "team\0" + str(team))


def replaces_team(data: dict, offer: dict, secret: bytes) -> bool:
    """Whether a join as a copy would take this project out of the team it lists and into another's: its list names
    others, and the offer does not carry this project's own team's digest. An offer with none asks."""
    roster = (data or {}).get("roster") or {}
    if not roster or by_itself(roster):
        return False
    mine = str((data or {}).get("team") or "")
    return not (mine and offer.get("team_digest") == team_digest(secret, mine))


def replace_words(data: dict, offer: dict) -> str:
    """The question a join that would replace the project's team asks, naming both leads and the other's project as
    the code can, then the line for a script: nothing was sent, and what to say to go ahead."""
    roster = (data or {}).get("roster") or {}
    mine = str((member_of(roster, str(roster.get("lead") or "")) or {}).get("name") or "")
    theirs = str(offer.get("from") or "")
    mine_team = i18n.t("team.replace.team_of", name=mine) if mine else i18n.t("team.replace.this_team")
    their_team = i18n.t("team.replace.team_of", name=theirs) if theirs else i18n.t("team.replace.other_team")
    their_project = i18n.t("team.replace.project_of", name=theirs) if theirs else i18n.t("team.replace.other_project")
    if mine and mine == theirs:
        # the same person leads both, a copy of the lead's own project made by a lead of 0.9.32 (no team digest)
        ask = i18n.t("team.refused.replace_same", project=their_project)
    else:
        ask = i18n.t("team.refused.replace_ask", mine=mine_team, theirs=their_team, project=their_project)
    return i18n.t("team.refused.replace_team", ask=ask)


def read_offer(way, inv: str, secret: bytes) -> dict:
    items = mailbox_items(way, inv, invite_key(secret))
    offer = next((m for _s, m in items if m.get("kind") == "invite" and isinstance(m.get("device"), dict)
                  and signed_by(str(m["device"].get("sign") or ""), m)), None)
    if offer is None:
        raise TeamError(i18n.t("team.refused.no_invite"), "no_invite")
    if any(m.get("kind") == "closed" and signed_by(offer["device"]["sign"], m) for _s, m in items):
        raise TeamError(i18n.t("team.refused.invite_used"), "invite_used")
    if expired(offer):
        raise TeamError(i18n.t("team.refused.invite_expired"), "invite_expired")
    return offer


# ------------------------------------------------------------------ joining from Home (teamjoin, 20 November 2026)

# the longest project name an invite's offer carries, well inside the offer's one size with its 200 digests
PROJECT_MOST = 80
METHODS = ("ipa", "lipa", "ta")


def project_said(root: Path) -> dict:
    """The project as an invite's offer names it: `project`, its name as its project file holds it, and `method`, so
    a join from Home makes its folder under that name and of that method. Reads the project file alone."""
    try:
        held = json.loads((Path(root) / srv.PROJECT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        held = {}
    held = held if isinstance(held, dict) else {}
    name = one_line(held.get("name"))[:PROJECT_MOST]
    # the method as the project reads it, as the study's settings read it (team_study.units_of), so a project with
    # no method key and two timepoints is offered as longitudinal
    import idiograph_routes as routes
    method = routes.method_of(held)
    return dict({"project": name} if name else {}, method=method if method in METHODS else "ipa")


def offer_project(offer: dict) -> str:
    """The project's name an offer carries, "" for an offer made before offers carried it."""
    return one_line(offer.get("project"))[:PROJECT_MOST]


def offer_method(offer: dict) -> str:
    method = str(offer.get("method") or "")
    return method if method in METHODS else ""


def peek(words: str, route: str = "", folder: str = "", relay_url: str = "") -> dict:
    """An invite read before joining, as the Join card on Home asks it: who sent it, whether it is for another
    computer of one's own, and the project's name and method as its lead named them. The route is the one asked,
    else the link's own, else the relay. Refused as a join is refused when the invite is not there, used or out of
    date. Writes nothing, not even this computer's keys: a computer with none reads with keys made for the call."""
    secret = words_secret(words)
    route = str(route or "")
    if route and route not in ROUTES:
        raise TeamError(i18n.t("team.refused.bad_route"), "bad_route")
    route = route or link_via(words) or "relay"
    dev = device() or new_device()
    relay = one_line(relay_url) or link_relay(words)
    base = {"folder": one_line(folder)}
    way = transport_mod.for_team(route, dev, dict(base, relay_url=relay) if relay else base)
    offer = read_offer(way, invite_id(secret), secret)
    return {"from": offer.get("from") or "", "own": offer.get("own") is True, "project": offer_project(offer),
            "method": offer_method(offer), "via": link_via(words), "route": route,
            "expires": offer.get("expires") or ""}


def find_welcome(root: Path, asked: dict, data: dict | None = None) -> dict | None:
    """The lead's welcome for an asking, signed by the lead's device the invite named, or None while it has not
    come. Reads the invite's mailbox and writes nothing."""
    return mailbox_welcome(root, asked, data)[0]


def mailbox_welcome(root: Path, asked: dict, data: dict | None = None) -> tuple[dict | None, bool]:
    """The welcome for an asking as `find_welcome` says it, and whether the lead's device the invite named has
    closed the invite, as it does after a welcome and when the lead cancels it (lowsW)."""
    data = read_team(root) or {} if data is None else data
    dev = device() or {}
    secret = unb64(asked["secret"])
    lead = asked["lead"]
    relay = str(asked.get("relay_url") or "")
    # the way the invite came, as the join said it, where the project has no route of its own (teambuild)
    folder = str(asked.get("folder") or data.get("folder") or "")
    base = dict(data, folder=folder)
    way = transport_mod.for_team(str(asked.get("route") or data.get("route") or "relay"), dev,
                                 dict(base, relay_url=relay) if relay else base)
    welcome, closed = None, False
    for _s, m in mailbox_items(way, invite_id(secret), invite_key(secret)):
        if m.get("kind") == "welcome" and m.get("to") == dev.get("id") and signed_by(lead["sign"], m):
            welcome = m
        elif m.get("kind") == "closed" and signed_by(lead["sign"], m):
            closed = True
    return welcome, closed


# seconds a closing line seen alone on a shared folder waits for the welcome that was sent before it
CLOSED_GRACE = 60


def closed_for_good(asked: dict, inv: str, dry_run: bool) -> bool:
    """Whether a closing line with no welcome ends a join now: at once by the relay, whose mailbox is in order, and
    on a shared folder once the line was first seen at least CLOSED_GRACE seconds ago, the first sight kept in the
    asking (lowsW)."""
    if str(asked.get("route") or "relay") == "relay":
        return True
    try:
        seen = datetime.fromisoformat(str(asked.get("closed_seen") or ""))
    except ValueError:
        seen = None
    if seen is not None:
        return (datetime.now(timezone.utc) - seen).total_seconds() >= CLOSED_GRACE
    if not dry_run:
        with device_held():
            data_dev = load_device_file() or {}
            held = (data_dev.get("joining") or {}).get(inv)
            if isinstance(held, dict):
                held["closed_seen"] = now_iso()
                save_device_file(data_dev)
    return False


def joined(root: Path, inv: str, dry_run: bool = False) -> dict:
    """The joiner's side once more: the lead's welcome read, its roster checked against the lead's device the invite
    named, the project key opened and kept, and team.json written. Answers `joined` false while it has not come, and
    with `dry_run` whether it has come, writing nothing. A project now in a team with others, or keeping one, is
    refused as `join` refuses it, with nothing written (teambuild2)."""
    data_dev = load_device_file() or {}
    asked = (data_dev.get("joining") or {}).get(inv)
    if not asked:
        raise TeamError(i18n.t("team.refused.no_invite"), "no_invite")
    dev = device() or {}
    secret = unb64(asked["secret"])
    lead = asked["lead"]
    data = read_team(root) or {}
    roster_now = data.get("roster") or {}
    listed = (data.get("on") is True and device_on(roster_now, str(dev.get("id") or ""))[0] is not None
              and device_on(roster_now, str(lead.get("id") or ""))[0] is not None)
    if listed and (held_team(str(roster_now.get("team") or "")).get("keys") or {}):
        # a second asking after team.json was written, by the card's poll or the command line: this invite's team
        # is the project's and its key is kept here, so it has joined (teamfix, R5)
        if not dry_run:
            forget_joining(inv)
        return {"joined": True, "changes": []}
    # a project that has since come into a team with others, or kept one, is refused as `join` is (teambuild2).
    # A project whose list already names this computer and the invite's lead, but whose key this computer does not
    # hold, is a second computer of the member's on the same synced folder: the lead's admit reached team.json
    # before this asking, and the welcome below brings the key (teamfix3, recheck A)
    if not listed:
        try:
            may_join(data, asked.get("copy") is True)
        except TeamError:
            if not dry_run:
                forget_joining(inv)
            raise
    folder = str(asked.get("folder") or data.get("folder") or "")
    # the welcome is looked for before the date: an invite that lapsed after the lead said They match still joins
    # (teamfix2, finding 6)
    try:
        welcome, closed = mailbox_welcome(root, asked, data)
    except TeamError as exc:
        # the mailbox itself gone (the relay's seven days, a folder cleared) after the invite lapsed ends the join
        # as a lapse does
        if exc.code == "no_invite" and asked.get("expires") and expired({"expires": asked["expires"]}):
            if not dry_run:
                forget_joining(inv)
            raise TeamError(i18n.t("team.refused.invite_expired"), "invite_expired") from None
        raise
    if welcome is None:
        if closed:
            # the lead cancelled the invite, or let someone else in by it. On a shared folder the welcome and the
            # closing line are two files that a sync service may bring in either order, so a closing line seen
            # alone ends the join only when it has been seen a minute before; the relay's mailbox is in order
            if closed_for_good(asked, inv, dry_run):
                if not dry_run:
                    forget_joining(inv)
                raise TeamError(i18n.t("team.refused.invite_closed"), "invite_closed")
            return {"joined": False, "changes": []}
        if asked.get("expires") and expired({"expires": asked["expires"]}) and not dry_run:
            forget_joining(inv)
            raise TeamError(i18n.t("team.refused.invite_expired"), "invite_expired")
        return {"joined": False, "changes": []}
    try:
        given = welcome.get("roster") if isinstance(welcome.get("roster"), dict) else {}
        if welcome.get("own") is True and lead["id"] not in lead_devices(given):
            # another computer of the member's let it in (wtdevices): the list as the lead signed it, the inviting
            # computer on it as this member's, the key sealed to this computer in the welcome itself. The lead's
            # computer puts this one on the list when it takes the asking in.
            roster = check_roster(given)
            who = device_on(roster, lead["id"])[0]
            if who is None or who.get("id") != welcome.get("member"):
                raise TeamError(i18n.t("team.refused.tampered"), "tampered")
            key = open_sealed(dev, unb64(welcome.get("key")))
        else:
            roster = check_roster(given, {lead["id"]: lead})
            key = open_key(dev, roster)
        if key is None:
            raise TeamError(i18n.t("team.refused.no_key"), "no_key")
        team = str(welcome.get("team") or "")
        if roster.get("team") != team:
            raise TeamError(i18n.t("team.refused.tampered"), "tampered")
        if (asked.get("copy") is True and asked.get("replace") is not True and not listed
                and not by_itself(data.get("roster") or {}) and data.get("roster")
                and str(data.get("team") or "") != team):
            # the list names others, the welcome is another team's and the join never said yes to leaving: refused
            # before anything is written (smallfix20, round 2)
            raise TeamError(i18n.t("team.refused.replace_late"), "replace_late")
        if listed and str(roster_now.get("team") or "") != team:
            # the list names this computer in another team than the invite's: refused as `join` refuses it
            raise TeamError(i18n.t("team.refused.already_team"), "already_team")
    except TeamError:
        # a welcome that cannot be taken in ends the join: its entry and keys dropped (teamfix, review 7)
        if not dry_run:
            forget_joining(inv)
        raise
    lead_name = (member_of(roster, str(roster.get("lead") or "")) or {}).get("name") or ""
    if dry_run:
        return {"joined": False, "come": True, "changes": [i18n.t("team.history.joined_team", name=lead_name)],
                "dry_run": True}
    keep_key(team, int(roster.get("epoch") or 1), key)
    if not listed:
        # a synced folder's team.json, which already names this computer, is left as the lead wrote it: the
        # welcome's list may be older than it (teamfix3)
        write_team(root, {"on": True, "team": team, "member": str(welcome.get("member") or ""),
                          "route": welcome.get("route") or "relay", "folder": folder,
                          "recordings": data.get("recordings") is True, "roster": roster})
    with device_held():
        data_dev = load_device_file() or {}
        (data_dev.get("joining") or {}).pop(inv, None)
        save_device_file(data_dev)
    return {"joined": True, "changes": [i18n.t("team.history.joined_team", name=lead_name)]}


# ------------------------------------------------------------------ remove, with a new key

def remove(root: Path, member: str, dry_run: bool = False) -> dict:
    """The lead takes a member off the roster: his devices gone, epoch's key made new and sealed to every device
    left, the roster signed and sent. What he already has stays on his computer."""
    data = held_on(root)
    dev = device() or {}
    must_lead(data, dev)
    roster = json.loads(json.dumps(data.get("roster") or {}))
    m = member_of(roster, str(member)) or next(
        (x for x in roster_members(roster) if (x.get("name") or "").lower() == one_line(member).lower()), None)
    if m is None:
        raise TeamError(i18n.t("team.refused.no_member", who=one_line(member)), "no_member")
    if m["id"] == roster.get("lead"):
        raise TeamError(i18n.t("team.refused.not_the_lead"), "not_the_lead")
    changes = [i18n.t("team.history.removed", name=m.get("name") or "")]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    roster["members"] = [x for x in roster_members(roster) if x["id"] != m["id"]]
    owners = {k: v for k, v in (roster.get("owners") or {}).items() if v != m["id"]}
    roster["owners"] = owners
    if roster.get("gets_owner") == m["id"]:
        roster["gets_owner"] = roster.get("lead")
    was = rotated(str(data.get("team") or ""), roster)
    signed_out(root, data, dev, roster, under=was)
    return {"changes": changes, "dry_run": False}


# ------------------------------------------------------------------ members and computers (wtdevices, 9 November 2026)
#
# Build 8 of the design: Add a computer of mine for a member who is not the lead, Remove one computer (a lost one,
# from the member's other computer or by the lead), and Make lead. Only the lead's computer signs the list of
# people (Adam's choice 2), so a member's change to his own computers goes to the team as a `devices` message,
# signed by one of his computers, and the lead's install takes it in (`take`) and signs the list that follows: it
# accepts a change from a member for that member's own computers alone. Every removal makes the next epoch's key and
# seals it to every computer left, so a removed computer opens nothing sent after it.

def deep(obj):
    return json.loads(json.dumps(obj or {}))


def computer_label(d: dict) -> str:
    return one_line((d or {}).get("name"))[:NAME_MOST] or i18n.t("team.page.a_computer")


def tell_relay(data: dict, way, roster: dict, lead: str | None = None, root: Path | None = None) -> None:
    """The relay told which computers may send from now on, and with `lead` which computer leads, when the route
    keeps such a list (the relay's `set_devices`). A loopback or a folder keeps none, and a relay out of reach hears
    it with the next list: the new key is what keeps a removed computer out. The two refusals that do not mend by
    themselves, `lists today` and `too many removed`, are kept in sync.json under `list_refused` when `root` is
    given, for the page to say; a list the relay takes clears it."""
    setter = getattr(way, "set_devices", None)
    if setter is None:
        return
    keys = [unb64(d["sign"]) for m in roster_members(roster) for d in m.get("devices") or [] if d.get("sign")]
    try:
        setter(str(data.get("team") or ""), keys, lead)
    except Exception as exc:  # noqa: BLE001 - the relay's refusal or no connection changes nothing here
        word = str(getattr(exc, "error", "") or "")
        if root is not None and word in ("lists today", "too many removed"):
            note_list_refused(root, word)
        return
    if root is not None:
        note_list_refused(root, "")


def note_list_refused(root: Path, word: str) -> None:
    """The relay's refusal of the list of computers kept in sync.json (`list_refused`), or cleared with "". Nothing
    is written when it would change nothing, and a state that will not read is left alone."""
    import team_sync  # noqa: PLC0415 - team_sync imports this module
    try:
        state = team_sync.load_state(Path(root))
        was = (state.get("list_refused") or {}).get("word") or ""
        if was == word:
            return
        if word:
            t = datetime.now(timezone.utc)
            until = datetime(t.year, t.month, t.day, tzinfo=timezone.utc) + timedelta(days=1) if word == "lists today" else None
            state["list_refused"] = {"word": word, "until": until.isoformat(timespec="seconds") if until else ""}
        else:
            state.pop("list_refused", None)
        team_sync.save_state(Path(root), state)
    except Exception:  # noqa: BLE001 - a note that cannot be kept changes nothing
        pass


def signed_out(root: Path, data: dict, dev: dict, roster: dict, under: int | None = None,
               lead_device: str | None = None) -> dict:
    """The list numbered one higher, signed by this computer (the lead's), written to team.json and sent to the
    team, sealed under the epoch before when it brings a new key, and the relay told. Answers team.json."""
    roster["n"] = int(roster.get("n") or 0) + 1
    roster = sign_roster(dev, roster)
    after = dict(data, roster=roster)
    write_team(root, after)
    send_roster(after, dev, under=under)
    try:
        tell_relay(after, transport_for(after, dev), roster, lead_device, root=root)
    except TeamError:
        pass
    return after


def rotated(team: str, roster: dict) -> int:
    """The next epoch's key made, sealed to every computer on `roster` and kept here. Answers the epoch before."""
    was = int(roster.get("epoch") or 1)
    roster["epoch"] = was + 1
    key = secrets.token_bytes(32)
    roster["keys"] = seal_keys(key, roster)
    keep_key(team, roster["epoch"], key)
    return was


def ask_lead(data: dict, dev: dict, body: dict) -> None:
    """A change to this member's own computers sent to the team, for the lead's computer to take in and sign."""
    team = str(data.get("team") or "")
    roster = data.get("roster") or {}
    epoch = int(roster.get("epoch") or 1)
    key = project_key(team, epoch)
    if key is None:
        raise TeamError(i18n.t("team.refused.no_key"), "no_key")
    transport_for(data, dev).send(team, seal_envelope(team, epoch, key, dev, str(data.get("member") or ""),
                                                      next_seq(team), "devices", body))


def asked_now(data: dict, entry: dict) -> list[dict]:
    return [a for a in data.get("asked") or [] if isinstance(a, dict)] + [dict(entry, at=now_iso())]


def lead_name(roster: dict) -> str:
    return (member_of(roster, str(roster.get("lead") or "")) or {}).get("name") or ""


def admit_own(root: Path, data: dict, dev: dict, way, inv: str, secret: bytes, held: dict, joined: dict,
              dry_run: bool) -> dict:
    """They match on an invite of a member's own, from a computer of his that is not the lead's: the project's key
    sealed to the new computer here, the welcome carrying the list as the lead signed it, and the new computer asked
    of the lead's, whose install puts it on the list when it next takes in what has come."""
    roster = data.get("roster") or {}
    me = member_of(roster, str(data.get("member") or "")) or {}
    changes = [i18n.t("team.history.computer_asked", name=me.get("name") or "", lead=lead_name(roster))]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    team = str(data.get("team") or "")
    key = project_key(team, int(roster.get("epoch") or 1))
    if key is None:
        raise TeamError(i18n.t("team.refused.no_key"), "no_key")
    welcome = signed(dev, {"kind": "welcome", "to": joined["id"], "member": me.get("id"), "team": team,
                           "route": data.get("route") or "relay", "roster": roster, "own": True,
                           "key": b64(seal_to(joined["box"], key))})
    way.send(mailbox(inv), aead_seal(invite_key(secret), canon(welcome)))
    way.send(mailbox(inv), aead_seal(invite_key(secret), canon(signed(dev, {"kind": "closed"}))))
    held["used"] = True
    tm = held_team(team)
    tm.setdefault("invites", {})[inv] = held
    keep_team(team, tm)
    ask_lead(data, dev, {"add": [{k: joined[k] for k in ("id", "sign", "box", "name") if k in joined}]})
    write_team(root, dict(data, asked=asked_now(data, {"add": joined["id"], "name": computer_label(joined)})))
    return {"changes": changes, "dry_run": False}


def remove_computer(root: Path, computer: str, dry_run: bool = False) -> dict:
    """One computer off the list, a lost one: by the lead, any member's but the one he is on, with a new key at
    once, or by a member, another of his own, asked of the lead's computer, which makes the new key when it takes
    the asking in. A member's only computer is refused: Remove takes the member."""
    data = held_on(root)
    dev = device() or {}
    roster = deep(data.get("roster"))
    owner, d = device_on(roster, str(computer or ""))
    if d is None:
        raise TeamError(i18n.t("team.refused.no_computer"), "no_computer")
    if d["id"] == dev.get("id"):
        raise TeamError(i18n.t("team.refused.this_computer"), "this_computer")
    if len(owner.get("devices") or []) <= 1:
        raise TeamError(i18n.t("team.refused.last_computer", name=owner.get("name") or ""), "last_computer")
    me = str(data.get("member") or "")
    label = computer_label(d)
    if me == str(roster.get("lead") or "") and dev.get("id") in lead_devices(roster):
        changes = [i18n.t("team.history.computer_removed", computer=label, name=owner.get("name") or "")]
        if dry_run:
            return {"changes": changes, "dry_run": True}
        owner["devices"] = [x for x in owner.get("devices") or [] if x.get("id") != d["id"]]
        was = rotated(str(data.get("team") or ""), roster)
        signed_out(root, data, dev, roster, under=was)
        return {"changes": changes, "dry_run": False}
    if owner.get("id") != me:
        raise TeamError(i18n.t("team.refused.lead_only"), "lead_only")
    changes = [i18n.t("team.history.computer_remove_asked", computer=label, lead=lead_name(roster))]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    ask_lead(data, dev, {"remove": [d["id"]]})
    write_team(root, dict(data, asked=asked_now(data, {"remove": d["id"], "name": label})))
    return {"changes": changes, "dry_run": False}


def make_lead(root: Path, member: str, participants: list[dict] | None = None, dry_run: bool = False) -> dict:
    """The lead hands the list to another member: the list naming him lead, signed one last time by this computer,
    so every install takes it from the lead it knew, and from then on signed by his. A participant or the GETs
    board that was the lead's by default stays with the one who led, so nothing changes hands but the list."""
    data = held_on(root)
    dev = device() or {}
    must_lead(data, dev)
    roster = deep(data.get("roster"))
    m = member_of(roster, str(member)) or next(
        (x for x in roster_members(roster) if (x.get("name") or "").lower() == one_line(member).lower()), None)
    if m is None:
        raise TeamError(i18n.t("team.refused.no_member", who=one_line(member)), "no_member")
    was = str(roster.get("lead") or "")
    if m["id"] == was:
        raise TeamError(i18n.t("team.refused.lead_already", name=m.get("name") or ""), "lead_already")
    changes = [i18n.t("team.history.made_lead", name=m.get("name") or "")]
    if dry_run:
        return {"changes": changes, "dry_run": True}
    owners = dict(roster.get("owners") or {})
    for p in participants or []:
        owners.setdefault(p["folder"], owner_here(dict(data, roster=dict(roster, lead=was)), p["folder"]))
    roster["owners"] = owners
    roster["gets_owner"] = roster.get("gets_owner") or was
    roster["lead"] = m["id"]
    for x in roster_members(roster):
        x["role"] = "lead" if x["id"] == m["id"] else "member"
    signed_out(root, data, dev, roster, lead_device=((m.get("devices") or [{}])[0]).get("id"))
    return {"changes": changes, "dry_run": False}


def apply_devices(root: Path, data: dict, dev: dict, inner: dict) -> list[str]:
    """A member's change to his own computers, taken in by the lead's computer: those he adds put on the list with
    the key sealed to them, those he removes taken off with a new key, never another member's computer, never the
    one that asked and never his last. Answers the changes."""
    roster = deep(data.get("roster"))
    m = member_of(roster, str(inner.get("member") or ""))
    body = inner.get("body") if isinstance(inner.get("body"), dict) else {}
    if m is None:
        return []
    changes, gone = [], False
    team = str(data.get("team") or "")
    for d in body.get("add") or []:
        if not isinstance(d, dict) or not d.get("sign") or not d.get("box"):
            continue
        if d.get("id") != device_id(unb64(d["sign"])) or device_on(roster, d["id"])[1] is not None:
            continue
        m["devices"] = list(m.get("devices") or []) + [
            dict({k: d[k] for k in ("id", "sign", "box", "name") if k in d}, added=now_iso())]
        key = project_key(team, int(roster.get("epoch") or 1))
        if key is not None:
            roster["keys"] = dict(roster.get("keys") or {}, **{d["id"]: b64(seal_to(d["box"], key))})
        changes.append(i18n.t("team.history.computer_added", name=m.get("name") or ""))
    for gone_id in body.get("remove") or []:
        mine = [x for x in m.get("devices") or [] if x.get("id") == gone_id]
        if not mine or gone_id == inner.get("device") or len(m.get("devices") or []) <= 1:
            continue
        m["devices"] = [x for x in m["devices"] if x.get("id") != gone_id]
        gone = True
        changes.append(i18n.t("team.history.computer_removed", computer=computer_label(mine[0]),
                              name=m.get("name") or ""))
    if not changes:
        return []
    was = rotated(team, roster) if gone else None
    signed_out(root, data, dev, roster, under=was)
    return changes


def come(root: Path) -> list:
    """What has come since this build's reading last got to, fetched with no lock held, since a relay can be slow
    to answer: `take` reads it under the project's lock. Refused plainly when the route cannot be reached."""
    data = held_on(root)
    if needs_project(data):
        raise TeamError(i18n.t("team.refused.no_relay"), "no_relay")
    dev = device() or {}
    team = str(data.get("team") or "")
    way = transport_for(data, dev)
    try:
        return list(way.fetch(team, int(held_team(team).get(TAKEN) or 0)))
    except TeamError:
        raise
    except Exception:  # noqa: BLE001 - the relay's refusal, no connection, a folder not there
        raise TeamError(i18n.t("team.refused.no_connection"), "no_connection") from None


def take(root: Path, dry_run: bool = False, items: list | None = None) -> dict:
    """What has come for the list of people, taken in: a newer list the lead signed, with this computer's key for
    its epoch opened and kept, and on the lead's computer a member's change to his own computers. Every other kind
    is left to the builds that read it. A message that will not open, or from a computer not on the list, is
    dropped and noted. `items` is what `come` fetched, fetched here when left out. Answers the changes, with
    `removed` when the list no longer has this member."""
    data = held_on(root)
    dev = device() or {}
    team = str(data.get("team") or "")
    changes = []
    if items is None:
        items = come(root)
    for seq, sender, raw in items:
        if int(seq) <= int(held_team(team).get(TAKEN) or 0):
            continue
        data = read_team(root) or data
        roster = data.get("roster") or {}
        try:
            inner = open_envelope(raw, roster, project_keys(team))
        except (TeamError, ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
            if not dry_run and sender != dev.get("id"):
                note_dropped(root, getattr(exc, "code", "") or "tampered", sender)
            inner = None
        kind = (inner or {}).get("kind")
        if inner is None or inner.get("device") == dev.get("id"):
            pass
        elif kind == "roster" and int((inner.get("body") or {}).get("n") or 0) > int(roster.get("n") or 0):
            if dry_run:
                changes.append(i18n.t("team.history.list_taken"))
            else:
                try:
                    take_roster(root, inner["body"])
                    changes.append(i18n.t("team.history.list_taken"))
                except TeamError as exc:
                    note_dropped(root, exc.code, sender)
        elif kind == "devices" and str(data.get("member") or "") == str(roster.get("lead") or "") \
                and dev.get("id") in lead_devices(roster):
            changes += [i18n.t("team.history.list_taken")] if dry_run else apply_devices(root, data, dev, inner)
        elif kind == "stopped" and not dry_run:
            changes += note_stopped(root, data, dev, inner)
        if not dry_run:
            held = held_team(team)
            held[TAKEN] = max(int(held.get(TAKEN) or 0), int(seq))
            keep_team(team, held)
    data = read_team(root) or data
    roster = data.get("roster") or {}
    if not dry_run:
        asked = [a for a in data.get("asked") or [] if isinstance(a, dict)]
        left = [a for a in asked if (a.get("add") and device_on(roster, a["add"])[1] is None)
                or (a.get("remove") and device_on(roster, a["remove"])[1] is not None)]
        if left != asked:
            write_team(root, dict(data, asked=left))
    me = str(data.get("member") or "")
    return {"changes": changes, "dry_run": dry_run, "removed": bool(me) and member_of(roster, me) is None}
