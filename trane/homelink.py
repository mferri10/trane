"""The link from a trane server to the home process (`trane/home.py`), trane-a95.

The cloud host and the home service on the tailnet both reach home this way: the cloud host through one Funnel path
on jellyfin, the home service on loopback. Every call carries the shared token.

    TRANE_HOME_TOKEN   the shared token; with none, the link is off and plays stay in the queue
    TRANE_HOME_URL     the home process with its prefix; `http://127.0.0.1:7071/trane-home` by default
    TRANE_SOURCE       the name of this server in the home log, `cloud` or `home`; the host name by default

The forwarder sends the play queue (`users.plays_out`) home in order. Home answers with the ids it stored; only those
leave the queue. A failure waits 30 s, then doubles up to 10 minutes. Each event carries a random uid; home drops a
uid it has seen from the same source, so a lost answer never counts a play twice.
"""

import asyncio
import json
import logging
import socket
import urllib.error
import urllib.parse
import urllib.request

from starlette.concurrency import run_in_threadpool

from trane import users
from trane.jellyfin import setting

LOCAL = "http://127.0.0.1:7071/trane-home"
log = logging.getLogger("trane.homelink")


class HomeError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def token() -> str:
    return setting("TRANE_HOME_TOKEN")


def base() -> str:
    return (setting("TRANE_HOME_URL") or LOCAL).rstrip("/")


def source() -> str:
    return setting("TRANE_SOURCE") or socket.gethostname()


def call(method: str, path: str, params: dict | None = None, body=None, timeout: float = 20):
    """One call to home. Returns the JSON answer. Raises HomeError with the status to pass on."""
    if not token():
        raise HomeError("the home link is off: no TRANE_HOME_TOKEN", 503)
    q = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
    url = f"{base()}{path}" + (f"?{q}" if q else "")
    headers = {"Authorization": f"Bearer {token()}", "X-Trane-Source": source(), "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode("utf-8", "replace")
        raise HomeError(f"home answered {e.code}: {detail}", e.code if e.code < 500 else 502) from None
    except OSError as e:
        raise HomeError(f"home is not reachable: {e}", 504) from None
    return json.loads(raw) if raw else None


def flush() -> int:
    """Send the queue home, in batches, until it is empty or a call fails. Returns the number sent."""
    sent = 0
    while True:
        batch = users.pending_plays()
        if not batch:
            return sent
        events = [{k: p[k] for k in ("id", "uid", "user", "jellyfin", "event", "path", "item", "position", "duration", "at")}
                  for p in batch]
        try:
            res = call("POST", "/plays", body={"events": events})
        except HomeError as e:
            users.play_failed([p["id"] for p in batch], str(e))
            raise
        ok = [p["id"] for p in batch if p["uid"] in set((res or {}).get("stored", []))]
        users.drop_plays(ok)
        sent += len(ok)
        if len(ok) < len(batch):
            # Home refused some: keep them for the next round, and stop here so the order holds.
            users.play_failed([p["id"] for p in batch if p["id"] not in ok], "refused by home")
            return sent


class Forwarder:
    """A background task of the server: wakes on a new play or every minute, and sends the queue home."""

    def __init__(self):
        self.wake = asyncio.Event()
        self.task: asyncio.Task | None = None

    def poke(self) -> None:
        self.wake.set()

    async def run(self) -> None:
        pause = 30.0
        while True:
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=60)
            except asyncio.TimeoutError:
                pass
            self.wake.clear()
            if not token():
                continue
            try:
                await run_in_threadpool(flush)
                pause = 30.0
            except HomeError as e:
                log.warning("plays wait in the queue: %s", e)
                await asyncio.sleep(pause)
                pause = min(pause * 2, 600.0)
            except Exception:  # noqa: BLE001 - the forwarder must outlive a bad row
                log.exception("the forwarder failed a round")
                await asyncio.sleep(pause)

    def start(self) -> None:
        self.task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass


FORWARDER = Forwarder()
