"""Tags by rule and their panels (trane-a93): eras and styles from quotes, terms from measurements, the panel rules."""

import json

import pytest

from trane.v2 import build as v2_build
from trane.v2 import pack, store, tags, write
from trane.v2.connect.core import Library

RECORDS = [("alpha", "Alpha Suite", "Ann Tester", 1960), ("beta", "Beta Blues", "Bob Other", 1961)]


@pytest.fixture
def db(library, monkeypatch):
    path = library / "data" / "v2" / "trane.sqlite"
    monkeypatch.setattr(store, "DB", path)
    monkeypatch.setattr(store, "DIR", path.parent)
    monkeypatch.setattr(v2_build, "BUILD", library / "data" / "build-v2")
    with store.writer() as conn:
        for rid, title, artist, year in RECORDS:
            conn.execute("INSERT INTO records (id, title, artist, year, came_from) VALUES (?, ?, ?, ?, 'ingest:1')", (rid, title, artist, year))
            conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, ?, 'one', 1, ?, 200)",
                         (f"{rid}/one", rid, f"{title} Theme"))
        conn.execute("INSERT INTO sources (id, kind, title, author) VALUES ('s1', 'book', 'A Book', 'Carl Critic')")
        conn.execute("INSERT INTO sources (id, kind, title, author) VALUES ('s2', 'book', 'B Book', 'Dana Writer')")
    return path


def lib():
    return Library(store.reader())


# ---- the vocabulary ------------------------------------------------------------------------------------------


def test_an_alias_takes_a_hyphen_for_a_space_and_keeps_its_bounds():
    rx = tags._alias_re("hard bop", False)
    assert rx.search("a hard-bop record") and rx.search("Hard Bop") and not rx.search("hard boppers")
    assert not tags._alias_re("post-bop", False).search("bebop")
    assert tags._alias_re("New Thing", True).search("the New Thing") and not tags._alias_re("New Thing", True).search("a new thing")


def test_every_vocab_id_is_a_tag_id_of_an_era_or_a_style():
    ids = [e["id"] for e in tags.VOCAB]
    assert len(ids) == len(set(ids))
    assert {i.split(":")[0] for i in ids} == {"era", "style"}


def test_the_window_holds_the_sentence_before_and_stays_short():
    text = "One sentence about Alpha Suite. It is hard bop all through. A third one."
    a, b = tags._window(text, text.index("hard bop"), text.index("hard bop") + 8)
    assert text[a:b].strip() == "One sentence about Alpha Suite. It is hard bop all through."
    long = " ".join(["word"] * 200) + " hard bop " + " ".join(["more"] * 200) + "."
    a, b = tags._window(long, long.index("hard bop"), long.index("hard bop") + 8)
    assert "hard bop" in long[a:b] and len(long[a:b].split()) <= tags.WINDOW_WORDS


# ---- the class of a sentence ---------------------------------------------------------------------------------


def item(text, record="alpha", source="s1"):
    return {"tag": "era:hard-bop", "record": record, "source": source, "text": text}


def test_a_class_needs_its_words_in_the_sentence(db):
    text = "Alpha Suite is hard bop from the first bar."
    v = tags.verified({"relation": "applies", "words": "Alpha Suite is hard bop"}, item(text), lib())
    assert v["relation"] == "applies" and v["named_by"] == "critic" and v["track"] is None
    v = tags.verified({"relation": "applies", "words": "the greatest hard bop ever"}, item(text), lib())
    assert v["relation"] == "mentions" and "refused" in v


def test_a_track_scope_needs_a_track_of_the_record_in_the_sentence(db):
    text = "On Alpha Suite, “Alpha Suite Theme” is pure hard bop."
    v = tags.verified({"relation": "applies", "scope": "track", "track": "Alpha Suite Theme", "words": "is pure hard bop"}, item(text), lib())
    assert v["track"] == "alpha/one"
    v = tags.verified({"relation": "applies", "scope": "track", "track": "Some Other Tune", "words": "is pure hard bop"}, item(text), lib())
    assert v["relation"] == "mentions"


