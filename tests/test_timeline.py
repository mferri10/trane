import json
from pathlib import Path

import pytest

from trane import content


def test_records_defaults():
    records = {r["id"]: r for r in content.load_records()}
    delta = records["delta"]
    assert delta["question"] == "" and delta["links"] == [] and delta["album"] is None
    assert records["alpha"]["also_hear"] == [{"id": "gamma", "why": ""}]


def test_missing_records_and_eras_files_are_empty(library):
    (library / "content" / "records.yaml").unlink()
    (library / "content" / "eras.yaml").unlink()
    assert content.load_records() == [] and content.load_eras() == []
    assert content.timeline() == {"records": [], "eras": []}


def test_intro(library, client):
    assert client.get("/content/text/intro.json").json() == {"id": "intro", "kind": "intro", "title": "Before the first record", "body": ""}
    (library / "content" / "intro.md").write_text("Before the first record.\n")
    assert client.get("/content/text/intro.json").json()["body"] == "Before the first record.\n"


def test_norm_and_matches():
    assert content.norm("Café__Déjà-vu") == "cafe deja vu"
    r = {"match": ["coltrane", "birdland|crescent"]}
    assert content.matches(r, "John_Coltrane__1964__Crescent")
    assert not content.matches(r, "John_Coltrane__1959__Giant_Steps")
    assert not content.matches({"match": []}, "anything")


def test_avant_record_makes_album_a_companion(library):
    beta = (library / "content" / "albums" / "beta.yaml")
    beta.write_text(beta.read_text().replace("companion: true\n", ""))
    assert content.load_albums()["beta"]["companion"] is True
    assert content.load_albums()["alpha"]["companion"] is False


def test_album_status_defaults_to_draft():
    assert content.load_albums()["alpha"]["status"] == "draft"


def test_records_index():
    rows = [(r["id"], r["year"], r["state"], r["cousin"], r["folder"]) for r in content.records_index()]
    assert rows == [
        ("gamma", 1958, "owned", None, "Other__Folder"),
        ("alpha", 1960, "draft", "beta", "Tester__1960__Alpha"),
        ("delta", 1962, "not_owned", None, None),
        ("beta", 1964, "draft", "alpha", None),
    ]


def test_timeline(client):
    body = client.get("/content/timeline.json").json()
    assert [(r["id"], r["year"], r["state"], r["cousin"]) for r in body["records"]] == [
        ("gamma", 1958, "owned", None), ("alpha", 1960, "draft", "beta"), ("delta", 1962, "not_owned", None), ("beta", 1964, "draft", "alpha")]
    # One line per record: no texts, no refs, no folder, no heard mark.
    assert set(body["records"][1]) == set(content.TIMELINE_RECORD)
    assert [e["id"] for e in body["eras"]] == ["early", "late"]
    assert body["eras"][1]["to"] is None and set(body["eras"][1]) == set(content.TIMELINE_ERA)


def test_stop_of_puts_a_record_on_the_stop(library, client):
    records = library / "content" / "records.yaml"
    records.write_text(records.read_text().replace("role: also,", "role: also, stop_of: alpha,"))
    others = {r["id"]: r["others"] for r in client.get("/content/timeline.json").json()["records"]}
    assert others == {"gamma": [], "alpha": ["gamma"], "delta": [], "beta": []}


def test_timeline_checked_state(library, client):
    alpha = library / "content" / "albums" / "alpha.yaml"
    alpha.write_text(alpha.read_text().replace("dir:", "status: checked\ndir:"))
    states = {r["id"]: r["state"] for r in client.get("/content/timeline.json").json()["records"]}
    assert states["alpha"] == "checked"


def test_same_year_sorts_classic_first(library):
    (library / "content" / "records.yaml").write_text(
        "- {id: z, title: Z, artist: A, year: 1960, role: also, match: [z]}\n"
        "- {id: y, title: Y, artist: A, year: 1960, role: avant, cousin_of: x, match: [y]}\n"
        "- {id: x, title: X, artist: A, year: 1960, role: classic, match: [x]}\n"
    )
    assert [r["id"] for r in content.timeline()["records"]] == ["x", "y", "z"]


