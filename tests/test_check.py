import json

import pytest

from trane import check


@pytest.fixture
def clean(library):
    """Make the synthetic library pass every check."""
    music, analysis = library / "music", library / "analysis"
    (music / "Tester__1960__Alpha" / "02 side two.mp3").write_bytes(b"ID3fake")
    (music / "Tester__1964__Beta").mkdir()
    (music / "Tester__1964__Beta" / "01 only.mp3").write_bytes(b"ID3fake")
    (analysis / "alpha" / "side-one.json").write_text(json.dumps({"duration": 100}))
    (analysis / "alpha" / "custom.json").write_text(json.dumps({"duration": 100}))
    (analysis / "beta").mkdir()
    (analysis / "beta" / "only.json").write_text(json.dumps({"duration": 100}))
    (library / "content" / "pairings.yaml").write_text("[]\n")
    return library


def edit(library, name, old, new):
    p = library / "content" / name
    text = p.read_text()
    assert old in text
    p.write_text(text.replace(old, new))


def test_clean_library_passes(clean):
    assert check.problems() == []


def test_main_exit_code(clean, capsys):
    check.main()
    assert capsys.readouterr().out == "ok\n"
    edit(clean, "albums/alpha.yaml", "{id: late, t: 50", "{id: late, t: 500")
    with pytest.raises(SystemExit) as e:
        check.main()
    assert e.value.code == 1


