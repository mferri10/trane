"""The ingest pipeline (trane-a96): the job, the runner with fake stages, the hand-over of the requests, the stems
fallback, the resolve of a Jellyfin folder, the texts with their place and reason, the outlier notes."""

import json
import sqlite3
import time

import pytest

import trane.content as content
from trane import home
from trane.v2 import build as v2_build
from trane.v2 import ledger as ledger_mod
from trane.v2 import musicbrainz as mb
from trane.v2 import store, write
from trane.v2.ingest import job as J
from trane.v2.ingest import runner as R
from trane.v2.ingest import settings as S
from trane.v2.ingest import stages as ST


@pytest.fixture
def v2(library, monkeypatch):
    monkeypatch.setattr(store, "BACKUPS", library / "data" / "v2" / "backups")
    monkeypatch.setattr(S, "RETRY", 0)
    with store.writer():
        pass
    return library


def _job(**kw) -> int:
    return J.create("a1", "Tester__1960__Alpha", "Alpha", "Tester", "a seed", "marco", limit=kw.pop("limit", 3.0))


def _record(rid="alpha"):
    with store.writer() as conn:
        conn.execute("INSERT INTO records (id, title, artist, folder, came_from) VALUES (?, 'Alpha', 'Tester', 'Tester__1960__Alpha', 'ingest:1')", (rid,))
        conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration, file) VALUES (?, ?, 'one', 1, 'One', 600, '01 side one.mp3')",
                     (f"{rid}/one", rid))


def paid(usd):
    """A fake stage that writes one ledger line, as a model call does."""
    def fn(ctx):
        ledger_mod._write(ctx.ledger, {"what": "fake", "usd": usd})
    return fn


def resolve_fake(ctx):
    _record()
    J.update(ctx.id, record="alpha")
    ctx.job["record"] = "alpha"


# ---- the runner ---------------------------------------------------------------------------------------------

def test_an_account_with_no_credit_pauses_the_job_and_resume_goes_on(v2):
    from trane.v2.openai_batch import OutOfCredit

    def dry(ctx):
        raise OutOfCredit("OpenAI 429: insufficient_quota")
    jid = _job()
    assert R.run_job(J.get(jid), stages=[("resolve", resolve_fake), ("pack", dry)], echo=None) == "stopped"
    assert "cannot pay" in J.get(jid)["error"] and J.get(jid)["done"] == ["resolve"]
    assert R.run_job(J.get(jid), stages=[("resolve", resolve_fake), ("pack", paid(0.1))], echo=None) == "done"


def test_a_job_runs_every_stage_in_order_and_keeps_its_costs(v2):
    ran = []
    stages = [("resolve", resolve_fake), ("pack", paid(0.2)), ("write", paid(0.5)), ("build", lambda ctx: ran.append("build"))]
    jid = _job()
    assert R.run_job(J.get(jid), stages=stages, echo=None) == "done"
    j = J.get(jid)
    assert j["status"] == "done" and j["record"] == "alpha" and j["stage"] == ""
    assert j["done"] == ["resolve", "pack", "write", "build"] and ran == ["build"]
    assert j["costs"] == {"resolve": 0.0, "pack": 0.2, "write": 0.5, "build": 0.0}
    assert j["cost_usd"] == pytest.approx(0.7)
    assert j["started_at"] and j["finished_at"]
    s = J.summary(j)
    assert s["status"] == "done" and s["cost_usd"] == pytest.approx(0.7) and s["seconds"] >= 0
    assert any("pack done" in line for line in s["log"])


def test_a_failed_stage_runs_again_then_fails_and_resumes_from_it(v2):
    calls = []

    def flaky(ctx):
        calls.append(1)
        raise RuntimeError("MusicBrainz said 503")

    stages = [("resolve", resolve_fake), ("pack", flaky), ("write", paid(0.1))]
    jid = _job()
    for n in range(1, S.TRIES):
        assert R.run_job(R.runnable(), stages=stages, echo=None) == "waiting"
        assert "run" in J.get(jid)["error"] and J.get(jid)["done"] == ["resolve"]
    assert R.run_job(R.runnable(), stages=stages, echo=None) == "failed"
    j = J.get(jid)
    assert j["stage"] == "pack" and "503" in j["error"] and len(calls) == S.TRIES
    assert R.runnable() is None
    R.resume(jid)
    stages[1] = ("pack", paid(0.1))
    assert R.run_job(R.runnable(), stages=stages, echo=None) == "done"
    assert J.get(jid)["done"] == ["resolve", "pack", "write"]
    R.resume(jid, "pack")
    assert J.get(jid)["done"] == ["resolve"] and J.get(jid)["status"] == "queued"
    with pytest.raises(SystemExit):
        R.resume(jid, "nope")


