"""The texts of the eras (trane-a121): the stored text of a source for the eye, the pack, the check of a text, the two
calls, the store, the accepted texts, the ingest stage and the bundle. No test calls a model."""

import copy
import json
import sqlite3

import pytest
import yaml

from tests.test_v2_eras import FOUND, chat_of, ctx, db, filled  # noqa: F401  the small library with two eras
from trane import sources
from trane.v2 import check as v2_check
from trane.v2 import era_texts as T
from trane.v2 import eras, store
from trane.v2.ingest import settings as S
from trane.v2.ingest import stages as ST

CARL = ("Critics have heard many things in this music since the war. I say that the blues left the small group when the drummers took over, "
        "and that nobody in New York missed it. [page 12] The clubs paid for noise, and noise is what they got from us. That is all there is to it.")
DORA = ("It has been said that the blues went away. Carl is wrong about the small group, because the blues never left the bandstand of Bob Other. "
        "He plays it on every date that I have heard. The clubs had nothing to do with it, and neither did the money.")


@pytest.fixture
def told(filled, library, monkeypatch):  # noqa: F811
    """The two eras with two books that answer each other, and the claims read out of them."""
    monkeypatch.setattr(T, "LEDGER", filled.parent / "era-texts-ledger.jsonl")
    sources.SOURCES.mkdir(parents=True, exist_ok=True)
    texts = {"carl": CARL, "dora": DORA}
    monkeypatch.setattr(sources, "text_of", texts.get)
    T.clean.cache_clear()
    with store.writer() as conn:
        conn.execute("INSERT INTO tags (id, type, name) VALUES ('person:bob-other', 'person', 'Bob Other')")
        conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES ('rb', 'person:bob-other', 'piano', 'legacy:x')")
        for cid, src, words in (("c1", "carl", "the blues left the small group when the drummers took over"),
                                ("c2", "dora", "the blues never left the bandstand of Bob Other")):
            add_claim(conn, cid, src, words)
        conn.execute("INSERT INTO claim_disputes (a, b, point) VALUES ('c1', 'c2', 'Whether the blues left the small group.')")
    yield filled
    T.clean.cache_clear()


