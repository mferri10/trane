"""The claims of the literature (trane-a107): the cutting, the check of a reading, the names, the groups, the bundle. No test calls a model."""

import json

import pytest

from trane import sources
from trane.v2 import check as v2_check
from trane.v2 import claim_sets, claims, pack, store

FILLER = " ".join(f"The band played its number {n * n} on in the small room and nobody left before {n} o'clock." for n in range(2, 32))
BOOK = f"""[page 1]
{FILLER}
Taylor was the first pianist of importance to bring atona-
lity into jazz, as the critics of the day were slow to say.
{FILLER}
[page 2]
Max Roach recalls that he “learned the brushes from Jo Jones, and nobody else”. {FILLER}
"""
CATALOGUE = {
    "wilmer": {"author": "Val Writer", "title": "A Book", "in": "", "year": 1977, "stance": "social"},
    "other": {"author": "Olive Other", "title": "Another Book", "in": "", "year": 1990, "stance": "social"},
    "again": {"author": "Val Writer", "title": "A Later Book", "in": "", "year": 1999, "stance": "social"},
}


def said(**kw) -> dict:
    return {"piece": 1, "relation": "first", "side": "music", "subject": "Cecil Taylor", "subject_kind": "person", "object": "atonality",
            "object_kind": "idea", "line": "Taylor was the first pianist of importance to bring atonality into jazz.",
            "quote": "Taylor was the first pianist of importance to bring atonality into jazz", "speaker": None, "weight": 3} | kw


@pytest.fixture
def work(tmp_path, monkeypatch):
    texts = tmp_path / "sources"
    texts.mkdir()
    (texts / "wilmer.txt").write_text(BOOK)
    (texts / "copy.txt").write_text(BOOK)
    monkeypatch.setattr(sources, "SOURCES", texts)
    monkeypatch.setattr(store, "DB", tmp_path / "trane.sqlite")
    monkeypatch.setattr(store, "catalogue", lambda *a: CATALOGUE | {"copy": CATALOGUE["wilmer"]})
    folder = tmp_path / "claims"
    (folder / "out").mkdir(parents=True)
    (folder / "sets").mkdir()
    return folder


def hand_in(work, *items) -> None:
    (work / "out" / "001.json").write_text(json.dumps(list(items)))


# ---- the cutting ----


def test_a_text_is_cut_at_a_sentence_and_keeps_its_pages():
    got = claims.pieces("wilmer", BOOK, limit=300)
    assert len(got) > 3 and [p["n"] for p in got] == list(range(1, len(got) + 1))
    assert all(p["text"].rstrip().endswith((".", "”")) for p in got)
    assert got[0]["first"] == 1 and got[-1]["last"] == 2 and "[page" not in "".join(p["text"] for p in got)
    assert sum(p["words"] for p in got) == len(claims.index.PAGE.sub(" ", BOOK).split())


def test_a_copy_is_read_once_and_a_second_queue_takes_only_what_is_new(work):
    assert claims.queue(work, only=["wilmer", "copy"], log=lambda *_: None) == ["001"]
    meta = json.loads((work / "queue" / "001" / "pieces.json").read_text())
    assert {p["source"] for p in meta.values()} == {"copy"} and meta["1"]["ids"] == ["copy", "wilmer"]
    text = (work / "queue" / "001" / "01.txt").read_text()
    assert text.startswith("##### text copy: Val Writer, A Book, 1977") and "  wilmer: Val Writer" in text
    assert claims.queue(work, only=["wilmer", "copy"], log=lambda *_: None) == []


def test_an_issue_of_a_general_magazine_gives_only_its_pages_on_jazz():
    base = "https://www.worldradiohistory.com/"
    assert claims.GENERAL.search(base + "Archive-All-Music/Billboard/60s/1963/x.pdf") and claims.GENERAL.search(base + "UK/Hi-Fi/x.pdf")
    for own in ("Archive-All-Music/DownBeat/60s/x.pdf", "Archive-All-Music/CODA/1971/x.pdf", "Archive-All-Music/Jazz-Journal/x.pdf"):
        assert not claims.GENERAL.search(base + own)
    assert not claims.GENERAL.search("https://example.org/an-interview")
    people = claims.re.compile("Lester Bowie|Roscoe Mitchell", claims.re.I)
    assert claims.on_jazz("A new avant-garde.", people) and claims.on_jazz("LESTER BOWIE met Roscoe Mitchell.", people)
    assert not claims.on_jazz("Lester Bowie, and Lester Bowie again, beside a tape deck.", people)


