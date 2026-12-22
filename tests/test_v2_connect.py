"""The connection engine (trane-a91): the layers, the sum, the store, the clips, the model class, the proof."""

import json
import urllib.request

import numpy as np
import pytest

import trane.ask.index as ask_index
import trane.sources as sources
from trane.v2 import build as v2_build
from trane.v2 import check as v2_check
from trane.v2 import store
from trane.v2.connect import aggregate, classify, clips, critical, historical, nominate, review, social, sound, text_credits, texts, tune
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library, layer_score, noisy_or, rarity

REL = {r: f"0000000{i}-0000-0000-0000-000000000000" for i, r in enumerate(("alpha", "beta", "gamma", "delta"), 1)}
WORK = "99999999-0000-0000-0000-000000000000"
RECORDS = [  # id, title, artist, year, first session
    ("alpha", "Alpha Suite", "Ann Tester", 1960, "1960-05-01"),
    ("beta", "Beta Blues", "Ann Tester", 1960, "1960-11-01"),
    ("gamma", "Gamma Rays Forever", "Bob Other", 1975, "1975-03-03"),
    ("delta", "Delta", "Dee Solo", 1985, "1985-01-01"),
]
# The grid share of the eight tracks: two per record. alpha is free, gamma is steady.
GRID = {"alpha/one": 0.01, "alpha/two": 0.03, "beta/one": 0.50, "beta/two": 0.52, "gamma/one": 0.99, "gamma/two": 0.97,
        "delta/one": 0.55, "delta/two": 0.45}


@pytest.fixture
def db(library, monkeypatch):
    path = library / "data" / "v2" / "trane.sqlite"
    monkeypatch.setattr(store, "DB", path)
    monkeypatch.setattr(store, "DIR", path.parent)
    monkeypatch.setattr(v2_build, "BUILD", library / "data" / "build-v2")
    monkeypatch.setattr(review, "MARKS", path.parent / "review" / "marks.json")
    monkeypatch.setattr(review, "SESSION", library / "bench" / "connections")
    monkeypatch.setattr(classify, "LEDGER", path.parent / "connect-ledger.jsonl")
    with store.writer() as conn:
        for rid, title, artist, year, on in RECORDS:
            conn.execute("INSERT INTO records (id, title, artist, year, recorded_on, mb_release, came_from) VALUES (?, ?, ?, ?, ?, ?, 'ingest:1')",
                         (rid, title, artist, year, on, REL[rid]))
            for n, slug in enumerate(("one", "two"), 1):
                conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, ?, ?, ?, ?, 200)",
                             (f"{rid}/{slug}", rid, slug, n, f"{title} part {slug}"))
        for tag, name in (("person:ann-tester", "Ann Tester"), ("person:carl-drums", "Carl Drums"), ("person:pat-producer", "Pat Producer"),
                          ("person:bob-other", "Bob Other"), ("person:dee-solo", "Dee Solo")):
            conn.execute("INSERT INTO tags (id, type, name) VALUES (?, 'person', ?)", (tag, name))
        credits = [("alpha", "person:ann-tester", "leader"), ("alpha", "person:ann-tester", "tenor saxophone"),
                   ("beta", "person:ann-tester", "leader"), ("beta", "person:ann-tester", "tenor saxophone"),
                   ("alpha", "person:carl-drums", "drums (drum set)"), ("gamma", "person:carl-drums", "drums (drum set)"),
                   ("gamma", "person:bob-other", "leader"), ("delta", "person:dee-solo", "leader"),
                   ("alpha", "person:pat-producer", "producer"), ("delta", "person:pat-producer", "producer")]
        for rid, tag, role in credits:
            conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, ?, ?, ?)", (rid, tag, role, f"mb:release/{REL[rid]}"))
        for track, value in GRID.items():
            conn.execute("INSERT INTO features (track, name, value, data, method) VALUES (?, 'grid_share', ?, '{}', 'test')", (track, value))
    return path


def lib_of(path=None):
    return Library(store.reader(path))


def feature(conn, track, name, value, data=None):
    conn.execute("INSERT INTO features (track, name, value, data, method) VALUES (?, ?, ?, ?, 'test')", (track, name, value, json.dumps(data or {})))


# ---- small rules ---------------------------------------------------------------------------------------------


def test_rarity_and_the_sum_under_one():
    assert rarity(2, 37) == 1.0
    assert rarity(37, 37) == 0.0
    assert 0 < rarity(12, 37) < rarity(4, 37) < 1
    assert noisy_or([0.5, 0.5]) == 0.75
    assert noisy_or([]) == 0.0


def test_a_layer_counts_the_strongest_factor_of_a_family(db):
    lib = lib_of()
    fs = [f for f in historical.factors(lib) if f.pair == ("alpha", "beta")]
    assert [f.kind for f in fs] == ["date"]
    twice = fs + [type(fs[0])(**{**fs[0].__dict__, "kind": "era:x", "strength": 0.2})]
    assert layer_score(twice, "aligned") == pytest.approx(fs[0].strength)   # the date and the era are one family


# ---- social --------------------------------------------------------------------------------------------------


def test_a_shared_player_is_weighted_by_the_role(db):
    fs = {(f.pair, f.kind): f for f in social.factors(lib_of())}
    lead = fs[(("alpha", "beta"), "person:ann-tester")]
    assert lead.strength == 1.0 and lead.line == "Ann Tester leads both"
    assert lead.evidence == [f"mb:release/{REL['alpha']}", f"mb:release/{REL['beta']}"]
    side = fs[(("alpha", "gamma"), "person:carl-drums")]
    assert side.strength == pytest.approx(S.ROLE["rhythm"]) and "drums" in side.line


def test_a_producer_is_no_player(db):
    fs = [f for f in social.factors(lib_of()) if f.pair == ("alpha", "delta")]
    assert [f.kind for f in fs] == ["producer:pat-producer"]
    assert fs[0].strength == pytest.approx(S.PRODUCER)   # two records of four: as rare as it gets


def test_a_player_on_few_tracks_is_a_guest(db):
    with store.writer() as conn:
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('person:gus-guest', 'person', 'Gus Guest')")
        conn.execute("INSERT INTO credits (record, track, tag, role, fact) VALUES ('alpha', 'alpha/one', 'person:gus-guest', 'trumpet', ?)", (f"mb:release/{REL['alpha']}",))
        for n in range(3, 6):
            conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, 'alpha', ?, ?, 'More', 100)", (f"alpha/m{n}", f"m{n}", n))
    who = social.people(lib_of())
    assert who["alpha"]["person:gus-guest"]["cls"] == "guest"
    assert who["alpha"]["person:carl-drums"]["cls"] == "rhythm"
    assert who["alpha"]["person:pat-producer"]["cls"] is None


# ---- historical ----------------------------------------------------------------------------------------------


def test_the_date_factor_falls_to_nothing_at_the_span(db):
    fs = {f.pair: f for f in historical.factors(lib_of())}
    assert fs[("alpha", "beta")].strength == pytest.approx(1 - 184 / S.DATE_SPAN_DAYS, abs=1e-3)
    assert "6 months apart" in fs[("alpha", "beta")].line
    assert ("alpha", "gamma") not in fs   # fifteen years
    assert all(f.direction == "aligned" for f in fs.values())


