"""The v2 store (trane-a90): schema, the origin rule, the legacy import, the check, the build, the route."""

import json
import sqlite3

import pytest

import trane.content as content
import trane.server as server
from trane.evidence import core as evidence
from trane.v2 import build as v2_build
from trane.v2 import check as v2_check
from trane.v2 import import_legacy
from trane.v2 import musicbrainz as mb
from trane.v2 import store

QUOTE = "The bass asks and the band answers in a plain form"
SOURCE_TEXT = ("Some words before. " * 20) + QUOTE + ". " + ("Some words after. " * 20)

ALPHA_PERSONNEL = """\
personnel:
  - Ann Tester — tenor saxophone
  - Bob "Sticks" Drummer — drums (Side Two only)
recorded: May 1, 1960 · A Studio, New York · Testlabel
"""

LITERATURE = f"""\
- id: ask-answer
  source: critic-1961
  quote: "{QUOTE}"
  why: The critic hears a call and an answer.
  track: side-one
  t: 12.5
  concepts: [chorus]
- id: lost
  source: nobody-1999
  quote: "Words that no stored text holds"
  why: A quote with no text.
"""

SOURCES = """\
- {id: critic-1961, author: Carl Critic, title: A Review, kind: review, in: Down Beat, year: 1961}
- {id: nobody-1999, author: No Body, title: Lost, kind: article, year: 1999}
"""

RG = "11111111-1111-1111-1111-111111111111"
REL = "22222222-2222-2222-2222-222222222222"
REC1 = "33333333-3333-3333-3333-333333333333"
WORK1 = "44444444-4444-4444-4444-444444444444"
ANN = "55555555-5555-5555-5555-555555555555"
LABEL = "66666666-6666-6666-6666-666666666666"
COLE = "77777777-7777-7777-7777-777777777777"
WORK2 = "88888888-8888-8888-8888-888888888888"
FIRST_LABEL = "99999999-9999-9999-9999-999999999999"

FAKE_RELEASE = {
    "id": REL,
    "label-info": [{"label": {"id": LABEL, "name": "Testlabel"}}],
    "artist-credit": [{"name": "Tester", "artist": {"id": ANN, "name": "Ann Tester"}}],
    "relations": [],
    "media": [{"position": 1, "tracks": [{
        "position": 1, "title": "Side One!", "length": 100000,
        "recording": {"id": REC1, "title": "Side One!", "length": 100000, "relations": [
            {"target-type": "work", "type": "performance", "work": {"id": WORK1, "title": "Side One", "relations": [
                {"target-type": "artist", "type": "composer", "artist": {"id": COLE, "name": "Cole Composer"}},
                {"target-type": "artist", "type": "lyricist", "artist": {"id": COLE, "name": "Cole Composer"}},
                {"target-type": "artist", "type": "arranger", "artist": {"id": ANN, "name": "Ann Tester"}},
            ]}},
            {"target-type": "artist", "type": "instrument", "attributes": ["tenor saxophone"],
             "artist": {"id": ANN, "name": "Ann Tester"}},
        ]},
    }]}],
}


@pytest.fixture
def v2(library, monkeypatch):
    root = content.CONTENT
    album = (root / "albums" / "alpha.yaml")
    album.write_text(album.read_text().replace("blurb: The first album.\n", "blurb: The first album.\n" + ALPHA_PERSONNEL))
    (root / "literature").mkdir(exist_ok=True)
    (root / "literature" / "alpha.yaml").write_text(LITERATURE)
    (root / "sources.yaml").write_text(SOURCES)
    (root / "concepts.yaml").write_text(
        "- {id: chorus, name: The chorus, short: One pass through the form., aliases: [chorus],"
        " clip: {album: alpha, track: side-one, start: 1, end: 9, label: The head}}\n"
    )
    texts = library / "data" / "sources"
    texts.mkdir(parents=True, exist_ok=True)
    (texts / "critic-1961.txt").write_text(SOURCE_TEXT)

    monkeypatch.setattr(store, "DB", library / "data" / "v2" / "trane.sqlite")
    monkeypatch.setattr(store, "BACKUPS", library / "data" / "v2" / "backups")
    monkeypatch.setattr(mb, "CACHE", library / "data" / "v2" / "mb-cache")
    monkeypatch.setattr(v2_build, "BUILD", library / "data" / "build-v2")

    def no_network(url):
        raise AssertionError(f"network call in a test: {url}")

    monkeypatch.setattr(mb, "_fetch", no_network)
    monkeypatch.setattr(mb, "search_release_group",
                        lambda title, artist, year=None: {"id": RG} if title == "Alpha" else None)
    monkeypatch.setattr(mb, "match_release", lambda rg, local: (FAKE_RELEASE, "test") if rg == RG else (None, "no"))
    # The first release of the group is an LP on another label than the reissue on the shelf (trane-a93).
    monkeypatch.setattr(mb, "first_label", lambda rg: ({"id": FIRST_LABEL, "name": "Firstlabel"}, {"id": "first", "date": "1960"})
                        if rg == RG else None)
    return library