def test_a_wait_hands_the_worker_back_until_its_time(v2):
    def later(ctx):
        raise ST.Wait("the other machine is busy", 600)

    jid = _job()
    assert R.run_job(J.get(jid), stages=[("resolve", resolve_fake), ("stems", later)], echo=None) == "waiting"
    assert R.runnable() is None
    assert R.runnable(now=time.time() + 601)["id"] == jid


def test_a_stage_past_the_limit_stops_the_job(v2):
    def costly(ctx):
        ctx.need(0.5, "the writing")

    jid = _job(limit=1.0)
    status = R.run_job(J.get(jid), stages=[("resolve", resolve_fake), ("pack", paid(0.7)), ("write", costly)], echo=None)
    j = J.get(jid)
    assert status == "stopped" and j["stage"] == "write" and "limit" in j["error"] and "0.70 of 1.00" in j["error"]
    assert R.runnable() is None


def test_a_refused_request_fails_at_once(v2):
    def refuse(ctx):
        raise ST.Refused("the store already holds this folder")

    jid = _job()
    assert R.run_job(J.get(jid), stages=[("resolve", refuse)], echo=None) == "failed"
    assert J.get(jid)["error"].startswith("refused:") and "tries" not in J.get(jid)["result"]


def test_the_hearing_counts_on_the_job(v2):
    from trane.evidence import hearing

    jid = _job()
    ledger_mod._write(hearing.ledger_path(), {"what": "hear", "record": "alpha/one", "usd": 0.25})
    ledger_mod._write(hearing.ledger_path(), {"what": "hear", "record": "other/two", "usd": 9.0})
    assert R.run_job(J.get(jid), stages=[("resolve", resolve_fake), ("evidence", lambda ctx: None)], echo=None) == "done"
    assert J.get(jid)["cost_usd"] == pytest.approx(0.25)


def test_a_restem_runs_the_stems_and_what_reads_them(v2):
    jid = _job()
    stages = [(n, resolve_fake if n == "resolve" else (lambda ctx: None)) for n, _ in ST.STAGES]
    R.run_job(J.get(jid), stages=stages, echo=None)
    R.restem(jid)
    j = J.get(jid)
    assert j["status"] == "queued" and j["result"]["restem"] is True
    assert j["done"] == ["resolve", "harvest", "pack", "curate", "eras", "write", "panels", "paths"]   # no new record: the lists and the paths stay


def test_a_run_held_by_hand_stops_before_the_next_stage(v2, monkeypatch):
    monkeypatch.setattr(ST, "STAGES", [("resolve", resolve_fake), ("build", lambda ctx: None), ("push", paid(0))])
    jid = _job()
    assert R.run_job(J.get(jid), echo=None, until="build") == "stopped"
    assert (J.get(jid)["stage"], J.get(jid)["error"]) == ("push", "held by hand before push")
    R.resume(jid)
    assert R.run_job(R.runnable(), echo=None) == "done" and J.get(jid)["done"] == ["resolve", "build", "push"]


# ---- the requests -------------------------------------------------------------------------------------------

def _request(path, folder="Tester__1960__Alpha"):
    conn = sqlite3.connect(path)
    conn.executescript(home.SCHEMA)
    conn.execute("INSERT INTO ingest_requests (album, title, artist, folder, seed, user, source, at) VALUES ('a1', 'Alpha', 'Tester', ?, "
                 "'heard it', 'marco', 'cloud', 0)", (folder,))
    conn.commit()
    conn.close()