def test_the_artist_names_it_only_when_the_artist_stands_there(db):
    v = tags.verified({"relation": "artist rejects", "by": "artist", "words": "never called it hard bop"},
                      item("Tester said he never called it hard bop."), lib())
    assert v["named_by"] == "artist"
    v = tags.verified({"relation": "applies", "by": "artist", "words": "it is hard bop"}, item("A critic: it is hard bop."), lib())
    assert v["named_by"] == "critic"


def _class(conn, key, record, relation, source="s1", text="Alpha Suite is hard bop.", track=None):
    conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES (?, ?, ?, ?, 1)", (f"q{key}", source, text, record))
    conn.execute("INSERT INTO tag_classes (key, tag, record, track, ref, source, text, relation, named_by, words, model) "
                 "VALUES (?, 'era:hard-bop', ?, ?, ?, ?, ?, ?, 'critic', 'hard bop', 'test')",
                 (key, record, track, f"quote:q{key}", source, text, relation))


def test_assign_tags_a_record_once_one_sentence_applies_and_keeps_the_dissent(db):
    with store.writer() as conn:
        tags.upsert_vocab(conn)
        _class(conn, "k1", "alpha", "applies")
        _class(conn, "k2", "alpha", "denies", source="s2", text="Alpha Suite is no hard bop.")
        _class(conn, "k3", "beta", "denies", text="Beta Blues is no hard bop.")   # a refusal alone puts nothing on beta
    counts = tags.assign(log=lambda m: None)
    conn = store.reader()
    rows = [dict(r) for r in conn.execute("SELECT record, origin_ref, dissent FROM taggings WHERE tag = 'era:hard-bop' ORDER BY id")]
    assert rows == [{"record": "alpha", "origin_ref": "quote:qk1", "dissent": None},
                    {"record": "alpha", "origin_ref": "quote:qk2", "dissent": "denies"}]
    assert counts["refused only"] == 1
    assert conn.execute("SELECT name FROM tags WHERE id = 'era:hard-bop'").fetchone()[0] == "Hard bop"
    tags.assign(log=lambda m: None)   # runs again without a second copy
    assert store.reader().execute("SELECT count(*) FROM taggings WHERE tag = 'era:hard-bop'").fetchone()[0] == 2


# ---- terms from a measurement --------------------------------------------------------------------------------


def test_a_track_deep_in_a_tail_gets_the_term(db, monkeypatch):
    monkeypatch.setattr(tags, "TERM_MEASURES", {"term:rubato": ("grid_share", "low", "no steady beat")})
    with store.writer() as conn:
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('term:rubato', 'term', 'Rubato')")
        for i in range(20):
            rid = f"r{i}"
            conn.execute("INSERT INTO records (id, title, artist, came_from) VALUES (?, ?, 'X', 'ingest:1')", (rid, rid))
            conn.execute("INSERT INTO tracks (id, record, slug, position, title, duration) VALUES (?, ?, 'one', 1, 'T', 200)", (f"{rid}/one", rid))
            conn.execute("INSERT INTO features (track, name, value, data, method) VALUES (?, 'grid_share', ?, '{}', 'test')",
                         (f"{rid}/one", 0.01 if i == 0 else 0.5 + i / 100))
    found = tags.measured(lib())
    assert [(m["tag"], m["track"]) for m in found] == [("term:rubato", "r0/one")]
    assert found[0]["ref"].startswith("feature:")


# ---- which tags get a written panel --------------------------------------------------------------------------