def test_album_carries_its_record_id(library):
    records = library / "content" / "records.yaml"
    records.write_text(records.read_text().replace("{id: alpha,", "{id: alpha-rec,").replace("cousin_of: alpha,", "cousin_of: alpha-rec,"))
    albums = content.load_albums()
    assert albums["alpha"]["record"] == "alpha-rec"
    assert albums["beta"]["record"] == "beta"


def test_heard_marks_the_album_record(client):
    assert client.get("/api/trace").json()["records"] == {}
    r = client.post("/api/heard/alpha")
    assert r.status_code == 200 and r.json()["record"] == "alpha"
    assert client.get("/api/trace").json()["records"] == {"alpha": r.json()["heard"]}


def test_heard_keeps_the_first_date(library):
    content.mark_heard("alpha", "2026-01-01")
    content.mark_heard("alpha", "2026-02-02")
    assert content.load_trace() == {"records": {"alpha": "2026-01-01"}, "tracks": {}}


def test_heard_unknown_album_404(client):
    assert client.post("/api/heard/nope").status_code == 404


def test_old_flat_trace_loads_as_records(library):
    content.TRACE.parent.mkdir(parents=True, exist_ok=True)
    content.TRACE.write_text('{"alpha": "2026-01-01"}')
    assert content.load_trace() == {"records": {"alpha": "2026-01-01"}, "tracks": {}}
    content.mark_heard("beta", "2026-03-03", "beta/only")
    assert json.loads(content.TRACE.read_text()) == {"records": {"alpha": "2026-01-01", "beta": "2026-03-03"}, "tracks": {"beta/only": "2026-03-03"}}


def test_heard_track_marks_track_and_record(client):
    r = client.post("/api/heard/alpha/custom")
    assert r.status_code == 200
    body = r.json()
    assert body["record"] == "alpha" and body["track"] == "alpha/custom" and body["trackHeard"] == body["heard"]
    client.post("/api/heard/alpha/custom")
    assert client.get("/api/trace").json() == {"records": {"alpha": body["heard"]}, "tracks": {"alpha/custom": body["heard"]}}


def test_heard_track_keeps_the_first_date(library):
    content.mark_heard("alpha", "2026-01-01", "alpha/side-one")
    content.mark_heard("alpha", "2026-02-02", "alpha/side-one")
    content.mark_heard("alpha", "2026-02-02", "alpha/custom")
    assert content.load_trace() == {"records": {"alpha": "2026-01-01"}, "tracks": {"alpha/side-one": "2026-01-01", "alpha/custom": "2026-02-02"}}


@pytest.mark.parametrize("path", ["/api/heard/nope/x", "/api/heard/alpha/nope"])
def test_heard_track_unknown_404(client, path):
    assert client.post(path).status_code == 404
    assert client.get("/api/trace").json() == {"records": {}, "tracks": {}}


SOURCES = {
    "levy": {"id": "levy", "author": "Aidan Levy", "year": 2022, "url": "", "title": "Colossus", "in": "", "kind": "book"},
    "holley": {"id": "holley", "author": "Eugene Holley Jr.", "year": 2023, "url": "", "title": "Q&A", "in": "", "kind": "interview"},
    "soc": {"id": "soc", "author": "The Gunther Schuller Society", "year": None, "url": "", "title": "Pedagogy", "in": "", "kind": "web"},
    "baraka": {"id": "baraka", "author": "Amiri Baraka (LeRoi Jones)", "year": 1963, "url": "", "title": "Blues People", "in": "", "kind": "book"},
    "givan-a": {"id": "givan-a", "author": "Benjamin Givan", "year": 2014, "url": "https://doi.org/x", "title": "Challenge", "in": "", "kind": "article"},
    "givan-b": {"id": "givan-b", "author": "Benjamin Givan", "year": 2014, "url": "https://doi.org/x", "title": "Challenge (full)", "in": "", "kind": "article"},
    "dorham": {"id": "dorham", "author": "Kenny Dorham", "year": 1965, "url": "https://ayler/r", "title": "Two Views", "in": "", "kind": "review"},
    "mathieu": {"id": "mathieu", "author": "Bill Mathieu", "year": 1965, "url": "https://ayler/r", "title": "Two Views", "in": "", "kind": "review"},
}


