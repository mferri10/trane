"""The canon batch (trane-a100): the writer's calls as batches on OpenAI's own key, the lanes and the hold of the driver,
the stages that run once for the whole batch, the claims in the pack of a record."""

import json

import pytest

import trane.content as content
from trane.ask import model
from trane.v2 import claim_sets, import_legacy, originals, store, write
from trane.v2 import ledger as ledger_mod
from trane.v2 import openai_batch as O
from trane.v2.ingest import batch as B
from trane.v2.ingest import job as J
from trane.v2.ingest import runner as R
from trane.v2.ingest import settings as S
from trane.v2.ingest import stages as ST

ASTRA = "openai/gpt-6.3-astra"


class FakeOpenAI:
    """The files and the batches of OpenAI in memory. `answer(body)` gives the text; `refuse` holds batch errors to come."""

    def __init__(self, answer, refuse=(), lose=()):
        self.answer, self.refuse, self.lose = answer, list(refuse), set(lose)
        self.files, self.batches, self.sent = {}, {}, []

    def __call__(self, path, data=None, kind="", timeout=0):
        if path == "/files":
            text = data.decode().split("application/jsonl\r\n\r\n")[1].split("\r\n--")[0]
            self.files[f"f{len(self.files)}"] = text
            return json.dumps({"id": f"f{len(self.files) - 1}"}).encode()
        if path == "/batches":
            lines = [json.loads(x) for x in self.files[json.loads(data)["input_file_id"]].splitlines()]
            bid = f"b{len(self.batches)}"
            self.sent.append(len(lines))
            if self.refuse:
                self.batches[bid] = {"id": bid, "status": "failed", "errors": {"data": [{"code": self.refuse.pop(0)}]}}
            else:
                out, bad = [], []
                for x in lines:
                    if x["custom_id"] in self.lose:
                        continue
                    text = self.answer(x["body"])
                    if text is None:
                        bad.append({"custom_id": x["custom_id"], "response": None, "error": {"code": "server_error"}})
                        continue
                    out.append({"custom_id": x["custom_id"], "error": None, "response": {"status_code": 200, "body": {
                        "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}}})
                self.files[bid + "o"], self.files[bid + "e"] = ("\n".join(map(json.dumps, x)) for x in (out, bad))
                self.batches[bid] = {"id": bid, "status": "completed", "output_file_id": bid + "o", "error_file_id": bid + "e" if bad else None}
            return json.dumps({"id": bid}).encode()
        if path.startswith("/files/"):
            return self.files[path.split("/")[2]].encode()
        return json.dumps(self.batches[path.split("/")[2]]).encode()


def _msgs(text):
    return [{"role": "user", "content": text}]


def _run(tmp_path, fake, items, ledger=None):
    replies = O.Replies(tmp_path / "replies")

    def fn(chat):
        out = {}
        for i in items:
            try:
                out[i] = ledger_mod.call(ASTRA, _msgs(i), ledger=ledger, what="essay", chat=chat)
            except ledger_mod.Pending:
                pass
            except model.ModelError as e:
                out[i] = str(e)
        return out
    return O.rounds(fn, replies, log=lambda *_: None, sleep=lambda s: None, request=fake)


# ---- the batch route ----------------------------------------------------------------------------------------


def test_the_calls_go_in_one_batch_at_half_the_price_and_are_billed_once(tmp_path):
    fake, ledger = FakeOpenAI(lambda body: json.dumps({"text": body["messages"][0]["content"].upper()})), tmp_path / "ledger.jsonl"
    assert _run(tmp_path, fake, ["a", "b"], ledger) == {"a": {"text": "A"}, "b": {"text": "B"}}
    assert fake.sent == [2]
    rows = ledger_mod.rows(ledger)
    assert [r["usd"] for r in rows] == [pytest.approx((1000 * 8 + 100 * 40) / 1e6 / 2)] * 2
    assert _run(tmp_path, fake, ["a", "b"], ledger)["a"] == {"text": "A"}   # a second run: the answers are on disk
    assert fake.sent == [2] and len(ledger_mod.rows(ledger)) == 2


def test_the_body_has_no_cap_on_the_output():
    body = O.body_of(ASTRA, _msgs("x"))
    assert body["model"] == "gpt-6.3-astra" and not [k for k in body if "max" in k]


def test_a_full_queue_sends_the_batch_again_in_halves(tmp_path):
    fake = FakeOpenAI(lambda body: '{"ok": 1}', refuse=["token_limit_exceeded"])
    assert len(_run(tmp_path, fake, list("abcd"))) == 4
    assert fake.sent == [4, 2, 2]


def test_no_credit_stops_the_run(tmp_path):
    with pytest.raises(O.OutOfCredit):
        _run(tmp_path, FakeOpenAI(lambda body: "{}", refuse=["insufficient_quota"]), ["a"])


def test_a_call_with_no_answer_goes_again_then_its_error_stands(tmp_path):
    fake = FakeOpenAI(lambda body: None if body["messages"][0]["content"] == "bad" else "{}")
    got = _run(tmp_path, fake, ["bad", "good"])
    assert got["good"] == {} and "no answer in 3 batches" in got["bad"]
    assert fake.sent == [2, 1, 1]


def test_a_batch_in_flight_is_awaited_by_the_next_run(tmp_path):
    fake = FakeOpenAI(lambda body: "{}")
    replies = O.Replies(tmp_path / "replies")
    call = (ASTRA, _msgs("a"), "low")
    key = O.key_of(*call)
    bid = O.submit({key: call}, fake)
    replies.batches[bid] = {"calls": {key: call}}
    replies.save_batches()
    assert _run(tmp_path, fake, ["a"]) == {"a": {}}
    assert fake.sent == [1]


def _pack():
    return {"version": "pack-1", "record": "alpha", "reader": "r", "featured": "one", "sources": {}, "claims": [
        {"id": "c1", "text": "The band plays slowly.", "about": "track", "track": "one", "moment": None, "topic": "form", "kind": "fact",
         "weight": 1, "sources": [], "support": []}],
        "facts": {"id": "alpha", "title": "Alpha", "artist": "Tester", "recorded": "1960", "label": "", "year": 1960, "players": [],
                  "tracks": [{"title": "One", "slug": "one", "minutes": 5}, {"title": "Two", "slug": "two", "minutes": 5}]}}


def test_the_notes_of_the_featured_track_wait_for_its_text(tmp_path):
    seen = []

    def answer(body):
        ask = body["messages"][1]["content"]
        kind = "featured" if "Write the text of the featured track" in ask else "essay" if "Write the essay" in ask else "notes"
        seen.append((kind, "This is the featured track" in ask))
        return json.dumps({"notes": []} if kind == "notes" else {"text": "The band plays slowly.", "used": ["c1"]})
    fake, replies = FakeOpenAI(answer), O.Replies(tmp_path / "replies")

    def fn(chat):
        try:
            return write.write_record(_pack(), chat=chat, log=lambda *_: None)
        except ledger_mod.Pending:
            return None
    got = O.rounds(fn, replies, log=lambda *_: None, sleep=lambda s: None, request=fake)
    assert got["essay"]["ok"] and got["featured"]["ok"] and got["notes"]["one"]["ok"]
    assert sorted(seen) == [("essay", False), ("featured", False), ("notes", True)] and fake.sent == [2, 1]


# ---- the driver ---------------------------------------------------------------------------------------------


@pytest.fixture
def v2(library, monkeypatch):
    monkeypatch.setattr(store, "BACKUPS", library / "data" / "v2" / "backups")
    monkeypatch.setattr(S, "RETRY", 0)
    with store.writer() as conn:
        conn.execute("INSERT INTO records (id, title, artist, folder, came_from) VALUES ('alpha', 'Alpha', 'Tester', 'Tester__1960__Alpha', 'legacy')")
        conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration, file) VALUES ('alpha/one', 'alpha', 'one', 1, 'One', 600, 'x.mp3')")
    return library


def _state(v2, **kw):
    state = {"name": "t", "budget": 5.0, "entries": [{"id": "alpha", "artist": "Tester", "title": "Alpha", "mbid": "m1"},
                                                     {"id": "lost", "artist": "Nobody", "title": "Lost", "mbid": "m2"}]} | kw
    B.save(state)
    return state


def _fake_stages(ran, fail=()):
    def stage(name):
        def fn(ctx):
            ran.append((ctx.id, name))
            if name in fail:
                raise RuntimeError("broken")
        return name, fn
    return [stage(n) for n in ("resolve", "stems", "evidence", "harvest", "pack", "tags", "connect", "newcomer", "write")]


def _jobs(n, **result):
    ids = [J.create("", "Tester__1960__Alpha", f"R{i}") for i in range(n)]
    for i in ids:
        J.update(i, status="stopped", record="alpha", result={"batch": "t"} | result)
    return ids


def test_enlist_takes_the_records_with_audio_and_names_the_others(v2, monkeypatch):
    folder = content.MUSIC_ROOT / "Tester__1960__Alpha"
    folder.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("trane.v2.import_legacy.shelf_tracks", lambda f: [1])
    state = _state(v2)
    got = B.enlist(state, {}, log=lambda *_: None)
    assert len(got["made"]) == 1 and state["missing"] == ["lost"]
    j = J.get(got["made"][0])
    assert j["record"] == "alpha" and "resolve" in j["done"] and j["status"] == "stopped"
    assert B.enlist(state, {}, log=lambda *_: None)["made"] == []   # once per record


def test_the_unit_leaves_the_jobs_of_a_batch_alone(v2):
    _state(v2)
    i, = _jobs(1)
    J.update(i, status="queued")
    assert R.runnable() is None


def test_the_first_half_stops_at_the_hold_and_a_failure_stops_only_its_job(v2):
    _state(v2)
    a, b = _jobs(2)
    ran = []
    good, bad = _fake_stages(ran), _fake_stages(ran, fail=("harvest",))

    def spawn(jid, stage, name):
        R.run_job(J.get(jid), stages=bad if jid == b else good, until=stage, echo=None)
    got = B.first_half("t", spawn=spawn, log=lambda *_: None, stages=good)
    assert got == {"at the hold": 1, "failed": 1}
    assert J.get(a)["done"] == ["resolve", "stems", "evidence", "harvest", "pack", "tags"]
    assert J.get(b)["done"] == ["resolve", "stems", "evidence"] and ran.count((b, "harvest")) == S.TRIES
    assert not [x for x in ran if x[1] == "connect"]


def test_the_first_half_stops_at_the_budget(v2):
    _state(v2, budget=0.1)
    i, = _jobs(1)

    def spawn(jid, stage, name):
        ledger_mod._write(J.ledger(jid), {"what": "x", "model": "deepseek/x", "usd": 0.2})
        R.run_job(J.get(jid), stages=_fake_stages([]), until=stage, echo=None)
    assert B.first_half("t", spawn=spawn, log=lambda *_: None, stages=_fake_stages([])) == {"stopped at the budget": 1}
    assert J.get(i)["done"] == ["resolve"]


def test_the_second_half_runs_a_whole_stage_once_and_an_unknown_one_per_job(v2):
    _state(v2)
    ids = _jobs(2)
    for i in ids:
        J.update(i, done=["resolve", "stems", "evidence", "harvest", "pack", "tags"])
    ran, once = [], []
    whole = {"connect": lambda b: once.append("connect"), "write": lambda b: once.append("write")}
    kw = {"stages": _fake_stages(ran), "whole": whole, "again": lambda b: None, "log": lambda *_: None}
    assert B.second_half("t", until="connect", **kw) == "held"
    assert once == ["connect"] and ran == []
    assert B.second_half("t", **kw) == "done"
    assert once == ["connect", "write"] and ran == [(i, "newcomer") for i in ids]
    assert {J.get(i)["status"] for i in ids} == {"done"}


def test_no_credit_pauses_the_second_half_and_it_goes_on_later(v2):
    _state(v2)
    i, = _jobs(1)
    J.update(i, done=["resolve", "stems", "evidence", "harvest", "pack", "tags", "connect", "newcomer"])

    def dry(b):
        raise O.OutOfCredit("no money")
    kw = {"stages": _fake_stages([]), "again": lambda b: None, "log": lambda *_: None}
    assert B.second_half("t", whole={"write": dry}, **kw) == "paused"
    assert "write" not in J.get(i)["done"]
    assert B.second_half("t", whole={"write": lambda b: None}, **kw) == "done"


def test_the_money_of_the_writer_counts_apart_on_openrouter(v2, monkeypatch):
    monkeypatch.setenv("TRANE_MODELS", "openrouter")
    _state(v2)
    i, = _jobs(1)
    for m, usd in (("deepseek/x", 0.2), (ASTRA, 0.7)):
        ledger_mod._write(J.ledger(i), {"what": "x", "model": m, "usd": usd})
    J.update(i, costs={"evidence": 0.3})
    assert B.spent("t") == pytest.approx(0.5)
    assert "OpenRouter 0.50 USD, OpenAI 0.70 USD" in B.report("t")


# ---- the claims in the pack of a record, the legacy import ---------------------------------------------------


def test_the_claims_about_a_record_come_in_the_shape_of_the_pack(v2):
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, title, kind) VALUES ('s1', 'A book', 'book')")
        cols = ("id", "source", "chapter_title", "pages", "relation", "side", "subject", "subject_kind", "subject_record", "object", "object_kind",
                "line", "quote", "speaker", "weight", "made_by", "grp", "voices")
        conn.execute(f"INSERT INTO claims ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     ("k1", "s1", "", "3", "first", "music", "Alpha", "record", "alpha", "free time", "idea", "Alpha was the first record in free time.",
                      "the first record in free time", "", 3, "test", "k1", 1))
    conn = store.reader()
    got = claim_sets.for_pack(conn, "", rows=claim_sets.of_record(conn, "alpha"))
    assert [(c["about"], c["track"], c["source"], c["relation"]) for c in got] == [("record", None, "s1", "first")]


def test_a_legacy_import_keeps_what_the_pipeline_wrote(v2):
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, title, kind) VALUES ('s1', 'A book', 'book')")
        conn.execute("INSERT INTO texts (kind, record, body, sources, written_by) VALUES ('essay', 'alpha', 'The essay.', '[]', 'w')")
        conn.execute("INSERT INTO record_sources (record, source, how, ref, made_by) VALUES ('alpha', 's1', 'select', 'q', 'h')")
        imp = import_legacy.Import(conn, log=lambda *_: None)
        paid = imp.paid([{"id": "alpha"}])
        imp.clear([{"id": "alpha"}], whole=False)
        assert conn.execute("SELECT count(*) FROM texts").fetchone()[0] == 0
        conn.execute("INSERT INTO records (id, title, artist, folder, came_from) VALUES ('alpha', 'Alpha', 'Tester', 'x', 'legacy')")
        imp.put_back(paid)
        assert conn.execute("SELECT body FROM texts").fetchone()[0] == "The essay."
        assert conn.execute("SELECT count(*) FROM record_sources").fetchone()[0] == 1