def test_the_panel_rules(db, monkeypatch):
    with store.writer() as conn:
        for tid, type_, body in (("person:ann-tester", "person", ""), ("person:pic-taker", "person", ""), ("term:vamp", "term", "A legacy text."),
                                 ("term:alone", "term", "Another legacy text."),
                                 ("term:ostinato", "term", ""), ("tune:x", "tune", "")):
            conn.execute("INSERT INTO tags (id, type, name, body) VALUES (?, ?, ?, ?)", (tid, type_, tid, body))
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('alpha', 'person:ann-tester', 'leader', 'mb:release/x')")
        for rid in ("alpha", "beta"):
            conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, 'person:pic-taker', 'photography', 'mb:release/x')", (rid,))
            store.add_tagging(conn, "term:ostinato", rid, "measurement", "feature:1")
        store.add_tagging(conn, "term:vamp", "alpha", "measurement", "feature:1")
        store.add_tagging(conn, "tune:x", "alpha", "discography", "mb:recording/x")
    conn = store.reader()
    rule = tags.by_rule(conn)
    assert rule["person:ann-tester"] == "a leader"
    assert "person:pic-taker" not in rule        # a photograph does not put a person on a record
    assert rule["tune:x"] == "tune"             # tunes joined after the panel bench
    assert tags.due(conn, "term:vamp", 9)[0] == "write"       # a legacy text is written again (trane-a100)
    assert tags.due(conn, "term:vamp", 4)[0] == "plain"       # a thin pack: the old text stays
    assert tags.due(conn, "term:vamp", 5)[0] == "write"
    monkeypatch.setitem(tags.KEEPS_OLD, "term:vamp", "it said less")
    assert tags.due(conn, "term:vamp", 9) == ("plain", "the legacy text stays: it said less")
    assert rule["term:alone"] == "a legacy text"              # on no record, and still admitted
    assert tags.due(conn, "term:ostinato", None)[0] == "plain"
    assert tags.due(conn, "term:ostinato", 1)[0] == "plain"
    assert tags.due(conn, "term:ostinato", 2)[0] == "write"
    assert tags.due(conn, "tune:x", 9)[0] == "write"
    with store.writer() as w:
        tags.store_panel(w, "term:ostinato", {"ok": True, "text": "A phrase that repeats.", "foot": [{"id": "s1"}]},
                         {"stats": {"independent": 3}}, "test/writer")
    conn = store.reader()
    assert tags.due(conn, "term:ostinato", 5)[0] == "keep"
    assert tags.due(conn, "term:ostinato", 6)[0] == "rewrite"   # the pack has doubled


def test_a_failed_panel_is_not_stored(db):
    with store.writer() as w, pytest.raises(ValueError):
        tags.store_panel(w, "term:x", {"ok": False, "text": "x"}, {"stats": {"independent": 3}}, "test")


# ---- the tag pack and the panel ------------------------------------------------------------------------------


def test_an_ambiguous_alias_finds_no_passage():
    assert pack._alias_ok("the head") and pack._alias_ok("ostinato")
    assert not pack._alias_ok("walks") and not pack._alias_ok("swing")
    assert pack._alias_rx("march").search("a march theme") and not pack._alias_rx("march").search("March 1959")


def test_a_person_passage_needs_the_full_name_or_the_surname_with_a_record(db):
    f = {"id": "person:ann-tester", "type": "person", "name": "Ann Tester", "aliases": [], "records": [{"title": "Alpha Suite"}]}
    _, accept = pack.tag_search(f)
    assert accept("Ann Tester plays tenor.") == 3          # the full name, and the surname in it
    assert accept("Tester on Alpha Suite.") == 1
    assert accept("Tester alone.") == 0


def tag_pack():
    return {"record": "term:ostinato", "tag": "term:ostinato", "version": "pack-1", "reader": "r",
            "facts": {"id": "term:ostinato", "type": "term", "name": "Ostinato", "aliases": ["ostinato"], "span": None,
                      "records": [{"id": "alpha", "title": "Alpha Suite", "artist": "Ann Tester", "year": 1960, "tracks": ["Alpha Suite Theme"], "how": []}],
                      "roles": [], "led": [], "wrote": [], "writers": [], "title": "Ostinato", "artist": "", "recorded": "", "label": "",
                      "year": None, "recorded_on": None, "tracks": [{"slug": "alpha", "title": "Alpha Suite", "minutes": ""}],
                      "players": [], "staff": []},
            "sources": {"s1": {"short": "Critic 1961", "cite": "Carl Critic 1961", "url": "", "author": "Carl Critic", "title": "A Book",
                               "venue": "", "year": 1961, "kind": "book", "stance": "unset", "family": "author:critic"}},
            "claims": [{"id": "c1", "text": "An ostinato is a figure that repeats under the soloist.", "about": "record", "track": None,
                        "moment": None, "topic": "sound", "kind": "fact", "weight": 2, "sources": ["s1"],
                        "support": [{"source": "s1", "quote": "a figure that repeats under the soloist", "pages": "", "speaker": None,
                                     "lift": False, "kind": "fact", "family": "author:critic"}], "said_as": []}],
            "stats": {"independent": 2}}


