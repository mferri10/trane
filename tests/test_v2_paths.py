"""The paths (trane-a99): the finder, the four kinds, the run with the writer, a path that grows, the check, the bundle."""

import json

import pytest

from trane.v2 import build as v2_build
from trane.v2 import check as v2_check
from trane.v2 import paths, store, write

RECORDS = [  # id, title, artist, year, first session
    ("ra", "Alpha Suite", "Ann Tester", 1950, "1950-05-01"),
    ("rb", "Beta Blues", "Bob Other", 1955, "1955-05-01"),
    ("rc", "Gamma Rays", "Cy Third", 1960, "1960-05-01"),
    ("rd", "Delta", "Dee Solo", 1965, "1965-05-01"),
    ("re", "Epsilon", "Ann Tester", 1970, "1970-05-01"),
]
SWING = {"ra/one": 1.0, "rb/one": 1.6, "rc/one": 2.2, "rd/one": 2.8, "re/one": 3.4, "ra/two": 1.1, "rb/two": 1.7, "rc/two": 2.1,
         "rd/two": 2.9, "re/two": 3.3}


def add_record(conn, rid, title, artist, year, on):
    conn.execute("INSERT INTO records (id, title, artist, year, recorded_on, came_from) VALUES (?, ?, ?, ?, ?, 'ingest:1')", (rid, title, artist, year, on))
    for n, slug in enumerate(("one", "two"), 1):
        conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, ?, ?, ?, ?, 300)",
                     (f"{rid}/{slug}", rid, slug, n, f"{title} part {slug}"))
    tag = "person:" + artist.lower().replace(" ", "-")
    conn.execute("INSERT OR IGNORE INTO tags (id, type, name) VALUES (?, 'person', ?)", (tag, artist))
    conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, ?, 'leader', ?)", (rid, tag, f"record:{rid}"))
    conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, ?, 'piano', ?)", (rid, tag, f"record:{rid}"))


def feature(conn, track, name, value, data=None) -> int:
    return conn.execute("INSERT INTO features (track, name, value, data, method) VALUES (?, ?, ?, ?, 'test')",
                        (track, name, value, json.dumps(data or {}))).lastrowid


def connect(conn, a, b, line="both have busy drums", kind="measure:rate.drums", direction="aligned", same_leader=0) -> int:
    """A connection between two tracks with one factor of its own, with clips."""
    a, b = sorted((a, b))
    ev = [f"feature:{conn.execute('SELECT id FROM features WHERE track = ? LIMIT 1', (t,)).fetchone()[0]}" for t in (a, b)]
    fid = conn.execute(
        "INSERT INTO factors (layer, grain, a, b, direction, strength, evidence, clip_a, clip_b, line, made_by, kind, data) "
        "VALUES ('sound', 'track', ?, ?, ?, 0.8, ?, ?, ?, ?, 'test', ?, '{}')",
        (a, b, direction, json.dumps(ev), '{"start": 10.0, "end": 40.0}', '{"start": 50.0, "end": 80.0}', line, kind)).lastrowid
    layers = {"sound": {"aligned": 0.8, "oppositional": 0.0, "own": True}, "critical": {"aligned": 0.6, "oppositional": 0.0, "own": False}}
    conn.execute("INSERT INTO connections (grain, a, b, strength, direction, lines, factors, aligned, oppositional, layers, same_leader) "
                 "VALUES ('track', ?, ?, 1.9, 'aligned', '{}', ?, 1.9, 0, ?, ?)", (a, b, json.dumps([fid]), json.dumps(layers), same_leader))
    return fid


def moment(conn, track, at, why, qid=None, tag="term:vamp"):
    """A term on a track at a moment, from a stored quote about that passage."""
    qid = qid or f"q-{track.replace('/', '-')}"
    conn.execute("INSERT INTO quotes (id, source, quote, why, record, track, t, found) VALUES (?, 'crit-1960', ?, ?, ?, ?, ?, 1)",
                 (qid, f"The band holds the vamp at this point of {track}.", why, track.split("/")[0], track, at))
    store.add_tagging(conn, tag, track.split("/")[0], "quote", f"quote:{qid}", track, at)


