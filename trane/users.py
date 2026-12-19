"""Users, sessions, invites and listened marks: the login in front of every route, and what each user marked.

One SQLite file, `data/users.sqlite` (`TRANE_USERS` moves it). Passwords are `hashlib.scrypt` hashes. A session is a
random token in an `HttpOnly` cookie; the table keeps only its SHA-256. A password is never typed into a terminal or a
chat: `add` and `invite` print a one-time link, and the user sets the password on that page.

    uv run python -m trane.users add <name>       # a new user and an invite link
    uv run python -m trane.users invite <name>    # a fresh link: the new password ends every session
    uv run python -m trane.users list
    uv run python -m trane.users rm <name>
    uv run python -m trane.users jellyfin <name> [<jellyfin user> | -]   # plays count in Jellyfin (trane-a95)

The login is on unless `TRANE_AUTH=0`. The home service on the tailnet runs with it off.
"""

import argparse
import datetime
import hashlib
import hmac
import os
import secrets
import sqlite3
import sys
import threading
import time
from pathlib import Path

from trane.content import ROOT

COOKIE = "trane_session"
SESSION_DAYS = 365
INVITE_HOURS = 24
MIN_PASSWORD = 10
# scrypt cost: 16 MB and about 50 ms a hash.
N, R, P = 2**14, 8, 1
# Five failed logins from one address in 15 minutes lock that address for 15 minutes.
MAX_FAILS, WINDOW_S = 5, 15 * 60
# A session's last_seen is written at most once an hour.
TOUCH_S = 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    salt BLOB,
    hash BLOB,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    last_seen REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS marks (
    user TEXT NOT NULL,
    kind TEXT NOT NULL,
    id TEXT NOT NULL,
    date TEXT NOT NULL,
    PRIMARY KEY (user, kind, id)
);
CREATE TABLE IF NOT EXISTS jellyfin_users (
    user TEXT PRIMARY KEY,
    jellyfin TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plays_out (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    user TEXT NOT NULL,
    jellyfin TEXT NOT NULL,
    event TEXT NOT NULL,
    path TEXT,
    item TEXT,
    position REAL NOT NULL,
    duration REAL,
    at REAL NOT NULL,
    tries INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
"""


def enabled() -> bool:
    return os.environ.get("TRANE_AUTH", "1").strip().lower() not in {"0", "off", "false", "no"}


def db_path() -> Path:
    return Path(os.environ.get("TRANE_USERS") or ROOT / "data" / "users.sqlite")


_lock = threading.Lock()


def _db() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    new = not p.exists()
    conn = sqlite3.connect(p, timeout=10)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    if new:
        os.chmod(p, 0o600)
    return conn


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)


# Users ------------------------------------------------------------------------------------------------------------

def add(name: str) -> str:
    """A new user with no password yet. Returns the invite token."""
    name = name.strip().lower()
    if not name or not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("a name is letters, digits, - and _")
    with _lock, _db() as conn:
        try:
            conn.execute("INSERT INTO users (name, created_at) VALUES (?, ?)", (name, datetime.date.today().isoformat()))
        except sqlite3.IntegrityError:
            raise ValueError(f"{name} exists: use `invite` for a new password") from None
    return invite(name)


def invite(name: str) -> str:
    """A one-time token that sets the user's password. Older invites of the user stop working."""
    token = secrets.token_urlsafe(32)
    with _lock, _db() as conn:
        row = conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()
        if row is None:
            raise ValueError(f"no user {name}")
        conn.execute("DELETE FROM invites WHERE user_id = ?", (row[0],))
        conn.execute("INSERT INTO invites VALUES (?, ?, ?)", (_digest(token), row[0], time.time() + INVITE_HOURS * 3600))
    return token


def invitee(token: str) -> str | None:
    """The name an invite is for, or None when it is unknown or expired."""
    with _db() as conn:
        row = conn.execute(
            "SELECT u.name FROM invites i JOIN users u ON u.id = i.user_id WHERE i.token = ? AND i.expires_at > ?",
            (_digest(token or ""), time.time()),
        ).fetchone()
    return row[0] if row else None


def accept(token: str, password: str) -> str:
    """Set the password from an invite. Ends every session of the user. Returns a new session token."""
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"at least {MIN_PASSWORD} characters")
    salt = os.urandom(16)
    h = _hash(password, salt)
    with _lock, _db() as conn:
        row = conn.execute("SELECT user_id FROM invites WHERE token = ? AND expires_at > ?", (_digest(token or ""), time.time())).fetchone()
        if row is None:
            raise ValueError("this link has expired or was used")
        uid = row[0]
        conn.execute("UPDATE users SET salt = ?, hash = ? WHERE id = ?", (salt, h, uid))
        conn.execute("DELETE FROM invites WHERE user_id = ?", (uid,))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
    return _open_session(uid)


def remove(name: str) -> bool:
    with _lock, _db() as conn:
        conn.execute("DELETE FROM marks WHERE user = ?", (name,))
        conn.execute("DELETE FROM jellyfin_users WHERE user = ?", (name,))
        return conn.execute("DELETE FROM users WHERE name = ?", (name,)).rowcount > 0


def listing() -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT u.name, u.created_at, u.hash IS NOT NULL, COUNT(s.token), MAX(s.last_seen) FROM users u "
            "LEFT JOIN sessions s ON s.user_id = u.id AND s.expires_at > ? GROUP BY u.id ORDER BY u.name",
            (time.time(),),
        ).fetchall()
    return [{"name": n, "created": c, "password": bool(p), "sessions": k, "last_seen": s} for n, c, p, k, s in rows]