def test_a_failure_of_the_card_leaves_the_vectors_to_the_home_machine(v2, monkeypatch):
    lines = []
    ctx = ST.Ctx(J.get(_jobs(1)[0]), echo=None)
    ctx.log = lines.append
    monkeypatch.setattr(ST, "gpu_ready", lambda host: (False, "ayler does not answer"))
    assert ST.gpu_embed(ctx, []) is None and "run at home" in lines[0]


def test_a_box_on_the_shelf_gives_only_the_tracks_of_the_original_album(v2):
    folder = content.MUSIC_ROOT / "Tester__1960__Alpha_Box"
    folder.mkdir(parents=True)
    for n in ("01 One (take 2).mp3", "02 Two.mp3", "03 One.mp3"):
        (folder / n).write_bytes(b"")
    assert len(import_legacy.shelf_tracks(folder)) == 3
    listing = content.CONTENT / "originals.yaml"
    listing.write_text("Tester__1960__Alpha_Box:\n  tracks:\n  - 03 One.mp3\n  - 02 Two.mp3\n")
    assert [t["file"] for t in import_legacy.shelf_tracks(folder)] == ["03 One.mp3", "02 Two.mp3"]   # in the order of the album
    listing.write_text("Tester__1960__Alpha_Box:\n  tracks:\n  - 04 Gone.mp3\n")
    with pytest.raises(ValueError, match="04 Gone.mp3"):
        import_legacy.shelf_tracks(folder)