# ---- sound ---------------------------------------------------------------------------------------------------


def test_places_and_depths():
    v = np.array([0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    assert sound.places(v)[0] == pytest.approx(0.05) and sound.places(v)[-1] == pytest.approx(0.95)
    d = sound.depths(v, noise=0.01)
    assert d[0] == pytest.approx(-0.75) and d[1] == pytest.approx(-0.25) and d[-1] == pytest.approx(0.75)
    assert list(d[2:8]) == [0.0] * 6   # the middle three fifths make no factor
    tied = sound.places(np.array([0.0, 0.0, 0.0, 0.0, 1.0]))
    assert tied[0] == tied[3] == pytest.approx(0.4)   # equal values share the middle of their places
    assert np.isnan(sound.depths(np.array([np.nan, 1.0, 2.0]), 0.01)[0])


def test_a_value_inside_the_noise_makes_no_depth():
    v = np.array([1.00, 1.01, 1.02, 1.03, 1.04, 1.05, 1.06, 1.07, 1.08, 1.09])
    assert not sound.depths(v, noise=0.1).any()   # the whole library moves less than a second encoding does


def test_two_tracks_in_one_tail_align_and_two_in_opposite_tails_oppose(db):
    snd = sound.Sound(lib_of())
    same = snd.pair("track", "gamma/one", "gamma/two")
    assert not same or all(f.direction == "aligned" for f in same)
    apart = snd.pair("track", "alpha/one", "gamma/one")
    assert [(f.kind, f.direction) for f in apart] == [("measure:grid_share", "oppositional")]
    f = apart[0]
    assert f.audible and f.data["a"]["value"] == 0.01 and f.data["b"]["value"] == 0.99
    assert "almost no steady beat" in f.line and "a steady beat all through" in f.line
    assert f.evidence[0].startswith("feature:") and len(f.evidence) == 2
    assert snd.pair("track", "beta/one", "delta/one") == []   # both in the middle


def test_an_absent_value_makes_no_factor(db):
    with store.writer() as conn:
        conn.execute("UPDATE features SET value = NULL, data = ? WHERE track = 'gamma/one'", (json.dumps({"absent": "no beat"}),))
    snd = sound.Sound(lib_of())
    assert snd.pair("track", "alpha/one", "gamma/one") == []


def test_a_record_is_the_mean_of_its_tracks(db):
    snd = sound.Sound(lib_of())
    fs = snd.pair("record", "alpha", "gamma")
    assert [(f.kind, f.direction) for f in fs] == [("measure:grid_share", "oppositional")]
    assert fs[0].data["a"]["tracks"] == 2 and fs[0].clip_a is None
    # One free track and one steady track: the record has no depth, so no factor.
    with store.writer() as conn:
        conn.execute("UPDATE features SET value = 0.98 WHERE track = 'alpha/two'")
    assert sound.Sound(lib_of()).pair("record", "alpha", "gamma") == []


def test_an_embedding_links_mutual_neighbours_only(db):
    rng = np.random.default_rng(1)
    base = rng.normal(size=16)
    with store.writer() as conn:
        for t in GRID:
            v = rng.normal(size=16)
            if t in ("alpha/one", "delta/one"):
                v = base + 0.01 * rng.normal(size=16)
            feature(conn, t, "embed.horn", None, {"vector": list(map(float, v))})
    snd = sound.Sound(lib_of())
    fs = [f for f in snd.pair("track", "alpha/one", "delta/one") if f.kind == "embed:horn"]
    assert len(fs) == 1 and fs[0].direction == "aligned" and fs[0].strength == pytest.approx(S.EMBED)
    assert not fs[0].audible and fs[0].clip_a is None
    assert fs[0].data["a"] == 1 and fs[0].data["b"] == 1   # each is the nearest of the other


# ---- the sum -------------------------------------------------------------------------------------------------


def run(**kw):
    return aggregate.run(log=lambda m: None, **kw)


def test_one_shared_player_alone_is_no_connection(db):
    res = run()
    pairs = {c.pair: c for c in res.connections if c.grain == "record"}
    assert ("alpha", "delta") not in pairs          # one layer: the producer
    assert ("alpha", "beta") in pairs               # the leader and the date
    c = pairs[("alpha", "beta")]
    assert set(c.layers) >= {"social", "historical"} and c.direction == "aligned"
    assert c.aligned == pytest.approx(sum(v["aligned"] for v in c.layers.values()), abs=1e-3)


def test_an_oppositional_connection_needs_common_ground_and_a_far_measure(db):
    res = run()
    c = {c.pair: c for c in res.connections if c.grain == "record"}[("alpha", "gamma")]
    # Carl Drums is the common ground; the grid share is far apart.
    assert c.oppositional > 0 and c.direction == "oppositional"
    assert c.oppositional == pytest.approx(S.CONTRAST_WEIGHT * c.layers["sound"]["oppositional"] + min(c.aligned, S.GROUND_CAP), abs=1e-3)
    assert "steady beat" in c.lines["sound"]
    # With no shared player there is no ground: the far measure alone is one layer, and no connection.
    with store.writer() as conn:
        conn.execute("DELETE FROM credits WHERE tag = 'person:carl-drums'")
    assert ("alpha", "gamma") not in {c.pair for c in run().connections}


def test_a_track_connection_counts_the_layers_of_its_records(db, monkeypatch):
    monkeypatch.setitem(S.FLOOR, "track", {"aligned": 1.0, "oppositional": 1.0})
    res = run()
    tracks = {c.pair: c for c in res.connections if c.grain == "track"}
    c = tracks[("alpha/one", "gamma/one")]
    assert c.layers["sound"]["own"] and not c.layers["social"]["own"]
    assert [f.layer for f in c.factors] == ["sound"]         # its own factors only
    assert "Carl Drums" in c.lines["social"]
    assert not any(a.split("/")[0] == b.split("/")[0] for a, b in tracks)   # never two tracks of one record
    assert ("beta/one", "delta/one") not in tracks           # no factor of its own


def test_a_factor_keeps_its_id_and_a_gone_factor_goes(db):
    run()
    conn = store.reader()
    before = {(r["grain"], r["a"], r["b"], r["layer"], r["kind"]): r["id"] for r in conn.execute("SELECT * FROM factors")}
    conn.close()
    assert before
    run()
    conn = store.reader()
    after = {(r["grain"], r["a"], r["b"], r["layer"], r["kind"]): r["id"] for r in conn.execute("SELECT * FROM factors")}
    assert after == before
    conn.close()
    # A path step holds one factor; the others of a pair that breaks are deleted.
    gone = [i for k, i in before.items() if k[1:3] == ("alpha", "beta")]
    with store.writer() as conn:
        conn.execute("INSERT INTO paths (id, title) VALUES ('p', 'P')")
        conn.execute("INSERT INTO path_steps (path, position, track, factor) VALUES ('p', 1, 'alpha/one', ?)", (gone[0],))
        conn.execute("UPDATE records SET recorded_on = '1990-01-01', year = 1990 WHERE id = 'beta'")
        conn.execute("DELETE FROM credits WHERE record = 'beta'")
    run()
    conn = store.reader()
    left = {r["id"] for r in conn.execute("SELECT id FROM factors")}
    assert gone[0] in left and not (set(gone[1:]) & left)
    assert ("record", "alpha", "beta") not in {(r["grain"], r["a"], r["b"]) for r in conn.execute("SELECT * FROM connections")}


def test_the_store_passes_its_check_and_the_bundle_carries_both_sums(db):
    run()
    errs, _ = v2_check.problems()
    assert errs == []
    v2_build.build(check=False)
    data = json.loads((v2_build.BUILD / "connections" / "alpha.json").read_text())
    row = next(r for r in data["records"] if r["other"] == "gamma")
    assert row["oppositional"] > 0 and set(row["layers"]) == {"social", "sound"}
    f = next(f for f in row["factors"] if f["layer"] == "sound")
    assert f["kind"] == "measure:grid_share" and f["data"]["measure"] == "grid_share"


def test_ranks_and_the_featured_track(db, monkeypatch):
    monkeypatch.setitem(S.FLOOR, "track", {"aligned": 1.0, "oppositional": 1.0})
    res = run(packs={"beta": "two"})
    conn = store.reader()
    top = conn.execute("SELECT * FROM ranks WHERE name = 'grid_share' AND place = 1").fetchone()
    assert top["track"] == "gamma/one" and top["of"] == 8 and top["share"] > 0.9
    assert conn.execute("SELECT featured FROM records WHERE id = 'beta'").fetchone()[0] == "beta/two"   # the pack names it
    assert res.featured["alpha"] == ("alpha/one", "connections")                                           # the most connections
    assert conn.execute("SELECT featured FROM records WHERE id = 'delta'").fetchone()[0] is None           # no connection, no pack


# ---- the rules of round 2 ------------------------------------------------------------------------------------


def test_the_date_alone_is_no_reason(db, monkeypatch):
    # delta moves beside alpha in time; they share a producer (0.4) and the date. Under REASON_MIN that is no connection.
    with store.writer() as conn:
        conn.execute("UPDATE records SET recorded_on = '1960-06-01', year = 1960 WHERE id = 'delta'")
    monkeypatch.setattr(S, "REASON_MIN", 0.5)
    assert ("alpha", "delta") not in {c.pair for c in run().connections}
    monkeypatch.setattr(S, "REASON_MIN", 0.0)
    assert ("alpha", "delta") in {c.pair for c in run().connections}


def _named(conn, tag, rid, authors, track=None, dissent=None):
    """Quotes of these authors that name the record with the tag (trane-a93: an era or a style comes from quotes)."""
    for author in authors:
        sid = f"src-{author.lower()}"
        conn.execute("INSERT OR IGNORE INTO sources (id, kind, title, author) VALUES (?, 'book', 'A Book', ?)", (sid, author))
        qid = f"q-{tag}-{rid}-{author}-{track or ''}"
        conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES (?, ?, 'words', ?, 1)", (qid, sid, rid))
        store.add_tagging(conn, tag, rid, "quote", f"quote:{qid}", track, named_by="critic", dissent=dissent)


def test_an_era_joins_only_records_of_ten_years(db):
    with store.writer() as conn:
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('era:late', 'era', 'Late and after')")
        for rid in ("alpha", "gamma", "delta"):   # 1960, 1975, 1985
            _named(conn, "era:late", rid, ["Smith", "Jones"])
    eras = {f.pair for f in historical.factors(lib_of()) if f.kind == "era:late"}
    assert eras == {("delta", "gamma")}   # ten years; alpha is 15 and 25 years away


def test_a_style_counts_with_two_independent_sources_on_the_whole_record(db):
    with store.writer() as conn:
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('style:free', 'style', 'Free jazz')")
        _named(conn, "style:free", "alpha", ["Smith", "Jones"])
        _named(conn, "style:free", "gamma", ["Smith", "Jones"])
        _named(conn, "style:free", "beta", ["Smith"])                            # one source: a detail
        _named(conn, "style:free", "delta", ["Smith", "Jones"], track="delta/one")  # one track does not speak for the record
    pairs = {f.pair for f in historical.factors(lib_of()) if f.kind == "style:free"}
    assert pairs == {("alpha", "gamma")}
    with store.writer() as conn:
        _named(conn, "style:free", "beta", ["Brown"], dissent="denies")          # a dissent is no second source
    assert {f.pair for f in historical.factors(lib_of()) if f.kind == "style:free"} == {("alpha", "gamma")}


def test_one_track_in_a_tail_does_not_speak_for_a_record(db):
    with store.writer() as conn:
        for n in range(3, 6):
            conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, 'alpha', ?, ?, 'More', 100)", (f"alpha/m{n}", f"m{n}", n))
            feature(conn, f"alpha/m{n}", "grid_share", 0.5)
    snd = sound.Sound(lib_of())
    assert snd.pair("record", "alpha", "gamma") == []            # two of five tracks are free: the record is not
    assert snd.pair("track", "alpha/one", "gamma/one")           # the tracks still oppose


def test_a_measure_that_follows_the_tempo_counts_once_with_it(db):
    slow, fast = {"alpha/one": 50, "alpha/two": 55}, {"gamma/one": 300, "gamma/two": 310}
    with store.writer() as conn:
        for i, t in enumerate(GRID):
            feature(conn, t, "tempo", slow.get(t) or fast.get(t) or 150 + i)
            feature(conn, t, "rate.drums", 1.0 if t in slow else 9.0 if t in fast else 5.0 + i / 10)
    snd = sound.Sound(lib_of())
    fs = {f.kind: f for f in snd.pair("track", "alpha/one", "gamma/one")}
    assert fs["measure:tempo"].family == "tempo" and fs["measure:rate.drums"].family == "tempo"
    assert fs["measure:rate.drums"].data["echo"] == "tempo"
    al, op = snd.scores("track")
    i, j = snd.index["track"]["alpha/one"], snd.index["track"]["gamma/one"]
    fam = {}
    for f in fs.values():
        fam[f.family] = max(fam.get(f.family, 0), f.strength)
    assert op[i, j] == pytest.approx(1 - np.prod([1 - v for v in fam.values()]))   # the matrix and the factors agree
    assert len(fam) == 2                                                           # the pulse and the tempo: the drums add nothing


def test_the_leader_is_the_artist_and_a_line_for_one_track_is_a_guest(db):
    with store.writer() as conn:
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('person:fay-featured', 'person', 'Fay Featured'), ('person:ann-tester-quartet', 'person', 'Ann Tester Quartet')")
        fact = f"mb:release/{REL['alpha']}"
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('alpha', 'person:fay-featured', 'leader', ?)", (fact,))
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('alpha', 'person:fay-featured', 'harp', ?)", (fact,))
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('alpha', 'person:ann-tester-quartet', 'leader', ?)", (fact,))
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('alpha', 'person:bob-other', 'bass (Alpha Suite part one)', ?)", (fact,))
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('alpha', 'person:dee-solo', 'piano (all but Alpha Suite part two)', ?)", (fact,))
    who = social.people(lib_of())["alpha"]
    assert who["person:fay-featured"]["cls"] == "front"          # a "featuring" credit makes no leader
    assert who["person:ann-tester-quartet"]["cls"] == "leader"   # the band that carries the artist's name
    assert who["person:bob-other"]["cls"] == "guest"             # a line for one track
    assert who["person:dee-solo"]["cls"] == "rhythm"             # "all but" is a whole credit


def test_a_contrast_of_a_critic_makes_an_opposition_and_one_leader_is_tagged(db, library, monkeypatch):
    with_texts(library, {"crit-c": ("Dora Other", FILL + "Tester's Alpha Suite is not at all like Beta Blues: the one is loose where the other is strict. " + FILL)})
    lib = lib_of()
    item = critical.pool(lib)[("record", "alpha", "beta")][0]
    with store.writer() as conn:
        conn.execute("INSERT INTO classes (key, grain, a, b, ref, text, relation, words, model) VALUES (?, 'record', 'alpha', 'beta', ?, ?, 'contrasts', 'is not at all like', 'm')",
                     (critical.key("alpha", "beta", item["text"]), item["ref"], item["text"]))
    c = {c.pair: c for c in run().connections}[("alpha", "beta")]
    assert c.oppositional > 0 and c.layers["sound"]["oppositional"] == 0 if "sound" in c.layers else c.oppositional > 0   # no far measure
    assert c.same_leader                                           # Ann Tester leads both
    conn = store.reader()
    assert conn.execute("SELECT same_leader FROM connections WHERE a = 'alpha' AND b = 'beta'").fetchone()[0] == 1
    assert conn.execute("SELECT same_leader FROM connections WHERE a = 'alpha' AND b = 'gamma'").fetchone()[0] == 0
    monkeypatch.setattr(S, "CONTRAST_BY_CRITIC", False)
    assert {c.pair: c for c in run().connections}[("alpha", "beta")].oppositional == 0


def test_a_common_term_counts_for_almost_nothing(db, monkeypatch):
    monkeypatch.setattr(S, "TERM_MAX_SHARE", 1.0)
    monkeypatch.setattr(S, "TERM_POWER", 3.0)   # four records are few: the power is higher here than in the settings
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, kind, title, author) VALUES ('rev', 'review', 'A Review', 'Carl Critic')")
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('term:vamp', 'term', 'Vamp'), ('term:head', 'term', 'Head')")
        for rid, _, _, _, _ in RECORDS:
            conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES (?, 'rev', 'Words about it.', ?, 1)", (f"{rid}:t", rid))
        for rid in ("alpha", "beta", "gamma"):
            store.add_tagging(conn, "term:head", rid, "quote", f"quote:{rid}:t")     # three of four records
        for rid in ("alpha", "gamma"):
            store.add_tagging(conn, "term:vamp", rid, "quote", f"quote:{rid}:t")     # two
    fs = {f.pair: f for f in critical.factors(lib_of(), None, {}) if f.kind == "terms"}
    assert set(fs) == {("alpha", "gamma")}                       # "head" alone is under the least factor
    assert [t["tag"] for t in fs[("alpha", "gamma")].data["terms"]] == ["term:vamp"]


