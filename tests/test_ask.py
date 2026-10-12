import asyncio
import json
import time

import pytest

from trane import content, server, sources
from trane.ask import agent, context, index, model

BOOK = "[page 10]\n" + " ".join(f"w{i}" for i in range(300)) + "\n[page 11]\nRollins builds the whole solo from the theme itself, " \
    "a fragment turned over and over.\n" + " ".join(f"x{i}" for i in range(400))
REVIEW = "A short review. The trio plays as one breathing unit, without a fixed beat. " + "filler " * 60


@pytest.fixture
def lit(library):
    d = sources.SOURCES
    d.mkdir(parents=True)
    (d / "levy-2022-book.txt").write_text(BOOK)
    (d / "mag-1965-review.txt").write_text(REVIEW)
    (d / "mag-1965-review.json").write_text(json.dumps({"url": "https://example.org/review"}))
    (content.CONTENT / "sources.yaml").write_text(
        "- {id: levy-2022-book, kind: book, author: Aaron Levy, title: A Book, year: 2022, url: 'https://example.org/book'}\n")
    (content.CONTENT / "literature").mkdir()
    (content.CONTENT / "literature" / "alpha.yaml").write_text(
        "- {id: ex1, source: levy-2022-book, page: p. 11, quote: 'builds the whole solo from the theme', why: Theme, track: side-one, t: 5}\n")
    index.build(log=lambda m: None)
    return library


def test_chunk_keeps_pages_and_overlap():
    cs = index.chunk(BOOK)
    assert [c["n"] for c in cs] == [0, 1]
    assert cs[0]["page_from"] == 10 and cs[0]["page_to"] == 11
    # 50 words of overlap: the second chunk starts inside the first.
    assert cs[0]["text"].split()[-50:] == cs[1]["text"].split()[:50]
    assert index.chunk("no marks here")[0]["page_from"] is None
    assert len(index.chunk("one")) == 1


def test_build_is_incremental(lit):
    again = index.build(log=lambda m: None)
    assert again["added"] == 0 and again["kept"] == 2
    (sources.SOURCES / "mag-1965-review.txt").unlink()
    assert index.stale()
    assert index.build(log=lambda m: None)["dropped"] == 1


def test_search_and_query_syntax(lit):
    db = index.connect()
    hits = index.search(db, "theme fragment", 3)
    assert hits[0]["source"] == "levy-2022-book"
    assert index.search(db, 'the AND OR "" * ( ) :') == []
    assert index.match_query('"whole solo" the theme') == '"whole solo" OR "theme"'
    assert index.pages(hits[0]) in ("pp. 10–11", "p. 11")


def test_source_info_without_catalogue_record(lit):
    info = index.source_info("mag-1965-review")
    assert info["cite"] == "mag-1965-review" and info["href"] == "https://example.org/review"
    assert index.source_info("levy-2022-book")["short"] == "Levy 2022"


def seen_all(db, ids=("levy-2022-book#0", "levy-2022-book#1", "mag-1965-review#0")):
    s = agent.Seen()
    s.chunks.update(ids)
    return s


def test_check_keeps_verified_quotes_and_drops_the_rest(lit):
    db = index.connect()
    raw = ("Levy says Rollins [[q levy-2022-book#0 | builds the whole solo from the theme itself]]. "
           "He also says [[q levy-2022-book#0 | Rollins invented the blues]]. "
           "A review hears [[q mag-1965-review | one breathing unit]].")
    out = agent.check(raw, db, seen_all(db), content.load_sources())
    text = " ".join(out["paragraphs"])
    assert "“builds the whole solo from the theme itself” [1]" in text
    assert "invented" not in text
    assert "“one breathing unit” [2]" in text
    assert (out["kept"], out["dropped"], out["sentences_dropped"]) == (2, 1, 1)
    assert out["citations"][0]["cite"].startswith("Aaron Levy") and out["citations"][0]["pages"]


def test_check_needs_a_seen_source_and_a_short_quote(lit):
    db = index.connect()
    unseen = agent.Seen()
    out = agent.check("X [[q levy-2022-book#0 | builds the whole solo from the theme]].", db, unseen, {})
    assert out["kept"] == 0
    long = " ".join(f"w{i}" for i in range(60))
    out = agent.check(f"X [[q levy-2022-book#0 | {long}]].", db, seen_all(db), {})
    assert out["kept"] == 0


def test_check_wrong_chunk_id_in_a_seen_source_finds_the_right_page(lit):
    db = index.connect()
    s = agent.Seen()
    s.sources.add("levy-2022-book")
    out = agent.check("Levy: [[q levy-2022-book#7 | a fragment turned over and over]].", db, s, {})
    assert out["kept"] == 1 and out["citations"][0]["pages"]