def test_the_queue_leaves_those_pages_out(work, monkeypatch):
    monkeypatch.setattr(store, "catalogue", lambda *a: {"wilmer": CATALOGUE["wilmer"] | {"url": "https://www.worldradiohistory.com/Billboard/x.pdf"}})
    monkeypatch.setattr(claims, "_people", lambda: claims.re.compile("(?!)"))
    monkeypatch.setattr(claims, "on_jazz", lambda text, people: False)
    assert claims.queue(work, only=["wilmer"], log=lambda *_: None) == []


def test_a_word_that_a_scan_splits_is_found_whole_and_split():
    text = "He bought a Syn¬\nthesizer and an or¬ gan that year."
    for quote in ("a Synthesizer and an organ", "a Syn¬ thesizer and an or¬ gan", "a Syn-thesizer and an or-gan"):
        assert claims.sources.find(quote, text) is not None and claims.sources.lost([quote], text) == []


# ---- the check of a reading ----


def test_the_words_must_stand_in_the_text_that_the_reader_names(work):
    claims.queue(work, only=["wilmer", "copy"], log=lambda *_: None)
    hand_in(work, said(source="wilmer"), said(source="wilmer", relation="brought", subject="Max Roach", object="the brushes",
                                              line="Max Roach learned the brushes from Jo Jones.", quote="learned the brushes from Jo Jones, and nobody else"))
    assert {c["source"] for c in claims.gather(work, log=lambda *_: None)} == {"wilmer"}
    (sources.SOURCES / "wilmer.txt").write_text(BOOK.replace("brushes", "sticks"))   # another print of the same page
    assert [c["subject"] for c in claims.gather(work, log=lambda *_: None)] == ["Cecil Taylor"]


def test_the_check_keeps_what_the_text_says_and_nothing_else(work):
    claims.queue(work, only=["wilmer"], log=lambda *_: None)
    hand_in(work,
            said(),                                                          # the quote mends a word that the line end splits
            said(quote="Taylor was the first pianist to bring atonality into jazz"),
            said(line="Cecil Taylor and Bud Powell brought atonality into jazz."),    # Powell is from memory
            said(line="The passage says that Taylor brought atonality into jazz."),
            said(subject="Lennie Tristano", line="Taylor was the first to bring atonality into jazz."),
            said(piece=99), said(relation="likes"), said(weight=1), said(source="other"), said(),
            {"piece": 1})
    good, bad = claims.checked("001", work)
    assert [c["subject"] for c in good] == ["Cecil Taylor"]
    assert good[0]["source"] == "wilmer" and good[0]["pages"] == "1–2" and good[0]["speaker"] == ""
    why = " / ".join(bad)
    for w in ("quote does not stand", "Bud, Powell", "speaks of the text", "does not name Lennie Tristano", "no piece 99",
              "that the guide does not have", "no id of this text", "the same claim twice", "missing"):
        assert w in why, w
    assert len(bad) == 10


def test_who_speaks_of_himself_may_be_named_in_another_piece(work):
    meta = {n: {"source": "wilmer", "ids": ["wilmer"], "chapter": None, "title": "", "first": None, "last": None, "words": 9} for n in ("1", "2")}
    folder = work / "queue" / "001"
    folder.mkdir(parents=True)
    (folder / "pieces.json").write_text(json.dumps(meta))
    (folder / "01.txt").write_text("=== piece 1 ===\nWe met Archie Shepp at home.\n\n=== piece 2 ===\nI took my sound from Ben Webster in those days.\n")
    own = said(piece=2, relation="from", subject="Archie Shepp", object="Ben Webster", line="Archie Shepp took his sound from Ben Webster.",
               quote="I took my sound from Ben Webster in those days", speaker="Archie Shepp")
    hand_in(work, own, own | {"speaker": None, "quote": "I took my sound from Ben Webster in those"})
    good, bad = claims.checked("001", work)
    assert len(good) == 1 and len(bad) == 1 and "does not name Archie Shepp" in bad[0]