def add_claim(conn, cid, src, words):
    row = {"id": cid, "grp": cid, "source": src, "speaker": "", "relation": "against", "side": "music", "subject": "blues", "subject_kind": "idea", "object": "Hard bop",
           "object_kind": "style", "object_tag": "era:hard-bop", "line": f"A line on {words}.", "quote": words, "pages": "12", "weight": 2, "voices": 1}
    have = {r["name"]: r for r in conn.execute("PRAGMA table_info(claims)")}
    row = {k: v for k, v in row.items() if k in have}
    for name, r in have.items():   # whatever else the table asks for
        if r["notnull"] and r["dflt_value"] is None and name not in row and not r["pk"]:
            row[name] = "x" if r["type"] == "TEXT" else 1
    conn.execute(f"INSERT INTO claims ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))


ANSWER = {"disputes": [
    {"question": "Did the blues leave the small group?", "stake": "What the listener hears in the piano.", "tracks": ["rb/one"],
     "sides": [{"stand": "It left.", "claims": ["C1"]}, {"stand": "It stayed.", "claims": ["C2"]}]},
    {"question": "Did the clubs pay for noise?", "stake": "Who decided.", "tracks": ["ra/one"],
     "sides": [{"stand": "They did.", "claims": ["C1"]}, {"stand": "They did not.", "claims": ["C2"]}]}]}


def dispute(question, a, b, track, title):
    return {"question": question, "hear": {"head": title, "text": "Listen for the piano and for what the band keeps of the song.", "tracks": [track]},
            "sentences": [
                {"text": f"In 1960 Carl Critic wrote a short account of the matter, and he put the blame on the players: “{a}”.", "refs": ["P1"], "memory": False},
                {"text": f"Dora Critic answered him by name in the same year, and her reason is a record: “{b}”.", "refs": ["P2"], "memory": False},
                {"text": "The two agree on the years and on the rooms, and they differ on what a listener can hear in the piano. "
                         "If he is right, the old song is gone from these records, and if she is right, it stands under every one of them.", "refs": [], "memory": False}],
            "passages": [{"ref": "P1", "words": "I say that the blues left the small group when the drummers took over, and that nobody in New York missed it. "
                                                "The clubs paid for noise, and noise is what they got from us."},
                         {"ref": "P2", "words": "Carl is wrong about the small group, because the blues never left the bandstand of Bob Other. "
                                                "He plays it on every date that I have heard. The clubs had nothing to do with it"}]}


TEXT = {"story": [{"text": "Miles Davis had shown the way with a small band in 1954.", "refs": [], "memory": True},
                  {"text": "Bob Other played the piano.", "refs": ["facts"], "memory": False}],
        "turn": [{"text": "That is the usual story, and two parts of it are in dispute.", "refs": [], "memory": False}],
        "disputes": [dispute("Did the blues leave the small group?", "the blues left the small group", "the blues never left the bandstand", "rb/one", "Beta Blues one"),
                     dispute("Did the clubs pay for noise?", "noise is what they got", "The clubs had nothing to do with it", "ra/one", "Alpha Suite one")]}


@pytest.fixture
def material(told):
    conn = store.reader()
    try:
        return T.material(conn, T.pack(conn, "hard-bop"), ANSWER["disputes"])
    finally:
        conn.close()


def misses(m, change):
    a = copy.deepcopy(TEXT)
    change(a)
    return " | ".join(T.problems(m, a))


# ---- the text of a source ---------------------------------------------------------------------------------------

def test_a_word_cut_at_a_line_end_is_joined_and_a_real_hyphen_stays():
    got = T._clean("art and com-\nmerce in the hard-\nbop years, a hard-bop band, and the improvi-\nsation of a man")
    assert "commerce" in got and "hard-bop years" in got and "improvisation" in got


def test_the_window_shows_what_stands_around_a_claim_and_no_page_mark(told):
    got = T.window("carl", "the blues left the small group when the drummers took over")
    assert got.startswith("Critics have heard") and got.endswith("all there is to it.") and "[page" not in got


def test_words_stand_only_unbroken():
    assert T.stands("the blues left", "I say the Blues left it")
    assert not T.stands("the blues … it", "I say the Blues left it")
    assert not T.stands("", "anything")


# ---- the pack and the finder ------------------------------------------------------------------------------------

def test_the_pack_holds_the_era_its_disputes_and_its_tracks(told):
    conn = store.reader()
    p = T.pack(conn, "hard-bop")
    v = T.view(p)
    assert p["records"] == ["ra", "rb"] and [d["point"] for d in p["disputes"]] == ["Whether the blues left the small group."]
    assert {p["refs"][i]["claim"] for i in p["claims"]} == {"c1", "c2"}
    assert "rb/one = Beta Blues one" in v and "Carl Critic, 1960" in v
    with pytest.raises(KeyError):
        T.pack(conn, "nowhere")


@pytest.mark.parametrize("change, miss", [
    (lambda a: a["disputes"][0].update(question="The blues"), "one question"),
    (lambda a: a["disputes"][0]["sides"].pop(), "two `sides`"),
    (lambda a: a["disputes"][0]["sides"][0].update(claims=["C9"]), "no claim C9"),
    (lambda a: a["disputes"][0]["sides"][1].update(claims=["C1"]), "one author"),
    (lambda a: a["disputes"][0].update(tracks=["rb/two"]), "track ids"),
    (lambda a: a.update(disputes=a["disputes"] * 3), "the most is"),
    (lambda a: a.pop("disputes"), "list `disputes`")])
def test_the_finder_is_refused(told, change, miss):
    conn = store.reader()
    p, a = T.pack(conn, "hard-bop"), copy.deepcopy(ANSWER)
    assert T.find_problems(p, a) == []
    change(a)
    assert miss in " | ".join(T.find_problems(p, a))


# ---- the check of a text ----------------------------------------------------------------------------------------

def test_a_right_text_passes(material):
    assert T.problems(material, TEXT) == []


@pytest.mark.parametrize("change, miss", [
    (lambda a: a["story"][0].update(memory=False), "Miles"),                                             # memory without its mark
    (lambda a: a["story"][0].update(refs=["facts"]), "never on both"),
    (lambda a: a["story"][1].update(text="Bob Other played “the piano”."), "quotes nobody"),
    (lambda a: a["disputes"].pop(), "1 disputes"),
    (lambda a: a["disputes"][0]["sentences"][0].update(text="In 1960 Carl Critic said of it: “the blues has left us all”."), "stands in none of the `words`"),
    (lambda a: a["disputes"][0]["passages"][0].update(words="the blues left the group when the drummers took over it all"), "no unbroken, exact copy"),
    (lambda a: a["disputes"][0]["passages"].pop(), "two passages at least"),
    (lambda a: a["disputes"][0]["sentences"][2].update(text="Sonny Rollins agreed with her."), "Sonny"),
    (lambda a: a["disputes"][0]["hear"].update(tracks=["rc/one"]), "one or two of the tracks"),
    (lambda a: a["disputes"][0]["hear"].update(text="At 1:23 the piano stops."), "1:23 is no time"),
    (lambda a: a["disputes"][0]["hear"].update(text="Listen for the trombone."), "no credit and no note names a trombone"),
    (lambda a: a["disputes"][0]["sentences"][2].update(text="This led to a masterpiece, as everybody in the room knew at the time."), "teleology"),
    (lambda a: a["disputes"][0].update(sentences=a["disputes"][0]["sentences"][:2]), "words; a dispute has")])
def test_a_text_is_refused(material, change, miss):
    assert miss in misses(material, change)


def test_the_text_names_who_speaks(material):
    material["passages"]["P2"]["author"] = "Dora Stone"
    got = misses(material, lambda a: a["disputes"][0]["sentences"][1].update(text="Another answered: “the blues never left the bandstand”."))
    assert "does not say who speaks in P2 (Dora Stone)" in got and "names 1 of its voices" in got


# ---- the run ----------------------------------------------------------------------------------------------------

def text_of(era="hard-bop"):
    conn = store.reader()
    try:
        r = conn.execute("SELECT * FROM texts WHERE kind = 'era' AND era = ?", (era,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def test_a_run_writes_one_text_and_the_next_run_replaces_it(told):
    chat = chat_of(ANSWER, TEXT, ANSWER, TEXT)
    for _ in range(2):
        got = T.write(["hard-bop"], budget=1.0, chat=chat, log=lambda *_: None)
        assert got == {"written": ["hard-bop"], "failed": [], "left": []}
    row = text_of()
    t = json.loads(row["sentences"])
    assert json.loads(row["sources"]) == ["source:carl", "source:dora"] and "In 1960 Carl Critic" in row["body"]
    assert t["story"][0]["memory"] is True and t["disputes"][0]["sentences"][0]["grounds"] == ["p1"]
    assert t["disputes"][0]["passages"][0]["source"] == "carl"
    conn = store.reader()
    assert conn.execute("SELECT count(*) FROM texts WHERE kind = 'era'").fetchone()[0] == 1
    assert "Did the blues leave" in T.view(T.pack(conn, "free-jazz"))   # the next era sees the question


def test_a_miss_gets_one_more_call_that_names_it(told):
    wrong = copy.deepcopy(TEXT)
    wrong["disputes"].pop()
    chat = chat_of(ANSWER, wrong, TEXT)
    assert T.write(["hard-bop"], budget=1.0, chat=chat, log=lambda *_: None)["written"]
    assert "1 disputes; a text has 2 or 3" in chat.seen[2][-1]["content"]


def test_a_failure_leaves_the_text_that_stood(told):
    T.write(["hard-bop"], budget=1.0, chat=chat_of(ANSWER, TEXT), log=lambda *_: None)
    before = text_of()
    got = T.write(["hard-bop"], budget=1.0, chat=chat_of(ANSWER, {}, {}), log=lambda *_: None)
    assert got["failed"][0]["era"] == "hard-bop" and text_of() == before
    got = T.write(["free-jazz"], budget=1.0, chat=chat_of({"disputes": []}), log=lambda *_: None)
    assert "the sources carry 0 dispute(s)" in got["failed"][0]["why"] and text_of("free-jazz") is None


def test_the_budget_stops_the_run_and_a_try_stores_nothing(told, tmp_path):
    got = T.write(["hard-bop", "free-jazz"], budget=0.08, chat=chat_of(ANSWER, TEXT), out=tmp_path / "try", keep=False, log=lambda *_: None)
    assert got["left"] == ["free-jazz"] and text_of() is None
    T.main(["store", str(tmp_path / "try" / "hard-bop.json")])
    assert text_of()["written_by"].endswith(T.VERSION)


# ---- the store, the check, the bundle ---------------------------------------------------------------------------

def test_an_era_has_one_text_and_only_an_era_text_names_one(told):
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            conn.execute("INSERT INTO texts (kind, body, sources, written_by, sentences) VALUES ('era', 'x', '[]', 'm', '{}')")
    with pytest.raises(sqlite3.IntegrityError):
        with store.writer() as conn:
            conn.execute("INSERT INTO texts (kind, era, record, body, sources, written_by) VALUES ('essay', 'hard-bop', 'ra', 'x', '[]', 'm')")


def test_the_check_finds_a_lost_track_and_a_lost_passage(told, monkeypatch):
    T.write(["hard-bop"], budget=1.0, chat=chat_of(ANSWER, TEXT), log=lambda *_: None)
    conn = store.reader()
    assert T.check(conn, v2_check.Refs(conn)) == [] and T.lost_passages(conn) == []
    monkeypatch.setattr(sources, "text_of", {"carl": "Another edition.", "dora": DORA}.get)
    T.clean.cache_clear()
    assert len(T.lost_passages(conn)) == 2
    conn.close()
    with store.writer() as w:
        w.execute("DELETE FROM tracks WHERE id = 'rb/one'")
    conn = store.reader()
    assert any("no track rb/one" in e for e in T.check(conn, v2_check.Refs(conn)))


def test_the_bundle_carries_the_text_with_its_citations(told):
    T.write(["hard-bop"], budget=1.0, chat=chat_of(ANSWER, TEXT), log=lambda *_: None)
    conn = store.reader()
    got = eras.views(conn, {}, T.views(conn, lambda sid, pages: {"short": sid, "cite": sid, "href": ""}))["eras"]
    by = {e["id"]: e["text"] for e in got}
    assert by["free-jazz"] is None and by["hard-bop"]["disputes"][0]["passages"][0]["cite"] == "carl"


# ---- the accepted texts -----------------------------------------------------------------------------------------

def test_the_shipped_file_has_three_texts_with_whole_refs():
    texts = T.first_texts()
    assert set(texts) == {"bebop", "cool-arrangers", "after-the-single-story"}
    for t in texts.values():
        assert T.DISPUTES[0] <= len(t["disputes"]) <= T.DISPUTES[1]
        for d in t["disputes"]:
            known = {f"p{n}" for n in range(1, len(d["passages"]) + 1)}
            assert {r for s in d["sentences"] for r in s.get("refs") or []} | set(d["hear"].get("refs") or []) == known
    assert "Did bebop break with swing?" not in T.instructions("bebop") and "Did bebop break with swing?" in T.instructions("swing")


def test_an_accepted_text_loads_through_the_same_check(told, tmp_path, monkeypatch):
    said = lambda s: {"text": s["text"], "memory": s["memory"], "refs": [r.replace("P", "p") for r in s["refs"]]}  # noqa: E731
    t = {"name": "Hard bop", "by": "session", "story": [said(s) for s in TEXT["story"]], "turn": [said(s) for s in TEXT["turn"]],
         "disputes": [d | {"sentences": [said(s) for s in d["sentences"]],
                           "passages": [{"source": s, "author": a, "year": 1960, "words": x["words"]}
                                        for (s, a), x in zip((("carl", "Carl Critic"), ("dora", "Dora Critic")), d["passages"])]} for d in TEXT["disputes"]]}
    f = tmp_path / "first.yaml"
    monkeypatch.setattr(T, "FIRST", f)
    f.write_text(yaml.safe_dump({"eras": {"hard-bop": t}}))
    T.main(["load"])
    assert text_of()["written_by"] == "session"
    t["disputes"][0]["passages"][0]["words"] = "words that nobody ever wrote in a book about this music"
    f.write_text(yaml.safe_dump({"eras": {"hard-bop": t}}))
    with pytest.raises(ValueError, match="no unbroken, exact copy"):
        T.main(["load"])


# ---- the ingest stage -------------------------------------------------------------------------------------------

def test_the_stage_writes_the_text_of_an_era_it_founds_and_of_no_other(ctx, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(T, "write", lambda ids, **kw: asked.append((ids, kw["least"])) or {"written": ids, "failed": [], "left": []})
    monkeypatch.setattr("trane.v2.provider.chat_for", lambda model_id: chat_of(copy.deepcopy(FOUND)))
    ST.eras(ctx)
    assert asked == [(["neon-revival"], S.ERA_TEXT_LEAST)] and ctx.job["result"]["eras"]["texts"]["written"] == ["neon-revival"]
    ST.eras(ctx)
    assert len(asked) == 1