def run_import():
    with store.writer() as conn:
        return import_legacy.Import(conn, log=lambda m: None).run()


# ---- the schema ----------------------------------------------------------------------------------------------


def test_migrate_sets_version_and_runs_again(v2):
    with store.writer() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == len(store.MIGRATIONS)
    with store.writer() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == len(store.MIGRATIONS)


def _nomination(conn, **kw):
    row = {"a": "r", "b": "s", "source": "x", "chapter": 1, "chapter_title": "One", "first": 0, "last": 4, "chunks_a": '["x#1"]', "chunks_b": '["x#2"]',
           "times_a": 2, "times_b": 2, "years": 12, "score": 0.5, "made_by": "test"} | kw
    conn.execute(f"INSERT INTO nominations ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", list(row.values()))


def test_the_nominations_of_migration_10(v2):
    """A store of version 9 gets the table; a bad row is refused; a gone source takes its nominations along (trane-a106)."""
    with store.writer() as conn:
        conn.execute("DROP TABLE nominations")
        conn.execute("DROP TABLE claim_disputes")   # migration 11
        conn.execute("DROP TABLE claims")
        conn.execute("DROP TABLE curated")          # migration 12; it makes `texts` again from what is there
        conn.execute("DROP TABLE curations")
        conn.execute("DROP TABLE era_records")      # migration 13
        conn.execute("DROP TABLE eras")
        conn.execute("PRAGMA user_version = 9")
        conn.execute("INSERT INTO records (id, title, artist, came_from) VALUES ('r', 'R', 'A', 'legacy'), ('s', 'S', 'B', 'legacy')")
        conn.execute("INSERT INTO sources (id, author, title, kind) VALUES ('x', 'X', 'Book', 'book')")
    with store.writer() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == len(store.MIGRATIONS) >= 10
        _nomination(conn)
    for bad in ({"a": "s", "b": "r"}, {"chunks_a": "[]"}, {"score": 0}, {"first": 5}, {"source": "gone", "first": 1}, {}):
        with pytest.raises(sqlite3.IntegrityError), store.writer() as conn:
            _nomination(conn, **bad)
    with store.writer() as conn:
        conn.execute("DELETE FROM sources WHERE id = 'x'")
        assert conn.execute("SELECT count(*) FROM nominations").fetchone()[0] == 0


def _record(conn):
    conn.execute("INSERT INTO records (id, title, artist, came_from) VALUES ('r', 'R', 'A', 'legacy')")
    conn.execute("INSERT INTO tags (id, type, name) VALUES ('term:x', 'term', 'X')")


@pytest.mark.parametrize("origin,ref", [("quote", ""), ("memory", "quote:a"), (None, "quote:a"), ("quote", None)])
def test_a_tagging_without_an_origin_is_refused(v2, origin, ref):
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            _record(conn)
            conn.execute("INSERT INTO taggings (tag, record, origin, origin_ref) VALUES ('term:x', 'r', ?, ?)", (origin, ref))


def test_a_factor_without_evidence_is_refused(v2):
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            _record(conn)
            conn.execute("INSERT INTO records (id, title, artist, came_from) VALUES ('s', 'S', 'A', 'legacy')")
            conn.execute("INSERT INTO factors (layer, grain, a, b, direction, strength, evidence, made_by) "
                         "VALUES ('social', 'record', 'r', 's', 'aligned', 0.5, '[]', 'test')")


