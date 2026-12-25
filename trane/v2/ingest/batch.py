"""Many records in one run: the canon through the pipeline (trane-a100).

    uv run python -m trane.v2.ingest batch start <list.yaml> --name N --budget USD [--folders FILE]
    uv run python -m trane.v2.ingest batch add   --name N [--folders FILE]      records whose audio came later
    uv run python -m trane.v2.ingest batch run   --name N                       every stage up to the hold
    uv run python -m trane.v2.ingest batch go    --name N [--until STAGE]       after the hold: the rest, once for all
    uv run python -m trane.v2.ingest batch panels --name N --only TAG…           a trial of some panels; nothing is stored
    uv run python -m trane.v2.ingest batch report --name N

A batch is a set of jobs of the store with the mark `result.batch`: the unit `trane-ingest` leaves them alone. The state
of a batch is its own folder `data/v2/ingest/batch-<name>/`: `state.json`, `ledger.jsonl` (the calls that belong to no
single record), `replies/` (the answers of the writer) and `tags/` (the packs of the tags).

**The first half** runs the stages of `stages.STAGES` up to HOLD, each step of a job in a process of its own. A stage
belongs to a lane, and a lane has a width: the graphics card takes one record at a time, the processor three. A stage
with no lane here runs in the lane `library`, alone. A failed stage runs again (`settings.TRIES`); then its job waits
for `resume`, and the others go on.

**The hold.** After HOLD a session reads the new literature for claims (`trane.v2.claims`). `go` first builds the packs
again with those claims, from the readings that are kept.

**The second half** takes the stages after HOLD in their order. A stage in WHOLE has a form for the whole batch: the
engine, the paths, the build and the push run once, the texts and the panels go to the writer as batches at half the
price (`trane.v2.openai_batch`). Any other stage runs per job. `curate` is off in a batch: a session curates.

Money: `--budget` bounds what the batch spends (`spent`). The writer and the packs of the tags run on OpenAI's own key as
batches. When the credit of that account runs out, the run stops and keeps every answer (Marco, pre-brief 2026-12-24).
"""

import argparse
import collections
import concurrent.futures
import datetime
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from trane import content
from trane.v2 import claim_sets, provider, store
from trane.v2 import ledger as ledger_mod
from trane.v2.ingest import job as J
from trane.v2.ingest import runner as R
from trane.v2.ingest import settings as S
from trane.v2.ingest import stages as ST

HOLD = "tags"
LANES = {"resolve": ("musicbrainz", 1), "stems": ("card", 1), "evidence": ("processor", 3), "harvest": ("library", 1),
         "pack": ("reader", 3), "tags": ("library", 1)}
JOB_LIMIT = 15.0        # USD: a box set of ten hours costs about 6 for the hearing alone
SHARES = {"connect": 12.0, "paths": 6.0}   # USD at most, for the whole batch
TAG_JOBS = 6
# The reader of the tag packs. On twelve tunes it found as many independent sources as DeepSeek (270 against 274), with no
# call cut off, at about 0.03 USD a pack; gpt-6-luna found half the claims (trane-a100, 2026-12-25).
TAG_READER = "openai/gpt-6.1-terra"


def folder(name: str) -> Path:
    return J.root() / f"batch-{name}"


def load(name: str) -> dict:
    f = folder(name) / "state.json"
    if not f.exists():
        raise SystemExit(f"no batch {name}")
    return json.loads(f.read_text())


def save(state: dict) -> None:
    f = folder(state["name"]) / "state.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n")
    tmp.replace(f)


def jobs(name: str, db=None) -> list:
    return [j for j in J.all_jobs(db) if j["result"].get("batch") == name]


def say(name: str):
    out = folder(name) / "log.txt"

    def log(line, flush=True):
        text = f"{J.now()} {line}"
        print(text, flush=True)
        with open(out, "a") as f:
            f.write(text + "\n")
    return log


# ---------------- which records, and where their audio is ----------------


