"""The job row of an ingest (`jobs` in the store) and its folder `data/v2/ingest/<job>/`.

The folder holds the ledger of the job (`ledger.jsonl`: one line per paid call of a model), the reading of the pack
(`read.json`), the texts as the writer returned them (`texts.json`) and the stems from the machine with the graphics
card (`stems/`). The ledger of the hearing stage is the shared `data/evidence/hearing-ledger.jsonl`: the job counts
its own lines there by the keys of its tracks.
"""

import datetime
import json
from pathlib import Path

from trane.v2 import ledger as ledger_mod
from trane.v2 import store

LOG_LINES = 600   # the log keeps its newest lines


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def root() -> Path:
    return store.DIR / "ingest"


def folder(job_id: int) -> Path:
    return root() / str(job_id)


def ledger(job_id: int) -> Path:
    return folder(job_id) / "ledger.jsonl"


def create(album: str, folder_name: str, title: str = "", artist: str = "", seed: str = "", user: str = "",
           request: int | None = None, limit: float = 3.0, db=None) -> int:
    with store.writer(db) as conn:
        return conn.execute(
            "INSERT INTO jobs (request, album, folder, title, artist, seed, user, limit_usd) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (request, album, folder_name, title, artist, seed, user, limit)).lastrowid


def get(job_id: int, db=None) -> dict | None:
    conn = store.reader(db)
    try:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    finally:
        conn.close()
    return view(row) if row else None


def view(row) -> dict:
    out = dict(row)
    for k in ("done", "costs", "result"):
        out[k] = json.loads(out[k])
    return out


def all_jobs(db=None) -> list:
    conn = store.reader(db)
    try:
        return [view(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id")]
    finally:
        conn.close()


def update(job_id: int, db=None, **fields) -> None:
    for k in ("done", "costs", "result"):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k], ensure_ascii=False)
    fields["updated_at"] = now()
    sets = ", ".join(f"{k} = ?" for k in fields)
    with store.writer(db) as conn:
        conn.execute(f"UPDATE jobs SET {sets} WHERE id = ?", (*fields.values(), job_id))


def log_file(job_id: int) -> Path:
    return folder(job_id) / "log.txt"


def log(job_id: int, line: str, db=None, echo=print) -> None:
    """One line in the log of the job, with the time. The log is a file of the job folder: a stage logs while it
    holds the writer of the store (the connection engine does), so the log never takes the store lock.
    `sync_log` copies its newest lines into the job row between two stages."""
    stamped = f"{now()} {line}"
    if echo:
        echo(f"job {job_id}: {line}", flush=True)
    f = log_file(job_id)
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a") as out:
        out.write(stamped.replace("\n", " ") + "\n")


def log_lines(job_id: int, n: int = LOG_LINES) -> list:
    f = log_file(job_id)
    return f.read_text().splitlines()[-n:] if f.exists() else []


def sync_log(job_id: int, db=None) -> None:
    update(job_id, db=db, log="\n".join(log_lines(job_id)))


def own_spend(job_id: int) -> float:
    """USD of the calls in the job's own ledger."""
    return round(sum(r.get("usd", 0.0) for r in ledger_mod.rows(ledger(job_id))), 6)


def hearing_spend(tracks: list) -> float:
    """USD of the hearing calls of these track keys in the shared hearing ledger."""
    from trane.evidence import hearing

    keys = set(tracks)
    return round(sum(r.get("usd", 0.0) for r in ledger_mod.rows(hearing.ledger_path()) if r.get("record") in keys), 6)


def summary(j: dict) -> dict:
    """What the status routes show: the stage, the stages done, the time so far, the cost so far, the last lines."""
    start = j["started_at"] or j["created_at"]
    end = j["finished_at"] or now()
    secs = (datetime.datetime.fromisoformat(end.replace("Z", "+00:00"))
            - datetime.datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds()
    return {"id": j["id"], "record": j["record"], "status": j["status"], "stage": j["stage"], "done": j["done"],
            "seconds": round(max(secs, 0)), "cost_usd": round(j["cost_usd"], 4), "costs": j["costs"], "limit_usd": j["limit_usd"],
            "error": j["error"], "log": log_lines(j["id"], 12) or j["log"].splitlines()[-12:], "failed_texts": len(j["result"].get("failed_texts", [])),
            "separator": j["result"].get("separator")}