def fake_chat(replies, seen):
    def chat(model_id, messages, **kw):
        seen.append(messages)
        return {"message": {"content": json.dumps(replies[len(seen) - 1])}, "finish": "stop", "cost": 0.01,
                "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "completion_tokens_details": {"reasoning_tokens": 0}}}
    return chat


def test_the_panel_is_checked_and_written_again_once(tmp_path):
    seen = []
    bad = {"text": "An ostinato is a figure that repeats. Miles Davis loved it.", "used": ["c1"]}
    good = {"text": "An ostinato is a figure that repeats under the soloist. On Alpha Suite it holds the whole piece.", "used": ["c1"]}
    out = write.write_panel(tag_pack(), writer="test/writer", ledger=tmp_path / "l.jsonl", chat=fake_chat([bad, good], seen))
    assert out["ok"] and out["attempts"] == 2 and out["tag"] == "term:ostinato"
    assert any(p["what"] == "Miles" or "Miles" in p["what"] for p in out["first_problems"])
    assert out["foot"][0]["id"] == "s1"
    assert "panel of the term “Ostinato”" in seen[0][1]["content"] and seen[0][0]["content"].startswith("You write for trane")
    assert "source pack of one tag" in seen[0][0]["content"]


def test_the_writer_of_a_panel_reads_the_claims_of_the_literature_first():
    tp = tag_pack()
    assert "about people and ideas" not in write.panel_messages(tp)[1]["content"]
    tp["claims"].append(tp["claims"][0] | {"id": "c99", "text": "Coltrane brought the ostinato in.", "relations": ["brought"], "disputed": ["Who brought it: Monk did."]})
    text = write.panel_messages(tp)[1]["content"]
    assert text.index("(brought in) c99") < text.index("disputed: Who brought it: Monk did.") < text.index("Claims about the tag, heaviest first")
    assert "why the term matters" in text and text.count("c99 [") == 1


def test_a_panel_over_its_limit_fails():
    seen = []
    long = {"text": " ".join(["An ostinato repeats."] * 50), "used": ["c1"]}
    out = write.write_panel(tag_pack(), writer="test/writer", chat=fake_chat([long, long], seen))
    assert not out["ok"] and any(p["kind"] == "limit" for p in out["problems"])


# ---- the bundle ----------------------------------------------------------------------------------------------


def test_the_tag_file_holds_the_panel_the_clip_and_who_names_it(db):
    with store.writer() as conn:
        tags.upsert_vocab(conn)
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('term:rubato', 'term', 'Rubato')")
        conn.execute("INSERT INTO features (id, track, name, value, data, method) VALUES (7, 'alpha/one', 'grid_share', 0.01, '{}', 't')")
        store.add_tagging(conn, "term:rubato", "alpha", "measurement", "feature:7", "alpha/one", 12.0, 32.0)
        for qid, src, rid, dissent in (("q1", "s1", "alpha", None), ("q2", "s2", "alpha", None), ("q3", "s2", "alpha", "denies"),
                                       ("q4", "s1", "beta", "denies")):
            conn.execute("INSERT INTO quotes (id, source, quote, record, found) VALUES (?, ?, 'words', ?, 1)", (qid, src, rid))
            store.add_tagging(conn, "style:free-jazz", rid, "quote", f"quote:{qid}", named_by="critic", dissent=dissent)
        tags.store_panel(conn, "term:rubato", {"ok": True, "text": "Played with no steady beat.", "foot": [{"id": "s1"}]},
                         {"stats": {"independent": 2}}, "test/writer")
        views = v2_build.views(conn, {})
    rubato = views["tag/term/rubato.json"]
    assert rubato["panel"]["body"] == "Played with no steady beat." and rubato["panel"]["basis"] == 2
    assert rubato["hear"] == {"record": "alpha", "track": "alpha/one", "start": 12.0, "end": 32.0, "label": "Alpha Suite Theme"}
    free = views["tag/style/free-jazz.json"]
    assert free["panel"] is None
    assert [r["id"] for r in free["records"]] == ["alpha"]   # beta has a refusal only
    assert free["records"][0]["named"] == {"sources": 2, "critic": 2, "artist": 0, "dissent": 1, "record": True}
    assert "style:free-jazz" not in [t["id"] for t in views["record/beta.json"]["tags"]]
    assert next(t for t in views["tags.json"]["tags"] if t["id"] == "style:free-jazz")["records"] == 1


def test_a_failed_reading_batch_is_read_again_in_two_halves(tmp_path):
    from trane.v2 import ledger as ledger_mod
    calls = []

    def chat(model_id, messages, **kw):
        calls.append(messages[1]["content"].count("[passage "))
        if len(calls) == 1:
            raise ledger_mod.ReplyError("cut off")
        return {"message": {"content": json.dumps({"claims": []})}, "finish": "stop", "cost": 0.0,
                "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
    f = {"id": "term:x", "type": "term", "name": "X", "records": [], "tracks": [], "players": [], "title": "X", "artist": "",
         "recorded": "", "label": "", "year": None, "recorded_on": None, "staff": []}
    found = [{"id": f"s#{n}", "source": "s", "pages": "", "words": 100, "text": "x"} for n in range(4)]
    got = pack.read(f, found, "test/reader", tmp_path / "l.jsonl", chat=chat, log=lambda m: None, messages_fn=pack.tag_read_messages)
    assert calls == [4, 2, 2] and got["failed"] == []


# ---------------- what a panel must not miss (trane-a118) ----------------


def test_every_seed_names_a_tag_a_source_and_a_point():
    seeds = pack.content.load_yaml("tag-seeds.yaml", {})
    catalogue = pack.content.load_yaml("sources.yaml", {})
    known = {s["id"] for s in catalogue} if isinstance(catalogue, list) else set(catalogue)
    assert seeds
    for tag, s in seeds.items():
        assert ":" in tag and s["point"] and s["claims"], tag
        for c in s["claims"]:
            assert set(c) == {"text", "source", "quote"} and c["source"] in known, (tag, c)


def test_a_seed_becomes_a_claim_only_when_its_source_holds_the_quote(tmp_path, monkeypatch):
    monkeypatch.setattr(pack.sources, "SOURCES", tmp_path)
    (tmp_path / "a-book.txt").write_text("Melodies were property,\nwhereas chords were not.")
    seed = {"text": "Chords were free.", "source": "a-book", "quote": "whereas chords were not"}
    monkeypatch.setattr(pack.content, "load_yaml", lambda name, default=None: {"term:contrafact": {"point": "why", "claims": [seed]}})
    (c,) = pack.seed_claims("term:contrafact")
    assert (c["text"], c["quote"], c["source"]) == (seed["text"], seed["quote"], "a-book")
    assert pack.seed_claims("term:swing") == []
    seed["quote"] = "chords were property too"
    with pytest.raises(ValueError, match="does not hold"):
        pack.seed_claims("term:contrafact")


def test_the_writer_gets_the_point_of_a_seeded_tag():
    tp = tag_pack()
    assert "The editor asks" not in write.panel_messages(tp)[1]["content"]
    tp["point"] = "the map of the twelve bars"
    assert "The editor asks for this: the map of the twelve bars." in write.panel_messages(tp)[1]["content"]


def test_a_rewrite_waits_in_its_folder_until_it_is_stored(tmp_path, monkeypatch):
    calls, kept = [], []
    monkeypatch.setattr(pack, "build_tag", lambda tag, **_: calls.append(tag) or {"stats": {"independent": 7}})
    monkeypatch.setattr(write, "write_panel", lambda p, **_: {"ok": True, "text": "New words.", "foot": []})
    monkeypatch.setattr(store, "reader", lambda path=None: type("C", (), {"close": lambda self: None})())
    monkeypatch.setattr(tags, "store_panel", lambda conn, tag, panel, p, writer: kept.append((tag, panel["text"])))
    monkeypatch.setattr(store, "writer", lambda path=None: __import__("contextlib").nullcontext())
    args = dict(ledger=tmp_path / "ledger.jsonl", log=lambda *_: None)
    tags.rewrite(["term:blues"], 1.0, tmp_path, **args)
    assert calls == ["term:blues"] and kept == []
    tags.rewrite(["term:blues"], 0.0, tmp_path, store_it=True, **args)
    assert calls == ["term:blues"] and kept == [("term:blues", "New words.")]