def folders_from(file: Path | None) -> dict:
    """{release group id: folder name} from kay's list of what it filed (one JSON object per line: `mbid`, `status`,
    `library_dir`), or from a YAML map."""
    if file is None:
        return {}
    if file.suffix != ".jsonl":
        import yaml

        return dict(yaml.safe_load(file.read_text()) or {})
    out = {}
    for line in file.read_text().splitlines():
        r = json.loads(line) if line.strip() else {}
        if r.get("status") == "filed" and r.get("library_dir"):
            out[r["mbid"]] = str(Path(r["library_dir"]).relative_to(content.MUSIC_ROOT))
    return out


def shelf_guess(entry: dict, names: list) -> str | None:
    """The one folder `Artist__Year__Title` whose title is the title of the record and whose artist shares its last name."""
    from trane.v2 import musicbrainz as mb

    hits = []
    for n in names:
        part = n.split("__")
        if len(part) == 3 and mb.norm(part[2].replace("_", " ")) == mb.norm(entry["title"]) \
                and mb.norm(part[0].replace("_", " ")).split()[-1:] == mb.norm(entry["artist"]).split()[-1:]:
            hits.append(n)
    return hits[0] if len(hits) == 1 else None


def jellyfin_album(where: str, title: str) -> str:
    """The Jellyfin id of the album in this folder: the record page plays through it. Empty when Jellyfin does not know it."""
    from trane import jellyfin

    client = jellyfin.Client()
    if not client.configured():
        return ""
    names = [title, where.split("__")[-1].replace("_", " "), *where.split("__")[:1]]
    for words in names:
        for a in client.search(words.replace("_", " ")):
            if a.get("folder") == where:
                return a["id"]
    return ""


def enlist(state: dict, known: dict, db=None, log=print, find_album=jellyfin_album) -> dict:
    """A job for each record of the list that has none in this batch: a record of the store with no essay starts at the
    first stage it lacks; a new one needs its audio folder."""
    from trane.evidence import core
    from trane.evidence import stages as _registered  # noqa: F401  (registers the stages)
    from trane.v2 import import_legacy as IL

    have = {j["result"].get("entry") for j in jobs(state["name"], db)}
    conn = store.reader(db)
    try:
        recs = {r["id"]: dict(r) for r in conn.execute("SELECT id, folder, mb_release_group, jellyfin_id FROM records")}
        written = {r[0] for r in conn.execute("SELECT record FROM texts WHERE kind = 'essay'")}
    finally:
        conn.close()
    by_group = {r["mb_release_group"]: r for r in recs.values() if r["mb_release_group"]}
    names = sorted(p.name for p in content.MUSIC_ROOT.iterdir() if p.is_dir())
    counts, made = collections.Counter(), []
    state["missing"] = []
    for e in sorted(state["entries"], key=lambda e: not (e["id"] in recs or e["mbid"] in by_group)):
        if e["id"] in have:
            counts["in the batch already"] += 1
            continue
        rec = recs.get(e["id"]) or by_group.get(e["mbid"])
        if rec and rec["id"] in written:
            counts["written already"] += 1
            continue
        where = rec["folder"] if rec else known.get(e["mbid"]) or shelf_guess(e, names)
        if not where or not (content.MUSIC_ROOT / where).is_dir() or not IL.shelf_tracks(content.MUSIC_ROOT / where):
            state["missing"].append(e["id"])
            continue
        done = []
        if rec:
            done = ["resolve"]
            tracks = core.select_store([rec["id"]])
            whole = [n for n, s in core.STAGES.items() if n in ("beats", "curves", "lanes", "levels", "notes", "hearing", "features", "embed")]
            if tracks and all(core.fresh(t, n, core.manifest(t)) for t in tracks for n in whole):
                done += ["stems", "evidence"]
            else:
                log(f"{rec['id']}: its evidence is not complete: the stems and the evidence stages look at it")
        album = rec["jellyfin_id"] or "" if rec else find_album(where, e["title"])
        if not album and not rec:
            log(f"{e['id']}: Jellyfin does not list {where}: its tracks get no Jellyfin item")
        jid = J.create(album, where, e["title"], e["artist"], "", f"batch:{state['name']}", limit=JOB_LIMIT, db=db)
        J.update(jid, db=db, status="stopped", done=done, result={"batch": state["name"], "entry": e["id"]},
                 **({"record": rec["id"]} if rec else {}))
        counts["of the store" if rec else "new"] += 1
        made.append(jid)
    save(state)
    log(f"{len(made)} jobs; {dict(counts)}; {len(state['missing'])} with no audio: {', '.join(state['missing'])}")
    return {"made": made} | counts