@pytest.fixture
def db(library, monkeypatch):
    path = library / "data" / "v2" / "trane.sqlite"
    monkeypatch.setattr(store, "DB", path)
    monkeypatch.setattr(store, "DIR", path.parent)
    monkeypatch.setattr(paths, "LEDGER", path.parent / "paths-ledger.jsonl")
    monkeypatch.setattr(v2_build, "BUILD", library / "data" / "build-v2")
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, kind, title, author, year) VALUES ('crit-1960', 'book', 'On the Vamp', 'Carl Critic', 1960)")
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('term:vamp', 'term', 'Vamp')")
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('person:sam-side', 'person', 'Sam Side')")
        for r in RECORDS:
            add_record(conn, *r)
        for track, v in SWING.items():
            feature(conn, track, "swing_ratio", v, {"curve": {"values": [v, v, v, v], "step": 20}})
    return path


def with_term(n=4):
    with store.writer() as conn:
        for rid, *_ in RECORDS[:n]:
            moment(conn, f"{rid}/one", 60.0, f"The vamp of {rid} starts here.")


def with_player():
    """Sam Side plays the drums on four records of four leaders; a connection joins each pair of neighbours."""
    with store.writer() as conn:
        for rid in ("ra", "rb", "rc", "rd"):
            conn.execute("INSERT INTO credits (record, track, tag, role, fact) VALUES (?, ?, 'person:sam-side', 'drums', ?)", (rid, f"{rid}/two", f"record:{rid}"))
        return [connect(conn, f"{a}/two", f"{b}/two") for a, b in (("ra", "rb"), ("rb", "rc"), ("rc", "rd"))]


def chains():
    conn = store.reader()
    return {c.id: c for c in paths.find(conn)}


GOOD = {"title": "The vamp in four bands", "intro": "Each clip holds a vamp.", "used": ["c1"]}


def fake(seen, keep=None, reply=None):
    """A model that keeps `keep` (every chain when None) and writes one plain line per step."""
    def chat(model_id, messages, **kw):
        user = messages[1]["content"]
        seen.append(messages)
        if "candidate paths" in user:
            ids = [line[6:line.index("]")] for line in user.splitlines() if line.startswith("Path [")]
            out = {"keep": ids if keep is None else keep}
        else:
            n = sum(1 for line in user.splitlines() if line[:1].isdigit() and ". “" in line)
            out = reply or (GOOD | {"lines": ["The vamp holds."] * n})
        return {"message": {"content": json.dumps(out)}, "finish": "stop", "cost": 0.01, "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return chat


def quiet(*_):
    pass


# ---- the finder ----------------------------------------------------------------------------------------------


def test_a_term_path_follows_the_moments_by_date(db):
    with_term(4)
    c = chains()["term-vamp"]
    assert c.tracks == ["ra/one", "rb/one", "rc/one", "rd/one"]           # by the date of the record
    assert c.steps[0].clip == {"start": 60.0, "end": 90.0}                # 30 s from the moment of the quote
    assert c.steps[1].ground == {"tag": "term:vamp", "refs": ["quote:q-rb-one"], "words": "Vamp: The vamp of rb starts here."}
    assert [s.factor for s in c.steps] == [None] * 4                      # the term joins them, not a connection


def test_three_records_make_no_path(db):
    with_term(3)
    assert chains() == {}


def test_a_path_has_one_track_per_record(db):
    with_term(4)
    with store.writer() as conn:
        moment(conn, "ra/two", 20.0, "A second vamp on the first record.")
    c = chains()["term-vamp"]
    assert [t.split("/")[0] for t in c.tracks] == ["ra", "rb", "rc", "rd"]


def test_two_records_of_one_leader_stay_under_a_third_of_the_steps(db):
    with_term(4)
    assert "term-vamp" in chains()
    with store.writer() as conn:   # ra, rb and rc are now all by Ann Tester: two of the three steps join records of one leader
        for rid in ("rb", "rc"):
            conn.execute("UPDATE records SET artist = 'Ann Tester' WHERE id = ?", (rid,))
            conn.execute("DELETE FROM credits WHERE record = ? AND role = 'leader'", (rid,))
            conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, 'person:ann-tester', 'leader', ?)", (rid, f"record:{rid}"))
    assert "term-vamp" not in chains()