def test_the_store_drops_the_tracks_of_the_box_and_keeps_their_quotes(v2):
    (content.CONTENT / "originals.yaml").write_text("Tester__1960__Alpha:\n  tracks:\n  - z.mp3\n  - x.mp3\n")
    with store.writer() as conn:
        conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration, file) VALUES ('alpha/zero', 'alpha', 'zero', 0, 'Zero', 60, 'y.mp3')")
        conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration, file) VALUES ('alpha/two', 'alpha', 'two', 2, 'Two', 60, 'z.mp3')")
        conn.execute("UPDATE records SET featured = 'zero' WHERE id = 'alpha'")
        conn.execute("INSERT INTO sources (id, title, kind) VALUES ('s1', 'A book', 'book')")
        conn.execute("INSERT INTO quotes (id, source, quote, record, track, t) VALUES ('q', 's1', 'Zero is short', 'alpha', 'alpha/zero', 3)")
        conn.execute("INSERT INTO paths (id, title) VALUES ('p', 'A path')")
        conn.execute("INSERT INTO path_steps (path, position, track) VALUES ('p', 1, 'alpha/zero')")
        conn.execute("INSERT INTO tag_classes (key, tag, record, track, ref, source, text, relation, named_by, words, model) VALUES "
                     "('k', 'style:bebop', 'alpha', 'alpha/zero', 'quote:q', 's1', 'Zero is bebop', 'applies', 'critic', 'is bebop', 'm')")
        conn.execute("INSERT INTO tags (id, type, name, clip) VALUES ('term:riff', 'term', 'Riff', '{\"track\": \"alpha/zero\"}'), "
                     "('term:head', 'term', 'Head', '{\"track\": \"alpha/two\"}'), ('person:w', 'person', 'W', NULL)")
        conn.execute("INSERT INTO work_credits (mb_work, tag, role, fact) VALUES ('w-gone', 'person:w', 'composer', 'mb:work/w-gone')")
        conn.execute("INSERT INTO factors (id, grain, a, b, layer, direction, strength, evidence, made_by) VALUES "
                     "(77, 'track', 'alpha/zero', 'beta/x', 'sound', 'aligned', 1, '[\"feature:1\"]', 'm')")
        said = [{"text": "Zero is fast.", "grounds": ["factor:77"]}, {"text": "Both swing.", "grounds": ["record:alpha"]}]
        conn.execute("INSERT INTO texts (kind, a, b, head, body, sources, written_by, written_at, sentences) VALUES ('connection', 'alpha', 'beta', 'Swing', 'Zero is fast. Both swing.', '[]', 'm', '2026-01-01', ?)", (json.dumps(said),))
        conn.execute("INSERT INTO curated (record, other, list, position, basis, pinned, points, tracks, made_by, day) VALUES "
                     "('alpha', 'beta', 'alike', 1, 'memory', 1, '[{\"text\": \"Swing.\", \"grounds\": []}, {\"text\": \"Zero.\", \"grounds\": [{\"ref\": \"factor:77\"}]}]', '[{\"a\": \"alpha/zero\", \"b\": \"alpha/two\"}]', 'm', '2026-01-01')")
        assert originals.apply(conn) == {"alpha": {"dropped": ["zero"], "paths": ["p"]}}
        assert originals.apply(conn) == {}
        assert [tuple(r) for r in conn.execute("SELECT id, position FROM tracks ORDER BY position")] == [("alpha/two", 1), ("alpha/one", 2)]
        assert tuple(conn.execute("SELECT record, track FROM quotes WHERE id = 'q'").fetchone()) == ("alpha", None)
        assert conn.execute("SELECT featured FROM records").fetchone()[0] is None
        assert conn.execute("SELECT count(*) FROM paths").fetchone()[0] == 0
        assert [tuple(r) for r in conn.execute("SELECT id, clip IS NULL FROM tags WHERE type = 'term' ORDER BY id")] == [("term:head", 0), ("term:riff", 1)]
        assert conn.execute("SELECT count(*) FROM work_credits WHERE mb_work = 'w-gone'").fetchone()[0] == 0
        assert tuple(conn.execute("SELECT pinned, tracks, json_array_length(points) FROM curated").fetchone()) == (0, "[]", 1)
        assert conn.execute("SELECT body FROM texts WHERE kind = 'connection'").fetchone()[0] == "Both swing."
        assert tuple(conn.execute("SELECT relation, track, words FROM tag_classes").fetchone()) == ("mentions", None, "")   # `tags assign` runs


