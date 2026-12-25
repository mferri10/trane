"""A synthetic library in tmp_path. No test touches the real content/, data/ or music."""

import json

import pytest
from starlette.testclient import TestClient

import trane.build as build
import trane.check as check
import trane.content as content
import trane.covers as covers
import trane.evidence.core as evidence
import trane.jellyfin as jellyfin
import trane.server as server
import trane.sources as sources
import trane.v2.build as v2_build
import trane.v2.portraits as portraits
import trane.ask.agent as ask_agent
import trane.ask.index as ask_index
import trane.ask.model as ask_model
import trane.v2.store as v2_store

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

RECORDS = """\
- {id: alpha, title: Alpha, artist: Tester, year: 1960, role: classic, album: alpha, featured: side-one,
   match: [tester, alpha]}
- {id: beta, title: Beta, artist: Tester, year: 1964, role: avant, cousin_of: alpha, album: beta,
   match: [tester, beta]}
- {id: gamma, title: Gamma, artist: Other, year: 1958, role: also, match: [other, folder]}
- {id: delta, title: Delta, artist: Nobody, year: 1962, role: classic, match: [nobody]}
"""

ERAS = """\
- {id: early, from: 1950, to: 1959, title: Early}
- {id: late, from: 1960, title: Late}
"""


@pytest.fixture(autouse=True)
def library(tmp_path, monkeypatch):
    # The login is off for every test but tests/test_login.py, which turns it on.
    monkeypatch.setenv("TRANE_AUTH", "0")
    monkeypatch.delenv("TRANE_MODELS", raising=False)   # the default: OpenAI (trane-a117)
    monkeypatch.setenv("TRANE_USERS", str(tmp_path / "data" / "users.sqlite"))
    monkeypatch.delenv("TRANE_SHELF", raising=False)
    # Jellyfin and the home link (trane-a95): no key, no token, no home .env; the home store in tmp.
    for name in ("TRANE_JELLYFIN_URL", "TRANE_JELLYFIN_KEY", "TRANE_JELLYFIN_ROOT", "TRANE_HOME_TOKEN", "TRANE_HOME_URL", "TRANE_SOURCE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(jellyfin, "_dotenv_cache", {})
    monkeypatch.setenv("TRANE_HOME_DB", str(tmp_path / "data" / "home.sqlite"))
    root = tmp_path / "content"
    (root / "albums").mkdir(parents=True)
    (root / "albums" / "alpha.yaml").write_text(ALPHA)
    (root / "albums" / "beta.yaml").write_text(BETA)
    (root / "concepts.yaml").write_text("- {id: chorus, name: The chorus}\n")
    (root / "pairings.yaml").write_text("- {id: pair, title: A pair}\n")
    (root / "records.yaml").write_text(RECORDS)
    (root / "eras.yaml").write_text(ERAS)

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
    monkeypatch.setattr(check, "ANALYSIS", analysis)
    monkeypatch.setattr(evidence, "EVIDENCE", tmp_path / "data" / "evidence")
    monkeypatch.setattr(server, "EVIDENCE", tmp_path / "data" / "evidence")
    monkeypatch.setattr(evidence, "ML_PYTHON", tmp_path / "no-ml-venv" / "python")
    monkeypatch.setattr(covers, "COVERS", tmp_path / "data" / "covers")
    monkeypatch.setattr(covers, "_transient", {})
    # The bundle builds into tmp on the first `/content/` read. No stamp carries over from another test.
    monkeypatch.setattr(build, "BUILD", tmp_path / "data" / "build")
    monkeypatch.setattr(build, "_BUILT", {"out": None, "content": None, "overrides": None})
    # The v2 bundle: none until a test builds or writes one. Never the bundle of the checkout.
    monkeypatch.setattr(v2_build, "BUILD", tmp_path / "data" / "build-v2")
    monkeypatch.setattr(v2_build, "_READ", {})

    def offline(url):
        raise AssertionError(f"network call in a test: {url}")

    monkeypatch.setattr(covers, "_get", offline)
    monkeypatch.setattr(portraits, "FOLDER", tmp_path / "data" / "portraits")
    monkeypatch.setattr(portraits, "PICKS", tmp_path / "portraits.yaml")
    monkeypatch.setattr(portraits, "_open", lambda url, data=None: offline(url))
    monkeypatch.setattr(sources, "SOURCES", tmp_path / "data" / "sources")
    monkeypatch.setattr(sources, "_oxylabs", offline)
    monkeypatch.setattr(sources, "_direct", lambda url, follow=True: offline(url))
    monkeypatch.setattr(ask_index, "INDEX", tmp_path / "data" / "ask" / "index.sqlite")
    monkeypatch.setattr(v2_store, "DB", tmp_path / "data" / "v2" / "trane.sqlite")
    monkeypatch.setattr(v2_store, "DIR", tmp_path / "data" / "v2")
    monkeypatch.setattr(ask_agent, "LOG", tmp_path / "data" / "ask" / "runs.jsonl")
    monkeypatch.setattr(ask_model, "_post", lambda body: offline("openrouter"))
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