def test_a_player_path_needs_connections_and_three_leaders(db):
    fids = with_player()
    c = chains()["player-sam-side"]
    assert c.tracks == ["ra/two", "rb/two", "rc/two", "rd/two"]
    assert [s.factor for s in c.steps] == [None] + fids                    # each step points at the factor that leads to it
    assert c.steps[1].why == "both have busy drums"
    assert c.steps[0].clip == {"start": 10.0, "end": 40.0} and c.steps[1].clip == {"start": 50.0, "end": 80.0}   # the clips of the factor
    with store.writer() as conn:                                           # with one connection gone, the chain breaks
        conn.execute("DELETE FROM connections WHERE a = 'rb/two' AND b = 'rc/two'")
    assert "player-sam-side" not in chains()


def test_a_player_with_two_leaders_is_a_discography(db):
    with_player()
    with store.writer() as conn:
        for rid in ("rb", "rc", "rd"):
            conn.execute("DELETE FROM credits WHERE record = ? AND role = 'leader'", (rid,))
            conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, 'person:bob-other', 'leader', ?)", (rid, f"record:{rid}"))
            conn.execute("UPDATE records SET artist = 'Bob Other' WHERE id = ?", (rid,))
    assert "player-sam-side" not in chains()


def test_a_measure_path_rises_through_connections(db):
    with store.writer() as conn:
        for a, b in (("ra", "rb"), ("rb", "rc"), ("rc", "rd"), ("rd", "re")):
            connect(conn, f"{a}/one", f"{b}/one", kind="measure:swing_ratio")
    c = chains()["measure-swing-ratio"]
    assert c.tracks == ["ra/one", "rb/one", "rc/one", "rd/one", "re/one"]
    assert c.steps[1].why == "1.00 and 1.60 as the swing ratio" and c.steps[1].back == "1.60 and 1.00 as the swing ratio"
    assert all(s.clip["end"] - s.clip["start"] >= paths.MIN_CLIP for s in c.steps)
    turned = paths._turned(c.steps)
    assert [s.track for s in turned] == c.tracks[::-1] and turned[1].why == "3.40 and 2.80 as the swing ratio"
    assert turned[1].factor == c.steps[4].factor                           # the link keeps its factor when the chain is turned


# ---- the run -------------------------------------------------------------------------------------------------


def test_a_run_stores_the_kept_paths_and_the_check_is_green(db):
    with_term(4)
    with_player()
    seen = []
    with store.writer() as conn:   # a mark that no shown path backs, as a dropped path leaves it
        conn.execute("INSERT INTO curated (record, other, list, position, basis, pinned, points, made_by, day) VALUES "
                     "('ra', 'rd', 'alike', 1, 'memory', 1, '[{\"text\": \"Both vamp.\", \"memory\": true, \"grounds\": []}]', 'm', '2026-01-01')")
    out = paths.run(budget=1.0, chat=fake(seen, keep=["term-vamp"]), log=quiet, today="2026-12-19")
    assert out["kept"] == ["term-vamp"] and out["refused"] == ["player-sam-side"] and out["usd"] == pytest.approx(0.02)
    with store.writer() as conn:
        assert conn.execute("SELECT pinned FROM curated").fetchone()[0] == 0
        conn.execute("DELETE FROM curated")
    conn = store.reader()
    p = paths.stored(conn)["term-vamp"]
    assert p["title"] == "The vamp in four bands" and p["created_at"] == p["changed_at"] == "2026-12-19"
    assert [s.track for s in p["steps"]] == ["ra/one", "rb/one", "rc/one", "rd/one"]
    texts = conn.execute("SELECT track, body, sources FROM texts WHERE kind = 'path' ORDER BY id").fetchall()
    assert texts[0]["body"] == "Each clip holds a vamp." and json.loads(texts[0]["sources"]) == ["source:crit-1960"]
    assert [t["track"] for t in texts[1:]] == ["ra/one", "rb/one", "rc/one", "rd/one"]
    assert v2_check.problems()[0] == []
    # The model saw the chain, and no track that code did not link.
    assert "“Alpha Suite part one”, from Alpha Suite (Ann Tester, 1950)" in seen[1][1]["content"]
    # A second run offers the refused chain no more, and calls no model.
    again = []
    out = paths.run(budget=1.0, chat=fake(again), log=quiet, today="2026-12-20")
    assert out["candidates"] == 0 and again == []


