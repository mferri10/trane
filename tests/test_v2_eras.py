"""The eras (trane-a120): the tables, the first load, the pack, the check of an answer, the filer, the moves, the ingest
stage, the bundle and the check of the store. No test calls a model."""

import copy
import datetime
import json
import sqlite3

import pytest
import yaml

from trane.ask import model
from trane.v2 import build as v2_build
from trane.v2 import check as v2_check
from trane.v2 import eras, store
from trane.v2.ingest import job as J
from trane.v2.ingest import settings as S
from trane.v2.ingest import stages as ST

RECORDS = [("ra", "Alpha Suite", "Ann Tester", 1956), ("rb", "Beta Blues", "Bob Other", 1958), ("rc", "Gamma Rays", "Cy Third", 1962),
           ("rd", "Delta Days", "Dee Solo", 1965), ("new", "Neon Nights", "Eve Newer", 1985)]
FIRST = {"day": "2026-12-27", "eras": [
    {"id": "hard-bop", "name": "Hard bop", "from": 1954, "to": 1965, "scope": "Blues in the small group.", "tags": ["era:hard-bop"],
     "records": {"ra": {"why": "A critic says hard bop.", "refs": ["quote:q-hard"]}, "rb": {"why": "The blues lead it.", "memory": True}}},
    {"id": "free-jazz", "name": "Free jazz", "from": 1956, "to": 1967, "scope": "The chords no longer lead.", "tags": ["style:free-jazz"],
     "records": {"rc": {"why": "No chords.", "refs": ["facts"]}, "rd": {"why": "No beat.", "refs": ["facts"]}}}]}
FOUND = {"new": {"name": "Neon revival", "from": 1981, "to": 1999, "scope": "Young players of the eighties.", "tags": ["style:post-bop"]},
         "nearest": [{"era": "hard-bop", "why": "Two decades earlier."}, {"era": "free-jazz", "why": "It keeps the chords."}],
         "moves": [], "reason": "A young band looks back.", "refs": ["facts"], "memory": True}


@pytest.fixture
def db(library, monkeypatch):
    path = library / "data" / "v2" / "trane.sqlite"
    monkeypatch.setattr(store, "DB", path)
    monkeypatch.setattr(store, "DIR", path.parent)
    monkeypatch.setattr(eras, "LEDGER", path.parent / "eras-ledger.jsonl")
    monkeypatch.setattr(v2_build, "BUILD", library / "data" / "build-v2")
    first = library / "eras_first.yaml"
    first.write_text(yaml.safe_dump(FIRST))
    monkeypatch.setattr(eras, "FIRST", first)
    with store.writer() as conn:
        for rid, title, artist, year in RECORDS:
            conn.execute("INSERT INTO records (id, title, artist, year, recorded_on, came_from) VALUES (?, ?, ?, ?, ?, 'ingest:1')",
                         (rid, title, artist, year, f"{year}-05-01"))
            conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, ?, 'one', 1, ?, 300)", (f"{rid}/one", rid, f"{title} one"))
        for tag, name in (("era:hard-bop", "Hard bop"), ("style:free-jazz", "Free jazz"), ("style:post-bop", "Post-bop")):
            conn.execute("INSERT INTO tags (id, type, name) VALUES (?, ?, ?)", (tag, tag.split(":")[0], name))
        for sid, author in (("carl", "Carl Critic"), ("dora", "Dora Critic")):
            conn.execute("INSERT INTO sources (id, kind, title, author, year) VALUES (?, 'book', 'On Jazz', ?, 1960)", (sid, author))
        for qid, source, rid, words in (("q-hard", "carl", "ra", "a hard bop date"), ("q-free", "carl", "ra", "already free jazz"),
                                        ("q-free-2", "dora", "ra", "free jazz to me"), ("q-not", "dora", "rb", "never free jazz")):
            conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES (?, ?, ?, ?, 1)", (qid, source, words, rid))
        store.add_tagging(conn, "era:hard-bop", "ra", "quote", "quote:q-hard", named_by="critic")
        store.add_tagging(conn, "style:free-jazz", "ra", "quote", "quote:q-free", named_by="critic")
        store.add_tagging(conn, "style:free-jazz", "ra", "quote", "quote:q-free-2", named_by="critic")
        store.add_tagging(conn, "style:free-jazz", "rb", "quote", "quote:q-not", dissent="denies")
        store.add_tagging(conn, "style:post-bop", "new", "quote", "quote:q-hard", named_by="critic")
    return path


