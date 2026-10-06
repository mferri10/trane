"""A synthetic library in tmp_path. No test touches the real content/, data/ or music."""

import json

import pytest
from starlette.testclient import TestClient

import trane.content as content
import trane.server as server

ALPHA = """\
title: Alpha
artist: Tester
year: 1960
dir: Tester__1960__Alpha
blurb: The first album.
tracks:
  - title: Side One!
    file: "01 side one.mp3"
    form:
      id: form
      bars: 12
      beatsPerBar: 4
      anchor: 2.0
    sections:
      - {id: solo, start: 30, end: 60, label: Solo}
      - {id: head, start: 0, end: 30, label: Head}
    notes:
      - {id: late, t: 50, title: Late}
      - {id: early, t: 5, title: Early}
  - id: custom
    title: Side Two
    file: "02 side two.mp3"
"""

BETA = """\
title: Beta
artist: Tester
year: 1964
dir: Tester__1964__Beta
companion: true
tracks:
  - title: Only
    file: "01 only.mp3"
"""


@pytest.fixture(autouse=True)
def library(tmp_path, monkeypatch):
    root = tmp_path / "content"
    (root / "albums").mkdir(parents=True)
    (root / "albums" / "alpha.yaml").write_text(ALPHA)
    (root / "albums" / "beta.yaml").write_text(BETA)
    (root / "concepts.yaml").write_text("- {id: chorus, name: The chorus}\n")
    (root / "pairings.yaml").write_text("- {id: pair, title: A pair}\n")

    music = tmp_path / "music"
    (music / "Tester__1960__Alpha").mkdir(parents=True)
    (music / "Tester__1960__Alpha" / "01 side one.mp3").write_bytes(b"ID3fake")
    (music / "Other__Folder").mkdir()
    (music / "stray.txt").write_text("not a folder")

    analysis = tmp_path / "analysis"
    (analysis / "alpha").mkdir(parents=True)
    (analysis / "alpha" / "side-one.json").write_text(json.dumps({"tempo": 120}))

    overrides = tmp_path / "data" / "overrides.json"

    monkeypatch.setattr(content, "CONTENT", root)
    monkeypatch.setattr(content, "OVERRIDES", overrides)
    monkeypatch.setattr(content, "MUSIC_ROOT", music)
    # server.py binds these names at import; patching content alone does not reach it.
    monkeypatch.setattr(server, "MUSIC_ROOT", music)
    monkeypatch.setattr(server, "ANALYSIS", analysis)
    return tmp_path


@pytest.fixture
def overrides(library):
    def write(data):
        content.OVERRIDES.parent.mkdir(parents=True, exist_ok=True)
        content.OVERRIDES.write_text(json.dumps(data))

    return write


@pytest.fixture
def client():
    return TestClient(server.app)