def test_no_budget_no_call_and_no_write(db):
    with_term(4)
    seen = []
    out = paths.run(budget=0, chat=fake(seen), log=quiet)
    assert seen == [] and out["kept"] == [] and paths.stored(store.reader(), None) == {}


def test_the_writer_cannot_add_a_step(db):
    with_term(4)
    reply = GOOD | {"lines": ["One."] * 5}      # five lines for four steps
    out = paths.run(budget=1.0, chat=fake([], reply=reply), log=quiet)
    assert out["failed"] == ["term-vamp"] and paths.stored(store.reader()) == {}
    assert paths.stored(store.reader(), "dropped")["term-vamp"]["data"]["reason"] == "text"


def test_a_name_from_memory_fails_the_text(db):
    with_term(4)
    conn = store.reader()
    w = paths.World(conn)
    pk = paths.pack(w, conn, paths.find(conn, w)[0])
    bad = GOOD | {"intro": "Miles Davis loved a vamp.", "lines": ["The vamp holds."] * 4}
    out = write.write_path(pk, writer="test/writer", chat=fake([], reply=bad))
    assert not out["ok"] and out["attempts"] == 2 and {p["what"] for p in out["problems"]} == {"intro: Miles", "intro: Davis"}
    ok = write.write_path(pk, writer="test/writer", chat=fake([], reply=GOOD | {"lines": ["The vamp holds."] * 4}))
    assert ok["ok"] and ok["sources"] == ["source:crit-1960"] and ok["title"] == "The vamp in four bands"


def test_a_new_record_grows_only_the_path_it_scores_into(db):
    with_term(4)
    with_player()
    paths.run(budget=1.0, chat=fake([]), log=quiet, today="2026-12-19")
    assert sorted(paths.stored(store.reader())) == ["player-sam-side", "term-vamp"]
    with store.writer() as conn:   # a new record, made between rb and rc, with a vamp at a moment
        add_record(conn, "rn", "New Thing", "Ned New", 1957, "1957-01-01")
        moment(conn, "rn/one", 30.0, "The vamp of the new record.")
        moment(conn, "re/one", 30.0, "An old record gets a moment late.")
    seen = []
    out = paths.run(budget=1.0, chat=fake(seen), log=quiet, today="2026-12-25")
    assert out["grown"] == ["term-vamp"] and out["kept"] == []
    got = paths.stored(store.reader())
    vamp = got["term-vamp"]
    assert [s.track for s in vamp["steps"]] == ["ra/one", "rb/one", "rn/one", "rc/one", "rd/one"]   # in its place by date; `re` was seen before
    assert vamp["title"] == "The vamp in four bands" and vamp["created_at"] == "2026-12-19" and vamp["changed_at"] == "2026-12-25"
    assert [s.added_at for s in vamp["steps"]] == ["2026-12-19", "2026-12-19", "2026-12-25", "2026-12-19", "2026-12-19"]
    assert "Do not write a title" in seen[0][1]["content"]
    assert got["player-sam-side"]["changed_at"] == "2026-12-19"            # the other path did not change
    assert v2_check.problems()[0] == []
    # Nothing new: the next run changes nothing.
    assert paths.run(budget=1.0, chat=fake([]), log=quiet, today="2026-12-26")["grown"] == []