def test_check_times(lit):
    db = index.connect()
    s = agent.Seen()
    s.point("alpha/side-one", 50)
    s.windows["alpha/side-one"] = [(100, 130)]
    raw = ("The note sits at [[t alpha/side-one 50.8]]. The digest shows it at [[t alpha/side-one 120]]. "
           "Something at [[t alpha/side-one 70]]. Unknown [[t alpha/nope 50]].")
    out = agent.check(raw, db, s, {})
    text = " ".join(out["paragraphs"])
    assert "[▸](#/album/alpha/side-one?t=50.8)" in text and "?t=120)" in text
    assert "Something" not in text and "Unknown" not in text
    assert out["kept"] == 2 and out["dropped"] == 2


def test_check_caps_words_and_names_bare_ids(lit):
    db = index.connect()
    s = seen_all(db)
    raw = "See levy-2022-book#1 for [[q levy-2022-book#0 | builds the whole solo]]. " + "More words here. " * 200
    out = agent.check(raw, db, s, content.load_sources())
    assert out["paragraphs"][0].startswith("See Levy 2022 for")
    assert sum(len(p.split()) for p in out["paragraphs"]) <= agent.ANSWER_WORDS


def scripted(*replies, cost=0.001):
    """A fake chat: each reply is a message dict, or (message, finish)."""
    calls = []

    def chat(model_id, messages, tools, tool_choice):
        calls.append({"tool_choice": tool_choice, "n": len(messages)})
        r = replies[min(len(calls) - 1, len(replies) - 1)]
        msg, finish = r if isinstance(r, tuple) else (r, "stop")
        return {"message": msg, "finish": finish, "usage": {"prompt_tokens": 100, "completion_tokens": 50}, "cost": cost}

    chat.calls = calls
    return chat


def call(name, args, i="c1"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": i, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def go(question, chat, ctx=None, **kw):
    events = []
    rec = asyncio.run(agent.run(question, ctx or {}, events.append, "fake/model", chat=chat, **kw))
    return rec, events


def test_run_grounded_answer(lit):
    chat = scripted(call("search", {"query": "theme solo"}),
                    {"role": "assistant", "content": "Levy: [[q levy-2022-book#0 | builds the whole solo from the theme]]."})
    rec, events = go("What does Levy say?", chat)
    assert [e["type"] for e in events] == ["step", "answer"]
    assert events[0] == {"type": "step", "tool": "search", "arg": "theme solo", "ok": True}
    ans = events[-1]
    assert ans["grounded"] and ans["citations"][0]["source"] == "levy-2022-book"
    logged = json.loads(agent.LOG.read_text().splitlines()[-1])
    assert logged["kept"] == 1 and logged["cost"] == pytest.approx(0.002)


def test_run_without_checked_citation_says_so(lit):
    chat = scripted({"role": "assistant", "content": "Rollins was born in 1930 [[q levy-2022-book#0 | born in 1930]]."})
    _, events = go("When was Rollins born? theme", chat)
    ans = events[-1]
    assert not ans["grounded"]
    assert ans["paragraphs"][0] == "The literature on this machine does not answer this."
    assert ans["citations"] and ans["citations"][0]["source"] == "levy-2022-book"


def test_run_bad_tool_args_come_back_as_errors(lit):
    chat = scripted(call("notes", {"album": "Alpha", "track": "x"}), call("nope", {}),
                    {"role": "assistant", "content": "No answer here."})
    _, events = go("q", chat)
    assert [e["ok"] for e in events if e["type"] == "step"] == [False, False]


def test_run_cut_off_fails_loudly(lit):
    _, events = go("q", scripted(({"role": "assistant", "content": "half an ans"}, "length")))
    assert events[-1]["type"] == "error" and "cut off" in events[-1]["message"]


def test_run_cost_cap(lit):
    _, events = go("q", scripted(call("search", {"query": "x"}), cost=agent.USD_CAP + 0.01))
    assert events[-1]["type"] == "error" and "cost cap" in events[-1]["message"]


def test_run_last_step_asks_for_the_answer(lit):
    chat = scripted(call("search", {"query": "theme"}))
    _, events = go("q", chat)
    assert len(chat.calls) == agent.MAX_STEPS
    assert chat.calls[-1]["tool_choice"] == "none"
    assert events[-1]["type"] == "error" and "step limit" in events[-1]["message"]


def test_run_wall_clock(lit):
    def slow(*a):
        time.sleep(0.3)
        return {"message": {"role": "assistant", "content": "late"}, "finish": "stop", "usage": {}, "cost": 0}

    _, events = go("q", slow, wall_s=0.1)
    assert events[-1]["type"] == "error" and "within" in events[-1]["message"]


def test_tools_record_what_was_seen(lit):
    db, s, cat = index.connect(), agent.Seen(), content.load_sources()
    assert "levy-2022-book" in agent.run_tool(db, s, cat, "excerpts", {"album": "alpha"})
    assert s.time_ok("alpha/side-one", 5.5)
    out = agent.run_tool(db, s, cat, "notes", {"album": "alpha", "track": "side-one"})
    assert "note at 50" in out and s.time_ok("alpha/side-one", 30)
    assert "no evidence" in agent.run_tool(db, s, cat, "listen", {"album": "alpha", "track": "side-one", "start": 0, "end": 10})
    assert agent.run_tool(db, s, cat, "read", {"chunk_id": "nope#1"}).startswith("error")
    assert agent.run_tool(db, s, cat, "search", {"query": ""}).startswith("error")
    assert agent.run_tool(db, s, cat, "search", {"query": "x", "bogus": 1}).startswith("error")


def test_context_track_view():
    block = context.build({"route": "track", "album": "alpha", "track": "side-one",
                           "player": {"album": "alpha", "track": "side-one", "t": 52}})
    assert "album=alpha track=side-one" in block["text"]
    assert "Section here: Solo" in block["text"] and "Current note at 0:50: Late" in block["text"]
    assert block["subject"] == "Side One! at 0:52"
    assert context.build({"route": "album", "album": "nope"})["text"] == "No particular record is on screen."
    stop = context.build({"route": "stop", "stop": "alpha"})["text"]
    assert "avant: Beta" in stop


def test_model_cost_never_free(monkeypatch):
    assert model.cost("m", {"cost": 0.5}) == 0.5
    monkeypatch.setattr(model, "prices", lambda m: None)
    with pytest.raises(model.ModelError):
        model.cost("m", {"prompt_tokens": 10})


def test_api_ask_validation(client, library):
    assert client.post("/api/ask", json={"question": ""}).status_code == 400
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 400
    assert client.post("/api/ask", json={"question": "why?"}).status_code == 503
    assert client.get("/api/ask/nope").status_code == 404


def test_api_ask_streams_steps_and_answer(client, lit, monkeypatch):
    chat = scripted(call("search", {"query": "theme"}),
                    {"role": "assistant", "content": "Levy: [[q levy-2022-book#0 | builds the whole solo from the theme]]."})
    real = agent.run
    monkeypatch.setattr(server.ask_agent, "run", lambda q, ctx, emit, m: real(q, ctx, emit, m, chat=chat))
    with client:
        run = client.post("/api/ask", json={"question": "What does Levy say?", "context": {"route": "album", "album": "alpha"}}).json()["run"]
        body = client.get(f"/api/ask/{run}").text
    events = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: {\"")]
    assert [e["type"] for e in events] == ["step", "answer"]
    assert events[1]["grounded"] and events[1]["subject"] == "Alpha"
    assert "event: end" in body


