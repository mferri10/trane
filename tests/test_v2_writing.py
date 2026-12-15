"""The writing of the new version (trane-a92): the pack, the text check, the writer and the ledger. No test calls a model."""

import json

import pytest

from trane.ask import model
from trane.v2 import ledger, pack, store, textcheck, write

FACTS = {
    "id": "quiet-hours", "title": "Quiet Hours", "artist": "Ann Tester", "year": 1961,
    "recorded": "May 1, 1961 · A Studio, New York · Testlabel", "recorded_on": "1961-05-01", "label": "Testlabel",
    "tracks": [{"slug": "love", "title": "Love", "minutes": 6.1}, {"slug": "night-walk", "title": "Night Walk", "minutes": 9.0}],
    "players": [{"name": "Ann Tester", "roles": ["tenor saxophone"], "tracks": []},
                {"name": "Bob Drummer", "roles": ["drums"], "tracks": []}],
    "staff": [],
}
PASSAGE = {
    "id": "critic-1961#all", "source": "critic-1961", "twins": [], "pages": "", "why": ["record"], "points": 3, "words": 60,
    "text": "Ann Tester made Quiet Hours in one evening in May 1961. Bob Drummer plays brushes on the whole of “Love”. "
            "It is the first record on which Tester leaves the piano out, and the drums take its place.",
}
CATALOGUE = {
    "critic-1961": {"author": "Carl Critic", "title": "Quiet Hours", "in": "Jazz Paper", "year": 1961, "kind": "review", "stance": "press", "url": ""},
    "critic-1975": {"author": "Carl Critic", "title": "Looking Back", "in": "Jazz Paper", "year": 1975, "kind": "article", "stance": "press", "url": ""},
    "writer-1990": {"author": "Wendy Writer", "title": "A History", "in": "", "year": 1990, "kind": "book", "stance": "formal", "url": ""},
    "reprint-2001": {"author": "Rita Reprint", "title": "Notes", "in": "", "year": 2001, "kind": "liner", "stance": "press", "url": ""},
}


def claim(text, quote, source="critic-1961", track=None, moment=None, lift=False, kind="fact"):
    return {"text": text, "about": "moment" if moment else ("track" if track else "record"), "track": track, "moment": moment,
            "topic": "sound", "kind": kind, "speaker": None, "quote": quote, "passage": f"{source}#all", "source": source,
            "pages": "", "lift": lift}


# ---------------- the pack ----------------


def test_a_passage_needs_a_title_with_a_person():
    score = pack.matcher(FACTS)
    assert score("Quiet Hours was made by Tester in a day.")[1] == ["record"]
    assert score("The quiet hours of the night, as Tester said.")[0] == 0        # the words, not the title
    assert score("Quiet Hours is a fine name for a shop.")[0] == 0               # the title with no person
    # A one-word track title counts only in quotation marks, and only with the artist.
    assert score("Tester plays “Love” slowly.")[1] == ["track:love"]
    assert score("Tester said she played it with Love.")[0] == 0
    assert score("Drummer plays “Love” with brushes.")[0] == 0
    assert score("Tester opens Night Walk alone.")[1] == ["track:night-walk"]
    # The session: its month and year with the artist and a player.
    assert score("In May 1961 Tester hired Drummer.")[1] == ["session"]
    assert score("In May 1961 Tester was in Paris.")[0] == 0


def test_the_cap_takes_the_best_chunk_of_every_source_first():
    by_source = {"a": [{"points": 5, "n": 1}, {"points": 4, "n": 2}, {"points": 4, "n": 3}], "b": [{"points": 2, "n": 1}], "c": [{"points": 3, "n": 9}]}
    got = pack._fair(by_source, 4)
    assert [(h["points"], h["n"]) for h in got] == [(5, 1), (3, 9), (2, 1), (4, 2)]