# ---- clips ---------------------------------------------------------------------------------------------------


def test_a_clip_is_the_window_where_the_value_holds(db):
    with store.writer() as conn:
        feature(conn, "alpha/one", "swing_ratio", 2.0, {"curve": {"step": 20.0, "values": [None, 1.2, 2.1, 3.0]}})
        feature(conn, "alpha/one", "states", None, {"states": [[0.0, "other"], [40.0, "walk"], [150.0, "pedal"]]})
        feature(conn, "alpha/one", "sections", None, {"sections": [{"start": 0, "kind": "intro", "lead": "piano"},
                                                                  {"start": 12.0, "kind": "theme", "lead": "tenor saxophone"},
                                                                  {"start": 70.0, "kind": "solo", "lead": "piano"}]})
    lib = lib_of()
    assert clips.of_measure(lib, "alpha/one", "swing_ratio", True) == {"start": 35.0, "end": 65.0}   # the window at 2.1, 5 s each side
    assert clips.of_measure(lib, "alpha/one", "bass_walk", True) == {"start": 80.0, "end": 110.0}     # the middle of the walk
    assert clips.of_measure(lib, "alpha/one", "lead_share.piano", True) == {"start": 70.0, "end": 100.0}
    assert clips.of_theme(lib, "alpha/one") == {"start": 12.0, "end": 42.0}
    assert clips.of_measure(lib, "alpha/one", "harmony_rate", True) is None
    assert clips.of_theme(lib, "alpha/two") is None
    assert clips.clip(190, 230, 200) == {"start": 190.0, "end": 200.0}
    assert clips.clip(198, 230, 200) is None


