"""The stages of an ingest job, in order. Each one writes its result and can run again without harm.

    resolve   the Jellyfin album -> a record of the store: tracks, MusicBrainz ids, credits, works, label, places,
              session dates, the seed, the Jellyfin ids, the cover
    stems     BS-RoFormer SW on the machine with the graphics card; Demucs at home when that machine is off or busy
    evidence  beats, curves, lanes, notes, hearing (paid), features, embed; then the features table and the waveform
    harvest   the literature of the record (`trane.v2.harvest`): sources, links, the Ask index
    pack      the source pack (`trane.v2.pack`), kept as `data/v2/packs/<record>.json`
    tags      the classes of the new sentences (paid), then every tagging of `trane.v2.tags` again
    connect   the classes of the new linking texts (paid), then the connection engine over the whole library
    eras      the home of the record in the history: an era, or a new one (paid); a failure stops nothing
    write     the essay, the featured track and the notes (paid) into `texts`
    panels    the panels of the record's tags that the type rule admits (paid)
    paths     the paths again: a stored path may grow, a new one may appear; the writer for those only (paid)
    build     the v2 check, the v2 bundle, a snapshot of the store
    push      the record to the cloud host: the bundle, its analysis, evidence JSON, audio and cover, the snapshot

A stage is `fn(ctx)`. `ctx` is a `Ctx`: the job, its record, its folder, its log and its spend. A stage raises `Wait`
to hand the worker back and come again later, `OverLimit` when the next paid call would pass the job's limit.
"""

import concurrent.futures
import contextlib
import fcntl
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

from trane import content
from trane.v2 import claims, store
from trane.v2.ingest import job as J
from trane.v2.ingest import settings as S

def packs_dir() -> Path:
    """The source packs of the ingested records: the writing reads them, and the connection engine its featured track."""
    return store.DIR / "packs"


class Wait(Exception):
    """Hand the worker back: the job comes again at `until` (Unix seconds)."""

    def __init__(self, why: str, after: float):
        super().__init__(why)
        self.until = time.time() + after


class OverLimit(Exception):
    pass


class Refused(Exception):
    """A request that cannot become a record: running again does not help."""


class Ctx:
    def __init__(self, job: dict, db=None, echo=print):
        self.job, self.db, self.echo = job, db, echo
        self.id = job["id"]
        self.dir = J.folder(self.id)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ledger = J.ledger(self.id)

    @property
    def record(self) -> str:
        return self.job["record"]

    def log(self, line: str, flush=True) -> None:
        J.log(self.id, str(line).rstrip(), db=self.db, echo=self.echo)

    def result(self, **fields) -> None:
        self.job["result"] |= fields
        J.update(self.id, db=self.db, result=self.job["result"])

    def tracks(self) -> list:
        conn = store.reader(self.db)
        try:
            return [dict(r) for r in conn.execute("SELECT * FROM tracks WHERE record = ? ORDER BY disc, position", (self.record,))]
        finally:
            conn.close()

    def spent(self) -> float:
        return round(J.own_spend(self.id) + J.hearing_spend([t["id"] for t in self.tracks()] if self.record else []), 6)

    def remaining(self) -> float:
        return round(self.job["limit_usd"] - self.spent(), 6)

    def need(self, usd: float, what: str) -> None:
        """Stop before a paid step that would pass the limit."""
        if usd > self.remaining():
            raise OverLimit(f"{what} needs about {usd:.2f} USD; {self.spent():.2f} of {self.job['limit_usd']:.2f} USD is spent")


@contextlib.contextmanager
def environ(**values):
    """Set environment variables for the stages of `trane.evidence`, which read them; restore them after."""
    old = {k: os.environ.get(k) for k in values}
    os.environ.update({k: str(v) for k, v in values.items()})
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ---------------------------------------------------------------------------------------------------- resolve

def canon_entry(title: str, artist: str) -> dict | None:
    """The entry of `content/canon.yaml` with this title and artist, if any: its id and its release group."""
    from trane.v2 import musicbrainz as mb

    for c in content.load_yaml("canon.yaml", []) or []:
        if mb.norm(c["title"]) == mb.norm(title) and mb.norm(c["artist"]).split()[-1:] == mb.norm(artist).split()[-1:]:
            return c
    return None