@pytest.mark.parametrize(
    "name, old, new, expected",
    [
        ("albums/alpha.yaml", "{id: early,", "{id: late,", "alpha/side-one: duplicate item id 'late'"),
        ("albums/alpha.yaml", "{id: solo,", "{id: form,", "alpha/side-one: duplicate item id 'form'"),
        ("albums/alpha.yaml", "  - id: custom\n", "  - id: side-one\n", "album alpha: duplicate track id 'side-one'"),
        ("albums/alpha.yaml", '"02 side two.mp3"', '"03 gone.mp3"', "alpha/custom: audio file '03 gone.mp3' is missing"),
        ("albums/alpha.yaml", "title: Late}", "title: Late, concepts: [nope]}", "alpha/side-one: note late names unknown concept 'nope'"),
        ("albums/alpha.yaml", "{id: late, t: 50", "{id: late, t: 500", "alpha/side-one: note late t 500 is outside the track (0–100.0 s)"),
        ("albums/alpha.yaml", "anchor: 2.0", "anchor: -1", "alpha/side-one: form span form anchor -1 is outside the track (0–100.0 s)"),
        ("albums/alpha.yaml", "dir:", "status: done\ndir:", "album alpha: status 'done' is not one of draft, checked"),
        ("albums/alpha.yaml", "title: Late}", "title: Late, source: ear}", "alpha/side-one: item late source 'ear' is not one of analysis, dataset, literature"),
        ("albums/alpha.yaml", "title: Late}", "title: Late, checked: maybe}", "alpha/side-one: item late checked must be true or false"),
        ("concepts.yaml", "\n", "\n- {id: chorus, name: Again}\n", "concepts: duplicate id 'chorus'"),
        ("records.yaml", "cousin_of: alpha", "cousin_of: gamma", "record beta: cousin_of 'gamma' is not a classic"),
        ("records.yaml", "role: avant, cousin_of: alpha,", "role: avant,", "record beta: an avant record needs cousin_of (or role: also)"),
        ("records.yaml", "role: also,", "role: also, cousin_of: alpha,", "record gamma: only an avant record has cousin_of"),
        ("records.yaml", "role: also", "role: bridge", "record gamma: role 'bridge' is not one of classic, avant, also"),
        ("records.yaml", "role: also,", "role: also, stop_of: beta,", "record gamma: stop_of 'beta' is not a classic"),
        ("records.yaml", "cousin_of: alpha, album: beta,", "cousin_of: alpha, stop_of: alpha, album: beta,", "record beta: only an also record has stop_of"),
        ("records.yaml", "featured: side-one", "featured: nope", "record alpha: featured track 'nope' is not in album alpha"),
        ("records.yaml", "match: [nobody]", "featured: x, match: [nobody]", "record delta: featured needs an album"),
        ("records.yaml", "album: beta,", "album: zeta,", "record beta: album 'zeta' has no YAML file"),
        ("records.yaml", "match: [tester, beta]", "match: [tester, zeta]", "record beta: match ['tester', 'zeta'] does not hit the album folder 'Tester__1964__Beta'"),
        ("records.yaml", "match: [nobody]", "match: [other, folder]", "records: two records share the match terms ['folder', 'other']"),
        ("records.yaml", "match: [nobody]", "match: [other]", "records: folder 'Other__Folder' matches gamma, delta"),
        ("records.yaml", "match: [nobody]", "match: []", "record delta: match is empty"),
        ("records.yaml", "year: 1958", "year: 1940", "record gamma: no era covers 1940"),
        ("records.yaml", "year: 1958", "year: '1958'", "record gamma: year must be a whole number (the recording year)"),
        ("records.yaml", "role: classic, match: [nobody]", "role: avant, cousin_of: alpha, match: [nobody]",
         "record alpha: 2 avant records name it as cousin_of; the timeline has room for one"),
        ("records.yaml", "album: beta,", "", "album beta: no record in records.yaml points to it, so the timeline cannot show it"),
        ("records.yaml", "match: [tester, alpha]}", "match: [tester, alpha], pairing: nope}", "record alpha: pairing 'nope' is not in pairings.yaml"),
        ("records.yaml", "cousin_of: alpha, album: beta,", "cousin_of: alpha, album: beta, pairing: nope,", "record beta: only a classic names the stop's pairing"),
        ("records.yaml", "match: [tester, alpha]}", "match: [tester, alpha], history: 'See [x](#/album/alpha/zeta?t=5).'}",
         "record alpha: time link to unknown track alpha/zeta"),
        ("records.yaml", "match: [tester, alpha]}", "match: [tester, alpha], essay: 'See [x](#/album/alpha/side-one?t=51).'}",
         "record alpha: time link alpha/side-one?t=51 matches no note or timed excerpt"),
        ("records.yaml", "match: [tester, alpha]}", "match: [tester, alpha], history: 'A day (Nobody 1999, p. 2).'}",
         "record alpha: citation (Nobody 1999) matches no source in sources.yaml"),
        ("eras.yaml", "from: 1960, title", "from: 1960, to: 1900, title", "era late: from 1960 is after to 1900"),
        ("eras.yaml", "id: late", "id: early", "eras: duplicate id 'early'"),
        ("eras.yaml", "title: Late}", "title: Late, places: [{name: Savoy Ballroom, Harlem, url: 'https://x.org'}]}",
         "era late places 1: unknown key 'Harlem' (an unquoted comma in a flow map?)"),
        ("eras.yaml", "title: Late}", "title: Late, people: [{note: Drums.}]}", "era late people 1: name is empty"),
        ("eras.yaml", "title: Late}", "title: Late, places: [{name: Savoy, url: savoy.org}]}",
         "era late places 1: url 'savoy.org' must start with http:// or https://"),
        ("eras.yaml", "title: Late}", "title: Late, people: [7]}", "era late people 1: must be a string or a mapping of name, url, note"),
        ("eras.yaml", "title: Late}", "title: Late, places: [' ']}", "era late places 1: empty entry"),
        ("eras.yaml", "title: Late}", "title: Late, places: Savoy}", "era late places: must be a list"),
        ("eras.yaml", "title: Late}", "title: Late, sources: ['']}", "era late sources 1: must be a non-empty citation line"),
        ("eras.yaml", "title: Late}", "title: Late, sources: Gioia}", "era late sources: must be a list"),
    ],
)
def test_problem(clean, name, old, new, expected):
    edit(clean, name, old, new)
    assert any(p.startswith(expected) for p in check.problems())


