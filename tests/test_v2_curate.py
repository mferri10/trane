"""The curator (trane-a108): the pack, the check of a reading, the text of a pair, the store, the tracks, the bundle."""

import json
import re
import sqlite3

import pytest

from trane.v2 import build as v2_build
from trane.v2 import check as v2_check
from trane.v2 import curate, store
from trane.v2 import write as W
from trane.v2.connect import aggregate

RECORDS = [("ra", "Alpha Suite", "Ann Tester", 1960, "1960-05-01"), ("rb", "Beta Blues", "Bob Other", 1961, "1961-02-01"),
           ("rc", "Gamma Rays", "Cy Third", 1962, "1962-03-03"), ("rd", "Delta Days", "Dee Solo", 1975, "1975-01-01")]
HARNESS = "harness:test-model"
CURATOR = "openai/gpt-6.3-astra"   # the curator of the setting TRANE_MODELS=openai, which is the default


def add_record(conn, rid, title, artist, year, on):
    conn.execute("INSERT INTO records (id, title, artist, year, recorded_on, came_from) VALUES (?, ?, ?, ?, ?, 'ingest:1')", (rid, title, artist, year, on))
    for n, slug in enumerate(("one", "two"), 1):
        conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, ?, ?, ?, ?, 300)",
                     (f"{rid}/{slug}", rid, slug, n, f"{title} part {slug}"))
    tag = "person:" + artist.lower().replace(" ", "-")
    conn.execute("INSERT OR IGNORE INTO tags (id, type, name) VALUES (?, 'person', ?)", (tag, artist))
    conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, ?, 'leader', ?)", (rid, tag, f"record:{rid}"))
    conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, ?, 'piano', ?)", (rid, tag, f"record:{rid}"))


def track_connection(conn, a, b, kind="measure:rate.drums", family="drums", direction="aligned", value=2.0, line="both have busy drums") -> int:
    """Two tracks with one audible factor of their own."""
    a, b = sorted((a, b))
    fid = conn.execute(
        "INSERT INTO factors (layer, grain, a, b, direction, strength, evidence, clip_a, clip_b, line, made_by, kind, data) "
        "VALUES ('sound', 'track', ?, ?, ?, 0.8, ?, ?, ?, ?, 'test', ?, ?)",
        (a, b, direction, json.dumps([f"track:{a}"]), '{"start": 10.0, "end": 40.0}', '{"start": 50.0, "end": 80.0}', line, kind,
         json.dumps({"family": family}))).lastrowid
    layers = {"sound": {"aligned": 0.8, "oppositional": 0.0, "own": True}, "critical": {"aligned": 0.6, "oppositional": 0.0, "own": False}}
    conn.execute("INSERT INTO connections (grain, a, b, strength, direction, lines, factors, aligned, oppositional, layers, same_leader) "
                 "VALUES ('track', ?, ?, ?, 'aligned', '{}', ?, ?, 0, ?, 0)", (a, b, value, json.dumps([fid]), value, json.dumps(layers)))
    return fid


@pytest.fixture
def db(library, monkeypatch):
    path = library / "data" / "v2" / "trane.sqlite"
    monkeypatch.setattr(store, "DB", path)
    monkeypatch.setattr(store, "DIR", path.parent)
    monkeypatch.setattr(curate, "WORK", path.parent / "curate")
    monkeypatch.setattr(curate, "LEDGER", path.parent / "curate-ledger.jsonl")
    monkeypatch.setattr(v2_build, "BUILD", library / "data" / "build-v2")
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, kind, title, author, year) VALUES ('crit-1960', 'book', 'On the Suite', 'Carl Critic', 1960)")
        for r in RECORDS:
            add_record(conn, *r)
        said = [{"author": "Carl Critic", "year": 1960, "source": "crit-1960", "ref": "source:crit-1960", "relation": "likens",
                 "line": "Beta Blues follows Alpha Suite.", "words": "Beta Blues follows where Alpha Suite ended"}]
        f1 = conn.execute("INSERT INTO factors (layer, grain, a, b, direction, strength, evidence, line, made_by, kind, data) VALUES "
                          "('critical', 'record', 'ra', 'rb', 'aligned', 0.6, '[\"source:crit-1960\"]', 'Carl Critic: Beta Blues follows Alpha Suite', 'test', 'passage', ?)",
                          (json.dumps({"said": said}),)).lastrowid
        f2 = conn.execute("INSERT INTO factors (layer, grain, a, b, direction, strength, evidence, line, made_by, kind, data) VALUES "
                          "('social', 'record', 'ra', 'rb', 'aligned', 0.6, '[\"record:ra\"]', 'Sam Side plays on both', 'test', 'person:sam-side', '{}')").lastrowid
        layers = {"critical": {"aligned": 0.6, "oppositional": 0.0, "own": True}, "social": {"aligned": 0.6, "oppositional": 0.0, "own": True}}
        conn.execute("INSERT INTO connections (grain, a, b, strength, direction, lines, factors, aligned, oppositional, layers, same_leader) "
                     "VALUES ('record', 'ra', 'rb', 1.2, 'aligned', '{}', ?, 1.2, 0, ?, 0)", (json.dumps([f1, f2]), json.dumps(layers)))
        track_connection(conn, "ra/one", "rb/one")
        conn.execute("INSERT INTO claims (id, source, relation, subject, subject_kind, subject_tag, object, object_kind, object_tag, line, quote, weight, grp, made_by) "
                     "VALUES ('k1', 'crit-1960', 'from', 'Cy Third', 'person', 'person:cy-third', 'Ann Tester', 'person', 'person:ann-tester', "
                     "'Cy Third learned from Ann Tester.', 'Third learned everything from Tester', 3, 'k1', 'test')")
        conn.execute("INSERT INTO quotes (id, source, quote, why, record, found) VALUES ('ra:q1', 'crit-1960', 'Alpha Suite opens with a drone.', "
                     "'The record opens with a drone.', 'ra', 1)")
    return path