# Login and sessions -----------------------------------------------------------------------------------------------

_fails: dict[str, list[float]] = {}
_fails_lock = threading.Lock()


def locked(ip: str) -> bool:
    now = time.time()
    with _fails_lock:
        recent = [t for t in _fails.get(ip, []) if now - t < WINDOW_S]
        _fails[ip] = recent
        return len(recent) >= MAX_FAILS


def _failed(ip: str) -> None:
    with _fails_lock:
        _fails.setdefault(ip, []).append(time.time())


def login(name: str, password: str, ip: str) -> str | None:
    """A session token, or None. A locked address gets None without a check."""
    if locked(ip):
        return None
    with _db() as conn:
        row = conn.execute("SELECT id, salt, hash FROM users WHERE name = ?", ((name or "").strip().lower(),)).fetchone()
    # An unknown name costs the same scrypt as a known one.
    salt, want = (row[1], row[2]) if row and row[2] else (b"\0" * 16, None)
    got = _hash(password or "", salt)
    if want is None or not hmac.compare_digest(got, want):
        _failed(ip)
        return None
    with _fails_lock:
        _fails.pop(ip, None)
    return _open_session(row[0])


def _open_session(uid: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    with _lock, _db() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?)", (_digest(token), uid, now, now, now + SESSION_DAYS * 86400))
    return token


# token digest -> (name, checked at). Saves a SQLite read on every audio range request.
_cache: dict[str, tuple[str, float]] = {}
CACHE_S = 60


def session_user(token: str | None) -> str | None:
    """The user a session token belongs to, or None."""
    if not token:
        return None
    d = _digest(token)
    now = time.time()
    hit = _cache.get(d)
    if hit and now - hit[1] < CACHE_S:
        return hit[0]
    with _db() as conn:
        row = conn.execute(
            "SELECT u.name, s.last_seen FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ? AND s.expires_at > ?",
            (d, now),
        ).fetchone()
        if row and now - row[1] > TOUCH_S:
            conn.execute("UPDATE sessions SET last_seen = ? WHERE token = ?", (now, d))
    if row is None:
        _cache.pop(d, None)
        return None
    _cache[d] = (row[0], now)
    return row[0]


def logout(token: str | None) -> None:
    if not token:
        return
    d = _digest(token)
    _cache.pop(d, None)
    with _lock, _db() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (d,))


# Listened marks (trane-a76) ----------------------------------------------------------------------------------------
# A mark is the user's own tap: "I listened to this". It keeps the day it was set. A mark is keyed by the user's name,
# so the home service (login off) can keep marks for a name that has no row in `users`.

# `record` is a record that only the new version holds (trane-a97, `trane/v2/marks.py`).
KINDS = ("stop", "clip", "album", "record", "path")   # path: one clip of a path of the new version (trane-a99)


def marks(user: str) -> dict:
    """{kind: {id: date}} for every kind, empty ones included."""
    out = {k: {} for k in KINDS}
    with _db() as conn:
        for kind, id_, day in conn.execute("SELECT kind, id, date FROM marks WHERE user = ? ORDER BY date, id", (user,)):
            if kind in out:
                out[kind][id_] = day
    return out


def set_mark(user: str, kind: str, id_: str, day: str | None = None) -> str:
    """Mark `id_` as listened. A mark already there keeps its first day. Returns the day."""
    if kind not in KINDS:
        raise ValueError(f"no kind {kind}")
    day = day or datetime.date.today().isoformat()
    with _lock, _db() as conn:
        conn.execute("INSERT OR IGNORE INTO marks VALUES (?, ?, ?, ?)", (user, kind, id_, day))
        return conn.execute("SELECT date FROM marks WHERE user = ? AND kind = ? AND id = ?", (user, kind, id_)).fetchone()[0]