def test_missing_analysis_and_folder(library):
    found = check.problems()
    assert "alpha/custom: no analysis file (run `uv run python -m trane.analyze custom`)" in found
    assert "album beta: folder 'Tester__1964__Beta' is not in the music library" in found


PAIR = """\
- id: p
  concept: chorus
  a: {album: alpha, track: side-one, start: 10, end: 20}
  b: {album: beta, track: only, start: 0, end: 30}
"""


@pytest.mark.parametrize(
    "old, new, expected",
    [
        (None, None, None),
        ("concept: chorus", "concept: nope", "pairing p: unknown concept 'nope'"),
        ("album: beta", "album: zeta", "pairing p: clip b names missing album 'zeta'"),
        ("track: only", "track: nope", "pairing p: clip b names missing track beta/nope"),
        ("end: 30", "end: 300", "pairing p: clip b end 300 is past the track end (100.0 s)"),
        ("start: 10", "start: 25", "pairing p: clip a starts at 25 but ends at 20"),
        ("  b: {album: beta, track: only, start: 0, end: 30}\n", "", "pairing p: clip b is missing"),
    ],
)
def test_pairings(clean, old, new, expected):
    text = PAIR if old is None else PAIR.replace(old, new)
    (clean / "content" / "pairings.yaml").write_text(text + PAIR.replace("id: p", "id: q"))
    found = check.problems()
    assert found == ([] if expected is None else [expected])


CONCEPTS = """\
- id: chorus
  name: The chorus
  aliases: [chorus, choruses]
  clip: {album: alpha, track: side-one, start: 10, end: 20, label: One chorus}
- id: bridge
  name: The bridge
  tier: term
  short: The contrasting middle section.
  aliases: [the bridge]
"""


@pytest.mark.parametrize(
    "old, new, expected",
    [
        (None, None, None),
        ("aliases: [the bridge]", "aliases: [the bridge, Choruses]", "concept bridge: alias 'Choruses' is also an alias of chorus"),
        ("aliases: [chorus, choruses]", "aliases: [chorus, Chorus]", "concept chorus: alias 'Chorus' is listed twice"),
        ("  short: The contrasting middle section.\n", "", "concept bridge: a term needs a short definition"),
        ("tier: term", "tier: word", "concept bridge: tier 'word' is not one of concept, term"),
        ("album: alpha", "album: zeta", "concept chorus: clip names missing album 'zeta'"),
        ("track: side-one", "track: nope", "concept chorus: clip names missing track alpha/nope"),
        ("end: 20", "end: 200", "concept chorus: clip end 200 is past the track end (100.0 s)"),
        ("start: 10", "start: 30", "concept chorus: clip starts at 30 but ends at 20"),
        ("- id: bridge", "- id: chorus", "concepts: duplicate id 'chorus'"),
    ],
)
def test_concepts(clean, old, new, expected):
    text = CONCEPTS if old is None else CONCEPTS.replace(old, new)
    (clean / "content" / "concepts.yaml").write_text(text)
    found = check.problems()
    if expected is None:
        assert found == []
    else:
        assert expected in found


def test_era_places_and_people_in_both_forms_pass(clean):
    edit(clean, "eras.yaml", "title: Late}",
         "title: Late, places: [{name: 'Savoy Ballroom, Harlem', url: 'https://en.wikipedia.org/wiki/Savoy_Ballroom', note: Dances.}, Minton's],"
         " people: [{name: Max Roach, note: Drums.}], sources: ['Gioia, *The History of Jazz* (2011).']}")
    assert not [p for p in check.problems() if p.startswith("era")]


def test_backed_time_link_and_known_pairing_pass(clean):
    (clean / "content" / "pairings.yaml").write_text("- {id: pair, title: A pair, concept: chorus, a: {album: alpha, track: side-one, start: 0, end: 10}, b: {album: alpha, track: side-one, start: 10, end: 20}}\n")
    edit(clean, "records.yaml", "match: [tester, alpha]}", "match: [tester, alpha], pairing: pair, history: 'See [x](#/album/alpha/side-one?t=50).'}")
    assert check.problems() == []


