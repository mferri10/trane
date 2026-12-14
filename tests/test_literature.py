import io
import json
import zipfile

import pytest

from trane import check, content, sources

SOURCES = """\
- {id: schuller-1958, author: Gunther Schuller, title: Sonny Rollins and the Challenge of Thematic Improvisation,
   in: The Jazz Review, year: 1958, kind: article, url: "https://example.org/schuller"}
- {id: hodeir-book, author: André Hodeir, title: Jazz, year: 1956, kind: book}
"""

LITERATURE = """\
- id: motif
  source: schuller-1958
  page: p. 6
  quote: "the solo is built on a single motif"
  why: The critic hears one idea grow.
  track: side-one
  t: 40
  concepts: [chorus]
- id: whole
  source: hodeir-book
  quote: "A record is a document"
  why: The album as an object.
  url: "https://example.org/hodeir#p12"
"""

FILLER = " Other sentences follow." * 20
SCHULLER = "Here, at last, the solo\nis built on a single motif." + FILLER + "\n"


@pytest.fixture
def lit(library):
    (library / "content" / "sources.yaml").write_text(SOURCES)
    (library / "content" / "literature").mkdir()
    (library / "content" / "literature" / "alpha.yaml").write_text(LITERATURE)
    return library


def store(source_id, text):
    sources.store(source_id, text, {"url": "test"})


# ---------------- quote matching ----------------


@pytest.mark.parametrize(
    "quote",
    [
        "the solo is built on a single motif",
        "The Solo, is built — on a single motif!",
        "“the solo is built on a single motif”",
        "the solo ... a single motif",
        "the solo … single motif",
    ],
)
def test_find_matches_loosely(quote):
    assert sources.find(quote, SCHULLER) is not None


@pytest.mark.parametrize("quote", ["the solo is built on two motifs", "a single motif ... the solo", "nothing here"])
def test_find_rejects(quote):
    assert sources.find(quote, SCHULLER) is None


def test_find_joins_line_end_hyphens_and_accents():
    assert sources.find("thematic improvisation by André", "the- \nmatic improvi-\nsation by Andre") is not None


def test_find_joins_a_spaced_line_end_hyphen():
    assert sources.find("each chorus builds in intensity", "each chorus builds in inten -\nsity . Ko-Ko") is not None


def test_find_drops_soft_hyphens():
    text = "the recording, techni\u00adcally, is perfect, as im\u00ad\nprovised as ever"
    assert sources.find("the recording, technically, is perfect", text) is not None
    assert sources.find("as improvised as ever", text) is not None
    assert sources.find("techni\u00adcally, is perfect", text) is not None


@pytest.mark.parametrize("quote", ["The first chorus", "the first chorus"])
def test_find_folds_ligature_splits(quote):
    assert sources.find(quote, "Th e ﬁ rst chorus, then the fi nal one") is not None
    assert sources.find("the final one", "Th e ﬁ rst chorus, then the fi nal one") is not None


def test_find_folds_ligature_splits_beside_a_real_space():
    assert sources.find("Sufi poetry and the first chorus", "Suﬁ poetry and the ﬁ rst chorus") is not None
    assert sources.find("Sufi poetry", "Suﬁ poetry") is not None


def test_find_folds_the_same_on_both_sides():
    assert sources.find("for their support. The staff in the library", "for their support. Th e staff   in the\nlibrary") is not None


def test_find_ligature_fold_still_rejects():
    assert sources.find("the second chorus", "Th e ﬁ rst chorus") is None


def test_find_keeps_a_real_hyphen_at_a_line_end():
    assert sources.find("a major-key calypso theme", "Ghosts, a major-\nkey calypso theme, was") is not None


def test_html_text_drops_scripts_and_keeps_blocks():
    text = sources.html_text("<html><head><title>x</title></head><body><script>var a</script><p>One &amp; two</p><p>Three</p></body></html>")
    assert text == "One & two\n\nThree\n"


def test_epub_text_reads_chapters():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("OEBPS/ch1.xhtml", "<html><body><p>Chapter one text.</p></body></html>")
        z.writestr("OEBPS/ch2.xhtml", "<html><body><p>Chapter two text.</p></body></html>")
    text = sources.to_text(buf.getvalue(), "book.epub")
    assert "Chapter one text." in text and "Chapter two text." in text