def clean_title(title: str) -> str:
    """A Jellyfin album title without an edition note: "Machine Gun (Remastered 2007)" -> "Machine Gun"."""
    return re.sub(r"\s*[\(\[][^)\]]*(remaster|edition|deluxe|expanded|reissue|bonus|mono|stereo)[^)\]]*[\)\]]\s*$", "", title, flags=re.I).strip() or title


def record_id(conn, title: str, artist: str, canon: dict | None) -> str:
    from trane.v2.import_legacy import slug

    base = canon["id"] if canon else slug(title)
    rid = base
    if conn.execute("SELECT 1 FROM records WHERE id = ?", (rid,)).fetchone():
        rid = f"{slug(artist)}-{base}"
    n = 2
    while conn.execute("SELECT 1 FROM records WHERE id = ?", (rid,)).fetchone():
        rid, n = f"{slug(artist)}-{base}-{n}", n + 1
    return rid


def recorded_words(days: list) -> str:
    """["1959-03-02", "1959-04-22"] -> "2 March and 22 April 1959"."""
    import datetime as dt

    ds = [dt.date.fromisoformat(d) for d in days]
    if not ds:
        return ""
    by_year: dict = {}
    for d in ds:
        by_year.setdefault(d.year, []).append(f"{d.day} {d.strftime('%B')}")
    parts = []
    for y, xs in by_year.items():
        parts.append((", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else xs[0]) + f" {y}")
    return "; ".join(parts)


def holders(conn, folder: str) -> list:
    """The records that hold this folder: it is their own folder, or the folder of their audio files (trane-a115)."""
    from trane.v2 import build

    out = []
    for r in conn.execute("SELECT id, folder, came_from FROM records WHERE folder IS NOT NULL").fetchall():
        files = conn.execute("SELECT file FROM tracks WHERE record = ? AND file IS NOT NULL", (r["id"],))
        if folder in build.folder_map({r["id"]: r["folder"]}, [(r["id"], content.shelf_path(r["folder"], t["file"])) for t in files]):
            out.append(r)
    return out


def resolve(ctx: Ctx) -> None:
    from trane import covers, jellyfin
    from trane.v2 import import_legacy as IL
    from trane.v2 import musicbrainz as mb

    j = ctx.job
    folder = content.MUSIC_ROOT / j["folder"]
    if not folder.is_dir() or not IL.shelf_tracks(folder):
        raise Refused(f"no audio in {folder}")
    conn = store.reader(ctx.db)
    try:
        held = holders(conn, j["folder"])
    finally:
        conn.close()
    mine = f"ingest:{ctx.id}"
    for r in held:
        if r["came_from"] != mine:
            raise Refused(f"the store already holds this folder as the record {r['id']} ({r['came_from']})")
    title, artist = clean_title(j["title"] or folder.name), j["artist"]
    canon = canon_entry(title, artist)
    with store.writer(ctx.db) as conn:
        for r in held:   # this job made it before: make it again
            conn.execute("DELETE FROM records WHERE id = ?", (r["id"],))
        rid = record_id(conn, title, artist, canon)
        imp = IL.Import(conn, log=lambda *_: None)
        for row in conn.execute("SELECT id, mbid FROM tags WHERE type = 'person' AND mbid IS NOT NULL"):
            imp.person_by_mbid[row["mbid"]] = row["id"]
        r = {"id": rid, "title": canon["title"] if canon else title, "artist": canon["artist"] if canon else artist,
             "year": canon["year"] if canon else None, "mbid": canon["mbid"] if canon else None}
        imp.record(r, {"dir": j["folder"]}, came_from=mine)
        if any(u.startswith("MusicBrainz not reached") for u in imp.report["unresolved"]):
            raise RuntimeError("MusicBrainz was not reached: the stage runs again later")
        imp.manual_works({rid})
        rec = conn.execute("SELECT mb_release, mb_release_group FROM records WHERE id = ?", (rid,)).fetchone()
        rel = mb.release(rec["mb_release"]) if rec["mb_release"] else None
        days = mb.session_dates(rel) if rel else []
        year = int(days[0][:4]) if days else r["year"]
        if year is None and rec["mb_release_group"]:
            first = (mb.release_group(rec["mb_release_group"]) or {}).get("first-release-date") or ""
            year = int(first[:4]) if first[:4].isdigit() else None
        conn.execute("UPDATE records SET recorded = ?, recorded_on = ?, year = ?, seed = ?, jellyfin_id = ? WHERE id = ?",
                     (recorded_words(days) or (str(year) if year else ""), days[0] if days else None, year, j["seed"], j["album"] or None, rid))
        mapped = 0
        client = jellyfin.Client()
        if j["album"] and client.configured():
            by_path = {t["path"]: t["id"] for t in client.tracks(j["album"]) if t.get("path")}
            for t in conn.execute("SELECT id, file FROM tracks WHERE record = ?", (rid,)).fetchall():
                item = by_path.get(content.shelf_path(j["folder"], t["file"]))
                if item:
                    conn.execute("UPDATE tracks SET jellyfin_id = ? WHERE id = ?", (item, t["id"]))
                    mapped += 1
    J.update(ctx.id, db=ctx.db, record=rid)
    ctx.job["record"] = rid
    n = len(ctx.tracks())
    got = covers.cover({"id": rid, "title": r["title"], "artist": r["artist"], "mbid": rec["mb_release_group"]}, folder)
    ctx.result(unresolved=imp.report["unresolved"][:40], canon=bool(canon), cover=bool(got))
    ctx.log(f"record {rid}: {n} tracks, {mapped} with a Jellyfin item, release {rec['mb_release'] or 'none'}, "
            f"recorded {days[0] if days else 'unknown'}, cover {'yes' if got else 'no'}; {len(imp.report['unresolved'])} unresolved")


# ---------------------------------------------------------------------------------------------------- stems

def _ssh(host: str, script: str, timeout: float = 30, check: bool = True) -> subprocess.CompletedProcess:
    """Run a bash script on the other machine. Its login shell is fish: the script goes to `bash -s` on stdin."""
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, "bash -s"], input=script, text=True,
                          capture_output=True, timeout=timeout, check=check)