def test_page_links_must_name_a_page(clean):
    edit(clean, "records.yaml", "match: [tester, alpha]}", "match: [tester, alpha], history: 'See [a](#/stops/delta), [b](#/album/alpha) and [c](#/stops/nope).'}")
    found = check.problems()
    assert "record alpha: link to unknown page #/stops/nope" in found
    assert not [p for p in found if "#/stops/delta" in p or "#/album/alpha" in p]


OLD_FORM = """    form:
      id: form
      bars: 12
      beatsPerBar: 4
      anchor: 2.0
"""


def spans(library, body):
    edit(library, "albums/alpha.yaml", OLD_FORM, "    form:\n" + "".join(f"      - {line}\n" for line in body))


def test_span_list_passes(clean):
    spans(clean, ["{id: form, start: 2, bars: 12, chords: [C7, F7, C7, C7, F7, F7, C7, C7, G7, F7, C7, G7], anchorBy: chart}",
                  "{id: drums, kind: break, start: 40}",
                  "{id: back, start: 60, anchor: 60.5, rows: [4, 4, 4], chords: null, barTimes: [60.5, 62.5]}",
                  "{id: vamp, kind: vamp, start: 80}", "{id: out, kind: rubato, start: 90}"])
    assert check.problems() == []


@pytest.mark.parametrize(
    "body, expected",
    [
        (["{id: a, kind: swing, start: 2}"], "alpha/side-one: form span a: kind 'swing' is not one of"),
        (["{id: a, start: 2, bars: 12}", "{id: b, start: 2}"], "alpha/side-one: form span b: start 2 is not after the span before it (2)"),
        (["{id: a, kind: break, start: 2, anchor: 3}"], "alpha/side-one: form span a: a break span has no grid, so no anchor"),
        (["{id: a, start: 2, bars: 12}", "{id: b, start: 30, anchor: 20}"], "alpha/side-one: form span b: anchor 20 is outside the span (30–None)"),
        (["{id: a, start: 2}"], "alpha/side-one: form span a: a chorus span needs bars"),
        (["{id: a, start: 2, bars: 12, rows: [8, 7]}"], "alpha/side-one: form span a: rows [8, 7] add up to 15, not 12 bars"),
        (["{id: a, start: 2, bars: 4, chords: [C, F]}"], "alpha/side-one: form span a: 2 chords for 4 bars"),
        (["{id: a, start: 2, bars: 4, barTimes: [3, 2.5]}"], "alpha/side-one: form span a: barTimes must rise"),
        (["{id: a, start: 2, bars: 4}", "{id: b, start: 30, barTimes: [29]}"], "alpha/side-one: form span b: barTimes leave the span"),
        (["{id: a, start: 2, bars: 4, firstBar: 5}"], "alpha/side-one: form span a: firstBar 5 is not a bar of the chorus (1–4)"),
        (["{id: a, start: 2, bars: 4, anchorBy: ear}"], "alpha/side-one: form span a: anchorBy 'ear' is not one of"),
        (["{id: solo, start: 2, bars: 4}"], "alpha/side-one: duplicate item id 'solo'"),
        (["{id: a, start: 2, bars: 4}", "{id: b, start: 300}"], "alpha/side-one: form span b start 300 is outside the track"),
    ],
)
def test_span_problem(clean, body, expected):
    spans(clean, body)
    assert any(p.startswith(expected) for p in check.problems()), check.problems()


THREAD = """\
- id: t
  title: A thread
  concept: chorus
  clips:
    - {album: alpha, track: side-one, start: 0, end: 10, label: Early, line: The start.}
    - {album: alpha, track: side-one, start: 40, end: 60, label: Late, line: What changed.}
"""


