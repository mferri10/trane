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
    assert content.timeline() == {"records": [], "eras": [], "intro": ""}


def test_intro(library, client):
    assert client.get("/api/timeline").json()["intro"] == ""
    (library / "content" / "intro.md").write_text("Before the first record.\n")
    assert client.get("/api/timeline").json()["intro"] == "Before the first record.\n"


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


def test_timeline(client):
    body = client.get("/api/timeline").json()
    rows = [(r["id"], r["year"], r["state"], r["cousin"], r["folder"]) for r in body["records"]]
    assert rows == [
        ("gamma", 1958, "owned", None, "Other__Folder"),
        ("alpha", 1960, "draft", "beta", "Tester__1960__Alpha"),
        ("delta", 1962, "not_owned", None, None),
        ("beta", 1964, "draft", "alpha", None),
    ]
    assert [e["id"] for e in body["eras"]] == ["early", "late"]
    assert body["eras"][1]["to"] is None


def test_timeline_checked_state(library, client):
    alpha = library / "content" / "albums" / "alpha.yaml"
    alpha.write_text(alpha.read_text().replace("dir:", "status: checked\ndir:"))
    states = {r["id"]: r["state"] for r in client.get("/api/timeline").json()["records"]}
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
    assert {r["id"]: r["heard"] for r in client.get("/api/timeline").json()["records"]}["alpha"] is None
    r = client.post("/api/heard/alpha")
    assert r.status_code == 200 and r.json()["record"] == "alpha"
    assert {r["id"]: r["heard"] for r in client.get("/api/timeline").json()["records"]}["alpha"] == r.json()["heard"]


def test_heard_keeps_the_first_date(library):
    content.mark_heard("alpha", "2026-01-01")
    content.mark_heard("alpha", "2026-02-02")
    assert content.load_trace() == {"alpha": "2026-01-01"}
    heard = {r["id"]: r["heard"] for r in content.timeline()["records"]}
    assert heard == {"alpha": "2026-01-01", "beta": None, "gamma": None, "delta": None}


def test_heard_unknown_album_404(client):
    assert client.post("/api/heard/nope").status_code == 404