def test_the_steady_runs_come_from_the_tracked_beats(db, library):
    folder = library / "data" / "evidence" / "alpha" / "one"
    folder.mkdir(parents=True)
    steady = [i * 0.5 for i in range(100)]                       # 0 to 49.5 s on a grid
    free = [50 + x for x in np.cumsum(np.random.default_rng(2).uniform(0.2, 1.4, 60))]
    (folder / "beats.json").write_text(json.dumps({"beats": steady + free}))
    runs = clips.steady_runs("alpha/one")
    assert runs and runs[0][0] == 0.0 and 45 < runs[0][1] < 52
    lib = lib_of()
    hi = clips.of_measure(lib, "alpha/one", "grid_share", True)
    lo = clips.of_measure(lib, "alpha/one", "grid_share", False)
    assert hi["end"] <= 52 and lo["start"] >= 45
    assert clips.steady_runs("alpha/two") is None                # no beats file: no clip


# ---- tune ----------------------------------------------------------------------------------------------------


def test_the_same_work_joins_two_tracks_of_two_records(db):
    with store.writer() as conn:
        for t in ("alpha/one", "alpha/two", "delta/one"):
            conn.execute("INSERT INTO track_works (track, mb_work, title) VALUES (?, ?, 'Old Tune')", (t, WORK))
        feature(conn, "alpha/one", "sections", None, {"sections": [{"start": 5.0, "kind": "theme", "lead": "band"}]})
        feature(conn, "delta/one", "sections", None, {"sections": [{"start": 0.0, "kind": "theme", "lead": "band"}]})
    fs = tune.factors(lib_of())
    tracks = {f.pair: f for f in fs if f.grain == "track"}
    assert set(tracks) == {("alpha/one", "delta/one"), ("alpha/two", "delta/one")}   # never the two takes of one record
    f = tracks[("alpha/one", "delta/one")]
    assert f.kind == f"work:{WORK}" and f.evidence == [f"mb:work/{WORK}"] and f.audible
    assert f.clip_a == {"start": 5.0, "end": 35.0} and f.clip_b == {"start": 0.0, "end": 30.0}
    assert tracks[("alpha/two", "delta/one")].clip_a is None    # one side has no theme: no clips at all
    rec = [f for f in fs if f.grain == "record"]
    assert [(f.pair, f.strength) for f in rec] == [(("alpha", "delta"), S.WORK_RECORD)]


def _writes(conn, tag, name, works: dict, role="composer"):
    """`works`: track -> work id. The person wrote each work."""
    conn.execute("INSERT OR IGNORE INTO tags (id, type, name) VALUES (?, 'person', ?)", (tag, name))
    for track, w in works.items():
        conn.execute("INSERT OR IGNORE INTO track_works (track, mb_work, title) VALUES (?, ?, ?)", (track, w, f"Tune {w[:2]}"))
        conn.execute("INSERT INTO work_credits (mb_work, tag, role, fact) VALUES (?, ?, ?, ?)", (w, tag, role, f"mb:work/{w}"))