def test_verify_keeps_only_what_the_passage_holds():
    dropped, examples = pack.collections.Counter(), []
    raw = [
        {"text": "Drummer plays brushes on “Love”.", "about": "track", "track": "love", "quote": "Bob Drummer plays brushes on the whole of “Love”", "passage": PASSAGE["id"], "lift": True},
        {"text": "Tester made the record in one evening.", "about": "record", "quote": "made Quiet Hours in a single evening", "passage": PASSAGE["id"]},
        {"text": "Miles Davis praised the record in 1962.", "about": "record", "quote": "Ann Tester made Quiet Hours in one evening", "passage": PASSAGE["id"]},
        {"text": "Tester leaves the piano out.", "about": "record", "quote": "leaves the piano", "passage": PASSAGE["id"]},
        {"text": "Tester leaves the piano out.", "about": "record", "quote": "the first record on which Tester leaves the piano out", "passage": "other#1"},
        {"text": "Tester leaves the piano out.", "about": "moment", "track": "no-such-track", "moment": "the end", "quote": "the first record on which Tester leaves the piano out", "passage": PASSAGE["id"]},
    ]
    kept = pack.verify(raw, [PASSAGE], FACTS, dropped, examples)
    assert [c["text"] for c in kept] == ["Drummer plays brushes on “Love”.", "Tester leaves the piano out."]
    assert kept[0]["track"] == "love" and kept[0]["lift"] is True and kept[0]["source"] == "critic-1961"
    assert kept[1]["about"] == "record" and kept[1]["track"] is None and kept[1]["moment"] is None  # an unknown track: the record
    assert dropped == {"quote not in the passage": 1, "a name or number from outside the passage": 1, "quote length or ellipsis": 1, "unknown passage": 1}
    assert {"Miles", "Davis", "1962"} <= set(next(e for e in examples if e["reason"].startswith("a name"))["detail"].split(", "))


def test_merge_counts_independent_sources():
    claims = [
        claim("The record has no piano.", "the first record on which Tester leaves the piano out"),
        claim("Tester left the piano out.", "she dropped the piano for this date", "critic-1975"),            # the same author: not independent
        claim("There is no pianist on the date.", "no pianist was hired for the date at all", "writer-1990"),
        claim("No piano is heard.", "no pianist was hired for the date at all", "reprint-2001"),              # the same words: a reprint
        claim("The record sold badly.", "it sold badly in its first year", "writer-1990"),
        claim("Drummer uses brushes.", "Bob Drummer plays brushes on the whole of “Love”", track="love", lift=True),
        claim("The brushes open the track.", "brushes alone open the track", "writer-1990", track="love", moment="the opening"),
    ]
    groups = [{"ids": [0, 1, 2, 3], "point": "The record has no piano."}, {"ids": [4, 5], "point": "x"}, {"ids": [5, 6], "point": "Drummer plays brushes with Zorn."}]
    out = pack.merge(claims, groups, CATALOGUE, twin_of={})
    top = out[0]
    assert top["id"] == "c1" and top["text"] == "The record has no piano." and top["weight"] == 2
    fams = [s["family"] for s in top["support"]]
    assert len(fams) == 4 and len(set(fams)) == 2 and fams.count("author:carl critic") == 2   # the reprint and its original: one family
    by_text = {c["text"]: c for c in out}
    assert by_text["The record sold badly."]["weight"] == 1            # a record claim never merges with a track claim
    brushes = next(c for c in out if c["track"] == "love")
    assert brushes["weight"] == 2 and brushes["about"] == "moment" and brushes["moment"] == "the opening"
    assert brushes["text"] == "Drummer uses brushes."                   # the point named Zorn: no claim holds that name
    assert brushes["support"][0]["lift"] is True                        # the liftable words first
    assert pack.featured(FACTS, out) == "love"


def test_twins_are_one_family():
    assert pack.family("b", {"a": {"author": ""}, "b": {"author": "Someone Else"}}, {"b": "a"}) == "source:a"
    assert pack.family("critic-1975", CATALOGUE, {}) == pack.family("critic-1961", CATALOGUE, {})