def test_a_tag_id_carries_its_type(v2):
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            conn.execute("INSERT INTO tags (id, type, name) VALUES ('person:x', 'term', 'X')")


def test_add_tagging_once(v2):
    with store.writer() as conn:
        _record(conn)
        a = store.add_tagging(conn, "term:x", "r", "discography", "legacy:records/r/year")
        b = store.add_tagging(conn, "term:x", "r", "discography", "legacy:records/r/year")
        assert a == b
        assert conn.execute("SELECT count(*) FROM taggings").fetchone()[0] == 1


def test_a_failed_write_rolls_back(v2):
    with pytest.raises(RuntimeError):
        with store.writer() as conn:
            _record(conn)
            raise RuntimeError("stop")
    conn = store.reader()
    assert conn.execute("SELECT count(*) FROM records").fetchone()[0] == 0


def test_backup_keeps_the_newest(v2):
    with store.writer() as conn:
        _record(conn)
    for _ in range(4):
        store.backup(keep=3)
    snaps = sorted(store.BACKUPS.glob("trane-*.sqlite"))
    assert len(snaps) == 3
    assert store.latest_backup() == snaps[-1]
    assert sqlite3.connect(snaps[-1]).execute("SELECT id FROM records").fetchall() == [("r",)]


# ---- the import ----------------------------------------------------------------------------------------------


def test_import_reads_records_tracks_and_ids(v2):
    report = run_import()
    conn = store.reader()
    recs = {r["id"]: r for r in conn.execute("SELECT * FROM records")}
    assert set(recs) == {"alpha", "beta", "gamma", "delta"}
    assert recs["alpha"]["mb_release"] == REL and recs["alpha"]["label"] == "Firstlabel"   # the first release, not the reissue
    assert recs["alpha"]["recorded_on"] == "1960-05-01"
    tracks = conn.execute("SELECT * FROM tracks WHERE record = 'alpha'").fetchall()
    assert [(t["id"], t["mb_recording"]) for t in tracks] == [("alpha/side-one", REC1)]
    assert [tuple(r) for r in conn.execute("SELECT mb_work FROM track_works")] == [(WORK1,)]
    assert any("beta: no audio" in u for u in report["unresolved"])


def test_import_tags_have_origins(v2):
    run_import()
    conn = store.reader()
    rows = {(r["tag"], r["origin"], r["origin_ref"]) for r in conn.execute("SELECT * FROM taggings WHERE record = 'alpha'")}
    assert ("person:ann-tester", "discography", f"mb:release/{REL}") in rows
    assert ("person:ann-tester", "discography", "legacy:albums/alpha/personnel/0") in rows
    assert ("person:bob-sticks-drummer", "discography", "legacy:albums/alpha/personnel/1") in rows
    assert ("label:firstlabel", "discography", f"mb:release-group/{RG}") in rows
    assert not any(t == "label:testlabel" for t, _, _ in rows)
    assert ("tune:side-one", "discography", f"mb:recording/{REC1}") in rows
    assert ("term:chorus", "quote", "quote:alpha:ask-answer") in rows
    assert not any(t.startswith("era:") for t, _, _ in rows)   # no era by the recording year (trane-a93)
    moment = conn.execute("SELECT track, t_start FROM taggings WHERE tag = 'term:chorus'").fetchone()
    assert tuple(moment) == ("alpha/side-one", 12.5)
    ann = conn.execute("SELECT mbid FROM tags WHERE id = 'person:ann-tester'").fetchone()
    assert ann["mbid"] == ANN


def test_import_quotes_are_tested_against_the_stored_text(v2):
    report = run_import()
    conn = store.reader()
    found = dict(conn.execute("SELECT id, found FROM quotes").fetchall())
    assert found == {"alpha:ask-answer": 1, "alpha:lost": 0}
    assert report["missing_quotes"] == ["alpha:lost"]
    src = conn.execute("SELECT stance, text_file FROM sources WHERE id = 'critic-1961'").fetchone()
    assert src["stance"] == content.load_sources()["critic-1961"]["stance"]
    assert src["text_file"] == "data/sources/critic-1961.txt"