@pytest.mark.parametrize(
    "old, new, expected",
    [
        (None, None, None),
        ("concept: chorus", "concept: nope", "thread t: unknown concept 'nope'"),
        ("  title: A thread\n", "", "thread t: no title"),
        (" line: What changed.", " line: ''", "thread t: clip 2 has no line"),
        ("start: 40, end: 60", "start: 40", "thread t: clip 2 needs an end"),
        ("start: 40, end: 60", "start: 60, end: 70", "thread t: clip 2 alpha/side-one 60–70 holds no note or timed excerpt"),
        ("track: side-one, start: 40", "track: gone, start: 40", "thread t: clip 2 names missing track alpha/gone"),
        ("start: 40, end: 60", "start: 40, end: 160", "thread t: clip 2 end 160 is past the track end (100.0 s)"),
    ],
)
def test_threads(clean, old, new, expected):
    text = THREAD if old is None else THREAD.replace(old, new)
    (clean / "content" / "threads.yaml").write_text(text)
    assert check.problems() == ([] if expected is None else [expected])


def test_thread_needs_two_clips_and_a_unique_id(clean):
    one = THREAD.split("    - {album: alpha, track: side-one, start: 40")[0]
    (clean / "content" / "threads.yaml").write_text(one + one)
    assert check.problems() == ["threads: duplicate id 't'", "thread t: a thread needs at least two clips", "thread t: a thread needs at least two clips"]


def test_thread_runs_in_recording_order(clean):
    edit(clean, "albums/beta.yaml", '    file: "01 only.mp3"\n', '    file: "01 only.mp3"\n    notes:\n      - {id: n, t: 5, title: N}\n')
    (clean / "content" / "threads.yaml").write_text(THREAD.replace("clips:\n", "clips:\n    - {album: beta, track: only, start: 0, end: 10, label: Later, line: First.}\n"))
    assert check.problems() == ["thread t: clip 2 (alpha, 1960) comes before the clip above it in time"]


def test_motif_passes(clean):
    edit(clean, "albums/alpha.yaml", "title: Late}", "title: Late, motif: {label: Cell, ranges: [[10, 11.5], [40, 41]]}}")
    assert check.problems() == []


@pytest.mark.parametrize(
    "motif, expected",
    [
        ("{label: Cell, ranges: [[10, 11]]}", "needs at least two ranges (the motif and one return)"),
        ("{ranges: [[10, 11], [20, 21]]}", "needs a label"),
        ("{label: Cell, ranges: [[10, 11], [20, 21]], start: 3}", "must be a map with label and ranges only"),
        ("{label: Cell, ranges: [[10, 11], [20]]}", "each range is [start, end] in seconds"),
        ("{label: Cell, ranges: [[10, 11], [21, 20]]}", "range [21, 20] does not run forward"),
        ("{label: Cell, ranges: [[20, 21], [10, 11]]}", "ranges must be in time order and must not overlap"),
        ("{label: Cell, ranges: [[10, 21], [20, 22]]}", "ranges must be in time order and must not overlap"),
    ],
)
def test_motif_problem(clean, motif, expected):
    edit(clean, "albums/alpha.yaml", "title: Late}", f"title: Late, motif: {motif}}}")
    assert f"alpha/side-one: note late motif: {expected}" in check.problems()


def test_motif_range_outside_track(clean):
    edit(clean, "albums/alpha.yaml", "title: Late}", "title: Late, motif: {label: Cell, ranges: [[10, 11], [90, 120]]}}")
    assert "alpha/side-one: note late motif range 120 is outside the track (0–100.0 s)" in check.problems()


LANDING = """\
---
pairing: pair
strip: {album: alpha, track: side-one, note: early}
thread: t
---
One lead.

## One
Body one.

## Two
Body two.

## Three
Body three.

## Four
Body four.
"""
LANDING_PAIR = "- {id: pair, title: A pair, a: {album: alpha, track: side-one, start: 0, end: 10}, b: {album: beta, track: only, start: 0, end: 10}}\n"