def test_a_track_that_the_folder_lacks_comes_from_another_folder(v2, monkeypatch):
    here, there = content.MUSIC_ROOT / "Tester__1960__Alpha", content.MUSIC_ROOT / "Tester__2003__Alpha_Remaster"
    for d, n in ((here, "x.mp3"), (there, "01 First.mp3"), (there, "02 One.mp3")):
        d.mkdir(parents=True, exist_ok=True)
        (d / n).write_bytes(b"")
    (content.CONTENT / "originals.yaml").write_text(
        "Tester__1960__Alpha:\n  tracks:\n  - file: ../Tester__2003__Alpha_Remaster/01 First.mp3\n    title: First\n  - x.mp3\n")
    assert [(t["file"], t["title"]) for t in import_legacy.shelf_tracks(here)] == [
        ("../Tester__2003__Alpha_Remaster/01 First.mp3", "First"), ("x.mp3", "x")]
    monkeypatch.setattr(originals.mb, "release", lambda i: None)
    with store.writer() as conn:
        conn.execute("UPDATE records SET folder = 'Tester__1960__Alpha' WHERE id = 'alpha'")
        assert originals.apply(conn) == {"alpha": {"added": ["first"]}}
        assert originals.apply(conn) == {}
        assert [tuple(r) for r in conn.execute("SELECT id, position FROM tracks ORDER BY position")] == [("alpha/first", 1), ("alpha/one", 2)]
        assert [r["id"] for r in ST.holders(conn, "Tester__2003__Alpha_Remaster")] == ["alpha"]   # no second record from that folder
    assert content.shelf_path("Tester__1960__Alpha", "../Tester__2003__Alpha_Remaster/01 First.mp3") == "Tester__2003__Alpha_Remaster/01 First.mp3"