def _w(n: int) -> str:
    return f"{n:02d}000000-0000-0000-0000-000000000000"


def test_tunes_by_one_composer_join_two_records(db):
    with store.writer() as conn:
        _writes(conn, "person:mo-composer", "Mo Composer",
                {"gamma/one": _w(1), "gamma/two": _w(2), "delta/one": _w(3), "delta/two": _w(4), "beta/one": _w(5)})
        _writes(conn, "person:ann-tester", "Ann Tester", {"alpha/one": _w(6), "alpha/two": _w(7), "beta/two": _w(8)})
        conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES ('beta/three', 'beta', 'three', 3, 'Third', 200)")
        _writes(conn, "person:lee-lyrics", "Lee Lyrics", {"gamma/one": _w(1), "gamma/two": _w(2), "alpha/one": _w(6), "alpha/two": _w(7)},
                role="lyricist")
    fs = [f for f in tune.factors(lib_of(), db=None) if f.kind.startswith("composer:")]
    assert [(f.pair, f.kind, f.strength) for f in fs] == [(("delta", "gamma"), "composer:mo-composer", 1.0)]
    f = fs[0]
    # One standard on beta (1 of 3) stays under the floor; Ann Tester leads alpha and beta: the same leader again;
    # a lyricist makes no factor.
    assert f.line == "2 of 2 tracks of *Delta* and 2 of 2 of *Gamma Rays Forever* are tunes by Mo Composer"
    assert f.family == "composer" and f.layer == "tune" and f.grain == "record"
    assert f.evidence == [f"mb:work/{_w(3)}", f"mb:work/{_w(4)}", f"mb:work/{_w(1)}", f"mb:work/{_w(2)}"]
    assert f.data["a"] == {"tracks": ["delta/one", "delta/two"], "of": 2, "share": 1.0}


def test_the_composer_floor_is_a_share_and_a_count(db, monkeypatch):
    with store.writer() as conn:
        _writes(conn, "person:mo-composer", "Mo Composer", {"gamma/one": _w(1), "delta/one": _w(3)})
    assert not [f for f in tune.discography(lib_of()) if f.kind.startswith("composer:")]   # 1 of 2 each: one track
    monkeypatch.setattr(S, "COMPOSER_MIN_TRACKS", 1)
    fs = [f for f in tune.discography(lib_of()) if f.kind.startswith("composer:")]
    assert [(f.pair, f.strength) for f in fs] == [(("delta", "gamma"), 0.5)]
    monkeypatch.setattr(S, "COMPOSER_MIN", 0.6)
    assert not [f for f in tune.discography(lib_of()) if f.kind.startswith("composer:")]


def test_a_composer_factor_passes_the_check(db):
    with store.writer() as conn:
        _writes(conn, "person:mo-composer", "Mo Composer", {"gamma/one": _w(1), "gamma/two": _w(2), "delta/one": _w(3), "delta/two": _w(4)})
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('delta', 'person:carl-drums', 'drums', ?)", (f"mb:release/{REL['delta']}",))
    aggregate.run(log=lambda m: None)
    conn = store.reader()
    assert conn.execute("SELECT count(*) FROM factors WHERE kind = 'composer:mo-composer'").fetchone()[0] == 1
    c = conn.execute("SELECT * FROM connections WHERE grain = 'record' AND a = 'delta' AND b = 'gamma'").fetchone()
    assert set(json.loads(c["layers"])) == {"social", "tune"} and "tunes by Mo Composer" in json.loads(c["lines"])["tune"]
    assert v2_check.problems()[0] == []



def test_a_strong_tie_on_the_tunes_is_a_connection_by_itself(db, monkeypatch):
    with store.writer() as conn:
        _writes(conn, "person:mo-composer", "Mo Composer", {"gamma/one": _w(1), "gamma/two": _w(2), "delta/one": _w(3), "delta/two": _w(4)})
    c = {c.pair: c for c in run().connections if c.grain == "record"}[("delta", "gamma")]
    assert set(c.layers) == {"tune"} and c.aligned == 1.0 and c.direction == "aligned"   # one layer, and it shows
    assert c.shows("aligned") and not c.shows("oppositional")
    assert [g["connections"] for g in review.to_mark(store.reader()) if g["item"] == "delta" and g["direction"] == "aligned"][0]
    assert v2_check.problems()[0] == []                                                 # the check knows the rule
    # Under the aligned floor (0.9) the tie still carries it; its sum stays the sum of its layers.
    monkeypatch.setitem(S.FLOOR, "record", {"aligned": 1.5, "oppositional": 1.2})
    c = {c.pair: c for c in run().connections if c.grain == "record"}[("delta", "gamma")]
    assert c.aligned == 1.0 and c.shows("aligned")
    monkeypatch.setattr(S, "TUNE_ALONE", 1.01)                                          # a weaker tie needs a second layer
    assert ("delta", "gamma") not in {c.pair for c in run().connections if c.grain == "record"}
    monkeypatch.setattr(S, "TUNE_ALONE", 0.8)
    assert not aggregate.connection("track", "delta/one", "gamma/one", [], None)         # tracks keep their rules
    from trane.v2.connect.core import passes, tune_alone
    assert not tune_alone("track", {"tune": {"aligned": 1.0}}) and not passes("track", "aligned", 1.0, {"tune": {"aligned": 1.0}})


# ---- critical ------------------------------------------------------------------------------------------------


def with_texts(library, texts_: dict):
    """Stored texts with a row in `sources`, and the Ask index over them."""
    sources.SOURCES.mkdir(parents=True, exist_ok=True)
    with store.writer() as conn:
        for sid, (author, text) in texts_.items():
            (sources.SOURCES / f"{sid}.txt").write_text(text)
            conn.execute("INSERT INTO sources (id, kind, title, author, stance) VALUES (?, 'book', ?, ?, 'formal')", (sid, f"Book {sid}", author))
    ask_index.build(log=lambda m: None)


FILL = "The band played on through the night and nobody in the room said a word about it. " * 6