@pytest.fixture
def landed(clean):
    """A clean library with a pairing, a thread and the landing that names them."""
    (clean / "content" / "pairings.yaml").write_text(LANDING_PAIR)
    (clean / "content" / "threads.yaml").write_text(THREAD)
    (clean / "content" / "landing.md").write_text(LANDING)
    return clean


@pytest.mark.parametrize(
    "old, new, expected",
    [
        (None, None, None),
        ("\n## Four\nBody four.\n", "\n", "landing: 3 sections; the landing has 4 panes (pairing, strip, thread, page)"),
        ("Body one.", " ".join(["w"] * 115), "landing: 123 words; keep the whole screen within 120"),
        ("pairing: pair", "pairing: nope", "landing: unknown pairing 'nope'"),
        ("thread: t", "thread: nope", "landing: unknown thread 'nope'"),
        ("note: early", "note: nope", "landing: strip names missing note alpha/side-one/nope"),
        ("track: side-one", "track: gone", "landing: strip names missing track alpha/gone"),
        ("strip: {album: alpha, track: side-one, note: early}", "strip: {album: alpha}", "landing: strip needs album, track and note"),
    ],
)
def test_landing(landed, old, new, expected):
    if old is not None:
        edit(landed, "landing.md", old, new)
    assert check.problems() == ([] if expected is None else [expected])


def test_landing_without_a_file_is_no_problem(clean):
    assert check.problems() == []


# --- The copy rules (trane-a78; the Intro-tab rules are errors since trane-a79) -----------------------------------------------------------------------------------

COPY_SOURCES = """\
- {id: jost-1974, author: Ekkehard Jost, title: Free Jazz, year: 1974, kind: book}
- {id: davis-1990, author: Francis Davis, title: Outcats, year: 1990, kind: book}
- {id: dg-2009, author: Scott DeVeaux and Gary Giddins, title: Jazz, year: 2009, kind: book}
- {id: kuvo, author: KUVO Jazz, title: A page, year: 2020, kind: web}
"""


@pytest.fixture
def copy(clean):
    (clean / "content" / "sources.yaml").write_text(COPY_SOURCES)
    return clean


def copy_lines(clean):
    warnings = []
    return check.problems(None, warnings), warnings


def test_prose_words_and_sentences():
    text = 'J. J. Johnson played "it." Then *Jost* heard [a turn](#/album/a/b?t=3) (Jost 1974, p. 33; DeVeaux and Giddins 2009). So? Yes (in May 1956).'
    assert check.prose(text) == 'J. J. Johnson played "it." Then Jost heard a turn . So? Yes (in May 1956).'
    assert check.sentences(text) == 4
    assert check.words("One two-three (Jost 1974) four.") == 3
    assert check.cites("(Jost 1974, p. 33; DeVeaux and Giddins 2009; Anderson n.d.)") == 3
    assert check.cites("(December 1955) and (1943) and (tenor, 1939)") == 0
    assert check.sentences("") == 0


def test_people_keeps_persons_only():
    found = check.people(["Scott DeVeaux and Gary Giddins", "KUVO Jazz", "Eugene Holley Jr.", "Amiri Baraka (LeRoi Jones)", "Anonymous"])
    assert found == {"DeVeaux": {"Scott DeVeaux"}, "Giddins": {"Gary Giddins"}, "Holley": {"Eugene Holley"}, "Baraka": {"Amiri Baraka"}}