def test_an_incomplete_tag_pack_is_built_again(monkeypatch, tmp_path):
    from trane.v2 import pack as P

    class FakeBatch:
        name, db, dir, ledger, log = "x", None, tmp_path, tmp_path / "l.jsonl", staticmethod(lambda *_: None)

        def rounds(self, fn):
            fn(None)   # the first round: every call is noted, none is answered
            return fn(lambda *_, **__: None)

    built = []

    def build_tag(tag, reader, chat, **_):
        assert reader.startswith("openai/")
        if chat is None:
            raise ledger_mod.Pending(tag)
        built.append(tag)
        cut = tag == "tune:b" and built.count(tag) == 1
        return {"tag": tag, "stats": {"failed": [{"batch": "group:record", "error": "cut off"}] if cut else [], "independent": 3}}

    monkeypatch.setattr(P, "build_tag", build_tag)
    monkeypatch.setattr(P, "tag_facts", lambda conn, tag: {})
    monkeypatch.setattr(P, "tag_passages", lambda f: [])
    monkeypatch.setattr(store, "reader", lambda *_: type("C", (), {"close": lambda self: None})())
    B.tag_packs(FakeBatch(), ["tune:a", "tune:b"])
    B.tag_packs(FakeBatch(), ["tune:a", "tune:b"])
    B.tag_packs(FakeBatch(), ["tune:a", "tune:b"])
    assert sorted(built) == ["tune:a", "tune:b", "tune:b"]


def test_a_batch_can_refuse_every_call_on_openrouter(monkeypatch):
    monkeypatch.setenv("TRANE_NO_OPENROUTER", "1")
    with pytest.raises(model.ModelError, match="no call on OpenRouter"):
        model._post_once({"model": "deepseek/deepseek-v4.1-flash"})