# ---------------- money ----------------


def by_route(ledger: Path) -> collections.Counter:
    """USD of a ledger by account: `openai` (OpenAI's own key) and `openrouter`."""
    out = collections.Counter()
    for r in ledger_mod.rows(ledger):
        out[account(r)] += r.get("usd", 0.0)
    return out


def account(row: dict) -> str:
    return "openai" if str(row.get("model", "")).startswith(provider.PREFIX) else "openrouter"


def cost_of(j: dict) -> collections.Counter:
    """USD of one job by route. The hearing counts when this job made it: a legacy record was heard before."""
    out = by_route(J.ledger(j["id"]))
    if usd := j["costs"].get("evidence", 0.0):   # the hearing lines stay in one ledger for all records
        from trane.evidence import hearing

        lines = [r for r in ledger_mod.rows(hearing.ledger_path()) if str(r.get("record", "")).startswith(f"{j['record']}/")]
        out[account(lines[-1]) if lines else "openrouter"] += usd
    return out


def spent(name: str, db=None) -> float:
    """USD that the budget of the batch bounds: the calls of its jobs and of its own ledger. With TRANE_MODELS=openai
    that is every call; with `openrouter`, the calls on OpenRouter (the credit of the OpenAI account bounds the writer)."""
    got = by_route(folder(name) / "ledger.jsonl")
    for j in jobs(name, db):
        got += cost_of(j)
    return round(sum(got.values()) if provider.name() == "openai" else got["openrouter"], 4)


# ---------------- the first half ----------------


def step(job_id: int, stage: str, db=None) -> str:
    """One stage of one job, in this process."""
    j = J.get(job_id, db)
    return R.run_job(j, db, until=stage)


def _spawn(job_id: int, stage: str, name: str) -> None:
    env = os.environ | {"TRANE_INGEST_CURATE": "0"}
    out = folder(name) / "steps.txt"
    with open(out, "a") as f:
        subprocess.run([sys.executable, "-m", "trane.v2.ingest", "batch", "step", "--job", str(job_id), "--stage", stage], cwd=content.ROOT,
                       env=env, stdout=f, stderr=subprocess.STDOUT, check=False)


def first_half(name: str, db=None, spawn=None, log=None, stages=None) -> dict:
    """Every job through the stages up to HOLD. The jobs move on their own; the lanes keep the order."""
    state, spawn, log = load(name), spawn or _spawn, log or say(name)
    names = [n for n, _ in (stages or ST.STAGES)]
    names = names[:names.index(HOLD) + 1]
    mine = jobs(name, db)
    lane = {n: LANES.get(n, ("library", 1)) for n in names}
    pools = {l: concurrent.futures.ThreadPoolExecutor(w, thread_name_prefix=l) for l, w in lane.values()}
    over = threading.Event()
    ended = collections.Counter()
    left = [len(mine)]
    lock, finished = threading.Lock(), threading.Event()

    def close(jid, how):
        with lock:
            ended[how] += 1
            left[0] -= 1
            log(f"job {jid} ({J.get(jid, db)['record'] or J.get(jid, db)['title']}): {how}; {left[0]} left; {spent(name, db):.2f} of {state['budget']:.2f} USD")
            if not left[0]:
                finished.set()

    def move(jid):
        todo = [n for n in names if n not in J.get(jid, db)["done"]]
        if not todo:
            return close(jid, "at the hold")
        pools[lane[todo[0]][0]].submit(guarded, jid, todo[0])

    def guarded(jid, stage):
        try:
            run(jid, stage)
        except Exception as e:  # noqa: BLE001: one job must not stop the lane
            log(f"job {jid}: {stage}: {type(e).__name__}: {e}")
            close(jid, "failed")

    def run(jid, stage):
        if over.is_set() or spent(name, db) >= state["budget"]:
            over.set()
            return close(jid, "stopped at the budget")
        for n in range(S.TRIES):
            if n:
                time.sleep(S.RETRY)
            spawn(jid, stage, name)
            j = J.get(jid, db)
            if stage in j["done"]:
                return move(jid)
            if j["status"] in ("failed", "stopped"):
                break
        j = J.get(jid, db)
        log(f"job {jid}: {stage}: {j['status']}: {j['error'][:300]}")
        close(jid, "failed")

    if mine:
        for j in mine:
            result = j["result"]
            result.pop("tries", None)
            J.update(j["id"], db=db, result=result, status="stopped")
            move(j["id"])
        finished.wait()
    for p in pools.values():
        p.shutdown()
    log(f"the first half ends: {dict(ended)}; {spent(name, db):.2f} USD spent")
    return dict(ended)


