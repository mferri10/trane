"""The runner of the ingest jobs: one worker, run by the user unit `trane-ingest` at home.

It takes each queued request of `data/home.sqlite` (`ingest_requests`, written by `POST /trane-home/ingest`), opens a
job for it and writes the job id back on the request. Then it runs the jobs in order of their id, one stage at a
time (`stages.STAGES`):

- a stage that raises `Wait` hands the worker back; the job is `waiting` and comes again at its time;
- a stage that raises `OverLimit` stops the job (`stopped`): the next paid call would pass the limit of the job;
- a stage that meets an OpenAI account with no credit stops the job too: `resume` goes on after a top-up;
- a stage that raises `Refused` fails the job at once (an album the store holds, a folder with no audio);
- any other failure runs the stage again after `settings.RETRY`, up to `settings.TRIES` runs; then the job is
  `failed`, and `resume` runs it again from that stage.
"""

import argparse
import json
import signal
import sqlite3
import sys
import threading
import time
import traceback

from trane.v2 import store
from trane.v2.ingest import job as J
from trane.v2.ingest import settings as S
from trane.v2.ingest import stages as ST
from trane.v2.openai_batch import OutOfCredit


def home_db():
    from trane import home

    return home.db_path()


def take_requests(db=None, home=None, echo=print) -> list:
    """A job for every queued request that has none. Returns the new job ids."""
    from trane import home as H

    path = home or home_db()
    if not path.exists():
        return []
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(H.SCHEMA)
        rows = conn.execute("SELECT * FROM ingest_requests WHERE job IS NULL AND status = 'queued' ORDER BY id").fetchall()
        made = []
        for r in rows:
            jid = J.create(r["album"], r["folder"] or "", r["title"], r["artist"], r["seed"], r["user"], request=r["id"],
                           limit=S.limit_usd(), db=db)
            conn.execute("UPDATE ingest_requests SET job = ?, status = 'taken' WHERE id = ?", (str(jid), r["id"]))
            conn.commit()
            if not r["folder"]:
                J.update(jid, db=db, status="failed", error="the request names no album folder under the music root")
            echo(f"request {r['id']} → job {jid}: {r['artist']} — {r['title']}", flush=True)
            made.append(jid)
        return made
    finally:
        conn.close()


def runnable(db=None, now: float | None = None) -> dict | None:
    """The next job to run: a queued one, or a waiting one whose time has come; the oldest first."""
    now = time.time() if now is None else now
    for j in J.all_jobs(db):
        if j["result"].get("batch"):   # a bulk run moves its own jobs (trane.v2.ingest.batch)
            continue
        if j["status"] == "queued" or (j["status"] == "waiting" and j["result"].get("wake_at", 0) <= now):
            return j
    return None