def test_a_request_becomes_a_job_once(v2):
    path = home.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _request(path)
    [jid] = R.take_requests(echo=lambda *a, **k: None)
    assert R.take_requests(echo=lambda *a, **k: None) == []
    j = J.get(jid)
    assert (j["album"], j["folder"], j["seed"], j["user"], j["request"], j["status"]) == ("a1", "Tester__1960__Alpha", "heard it", "marco", 1, "queued")
    row = sqlite3.connect(path).execute("SELECT job, status FROM ingest_requests").fetchone()
    assert row == (str(jid), "taken")


def test_once_takes_the_requests_and_runs_them(v2, monkeypatch):
    _request(home.db_path())
    monkeypatch.setattr(ST, "STAGES", [("resolve", resolve_fake)])
    assert R.once(echo=lambda *a, **k: None) == 1
    assert [j["status"] for j in J.all_jobs()] == ["done"]


# ---- the stems ------------------------------------------------------------------------------------------------

class FakeEvidence:
    def __init__(self):
        self.runs = []

    def select_store(self, sel):
        from trane.evidence import core

        return [core.Track("alpha/one", content.MUSIC_ROOT / "Tester__1960__Alpha" / "01 side one.mp3", core.EVIDENCE / "alpha" / "one")]

    def run(self, t, names, force=False, log=None):
        import os

        self.runs.append((t.key, tuple(names), os.environ.get("TRANE_SEPARATOR"), os.environ.get("TRANE_STEMS_FROM"), force))


def _ctx_with_record():
    jid = _job()
    _record()
    J.update(jid, record="alpha")
    return ST.Ctx(J.get(jid), echo=None)


def test_with_the_graphics_card_off_the_stems_come_from_demucs_at_once(v2, monkeypatch):
    from trane.evidence import core

    fake = FakeEvidence()
    monkeypatch.setattr(core, "select_store", fake.select_store)
    monkeypatch.setattr(core, "run", fake.run)
    monkeypatch.setattr(ST, "gpu_ready", lambda host: (False, "ayler does not answer"))
    ctx = _ctx_with_record()
    ST.stems(ctx)
    assert fake.runs == [("alpha/one", ("stems",), "htdemucs_6s", None, False)]
    assert ctx.job["result"]["separator"] == "htdemucs_6s" and ctx.job["result"]["redo_stems"] is True
    ctx.job["result"]["restem"] = True
    with pytest.raises(ST.Wait):
        ST.stems(ctx)   # a redo waits for the graphics card


def test_with_the_graphics_card_on_the_stems_come_from_it(v2, monkeypatch):
    from trane.evidence import core

    fake = FakeEvidence()
    monkeypatch.setattr(core, "select_store", fake.select_store)
    monkeypatch.setattr(core, "run", fake.run)
    monkeypatch.setattr(ST, "gpu_ready", lambda host: (True, ""))
    got = {}
    monkeypatch.setattr(ST, "gpu_stems", lambda ctx, tracks, folder: got.update(tracks=tracks, folder=folder) or ctx.dir / "stems")
    ctx = _ctx_with_record()
    ST.stems(ctx)
    assert [t["id"] for t in got["tracks"]] == ["alpha/one"] and got["folder"] == "Tester__1960__Alpha"
    assert fake.runs == [("alpha/one", ("stems",), None, str(ctx.dir / "stems"), False)]
    assert ctx.job["result"]["separator"] == "bs-roformer-sw"


@pytest.mark.parametrize("made, separator, redo", [("demucs", "htdemucs_6s", True),
                                                   ("bs-roformer-sw", "bs-roformer-sw", False)])
def test_stems_of_an_earlier_run_keep_the_mark_of_their_separator(v2, monkeypatch, made, separator, redo):
    from trane.evidence import core
    from trane.evidence import stages as ev

    fake = FakeEvidence()
    monkeypatch.setattr(core, "select_store", fake.select_store)
    monkeypatch.setattr(core, "run", fake.run)
    monkeypatch.setattr(core, "fresh", lambda t, name, m: True)
    monkeypatch.setattr(ev, "made_by", lambda t: made)
    monkeypatch.setattr(ST, "gpu_ready", lambda host: pytest.fail("no stems to make"))
    ctx = _ctx_with_record()
    ST.stems(ctx)
    assert fake.runs == []
    assert ctx.job["result"]["separator"] == separator and ctx.job["result"]["redo_stems"] is redo