def test_import_keeps_legacy_notes_out(v2):
    run_import()
    conn = store.reader()
    refs = [r[0] for r in conn.execute("SELECT origin_ref FROM taggings")]
    assert not any("note" in r for r in refs)


def test_import_runs_again_without_harm(v2):
    run_import()
    conn = store.reader()
    first = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
             for t in ("records", "tracks", "quotes", "tags", "taggings", "credits", "track_works", "work_credits")}
    conn.close()
    run_import()
    conn = store.reader()
    again = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in first}
    assert again == first


def test_import_never_writes_content(v2):
    before = {p: p.read_bytes() for p in content.CONTENT.rglob("*") if p.is_file()}
    run_import()
    assert {p: p.read_bytes() for p in content.CONTENT.rglob("*") if p.is_file()} == before


def test_same_person():
    assert import_legacy.same_person("Julian Cannonball Adderley", "Cannonball Adderley")
    assert not import_legacy.same_person("Bill Evans", "Gil Evans")
    assert import_legacy.parse_personnel('Julian "Cannonball" Adderley — alto saxophone') == ("Julian Cannonball Adderley", "alto saxophone")


def test_import_reads_who_wrote_each_work(v2):
    run_import()
    conn = store.reader()
    rows = {tuple(r) for r in conn.execute("SELECT mb_work, tag, role, fact FROM work_credits")}
    assert rows == {(WORK1, "person:cole-composer", "composer", f"mb:work/{WORK1}"),
                    (WORK1, "person:cole-composer", "lyricist", f"mb:work/{WORK1}")}   # an arranger is no writer
    assert conn.execute("SELECT mbid FROM tags WHERE id = 'person:cole-composer'").fetchone()["mbid"] == COLE


MANUAL = f"""\
- track: alpha/custom
  works:
    - work: {WORK2}
      title: Second Tune
      writers:
        - {{name: Cole Composer, mbid: {COLE}, role: composer}}
    - work: {WORK1}
      title: Side One
      writers:
        - {{name: Cole Composer, mbid: {COLE}, role: composer}}
  by: a test
  date: 2026-12-17
  why: The release names both tunes.
- track: alpha/side-one
  works:
    - {{work: {WORK2}, title: Second Tune}}
  by: a test
  date: 2026-12-17
  why: MusicBrainz links this track already.
"""


def with_manual(v2, text=MANUAL):
    (v2 / "music" / "Tester__1960__Alpha" / "02 side two.mp3").write_bytes(b"ID3fake")
    (content.CONTENT / "works-manual.yaml").write_text(text)


def test_a_hand_made_link_gives_a_track_its_works(v2):
    with_manual(v2)
    report = run_import()
    conn = store.reader()
    works = {tuple(r) for r in conn.execute("SELECT track, mb_work FROM track_works")}
    assert works == {("alpha/side-one", WORK1), ("alpha/custom", WORK2), ("alpha/custom", WORK1)}
    ref = "manual:works/alpha/custom"
    tunes = {(r["tag"], r["origin_ref"]) for r in conn.execute("SELECT * FROM taggings WHERE track = 'alpha/custom'")}
    assert tunes == {("tune:second-tune", ref), ("tune:side-one", ref)}
    credits = {(r["mb_work"], r["role"]): r["fact"] for r in conn.execute("SELECT * FROM work_credits")}
    assert credits[(WORK2, "composer")] == ref
    assert credits[(WORK1, "composer")] == f"mb:work/{WORK1}"   # the fact of MusicBrainz stays
    assert any("alpha/side-one has a MusicBrainz work" in u for u in report["unresolved"])
    assert v2_check.problems()[0] == []


def test_the_check_reads_the_hand_made_links(v2):
    with_manual(v2)
    run_import()
    with store.writer() as conn:
        conn.execute("UPDATE work_credits SET fact = ? WHERE mb_work = ?", (f"mb:work/{WORK2}", WORK1))
    (content.CONTENT / "works-manual.yaml").write_text(MANUAL.replace(f"work: {WORK2}\n      title: Second Tune", "work: not-an-id\n      title: X"))
    errs = "\n".join(v2_check.problems()[0])
    assert "works-manual.yaml entry 1 (alpha/custom): a work with no MusicBrainz work id" in errs
    assert f"mb:work/{WORK2} states another work" in errs
    assert "manual:works/alpha/custom: no entry in works-manual.yaml" in errs