def test_to_text_plain_and_html():
    assert sources.to_text(b"just words", "a.txt") == "just words"
    assert sources.to_text(b"<html><body><p>Hi</p></body></html>", "x") == "Hi\n"


def test_resolve_google_url_query_without_network():
    assert sources.resolve_google("/url?q=https://example.org/a&sa=U") == "https://example.org/a"
    assert sources.resolve_google("https://example.org/b") == "https://example.org/b"


def test_fetch_goes_through_oxylabs(monkeypatch):
    page = "<html><body><p>" + "word " * 200 + "</p></body></html>"
    calls = []
    monkeypatch.setattr(sources, "_oxylabs", lambda payload: calls.append(payload) or {"results": [{"content": page, "status_code": 200}]})
    data, how = sources.fetch("https://example.org/page")
    assert how == "oxylabs" and calls[0] == {"source": "universal", "url": "https://example.org/page"}
    assert data.decode() == page


def test_search_skips_unparsed_pages(monkeypatch):
    parsed = {"results": {"organic": [{"title": "T", "url": "https://example.org/x", "desc": "D"}]}}
    monkeypatch.setattr(sources, "_oxylabs", lambda payload: {"results": [{"content": ["odd"]}, {"content": "<html>"}, {"content": parsed}]})
    assert sources.search("q") == [{"title": "T", "url": "https://example.org/x", "desc": "D"}]


def test_fetch_falls_back_to_direct(monkeypatch):
    def refuse(payload):
        raise RuntimeError("Oxylabs 400")

    monkeypatch.setattr(sources, "_oxylabs", refuse)
    monkeypatch.setattr(sources, "_direct", lambda url, follow=True: (200, {}, b"direct body"))
    assert sources.fetch("https://example.org/page") == (b"direct body", "direct")