def test_two_records_named_in_one_passage(db, library):
    with_texts(library, {
        "crit-a": ("Carl Critic", FILL + "Ann Tester made Alpha Suite in the spring, and then Beta Blues went further into the same idea. " + FILL),
        "crit-b": ("Carl Critic", FILL + "After Alpha Suite, Tester made Beta Blues, which is a rougher record. " + FILL),
        "crit-c": ("Dora Other", FILL + "Tester's Alpha Suite is not at all like Beta Blues: the one is loose where the other is strict. " + FILL),
        "list-d": ("Eve Lister", "Discography. Ann Tester: Alpha Suite, 1960, Testlabel TL 100; Beta Blues, 1960, Testlabel TL 101; Live, 1961."),
    })
    lib = lib_of()
    links = critical.pool(lib)
    items = links[("record", "alpha", "beta")]
    assert sorted(i["family"] for i in items) == ["author:carl critic", "author:dora other"]   # one per author; the list is no passage
    fs = [f for f in critical.factors(lib, None, links) if f.pair == ("alpha", "beta")]
    assert [(f.kind, f.direction) for f in fs] == [("passage", "aligned")]
    assert fs[0].strength == pytest.approx(1 - (1 - S.UNREAD["passage"]) ** 2) and fs[0].data["sources"] == 2
    assert all(e.startswith("source:crit-") for e in fs[0].evidence)
    assert "Alpha Suite" in fs[0].data["passages"][0]["text"] and fs[0].data["passages"][0]["stance"] == "formal"
    # With a reading, the contrast becomes an oppositional factor that says a model read it.
    dora = next(i for i in items if i["family"] == "author:dora other")
    classes = {critical.key("alpha", "beta", dora["text"]): {"relation": "contrasts", "words": "is not at all like", "model": "m"}}
    fs = {f.kind: f for f in critical.factors(lib, classes, critical.pool(lib)) if f.pair == ("alpha", "beta")}
    assert fs["contrast"].direction == "oppositional" and fs["contrast"].data["classed"]
    assert "is not at all like" in fs["contrast"].line
    assert "passage" not in fs                                        # nobody has read the other one: it makes no factor
    assert fs["contrast"].strength == pytest.approx(S.STATED)
    carl = next(i for i in items if i["family"] == "author:carl critic")

    def passage(relation, said=""):
        read = classes | {critical.key("alpha", "beta", carl["text"]): {"relation": relation, "words": "into the same idea", "said": said, "model": "m"}}
        return next((f for f in critical.factors(lib, read, critical.pool(lib)) if f.pair == ("alpha", "beta") and f.kind == "passage"), None)

    assert passage("misread") is None                                 # a title that stands for something else is no link
    assert passage("names").strength == pytest.approx(S.NAMED["passage"]) and "names both in one passage" in passage("names").line
    for relation in critical.STATED[:1] + critical.STATED[2:]:        # likens, groups
        f = passage(relation, "Beta Blues takes the idea of Alpha Suite further.")
        assert f.strength == pytest.approx(S.STATED) and f.direction == "aligned"
        assert f.line == "Carl Critic: Beta Blues takes the idea of Alpha Suite further"
        said = f.data["said"][0]
        assert (said["relation"], said["words"], said["author"], said["stance"]) == (relation, "into the same idea", "Carl Critic", "formal")
        assert said["ref"].startswith("source:crit-") and said["line"].startswith("Beta Blues")


def test_the_cut_of_a_long_passage_keeps_both_names():
    text = "Before it. " + "One long sentence opens with Alpha Suite " + "and " * 60 + "ends with Beta Blues " + "and more " * 40 + "at last. After it."
    start, end = text.index("Alpha Suite"), text.index("Beta Blues") + len("Beta Blues")
    for most in (20, 90):                                             # the names stand 60 words apart
        cut = texts.sentences(text, start, end, most)
        assert "Alpha Suite" in cut and "Beta Blues" in cut and "Before it" not in cut
        assert len(cut.replace("…", "").split()) == max(most, len(text[start:end].split()))


def test_a_title_needs_a_person_of_its_record(db, library):
    with_texts(library, {"crit-e": ("Carl Critic", FILL + "The singer loved the Delta and its blues, and Alpha Suite by Tester was on the radio. " + FILL)})
    lib = lib_of()
    names = texts.Names(lib)
    text = "The singer loved the Delta and its blues, and Alpha Suite by Tester was on the radio."
    assert names.names_record("alpha", text)
    assert names.names_record("delta", text) == []                    # "Delta" with no Solo near it is a river
    assert names.names_record("delta", "Dee Solo cut Delta in a day.")
    assert names.names_record("gamma", "I heard Gamma Rays Forever once.")   # three words, no tune: the title is enough
    assert ("record", "alpha", "delta") not in critical.pool(lib, names)
    assert texts.variants("Reflections: Steve Lacy Plays Thelonious Monk")[-1] == "Reflections"
    assert texts.prose_share("Alpha Suite, 1960, TL 100; Beta Blues, 1960, TL 101") < S.PROSE_MIN < texts.prose_share(text)


def test_a_quote_about_one_record_that_names_the_other(db):
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, kind, title, author, stance) VALUES ('rev', 'review', 'A Review', 'Carl Critic', 'press')")
        conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES ('beta:q1', 'rev', 'It is the plain sister of Alpha Suite.', 'beta', 1)")
        conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES ('gamma:q1', 'rev', 'Nothing here recalls Alpha Suite.', 'gamma', 1)")
    lib = lib_of()
    fs = {f.pair: f for f in critical.factors(lib, None, critical.pool(lib)) if f.kind == "quote"}
    assert set(fs) == {("alpha", "beta")}        # same artist: the title is hers. A quote about Bob Other's record names no Tester
    assert fs[("alpha", "beta")].evidence == ["quote:beta:q1"] and fs[("alpha", "beta")].strength == pytest.approx(S.UNREAD["quote"])
    assert "Carl Critic, on *Beta Blues*, names *Alpha Suite*" == fs[("alpha", "beta")].line


def test_shared_terms_count_by_how_rare_they_are(db, monkeypatch):
    with store.writer() as conn:
        conn.execute("INSERT INTO sources (id, kind, title, author) VALUES ('rev', 'review', 'A Review', 'Carl Critic')")
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('term:vamp', 'term', 'Vamp'), ('term:head', 'term', 'Head')")
        for rid, _, _, _, _ in RECORDS:
            conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES (?, 'rev', 'Words about it.', ?, 1)", (f"{rid}:t", rid))
            store.add_tagging(conn, "term:head", rid, "quote", f"quote:{rid}:t")       # on every record
        for rid in ("alpha", "gamma"):
            store.add_tagging(conn, "term:vamp", rid, "quote", f"quote:{rid}:t")
    monkeypatch.setattr(S, "TERM_MAX_SHARE", 0.5)
    fs = [f for f in critical.factors(lib_of(), None, {}) if f.kind == "terms"]
    assert [f.pair for f in fs] == [("alpha", "gamma")]     # "head" is on every record: no factor
    assert fs[0].strength == pytest.approx(S.TERM_UNIT) and "vamp" in fs[0].line and fs[0].evidence[0].startswith("tagging:")


# ---- the class of a model ------------------------------------------------------------------------------------


def test_a_class_needs_its_words_in_the_text():
    text = "The second record is not at all like the first."
    assert classify.verified({"relation": "contrasts", "words": "not at all like"}, text) == {"relation": "contrasts", "words": "not at all like", "said": "", "facts": []}
    assert classify.verified({"relation": "contrasts", "words": "a famous rivalry"}, text)["relation"] == "names"   # from memory
    assert classify.verified({"relation": "likens", "words": ""}, text)["relation"] == "names"
    assert classify.verified({"relation": "rivals", "words": "not at all like"}, text)["relation"] == "names"
    assert classify.verified({"relation": "names", "words": "xyz"}, text)["words"] == ""
    assert classify.verified({"relation": "misread", "words": ""}, text)["relation"] == "names"   # a misread deletes a link: it must show why