# ---- the store ----


@pytest.fixture
def conn(work):
    with store.writer() as c:
        for sid, s in CATALOGUE.items():
            c.execute("INSERT INTO sources (id, kind, title, author, year, stance) VALUES (?, 'book', ?, ?, ?, ?)", (sid, s["title"], s["author"], s["year"], s["stance"]))
        c.execute("INSERT INTO tags (id, type, name) VALUES ('person:cecil-taylor', 'person', 'Cecil Taylor')")
        c.execute("INSERT INTO tags (id, type, name, aliases) VALUES ('style:free-jazz', 'style', 'Free jazz', '[\"free music\"]')")
        yield c


def put(conn, **kw) -> str:
    c = {k: v for k, v in said(source="wilmer", chapter=None, chapter_title="", pages="12", speaker="").items() if k != "piece"} | kw
    c["id"] = claims.claim_id(c)
    claims.load(conn, [c], "test")
    return c["id"]


def row(conn, i):
    return conn.execute("SELECT * FROM claims WHERE id = ?", (i,)).fetchone()


def test_a_name_joins_its_tag_when_the_store_gets_it(conn):
    a = put(conn, subject="Cecil Taylor Unit", subject_kind="group", object="free music", object_kind="style")
    b = put(conn, subject="Cecil Taylor Quartet", subject_kind="group")
    c = put(conn, subject="Sunny Murray")
    claims.link(conn)
    assert row(conn, a)["subject_tag"] is None and row(conn, a)["object_tag"] == "style:free-jazz"
    assert row(conn, b)["subject_tag"] == "person:cecil-taylor" and row(conn, c)["subject_tag"] is None
    conn.execute("INSERT INTO tags (id, type, name) VALUES ('person:sunny-murray', 'person', 'Sunny Murray')")
    assert claims.link(conn) == 1 and row(conn, c)["subject_tag"] == "person:sunny-murray"
    assert claims.link(conn) == 0


def test_a_record_needs_its_artist_in_the_words(conn):
    conn.execute("INSERT INTO records (id, title, artist, came_from) VALUES ('reflections', 'Reflections: Lacy Plays Monk', 'Steve Lacy', 'legacy')")
    names = claims.Names(conn)
    assert names.find("Reflections", "record", "Lacy made Reflections alone") == (None, "reflections")
    assert names.find("Reflections", "record", "Reflections on a life") == (None, None)


