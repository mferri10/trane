"""Whole issues of magazines as sources."""

import pytest

from trane.v2 import harvest, issues, store

BASE = "https://www.worldradiohistory.com/"


@pytest.mark.parametrize("path, title, year", [
    ("Archive-All-Music/DownBeat/60s/60/DB%201960-07-21.pdf", "Down Beat, 21 July 1960", 1960),
    ("Archive-All-Music/CODA/2002/CODA-2002-09-10.pdf", "Coda, September–October 2002", 2002),
    ("Archive-All-Music/CODA/1971/CODA%20MAY-JUNE%20VOL%2010%20NO%201.pdf", "Coda, May–June 1971", 1971),
    ("Archive-All-Music/CODA/1976/CODA%20JUN%201976%20ISS%20148.pdf", "Coda, June 1976", 1976),
    ("Archive-All-Audio/Archive-Audio/50s/Audio-1957-Feb-1.pdf", "Audio, February 1957", 1957),
    ("UK/Hi-Fi/Hi-Fi-045.pdf", "Hi-Fi+, issue 45", None),
])
def test_the_address_names_the_magazine_and_the_date(path, title, year):
    got = issues.of(BASE + path)
    assert (got["title"], got["year"]) == (title, year)


def test_another_page_is_no_issue():
    assert issues.of("https://example.org/DownBeat/1960-07-21.pdf") is None and issues.of("") is None
    assert issues.of(BASE + "Archive-DownBeat-Magazine.htm") is None


def test_a_harvest_gives_an_issue_no_author():
    page = {"url": BASE + "Archive-All-Music/DownBeat/60s/64/DB%201964-12-17.pdf"}
    bib = harvest.bibliography({"author": "D.DeM.", "title": "OUT TO LUNCH", "venue": "down oeor", "kind": "review"}, page, "D.DeM. OUT TO LUNCH down oeor")
    assert bib == {"author": "", "title": "Down Beat, 17 December 1964", "venue": "Down Beat", "year": 1964, "kind": "review"}


def test_mend_names_the_issue_once_and_keeps_what_it_was_found_through(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", tmp_path / "trane.sqlite")
    monkeypatch.setattr(issues.content, "load_sources", lambda: {"own": {}})
    with store.writer() as conn:
        for sid in ("found", "own"):
            store.upsert(conn, "sources", {"id": sid, "kind": "review", "author": "D.DeM.", "title": "OUT TO LUNCH", "venue": "down oeor", "year": None,
                                           "url": BASE + "Archive-All-Music/DownBeat/60s/64/DB%201964-12-17.pdf", "note": "NEW."})
        assert issues.mend(conn) == [("found", "Down Beat, 17 December 1964", 1964)] and issues.mend(conn) == []
        r = conn.execute("SELECT author, note FROM sources WHERE id = 'found'").fetchone()
    assert tuple(r) == ("", "NEW. A whole issue, found through: D.DeM., OUT TO LUNCH.")