def test_facts_keep_staff_apart_from_players(tmp_path):
    db = tmp_path / "t.sqlite"
    with store.writer(db) as conn:
        store.upsert(conn, "records", {"id": "quiet-hours", "title": "Quiet Hours", "artist": "Ann Tester", "year": 1961,
                                       "recorded": "May 1, 1961", "recorded_on": "1961-05-01", "label": "Testlabel", "came_from": "legacy"})
        store.upsert(conn, "tracks", {"id": "quiet-hours/love", "record": "quiet-hours", "slug": "love", "position": 1, "title": "Love", "duration": 366})
        for tag, name in (("person:ann-tester", "Ann Tester"), ("person:pat-producer", "Pat Producer")):
            store.upsert(conn, "tags", {"id": tag, "type": "person", "name": name})
        conn.execute("INSERT INTO credits (record, track, tag, role, fact) VALUES ('quiet-hours', NULL, 'person:ann-tester', 'tenor saxophone', 'legacy:x')")
        conn.execute("INSERT INTO credits (record, track, tag, role, fact) VALUES ('quiet-hours', NULL, 'person:pat-producer', 'producer', 'mb:x')")
    f = pack.facts(store.reader(db), "quiet-hours")
    assert [p["name"] for p in f["players"]] == ["Ann Tester"] and [p["name"] for p in f["staff"]] == ["Pat Producer"]
    assert f["tracks"] == [{"slug": "love", "title": "Love", "minutes": 6.1}]
    with pytest.raises(KeyError):
        pack.facts(store.reader(db), "nothing")


# ---------------- the text check ----------------


def a_pack():
    claims = pack.merge([
        claim("The record has no piano.", "It is the first record on which Tester leaves the piano out, and the drums take its place.", lift=True),
        claim("There is no pianist on the date.", "no pianist was hired for the date at all", "writer-1990"),
        claim("Drummer plays brushes on the whole track.", "Bob Drummer plays brushes on the whole of “Love”", track="love"),
        claim("Some said the record led to a school of two-voice playing.", "the date led to a whole school of duo playing", "writer-1990"),
    ], [{"ids": [0, 1], "point": "The record has no piano."}], CATALOGUE, {})
    src = {sid: {"short": f"{s['author'].split()[-1]} {s['year']}", "cite": s["title"], "url": s["url"], "author": s["author"], "title": s["title"],
                 "venue": s["in"], "year": s["year"], "kind": s["kind"], "stance": s["stance"]} for sid, s in CATALOGUE.items()}
    return {"version": pack.VERSION, "record": "quiet-hours", "reader": "test/reader", "facts": FACTS, "featured": "love", "sources": src, "claims": claims}


GOOD = ("Ann Tester recorded Quiet Hours in May 1961 with no piano. Carl Critic wrote that it was “the first record on which "
        "Tester leaves the piano out, and the drums take its place.” On “Love”, Bob Drummer plays brushes from start to end.")


def problems(text, limit=None):
    return [(p["kind"], p["what"]) for p in textcheck.check(text, a_pack(), limit)["problems"]]


def test_a_text_from_the_pack_passes():
    res = textcheck.check(GOOD, a_pack(), 500)
    assert res["ok"] and res["problems"] == []
    assert [l["source"] for l in res["lifts"]] == ["critic-1961"]


def test_a_name_or_a_number_from_memory_fails():
    assert problems("Miles Davis heard the record in Paris.") == [("name", "Miles"), ("name", "Davis"), ("name", "Paris")]
    assert problems("Tester made it in 1961 and again in 1964, in 3 takes.") == [("number", "1964"), ("number", "3")]
    assert problems("Tester hired four players.") == [("number", "4")]
    assert problems("Reviewers heard no piano. Critics agreed. Bird did not.") == [("name", "Bird")]   # an ordinary word may open a sentence
    assert problems("It was the sound of the 1960s.") == []                                            # 1961 is in the pack
    assert problems("It was the sound of the 1940s.") == [("number", "1940")]
    assert problems("Tester's tone is dry. Drummer’s brushes are soft.") == []


def test_words_in_quotation_marks_must_be_verbatim():
    assert problems("Critic wrote that “the drums replace the piano on this date, plainly”.")[0][0] == "quote"
    assert problems("On “Love” the drums are soft, and on “Night Walk” they are loud.") == []          # titles
    assert problems("Critic called it “a piano-less wonder”.")[0][0] == "quote"


