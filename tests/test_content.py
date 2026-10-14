import json

import pytest

from trane import content


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Side One!", "side-one"),
        ("  St. Thomas  ", "st-thomas"),
        ("Ghosts: First Variation", "ghosts-first-variation"),
        ("A--B__C", "a-b-c"),
    ],
)
def test_slug(raw, expected):
    assert content.slug(raw) == expected


def test_albums_sorted_by_file_and_ids_from_stem():
    albums = content.load_albums()
    assert list(albums) == ["alpha", "beta"]
    assert albums["alpha"]["id"] == "alpha"


def test_defaults():
    albums = content.load_albums()
    alpha, beta = albums["alpha"], albums["beta"]
    assert alpha["companion"] is False
    assert beta["companion"] is True
    two = alpha["tracks"][1]
    assert two["id"] == "custom"
    assert two["sections"] == [] and two["notes"] == []
    assert alpha["allTracks"] is alpha["tracks"]


def test_track_id_slugged_from_title():
    assert content.load_albums()["alpha"]["tracks"][0]["id"] == "side-one"


def test_notes_and_sections_sorted_by_time():
    track = content.load_albums()["alpha"]["tracks"][0]
    assert [n["id"] for n in track["notes"]] == ["early", "late"]
    assert [s["id"] for s in track["sections"]] == ["head", "solo"]


def test_edited_false_without_overrides():
    track = content.load_albums()["alpha"]["tracks"][0]
    items = track["notes"] + track["sections"] + track["form"]
    assert all(i["edited"] is False for i in items)


def test_override_applied_and_flagged(overrides):
    overrides(
        {
            "alpha/side-one/early": {"t": 7.5},
            "alpha/side-one/head": {"start": 1.25},
            "alpha/side-one/form": {"anchor": 3.5, "beatsPerBar": 3},
        }
    )
    track = content.load_albums()["alpha"]["tracks"][0]
    early = next(n for n in track["notes"] if n["id"] == "early")
    head = next(s for s in track["sections"] if s["id"] == "head")
    assert early["t"] == 7.5 and early["edited"] is True
    assert head["start"] == 1.25 and head["edited"] is True
    assert track["form"][0]["anchor"] == 3.5 and track["form"][0]["beatsPerBar"] == 3
    assert track["form"][0]["edited"] is True
    late = next(n for n in track["notes"] if n["id"] == "late")
    assert late["edited"] is False


def test_override_reorders_notes(overrides):
    overrides({"alpha/side-one/early": {"t": 99}})
    track = content.load_albums()["alpha"]["tracks"][0]
    assert [n["id"] for n in track["notes"]] == ["late", "early"]


def test_load_overrides_missing_file():
    assert not content.OVERRIDES.exists()
    assert content.load_overrides() == {}


def test_save_override_creates_merges_and_leaves_no_tmp():
    content.save_override("alpha/side-one/early", {"t": 1.0})
    content.save_override("alpha/side-one/early", {"anchor": 2.0})
    content.save_override("alpha/side-one/head", {"start": 3.0})
    data = json.loads(content.OVERRIDES.read_text())
    assert data == {
        "alpha/side-one/early": {"t": 1.0, "anchor": 2.0},
        "alpha/side-one/head": {"start": 3.0},
    }
    assert list(content.OVERRIDES.parent.iterdir()) == [content.OVERRIDES]


def test_load_yaml():
    assert content.load_yaml("concepts.yaml") == [{"id": "chorus", "name": "The chorus"}]


SPANS = [
    {"id": "head", "start": 2.0, "name": "Blues", "bars": 12, "beatsPerBar": 4, "chords": ["C7"] * 12},
    {"id": "drums", "kind": "break", "start": 40},
    {"id": "back", "start": 60, "anchor": 61.5},
    {"id": "corners", "start": 80, "rows": [8, 7, 7], "chords": None},
    {"id": "vamp", "kind": "vamp", "start": 90, "mode": "E dorian"},
    {"id": "out", "kind": "free", "start": 95},
]