def gpu_ready(host: str) -> tuple[bool, str]:
    """(ready, why not): the machine answers, and its graphics card has the memory free (it is also a games machine)."""
    try:
        p = _ssh(host, "nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits", timeout=40, check=False)
    except subprocess.TimeoutExpired:
        return False, f"{host} does not answer"
    if p.returncode == 255:
        return False, f"{host} does not answer"
    if p.returncode != 0:
        return False, f"{host}: nvidia-smi failed: {p.stderr.strip()[:200]}"
    used, total = (int(x) for x in p.stdout.split(",")[:2])
    if total - used < S.GPU_FREE_MB:
        return False, f"{host}: the graphics card has {total - used} MB free; the separator needs {S.GPU_FREE_MB}"
    return True, ""


def _sync_code(host: str, root: str) -> None:
    """The bench code and the ML module of the evidence stages, as on master."""
    run = ["rsync", "-a", "--timeout=120"]
    subprocess.run(run + ["--include=*/", "--include=*.py", "--include=*.yaml", "--exclude=*", f"{content.ROOT}/bench/",
                          f"{host}:{root}/repo/bench/"], check=True, timeout=600)
    subprocess.run(run + [f"{content.ROOT}/trane/evidence/_ml.py", f"{host}:{root}/repo/trane/evidence/_ml.py"], check=True, timeout=120)


def _send_audio(host: str, root: str, folder: str, files: list) -> dict:
    """Copy the audio of a record to the machine with the graphics card: its folder, and any other folder that holds one
    of its tracks. {file: path under the music root}."""
    paths = {f: content.shelf_path(folder, f) for f in files}
    for d in sorted({folder} | {p.split("/", 1)[0] for p in paths.values() if not p.startswith(f"{folder}/")}):
        _ssh(host, f"mkdir -p {shlex.quote(root)}/music/{shlex.quote(d)}")
        subprocess.run(["rsync", "-a", "--timeout=120", f"{content.MUSIC_ROOT / d}/", f"{host}:{root}/music/{d}/"], check=True, timeout=3600)
    return paths