def test_style_and_citations_fail():
    kinds = [k for k, _ in problems("Quiet Hours is a masterpiece. Was it new? It is not just a record but a statement (Critic 1961, p. 4).")]
    assert kinds.count("style") == 3 and "citation" in kinds
    # Teleology passes only when a quote of the pack says it.
    assert problems("The date led to a school of duo playing, a writer said.") == []
    assert [w for _, w in problems("The date paved the way for later duos.")] == ["teleology: “paved the way” (no quote of the pack says it)"]
    # Praise inside a verbatim quote is the critic's own.
    p = a_pack()
    p["claims"][0]["support"][0]["quote"] = "It is a masterpiece of restraint, and the drums take the piano's place."
    assert textcheck.check("Critic wrote: “It is a masterpiece of restraint, and the drums take the piano's place.”", p)["ok"]


def test_style_words_in_their_plain_sense_pass():
    assert problems("Drummer plays in short bursts. Little changes after that. The cymbal resonates.") == []
    assert problems("The melody moves in short, sharp phrases.") == []
    assert [w for _, w in problems("Drummer stops. In short, Tester plays alone.")] == ["summing: “In short,”"]


def test_the_word_limit_and_a_title_with_a_mark():
    assert problems("Tester plays. " * 30, limit=20)[0] == ("limit", "60 words; the limit is 20")
    p = a_pack()
    p["facts"] = FACTS | {"title": "Quiet Hours!"}
    assert textcheck.check("Tester made Quiet Hours! in May.", p)["ok"]
    assert not textcheck.check("Tester made it in May!", p)["ok"]


# ---------------- the writer ----------------


def fake_chat(replies, seen):
    def chat(model_id, messages, **kw):
        seen.append({"model": model_id, "messages": messages, "kw": kw})
        return {"message": {"content": json.dumps(replies[len(seen) - 1])}, "finish": "stop", "cost": 0.01,
                "usage": {"prompt_tokens": 1000, "completion_tokens": 300, "completion_tokens_details": {"reasoning_tokens": 120}}}
    return chat


def test_a_failed_text_gets_one_more_call(tmp_path):
    seen, book = [], tmp_path / "ledger.jsonl"
    bad = {"text": "Miles Davis loved this masterpiece.", "used": ["c1"]}
    out = write.write_one(a_pack(), "essay", writer="test/writer", ledger=book, chat=fake_chat([bad, {"text": GOOD, "used": ["c1", "c9"]}], seen),
                          mark={"round": 3})
    assert out["ok"] and out["attempts"] == 2 and out["text"] == GOOD and out["used"] == ["c1"]         # c9 is no claim of the pack
    assert [p["kind"] for p in out["first_problems"]] == ["name", "name", "style"]
    assert "Miles" in seen[1]["messages"][-1]["content"] and seen[1]["messages"][-2]["role"] == "assistant"
    assert [s["short"] for s in out["foot"]] == ["Carl Critic 1961", "Wendy Writer 1990"]                          # the sources whose words it saw
    assert write.short_name("porter-2023-lovesupreme7", {"short": "porter-2023-lovesupreme7"}) == "Porter 2023"
    assert "has a text of its own" in seen[0]["messages"][1]["content"]                                 # the essay leaves the featured track alone
    rows = ledger.rows(book)
    assert [(r["what"], r["attempt"], r["round"], r["in"], r["out"], r["reasoning"]) for r in rows] == [("essay", 1, 3, 1000, 300, 120), ("essay", 2, 3, 1000, 300, 120)]
    assert ledger.total(rows)["all"] == {"calls": 2, "in": 2000, "out": 600, "reasoning": 240, "usd": 0.02}


def test_a_text_that_fails_twice_is_reported_not_hidden():
    seen = []
    bad = {"text": "Miles Davis loved it.", "used": []}
    out = write.write_one(a_pack(), "essay", writer="test/writer", chat=fake_chat([bad, bad], seen))
    assert not out["ok"] and out["attempts"] == 2 and out["text"] == "Miles Davis loved it." and out["problems"]


def test_notes_keep_only_the_ones_that_pass():
    seen = []
    reply = {"notes": [{"where": "whole track", "text": "Bob Drummer plays brushes on the whole track.", "used": ["c2"]},
                       {"where": "the end", "text": "Elvin Jones would have played it louder.", "used": []}]}
    out = write.write_one(a_pack(), "notes", "love", writer="test/writer", chat=fake_chat([reply, reply], seen))
    assert [n["where"] for n in out["notes"]] == ["whole track"] and len(out["failed"]) == 1 and not out["ok"]
    assert "“Love”" in seen[0]["messages"][1]["content"]
    # An empty list is a good answer: one call, no note.
    seen = []
    out = write.write_one(a_pack(), "notes", "love", writer="test/writer", chat=fake_chat([{"notes": []}], seen))
    assert out["ok"] and out["notes"] == [] and len(seen) == 1