def test_cited_reads_author_date_and_skips_dates():
    text = "Worktime (December 1955) (Levy 2022, ch. 16; Gleason 1957). Again (Levy 2022, p. 3) (p. 90) (Gunther Schuller Society, n.d.)"
    assert content.cited(text) == [("Levy", 2022), ("Gleason", 1957), ("Gunther Schuller Society", None)]


def test_resolve_cites():
    text = "(Holley 2023) (Baraka 1963) (Givan 2014) (Dorham 1965; Mathieu 1965) (Gunther Schuller Society, n.d.) (Nobody 1999)"
    ids, missing = content.resolve_cites([text, "(Levy 2022)"], SOURCES)
    # One work stored twice (same author and url) counts once; two reviewers on one page count twice.
    assert ids == ["holley", "baraka", "givan-a", "dorham", "mathieu", "soc", "levy"]
    assert missing == ["Nobody 1999"]


def test_stop_carries_references(library, client):
    (library / "content" / "sources.yaml").write_text(
        "- {id: levy, author: Aidan Levy, title: Colossus, year: 2022, kind: book}\n"
        "- {id: jost, author: Ekkehard Jost, title: Free Jazz, year: 1974, kind: book, url: 'https://x.org'}\n"
        "- {id: unused, author: No One, title: Unused, year: 2000, kind: book}\n")
    records = library / "content" / "records.yaml"
    records.write_text(records.read_text().replace("also_hear: [gamma]}", "also_hear: [gamma], history: 'A day (Levy 2022, ch. 1).', essay: 'Jost (Jost 1974, p. 3).'}"))
    body = client.get("/content/stop/alpha.json").json()
    alpha = body["classic"]
    assert alpha["refs"] == ["levy"] and alpha["essay_refs"] == ["jost"] and alpha["pairing"] is None
    assert body["sources"] == {"jost": {"cite": "Ekkehard Jost, *Free Jazz*, 1974", "href": "https://x.org"},
                               "levy": {"cite": "Aidan Levy, *Colossus*, 2022", "href": ""}}
    assert "refs" not in client.get("/content/timeline.json").json()["records"][0]


@pytest.mark.parametrize("line, want", [
    ("June 22, 1956 · Van Gelder Studio, Hackensack NJ · Prestige", "1956-06-22"),
    ("October 9, October 15 and December 7, 1956 · Reeves Sound Studios", "1956-10-09"),
    ("21, 24 and 26 October 1960 · Atlantic Studios, New York", "1960-10-21"),
    ("14 and 19 February 1969 · RCA Studios, New York", "1969-02-14"),
    ("11 October 1939 · RCA Victor studios, New York · Bluebird 78s; 20 January 1956 · Webster Hall", "1939-10-11"),
    ("November 8, 1970 · the home studio; Isis and Osiris July 4, 1970 · the Village Gate", "1970-07-04"),
    ("11 February (Levy 2022, ch. 20) or 27 February 1958 (jazzdisco.org n.d.) for the standards, 7 March 1958", "1958-02-11"),
    ("Summer 1969 (jazzdiscography.com 2007; Taylor 2000) · basement of the Parkway Community Center", "1969-06-01"),
    ("March 6, 1940 to January 21, 1942 · Chicago, Hollywood and New York · Victor", "1940-03-06"),
    ("May 4 and 5, December 2, 1959 · Atlantic Studios", "1959-05-04"),
    ("March 1–2, 2025 · Fish Factory Studios, London · OTOROKU (released May 2026)", "2025-03-01"),
    ("Van Gelder Studio", None),
    ("", None),
    (None, None),
])
def test_first_session(line, want):
    assert content.first_session(line) == want


def test_first_session_reads_every_real_album():
    """Every album in the repo's content gets a first session within two years before its record year (trane-a71)."""
    folder = Path(__file__).resolve().parent.parent / "content" / "albums"
    for path in sorted(folder.glob("*.yaml")):
        album = content.parse_yaml(path.read_text())
        got = content.first_session(album.get("recorded"))
        assert got, path.name
        assert album["year"] - 2 <= int(got[:4]) <= album["year"], (path.name, got)


def test_timeline_carries_recorded_on(library):
    recs = {r["id"]: r for r in content.timeline()["records"]}
    assert all("recorded_on" in r for r in recs.values())
    assert recs["delta"]["recorded_on"] is None