# ---- the check -----------------------------------------------------------------------------------------------


def test_check_is_green_after_the_import(v2):
    run_import()
    errs, warns = v2_check.problems()
    assert errs == []
    assert any("alpha:lost" in w for w in warns)


def test_check_finds_a_broken_reference(v2):
    run_import()
    with store.writer() as conn:
        conn.execute("UPDATE taggings SET origin_ref = 'quote:alpha:lost' WHERE tag = 'term:chorus'")
        conn.execute("INSERT INTO taggings (tag, record, origin, origin_ref) VALUES ('era:late', 'alpha', 'quote', 'mb:release/x')")
        conn.execute("INSERT INTO factors (layer, grain, a, b, direction, strength, evidence, made_by) "
                     "VALUES ('social', 'record', 'alpha', 'beta', 'aligned', 0.5, '[\"tagging:9999\"]', 'test')")
    errs, _ = v2_check.problems()
    text = "\n".join(errs)
    assert "not found in its stored text" in text
    assert "origin quote does not match mb:release/x" in text
    assert "evidence tagging:9999: no such tagging" in text


# ---- the build and the route ---------------------------------------------------------------------------------


def test_the_players_of_a_lane():
    """The About page names who sounds in each lane of its strip (trane-a114)."""
    tags = {f"person:{n}": {"name": n.title()} for n in ("ann", "bo", "cy", "di", "ed")}
    row = lambda who, role, track=None: {"record": "r", "tag": f"person:{who}", "role": role, "track": track}
    credits = [row("ann", "leader"), row("ann", "tenor saxophone"), row("bo", "piano"), row("bo", "piano", "r/two"),
               row("cy", "piano (Side One)", "r/one"), row("di", "guitar"), row("ed", "producer"), row("ed", "drums (drum set)")]
    # Bo has a credit on one track, so he plays on that track only. A guitar sounds in the horn lane. A producer plays nothing.
    assert v2_build._lane_players({"id": "r/one", "record": "r"}, credits, tags) == \
        {"horn": ["Ann", "Di"], "piano": ["Cy"], "bass": [], "drums": ["Ed"]}
    assert v2_build._lane_players({"id": "r/two", "record": "r"}, credits, tags)["piano"] == ["Bo"]