def test_a_line_may_not_bring_a_name_or_a_number_from_memory():
    text = "Beta Blues is not at all like Alpha Suite, said the critic."
    read = lambda said: classify.verified({"relation": "contrasts", "words": "not at all like", "said": said}, text,  # noqa: E731
                                          names="Ann Tester, 1960", titles={"A": "Alpha Suite", "B": "Beta Blues"})
    assert read("Beta Blues differs from Tester's Alpha Suite of 1960.")["said"]
    assert read("A critic sets B against A here.")["said"] == "A critic sets Beta Blues against Alpha Suite here."
    assert read("Beta Blues sets A Love Supreme aside")["said"] == ""      # and a title with an "A" in it stays a title: here a strange one
    assert classify._titled("It echoes A Love Supreme, as B does", {"A": "Alpha", "B": "Beta"}) == "It echoes A Love Supreme, as Beta does"
    for memory in ("Beta Blues differs, as Miles Davis noted.", "Beta Blues differs from the 1959 style."):
        got = read(memory)
        assert got["said"] == "" and got["relation"] == "contrasts" and "does not" in got["refused"]


# ---- a credit from a text ------------------------------------------------------------------------------------


def _player(value, words, instrument="drums", record="delta", kind="player"):
    return {"kind": kind, "record": record, "track": None, "value": value, "instrument": instrument, "words": words}


def _reading(conn, n, source, facts, text="t"):
    conn.execute("INSERT INTO classes (key, grain, a, b, ref, text, relation, facts, model) VALUES (?, 'record', 'alpha', 'delta', ?, ?, 'names', ?, 'm')",
                 (f"k{n}", f"source:{source}", text, json.dumps(facts)))


def test_a_player_of_a_text_becomes_a_credit(db, library):
    said = "Carl Drums sits at the drums on Delta, and Bob Other brings his trumpet."
    with_texts(library, {"crit-a": ("Carl Critic", FILL + said + FILL), "crit-b": ("Carl Critic", FILL + said + FILL), "crit-c": ("Dora Other", FILL + said + FILL)})
    facts = [_player("Carl Drums", "Carl Drums sits at the drums on Delta")]
    with store.writer() as conn:
        _reading(conn, 1, "crit-a", facts + [
            _player("Drums", "Carl Drums sits at the drums"),                         # a surname alone
            _player("Nina Nobody", "Carl Drums sits at the drums"),                   # no person tag
            _player("Bob Other", "Bob Other brings his trumpet", instrument=""),      # no instrument
            _player("Ann Tester", "Ann Tester plays drums"),                          # words that the stored text does not hold
        ])
        assert text_credits.write(conn, log=lambda m: None) == {"credits": 1, "refused": 4}
        assert text_credits.write(conn, log=lambda m: None)["credits"] == 1           # made again, not twice
    conn = store.reader()
    row = conn.execute("SELECT * FROM credits WHERE fact LIKE 'quote:%'").fetchall()
    assert [(r["record"], r["tag"], r["role"], r["fact"]) for r in row] == [("delta", "person:carl-drums", "drums", "quote:credit:delta:carl-drums:crit-a")]
    f = {f.kind: f for f in social.factors(lib_of()) if f.pair == ("alpha", "delta")}["person:carl-drums"]   # the social layer reads it as any credit
    assert "quote:credit:delta:carl-drums:crit-a" in f.evidence
    assert not any(i["ref"].startswith("quote:credit:") for v in critical.pool(lib_of()).values() for i in v)
    assert v2_check.problems()[0] == []
    with store.writer() as w:
        w.execute("UPDATE quotes SET quote = 'He sits at the kit' WHERE id LIKE 'credit:%'")
    assert any("does not name Carl Drums" in e for e in v2_check.problems()[0])


def test_a_full_line_up_needs_two_independent_texts(db, library):
    said = "Bob Other plays trumpet on Alpha Suite, they say."
    with_texts(library, {"crit-a": ("Carl Critic", FILL + said + FILL), "crit-b": ("Carl Critic", FILL + said + FILL), "crit-c": ("Dora Other", FILL + said + FILL)})
    facts = [_player("Bob Other", "Bob Other plays trumpet on Alpha Suite", "trumpet", "alpha"), _player("Carl Drums", "x", "drums", "alpha")]
    with store.writer() as conn:
        _reading(conn, 1, "crit-a", facts)                          # Carl Drums plays there already: no second credit, no refusal
        assert text_credits.write(conn, log=lambda m: None) == {"credits": 0, "refused": 1}
        _reading(conn, 2, "crit-b", facts)                          # the same critic again
        assert text_credits.write(conn, log=lambda m: None)["credits"] == 0
        _reading(conn, 3, "crit-c", facts)
        assert text_credits.write(conn, log=lambda m: None) == {"credits": 1, "refused": 0}
        assert conn.execute("SELECT count(*) FROM credits WHERE fact LIKE 'quote:credit:alpha:bob-other:%'").fetchone()[0] == 2


def test_an_instrument_must_stand_in_the_words():
    assert text_credits.instrument("tenor sax", "Pharoah Sanders on Tenor Sax") == "tenor saxophone"
    assert text_credits.instrument("drums", "the drummer Rashied Ali") == "drums"
    assert text_credits.instrument("bassist", "Juini Booth on Bass") == "bass"
    assert text_credits.instrument("piano", "Larry Young was there") == ""