def gpu_stems(ctx: Ctx, tracks: list, folder_name: str) -> Path:
    """Copy the audio of the record to the machine with the graphics card, separate it there, copy the stems home.
    Returns the folder for TRANE_STEMS_FROM (`<folder>/<record>/<slug>/`). Steps of the deploy notes (trane-a87)."""
    host, root = S.gpu_host(), S.gpu_dir()
    sep = "bs-roformer-sw"
    q = shlex.quote
    _ssh(host, f"mkdir -p {q(root)}/lists")
    run = ["rsync", "-a", "--timeout=120"]
    paths = _send_audio(host, root, folder_name, [t["file"] for t in tracks])
    _sync_code(host, root)
    lines = "".join(f"{t['id']}\t{paths[t['file']]}\n" for t in tracks)
    listing = f"{root}/lists/{ctx.record}.tsv"
    _ssh(host, f"cat > {q(listing)} <<'TRANE_EOF'\n{lines}TRANE_EOF\n")
    ctx.log(f"stems: {len(tracks)} tracks on {host}")
    t0 = time.time()
    p = _ssh(host, f"set -o pipefail; cd {q(root)} && . ./env.sh && cd repo/bench && \"$TRANE_DEMUCS_PY\" candidates/stems.py --separator {sep} "
                   f"--device cuda --tracks \"$HOME\"/{q(listing)} 2>&1 | tail -n 20", timeout=4 * 3600, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"the separator on {host} failed: {(p.stdout + p.stderr).strip()[-400:]}")
    dest = ctx.dir / "stems"
    (dest / ctx.record).mkdir(parents=True, exist_ok=True)
    subprocess.run(run + [f"{host}:{root}/repo/data/bench/stems/{sep}/{ctx.record}/", f"{dest / ctx.record}/"], check=True, timeout=3600)
    ctx.log(f"stems: separated on {host} in {time.time() - t0:.0f} s")
    return dest