SECTIONS = [
    {"start": 0.0, "kind": "intro", "lead": "drums", "pulse": "free", "change": [], "what": "Brushes on the drums, alone and soft."},
    {"start": 26.4, "kind": "theme", "lead": "tenor saxophone", "pulse": "steady", "change": ["theme", "pulse"], "what": "The tenor saxophone plays the melody over a steady pulse."},
    {"start": 201.0, "kind": "collective", "lead": "band", "change": ["density"], "what": "The drums play louder and denser."},
]


def heard(notes):
    seen = []
    out = write.write_one(a_pack(), "notes", "love", writer="test/writer", chat=fake_chat([{"notes": notes}] * 2, seen), sections=SECTIONS)
    return out, seen


def test_a_note_takes_its_time_from_the_section_map():
    out, seen = heard([
        {"t": "0:00", "reason": "source", "where": "the opening", "text": "Bob Drummer opens alone with brushes, soft.", "used": ["c3"]},
        {"t": "0:26", "reason": "form", "where": "the melody", "text": "At 0:26 the tenor saxophone plays the melody and a steady pulse sets in.", "used": []},
    ])
    assert out["ok"] and [(n["clock"], n["t"], n["reason"], n["section"]) for n in out["notes"]] == [("0:00", 0.0, "source", 0), ("0:26", 26.4, "form", 1)]
    prompt = seen[0]["messages"][1]["content"]
    assert "[0:26] theme; tenor saxophone leads; pulse steady; new: theme, pulse. THE FORM TURNS HERE." in prompt
    assert "[3:21] collective; band leads; new: density. The drums" in prompt                          # louder is no turn of the form
    assert write.turns(SECTIONS) == [True, True, False]


def test_what_turns_the_form():
    kinds = [("intro", []), ("theme", ["theme"]), ("solo", ["lead"]), ("solo", ["lead"]), ("collective", ["lead", "entry"]),
             ("theme", ["theme", "entry"]), ("ending", ["exit", "loudness"])]
    sections = [{"start": float(i * 60), "kind": k, "change": c} for i, (k, c) in enumerate(kinds)]
    # The opening, the theme, the first solo, the theme again. Not the second solo, the collective part or the fade.
    assert write.turns(sections) == [True, True, True, False, False, True, False]


def test_two_notes_from_the_audio_alone_at_most():
    sections = SECTIONS + [{"start": 300.0, "kind": "theme", "lead": "tenor saxophone", "change": ["theme"], "what": "The tenor saxophone plays the melody again."}]
    notes = [{"t": t, "reason": "form", "where": "x", "text": "The tenor saxophone plays the melody.", "used": []} for t in ("0:00", "0:26", "5:00")]
    seen = []
    out = write.write_one(a_pack(), "notes", "love", writer="test/writer", chat=fake_chat([{"notes": notes}] * 2, seen), sections=sections)
    assert [n["clock"] for n in out["notes"]] == ["0:00", "0:26"] and len(out["failed"]) == 1 and len(seen) == 2
    assert "2 such notes at most" in seen[0]["messages"][1]["content"]


def test_a_note_with_no_reason_to_exist_fails():
    out, _ = heard([
        {"t": "3:21", "reason": "form", "where": "louder", "text": "The drums play louder and denser.", "used": []},              # nothing turns there
        {"t": "1:10", "reason": "source", "where": "somewhere", "text": "Bob Drummer plays brushes.", "used": ["c3"]},            # no such time
        {"t": "0:26", "reason": "source", "where": "the melody", "text": "The tenor saxophone plays the melody.", "used": ["c1"]},  # c1 is about the record
        {"t": "0:26", "reason": "form", "where": "the melody", "text": "At 0:41 the tenor saxophone plays the melody.", "used": []},  # 0:41 is in no map
    ])
    assert out["notes"] == [] and not out["ok"]
    assert [[p["kind"] for p in f["problems"]] for f in out["failed"]] == [["reason"], ["time"], ["reason"], ["number"]]