def test_gpu_ready_reads_the_free_memory(monkeypatch):
    class P:
        def __init__(self, rc, out):
            self.returncode, self.stdout, self.stderr = rc, out, ""

    monkeypatch.setattr(ST, "_ssh", lambda host, script, timeout=30, check=True: P(0, "2000, 16376\n"))
    assert ST.gpu_ready("h") == (True, "")
    monkeypatch.setattr(ST, "_ssh", lambda host, script, timeout=30, check=True: P(0, "14000, 16376\n"))
    assert not ST.gpu_ready("h")[0]
    monkeypatch.setattr(ST, "_ssh", lambda host, script, timeout=30, check=True: P(255, ""))
    assert ST.gpu_ready("h") == (False, "h does not answer")


# ---- the resolve ----------------------------------------------------------------------------------------------

REL = {
    "id": "22222222-2222-2222-2222-222222222222",
    "label-info": [{"label": {"id": "66666666-6666-6666-6666-666666666666", "name": "Testlabel"}}],
    "artist-credit": [{"name": "Tester", "artist": {"id": "55555555-5555-5555-5555-555555555555", "name": "Ann Tester"}}],
    "relations": [],
    "media": [{"position": 1, "tracks": [{
        "position": 1, "title": "Side One", "length": 100000,
        "recording": {"id": "33333333-3333-3333-3333-333333333333", "title": "Side One", "relations": [
            {"target-type": "artist", "type": "instrument", "begin": "1960-05-02", "artist": {"id": "55555555-5555-5555-5555-555555555555", "name": "Ann Tester"}},
            {"target-type": "place", "type": "recorded at", "begin": "1960-05-01", "place": {"id": "p1", "name": "A Studio"}},
            {"target-type": "artist", "type": "producer", "begin": "1960", "artist": {"id": "x", "name": "Pro Ducer"}},
        ]}}]}],
}


def test_resolve_makes_an_ingested_record(v2, monkeypatch):
    folder = content.MUSIC_ROOT / "Tester__1960__Alpha"
    (folder / "01 side one.mp3").rename(folder / "Side One.mp3")
    monkeypatch.setattr(mb, "_fetch", lambda url: pytest.fail(f"network: {url}"))
    monkeypatch.setattr(mb, "search_release_group", lambda title, artist, year=None: {"id": "rg1"} if title == "Alpha" else None)
    monkeypatch.setattr(mb, "match_release", lambda rg, local: (REL, "test"))
    monkeypatch.setattr(mb, "first_label", lambda rg: None)
    monkeypatch.setattr(mb, "release", lambda mbid: REL)
    jid = J.create("a1", "Tester__1960__Alpha", "Alpha (Remastered 2005)", "Tester", "the drone", "marco")
    ctx = ST.Ctx(J.get(jid), echo=None)
    ST.resolve(ctx)
    conn = store.reader()
    r = dict(conn.execute("SELECT * FROM records").fetchone())
    assert (r["id"], r["title"], r["came_from"], r["seed"], r["jellyfin_id"]) == ("alpha", "Alpha", f"ingest:{jid}", "the drone", "a1")
    assert (r["recorded_on"], r["recorded"], r["year"], r["label"]) == ("1960-05-01", "1 May and 2 May 1960", 1960, "Testlabel")
    assert [t["mb_recording"] for t in conn.execute("SELECT * FROM tracks")] == ["33333333-3333-3333-3333-333333333333"]
    assert J.get(jid)["record"] == "alpha"
    # The same job makes it again without harm; another job refuses the folder.
    ST.resolve(ST.Ctx(J.get(jid), echo=None))
    assert store.reader().execute("SELECT count(*) FROM records").fetchone()[0] == 1
    other = J.create("a1", "Tester__1960__Alpha", "Alpha", "Tester")
    with pytest.raises(ST.Refused):
        ST.resolve(ST.Ctx(J.get(other), echo=None))