def gpu_embed(ctx: Ctx, tracks: list) -> Path | None:
    """The sound vectors of the `embed` stage, made on the machine with the graphics card from the Opus stems of the
    stage (trane-a100): minutes at home, seconds there. Returns the folder for TRANE_EMBED_FROM, or None when that machine
    is off, busy or fails: the stage then runs at home. One record at a time uses the card for this."""
    host, root = S.gpu_host(), S.gpu_dir()
    lock_file = J.root() / "gpu-embed.lock"
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    q = shlex.quote
    with open(lock_file, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ready, why = gpu_ready(host)
        if not ready:
            ctx.log(f"embed: {why}; the vectors run at home")
            return None
        try:
            folder = ctx.job["folder"]
            stage, listing = f"{root}/stage/{ctx.record}", f"{root}/lists/{ctx.record}.embed.tsv"
            files = {t["id"]: t["file"] for t in ctx.tracks()}
            paths = _send_audio(host, root, folder, [files[t.key] for t in tracks])
            lines = "".join(f"{t.key}\t{paths[files[t.key]]}\n" for t in tracks)
            _ssh(host, f"mkdir -p {q(root)}/lists {q(stage)} && cat > {q(listing)} <<'TRANE_EOF'\n{lines}TRANE_EOF\n")
            run = ["rsync", "-a", "--timeout=120"]
            subprocess.run(run + ["--include=*/", "--include=*.opus", "--exclude=*", "--prune-empty-dirs", f"{tracks[0].dir.parent}/",
                                  f"{host}:{stage}/"], check=True, timeout=3600)
            _sync_code(host, root)
            t0 = time.time()
            p = _ssh(host, f"set -o pipefail; cd {q(root)} && . ./env.sh && rm -rf {q('repo/data/bench/embed/mert@stage/' + ctx.record)} && cd repo && "
                           f"../venv-embed/bin/python bench/candidates/embed.py --model mert --list \"$HOME\"/{q(listing)} "
                           f"--evidence \"$HOME\"/{q(root)}/stage 2>&1 | tail -n 20", timeout=2 * 3600, check=False)
            if p.returncode != 0:
                raise RuntimeError((p.stdout + p.stderr).strip()[-300:])
            dest = ctx.dir / "embed"
            (dest / ctx.record).mkdir(parents=True, exist_ok=True)
            subprocess.run(run + [f"{host}:{root}/repo/data/bench/embed/mert@stage/{ctx.record}/", f"{dest / ctx.record}/"], check=True, timeout=600)
            _ssh(host, f"rm -rf {q(stage)}", check=False)
            got = sum((dest / f"{t.key}.json").exists() for t in tracks)
            ctx.log(f"embed: {got} of {len(tracks)} tracks on {host} in {time.time() - t0:.0f} s")
            return dest
        except (subprocess.SubprocessError, RuntimeError, OSError) as e:
            ctx.log(f"embed: {host} failed ({str(e)[:200]}); the vectors run at home")
            return None


def stems(ctx: Ctx) -> None:
    """BS-RoFormer SW on the machine with the graphics card. When that machine is off or busy, Demucs at home at
    once, and the job marks the record for a later redo (pre-brief q1, Marco 2026-12-18): `restem` runs it again
    on the graphics card. A redo (`result.restem`) waits for that machine instead."""
    from trane.evidence import core
    from trane.evidence import stages as _registered  # noqa: F401  (registers the stages)

    tracks = core.select_store([ctx.record])
    redo = bool(ctx.job["result"].get("restem"))
    todo = [t for t in tracks if redo or not core.fresh(t, "stems", core.manifest(t))]
    if not todo:
        # stems of an earlier run: the mark comes from the separator that made them
        made = {_registered.made_by(t) for t in tracks}
        demucs = "demucs" in made
        ctx.result(separator=S.FALLBACK_SEPARATOR if demucs else made.pop(), redo_stems=demucs)
        return
    ready, why = gpu_ready(S.gpu_host())
    if ready:
        made = gpu_stems(ctx, [x for x in ctx.tracks() if any(t.key == x["id"] for t in todo)], ctx.job["folder"])
        with environ(TRANE_STEMS_FROM=made):
            for t in todo:
                core.run(t, ["stems"], force=redo, log=ctx.log)
        ctx.result(separator="bs-roformer-sw", redo_stems=False, restem=False)
        return
    if redo:
        raise Wait(f"{why}; the redo of the stems waits for it", S.STEMS_RETRY)
    ctx.log(f"stems: {why}; Demucs at home. The record is marked for a redo on the graphics card (restem)")
    with environ(TRANE_SEPARATOR=S.FALLBACK_SEPARATOR):
        for t in todo:
            core.run(t, ["stems"], log=ctx.log)
    ctx.result(separator=S.FALLBACK_SEPARATOR, redo_stems=True)


# ---------------------------------------------------------------------------------------------------- evidence

def evidence(ctx: Ctx) -> None:
    from trane import analyze
    from trane.evidence import core, hearing
    from trane.evidence import stages as _registered  # noqa: F401  (registers the stages)
    from trane.v2 import features

    tracks = core.select_store([ctx.record])
    for t in tracks:
        core.run(t, ["beats", "curves", "lanes", "levels", "notes"], log=ctx.log)
    minutes = sum((x["duration"] or 0) for x in ctx.tracks()) / 60
    todo = [t for t in tracks if not core.fresh(t, "hearing", core.manifest(t))]
    if todo:
        ctx.need(S.estimate("hearing_per_min") * minutes, f"hearing {minutes:.0f} minutes")
        cap = hearing.spent(hearing.ledger_path()) + ctx.remaining()
        with environ(TRANE_HEARING_BUDGET_USD=f"{cap:.6f}"):
            with concurrent.futures.ThreadPoolExecutor(S.HEARING_JOBS) as pool:
                list(pool.map(lambda t: core.run(t, ["hearing"], log=ctx.log), todo))
    late = [t for t in tracks if not core.fresh(t, "embed", core.manifest(t))]
    vectors = gpu_embed(ctx, late) if late else None
    with environ(**({"TRANE_EMBED_FROM": vectors} if vectors else {})):
        for t in tracks:
            core.run(t, ["features", "embed"], log=ctx.log)
    features.load([ctx.record], log=ctx.log)
    for t in tracks:
        dest = analyze.OUT / f"{t.key}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(analyze.pack(core.load(t, "curves"), core.load(t, "beats")), separators=(",", ":")))
    ctx.log(f"evidence: {len(tracks)} tracks, {minutes:.0f} minutes; hearing {J.hearing_spend([t.key for t in tracks]):.3f} USD")


# ---------------------------------------------------------------------------------------------------- literature

def harvest(ctx: Ctx) -> None:
    from trane.v2 import harvest as H

    ctx.need(S.estimate("harvest"), "the harvest")
    report = H.harvest(ctx.record, ledger=ctx.ledger, log=ctx.log)
    ctx.log("harvest: " + H.summary(report).replace("\n", " · "))
    ctx.result(harvest={"selected": len(report["selected"]), "wanted": len(report["wanted"]), "failed": len(report["failed"])})


def save_pack(record: str, p: dict) -> None:
    packs_dir().mkdir(parents=True, exist_ok=True)
    tmp = packs_dir() / f".{record}.json.tmp"
    tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1) + "\n")
    tmp.replace(packs_dir() / f"{record}.json")