def packed(rid="ra") -> dict:
    conn = store.reader()
    try:
        return curate.Packer(conn).pack(rid)
    finally:
        conn.close()


def ref(pack, kind, n=0) -> str:
    return [r["id"] for r in pack["refs"].values() if r["kind"] == kind][n]


def reading(pack, **change) -> dict:
    """A good reading of `ra`: `rb` alike on a critic's words, memory and a pair of tracks; `rc` apart on a claim."""
    out = {"record": "ra", "connections": [
        {"other": "rb", "list": "alike", "tracks": [ref(pack, "tracks")], "points": [
            {"text": "Carl Critic hears Beta Blues follow Alpha Suite.", "grounds": [ref(pack, "said")]},
            {"text": "Both belong to the same years of the music.", "grounds": ["memory"]}]},
        {"other": "rc", "list": "apart", "points": [{"text": "Cy Third learned from Ann Tester.", "grounds": [ref(pack, "claim")]}]}]}
    return out | change


def writer(seen=None, spoil=None):
    """A writer that states each point as one sentence, after one sentence that names both records."""
    def chat(model_id, messages, **kw):
        user = messages[1]["content"]
        if seen is not None:
            seen.append(user)
        titles = re.findall(r"^Record: \*(.+?)\*, by", user, re.M)
        points = re.findall(r"^(p\d+) \[(?:MEMORY|grounded)\] (.+)$", user, re.M)
        out = {"head": "What joins the two", "sentences": [{"text": f"*{titles[0]}* and *{titles[1]}* stand together.", "points": [points[0][0]]}] +
               [{"text": text, "points": [pid]} for pid, text in points]}
        if spoil:
            out["sentences"].append({"text": spoil, "points": [points[0][0]]})
        return {"message": {"content": json.dumps(out)}, "finish": "stop", "cost": 0.01, "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return chat


def hand_in(pack, rd, folder=None):
    folder = folder or curate.WORK
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{pack['record']}.pack.json").write_text(json.dumps(pack))
    (folder / f"{pack['record']}.reading.json").write_text(json.dumps(rd))


def quiet(*_):
    pass


# ---- the pack ------------------------------------------------------------------------------------------------


def test_the_pack_holds_the_candidates_with_their_refs(db):
    p = packed()
    cands = {c["record"]: c for c in p["candidates"]}
    assert list(cands) == ["rb", "rc"]                      # the engine's connection first, then the pair that a claim joins
    assert cands["rb"]["why"] == ["engine"] and cands["rb"]["shows"] == ["alike"]
    assert cands["rc"]["why"] == ["claims"] and cands["rc"]["engine"] is None
    kinds = [p["refs"][r]["kind"] for r in cands["rb"]["refs"]]
    assert kinds == ["said", "factor", "tracks"]            # the critic's own words stand for the critical factor
    assert p["refs"][ref(p, "said")]["ref"] == "source:crit-1960"
    assert [p["refs"][r]["kind"] for r in p["about"]] == ["quote", "claim"]      # a quote about the record, a claim about its leader
    assert [r["id"] for r in p["library"]] == ["rb", "rc", "rd"]
    text = curate.view(p)
    assert "[S1] a critic likens. Carl Critic, 1960" in text and "only claims of the books join them" in text
    assert "[rd] Delta Days — Dee Solo (1975)" in text
    assert packed()["signature"] == p["signature"]


def test_a_new_factor_makes_a_record_due(db):
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    conn = store.reader()
    assert curate.due(conn) == ["rb", "rc", "rd"]
    conn.close()
    with store.writer() as conn:
        conn.execute("UPDATE factors SET strength = 0.9 WHERE kind = 'person:sam-side'")    # a strength that moves is no change
    assert "ra" not in curate.due(store.reader())
    with store.writer() as conn:
        conn.execute("INSERT INTO claims (id, source, relation, subject, subject_kind, subject_tag, object, object_kind, object_tag, line, quote, weight, grp, made_by) "
                     "VALUES ('k2', 'crit-1960', 'against', 'Dee Solo', 'person', 'person:dee-solo', 'Ann Tester', 'person', 'person:ann-tester', "
                     "'Dee Solo set himself against Ann Tester.', 'Solo wanted none of what Tester played', 3, 'k2', 'test')")
    assert "ra" in curate.due(store.reader())


# ---- the check of a reading ----------------------------------------------------------------------------------


def test_a_good_reading_passes(db):
    p = packed()
    assert curate.check_reading(p, reading(p)) == []


def refused(p, rd) -> str:
    return " | ".join(curate.check_reading(p, rd))


def test_a_reading_is_refused_on_its_structure(db):
    p = packed()
    rd = reading(p)
    rd["connections"][0]["other"] = "nowhere"
    assert "no record 'nowhere'" in refused(p, rd)
    rd = reading(p)
    rd["connections"][1]["points"][0]["grounds"] = [ref(p, "said")]     # the ref of another candidate
    assert "is no ref of this record or of this candidate" in refused(p, rd)
    rd = reading(p)
    rd["connections"] += [{"other": "rd", "list": "apart", "points": [{"text": "Both are long.", "grounds": ["memory"]}]},
                          {"other": "rb", "list": "apart", "points": [{"text": "Both are long.", "grounds": ["memory"]}]}]
    assert "3 connections apart; the cap is 2" in refused(p, rd) and "stands twice" in refused(p, rd)
    rd = reading(p)
    rd["connections"][0]["tracks"] = [ref(p, "said")]
    assert "is no track pair" in refused(p, rd)


def test_a_point_names_only_what_its_grounds_hold(db):
    p = packed()
    rd = reading(p)
    rd["connections"][0]["points"][0]["text"] = "Carl Critic and Max Roach hear Beta Blues follow Alpha Suite in 1963."
    assert "its grounds do not hold: Max, Roach, 1963" in refused(p, rd)
    rd = reading(p)
    rd["connections"][0]["points"][1]["text"] = "Both belong to the years of Max Roach."      # memory may name only what the pack holds
    assert "a point from memory names what the pack does not hold: Max, Roach" in refused(p, rd)
    rd["connections"][0]["points"][1]["text"] = "Both belong to the years of Dee Solo."        # a person of the library
    assert refused(p, rd) == ""
    rd["connections"][0]["points"][1]["grounds"] = ["memory", ref(p, "said")]
    assert "never on both" in refused(p, rd)


def test_a_record_that_is_no_candidate_is_a_proposal_from_memory(db):
    p = packed()
    rd = reading(p)
    rd["connections"].append({"other": "rd", "list": "apart", "points": [
        {"text": "Alpha Suite opens with a drone.", "grounds": [ref(p, "quote")]}, {"text": "Dee Solo plays with no drone at all.", "grounds": ["memory"]}]})
    assert curate.check_reading(p, rd) == []
    assert curate.basis(p, rd["connections"][2]) == "memory"       # a ground of its own record does not make the pair grounded
    assert curate.basis(p, rd["connections"][0]) == "grounded"
    assert curate.basis(p, {"other": "rb", "points": [{"text": "x", "grounds": ["memory"]}]}) == "memory"


def test_memory_names_a_track_only_where_the_store_holds_it(db):
    with store.writer() as conn:
        conn.execute("UPDATE tracks SET title = 'Beta Bounce' WHERE id = 'rb/two'")
        conn.execute("UPDATE tracks SET title = 'Delta Dawn' WHERE id = 'rd/one'")
    p = packed()
    rd = reading(p)
    rd["connections"][0]["points"][1] = {"text": "On “Beta Bounce” the band slows down.", "grounds": ["memory"]}
    assert refused(p, rd) == ""
    rd["connections"][0]["points"][1]["text"] = "On “Delta Dawn” the band slows down."      # a track of a third record
    assert "names “Delta Dawn”, which is no track of the two records in the store" in refused(p, rd)
    # A record that is no candidate: the pack does not print its tracks, and the check still knows them.
    rd = reading(p)
    rd["connections"].append({"other": "rd", "list": "apart", "points": [{"text": "“Delta Dawn” has no drone.", "grounds": ["memory"]}]})
    assert refused(p, rd) == "" and "Delta Dawn" not in curate.view(p)


# ---- the text of a pair --------------------------------------------------------------------------------------


def the_story(p, n=0) -> dict:
    return curate.story([curate.side(p, reading(p)["connections"][n])])


def test_a_text_is_read_sentence_by_sentence(db):
    p = packed()
    out = W.write_connection(the_story(p), chat=writer())
    assert out["ok"] and out["attempts"] == 1 and out["pair"] == ["ra", "rb"]
    assert [s["memory"] for s in out["sentences"]] == [False, False, True]
    assert out["sentences"][1]["grounds"] == ["source:crit-1960"] and out["sentences"][2]["grounds"] == []
    assert out["sources"] == ["source:crit-1960"] and out["memory"] == 1


def test_a_sentence_may_not_borrow_a_name_from_another_point(db):
    p = packed()
    st = the_story(p)
    reply = {"head": "What joins the two", "sentences": [
        {"text": "*Alpha Suite* and *Beta Blues* belong to the same years, says Carl Critic.", "points": ["p2"]}]}   # p2 is memory: the critic is p1's
    _, problems = W._connection_checked(st, reply, W.CONNECTION_LIMITS)
    assert any("Carl stands in none of its points (p2)" in x["what"] for x in problems)
    reply["sentences"][0]["points"] = ["p1", "p2"]
    text, problems = W._connection_checked(st, reply, W.CONNECTION_LIMITS)
    assert problems == [] and text["sentences"][0]["memory"]          # one memory point marks the whole sentence


def test_a_text_names_both_records_and_keeps_its_limits(db):
    p = packed()
    st = the_story(p)
    _, problems = W._connection_checked(st, {"head": "One", "sentences": [{"text": "Carl Critic hears *Beta Blues* follow.", "points": ["p1"]}]}, W.CONNECTION_LIMITS)
    assert any("does not name the record Alpha Suite" in x["what"] for x in problems)
    long = " ".join(["*Alpha Suite* and *Beta Blues* stand together."] * 14)
    _, problems = W._connection_checked(st, {"head": "A head of far too many words for one line", "sentences": [{"text": long, "points": ["p1"]}]}, W.CONNECTION_LIMITS)
    assert sum(1 for x in problems if x["kind"] == "limit") == 2
    _, problems = W._connection_checked(st, {"head": "One", "sentences": [{"text": "*Alpha Suite* and *Beta Blues* stand together.", "points": []}]}, W.CONNECTION_LIMITS)
    assert any(x["kind"] == "point" for x in problems)


def test_a_memory_sentence_names_no_track_of_another_record(db):
    p = packed()
    st = the_story(p)
    reply = {"head": "One", "sentences": [{"text": "*Alpha Suite* and *Beta Blues* stand together.", "points": ["p1"]},
                                          {"text": "“Gamma Rays Forever” came in the same years.", "points": ["p2"]}]}
    _, problems = W._connection_checked(st, reply, W.CONNECTION_LIMITS)
    assert any(x["kind"] == "title" and "is no track of the two records" in x["what"] for x in problems)


def test_a_track_with_the_title_of_its_record_stays_a_track(db):
    with store.writer() as conn:
        conn.execute("UPDATE tracks SET title = 'Beta Blues' WHERE id = 'rb/one'")
    p = packed()
    c = reading(p)["connections"][0]
    c["points"][1] = {"text": "“Beta Blues” is almost all one solo.", "grounds": ["memory"]}
    st = curate.story([curate.side(p, c)])
    assert st["facts"]["twins"] == ["Beta Blues"]
    reply = {"head": "One", "sentences": [{"text": "*Alpha Suite* came first.", "points": ["p1"]}, {"text": "*Beta Blues* is almost all one solo.", "points": ["p2"]}]}
    _, problems = W._connection_checked(st, reply, W.CONNECTION_LIMITS)
    assert any("speaks of the track “Beta Blues”" in x["what"] for x in problems)
    reply["sentences"][1]["text"] = "On *Beta Blues*, the piece “Beta Blues” is almost all one solo."
    assert W._connection_checked(st, reply, W.CONNECTION_LIMITS)[1] == []
    reply["sentences"][1]["text"] = "On *Beta Blues*, the title track is almost all one solo."
    assert W._connection_checked(st, reply, W.CONNECTION_LIMITS)[1] == []


def test_the_default_manner_is_told(db):
    seen = []
    W.write_connection(the_story(packed()), chat=writer(seen))
    assert "as a person would tell it aloud" in seen[0] and W.CONNECTION_DEFAULT == "told"


def test_a_failed_text_gets_one_more_call(db):
    p = packed()
    calls = []
    out = W.write_connection(the_story(p), chat=writer(calls, spoil="Max Roach said so in 1963."))
    assert not out["ok"] and out["attempts"] == 2 and len(calls) == 2
    assert "Code rejected this text" not in calls[0]


# ---- into the store ------------------------------------------------------------------------------------------


def test_apply_stores_the_lists_and_one_text_per_pair(db):
    p = packed()
    hand_in(p, reading(p))
    calls = []
    got = curate.apply(budget=1, made_by=HARNESS, chat=writer(calls), log=quiet)
    assert got["applied"] == ["ra"] and got["texts"] == 2 and len(calls) == 2 and not got["refused"]
    conn = store.reader()
    rows = [tuple(r) for r in conn.execute("SELECT record, other, list, position, basis, pinned, made_by FROM curated ORDER BY list")]
    assert rows == [("ra", "rb", "alike", 1, "grounded", 0, HARNESS), ("ra", "rc", "apart", 1, "grounded", 0, HARNESS)]
    t = conn.execute("SELECT * FROM texts WHERE kind = 'connection' AND a = 'ra' AND b = 'rb'").fetchone()
    assert t["head"] == "What joins the two" and "*Alpha Suite* and *Beta Blues*" in t["body"] and t["record"] is None
    assert [s["memory"] for s in json.loads(t["sentences"])] == [False, False, True]
    assert v2_check.problems()[0] == []
    # Nothing changed: no call, and nothing moves.
    got = curate.apply(budget=1, made_by=HARNESS, chat=writer(calls), log=quiet)
    assert got["texts"] == 0 and len(calls) == 2
    assert conn.execute("SELECT count(*) FROM texts WHERE kind = 'connection'").fetchone()[0] == 2


def test_the_other_side_joins_the_story_and_the_text_is_written_again(db):
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    pb = packed("rb")
    assert [c["other"] for c in pb["current"]] == []
    hand_in(pb, {"record": "rb", "connections": [{"other": "ra", "list": "apart", "points": [
        {"text": "Sam Side plays on both records.", "grounds": [ref(pb, "factor")]}]}]})
    seen = []
    got = curate.apply(["rb"], budget=1, made_by=HARNESS, chat=writer(seen), log=quiet)
    assert got["texts"] == 1 and "Sam Side plays on both records." in seen[0] and "Carl Critic hears Beta Blues follow Alpha Suite." in seen[0]
    conn = store.reader()
    assert conn.execute("SELECT count(*) FROM texts WHERE kind = 'connection' AND a = 'ra' AND b = 'rb'").fetchone()[0] == 1
    assert {tuple(r) for r in conn.execute("SELECT record, list FROM curated WHERE 'rb' IN (record, other)")} == {("ra", "alike"), ("rb", "apart")}
    assert v2_check.problems()[0] == []


def test_a_new_record_enters_the_list_of_an_older_one(db):
    """The reading of one record says which present list of another record it enters, and what it displaces there."""
    pb = packed("rb")
    hand_in(pb, {"record": "rb", "connections": [
        {"other": "rc", "list": "apart", "points": [{"text": "Both come from the same years.", "grounds": ["memory"]}]},
        {"other": "rd", "list": "apart", "points": [{"text": "Both come from other years.", "grounds": ["memory"]}]}]})
    curate.apply(["rb"], budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    p = packed()
    theirs = [c for c in p["candidates"] if c["record"] == "rb"][0]["lists"]
    assert [(x["list"], x["other"]) for x in theirs] == [("apart", "rc"), ("apart", "rd")]
    assert "ITS OWN LISTS TODAY" in curate.view(p) and "apart 2: Delta Days [rd] — What joins the two" in curate.view(p)
    rd = reading(p)
    rd["connections"][0]["enters"] = {"list": "apart", "displaces": None}
    assert "its list apart is full" in refused(p, rd)
    rd["connections"][0]["enters"] = {"list": "apart", "displaces": "ra"}
    assert "ra is no entry of its list apart" in refused(p, rd)
    rd["connections"][1]["enters"] = {"list": "alike", "displaces": None}       # rc has no lists of its own
    assert "has no lists of its own yet" in refused(p, rd)
    rd = reading(p)
    rd["connections"][0]["enters"] = {"list": "apart", "displaces": "rd"}
    hand_in(p, rd)
    got = curate.apply(["ra"], budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    assert got["entered"] == ["ra -> rb (apart, for rd)"]
    conn = store.reader()
    assert [tuple(r) for r in conn.execute("SELECT other, list, position FROM curated WHERE record = 'rb' ORDER BY position")] == [("rc", "apart", 1), ("ra", "apart", 2)]
    row = curate.stored(conn)[("rb", "ra")]
    assert row["tracks"][0]["a"] == "rb/one" and row["points"] == curate.stored(conn)[("ra", "rb")]["points"]
    assert conn.execute("SELECT count(*) FROM texts WHERE kind = 'connection' AND b = 'rd'").fetchone()[0] == 0     # the displaced pair lost its text
    assert v2_check.problems()[0] == []
    assert not [c for c in packed()["candidates"] if c["record"] == "rb"][0]["lists"]       # rb keeps ra now: nothing to enter


def test_a_text_that_fails_twice_drops_the_connection(db):
    p = packed()
    hand_in(p, reading(p))
    got = curate.apply(budget=1, made_by=HARNESS, chat=writer(spoil="Max Roach said so in 1963."), log=quiet)
    assert got["applied"] == ["ra"] and got["texts"] == 0 and len(got["dropped"]) == 2
    conn = store.reader()
    assert conn.execute("SELECT count(*) FROM curated").fetchone()[0] == 0
    assert conn.execute("SELECT signature FROM curations WHERE record = 'ra'").fetchone()[0] == p["signature"]


def test_a_refused_reading_and_an_empty_budget_write_nothing(db):
    p = packed()
    bad = reading(p)
    bad["connections"][0]["other"] = "nowhere"
    hand_in(p, bad)
    got = curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    assert "ra" in got["refused"] and got["applied"] == []
    hand_in(p, reading(p))
    assert "made_by" in curate.apply(budget=1, chat=writer(), log=quiet)["refused"]["ra"][0]
    got = curate.apply(budget=0, made_by=HARNESS, chat=writer(), log=quiet)
    assert got["left"] == ["ra"] and got["applied"] == []
    assert store.reader().execute("SELECT count(*) FROM curated").fetchone()[0] == 0


def test_a_pinned_connection_cannot_be_displaced(db):
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    with store.writer() as conn:
        fid = conn.execute("SELECT id FROM factors WHERE grain = 'track'").fetchone()[0]
        conn.execute("INSERT INTO paths (id, title, kind, subject, status) VALUES ('measure-x', 'A path', 'measure', 'measure:x', 'shown')")
        conn.execute("INSERT INTO path_steps (path, position, track, start, end, factor) VALUES ('measure-x', 1, 'ra/one', 0, 30, NULL)")
        conn.execute("INSERT INTO path_steps (path, position, track, start, end, factor) VALUES ('measure-x', 2, 'rb/one', 0, 30, ?)", (fid,))
    assert curate.pinned_pairs(store.reader()) == {("ra", "rb")}
    p2 = packed()
    assert p2["pinned"] == ["rb"] and "PINNED" in curate.view(p2)
    rd = reading(p2)
    rd["connections"] = rd["connections"][1:]              # the reading drops rb
    assert "rb is pinned" in refused(p2, rd)
    hand_in(p2, reading(p2))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    assert store.reader().execute("SELECT pinned FROM curated WHERE other = 'rb'").fetchone()[0] == 1


def test_the_engine_keeps_a_factor_that_a_list_rests_on(db):
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    conn = store.reader()
    track_factor = conn.execute("SELECT id FROM factors WHERE grain = 'track'").fetchone()[0]
    assert curate.used_factors(conn) == {track_factor}
    conn.close()
    with store.writer() as conn:
        got = aggregate.write(conn, aggregate.Result([], [], [], {}, {}))      # an engine run that finds nothing
        assert got["kept_for_a_path"] == 1
        assert [r[0] for r in conn.execute("SELECT id FROM factors")] == [track_factor]


def test_the_check_names_a_broken_list(db):
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    with store.writer() as conn:
        conn.execute("DELETE FROM claims WHERE id = 'k1'")
        conn.execute("DELETE FROM texts WHERE kind = 'connection' AND b = 'rb'")
        conn.execute("UPDATE curated SET position = 4 WHERE other = 'rb'")
    errs = " | ".join(v2_check.problems()[0])
    assert "ground claim:k1: no such claim" in errs and "curated ra -> rb: the pair has no text" in errs
    assert "the places of the list alike are not numbered from 1" in errs


# ---- the tracks, by code -------------------------------------------------------------------------------------


def test_a_track_shows_five_alike_with_one_per_family(db):
    with store.writer() as conn:
        for n, (rid, fam) in enumerate([("rc", "bass"), ("rd", "bass")]):
            track_connection(conn, "ra/one", f"{rid}/one", kind="measure:bass_walk", family=fam, value=3.0 - n)
        track_connection(conn, "ra/one", "rc/two", kind="measure:tempo", family="tempo", value=1.9)
        track_connection(conn, "ra/one", "rd/two", kind="measure:bass_pedal", family="bass", value=2.5)
    lists = curate.track_lists(store.reader())
    assert lists["ra/one"]["alike"] == ["rc/one", "rb/one", "rc/two"]          # one bass line, then the drums, then the tempo
    assert lists["ra/one"]["apart"] == []
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    assert curate.track_lists(store.reader())["ra/one"]["alike"][0] == "rb/one"   # the pair that the curator named comes first


# ---- the bundle ----------------------------------------------------------------------------------------------


def test_the_bundle_holds_the_curated_lists_and_the_stories(db):
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    conn = store.reader()
    out = v2_build.views(conn, {})
    rows = {r["other"]: r for r in out["connections/ra.json"]["records"]}
    assert rows["rb"]["curated"] == {"list": "alike", "position": 1, "basis": "grounded", "pinned": False}
    story = rows["rb"]["story"]
    assert story["head"] == "What joins the two" and [s["memory"] for s in story["sentences"]] == [False, False, True]
    assert story["tracks"][0]["a"] == {"track": "ra/one", "title": "Alpha Suite part one", "clip": {"start": 10.0, "end": 40.0}}
    assert story["tracks"][0]["b"]["clip"] == {"start": 50.0, "end": 80.0} and story["sources"][0]["id"] == "crit-1960"
    # The ground of the text (trane-a113): the words behind each reference, and the part of the card that shows them.
    said = [g for g in story["grounds"] if g["kind"] == "said"]
    assert said == [{"ref": "source:crit-1960", "kind": "said", "part": "critic", "says": "Beta Blues follows Alpha Suite.",
                     "words": "Beta Blues follows where Alpha Suite ended", "who": "Carl Critic", "year": 1960}]
    assert {g["ref"] for g in story["grounds"]} >= {r for s in story["sentences"] for r in s["grounds"] if not r.startswith("record:")}
    claim = rows["rc"]["story"]["grounds"]
    assert [(g["kind"], g["part"], g["words"]) for g in claim] == [("claim", "critic", "Third learned everything from Tester")]
    # A pair that only the books join has a row with no score, in no list of the engine.
    assert rows["rc"]["shows"] == {"aligned": False, "oppositional": False} and rows["rc"]["curated"]["list"] == "apart"
    # The other record keeps nothing: its row of the engine carries no list and no story.
    back = {r["other"]: r for r in out["connections/rb.json"]["records"]}
    assert back["ra"]["curated"] is None and back["ra"]["story"] is None
    track = [t for t in out["connections/ra.json"]["tracks"] if t["track"] == "ra/one"][0]
    assert track["curated"] == {"list": "alike", "position": 1}
    assert out["map.json"]["curated"] == [{"a": "ra", "b": "rb", "kept": {"a": "alike", "b": None}, "memory": False, "engine": True},
                                          {"a": "ra", "b": "rc", "kept": {"a": "apart", "b": None}, "memory": False, "engine": False}]
    assert len(out["map.json"]["lines"]) == 1
    # The About page (trane-a114): the counts of the texts, and as its example a text with a marked sentence.
    about = out["about.json"]
    assert {k: about["numbers"][k] for k in ("connections", "sentences", "memory")} == {"connections": 2, "sentences": 5, "memory": 1}
    assert about["examples"]["lists"] == "ra" and about["examples"]["story"] == {"a": "ra", "b": "rb"}
    assert about["stages"][0] == "resolve" and about["stages"][-1] == "push"


def test_a_credit_from_a_text_carries_its_words(db):
    with store.writer() as conn:
        conn.execute("INSERT INTO quotes (id, source, quote, why, record, found) VALUES ('credit:rb:sam-side:crit-1960', 'crit-1960', "
                     "'Sam Side on tenor', 'Sam Side plays tenor saxophone', 'rb', 1)")
        conn.execute("UPDATE factors SET evidence = ? WHERE kind = 'person:sam-side'", (json.dumps(["record:ra", "quote:credit:rb:sam-side:crit-1960"]),))
    out = v2_build.views(store.reader(), {})
    factors = {f["kind"]: f for f in out["connections/ra.json"]["records"][0]["factors"]}
    assert factors["person:sam-side"]["data"]["credits"] == [{"words": "Sam Side on tenor", "who": "Carl Critic", "year": 1960}]
    assert "credits" not in factors["passage"]["data"]


def test_the_map_marks_a_pair_that_stands_on_memory_alone(db):
    p = packed()
    rd = reading(p)
    rd["connections"] = [{"other": "rd", "list": "alike", "points": [{"text": "Both belong to the same years of the music.", "grounds": ["memory"]}]}]
    hand_in(p, rd)
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    out = v2_build.views(store.reader(), {})
    assert out["map.json"]["curated"] == [{"a": "ra", "b": "rd", "kept": {"a": "alike", "b": None}, "memory": True, "engine": False}]
    assert out["connections/ra.json"]["records"][-1]["story"]["grounds"] == []


def test_the_board_places_the_records_by_the_pairs_it_draws():
    line = lambda a, b, s: {"a": a, "b": b, "strength": s}
    kept = lambda a, b, ka, kb: {"a": a, "b": b, "kept": {"a": ka, "b": kb}}
    lines = [line("ra", "rb", 1.2), line("ra", "rd", 3.0), line("rd", "re", 0.8), line("rb", "rc", 0.4)]
    curated = [kept("ra", "rb", "alike", "apart"), kept("ra", "rc", "apart", None)]
    assert v2_build.map_pairs(lines, curated) == [
        ("ra", "rb", 2.6),      # both records keep it, and the engine holds it: 2 + 1.2 / 2
        ("ra", "rc", 1.0),      # only a book joins the two: the engine does not know the pair
        ("ra", "rd", 3.0),      # no list names rd yet: it keeps its connections of the engine
        ("rd", "re", 0.8)]      # the engine's line between rb and rc is no pull: the lists name both
    assert v2_build.map_pairs(lines, []) == [("ra", "rb", 1.2), ("ra", "rd", 3.0), ("rb", "rc", 0.4), ("rd", "re", 0.8)]


def test_two_records_that_only_the_curator_joins_stand_nearer(db):
    with store.writer() as conn:
        for r in (("re", "Echo Park", "Ed Fifth", 1963, "1963-01-01"), ("rf", "Fox Trot", "Flo Sixth", 1964, "1964-01-01")):
            add_record(conn, *r)
        f = conn.execute("INSERT INTO factors (layer, grain, a, b, direction, strength, evidence, line, made_by, kind, data) VALUES "
                         "('social', 'record', 'rb', 're', 'aligned', 0.9, '[\"record:rb\"]', 'Sam Side plays on both', 'test', 'person:sam-side', '{}')").lastrowid
        conn.execute("INSERT INTO connections (grain, a, b, strength, direction, lines, factors, aligned, oppositional, layers, same_leader) "
                     "VALUES ('record', 'rb', 're', 0.9, 'aligned', '{}', ?, 0.9, 0, ?, 0)", (json.dumps([f]), json.dumps({"social": {"aligned": 0.9, "oppositional": 0.0, "own": True}})))
    far = v2_build.views(store.reader(), {})["map.json"]["places"]["wide"]
    p = packed()
    hand_in(p, reading(p))                     # ra keeps rb (the engine holds it) and rc (only a claim of a book joins them)
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    near = v2_build.views(store.reader(), {})["map.json"]["places"]["wide"]
    dist = lambda at, a, b: ((at[a][0] - at[b][0]) ** 2 + (at[a][1] - at[b][1]) ** 2) ** 0.5
    assert dist(near, "ra", "rc") < dist(far, "ra", "rc")


# ---- the proof -----------------------------------------------------------------------------------------------


def test_the_review_page_shows_the_curated_lists_beside_the_engine(db, library, monkeypatch):
    from trane.v2.connect import review

    monkeypatch.setattr(review, "MARKS", db.parent / "review" / "marks.json")
    monkeypatch.setattr(review, "SESSION", library / "bench" / "connections")
    p = packed()
    hand_in(p, reading(p))
    curate.apply(budget=1, made_by=HARNESS, chat=writer(), log=quiet)
    key = review.curated_key("apart", "ra", "rc")
    (library / "bench" / "connections").mkdir(parents=True)
    (library / "bench" / "connections" / "marks-session-test.json").write_text(json.dumps({key: {"mark": "wrong", "why": "The claim is about two people."}}))
    review.save_mark(review.curated_key("alike", "ra", "rb"), "good")
    page = review.page()
    assert 'data-k="alike|curated|ra|rb"' in page and "curated · apart" in page and "not in the engine" in page
    assert "<span class=m>Both belong to the same years of the music.</span>" in page
    assert "session: <b>wrong</b>. The claim is about two people." in page
    conn = store.reader()
    text = "\n".join(review.curated_numbers(conn, review.Library(conn), review.load_marks(), review.session_marks()))
    assert "1 of 4 records are curated: 2 kept connections (1 alike, 1 apart) on 2 pairs. 1 are no connection of the engine." in text
    assert "1 of 5 sentences rest on memory." in text and "Marco marked 1 of 2: 1 good, 0 obvious, 0 wrong." in text
    assert "- Marked wrong: *Alpha Suite* – *Gamma Rays* (apart). The claim is about two people." in text


# ---- the api route -------------------------------------------------------------------------------------------


def test_the_api_route_gets_one_more_call_on_a_miss(db):
    p = packed()
    bad = reading(p)
    bad["connections"][0]["points"][0]["grounds"] = ["S99"]
    replies = [bad, reading(p)]
    seen = []

    def chat(model_id, messages, **kw):
        seen.append(messages)
        return {"message": {"content": json.dumps(replies[len(seen) - 1])}, "finish": "stop", "cost": 0.2, "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    got = curate.read(p, chat=chat)
    assert got["problems"] == [] and got["made_by"] == CURATOR and got["pack"] == p["signature"]
    assert len(seen) == 2 and "S99 is no ref" in seen[1][-1]["content"]
    assert seen[0][0]["content"] == curate.PROMPT.read_text() and "[S1] a critic likens" in seen[0][1]["content"]


# ---- the ingest ----------------------------------------------------------------------------------------------


def _stage(monkeypatch, limit=3.0, reply=None):
    """The curate stage for the record `ra`, with a model that hands in `reply` as the reading and writes the texts."""
    from trane.v2 import openai_batch
    from trane.v2.connect import nominate
    from trane.v2.ingest import job as J
    from trane.v2.ingest import stages as ST

    calls = []
    text = writer()

    def chat(model_id, messages, **kw):
        calls.append(model_id)
        if model_id == CURATOR and messages[0]["content"] == curate.PROMPT.read_text():   # the writer is the same model
            return {"message": {"content": json.dumps(reply)}, "finish": "stop", "cost": 0.3, "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
        return text(model_id, messages, **kw)

    monkeypatch.setattr(openai_batch, "chat", chat)
    monkeypatch.setattr(nominate, "run", lambda: {"nominations": 0})
    jid = J.create("a1", "Tester__1960__Alpha", "Alpha Suite", "Ann Tester", "", "marco", limit=limit)
    J.update(jid, record="ra")
    ctx = ST.Ctx(J.get(jid), echo=None)
    ST.curate(ctx)
    return ctx, calls


def test_the_ingest_curates_the_new_record_through_the_api(db, monkeypatch):
    from trane.v2.ingest import stages as ST

    assert [n for n, _ in ST.STAGES][6:8] == ["connect", "curate"]
    ctx, calls = _stage(monkeypatch, reply=reading(packed()))
    assert calls == [CURATOR, W.WRITER, W.WRITER]
    assert ctx.job["result"]["curate"]["applied"] == ["ra"] and ctx.job["result"]["curate"]["texts"] == 2
    conn = store.reader()
    assert {r[0] for r in conn.execute("SELECT made_by FROM curated")} == {CURATOR}
    assert ctx.spent() == pytest.approx(0.32) and (ctx.dir / "curate" / "ra.reading.json").exists()
    assert v2_check.problems()[0] == []


def test_the_curate_stage_never_stops_a_job(db, monkeypatch):
    ctx, calls = _stage(monkeypatch, limit=0.2, reply=reading(packed()))         # no room for a reading
    assert calls == [] and "curate" not in ctx.job["result"]
    bad = reading(packed())
    bad["connections"][0]["other"] = "nowhere"
    ctx, calls = _stage(monkeypatch, reply=bad)                                    # a reading that the check refuses twice
    assert calls == [CURATOR] * 2 and "ra" in ctx.job["result"]["curate"]["refused"]
    monkeypatch.setenv("TRANE_INGEST_CURATE", "0")
    assert _stage(monkeypatch, reply=reading(packed()))[1] == []
    assert store.reader().execute("SELECT count(*) FROM curated").fetchone()[0] == 0


# ---- the migration -------------------------------------------------------------------------------------------


def test_migration_12_keeps_the_texts(tmp_path):
    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path, isolation_level=None)
    for sql in store.MIGRATIONS[:11]:
        for stmt in store._statements(sql):
            conn.execute(stmt)
    conn.execute("PRAGMA user_version=11")
    conn.execute("INSERT INTO records (id, title, artist, came_from) VALUES ('ra', 'Alpha Suite', 'Ann Tester', 'legacy')")
    conn.execute("INSERT INTO texts (kind, record, body, sources, written_by, basis) VALUES ('essay', 'ra', 'An essay.', '[]', 'test', 3)")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO texts (kind, body, sources, written_by) VALUES ('connection', 'x', '[]', 'test')")
    conn.close()
    with store.writer(path) as w:
        assert w.execute("PRAGMA user_version").fetchone()[0] == len(store.MIGRATIONS)
        assert tuple(w.execute("SELECT kind, record, body, basis FROM texts").fetchone()) == ("essay", "ra", "An essay.", 3)
        w.execute("INSERT INTO texts (kind, a, b, head, body, sentences, sources, written_by) VALUES ('connection', 'ra', 'rb', 'h', 'x', '[]', '[]', 'test')")
        with pytest.raises(sqlite3.IntegrityError):   # one text per pair
            w.execute("INSERT INTO texts (kind, a, b, head, body, sentences, sources, written_by) VALUES ('connection', 'ra', 'rb', 'h', 'x', '[]', '[]', 'test')")


def test_the_texts_come_in_one_batch_and_the_store_changes_once(db):
    from test_v2_batch import FakeOpenAI

    p = packed()
    hand_in(p, reading(p))
    fake = FakeOpenAI(lambda body: writer()("m", body["messages"])["message"]["content"])
    got = curate.apply_in_batches(budget=1, made_by=HARNESS, log=quiet, send={"request": fake, "sleep": lambda s: None})
    assert fake.sent == [2] and got["applied"] == ["ra"] and got["texts"] == 2
    assert store.reader().execute("SELECT count(*) FROM texts WHERE kind = 'connection'").fetchone()[0] == 2
