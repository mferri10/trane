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
    items = track["notes"] + track["sections"] + [track["form"]]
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
    assert track["form"]["anchor"] == 3.5 and track["form"]["beatsPerBar"] == 3
    assert track["form"]["edited"] is True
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