def pack(ctx: Ctx) -> None:
    from trane.v2 import pack as P

    ctx.need(S.estimate("pack"), "the source pack")
    p = P.build(ctx.record, ledger=ctx.ledger, read_file=ctx.dir / "read.json", log=ctx.log)
    save_pack(ctx.record, p)
    ctx.log("pack: " + P.summary(p).replace("\n", " · "))
    ctx.result(pack={k: p["stats"][k] for k in ("passages", "sources_read", "claims", "sources_used")} | {"featured": p["featured"],
                                                                                                           "failed": len(p["stats"]["failed"])})


# ---------------------------------------------------------------------------------------------------- the library

def tags(ctx: Ctx) -> None:
    from trane.v2 import tags as T

    ctx.need(S.estimate("tags"), "the classes of the tags")
    got = T.classify(J.own_spend(ctx.id) + S.estimate("tags"), ledger=ctx.ledger, only=[ctx.record], log=ctx.log)
    ctx.log(f"tags: classes {got}")
    T.assign(log=ctx.log)
    # The claims of the literature about somebody whom this record brings in join the new tag (trane-a107).
    with store.writer(ctx.db) as conn:
        ctx.log(f"claims: {claims.link(conn)} joined a tag or a record")


def connect(ctx: Ctx) -> None:
    from trane.v2.connect import aggregate, classify
    from trane.v2.connect.__main__ import packs_in

    ctx.need(S.estimate("connect"), "the reading of the linking texts")
    got = classify.run(J.own_spend(ctx.id) + S.estimate("connect"), ledger=ctx.ledger, log=ctx.log)
    ctx.log(f"connect: readings {got}")
    res = aggregate.run(packs=packs_in(packs_dir()), log=ctx.log)
    ctx.log(f"connect: {res.counts}")


def curate(ctx: Ctx) -> None:
    """The curated lists of the new record (trane-a108): five connections alike and two apart at most, each with the
    text of its pair. One call of the interpreter reads the pack of the record; its reading also says which present
    lists of older records the new record enters, and what it displaces there (pre-brief q5, Marco 2026-12-23). Then
    the writer writes the texts. The stage never stops a job: with no room under the limit, or when the reading fails,
    the record stays due, and a session curates it later (`python -m trane.v2.curate plan`)."""
    from trane.ask import model
    from trane.v2 import curate as C
    from trane.v2 import ledger as ledger_mod
    from trane.v2.connect import nominate

    if not S.curate():
        ctx.log("curate: off (TRANE_INGEST_CURATE)")
        return
    if min(S.estimate("curate"), ctx.remaining()) < S.CURATE_LEAST:
        ctx.log(f"curate: the limit leaves no room ({ctx.remaining():.2f} USD); the record stays due")
        return
    if ctx.db is None:   # the chapters that treat the new record with another: no model, about 2 s
        try:
            ctx.log(f"curate: nominations {nominate.run()}")
        except SystemExit as e:
            ctx.log(f"curate: no nominations ({e})")
    folder = ctx.dir / "curate"
    conn = store.reader(ctx.db)
    try:
        C.plan([ctx.record], folder, conn=conn, log=ctx.log)
    finally:
        conn.close()
    pack, _ = C.load(ctx.record, folder)
    try:
        reading = C.read(pack, ledger=ctx.ledger, mark={"job": ctx.id})
    except (model.ModelError, ledger_mod.ReplyError) as e:
        ctx.log(f"curate: the reading failed ({str(e)[:200]}); the record stays due")
        ctx.result(curate={"error": str(e)[:200]})
        return
    (folder / f"{ctx.record}.reading.json").write_text(json.dumps(reading, ensure_ascii=False, indent=1) + "\n")
    got = C.apply([ctx.record], folder, budget=max(0.0, min(S.estimate("curate"), ctx.remaining())), ledger=ctx.ledger,
                  mark={"job": ctx.id}, db_path=ctx.db, log=ctx.log)
    ctx.result(curate={k: got[k] for k in ("applied", "refused", "left", "texts", "failed", "dropped", "entered")})