def test_a_track_with_a_map_and_no_claim_still_gets_its_notes():
    calls = []

    def chat(model_id, messages, **kw):
        calls.append(messages[1]["content"])
        return {"message": {"content": json.dumps({"text": GOOD, "used": ["c1"], "notes": []})}, "finish": "stop", "cost": 0.01,
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    out = write.write_record(a_pack(), writer="test/writer", chat=chat, log=lambda *_: None, only=["notes"],
                             hearing={"night-walk": {"sections": SECTIONS}})
    assert list(out["notes"]) == ["love", "night-walk"]
    assert "The section map" in calls[0] + calls[1] and sum("The section map" in c for c in calls) == 1   # Love has no map: the plain task


def test_the_writer_sees_weights_and_lift_marks():
    text = write.view(a_pack(), "essay")
    assert "c1 [weight 2; record; sound; fact] The record has no piano." in text
    assert "LIFT Carl Critic, 1961 (review, press): “It is the first record" in text
    assert "Claims about this track" in write.view(a_pack(), "notes", "love")


def test_write_record_calls_once_per_text():
    calls = []

    def chat(model_id, messages, **kw):
        calls.append(messages[1]["content"])
        return {"message": {"content": json.dumps({"text": GOOD, "used": ["c1"], "notes": []})}, "finish": "stop", "cost": 0.01,
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    out = write.write_record(a_pack(), writer="test/writer", chat=chat, log=lambda *_: None)
    assert out["essay"]["ok"] and out["featured"]["track"] == "love" and list(out["notes"]) == ["love"]
    assert len(calls) == 3                                               # the essay, the featured track, the notes of Love; Night Walk has no claim
    # The notes of the featured track come last and see its text: a note must not say it again.
    assert "Its text already exists" in calls[2] and GOOD in calls[2] and "Its text already exists" not in calls[0] + calls[1]


# ---------------- the ledger and the shared call ----------------


def test_reply_json_and_tokens():
    assert ledger.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert ledger.parse_json('Here it is: {"a": [1, 2]} done') == {"a": [1, 2]}
    with pytest.raises(ledger.ReplyError):
        ledger.parse_json("no object here")
    assert model.tokens({"prompt_tokens": 5, "completion_tokens": 9, "completion_tokens_details": {"reasoning_tokens": 7}}) == {"in": 5, "out": 9, "reasoning": 7, "cached": 0}
    assert model.tokens({}) == {"in": 0, "out": 0, "reasoning": 0, "cached": 0}


def test_a_failed_call_still_writes_a_ledger_line(tmp_path):
    def broken(*a, **k):
        raise model.ModelError("OpenRouter 500: down")

    with pytest.raises(model.ModelError):
        ledger.call("test/writer", [], ledger=tmp_path / "l.jsonl", what="essay", chat=broken)
    row = ledger.rows(tmp_path / "l.jsonl")[0]
    assert row["usd"] == 0.0 and "500" in row["error"]

    def cut(*a, **k):
        return {"message": {"content": '{"text": "half'}, "finish": "length", "cost": 0.5, "usage": {"prompt_tokens": 1, "completion_tokens": 2}}

    with pytest.raises(ledger.ReplyError):
        ledger.call("test/writer", [], ledger=tmp_path / "l.jsonl", what="essay", chat=cut)
    assert ledger.rows(tmp_path / "l.jsonl")[1]["usd"] == 0.5                 # a cut reply is paid for and counted


def test_the_shared_call_has_no_output_cap(monkeypatch):
    sent = {}

    def post(body, timeout):
        sent.update(body=body, timeout=timeout)
        return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "usage": {"cost": 0.1}}

    monkeypatch.setattr(model, "_post", post)
    model.chat("some/model", [], timeout=600, json_reply=True)
    assert sent["timeout"] == 600 and sent["body"]["response_format"] == {"type": "json_object"}
    assert not [k for k in sent["body"] if "max" in k]                        # standing rule 34
    model.chat("some/model", [])
    assert sent["timeout"] == model.TIMEOUT and "response_format" not in sent["body"]