def test_check_drops_tiny_quotes_and_unmarked_claims(lit):
    db = index.connect()
    s = seen_all(db)
    s.point("alpha/side-one", 50)
    s.here = 30
    raw = ("He [[q levy-2022-book#0 | builds]] it. "
           "Two short words [[q levy-2022-book#0 | the theme]] fail. "
           "Two long words [[q levy-2022-book#0 | whole solo]] fail too. "
           "Something happens at 2:30 in the solo. "
           "At 0:50 the note sits. "
           "You are at 0:30 now. "
           "Ratliff wrote that it was the best take. "
           "Coltrane plays fewer notes here. "
           "Levy [[q levy-2022-book#0 | builds the whole solo]] and says so.")
    text = " ".join(agent.check(raw, db, s, {})["paragraphs"])
    assert "builds]]" not in text and "He" not in text.split()[0:1]
    assert "Two short" not in text and "Two long" not in text
    assert "2:30" not in text and "Ratliff" not in text
    assert "At 0:50 the note sits." in text and "You are at 0:30 now." in text
    assert "fewer notes" in text and "and says so" in text


def test_fallback_keeps_a_refusal_but_not_a_leak(lit):
    _, ev = go("theme?", scripted({"role": "assistant", "content": "The sources here do not say what he ate."}))
    assert ev[-1]["paragraphs"][0] == "The sources here do not say what he ate."
    assert ev[-1]["paragraphs"][1].startswith("The closest place to read")
    _, ev = go("theme?", scripted({"role": "assistant", "content": "<tool_call>search<arg_key>query</arg_key></tool_call>"}))
    assert ev[-1]["paragraphs"][0] == "The literature on this machine does not answer this."
    _, ev = go("theme?", scripted({"role": "assistant", "content": "Rollins was a sailor."}))
    assert ev[-1]["paragraphs"][0] == "The literature on this machine does not answer this."