def run_job(j: dict, db=None, stages=None, echo=print, until: str | None = None) -> str:
    """Run the stages of one job that are not done yet. Returns the status it ends in. `until` holds the job after
    that stage."""
    stages = stages if stages is not None else ST.STAGES
    jid = j["id"]
    fields = {"status": "running", "error": ""}
    if not j["started_at"]:
        fields["started_at"] = J.now()
    J.update(jid, db=db, **fields)
    j = J.get(jid, db)
    ctx = ST.Ctx(j, db=db, echo=echo)
    for name, fn in stages:
        if name in j["done"]:
            continue
        J.update(jid, db=db, stage=name)
        ctx.log(f"{name} …")
        t0, before = time.time(), (ctx.spent() if j["record"] else 0.0)
        try:
            fn(ctx)
        except ST.Wait as w:
            ctx.result(wake_at=w.until)
            ctx.log(f"{name}: waiting: {w}")
            J.update(jid, db=db, status="waiting", error=str(w))
            J.sync_log(jid, db)
            return "waiting"
        except ST.OverLimit as e:
            return _end(ctx, name, before, "stopped", f"stopped at the spend limit: {e}")
        except OutOfCredit as e:
            return _end(ctx, name, before, "stopped", f"paused: the OpenAI account cannot pay: {e}")
        except ST.Refused as e:
            return _end(ctx, name, before, "failed", f"refused: {e}")
        except Exception as e:
            ctx.log("".join(traceback.format_exception(e)).strip().splitlines()[-1])
            tries = ctx.job["result"].get("tries", {})
            tries[name] = tries.get(name, 0) + 1
            ctx.result(tries=tries)
            if tries[name] < S.TRIES:
                _cost(ctx, name, before)
                ctx.result(wake_at=time.time() + S.RETRY)
                J.update(jid, db=db, status="waiting", error=f"{name} failed (run {tries[name]} of {S.TRIES}): {e}"[:600])
                J.sync_log(jid, db)
                return "waiting"
            return _end(ctx, name, before, "failed", f"{name} failed {tries[name]} times: {e}"[:600])
        _cost(ctx, name, before)
        j = J.get(jid, db)
        done = j["done"] + [name]
        J.update(jid, db=db, done=done)
        ctx.job = J.get(jid, db)
        j = ctx.job
        ctx.log(f"{name} done in {time.time() - t0:.0f} s; {j['cost_usd']:.3f} USD so far")
        J.sync_log(jid, db)
        left = [n for n, _ in stages if n not in j["done"]]
        if until == name and left:
            # A run held by hand (`once --until`): `resume` goes on from the next stage.
            J.update(jid, db=db, status="stopped", stage=left[0], error=f"held by hand before {left[0]}")
            ctx.log(f"held before {left[0]}: resume runs the rest")
            J.sync_log(jid, db)
            return "stopped"
    J.update(jid, db=db, status="done", stage="", finished_at=J.now())
    ctx.log(f"done: {ctx.job['record']}, {J.get(jid, db)['cost_usd']:.3f} USD")
    J.sync_log(jid, db)
    return "done"


def _cost(ctx: ST.Ctx, stage: str, before: float) -> None:
    if not ctx.job["record"]:
        return
    j = J.get(ctx.id, ctx.db)
    spent = ctx.spent()
    costs = j["costs"]
    costs[stage] = round(costs.get(stage, 0.0) + spent - before, 6)
    J.update(ctx.id, db=ctx.db, costs=costs, cost_usd=spent)
    ctx.job["costs"], ctx.job["cost_usd"] = costs, spent


def _end(ctx: ST.Ctx, stage: str, before: float, status: str, error: str) -> str:
    _cost(ctx, stage, before)
    ctx.log(error)
    J.update(ctx.id, db=ctx.db, status=status, error=error[:600], finished_at=J.now())
    J.sync_log(ctx.id, ctx.db)
    return status


def once(db=None, home=None, echo=print, stages=None, until: str | None = None) -> int:
    """Take the requests and run every runnable job. Returns how many job runs it made."""
    n = 0
    take_requests(db, home, echo)
    while (j := runnable(db)) is not None:
        run_job(j, db, stages, echo, until)
        n += 1
        take_requests(db, home, echo)
    return n


def serve(db=None, echo=print) -> None:
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    with store.writer(db):   # migrate first
        pass
    # A job that was running when the worker died runs again from its stage.
    for j in J.all_jobs(db):
        if j["status"] == "running" and not j["result"].get("batch"):
            J.update(j["id"], db=db, status="queued")
            J.log(j["id"], f"the worker restarted during {j['stage']}: the stage runs again", db=db, echo=echo)
    echo("trane-ingest: ready", flush=True)
    while not stop.is_set():
        try:
            once(db, echo=echo)
        except Exception:
            echo(traceback.format_exc(), flush=True)
        stop.wait(S.POLL)


def resume(job_id: int, from_stage: str | None = None, db=None) -> dict:
    j = J.get(job_id, db)
    if j is None:
        raise SystemExit(f"no job {job_id}")
    done = j["done"]
    if from_stage:
        names = [n for n, _ in ST.STAGES]
        if from_stage not in names:
            raise SystemExit(f"no stage {from_stage}: one of {', '.join(names)}")
        done = [d for d in done if names.index(d) < names.index(from_stage)]
    result = j["result"]
    result.pop("tries", None)
    result.pop("wake_at", None)
    J.update(job_id, db=db, status="queued", done=done, error="", finished_at=None, result=result)
    J.log(job_id, f"resumed{f' from {from_stage}' if from_stage else ''}", db=db, echo=None)
    return J.get(job_id, db)