def test_resolve_refuses_the_folder_that_holds_the_files_of_a_record(v2):
    """trane-a115: a record with nested audio, a record with discs, and two albums below one top folder."""
    shelf = {"karma": ("Leader__1969__Karma", ["Karma/01 one.mp3"]),
             "discs": ("Leader__1970__Discs", ["CD1/01 one.mp3", "CD2/01 two.mp3"]),
             "one": ("Artist/One", ["01 one.mp3"])}
    with store.writer() as conn:
        for rid, (folder, files) in shelf.items():
            conn.execute("INSERT INTO records (id, title, artist, folder, came_from) VALUES (?, ?, 'Leader', ?, 'legacy')", (rid, rid, folder))
            for n, f in enumerate(files, 1):
                conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration, file) VALUES (?, ?, ?, ?, 'T', 60, ?)",
                             (f"{rid}/t{n}", rid, f"t{n}", n, f))
                audio = content.MUSIC_ROOT / folder / f
                audio.parent.mkdir(parents=True, exist_ok=True)
                audio.write_bytes(b"ID3fake")
    for folder, rid in (("Leader__1969__Karma", "karma"), ("Leader__1969__Karma/Karma", "karma"), ("Leader__1970__Discs", "discs"),
                        ("Leader__1970__Discs/CD2", "discs"), ("Artist/One", "one")):
        with pytest.raises(ST.Refused, match=f"as the record {rid} "):
            ST.resolve(ST.Ctx(J.get(J.create("a1", folder, "Karma", "Leader")), echo=None))
    conn = store.reader()
    assert conn.execute("SELECT count(*) FROM records").fetchone()[0] == len(shelf)
    assert ST.holders(conn, "Artist/Two") == ST.holders(conn, "Artist") == []


def test_resolve_refuses_a_folder_with_no_audio(v2):
    jid = J.create("a1", "Other__Folder", "Other", "Someone")
    with pytest.raises(ST.Refused):
        ST.resolve(ST.Ctx(J.get(jid), echo=None))


def test_small_parts_of_the_resolve(v2):
    assert ST.clean_title("Machine Gun (Remastered 2007)") == "Machine Gun"
    assert ST.clean_title("Live at the Five Spot (Deluxe Edition)") == "Live at the Five Spot"
    assert ST.clean_title("Out to Lunch!") == "Out to Lunch!"
    assert ST.recorded_words(["1959-03-02", "1959-04-22"]) == "2 March and 22 April 1959"
    assert ST.recorded_words(["1961-12-31", "1962-01-02"]) == "31 December 1961; 2 January 1962"
    assert mb.session_dates(REL) == ["1960-05-01", "1960-05-02"]
    _record()
    conn = store.reader()
    assert ST.record_id(conn, "Alpha", "Tester", None) == "tester-alpha"
    assert ST.record_id(conn, "Beta", "Tester", {"id": "beta-canon"}) == "beta-canon"


# ---- the texts ------------------------------------------------------------------------------------------------

TEXTS = {
    "writer": "openai/gpt-6.3-astra", "version": "write-5",
    "essay": {"ok": True, "text": "An essay.", "foot": [{"id": "critic-1961"}], "track": None},
    "featured": {"ok": False, "text": "Bad.", "track": "one", "problems": [{"what": "a name"}]},
    "notes": {"one": {"ok": False, "notes": [{"text": "A note.", "t": 65.0, "where": "the theme returns", "reason": "outlier",
                                              "foot": []}],
                      "failed": [{"text": "Another.", "problems": [{"what": "a time"}]}]}},
}


def test_text_rows_keep_the_place_and_the_reason_and_leave_failures_on_the_job():
    rows, failed = ST.text_rows("alpha", TEXTS)
    assert [(r["kind"], r["track"], r["t"], r["place"], r["reason"], r["sources"]) for r in rows] == [
        ("essay", None, None, None, None, ["source:critic-1961"]),
        ("note", "alpha/one", 65.0, "the theme returns", "outlier", [])]
    assert [(f["kind"], f["track"]) for f in failed] == [("featured", "alpha/one"), ("note", "alpha/one")]