def test_old_form_is_one_span():
    form = content.load_albums()["alpha"]["tracks"][0]["form"]
    assert len(form) == 1
    assert form[0] | {"edited": False} == {"id": "form", "kind": "chorus", "bars": 12, "beatsPerBar": 4, "anchor": 2.0,
                                          "start": 2.0, "end": None, "perRow": 4, "edited": False}
    assert content.load_albums()["alpha"]["tracks"][1]["form"] == []


def test_spans_inherit_and_end():
    spans = content.form_spans(SPANS)
    head, drums, back, corners, vamp, out = spans
    assert [s["end"] for s in spans] == [40, 60, 80, 90, 95, None]
    assert head["anchor"] == 2.0 and back["anchor"] == 61.5
    assert "anchor" not in drums and "bars" not in drums
    assert back["bars"] == 12 and back["chords"] == ["C7"] * 12 and back["name"] == "Blues"
    assert corners["bars"] == 22 and corners["rows"] == [8, 7, 7] and corners["chords"] is None
    assert vamp["anchor"] == 90 and vamp["beatsPerBar"] == 4 and "chords" not in vamp
    assert "anchor" not in out


def test_span_override_by_id_before_inheritance():
    ov = {"t/x/head": {"beatsPerBar": 3}, "t/x/back": {"anchor": 62.0}}
    spans = content.form_spans(SPANS, ov, "t/x")
    assert spans[0]["edited"] and spans[2]["edited"] and not spans[1]["edited"]
    assert spans[2]["anchor"] == 62.0 and spans[2]["beatsPerBar"] == 3


def test_form_spans_do_not_touch_the_input():
    content.form_spans(SPANS)
    assert "end" not in SPANS[0] and "kind" not in SPANS[0]


def test_cache_returns_a_copy_until_the_file_changes(library):
    first = content.load_yaml("concepts.yaml")
    second = content.load_yaml("concepts.yaml")
    assert first == second and first is not second
    first[0]["name"] = "scribbled"
    assert content.load_yaml("concepts.yaml")[0]["name"] == "The chorus"
    path = library / "content" / "concepts.yaml"
    path.write_text("- {id: chorus, name: Renamed}\n")
    assert content.load_yaml("concepts.yaml") == [{"id": "chorus", "name": "Renamed"}]


def test_albums_cache_sees_new_file_and_override_save(library):
    assert list(content.load_albums()) == ["alpha", "beta"]
    (library / "content" / "albums" / "gamma.yaml").write_text("title: Gamma\nartist: T\nyear: 1970\ndir: x\ntracks: [{title: One, file: a.mp3}]\n")
    assert list(content.load_albums()) == ["alpha", "beta", "gamma"]
    assert content.load_albums()["alpha"]["tracks"][0]["notes"][0]["edited"] is False
    content.save_override("alpha/side-one/early", {"t": 7.0})
    note = content.load_albums()["alpha"]["tracks"][0]["notes"][0]
    assert note["t"] == 7.0 and note["edited"] is True


def test_c_loader_and_pure_loader_agree(library):
    import yaml

    text = (library / "content" / "albums" / "alpha.yaml").read_text()
    assert content.LOADER is getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    assert yaml.load(text, Loader=yaml.CSafeLoader) == yaml.load(text, Loader=yaml.SafeLoader) == content.parse_yaml(text)


def test_warm_fills_the_cache(library):
    content.forget()
    content.warm()
    keys = {k[0] for k in content._CACHE}
    assert {"albums", "yaml"} <= keys


def test_settled_file_is_parsed_once_and_a_fresh_one_every_time(library, monkeypatch):
    import os
    import time

    calls = []
    real = content.parse_yaml
    monkeypatch.setattr(content, "parse_yaml", lambda text: calls.append(1) or real(text))
    path = library / "content" / "concepts.yaml"
    content.load_yaml("concepts.yaml")
    content.load_yaml("concepts.yaml")
    assert len(calls) == 2  # just written: the file clock may not have moved yet
    old = time.time() - 10
    os.utime(path, (old, old))
    content.load_yaml("concepts.yaml")
    content.load_yaml("concepts.yaml")
    assert len(calls) == 3  # settled: one parse, then hits
    path.write_text("- {id: chorus, name: Renamed}\n")
    assert content.load_yaml("concepts.yaml")[0]["name"] == "Renamed"
    assert len(calls) == 4