def test_classify_stores_classes_once_and_stops_at_the_budget(db, library):
    with_texts(library, {
        "crit-a": ("Carl Critic", FILL + "Ann Tester made Alpha Suite in the spring, and then Beta Blues went further into the same idea. " + FILL),
        "crit-c": ("Dora Other", FILL + "Tester's Alpha Suite is not at all like Beta Blues: the one is loose where the other is strict. " + FILL),
    })
    calls = []

    def chat(model_id, messages, effort="low", timeout=600, json_reply=False):
        calls.append(messages[1]["content"])
        apart = "not at all like" in messages[1]["content"]
        reply = {"relation": "contrasts", "words": "is not at all like Beta Blues"} if apart else {"relation": "likens", "words": "went further into the same idea"}
        return {"message": {"content": json.dumps(reply)}, "finish": "stop", "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "cost": 0.4}

    first = classify.run(0.5, chat=chat, log=lambda m: None)                      # one call costs 0.4: a second would cross the budget
    assert first["stopped"] and first["done"] == 1 and len(calls) == 1
    counts = classify.run(5, chat=chat, log=lambda m: None)
    assert counts["todo"] == 1 and counts["done"] == 1
    assert "A: the record “Alpha Suite” by Ann Tester" in calls[0] and "Passage:" in calls[0]
    conn = store.reader()
    assert sorted(r[0] for r in conn.execute("SELECT relation FROM classes")) == ["contrasts", "likens"]
    conn.close()
    assert classify.run(5, chat=chat, log=lambda m: None)["todo"] == 0           # a text with a class is not sent again
    assert len(calls) == 2
    with store.writer() as w:                                                    # a reading that a session corrected by hand
        w.execute("UPDATE classes SET model = ? WHERE relation = 'likens'", (classify.HAND,))
    assert classify.run(5, chat=chat, log=lambda m: None, again="all")["todo"] == 1 and len(calls) == 3   # is not read again
    res = run()
    c = {c.pair: c for c in res.connections}[("alpha", "beta")]
    assert {f.kind for f in c.factors if f.layer == "critical"} == {"passage", "contrast"}
    plain = run(use_classes=False)
    c = {c.pair: c for c in plain.connections}[("alpha", "beta")]
    assert {f.kind for f in c.factors if f.layer == "critical"} == {"passage"}   # with no class, every link is aligned
    errs, _ = v2_check.problems()
    assert errs == []


# ---- the proof -----------------------------------------------------------------------------------------------


def test_marks_page_and_report(db, library, tmp_path):
    (library / "content" / "pairings.yaml").write_text(
        "- {id: stop-one, title: One, a: {album: alpha, track: one, start: 0, end: 9}, b: {album: gamma, track: one, start: 0, end: 9}}\n")
    run()
    k = review.key("oppositional", "record", "alpha", "gamma")
    srv = review.serve(0, host="127.0.0.1")
    import threading
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        page = urllib.request.urlopen(base + "/").read().decode()
        assert f'data-k="{k}"' in page and "Gamma Rays Forever" in page and "<button data-v=wrong" in page

        def post(body):
            req = urllib.request.Request(base + "/mark", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            try:
                return urllib.request.urlopen(req).status
            except urllib.error.HTTPError as e:
                return e.code

        assert post({"key": k, "mark": "good"}) == 200
        assert post({"key": k, "mark": "superb"}) == 400
        assert post({"key": "x", "mark": "good"}) == 400
        assert json.loads(urllib.request.urlopen(base + "/marks").read()) == {k: "good"}
        assert post({"key": k, "mark": None}) == 200 and review.load_marks() == {}
        assert post({"key": k, "mark": "wrong"}) == 200
    finally:
        srv.shutdown()
    out = tmp_path / "review.md"
    out.write_text(f"# Review\n\nWords by hand.\n\n{review.START}\nold numbers\n{review.END}\n\nMore words.\n")
    review.report(out)
    text = out.read_text()
    assert "Words by hand." in text and "More words." in text and "old numbers" not in text
    assert "| stop-one |" in text and "1 of 1 pairs of records stand among the five best" in text
    assert "### Marco's marks" in text and "| records, oppositional | 0 | 0 | 1 |" in text and "Marked wrong:" in text
    assert "The marks of the session" not in text
    review.SESSION.mkdir(parents=True)
    (review.SESSION / "marks-session-2000-01-01.json").write_text(json.dumps({k: {"mark": "good", "flags": ["tempo"], "why": "Free against steady."}}))
    review.report(out)
    text = out.read_text()
    assert "A session marked 1 connections: 1 good, 0 obvious, 0 wrong." in text and "the contrast is slow against fast" in text
    assert "session: <b>good</b>. Free against steady." in review.page()
    assert "social + sound" in text


# ---- nominations (trane-a106) --------------------------------------------------------------------------------


def running(words, n=14):
    """A chapter of running text with the given sentences spread through it."""
    fill = "The band played on through the night and nobody in the room said a word about it that anyone could remember later. "
    return "\n".join(fill * 3 + (words[i // 3] if i % 3 == 1 and i // 3 < len(words) else "") for i in range(n))


def book(**chapters):
    names = [k.replace("_", " ").title() for k in chapters]
    return "Contents\n" + "\n".join(names) + "\n" + "\n".join(f"{n}\n{running(c, 60)}" for n, c in zip(names, chapters.values()))


OTHER = ["Bob Other made Gamma Rays Forever in a week.", "On Gamma Rays Forever the drums of Other lead."]
SOLO = ["Dee Solo cut Delta alone.", "Solo never played Delta again."]


def nominated(db, library, **kw):
    with_texts(library, kw)
    got = nominate.run()
    conn = store.reader()
    return got, [dict(r) for r in conn.execute("SELECT * FROM nominations ORDER BY score DESC")]


def test_one_chapter_nominates_two_records(db, library):
    got, rows = nominated(db, library, **{
        "crit-a": ("Carl Critic", book(early_roads=["Nothing."], the_loners=OTHER + SOLO, a_quiet_time=OTHER, last_things=SOLO, notes=OTHER + SOLO))})
    assert [(r["a"], r["b"], r["source"], r["chapter"], r["chapter_title"]) for r in rows] == [("delta", "gamma", "crit-a", 2, "The Loners")]
    row = rows[0]
    assert row["times_a"] == row["times_b"] == 2 and 0 < row["score"] <= 1 and row["made_by"] == nominate.MADE_BY
    assert all(row["first"] <= int(c.split("#")[1]) <= row["last"] for c in json.loads(row["chunks_a"]) + json.loads(row["chunks_b"]))
    assert "The Loners" in nominate.show()
    assert got["pairs"] == 1 and v2_check.problems()[0] == []
    # The engine does not read it: no factor and no connection comes from a nomination.
    assert not [f for f in run().factors if "nominat" in f.kind]
    with store.writer() as conn:
        conn.execute("UPDATE nominations SET chunks_a = '[\"crit-a#999\"]'")
    assert any("no chunk of the chapter" in e for e in v2_check.problems()[0])


def test_what_does_not_nominate(db, library):
    # one mention; a list; one leader; a reference work
    once = running(OTHER + SOLO[:1])
    lists = "Records. " + "Bob Other: Gamma Rays Forever, 1960, TL 7; Dee Solo: Delta, 1961, TL 8; " * 30
    same = running(["Ann Tester made Alpha Suite.", "Tester likes Alpha Suite.", "Tester made Beta Blues.", "Tester hates Beta Blues."])
    _, rows = nominated(db, library, **{"once": ("A", once), "lists": ("B", lists), "same": ("C", same), "guide": ("D", running(OTHER + SOLO))})
    assert [r["source"] for r in rows] == ["guide"]
    with store.writer() as conn:
        conn.execute("UPDATE sources SET stance = 'reference' WHERE id = 'guide'")
    assert nominate.run()["nominations"] == 0


def test_a_mention_in_the_overlap_of_two_chunks_counts_once(db, library):
    fill = "nobody said a word about it "
    text = fill * 62 + "Bob Other made Gamma Rays Forever then. " + fill * 80 + " ".join(SOLO)      # word 372: in both chunks
    _, rows = nominated(db, library, x=("A", text))
    assert rows == []


def test_the_name_of_the_artist_is_no_title(db, library):
    with store.writer() as conn:
        conn.execute("UPDATE records SET title = 'Dee' WHERE id = 'delta'")
    lib = lib_of()
    m = nominate.Mentions(lib, nominate.texts.Names(lib))
    said = "Dee Solo was late and Dee said so, and they all called her “Dee,” as Solo recalled long after."
    assert m.of("delta", said) == 0
    assert m.of("delta", "Then Solo made the album Dee in one night, and it is still the one that they all want to hear.") == 1
    assert m.of("delta", "Then Solo made Dee (1961) in one night, and it is still the one that they all want to hear.") == 1


def test_a_pair_of_two_eras_and_a_short_chapter_score_higher(db, library):
    lib = lib_of()
    base = {"source": "s", "chapter": 1, "title": "T", "first": 0, "last": 9, "records": {"delta": {1: 2}, "gamma": {2: 2}}}
    lib.sources = {k: {"id": k} for k in "stuvw"}
    rest = [base | {"source": k, "records": {"alpha": {1: 2}}} for k in "tuvw"]
    score = lambda c: nominate.nominations(lib, [c, *rest])[0]["score"]  # noqa: E731
    near = score(base)
    assert score(base | {"last": 99}) < near
    assert score(base | {"records": base["records"] | {"alpha": {3: 2}}}) < near
    lib.records["delta"] = lib.records["delta"] | {"recorded_on": "1939-10-11"}
    assert score(base) > near