def test_build_writes_the_contract(v2):
    run_import()
    files = v2_build.build()
    out = v2_build.BUILD
    for f in ("records.json", "tags.json", "record/alpha.json", "connections/alpha.json", "tag/person/ann-tester.json",
              "tag/term/chorus.json", "manifest.json"):
        assert (out / f).is_file(), f
        assert f == "manifest.json" or f in files
    rec = json.loads((out / "record/alpha.json").read_text())
    assert rec["record"]["mb_release"] == REL
    assert rec["tracks"][0]["works"] == [{"mbid": WORK1, "title": "Side One", "tag": "tune:side-one"}]
    ann = next(p for p in rec["personnel"] if p["tag"] == "person:ann-tester")
    assert "tenor saxophone" in ann["roles"] and ann["tracks"] == ["alpha/side-one"]
    assert [q["id"] for q in rec["quotes"]] == ["alpha:ask-answer"]  # a quote not found stays out
    cole = json.loads((out / "tag/person/cole-composer.json").read_text())
    assert cole["works"] == [{"mbid": WORK1, "title": "Side One", "tag": "tune:side-one", "role": "composer", "fact": f"mb:work/{WORK1}"},
                             {"mbid": WORK1, "title": "Side One", "tag": "tune:side-one", "role": "lyricist", "fact": f"mb:work/{WORK1}"}]
    chorus = json.loads((out / "tag/term/chorus.json").read_text())
    assert chorus["tag"]["clip"]["track"] == "alpha/side-one"
    assert chorus["records"][0]["targets"][0]["start"] == 12.5
    assert chorus["quotes"][0]["cite"].startswith("Carl Critic")
    listing = json.loads((out / "records.json").read_text())["records"]
    assert [r["id"] for r in listing][:1] == ["gamma"]  # by recording date, then year
    # The About page (trane-a114): the numbers; with no curated text and no stems, no example of those.
    about = json.loads((out / "about.json").read_text())
    assert about["numbers"]["records"] == len(listing) and about["numbers"]["tracks"] == sum(r["tracks"] for r in listing)
    assert about["examples"]["story"] is None and about["examples"]["strip"] is None and about["ingested"] == {"count": 0, "last": []}
    assert about["examples"]["quote"] in (None, {"record": "alpha", "id": "alpha:ask-answer"})
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["version"] == v2_build.version() and len(manifest["version"]) == 12
    # The server's own list: the audio file of every track of the store (trane-a97).
    assert v2_build.audio_files()["alpha/side-one"] == "Tester__1960__Alpha/01 side one.mp3"
    assert set(v2_build.record_ids()) >= {"alpha", "gamma"}
    # The search file and the map (trane-a98).
    found = {r["id"]: r for r in json.loads((out / "search.json").read_text())["records"]}
    assert {"name": "Ann Tester", "role": "leader, tenor saxophone"} in found["alpha"]["people"]
    assert v2_build._plain_roles(["tenor saxophone", "tenor saxophone, percussion", "percussion (bells)"]) == "tenor saxophone, percussion"
    assert v2_build._plain_roles(["percussion (bells)"]) == "percussion (bells)"
    assert any(t["type"] == "tune" and t["name"] == "Side One" for t in found["alpha"]["tags"])
    assert all(t["type"] != "person" for r in found.values() for t in r["tags"])
    chart = json.loads((out / "map.json").read_text())
    assert {p["id"] for p in chart["points"]} == set(v2_build.record_ids()) and all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for p in chart["points"])
    # The board (trane-a109): a place per record in each arrangement, in px, and the columns of the years.
    assert chart["card"] == {"w": 160, "h": 224}
    assert all(set(chart["places"][k]) == set(v2_build.record_ids()) for k in ("wide", "tall", "years"))
    assert [c["year"] for c in chart["years"]] == list(range(chart["years"][0]["year"], chart["years"][-1]["year"] + 1))
    assert v2_build.folders()["Tester__1960__Alpha"] == "alpha"
    # A second build starts from the places of the first: nothing moved in the store, so nothing moves on the map.
    v2_build.build()
    assert json.loads((out / "map.json").read_text())["points"] == chart["points"]


def test_the_strips_of_a_record(v2):
    """One light file per record (trane-a110): four lanes of whole numbers per track. A stem that holds only the leak
    of the separation is no lane, and a track with no stems yet has none."""
    run_import()
    with store.writer() as conn:
        conn.execute("INSERT INTO tracks (id, record, slug, disc, position, title, file) VALUES ('alpha/bare', 'alpha', 'bare', 1, 2, 'Bare', '02.mp3')")
    d = evidence.EVIDENCE / "alpha" / "side-one"
    d.mkdir(parents=True)
    lanes = {"horn": [0.0] * 500 + [1.0] * 500, "piano": [1.0] * 1000, "bass": [0.5] * 100, "drums": [0.0] * 1000}
    (d / "lanes.json").write_text(json.dumps({"step": 0.5, "source": "test", "lanes": lanes}))
    v2_build.build(check=False)
    read = lambda: json.loads((v2_build.BUILD / "strips/alpha.json").read_text())  # noqa: E731
    tracks = read()["tracks"]
    assert set(tracks) == {t["slug"] for t in json.loads((v2_build.BUILD / "record/alpha.json").read_text())["tracks"]}
    one = tracks["side-one"]
    assert [len(one[k]) for k in ("horn", "piano", "bass")] == [v2_build.STRIP_POINTS] * 3
    assert one["horn"][0] == 0 and one["horn"][-1] == 100 and set(one["bass"]) == {50}
    assert one["drums"] is None                    # a lane of zeros
    assert set(one["piano"]) == {100}              # with no levels every lane that sounds is drawn
    assert tracks["bare"] is None                  # no stems yet
    (d / "levels.json").write_text(json.dumps({"levels": {"horn": -20.0, "piano": -95.0, "bass": -62.0, "drums": -95.0}}))
    v2_build.build(check=False)
    one = read()["tracks"]["side-one"]
    assert one["piano"] is None and one["bass"] and one["horn"]   # the leak is gone, a faint part stays