@pytest.fixture
def filled(db):
    with store.writer() as conn:
        eras.load(conn)
    return db


def home(rid):
    conn = store.reader()
    try:
        row = conn.execute("SELECT * FROM era_records WHERE record = ?", (rid,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def the_pack(rid="new"):
    conn = store.reader()
    try:
        return eras.pack(conn, rid)
    finally:
        conn.close()


def chat_of(*answers, usd=0.04):
    """A model that gives these answers, one per call. An exception in the list is raised."""
    left, seen = list(answers), []

    def chat(model_id, messages, **kw):
        seen.append(messages)
        a = left.pop(0)
        if isinstance(a, Exception):
            raise a
        return {"message": {"content": json.dumps(a)}, "usage": {}, "cost": usd, "finish": "stop"}

    chat.seen = seen
    return chat


# ---- the tables and the first load ------------------------------------------------------------------------------

def test_a_record_has_one_home(filled):
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            conn.execute("INSERT INTO era_records (record, era, reason, filed_by, filed_on) VALUES ('ra', 'free-jazz', 'x', 'session', '2026-01-01')")
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            conn.execute("INSERT INTO era_records (record, era, reason, filed_by, filed_on) VALUES ('new', 'nowhere', 'x', 'session', '2026-01-01')")


def test_the_first_load_runs_once_and_leaves_the_new_record_with_no_home(db):
    with store.writer() as conn:
        got = eras.load(conn)
    assert (got["eras"], got["homes"], got["homeless"]) == (2, 4, ["new"])
    assert home("rb")["memory"] == 1 and home("ra")["refs"] == '["quote:q-hard"]' and home("ra")["filed_on"] == "2026-12-27"
    with pytest.raises(ValueError, match="once"):
        with store.writer() as conn:
            eras.load(conn)


def test_a_record_with_two_homes_in_the_file_is_refused(db):
    two = copy.deepcopy(FIRST)
    two["eras"][1]["records"]["ra"] = {"why": "Again."}
    eras.FIRST.write_text(yaml.safe_dump(two))
    with pytest.raises(ValueError, match="two homes"):
        with store.writer() as conn:
            eras.load(conn)


def test_the_shipped_file_is_sound():
    from pathlib import Path

    data = yaml.safe_load(Path(eras.__file__).with_name("eras_first.yaml").read_text())
    filed = [r for e in data["eras"] for r in e["records"]]
    assert len(data["eras"]) == 11 and len(filed) == len(set(filed)) == 101
    for e in data["eras"]:
        assert not eras._line(e["scope"], e["id"], eras.SCOPE_WORDS) and e["from"] <= e["to"]
        for rid, h in e["records"].items():
            assert not eras._line(h["why"], rid, eras.REASON_WORDS)
            assert h.get("memory") or h["refs"], rid


# ---- the pack ---------------------------------------------------------------------------------------------------

def test_the_pack_shows_the_names_the_scopes_and_not_the_present_home(filled):
    p = the_pack("ra")
    text = eras.view(p)
    assert [p["refs"][i]["ref"] for i in p["names"]] == ["quote:q-hard", "quote:q-free", "quote:q-free-2"]
    assert "Blues in the small group." in text and "Dora Critic, 1960 says Free jazz" in text
    assert "ra" not in [r["record"] for e in p["eras"] for r in e["records"]]
    assert "refuses the name Free jazz" in eras.view(the_pack("rb"))


def test_a_long_quote_is_cut_around_the_name():
    got = eras._around("menu " * 200 + "a true hard bop date " + "foot " * 200, "Hard bop")
    assert "hard bop date" in got and got.startswith("…") and got.endswith("…") and len(got.split()) <= eras.QUOTE_WORDS + 2


# ---- the check of an answer -------------------------------------------------------------------------------------

def test_a_good_answer_passes(filled):
    p = the_pack()
    assert eras.problems(p, {"era": "hard-bop", "reason": "Post-bop at the edge.", "refs": ["T1"], "memory": False}) == []
    assert eras.problems(p, FOUND) == []


@pytest.mark.parametrize("change, word", [
    ({"era": "nowhere"}, "no era"),
    ({"reason": ""}, "empty"),
    ({"reason": "word " * 41}, "41 words"),
    ({"reason": "As T1 says."}, "id of a ref"),
    ({"refs": ["T9"]}, "no ref T9"),
    ({"refs": []}, "rests on memory"),
    ({"reason": "Like Wynton Marsalis."}, "does not hold"),
    ({"memory": "no"}, "true or false"),
    ({"new": FOUND["new"]}, "never both"),
])
def test_a_bad_answer_is_refused(filled, change, word):
    answer = {"era": "hard-bop", "reason": "The blues lead it.", "refs": ["facts"], "memory": False} | change
    assert any(word in b for b in eras.problems(the_pack(), answer)), eras.problems(the_pack(), answer)


def test_memory_may_name_what_the_pack_does_not_hold(filled):
    assert eras.problems(the_pack(), {"era": "hard-bop", "reason": "Like Wynton Marsalis.", "refs": [], "memory": True}) == []


@pytest.mark.parametrize("new, rest, word", [
    ({"name": "Hard Bop"}, {}, "already"),
    ({"name": "1981"}, {}, "needs a name"),
    ({"from": 1999, "to": 1981}, {}, "two whole years"),
    ({"from": 1900, "to": 1999}, {}, "apart at most"),
    ({"to": datetime.date.today().year + 1}, {}, "to today"),
    ({"from": 1986}, {}, "outside the new era"),
    ({"tags": ["style:nope"]}, {}, "no era or style tag"),
    ({"scope": ""}, {}, "scope is empty"),
    ({}, {"nearest": FOUND["nearest"][:1]}, "come nearest"),
    ({}, {"nearest": [FOUND["nearest"][0], FOUND["nearest"][0]]}, "come nearest"),
    ({}, {"moves": [{"record": "zz", "reason": "x", "memory": True}]}, "no record with a home"),
    ({}, {"moves": [{"record": "ra", "reason": "It fits.", "memory": True}]}, "outside the new era"),
])
def test_a_bad_new_era_is_refused(filled, new, rest, word):
    answer = copy.deepcopy(FOUND) | rest
    answer["new"] |= new
    assert any(word in b for b in eras.problems(the_pack(), answer)), eras.problems(the_pack(), answer)


def _with_a_late_record(rid="late", filed_by="session"):
    with store.writer() as conn:
        conn.execute("INSERT INTO records (id, title, artist, year, came_from) VALUES (?, 'Late Light', 'Lee Late', 1983, 'ingest:2')", (rid,))
        eras.set_home(conn, rid, "free-jazz", "The nearest era.", [], True, filed_by)


def test_a_move_never_takes_a_fixed_home_and_never_empties_an_era(filled):
    _with_a_late_record(filed_by=eras.MARCO)
    answer = FOUND | {"moves": [{"record": "late", "reason": "It belongs here.", "memory": True}]}
    assert any("FIXED" in b for b in eras.problems(the_pack(), answer))
    with store.writer() as conn:
        eras.set_home(conn, "late", "free-jazz", "Again.", [], True, "session")
        conn.execute("DELETE FROM era_records WHERE record IN ('rc', 'rd')")
    assert any("with no record" in b for b in eras.problems(the_pack(), answer))


def test_nearest_names_an_era_of_the_year(filled):
    with store.writer() as conn:
        conn.execute("INSERT INTO eras (id, name, year_from, year_to, scope, made_by, made_on, changed_on) VALUES ('late', 'Late', 1980, 1990, 'Late.', 'session', 'x', 'x')")
    assert any("leaves out every era of the year 1985" in b for b in eras.problems(the_pack(), FOUND))


# ---- the filer --------------------------------------------------------------------------------------------------

def test_the_filer_files_a_record(filled):
    chat = chat_of({"era": "hard-bop", "reason": "Post-bop at the edge.", "refs": ["T1", "facts", "T1"], "memory": False})
    got = eras.file(["new"], budget=1, chat=chat, log=lambda *_: None)
    assert got["filed"] == [{"record": "new", "era": "hard-bop"}] and not got["founded"]
    h = home("new")
    assert (h["era"], json.loads(h["refs"]), h["memory"], h["filed_by"], h["moved_from"]) == ("hard-bop", ["quote:q-hard", "facts"], 0, "openai/gpt-6.3-astra", None)
    assert eras.file(budget=1, chat=chat_of(), log=lambda *_: None)["filed"] == []   # run again: nothing to do, no call


def test_a_refused_answer_gets_one_more_call_that_names_the_miss(filled):
    chat = chat_of({"era": "nowhere", "reason": "x", "refs": ["facts"], "memory": False}, {"era": "free-jazz", "reason": "The chords no longer lead.", "refs": ["facts"], "memory": False})
    assert eras.file(["new"], budget=1, chat=chat, log=lambda *_: None)["filed"]
    assert "no era 'nowhere'" in chat.seen[1][-1]["content"]


def test_the_filer_founds_an_era_and_moves_an_older_record(filled):
    _with_a_late_record()
    answer = FOUND | {"moves": [{"record": "late", "reason": "It belongs with the young players.", "memory": True}]}
    got = eras.file(["new"], budget=1, chat=chat_of(answer), log=lambda *_: None)
    assert (got["founded"], got["moved"]) == (["neon-revival"], ["late"])
    late = home("late")
    assert (late["era"], late["moved_from"], late["reason"]) == ("neon-revival", "free-jazz", "It belongs with the young players.")
    conn = store.reader()
    e = next(x for x in eras.stored(conn) if x["id"] == "neon-revival")
    conn.close()
    assert [r["record"] for r in e["records"]] == ["late", "new"] and e["founded"]["nearest"][0]["era"] == "hard-bop" and e["founded"]["record"] == "new"


def test_a_failure_leaves_the_record_with_no_home(filled):
    lines = []
    got = eras.file(["new"], budget=1, chat=chat_of(model.ModelError("down")), log=lines.append)
    assert got["failed"][0]["record"] == "new" and home("new") is None and "no home yet" in lines[0]
    bad = {"era": "nowhere", "reason": "x", "refs": ["facts"], "memory": False}
    assert eras.file(["new"], budget=1, chat=chat_of(bad, bad), log=lines.append)["failed"] and home("new") is None


def test_the_budget_holds(filled):
    with store.writer() as conn:
        conn.execute("DELETE FROM era_records WHERE record = 'ra'")
    ok = {"era": "hard-bop", "reason": "The blues lead it.", "refs": ["facts"], "memory": False}
    got = eras.file(budget=0.1, least=0.05, chat=chat_of(ok, usd=0.06), log=lambda *_: None)
    assert len(got["filed"]) == 1 and got["left"] == ["new"]


def test_an_answer_never_overwrites_a_home(filled):
    p = the_pack("ra")
    with pytest.raises(eras.Taken):
        with store.writer() as conn:
            eras.apply(conn, p, {"era": "free-jazz", "reason": "No chords.", "refs": ["facts"], "memory": False})
    assert home("ra")["era"] == "hard-bop"


def test_a_move_by_hand_keeps_the_home_before(filled):
    with store.writer() as conn:
        assert eras.move(conn, "ra", "free-jazz", "Marco hears it so.", eras.MARCO) == "hard-bop"
        with pytest.raises(ValueError, match="no era"):
            eras.move(conn, "ra", "nowhere", "x")
        with pytest.raises(ValueError, match="no record"):
            eras.move(conn, "zz", "free-jazz", "x")
    h = home("ra")
    assert (h["era"], h["moved_from"], h["filed_by"]) == ("free-jazz", "hard-bop", "marco")


# ---- the stage --------------------------------------------------------------------------------------------------

@pytest.fixture
def ctx(filled):
    jid = J.create("a1", "Eve__1985__Neon", "Neon Nights", "Eve Newer", limit=3.0)
    J.update(jid, record="new")
    return ST.Ctx(J.get(jid), echo=None)


def test_the_stage_stands_between_the_curator_and_the_writer():
    names = [n for n, _ in ST.STAGES]
    assert names[names.index("curate") + 1] == "eras" and names.index("eras") < names.index("build")


def test_the_stage_files_its_record_first_and_then_the_ones_left(ctx, monkeypatch):
    with store.writer() as conn:
        conn.execute("DELETE FROM era_records WHERE record = 'ra'")
    answers = chat_of({"era": "hard-bop", "reason": "At the edge.", "refs": ["facts"], "memory": False}, {"era": "hard-bop", "reason": "The blues.", "refs": ["facts"], "memory": False})
    monkeypatch.setattr("trane.v2.provider.chat_for", lambda model_id: answers)
    ST.eras(ctx)
    assert [f["record"] for f in ctx.job["result"]["eras"]["filed"]] == ["new", "ra"]
    assert J.own_spend(ctx.id) == pytest.approx(0.08)
    ST.eras(ctx)   # again without harm: no home is open, no call goes out
    assert ctx.job["result"]["eras"]["filed"] == []


def test_the_stage_never_stops_a_job(ctx, monkeypatch):
    monkeypatch.setattr("trane.v2.provider.chat_for", lambda model_id: chat_of(model.ModelError("down")))
    ST.eras(ctx)
    assert home("new") is None and ctx.job["result"]["eras"]["failed"]
    monkeypatch.setattr(S, "estimate", lambda stage: 0.0)   # no room under the limit
    ST.eras(ctx)
    assert ctx.job["result"]["eras"]["left"] == ["new"]
    with store.writer() as conn:
        conn.execute("DELETE FROM era_records")
        conn.execute("DELETE FROM eras")
    ST.eras(ctx)
    assert any("the store has none" in line for line in J.log_lines(ctx.id))


# ---- the bundle and the check -----------------------------------------------------------------------------------

def test_the_bundle_holds_the_eras(filled):
    conn = store.reader()
    got = v2_build.views(conn, {})[v2_build.ERAS]
    conn.close()
    assert [e["id"] for e in got["eras"]] == ["hard-bop", "free-jazz"] and got["eras"][0]["records"] == ["ra", "rb"]
    assert got["eras"][0]["tags"] == [{"id": "era:hard-bop", "name": "Hard bop"}] and got["eras"][0]["founded"] is None
    ra = got["records"]["ra"]
    assert ra["era"] == "hard-bop" and ra["reason"] == "A critic says hard bop." and ra["memory"] is False
    assert ra["also"] == [{"tag": "style:free-jazz", "name": "Free jazz", "sources": 2, "record": True}]
    assert got["records"]["rb"]["also"] == []   # a quote that refuses the name gives no other name
    assert got["unfiled"] == ["new"]


def test_the_check_of_the_eras(filled):
    errs, warns = v2_check.problems()
    assert errs == [] and "record new: no era" in warns
    with store.writer() as conn:
        conn.execute("UPDATE era_records SET refs = '[\"quote:gone\"]' WHERE record = 'ra'")
        conn.execute("INSERT INTO era_records (record, era, reason, filed_by, filed_on) VALUES ('ghost', 'hard-bop', 'x', 'session', 'x')")
        conn.execute("UPDATE eras SET tags = '[\"style:gone\"]' WHERE id = 'free-jazz'")
    errs, warns = v2_check.problems()
    assert "home of ghost: no such record" in errs and "era free-jazz: no era or style tag style:gone" in errs
    assert any(w.startswith("home of ra: quote:gone") for w in warns)
    conn = sqlite3.connect(filled)   # no foreign keys on this connection
    conn.execute("UPDATE era_records SET era = 'nowhere' WHERE record = 'rc'")
    conn.commit()
    conn.close()
    assert "home of rc: no era nowhere" in v2_check.problems()[0]