def clear_mark(user: str, kind: str, id_: str) -> bool:
    with _lock, _db() as conn:
        return conn.execute("DELETE FROM marks WHERE user = ? AND kind = ? AND id = ?", (user, kind, id_)).rowcount > 0


# Jellyfin (trane-a95) ---------------------------------------------------------------------------------------------
# A trane user mapped to a Jellyfin user reports the plays of full tracks. The events wait in `plays_out` until the
# home process accepts them (`trane/homelink.py`), so they survive a home outage.

EVENTS = ("start", "progress", "stop")


def jellyfin_user(user: str | None) -> str | None:
    """The Jellyfin user (a name or an id) of a trane user, or None."""
    if not user:
        return None
    with _db() as conn:
        row = conn.execute("SELECT jellyfin FROM jellyfin_users WHERE user = ?", (user,)).fetchone()
    return row[0] if row else None


def set_jellyfin_user(user: str, jellyfin: str | None) -> None:
    with _lock, _db() as conn:
        if jellyfin:
            conn.execute("INSERT OR REPLACE INTO jellyfin_users VALUES (?, ?)", (user, jellyfin))
        else:
            conn.execute("DELETE FROM jellyfin_users WHERE user = ?", (user,))


def queue_play(user: str, jellyfin: str, event: str, position: float, duration: float | None,
               path: str | None = None, item: str | None = None, at: float | None = None) -> int:
    if event not in EVENTS:
        raise ValueError(f"no event {event}")
    if not path and not item:
        raise ValueError("a play needs a path or an item")
    with _lock, _db() as conn:
        return conn.execute(
            "INSERT INTO plays_out (uid, user, jellyfin, event, path, item, position, duration, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            # The uid, not the id, names the event at home: an id comes back once the queue empties.
            (secrets.token_hex(12), user, jellyfin, event, path, item, position, duration, at or time.time()),
        ).lastrowid


def pending_plays(limit: int = 200) -> list[dict]:
    with _db() as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute("SELECT * FROM plays_out ORDER BY id LIMIT ?", (limit,))]


def drop_plays(ids: list[int]) -> None:
    if not ids:
        return
    with _lock, _db() as conn:
        conn.execute(f"DELETE FROM plays_out WHERE id IN ({', '.join('?' for _ in ids)})", ids)


def play_failed(ids: list[int], error: str) -> None:
    if not ids:
        return
    with _lock, _db() as conn:
        conn.execute(f"UPDATE plays_out SET tries = tries + 1, error = ? WHERE id IN ({', '.join('?' for _ in ids)})",
                     [error[:500], *ids])


# CLI --------------------------------------------------------------------------------------------------------------

def _link(token: str) -> str:
    base = os.environ.get("TRANE_URL", "http://localhost:7070").rstrip("/")
    return f"{base}/login?invite={token}"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="trane.users", description="Trane users. A password is set from a one-time link.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("add", "invite", "rm"):
        sub.add_parser(cmd).add_argument("name")
    sub.add_parser("list")
    jf = sub.add_parser("jellyfin", help="map a user to a Jellyfin user, so the plays count there")
    jf.add_argument("name")
    jf.add_argument("jellyfin", nargs="?", help="the Jellyfin user name or id; leave out to show, '-' to remove")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "add":
            print(f"{args.name} added. Open within {INVITE_HOURS} h, once, to set the password:\n{_link(add(args.name))}")
        elif args.cmd == "invite":
            print(f"Open within {INVITE_HOURS} h, once, to set a new password:\n{_link(invite(args.name))}")
        elif args.cmd == "jellyfin":
            if args.jellyfin:
                set_jellyfin_user(args.name, None if args.jellyfin == "-" else args.jellyfin)
            print(f"{args.name} -> {jellyfin_user(args.name) or 'no Jellyfin user'}")
        elif args.cmd == "rm":
            print("removed" if remove(args.name) else f"no user {args.name}")
            sys.exit(0)
        else:
            for u in listing():
                seen = datetime.datetime.fromtimestamp(u["last_seen"]).isoformat(timespec="minutes") if u["last_seen"] else "never"
                print(f"{u['name']:<16} since {u['created']}  password {'set' if u['password'] else 'NOT SET'}  "
                      f"sessions {u['sessions']}  last seen {seen}")
    except ValueError as e:
        print(e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