def eras(ctx: Ctx) -> None:
    """The home of the record in the eras (trane-a120). The filer names a present era, or founds one, which may move
    older records. Then the records that an earlier job left with no home. The stage never stops a job: on a failure, or with
    no room under the limit, the record stays with no home, the log says so, and the next run files it."""
    from trane.v2 import eras as E

    conn = store.reader(ctx.db)
    try:
        if not conn.execute("SELECT 1 FROM eras").fetchone():
            ctx.log("eras: the store has none (python -m trane.v2.eras load)")
            return
        todo = sorted(E.homeless(conn), key=lambda r: r != ctx.record)
    finally:
        conn.close()
    got = E.file(todo, budget=min(S.estimate("eras"), ctx.remaining()), least=S.ERAS_LEAST, ledger=ctx.ledger, db_path=ctx.db,
                 mark={"job": ctx.id}, log=ctx.log)
    # An era that this job founded gets its text; no other text changes (Marco, op3 of trane-p11).
    if got["founded"]:
        from trane.v2 import era_texts as T

        got["texts"] = T.write(got["founded"], budget=min(S.estimate("era_text"), ctx.remaining()),
                               least=S.ERA_TEXT_LEAST, ledger=ctx.ledger, db_path=ctx.db, mark={"job": ctx.id}, log=ctx.log)
    ctx.result(eras=got)


def writing(ctx: Ctx) -> tuple:
    """(the pack, the keyword arguments of `write.write_record`): what the writer sees of this record."""
    from trane.evidence import core
    from trane.v2 import write as W

    p = json.loads((packs_dir() / f"{ctx.record}.json").read_text())
    hearing = {}
    for t in core.select_store([ctx.record]):
        if t.path("hearing").exists():
            hearing[t.key.split("/", 1)[1]] = core.load(t, "hearing")
    conn = store.reader(ctx.db)
    try:
        ranks = [dict(r) for r in conn.execute("SELECT r.* FROM ranks r JOIN tracks t ON t.id = r.track WHERE t.record = ?", (ctx.record,))]
    finally:
        conn.close()
    return p, {"ledger": ctx.ledger, "mark": {"job": ctx.id}, "hearing": hearing, "outliers": W.outliers(ranks)}