def test_env_reads_dotenv_without_quotes(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text('OXYLABS_USERNAME="user"\nOTHER=x\n')
    monkeypatch.setattr(sources, "ENV_FILE", f)
    monkeypatch.delenv("OXYLABS_USERNAME", raising=False)
    assert sources.env("OXYLABS_USERNAME") == "user"
    with pytest.raises(SystemExit):
        sources.env("MISSING_VAR")


# ---------------- loaders and API ----------------


def test_load_literature_cites_and_links(lit):
    motif, whole = content.load_literature("alpha")
    assert motif["cite"] == "Gunther Schuller, “Sonny Rollins and the Challenge of Thematic Improvisation”, *The Jazz Review*, 1958, p. 6"
    assert motif["href"] == "https://example.org/schuller"
    assert whole["cite"] == "André Hodeir, *Jazz*, 1956"
    assert whole["href"] == "https://example.org/hodeir#p12"
    assert whole["track"] is None and whole["t"] is None and whole["concepts"] == []


def test_album_without_literature(client):
    assert client.get("/content/record/beta.json").json()["literature"] == []


def test_album_api_carries_literature_and_timed_notes(lit, client):
    a = client.get("/content/record/alpha.json").json()
    assert [e["id"] for e in a["literature"]] == ["motif", "whole"]
    notes = a["tracks"][0]["notes"]
    assert [n["id"] for n in notes] == ["early", "lit-motif", "late"]
    note = notes[1]
    assert note["kind"] == "literature" and note["t"] == 40 and note["concepts"] == ["chorus"]
    assert note["title"] == "The critic hears one idea grow."
    assert note["text"].startswith("“the solo is built on a single motif”\n\nGunther Schuller")
    assert a["tracks"][1]["notes"] == []


def test_literature_notes_are_not_editable(lit, client):
    assert client.post("/api/edit/alpha/side-one/lit-motif", json={"t": 3}).status_code == 404


# ---------------- check ----------------


@pytest.fixture
def clean_lit(lit):
    music, analysis = lit / "music", lit / "analysis"
    (music / "Tester__1960__Alpha" / "02 side two.mp3").write_bytes(b"ID3fake")
    (music / "Tester__1964__Beta").mkdir()
    (music / "Tester__1964__Beta" / "01 only.mp3").write_bytes(b"ID3fake")
    (analysis / "alpha" / "side-one.json").write_text(json.dumps({"duration": 100}))
    (analysis / "alpha" / "custom.json").write_text(json.dumps({"duration": 100}))
    (analysis / "beta").mkdir()
    (analysis / "beta" / "only.json").write_text(json.dumps({"duration": 100}))
    (lit / "content" / "pairings.yaml").write_text("[]\n")
    store("schuller-1958", SCHULLER)
    store("hodeir-book", "Preface. A record is a document, not a work." + FILLER)
    return lit


def edit(library, name, old, new):
    p = library / "content" / name
    text = p.read_text()
    assert old in text
    p.write_text(text.replace(old, new))


def test_clean_literature_passes(clean_lit):
    unverified = []
    assert check.problems(unverified) == []
    assert unverified == []


def test_missing_text_is_reported_not_failed(clean_lit, capsys):
    (sources.SOURCES / "hodeir-book.txt").unlink()
    unverified = []
    assert check.problems(unverified) == []
    assert unverified == ["alpha/whole"]
    check.main()
    out = capsys.readouterr()
    assert out.out == "ok\n" and "1 quote(s) not tested" in out.err


@pytest.mark.parametrize(
    "name, old, new, expected",
    [
        ("literature/alpha.yaml", "a single motif", "a double motif", "literature alpha/motif: quote not found in data/sources/schuller-1958.txt"),
        ("literature/alpha.yaml", "source: hodeir-book", "source: nobody", "literature alpha/whole: unknown source 'nobody'"),
        ("literature/alpha.yaml", "track: side-one", "track: gone", "literature alpha/motif: track 'gone' is not in album alpha"),
        ("literature/alpha.yaml", "  t: 40\n", "  t: 400\n", "literature alpha/motif: t 400 is outside the track"),
        ("literature/alpha.yaml", "  url: \"https", "  t: 5\n  url: \"https", "literature alpha/whole: t needs a track"),
        ("literature/alpha.yaml", "concepts: [chorus]", "concepts: [nope]", "literature alpha/motif: unknown concept 'nope'"),
        ("literature/alpha.yaml", "why: The album as an object.", "why: ''", "literature alpha/whole: why is empty"),
        ("literature/alpha.yaml", "id: whole", "id: motif", "literature alpha: duplicate id 'motif'"),
        ("literature/alpha.yaml", 'quote: "A record is a document"', "quote: ''", "literature alpha/whole: quote is empty"),
        ("sources.yaml", "kind: book", "kind: tweet", "source hodeir-book: kind 'tweet' is not one of book, chapter, article, liner, review, interview, oral-history, web"),
        ("sources.yaml", "year: 1956", "year: soon", "source hodeir-book: year must be a whole number"),
        ("sources.yaml", "id: hodeir-book", "id: schuller-1958", "sources: duplicate id 'schuller-1958'"),
        ("sources.yaml", "year: 1956,", "year: 1956, isbn: \"978-0-684-83190-8\",", "source hodeir-book: isbn '978-0-684-83190-8' is not a valid ISBN-10 or ISBN-13 (quote it in YAML)"),
        ("sources.yaml", "year: 1956,", "year: 1956, isbn: 9780684831909,", "source hodeir-book: isbn 9780684831909 is not a valid ISBN-10 or ISBN-13 (quote it in YAML)"),
        ("sources.yaml", "year: 1958,", "year: 1958, doi: \"https://doi.org/10.2307/779339\",", "source schuller-1958: doi 'https://doi.org/10.2307/779339' must look like 10.NNNN/suffix, without https://doi.org/"),
    ],
)
def test_each_literature_fault(clean_lit, name, old, new, expected):
    edit(clean_lit, name, old, new)
    assert expected in check.problems()


@pytest.mark.parametrize("isbn", ["978-0-684-83190-9", "0684831902", "0 684 83190 2", "080442957X"])
def test_good_identifiers_pass(clean_lit, isbn):
    edit(clean_lit, "sources.yaml", "year: 1956,", f'year: 1956, isbn: "{isbn}", doi: "10.2307/779339",')
    assert check.problems() == []


def test_long_quote_and_unknown_album(clean_lit):
    edit(clean_lit, "literature/alpha.yaml", 'quote: "A record is a document"', "quote: " + "word " * 81)
    (clean_lit / "content" / "literature" / "nope.yaml").write_text("[]\n")
    found = check.problems()
    assert "literature alpha/whole: quote has 81 words; keep quotes under 80" in found
    assert "literature nope: no album has this id" in found


# ---------------- non-album files ----------------

INTRO = """\
- id: document
  source: hodeir-book
  quote: "A record is a document"
  why: Why listen to records at all.
"""

ERA_LIT = """\
- id: motif
  source: schuller-1958
  quote: "the solo is built on a single motif"
  why: What the late years ask of a solo.
  era: late
"""


@pytest.fixture
def extra_lit(clean_lit):
    (clean_lit / "content" / "literature" / "intro.yaml").write_text(INTRO)
    (clean_lit / "content" / "literature" / "eras.yaml").write_text(ERA_LIT)
    return clean_lit


def test_intro_and_eras_files_pass_and_are_verified(extra_lit, capsys):
    unverified = []
    assert check.problems(unverified) == []
    (sources.SOURCES / "hodeir-book.txt").unlink()
    assert check.problems(unverified) == []
    assert unverified == ["alpha/whole", "intro/document"]
    store("hodeir-book", "Preface. A record is a document, not a work." + FILLER)
    sources.main(["verify"])
    out = capsys.readouterr().out
    assert "verified  intro/document (hodeir-book)" in out and "verified  eras/motif (schuller-1958)" in out


@pytest.mark.parametrize(
    "name, old, new, expected",
    [
        ("literature/intro.yaml", "a document", "a monument", "literature intro/document: quote not found in data/sources/hodeir-book.txt"),
        ("literature/eras.yaml", "a single motif", "a double motif", "literature eras/motif: quote not found in data/sources/schuller-1958.txt"),
        ("literature/eras.yaml", "era: late", "era: modern", "literature eras/motif: unknown era 'modern'"),
        ("literature/eras.yaml", "era: late", "era: late\n  track: side-one", "literature eras/motif: track is not allowed in a non-album file"),
        ("literature/intro.yaml", "  why:", "  t: 5\n  why:", "literature intro/document: t is not allowed in a non-album file"),
        ("literature/intro.yaml", "  why:", "  era: late\n  why:", "literature intro/document: era is allowed only in literature/eras.yaml"),
        ("literature/alpha.yaml", "  t: 40\n", "  t: 40\n  era: late\n", "literature alpha/motif: era is allowed only in literature/eras.yaml"),
        ("literature/intro.yaml", "source: hodeir-book", "source: nobody", "literature intro/document: unknown source 'nobody'"),
    ],
)
def test_each_non_album_fault(extra_lit, name, old, new, expected):
    edit(extra_lit, name, old, new)
    assert expected in check.problems()


def test_album_id_intro_is_reserved(extra_lit):
    out = []
    check.check_literature({"intro": {"tracks": []}}, content.load_sources(), set(), {}, {"late"}, out, [])
    assert "literature intro: album id 'intro' is reserved for a non-album literature file" in out


def test_album_page_skips_non_album_files(extra_lit, client):
    assert content.load_literature("intro") == [] and content.load_literature("eras") == []
    a = client.get("/content/record/alpha.json").json()
    assert [e["id"] for e in a["literature"]] == ["motif", "whole"]
    assert [n["id"] for n in a["tracks"][0]["notes"] if n.get("kind") == "literature"] == ["lit-motif"]


# ---------------- CLI ----------------


def test_cli_verify_find_wanted_ingest(clean_lit, tmp_path, capsys):
    sources.main(["verify"])
    assert capsys.readouterr().out.split("\n")[:2] == ["verified  alpha/motif (schuller-1958)", "verified  alpha/whole (hodeir-book)"]

    edit(clean_lit, "literature/alpha.yaml", "a single motif", "a double motif")
    with pytest.raises(SystemExit) as e:
        sources.main(["verify", "alpha"])
    assert e.value.code == 1
    assert "missing   alpha/motif" in capsys.readouterr().out

    sources.main(["find", "schuller-1958", "single", "motif"])
    assert "single motif" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        sources.main(["find", "schuller-1958", "triple", "motif"])

    (sources.SOURCES / "hodeir-book.txt").unlink()
    sources.main(["wanted"])
    out = capsys.readouterr().out
    assert "hodeir-book" in out and "schuller-1958" not in out

    edit(clean_lit, "sources.yaml", "year: 1956,", 'year: 1956, isbn: "9780684831909",')
    sources.main(["wanted"])
    assert "isbn:9780684831909" in capsys.readouterr().out

    f = tmp_path / "hodeir.html"
    f.write_text(f"<html><body><p>A record is a document.{FILLER}</p></body></html>")
    sources.main(["ingest", "hodeir-book", str(f)])
    assert sources.text_of("hodeir-book").startswith("A record is a document. Other")
    assert json.loads((sources.SOURCES / "hodeir-book.json").read_text())["file"] == str(f)


# ---------------- thin texts ----------------

SCAN = "".join(f"\n[page {i}]\n\n" for i in range(1, 8))


def test_thin_texts():
    assert sources.words(SCAN + "[from https://x]\nthree real words") == 3
    assert sources.thin(SCAN)
    assert sources.thin("word " * 49)
    assert not sources.thin("word " * 50)
    assert sources.thin("[page 1]\n" + "word " * 30 + "[page 2]\n[page 3]\n")  # 10 words a page: a scan with stray text
    assert not sources.thin("[page 1]\n" + "word " * 60 + "[page 2]\n")


def test_ingest_refuses_a_scan_and_force_stores_it(lit, tmp_path, monkeypatch):
    f = tmp_path / "scan.pdf"
    f.write_bytes(b"%PDF fake")
    monkeypatch.setattr(sources, "pdf_text", lambda data: SCAN)
    with pytest.raises(SystemExit) as e:
        sources.main(["ingest", "hodeir-book", str(f)])
    assert "only 0 words" in str(e.value)
    assert sources.text_of("hodeir-book") is None
    sources.main(["ingest", "hodeir-book", str(f), "--force"])
    assert sources.text_of("hodeir-book") == SCAN


def test_thin_text_counts_as_wanted_and_untested(clean_lit, capsys):
    store("hodeir-book", SCAN)
    assert [s["id"] for s in sources.wanted()] == ["hodeir-book"]
    sources.main(["wanted"])
    assert "(thin: 0 words)" in capsys.readouterr().out
    unverified = []
    assert check.problems(unverified) == []
    assert unverified == ["alpha/whole"]


# ---------------- the About tab (trane-a84) ----------------

ABOUT = """\
---
album: alpha
track: side-one
note: early
excerpt: motif
digest: |
  time    bar
     5.0 c1.01
---
A model cannot hear. It reads evidence.

## The recording
The stereo mix.

## Six parts
Six parts from one mix.

## Beats
Beats and bars.

## Machine notes
Machine notes.

## Truth
Hand-made truth.

## The reading
The table.

## Quotes
The quote.

## The note
The note.
"""


@pytest.fixture
def about(clean_lit):
    (clean_lit / "content" / "about.md").write_text(ABOUT)
    return clean_lit


def test_about_parses():
    a = content.parse_about(ABOUT)
    assert (a["album"], a["track"], a["note"], a["excerpt"]) == ("alpha", "side-one", "early", "motif")
    assert a["lead"] == "A model cannot hear. It reads evidence."
    assert a["digest"] == "time    bar\n   5.0 c1.01"
    assert [s["id"] for s in a["steps"]] == list(content.ABOUT_STEPS)
    assert a["steps"][1] == {"id": "stems", "title": "Six parts", "body": "Six parts from one mix."}


def test_clean_about_passes(about):
    assert check.problems() == []


@pytest.mark.parametrize(
    "old, new, expected",
    [
        ("\n## The note\nThe note.\n", "\n", "about: 7 sections; the About tab has 8 steps (recording, stems, beats, notes, truth, reading, literature, note)"),
        ("album: alpha", "album: nope", "about: unknown album 'nope'"),
        ("track: side-one", "track: gone", "about: album alpha has no track 'gone'"),
        ("note: early", "note: nope", "about: track alpha/side-one has no note 'nope'"),
        ("excerpt: motif", "excerpt: nope", "about: literature alpha has no excerpt 'nope'"),
        ("digest: |\n  time    bar\n     5.0 c1.01\n", "", "about: the digest is empty; paste rows of `trane.listen` for the track"),
        ("Machine notes.\n", " ".join(["w"] * 81) + "\n", "about notes: 81 words; the limit is 80"),
        ("Machine notes.\n", "One. Two. Three. Four. Five. Six.\n", "about notes: 6 sentences; the limit is 5"),
        ("It reads evidence.", " ".join(["w"] * 60), "about: the lead has 64 words; the limit is 60"),
        ("The quote.", "Here Schuller hears a frame.", "about: 'Schuller' comes before a full name (Gunther Schuller)"),
        ("## Six parts\nSix parts from one mix.", "## Six parts\n", "about stems: the step has no text"),
    ],
)
def test_each_about_fault(about, old, new, expected):
    edit(about, "about.md", old, new)
    assert check.problems() == [expected]


def test_about_with_a_full_name_passes(about):
    edit(about, "about.md", "The quote.", "Here the composer Gunther Schuller hears a frame. Schuller says so.")
    assert check.problems() == []


# ---------------- stance (trane-a89) ----------------

STANCES = """\
speakers: {interview: musician}
authors: {Gunther Schuller: formal, "Amiri Baraka": social, Nat Hentoff: press}
kinds: {review: press}
venues: {Down Beat: press, Music Theory Spectrum: formal}
sites: {en.wikipedia.org: reference}
"""

STANCE_SOURCES = """\
- {id: own, stance: idiom, author: Gunther Schuller, title: T, kind: article}
- {id: kept-unset, stance: unset, author: Gunther Schuller, title: T, kind: article}
- {id: talk, author: Nat Hentoff, title: T, kind: interview}
- {id: by-author, author: "Amiri Baraka (LeRoi Jones)", title: T, kind: review}
- {id: by-kind, author: Someone, title: T, kind: review}
- {id: by-venue, author: Someone, title: T, in: "Down Beat, 3 May 1962", kind: article}
- {id: by-site, author: Someone, title: T, kind: web, url: "https://www.en.wikipedia.org/wiki/X"}
- {id: site-needs-web, author: Someone, title: T, kind: article, url: "https://en.wikipedia.org/wiki/X"}
- {id: nothing, author: Someone, title: T, kind: book}
"""


@pytest.fixture
def stances(lit):
    (lit / "content" / "stances.yaml").write_text(STANCES)
    (lit / "content" / "sources.yaml").write_text(STANCE_SOURCES)
    return lit


def test_stance_rule_order(stances):
    got = {i: (s["stance"], s["stance_from"]) for i, s in content.load_sources().items()}
    assert got == {
        "own": ("idiom", "work"),
        "kept-unset": ("unset", "work"),
        "talk": ("musician", "speaker"),
        "by-author": ("social", "author"),
        "by-kind": ("press", "kind"),
        "by-venue": ("press", "venue"),
        "by-site": ("reference", "site"),
        "site-needs-web": ("unset", "none"),
        "nothing": ("unset", "none"),
    }
    # The parsed file is cached: a second load must not read a derived stance as the record's own.
    assert content.load_sources()["talk"]["stance_from"] == "speaker"


def test_no_rules_leaves_every_source_unset(lit):
    assert {s["stance"] for s in content.load_sources().values()} == {"unset"}


@pytest.mark.parametrize(
    "name, old, new, expected",
    [
        ("sources.yaml", "stance: idiom", "stance: jazzy", "source own: stance 'jazzy' is not one of formal, social, interaction, historiography, idiom, musician, press, reference, unset"),
        ("stances.yaml", "review: press", "review: gossip", "stances kinds review: stance 'gossip' is not one of formal, social, interaction, historiography, idiom, musician, press, reference, unset"),
        ("stances.yaml", "sites:", "hosts: {}\nsites:", "stances: unknown table 'hosts'; the tables are speakers, authors, kinds, venues, sites"),
        ("stances.yaml", "kinds: {review: press}", "kinds: [review]", "stances kinds: must be a map"),
    ],
)
def test_each_stance_fault(stances, name, old, new, expected):
    edit(stances, name, old, new)
    out = []
    check.check_sources(content.load_sources(), out)
    assert expected in out


def test_cli_stances(stances, capsys):
    sources.main(["stances"])
    out = capsys.readouterr().out.splitlines()
    assert out == ["stance: social 1, idiom 1, musician 1, press 2, reference 1, unset 3",
                   "rule: work 2, speaker 1, author 1, kind 1, venue 1, site 1, none 2"]
    sources.main(["stances", "press"])
    out = capsys.readouterr().out
    assert "by-kind" in out and "by-venue" in out and "talk" not in out