# ---------------- the second half ----------------


class Batch:
    """What a stage of the whole batch gets: the jobs at the hold, the ledger, the answers of the writer, the log."""

    def __init__(self, name: str, db=None, log=None):
        self.name, self.db, self.log = name, db, log or say(name)
        self.state, self.dir = load(name), folder(name)
        self.ledger = self.dir / "ledger.jsonl"
        self.dir.mkdir(parents=True, exist_ok=True)

    def jobs(self) -> list:
        return [j for j in jobs(self.name, self.db) if HOLD in j["done"]]

    def room(self, share: float, what: str) -> float:
        left = self.state["budget"] - spent(self.name, self.db)
        if left < 0.05:
            raise ST.OverLimit(f"{what}: the budget of {self.state['budget']:.2f} USD is spent")
        return min(share, left)

    def rounds(self, fn):
        from trane.v2 import openai_batch as O

        return O.rounds(fn, O.Replies(self.dir / "replies"), log=self.log)


def repack(b: Batch) -> None:
    """The packs again, with the claims that the literature makes about each record. The reading is kept: it groups only."""
    from trane.v2 import pack as P

    conn = store.reader(b.db)
    try:
        todo = [j for j in b.jobs() if j["record"] not in b.state.setdefault("repacked", []) and claim_sets.of_record(conn, j["record"])]
    finally:
        conn.close()
    lock = threading.Lock()

    def one(j):
        ctx = ST.Ctx(j, db=b.db, echo=None)
        b.room(0.35, "the packs")
        p = P.build(j["record"], ledger=ctx.ledger, read_file=ctx.dir / "read.json", log=ctx.log)
        ST.save_pack(j["record"], p)
        with lock:
            b.state["repacked"].append(j["record"])
            save(b.state)
        b.log(f"pack {j['record']}: {p['stats']['claims_of_literature']} claims of the literature joined; {p['stats']['claims']} in the pack")

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(one, todo))
    b.log(f"packs: {len(todo)} built again with the claims")


def connect(b: Batch) -> None:
    from trane.v2.connect import aggregate, classify
    from trane.v2.connect.__main__ import packs_in

    before = sum(r.get("usd", 0.0) for r in ledger_mod.rows(b.ledger))
    got = classify.run(before + b.room(SHARES["connect"], "the reading of the linking texts"), ledger=b.ledger, log=b.log)
    b.log(f"connect: readings {got}")
    if got["stopped"]:
        raise ST.OverLimit(f"connect: {got['stopped']}")
    b.log(f"connect: {aggregate.run(packs=packs_in(ST.packs_dir()), log=b.log).counts}")


def curate(b: Batch) -> None:
    b.log("curate: off in a batch; a session curates the library (python -m trane.v2.curate plan)")