def test_intro_tab_rules_are_errors_and_stop_rules_are_warnings(copy):
    long_intro = " ".join(["word"] * 131)
    edit(copy, "albums/alpha.yaml", "blurb: The first album.", f"blurb: The first album (Jost 1974).\nintro: {long_intro}")
    edit(copy, "records.yaml", "featured: side-one,", "featured: side-one, reception: 'One. Two. Three. Four. Five.', importance: 'One. Two. Three. Four.',\n"
         "   returns: [{id: delta, why: '" + " ".join(["w"] * 31) + ". Again (Jost 1974; Davis 1990).'}],")
    errors, warnings = copy_lines(copy)
    assert errors == [
        "album alpha: intro has 131 words; the limit is 130",
        "album alpha: the blurb carries a citation; cite the claim in the record's history",
        "record alpha: reception has 5 sentences; the limit is 4",
    ]
    assert warnings == [
        "record alpha: returns delta has 32 words; the limit is 30",
        "record alpha: returns delta has 2 sentences; the limit is 1",
        "record alpha: returns delta carries 2 citations; the limit is 1",
    ]


def test_main_prints_warnings_and_stays_green(copy, capsys):
    edit(copy, "records.yaml", "featured: side-one,", "featured: side-one, returns: [{id: delta, why: 'One. Two.'}],")
    check.main()
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("1 warning(s)")
    assert "  warning: record alpha: returns delta has 2 sentences" in out
    assert out.endswith("ok\n")


def test_markers_note_and_duplicate_return_are_errors(copy):
    edit(copy, "albums/alpha.yaml", "blurb: The first album.", "blurb: The first album.\nintro: 'Listen. **About the markers:** they move.'")
    edit(copy, "records.yaml", "featured: side-one,", "featured: side-one, returns: [delta, {id: delta, why: Again.}],")
    errors, _ = copy_lines(copy)
    assert errors == [
        "album alpha: the intro carries the markers note; the app shows it (album-intro.ts)",
        "record alpha: returns names 'delta' twice",
    ]


@pytest.mark.parametrize(
    "intro, expected",
    [
        ("The critic Ekkehard Jost hears it. Jost says more.", []),
        ("Jost hears it. Later Ekkehard Jost says more.", ["'Jost' comes before a full name (Ekkehard Jost)"]),
        ("Davis led the date. Miles Davis said so.", ["'Davis' comes before a full name (Francis Davis, Miles Davis)"]),
        ("Miles Davis led the date. Davis said so.", []),
        # Any given name or initial names the person in full; a word that opens a sentence does not.
        ("Richard Davis played bass. So did R. Davis.", []),
        ("For Jost it is new.", ["'Jost' comes before a full name (Ekkehard Jost)"]),
        ("It ends. Jost hears it.", ["'Jost' comes before a full name (Ekkehard Jost)"]),
        ("In Monk's Davis years.", ["'Davis' comes before a full name (Francis Davis, Miles Davis)"]),
        ("It came out that May, on “St. Davis”.", []),
        ("Cut in May 1956, on 26 May, as Davis Plays. No Jazz here (Jost 1974).", []),
        ("[Jost's reading](#/concept/chorus) comes first.", ["'Jost' comes before a full name (Ekkehard Jost)"]),
    ],
)
def test_names_on_the_intro_tab(copy, intro, expected):
    (copy / "content" / "sources.yaml").write_text(COPY_SOURCES + "- {id: may-2001, author: Chris May, title: A piece, year: 2001, kind: article}\n")
    edit(copy, "albums/alpha.yaml", "blurb: The first album.", f'blurb: The first album.\npersonnel: ["Miles Davis — trumpet"]\nintro: "{intro}"')
    errors, warnings = copy_lines(copy)
    assert errors == [f"album alpha (Intro tab): {e}" for e in expected]
    assert warnings == []


def test_names_on_a_stop(copy):
    edit(copy, "records.yaml", "featured: side-one,", "featured: side-one, question: 'What does Jost hear?', personnel: ['Paul Chambers — bass'],\n"
         "   returns: [{id: delta, why: 'Chambers walks.'}],")
    edit(copy, "records.yaml", "cousin_of: alpha,", "cousin_of: alpha, relation: 'Ekkehard Jost and Paul Chambers come late.',")
    errors, warnings = copy_lines(copy)
    assert errors == []
    assert warnings == ["stop alpha: 'Jost' comes before a full name (Ekkehard Jost)"]