def test_the_bundle_gives_a_note_its_place_reason_and_foot(v2):
    _record()
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, kind, title, author, year, url) VALUES ('critic-1961', 'review', 'A Review', 'Carl Critic', 1961, 'https://x')")
        conn.execute("INSERT INTO texts (kind, record, track, t, body, sources, written_by, place, reason) VALUES "
                     "('note', 'alpha', 'alpha/one', 65, 'A note.', '[\"source:critic-1961\"]', 'w', 'the theme returns', 'source')")
    v2_build.build()
    rec = json.loads((v2_build.BUILD / "record" / "alpha.json").read_text())
    [t] = rec["texts"]
    assert (t["where"], t["reason"], t["t"]) == ("the theme returns", "source", 65)
    assert t["sources"] == [{"id": "critic-1961", "short": "Carl Critic 1961", "cite": t["sources"][0]["cite"], "url": "https://x"}]
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            conn.execute("INSERT INTO texts (kind, record, body, sources, written_by, reason) VALUES ('note', 'alpha', 'x', '[]', 'w', 'whim')")


# ---- the outliers ---------------------------------------------------------------------------------------------

def _rank(name, share, start=60.0, track="alpha/one", place=1, of=300):
    return {"track": track, "name": name, "share": share, "t_start": start, "t_end": None if start is None else start + 30,
            "place": place, "of": of}


def test_outliers_take_the_far_ends_with_words_once():
    got = write.outliers([_rank("grid_share", 0.01), _rank("tempo", 0.5), _rank("rate.piano", 0.99), _rank("density.piano", 0.97),
                          _rank("harmony_rate", 0.995), _rank("bass_walk", 0.98, start=None)])
    assert [(o["id"], o["name"], o["end"], o["words"]) for o in got["one"]] == [
        ("o1", "grid_share", "low", "almost no steady beat"), ("o2", "rate.piano", "high", "one of the busiest pianos")]


SECTIONS = [{"start": 0.0, "kind": "intro", "lead": "band", "change": [], "what": "The band plays."},
            {"start": 65.0, "kind": "solo", "lead": "piano", "change": ["lead"], "what": "The piano leads."}]


def _pack():
    return {"record": "alpha", "claims": [], "sources": {}, "facts": {
        "title": "Alpha", "artist": "Tester", "recorded": "1960", "label": "Testlabel", "players": [],
        "tracks": [{"slug": "one", "title": "One", "minutes": 10}]}}


def test_an_outlier_note_needs_its_id_and_a_time_in_its_window():
    outs = write.outliers([_rank("grid_share", 0.01, start=60.0)])["one"]
    ok, bad = write._placed({"t": "1:05", "reason": "outlier", "used": ["o1"]}, [], SECTIONS, _pack(), "one", outs)
    assert bad == [] and ok["reason"] == "outlier" and ok["t"] == 65.0 and ok["outlier"]["name"] == "grid_share"
    _, bad = write._placed({"t": "1:05", "reason": "outlier", "used": []}, [], SECTIONS, _pack(), "one", outs)
    assert [b["kind"] for b in bad] == ["reason"]
    _, bad = write._placed({"t": "0:00", "reason": "outlier", "used": ["o1"]}, [], SECTIONS, _pack(), "one", outs)
    assert any("window" in b["what"] for b in bad)
    _, bad = write._placed({"t": "1:05", "reason": "outlier", "used": ["o1"]}, [], SECTIONS, _pack(), "one", None)
    assert any('"source" or "form"' in b["what"] for b in bad)   # no outliers given: the reason does not exist


def test_the_notes_call_shows_the_outliers_only_with_a_map():
    outs = write.outliers([_rank("grid_share", 0.01)])["one"]
    pack = _pack() | {"featured": None}
    msgs = write.messages(pack, "notes", "one", sections=SECTIONS, outliers=outs)
    assert "[o1] 1:00 to 1:30: almost no steady beat." in msgs[1]["content"] and '"outlier"' in msgs[1]["content"]
    plain = write.messages(pack, "notes", "one", sections=SECTIONS)
    assert "outlier" not in plain[1]["content"]
    assert "outlier" not in write.messages(pack, "notes", "one", outliers=outs)[1]["content"]


def test_a_pack_reads_only_texts_the_store_can_cite():
    from trane.v2 import pack as P

    said = []
    found = [{"source": "known-1990-a", "id": 1}, {"source": "unknown-1989-b", "id": 2}, {"source": "unknown-1989-b", "id": 3}]
    assert P.citable(found, {"known-1990-a": {}}, said.append) == [{"source": "known-1990-a", "id": 1}]
    assert said == ["  2 passages of 1 texts with no bibliographic record left out: unknown-1989-b"]