def write(b: Batch) -> None:
    """The essays, the featured texts and the notes of every record: each round is one batch of the writer."""
    from trane.v2 import write as W

    ctxs = [ST.Ctx(j, db=b.db, echo=None) for j in b.jobs() if "write" not in j["done"]]
    given = {c.id: ST.writing(c) for c in ctxs}
    quiet = lambda *_: None  # noqa: E731

    def all_records(chat):
        def one(c):
            p, kw = given[c.id]
            try:
                return c, W.write_record(p, chat=chat, log=quiet, **kw)
            except ledger_mod.Pending:
                return c, None
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            return list(pool.map(one, ctxs))

    for c, texts in b.rounds(all_records):
        ST.store_texts(c, texts)


def tag_file(b: Batch, tag: str, kind: str) -> Path:
    return b.dir / "tags" / f"{re.sub(r'[^a-z0-9-]+', '-', tag.lower())}.{kind}.json"


def tag_packs(b: Batch, tags: list) -> dict:
    """{tag: its pack}: read once and kept, so a second run pays for nothing. A pack with a failed call is built again.
    `TAG_READER` reads and groups, in batches on OpenAI's own key (Marco, 2026-12-25)."""
    from trane.v2 import pack as P

    out, found = {}, {}
    for tag in tags:
        f = tag_file(b, tag, "pack")
        if f.exists() and not (kept := json.loads(f.read_text()))["stats"]["failed"]:
            out[tag] = kept
    todo = [t for t in tags if t not in out]
    if not todo:
        return out
    b.log(f"panels: {len(out)} of {len(tags)} packs are kept, {len(todo)} to build with {TAG_READER}")

    def one(tag, chat):
        conn = store.reader(b.db)
        try:
            if tag not in found:   # the same passages in every round, so the same calls
                found[tag] = P.tag_passages(P.tag_facts(conn, tag))
            p = P.build_tag(tag, reader=TAG_READER, ledger=b.ledger, conn=conn, chat=chat, log=lambda *_: None,
                            read_file=tag_file(b, tag, "read"), found=found[tag])
        except ledger_mod.Pending:
            return
        finally:
            conn.close()
        if p["stats"]["failed"]:
            b.log(f"pack {tag}: {len(p['stats']['failed'])} calls failed")
        f = tag_file(b, tag, "pack")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(p, ensure_ascii=False) + "\n")
        out[tag] = p

    def every(chat):
        with concurrent.futures.ThreadPoolExecutor(TAG_JOBS) as pool:
            list(pool.map(lambda t: one(t, chat), [t for t in todo if t not in out]))

    b.rounds(every)
    return {t: out[t] for t in tags}


def write_panels(b: Batch, packs: dict) -> dict:
    from trane.v2 import write as W

    def all_tags(chat):
        out = {}
        for tag, p in packs.items():
            try:
                out[tag] = W.write_panel(p, ledger=b.ledger, chat=chat)
            except ledger_mod.Pending:
                pass
            except (ledger_mod.ReplyError, W.model.ModelError) as e:
                out[tag] = {"ok": False, "error": str(e)[:300]}
        return out
    return b.rounds(all_tags)


def panels(b: Batch) -> None:
    """The panel of every tag that the rules find due, once. A tag with a legacy text keeps it when its pack is thin or
    its panel fails twice; the report names it."""
    from trane.v2 import tags as T
    from trane.v2 import write as W

    conn = store.reader(b.db)
    try:
        last = {r["tag"]: r["basis"] for r in conn.execute("SELECT tag, basis FROM texts WHERE kind = 'panel' ORDER BY id")}
        old = {r[0] for r in conn.execute("SELECT id FROM tags WHERE trim(body) != ''")}
        todo = sorted(T.by_rule(conn))
    finally:
        conn.close()
    packs = tag_packs(b, todo)
    due, thin = {}, []
    for tag, p in packs.items():
        n = p["stats"]["independent"]
        if n < T.least(tag, tag in old):
            thin.append(tag)
        elif tag not in last or (last[tag] and n >= T.REFRESH * last[tag]):
            due[tag] = p
    b.log(f"panels: {len(todo)} tags, {len(due)} due, {len(thin)} thin")
    got = write_panels(b, due)
    failed = sorted(t for t, x in got.items() if not x.get("ok"))
    with store.writer(b.db) as conn:
        for tag, x in got.items():
            if x.get("ok"):
                T.store_panel(conn, tag, x, due[tag], f"{W.WRITER} {W.VERSION}")
    b.state["panels"] = {"tags": len(todo), "written": len(got) - len(failed), "failed": failed, "thin": len(thin),
                         "legacy_kept": {"thin": sorted(set(thin) & old - set(last)), "failed": sorted(set(failed) & old - set(last))}}
    save(b.state)
    (b.dir / "panels.json").write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n")
    b.log(f"panels: {b.state['panels']}")