def test_the_tempo_of_a_strip(v2):
    """The tempo stands only where a steady beat runs (trane-a125): free music gets a null, never a false tempo."""
    d = evidence.EVIDENCE / "alpha" / "side-one"
    d.mkdir(parents=True)
    beats = lambda *bs: (d / "beats.json").write_text(json.dumps({"beats": list(bs)}))  # noqa: E731
    line = lambda n=100: v2_build.tempo_line("alpha/side-one", 100.0, n)  # noqa: E731
    assert line() is None                                              # no beats file
    beats(*[i * 0.5 for i in range(101)])                              # 50 s of a steady beat, then nothing
    got = line()
    assert set(got[:50]) == {100} and set(got[51:]) == {None}
    t, slow = 0.0, []
    for i in range(140):                                               # from 0.5 s to 0.6 s a beat, little by little
        slow.append(t)
        t += 0.5 + 0.1 * i / 139
    beats(*slow)
    got = [x for x in line() if x is not None]
    assert got[0] > 105 and got[-1] < 95 and got == sorted(got, reverse=True)
    beats(*[sum(0.2 + 0.9 * ((k * 37) % 11) / 10 for k in range(i)) for i in range(120)])   # beats on free music
    assert line() is None
    (d / "lanes.json").write_text(json.dumps({"step": 0.5, "source": "test", "lanes": {"horn": [1.0] * 200}}))
    assert v2_build.strip("alpha/side-one", 100.0)["tempo"] is None


def test_the_featured_track_is_the_one_its_text_is_about(v2):
    run_import()
    with store.writer() as conn:
        one, two = "alpha/side-one", "alpha/side-two"
        conn.execute("INSERT INTO tracks (id, record, slug, disc, position, title, file) VALUES (?, 'alpha', 'side-two', 1, 2, 'Side Two', '02.mp3')", (two,))
        conn.execute("UPDATE records SET featured = ? WHERE id = 'alpha'", (one,))
    read = lambda: json.loads((v2_build.BUILD / "record/alpha.json").read_text())["record"]["featured"]  # noqa: E731
    v2_build.build(check=False)
    assert read() == one
    with store.writer() as conn:
        conn.execute("INSERT INTO texts (kind, record, track, body, sources, written_by, written_at) "
                     "VALUES ('featured', 'alpha', ?, 'A text.', '[]', 'test', '2026-12-23')", (two,))
    v2_build.build(check=False)
    assert read() == two
    assert next(r for r in json.loads((v2_build.BUILD / "records.json").read_text())["records"] if r["id"] == "alpha")["featured"] == two


def test_the_folder_map_knows_nested_audio(v2):
    """trane-a115: Jellyfin names an album by the folder of its files, or by the folder above its discs."""
    run_import()
    shelf = {"karma": ("Leader__1969__Karma", ["Karma/01 one.mp3", "Karma/02 two.mp3"]),
             "discs": ("Leader__1970__Discs", ["CD1/01 one.mp3", "CD2/01 two.mp3"]),
             "one": ("Artist/One", ["01 one.mp3"]), "two": ("Artist/Two", ["01 one.mp3"])}
    with store.writer() as conn:
        for rid, (folder, files) in shelf.items():
            conn.execute("INSERT INTO records (id, title, artist, folder, came_from) VALUES (?, ?, 'Leader', ?, 'legacy')", (rid, rid, folder))
            for n, f in enumerate(files, 1):
                conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration, file) VALUES (?, ?, ?, ?, ?, 60, ?)",
                             (f"{rid}/t{n}", rid, f"t{n}", n, f"T{n}", f))
    v2_build.build()
    held = v2_build.folders()
    assert held["Tester__1960__Alpha"] == "alpha"
    assert held["Leader__1969__Karma"] == held["Leader__1969__Karma/Karma"] == "karma"
    assert held["Leader__1970__Discs"] == held["Leader__1970__Discs/CD1"] == held["Leader__1970__Discs/CD2"] == "discs"
    assert (held["Artist/One"], held["Artist/Two"]) == ("one", "two")
    assert "Artist" not in held and "Artist/Three" not in held and "Karma" not in held