def test_groups_count_voices_and_a_dispute_has_two_sides(conn, work):
    a = put(conn)
    b = put(conn, source="other", quote="Cecil Taylor brought atonality in before anybody else did")
    c = put(conn, source="again", quote="it was Taylor who first left the key behind him")             # the same author again
    d = put(conn, source="other", subject="Lennie Tristano", quote="Tristano had dropped the key in 1949", weight=2)
    e = put(conn, source="other", relation="from", object="Bud Powell", quote="Taylor took his attack from Bud Powell")
    x = put(conn, source="wilmer", relation="from", object="Horace Silver", quote="learned it from Horace Silver, he says", speaker="Cecil Taylor")
    y = put(conn, source="other", relation="from", object="Horace Silver", quote="I got it from Horace, all of it", speaker="Cecil Taylor")
    (work / "sets" / "one.json").write_text(json.dumps({"same": [[a, b], [b, c], [a, e], [x, y], ["gone", a]], "disputes": [[a, d], [a, b], [b, d]]}))
    (work / "sheets").mkdir()
    assert claim_sets.docket(conn, work) == 1          # two sides of one set are no dispute, and the third is the first again
    assert "Tristano had dropped the key" in (work / "sheets" / "disputes-01.txt").read_text()
    (work / "sets" / "disputes-01.json").write_text(json.dumps({"keep": [{"ids": [b, d], "point": "Who left the key first"}, {"ids": [a, d], "point": ""}]}))
    assert len(claim_sets.refusals(conn, work, "disputes-01")) == 1 and claim_sets.refusals(conn, work, "one")[0].startswith("same")
    done = claim_sets.apply(conn, work, log=lambda *_: None)
    assert done["refused"] == 3 and done["disputes"] == 1 and done["repeated"] == 1
    assert {row(conn, i)["grp"] for i in (a, b, c)} == {row(conn, a)["grp"]} and row(conn, a)["voices"] == 2
    assert row(conn, x)["grp"] == row(conn, y)["grp"] and row(conn, x)["voices"] == 1      # one musician, quoted twice
    assert {g: o[0][0] for g, o in claim_sets.disputes(conn).items()} == {row(conn, a)["grp"]: d, d: row(conn, a)["grp"]}

    claims.link(conn)
    got = claim_sets.views(conn, lambda s, p: {"short": s, "cite": s, "href": ""})["person:cecil-taylor"]
    assert got[0]["voices"] == 2 and len(got[0]["said"]) == 3 and "Tristano" not in got[0]["line"]
    assert [(o["point"], o["said"][0]["quote"]) for o in got[0]["against"]] == [("Who left the key first", "Tristano had dropped the key in 1949")]
    assert len(got) == 3

    # The pack takes them in its own shape, and counts the voices again.
    shaped = claim_sets.for_pack(conn, "person:cecil-taylor")
    assert {c["source"] for c in shaped} == {"wilmer", "other", "again"}
    merged = pack.merge(shaped, [{"ids": [i for i, c in enumerate(shaped) if "first" in c["quote"] or "before" in c["quote"]], "point": ""}], CATALOGUE, {})
    assert merged[0]["weight"] == 2 and "first" in merged[0]["relations"] and merged[0]["disputed"][0].startswith("Who left the key first: ")


def test_a_later_round_takes_only_what_is_new_and_keeps_the_sets_before(conn, work):
    """trane-a100: a batch of records brings new texts; the first round stays as it was read."""
    a, b = put(conn), put(conn, source="other", quote="Cecil Taylor brought atonality in before anybody else did")
    t = [put(conn, source=s, subject="Lennie Tristano", quote=q) for s, q in (("other", "Tristano had dropped the key in 1949"), ("wilmer", "Tristano played with no key"))]
    lone = put(conn, subject="Sunny Murray", relation="break", quote="Murray gave up the beat")
    first = claim_sets.sheets(conn, work)
    kept = {f.name: f.read_text() for f in (work / "sheets").glob("*.txt")}
    assert "subject-01" in first and " | NEW" not in "".join(kept.values()) and lone not in kept["subject-01.txt"]
    (work / "sets" / "subject-01.json").write_text(json.dumps({"same": [[a, b], t], "disputes": [[a, t[0]]]}))
    assert claim_sets.docket(conn, work) == 1
    (work / "sets" / "disputes-01.json").write_text(json.dumps({"keep": [{"ids": [a, t[0]], "point": "Who left the key first"}]}))
    claim_sets.apply(conn, work, log=lambda *_: None)
    before = {i: (row(conn, i)["grp"], row(conn, i)["voices"]) for i in (a, b, *t)}
    kept = {f.name: f.read_text() for f in (work / "sheets").glob("*.txt")}
    assert claim_sets.sheets(conn, work) == [] and claim_sets.docket(conn, work) == 0      # nothing new: nothing to read

    assert claims.load(conn, [dict(row(conn, a)) | {"id": "f" * 12, "source": "again"}], "test") == 0   # a reprint is no new claim
    n = put(conn, source="again", quote="it was Taylor who first left the key behind him")
    m = put(conn, source="again", subject="Sunny Murray", relation="break", quote="with Murray the beat was gone")
    second = claim_sets.sheets(conn, work)
    assert second == ["subject-02", *[f"firsts-{int(first[-1][-2:]) + k:02d}" for k in range(1, len(second))]]
    text = (work / "sheets" / "subject-02.txt").read_text()
    assert all(i in text for i in (a, b, n, m, lone)) and t[0] not in text                  # whole subjects, only those with a new claim
    assert {line[:12] for line in text.splitlines() if line.endswith("| NEW")} == {n, m, lone}
    assert all((work / "sheets" / k).read_text() == v for k, v in kept.items())
    (work / "sets" / "subject-02.json").write_text(json.dumps({"same": [[n, a], [m, lone]], "disputes": [[n, t[1]]]}))
    assert claim_sets.docket(conn, work) == 0                                              # the same two sides: judged before
    done = claim_sets.apply(conn, work, log=lambda *_: None)
    assert done["disputes"] == 1 and row(conn, n)["grp"] == row(conn, a)["grp"] and row(conn, m)["grp"] == row(conn, lone)["grp"]
    assert {i: (row(conn, i)["grp"], row(conn, i)["voices"]) for i in t} == {i: before[i] for i in t}   # the other groups stand