def paths(b: Batch) -> None:
    from trane.v2 import paths as P

    got = P.run(b.db, budget=SHARES["paths"], ledger=b.ledger, log=b.log)
    b.state["paths"] = {k: got[k] for k in ("kept", "grown", "refused", "failed")}
    save(b.state)


def build(b: Batch) -> None:
    ctx = ST.Ctx(b.jobs()[0], db=b.db, echo=None)
    ctx.log = b.log
    ST.build(ctx)


def push(b: Batch) -> None:
    """The whole checkout to the cloud host: run it from the live checkout, on master."""
    p = subprocess.run([str(content.ROOT / "scripts" / "push-cloud.sh")], cwd=content.ROOT, capture_output=True, text=True, timeout=3 * 3600)
    for line in (p.stdout + p.stderr).strip().splitlines()[-8:]:
        b.log(f"push: {line}")
    if p.returncode != 0:
        raise RuntimeError(f"the push failed (exit {p.returncode})")


WHOLE = {"connect": connect, "curate": curate, "write": write, "panels": panels, "paths": paths, "build": build, "push": push}


def second_half(name: str, until: str | None = None, db=None, log=None, stages=None, whole=None, again=repack) -> str:
    from trane.v2 import openai_batch as O

    b = Batch(name, db, log)
    whole = WHOLE if whole is None else whole
    os.environ["TRANE_OPENAI_DIRECT"] = "1"   # the calls of the writer that no batch takes: the paths
    if b.state.get("no_openrouter"):
        os.environ["TRANE_NO_OPENROUTER"] = "1"
    late = [j["id"] for j in jobs(name, db) if HOLD not in j["done"]]
    if late:
        b.log(f"{len(late)} jobs are not at the hold and stay behind: {late}")
    if not b.jobs():
        raise SystemExit("no job is at the hold")
    names = [n for n, _ in (stages or ST.STAGES)]
    fns = dict(stages or ST.STAGES)
    try:
        again(b)
        for stage in names[names.index(HOLD) + 1:]:
            todo = [j for j in b.jobs() if stage not in j["done"]]
            if todo:
                t0 = time.time()
                b.log(f"{stage}: {len(todo)} records")
                if stage in whole:
                    whole[stage](b)
                    for j in todo:
                        now = J.get(j["id"], db)
                        J.update(j["id"], db=db, done=now["done"] + [stage], cost_usd=round(sum(cost_of(now).values()), 6))
                else:
                    for j in todo:
                        if R.run_job(J.get(j["id"], db), db, stages=[(stage, fns[stage])]) != "done":
                            raise RuntimeError(f"{stage}: job {j['id']}: {J.get(j['id'], db)['error']}")
                b.log(f"{stage} done in {time.time() - t0:.0f} s; {spent(name, db):.2f} USD spent")
            if stage == until:
                b.log(f"held after {stage}")
                return "held"
    except (O.OutOfCredit, ST.OverLimit) as e:
        b.log(f"PAUSED: {e}. Every answer is kept: run `go` again to go on")
        return "paused"
    for j in b.jobs():
        J.update(j["id"], db=db, status="done", stage="", finished_at=J.now())
    b.log("done")
    return "done"


# ---------------- the report ----------------