def test_a_red_check_writes_nothing(v2):
    run_import()
    with store.writer() as conn:
        conn.execute("UPDATE taggings SET origin_ref = 'quote:nope' WHERE tag = 'term:chorus'")
    with pytest.raises(v2_build.BuildError):
        v2_build.build()
    assert not v2_build.BUILD.exists()


def test_the_legacy_build_leaves_the_v2_bundle_alone(v2):
    import trane.build as legacy

    run_import()
    v2_build.build()
    legacy.build(check=False)
    assert (v2_build.BUILD / "manifest.json").is_file()


def test_route_serves_the_v2_bundle(v2, client):
    run_import()
    v2_build.build()
    r = client.get("/content/v2/record/alpha.json")
    assert r.status_code == 200 and r.json()["record"]["id"] == "alpha"
    assert r.headers["cache-control"] == "no-cache"
    r = client.get(f"/content/v2/records.json?v={v2_build.version()}")
    assert "immutable" in r.headers["cache-control"]
    assert client.get("/content/v2/nope.json").status_code == 404
    assert client.get("/content/v2/%2e%2e/build/manifest.json").status_code == 404
    assert client.get("/content/library.json").status_code == 200  # the legacy bundle still answers


# ---- MusicBrainz matching ------------------------------------------------------------------------------------


def _track(title, length):
    return {"title": title, "length": length, "recording": {"id": title}}


def test_find_track_exact_then_fuzzy_with_duration():
    tracks = [_track("Ev'ry Time We Say Goodbye", 342.0), _track("Summertime", 690.0)]
    assert mb.find_track("Everytime We Say Good Bye", 343.0, tracks)["title"] == "Ev'ry Time We Say Goodbye"
    assert mb.find_track("Everytime We Say Good Bye", 500.0, tracks) is None  # the duration disagrees
    assert mb.find_track("Summertime", None, tracks)["title"] == "Summertime"
    assert mb.find_track("Saturn", 300.0, tracks) is None


def test_search_prefers_the_plain_album(monkeypatch):
    def hit(i, title, ptype, sec=None, date="1960"):
        return {"id": i, "title": title, "primary-type": ptype, "secondary-types": sec or [], "first-release-date": date,
                "artist-credit": [{"name": "John Coltrane", "artist": {"name": "John Coltrane"}}]}
    answers = {"Giant Steps": [hit("album", "Giant Steps", "Album"), hit("ep", "Giant Steps", "EP")],
               "Something Else!!!!": [hit("long", "Something Else!!!! The Music of Ornette Coleman", "Album"),
                                      hit("comp", "Something Else!!!! and more", "Album", ["Compilation"])]}
    monkeypatch.setattr(mb, "get", lambda path, params: {"release-groups": answers[params["query"].split('"')[1]]})
    assert mb.search_release_group("Giant Steps", "John Coltrane", 1959)["id"] == "album"
    assert mb.search_release_group("Something Else!!!!", "John Coltrane", 1958)["id"] == "long"


def test_a_long_name_makes_a_short_slug():
    long = "Mode D - Trio and Group Dancers / Stop! Look! And Sing Songs of Revolutions! " * 3
    s = import_legacy.slug(long)
    assert len(s) <= import_legacy.SLUG_MAX and s != import_legacy.slug(long + "x")
    assert import_legacy.slug("So What") == "so-what"


def test_a_performer_named_by_mistake_becomes_the_one_who_plays():
    def vibes(aid, name):
        return {"target-type": "artist", "type": "instrument", "attributes": ["vibraphone"], "artist": {"id": aid, "name": name}}

    (wrong, (right, name)), = mb.WRONG_ARTIST.items()
    rec = {"id": "r1", "title": "Misterioso", "relations": [vibes(wrong, "Milton Jackson"), vibes(right, name)]}
    got = mb.performers({"media": [{"position": 1, "tracks": [{"position": 1, "title": "Misterioso", "recording": rec}]}]})
    assert got == {right: {"name": "Milt Jackson", "roles": {"vibraphone"}, "recordings": {"r1"}}}