def store_texts(ctx: Ctx, texts: dict) -> None:
    (ctx.dir / "texts.json").write_text(json.dumps(texts, ensure_ascii=False, indent=1) + "\n")
    rows, failed = text_rows(ctx.record, texts)
    with store.writer(ctx.db) as conn:
        conn.execute("DELETE FROM texts WHERE record = ? AND kind IN ('essay', 'featured', 'note')", (ctx.record,))
        for r in rows:
            conn.execute("INSERT INTO texts (kind, record, track, t, body, sources, written_by, place, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (r["kind"], ctx.record, r["track"], r["t"], r["body"], json.dumps(r["sources"]), r["written_by"], r["place"], r["reason"]))
    ctx.result(failed_texts=failed, texts=len(rows))
    ctx.log(f"write: {len(rows)} texts stored; {len(failed)} failed the check twice")


def write(ctx: Ctx) -> None:
    from trane.v2 import write as W

    p, kw = writing(ctx)
    ctx.need(S.estimate("write"), "the writing")
    store_texts(ctx, W.write_record(p, log=ctx.log, **kw))


def text_rows(record: str, texts: dict) -> tuple[list, list]:
    """(rows for `texts`, the failed texts). A text with `ok: false` failed the check twice: it stays on the job."""
    by = f"{texts['writer']} {texts['version']}"
    rows, failed = [], []

    def refs(item: dict) -> list:
        return sorted({f"source:{s['id']}" for s in item.get("foot") or []})

    for kind in ("essay", "featured"):
        x = texts.get(kind)
        if not x:
            continue
        track = f"{record}/{x['track']}" if x.get("track") else None
        if x.get("ok") and x.get("text"):
            rows.append({"kind": kind, "track": track, "t": None, "body": x["text"], "sources": refs(x), "written_by": by,
                         "place": None, "reason": None})
        else:
            failed.append({"kind": kind, "track": track, "text": x.get("text", ""), "problems": x.get("problems") or x.get("error")})
    for slug, n in (texts.get("notes") or {}).items():
        for note in n.get("notes", []):
            rows.append({"kind": "note", "track": f"{record}/{slug}", "t": note.get("t"), "body": note["text"], "sources": refs(note),
                         "written_by": by, "place": note.get("where") or None, "reason": note.get("reason") or None})
        for note in n.get("failed", []):
            failed.append({"kind": "note", "track": f"{record}/{slug}", "text": note.get("text", ""), "problems": note.get("problems")})
        if n.get("error"):
            failed.append({"kind": "notes", "track": f"{record}/{slug}", "text": "", "problems": n["error"]})
    return rows, failed


def panels(ctx: Ctx) -> None:
    """The panels of the tags on this record that the type rule admits and that have no written text yet (or whose
    pack doubled). A tag whose pack holds too few sources keeps a plain panel. The panels stop at the limit."""
    from trane.v2 import pack as P
    from trane.v2 import tags as T
    from trane.v2 import write as W

    if not S.panels():
        ctx.log("panels: off (TRANE_INGEST_PANELS)")
        return
    conn = store.reader(ctx.db)
    try:
        rule = T.by_rule(conn)
        mine = [r[0] for r in conn.execute("SELECT DISTINCT tag FROM taggings WHERE record = ? AND dissent IS NULL ORDER BY tag", (ctx.record,))]
        # Only a tag with no text yet: the refresh of a written panel needs its pack read again, and is a batch's work.
        todo = [t for t in mine if t in rule and T.due(conn, t, 10 ** 6)[0] == "write"]
    finally:
        conn.close()
    written, plain, left = 0, 0, 0
    for n, tag in enumerate(todo):
        if S.estimate("panel") > ctx.remaining():
            left = len(todo) - n
            ctx.log(f"panels: the limit leaves no room for {left} more")
            break
        conn = store.reader(ctx.db)
        try:
            tp = P.build_tag(tag, ledger=ctx.ledger, conn=conn, log=lambda *_: None)
            verdict, why = T.due(conn, tag, tp["stats"]["independent"])
        finally:
            conn.close()
        if verdict not in ("write", "rewrite"):
            plain += 1
            continue
        out = W.write_panel(tp, ledger=ctx.ledger, mark={"job": ctx.id})
        if out.get("ok"):
            with store.writer(ctx.db) as wconn:
                T.store_panel(wconn, tag, out, tp, f"{W.WRITER} {W.VERSION}")
            written += 1
        else:
            ctx.job["result"].setdefault("failed_panels", []).append(tag)
    ctx.result(panels={"candidates": len(todo), "written": written, "plain": plain, "left": left})
    ctx.log(f"panels: {written} written, {plain} plain (too few sources), {left} left at the limit")


def paths(ctx: Ctx) -> None:
    """The paths again, over the library (trane-a99): a stored path grows when a track of this record scores into it,
    and a new chain may become a path. The writer is called only for a new path or a changed one. The stage never
    stops a job: with no room under the limit it leaves the paths as they are, and the next ingest looks again."""
    from trane.v2 import paths as P

    room = min(S.estimate("paths"), ctx.remaining())
    if room < S.PATHS_LEAST:
        ctx.log(f"paths: the limit leaves no room ({ctx.remaining():.2f} USD); the paths stay as they are")
        return
    got = P.run(ctx.db, budget=room, ledger=ctx.ledger, log=ctx.log, mark={"job": ctx.id})
    ctx.result(paths={k: got[k] for k in ("kept", "grown", "refused", "failed")})


# ---------------------------------------------------------------------------------------------------- out

def build(ctx: Ctx) -> None:
    from trane.v2 import build as B
    from trane.v2 import portraits

    # The new people of the record (trane-a112). A person with no portrait shows initials: a failure stops nothing.
    try:
        got = portraits.fetch_missing(ctx.db, echo=lambda line: ctx.log(f"portraits: {line}"))
        ctx.log(f"portraits: {len(got['new'])} new, {len(got['none'])} with no picture, {len(got['failed'])} failed")
    except Exception as e:  # noqa: BLE001
        ctx.log(f"portraits: not fetched, {type(e).__name__}: {e}")
    files = B.build()
    snap = store.backup()
    ctx.log(f"build: {len(files)} files; snapshot {snap.name if snap else 'none'}")


def push(ctx: Ctx) -> None:
    p = subprocess.run([str(content.ROOT / "scripts" / "push-cloud.sh"), "--record", ctx.record], cwd=content.ROOT,
                       capture_output=True, text=True, timeout=3 * 3600)
    for line in (p.stdout + p.stderr).strip().splitlines()[-8:]:
        ctx.log(f"push: {line}")
    if p.returncode != 0:
        raise RuntimeError(f"the push failed (exit {p.returncode})")


STAGES = [("resolve", resolve), ("stems", stems), ("evidence", evidence), ("harvest", harvest), ("pack", pack), ("tags", tags),
          ("connect", connect), ("curate", curate), ("eras", eras), ("write", write), ("panels", panels), ("paths", paths), ("build", build), ("push", push)]