def report(name: str, db=None) -> str:
    state, rows = load(name), jobs(name, db)
    calls = by_route(folder(name) / "ledger.jsonl")
    lines = ["| Record | Stages | Minutes | USD | Texts | Failed |", "|---|---|---|---|---|---|"]
    for j in rows:
        secs = 0
        for line in J.log_lines(j["id"], 10 ** 6):
            m = re.match(r"\S+ (\w+) done in (\d+) s;", line)
            secs += int(m.group(2)) if m else 0
        mine = cost_of(j)
        calls += mine
        usd = sum(mine.values())
        lines.append(f"| {j['record'] or j['title']} | {len(j['done'])}{'' if j['status'] in ('done', 'stopped') and not j['error'].startswith('refused') else ' ' + j['status']} "
                     f"| {secs / 60:.0f} | {usd:.2f} | {j['result'].get('texts', 0)} | {len(j['result'].get('failed_texts', []))} |")
    bad = [f"- {j['record'] or j['title']} (job {j['id']}): {j['stage']}: {j['error'][:200]}" for j in rows
           if j["error"] and not j["error"].startswith("held by hand")]
    return "\n".join([f"# Batch {name}, {datetime.date.today().isoformat()}", "",
                      f"{len(rows)} records; budget {state['budget']:.2f} USD; OpenRouter {calls['openrouter']:.2f} USD, OpenAI {calls['openai']:.2f} USD.",
                      f"No audio: {', '.join(state.get('missing', [])) or 'none'}.", "", *lines, "", "## Failures", "", *(bad or ["none"]), "",
                      "## Panels and paths", "", json.dumps({k: state.get(k) for k in ("panels", "paths")}, ensure_ascii=False, indent=1)])


# ---------------- the command ----------------


def parser(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("do", choices=("start", "add", "run", "go", "step", "panels", "report"))
    ap.add_argument("list", nargs="?", type=Path, help="start: the records, a YAML list with id, artist, title, mbid")
    ap.add_argument("--name", default="canon")
    ap.add_argument("--budget", type=float, help="USD for the whole batch (with TRANE_MODELS=openrouter: on OpenRouter)")
    ap.add_argument("--folders", type=Path, help="where the audio is: kay's batch .jsonl, or a YAML map release group -> folder")
    ap.add_argument("--until", help="go: hold after this stage")
    ap.add_argument("--no-openrouter", action="store_true", help="go: refuse every call on OpenRouter, from now on in this batch")
    ap.add_argument("--only", nargs="*", default=[], help="panels: the tags of the trial")
    ap.add_argument("--job", type=int)
    ap.add_argument("--stage")


def main(args) -> None:
    if args.do == "step":
        step(args.job, args.stage)
        return
    if args.do == "start":
        import yaml

        if (folder(args.name) / "state.json").exists():
            raise SystemExit(f"the batch {args.name} exists: `add` takes in more records")
        if not args.list or args.budget is None:
            raise SystemExit("start needs a list and --budget")
        entries = [{k: e[k] for k in ("id", "artist", "title", "mbid")} for e in yaml.safe_load(args.list.read_text())]
        state = {"name": args.name, "budget": args.budget, "entries": entries, "missing": []}
        save(state)
        enlist(state, folders_from(args.folders), log=say(args.name))
    elif args.do == "add":
        state = load(args.name)
        if args.budget is not None:
            state["budget"] = args.budget
        enlist(state, folders_from(args.folders), log=say(args.name))
    elif args.do == "run":
        first_half(args.name)
    elif args.do == "go":
        if args.until and args.until not in [n for n, _ in ST.STAGES]:
            raise SystemExit(f"no stage {args.until}")
        if args.no_openrouter:
            save(load(args.name) | {"no_openrouter": True})
        second_half(args.name, args.until)
    elif args.do == "panels":
        b = Batch(args.name)
        got = write_panels(b, tag_packs(b, args.only))
        (b.dir / "trial.json").write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n")
        for tag, x in got.items():
            print(f"\n## {tag} {'ok' if x.get('ok') else 'FAILED'}\n{x.get('text') or x.get('error')}")
    else:
        text = report(args.name)
        (folder(args.name) / "report.md").write_text(text + "\n")
        print(text)