# The stages that a redo of the stems runs again: the stems and what reads them. The hearing, the literature and the
# texts stay: they do not read the stems. `features`, `embed`, the lanes and the notes go stale with the stems.
RESTEM = ("stems", "evidence", "tags", "connect", "build", "push")


def restem(job_id: int, db=None) -> dict:
    """Run the stems of a done job again on the machine with the graphics card, and what reads them."""
    j = J.get(job_id, db)
    if j is None or j["status"] != "done":
        raise SystemExit(f"job {job_id} is not done")
    result = j["result"] | {"restem": True}
    result.pop("tries", None)
    J.update(job_id, db=db, status="queued", done=[d for d in j["done"] if d not in RESTEM], error="", finished_at=None,
             result=result)
    J.log(job_id, "restem: the stems run again on the graphics card", db=db, echo=None)
    return J.get(job_id, db)


def add(folder: str, seed: str = "", album: str = "", db=None) -> int:
    """A job by hand: an album folder under the music root (and its Jellyfin album id, when known)."""
    from trane import content, jellyfin

    title, artist = "", ""
    client = jellyfin.Client()
    if album and client.configured():
        a = client.album(album) or {}
        title, artist, folder = a.get("title", ""), a.get("artist", ""), a.get("folder") or folder
    if not (content.MUSIC_ROOT / folder).is_dir():
        raise SystemExit(f"no folder {folder} under {content.MUSIC_ROOT}")
    if not title:
        m = folder.split("__")
        artist, title = (m[0].replace("_", " "), m[-1].replace("_", " ")) if len(m) == 3 else ("", folder.replace("_", " "))
    return J.create(album, folder, title, artist, seed, "marco", limit=S.limit_usd(), db=db)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="trane.v2.ingest", description="The ingest jobs of the new version.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="the service: take requests, run jobs, forever")
    o = sub.add_parser("once", help="take the requests, run every runnable job, stop")
    o.add_argument("--until", help="hold each job after this stage (resume runs the rest)")
    a = sub.add_parser("add", help="a job by hand")
    a.add_argument("folder", help="the album folder under the music root")
    a.add_argument("--seed", default="")
    a.add_argument("--album", default="", help="the Jellyfin album id")
    s = sub.add_parser("status")
    s.add_argument("job", nargs="?", type=int)
    rs = sub.add_parser("restem", help="the stems of done jobs again on the graphics card")
    rs.add_argument("jobs", nargs="*", type=int, help="default: every done job whose record took Demucs")
    from trane.v2.ingest import batch

    batch.parser(sub.add_parser("batch", help="many records in one run (trane-a100)"))
    r = sub.add_parser("resume")
    r.add_argument("job", type=int)
    r.add_argument("--from", dest="from_stage")
    args = ap.parse_args(argv)
    if args.cmd == "run":
        serve()
    elif args.cmd == "batch":
        batch.main(args)
    elif args.cmd == "once":
        names = [n for n, _ in ST.STAGES]
        if args.until and args.until not in names:
            sys.exit(f"no stage {args.until}: one of {', '.join(names)}")
        print(f"{once(until=args.until)} job run(s)")
    elif args.cmd == "add":
        print(f"job {add(args.folder, args.seed, args.album)}")
    elif args.cmd == "restem":
        ids = args.jobs or [j["id"] for j in J.all_jobs() if j["status"] == "done" and j["result"].get("redo_stems")]
        for i in ids:
            restem(i)
            print(f"job {i}: queued for new stems")
        if not ids:
            print("no record waits for new stems")
    elif args.cmd == "resume":
        j = resume(args.job, args.from_stage)
        print(f"job {j['id']}: queued; done {', '.join(j['done']) or 'nothing'}")
    elif args.job:
        j = J.get(args.job)
        if j is None:
            sys.exit(f"no job {args.job}")
        print(json.dumps({k: v for k, v in j.items() if k != "log"}, indent=1, ensure_ascii=False))
        print("\n".join(J.log_lines(j["id"])) or j["log"])
    else:
        for j in J.all_jobs():
            print(f"{j['id']:4} {j['status']:8} {j['stage'] or '-':9} {j['cost_usd']:7.3f} USD  {j['record'] or j['folder']}")