def test_a_long_list_of_firsts_is_cut_and_every_pair_still_meets(conn, work, monkeypatch):
    monkeypatch.setattr(claim_sets, "FIRSTS", 6)
    put(conn)
    claim_sets.sheets(conn, work)
    first = put(conn, source="other", subject="Lennie Tristano", quote="Tristano had dropped the key in 1949")
    brought = {put(conn, source="again", subject="Max Roach", relation="brought", quote=f"Roach brought {w} into it") for w in "abcdefghijklm"}
    texts = [(work / "sheets" / f"{n}.txt").read_text() for n in claim_sets.sheets(conn, work) if n.startswith("firsts")]
    assert all(len(t.splitlines()) <= 10 for t in texts)
    assert brought == {i for t in texts if first in t for i in brought if i in t}


def test_the_music_stands_before_the_business():
    c = {"side": "music", "voices": 1, "weight": 2, "id": "a", "relation": "from", "subject_tag": "x"}
    rows = [c | {"side": "society", "voices": 4, "weight": 3, "id": "s"}, c, c | {"weight": 3, "id": "b"}, c | {"voices": 2, "id": "v"}, c | {"id": "d"},
            c | {"id": "f", "relation": "first"}, c | {"id": "o", "relation": "first", "subject_tag": "y"}]
    assert [x["id"] for x in sorted(rows, key=lambda x: claim_sets.rank(x, x["id"] == "d", "x"))] == ["d", "v", "b", "f", "a", "o", "s"]


def test_one_kind_of_claim_does_not_fill_the_pane():
    assert claim_sets.spread(["a1", "a2", "a3", "a4", "b1", "c1"], 5, lambda x: x[0]) == ["a1", "a2", "b1", "c1", "a3"]
    assert claim_sets.spread(["a1", "a2", "a3", "a4"], 3, lambda x: x[0]) == ["a1", "a2", "a3"]


def test_the_check_reads_the_groups(conn):
    a = put(conn)
    conn.execute("COMMIT")
    assert not [e for e in v2_check.problems()[0] if "claim" in e or "dispute" in e]
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("UPDATE claims SET voices = 5 WHERE id = ?", (a,))
    conn.execute("COMMIT")
    errs = " ".join(v2_check.problems()[0])
    assert "more voices than claims" in errs
    assert len(v2_check.lost_claims(conn)) == 0
    (sources.SOURCES / "wilmer.txt").write_text("another text")
    assert len(v2_check.lost_claims(conn)) == 1
    conn.execute("BEGIN IMMEDIATE")


def test_a_scan_is_mended_for_the_eye_only():
    r = claim_sets.readable
    assert r("the ªrst inºuence, outªt") == "the first influence, outfit"
    assert r("Th e ﬁ rst diff erent infl uence of Th elonious") == "The first different influence of Thelonious"
    assert r("he walked off the stand with a riff in hand") == "he walked off the stand with a riff in hand"
    assert r("Ayler\ufffds way, \ufffdit is base\ufffd") == "Ayler’s way, “it is base”"
    assert r("dis¬ guised by Panassi´e and Grofe´") == "disguised by Panassié and Grofé"