def test_a_grown_path_keeps_the_factors_of_its_links(db):
    fids = with_player()
    paths.run(budget=1.0, chat=fake([]), log=quiet, today="2026-12-19")
    with store.writer() as conn:   # a new record between rb and rc, with Sam Side and a connection to both neighbours
        add_record(conn, "rn", "New Thing", "Ned New", 1957, "1957-01-01")
        feature(conn, "rn/two", "swing_ratio", 2.0)
        conn.execute("INSERT INTO credits (record, track, tag, role, fact) VALUES ('rn', 'rn/two', 'person:sam-side', 'drums', 'record:rn')")
        new = [connect(conn, "rb/two", "rn/two"), connect(conn, "rn/two", "rc/two")]
    out = paths.run(budget=1.0, chat=fake([]), log=quiet, today="2026-12-25")
    assert out["grown"] == ["player-sam-side"]
    steps = paths.stored(store.reader())["player-sam-side"]["steps"]
    assert [s.track for s in steps] == ["ra/two", "rb/two", "rn/two", "rc/two", "rd/two"]
    assert [s.factor for s in steps] == [None, fids[0], new[0], new[1], fids[2]]   # the old link rb – rc gave way to two new ones
    assert v2_check.problems()[0] == []


# ---- the check and the bundle --------------------------------------------------------------------------------


def test_the_check_wants_a_reason_for_every_step(db):
    with_term(4)
    paths.run(budget=1.0, chat=fake([]), log=quiet)
    with store.writer() as conn:
        conn.execute("UPDATE path_steps SET ground = '{}' WHERE path = 'term-vamp' AND position = 3")
    assert v2_check.problems()[0] == ["path term-vamp step 3: no factor and no term joins it with the step before"]


def test_the_bundle_holds_the_list_and_one_file_per_path(db):
    with_term(4)
    with_player()
    paths.run(budget=1.0, chat=fake([], keep=["term-vamp"]), log=quiet, today="2026-12-19")
    v2_build.build()
    listing = json.loads((v2_build.BUILD / "paths.json").read_text())["paths"]
    assert [(p["id"], p["steps"], p["from"], p["to"], p["tag"]) for p in listing] == [("term-vamp", 4, 1950, 1965, "term:vamp")]   # the refused chain is no path
    one = json.loads((v2_build.BUILD / "path" / "term-vamp.json").read_text())
    assert one["intro"]["body"] == "Each clip holds a vamp." and one["intro"]["sources"][0]["short"] == "Carl Critic 1960"
    first = one["steps"][0]
    assert (first["track"], first["slug"], first["record_title"], first["start"], first["end"]) == ("ra/one", "one", "Alpha Suite", 60.0, 90.0)
    assert first["line"] == "The vamp holds." and first["why"] == "Vamp: The vamp of ra starts here." and first["new"] is False
    assert not (v2_build.BUILD / "path" / "player-sam-side.json").exists()


def test_a_listened_mark_stays_on_its_clip_when_the_path_grows(db, client):
    with_term(4)
    paths.run(budget=1.0, chat=fake([]), log=quiet, today="2026-12-19")
    v2_build.build()
    assert v2_build.path_marks() == {f"term-vamp/{r}/one" for r in ("ra", "rb", "rc", "rd")}
    marks = client.post("/api/mark/path/term-vamp/rb/one").json()["marks"]
    assert list(marks["path"]) == ["term-vamp/rb/one"]
    assert client.post("/api/mark/path/term-vamp/re/one").status_code == 404      # no clip of the path
    assert client.post("/api/mark/path/no-path/rb/one").status_code == 404
    with store.writer() as conn:
        add_record(conn, "rn", "New Thing", "Ned New", 1952, "1952-01-01")       # it enters before the marked clip
        moment(conn, "rn/one", 30.0, "The vamp of the new record.")
    paths.run(budget=1.0, chat=fake([]), log=quiet, today="2026-12-25")
    v2_build.build()
    one = json.loads((v2_build.BUILD / "path" / "term-vamp.json").read_text())
    assert [(s["track"], s["new"]) for s in one["steps"]][:3] == [("ra/one", False), ("rn/one", True), ("rb/one", False)]
    assert one["path"]["grew"] and one["path"]["changed"] == "2026-12-25" and one["path"]["created"] == "2026-12-19"
    assert list(client.get("/api/me").json()["marks"]["path"]) == ["term-vamp/rb/one"]
    assert client.delete("/api/mark/path/term-vamp/rb/one").json()["marks"]["path"] == {}
