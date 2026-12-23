"""Who stands on the Players page, and the portraits by id (trane-a112). No test reaches the network."""

import io
import json
import urllib.error
import urllib.parse

import pytest
from PIL import Image

from trane.v2 import build as v2_build
from trane.v2 import portraits as P
from trane.v2 import store
from trane.v2.ingest import stages as ST


def jpeg(w=1000, h=1000, color=(200, 40, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "JPEG")
    return buf.getvalue()


PEOPLE = {  # tag slug -> (name, mbid)
    "ann-lead": ("Ann Lead", "m-ann"), "bo-side": ("Bo Side", "m-bo"), "cy-once": ("Cy Once", "m-cy"), "dee-desk": ("Dee Desk", "m-dee"),
    "eli-king": ("Eli King", "m-eli"), "eli-king-trio": ("The Eli King Trio", "m-trio"), "loft-band": ("Loft Band", "m-loft"),
    "fay-quiet": ("Fay Quiet", None),
}
CREDITS = [  # record, tag slug, role
    ("one", "ann-lead", "leader"), ("one", "ann-lead", "tenor saxophone"), ("two", "ann-lead", "leader"),
    ("two", "ann-lead", "tenor saxophone (all but Dusk), flute (Dusk)"),
    ("one", "bo-side", "bass (Dusk)"), ("two", "bo-side", "double bass"),
    ("one", "cy-once", "piano"),
    ("one", "dee-desk", "producer"), ("two", "dee-desk", "engineer"),
    ("three", "eli-king-trio", "leader"), ("three", "eli-king", "piano; celeste on Dawn"), ("three", "eli-king", "piano"),
    ("four", "loft-band", "leader"), ("four", "cy-once", "liner notes"),
    ("four", "fay-quiet", "leader"), ("four", "fay-quiet", "producer"),
]


@pytest.fixture
def db(library):
    with store.writer() as conn:
        for n, r in enumerate(("one", "two", "three", "four")):
            conn.execute("INSERT INTO records (id, title, artist, year, seed, came_from) VALUES (?, ?, 'X', ?, 'test', 'test')", (r, r.title(), 1960 + n))
        for slug, (name, mbid) in PEOPLE.items():
            conn.execute("INSERT INTO tags (id, type, name, mbid) VALUES (?, 'person', ?, ?)", (f"person:{slug}", name, mbid))
        for record, slug, role in CREDITS:
            conn.execute("INSERT INTO credits (record, tag, role, fact) VALUES (?, ?, ?, 'test')", (record, f"person:{slug}", role))
    return library


def wall():
    conn = store.reader()
    try:
        return P.wall(conn)
    finally:
        conn.close()


# ---- who

def test_the_wall_takes_who_leads_or_plays_on_two(db):
    got = {p["tag"][7:]: p for p in wall()}
    # Not here: one record only (Cy), a producer (Dee), the band that Eli's name stands in.
    assert set(got) == {"ann-lead", "bo-side", "eli-king", "loft-band", "fay-quiet"}
    assert got["ann-lead"]["records"] == ["one", "two"] and got["ann-lead"]["instrument"] == "tenor saxophone" and got["ann-lead"]["family"] == "horn"
    assert (got["bo-side"]["instrument"], got["bo-side"]["family"]) == ("double bass", "bass")   # two names of one instrument
    assert got["eli-king"]["instrument"] == "piano" and not got["eli-king"]["band"]              # the band's lead is his
    assert got["loft-band"]["band"] and got["loft-band"]["family"] == "other"
    assert not got["fay-quiet"]["band"] and got["fay-quiet"]["instrument"] == ""                 # a person who leads, no instrument known


@pytest.mark.parametrize("role, names", [
    ("bass clarinet (Hat and Beard, Something Sweet); flute (Gazzelloni)", ["bass clarinet", "flute"]),
    ("piano; celeste on Pannonica", ["piano", "celeste"]),
    ("trombone; Johnny Dodds — clarinet; Baby Dodds — drums", ["trombone"]),
    ("tenor saxophone, percussion", ["tenor saxophone", "percussion"]),
    ("leader", []), ("producer", []), ("woodwind", []),
])
def test_the_instruments_of_a_credit(role, names):
    assert P.instruments(role) == names


@pytest.mark.parametrize("name, fam", [("bass", "bass"), ("double bass", "bass"), ("bass clarinet", "horn"), ("bass saxophone", "horn"), ("bass drum", "drums"),
                                       ("piano", "piano"), ("piano accordion", "other"), ("vibraphone", "piano"), ("harp", "other"), ("drums", "drums"), ("cornet", "horn")])
def test_the_family_of_an_instrument(name, fam):
    assert P.family(name) == fam


def test_the_name_that_a_to_z_reads():
    assert P.sort_name("McCoy Tyner", False) == "tyner mccoy"
    assert P.sort_name("Ray Brown Jr.", False) == "brown ray"
    assert P.sort_name("The Art Band", True) == "art band"
    assert P.sort_name("أحمد [Ahmed]", True) == "ahmed"


# ---- the fetch

class Web:
    """Wikidata and Commons, with what each was asked. `known`: MusicBrainz id -> (item, files)."""

    def __init__(self, known, items=None, broken=()):
        self.known, self.items, self.broken, self.asked, self.got = known, items or {}, set(broken), [], []

    def __call__(self, url, data=None):
        if url == P.WIKIDATA:
            self.asked.append(data["query"])
            rows = []
            for v, (item, files) in ({**self.known, **{q: (q, f) for q, f in self.items.items()}}).items():
                if f'"{v}"' in data["query"] or f"wd:{v} " in data["query"]:
                    rows += [{"v": {"value": v}, "item": {"value": f"http://w/entity/{item}"},
                              **({"img": {"value": "http://c/Special:FilePath/" + urllib.parse.quote(f)}} if f else {})} for f in files or [None]]
            return json.dumps({"results": {"bindings": rows}}).encode()
        if url == P.COMMONS:
            wide = "iiurlwidth" in data
            pages = {str(n): {"title": t, "imageinfo": [{
                "url": "http://c/full/" + t, "descriptionurl": "http://c/wiki/" + t, "width": 1000,
                **({"thumburl": f"http://c/{data['iiurlwidth']}/" + t} if wide else {}),
                "extmetadata": {"Artist": {"value": "<a href='x'>Pat  Photo</a>"}, "LicenseShortName": {"value": "CC BY 4.0"}, "LicenseUrl": {"value": "http://l"}}}]}
                for n, t in enumerate(data["titles"].split("|"))}
            return json.dumps({"query": {"pages": pages}}).encode()
        self.got.append(url)
        if any(b in url for b in self.broken):
            raise urllib.error.HTTPError(url, 429, "slow down", {}, None)
        return jpeg()


@pytest.fixture
def web(db, monkeypatch):
    w = Web({"m-ann": ("Q1", ["Ann.jpg", "A first.jpg"]), "m-bo": ("Q2", ["Bo.jpg"]), "m-eli": ("Q3", [])}, items={"Q9": ["Loft.jpg"]})
    monkeypatch.setattr(P, "_open", w)
    monkeypatch.setattr(P, "PAUSE", 0)
    monkeypatch.setattr(P.musicbrainz, "get", lambda path, params=None, **kw: {
        "relations": [{"url": {"resource": "https://www.wikidata.org/wiki/Q9"}}]} if path == "artist/m-loft" else None)
    return w


def test_the_fetch_asks_by_id_and_never_by_name(web):
    got = P.fetch(wall())
    assert got == {"new": ["person:ann-lead", "person:bo-side", "person:loft-band"], "none": ["person:eli-king", "person:fay-quiet"], "failed": []}
    assert not any(name in q for q in web.asked for name, _ in PEOPLE.values())
    index = P.index()
    assert index["person:ann-lead"] | {"day": ""} == {"file": "A first.jpg", "page": "http://c/wiki/File:A first.jpg", "author": "Pat Photo",
                                                       "licence": "CC BY 4.0", "licence_url": "http://l", "item": "Q1", "day": ""}
    assert index["person:loft-band"]["item"] == "Q9"      # Wikidata did not know the id: the link of MusicBrainz did
    assert all(u.startswith("http://c/960/") for u in web.got)     # a ready width under the file's own
    # A second run fetches nothing.
    web.got.clear()
    assert P.fetch(wall())["new"] == [] and web.got == []


def test_a_picture_that_fails_is_asked_for_again(web):
    web.broken = {"Bo.jpg"}
    got = P.fetch(wall(), echo=lambda line: None)
    assert got["failed"] == ["person:bo-side"] and set(P.index()) == {"person:ann-lead", "person:loft-band"}
    web.broken = set()
    assert P.fetch(wall())["new"] == ["person:bo-side"]


def test_a_hand_chooses_another_file(web):
    P.fetch(wall())
    P.PICKS.write_text("person:bo-side: {file: Better.jpg}\nperson:eli-king: {file: Eli.jpg}\n")
    assert P.fetch(wall())["new"] == ["person:bo-side", "person:eli-king"]
    assert P.index()["person:bo-side"]["file"] == "Better.jpg"
    assert P.fetch(wall())["new"] == []


def test_a_refusal_waits_and_tries_again(monkeypatch):
    monkeypatch.undo()
    waits, answers = [], [429, 200]

    def urlopen(req, timeout):
        assert req.get_header("User-agent") == P.AGENT and "github" not in P.AGENT
        if answers.pop(0) == 429:
            raise urllib.error.HTTPError(req.full_url, 429, "slow", {"Retry-After": "7"}, None)
        return io.BytesIO(b"fine")

    monkeypatch.setattr(P.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(P.time, "sleep", waits.append)
    assert P._open("http://x") == b"fine" and waits == [7]


# ---- the bundle

def test_the_crop_has_the_ratio_of_a_tile_and_stays_inside():
    for size, crop in (((1000, 1000), None), ((400, 900), None), ((1600, 900), None), ((1000, 1000), [0.8, 0.9, 0.5]), ((275, 220), [0.05, 0, 0.5]), ((300, 300), [0, 0, 1])):
        a, b, c, d = P.box(size, crop)
        assert 0 <= a < c <= size[0] and 0 <= b < d <= size[1] and abs((c - a) / (d - b) - 0.8) < 0.02


def test_the_bundle_carries_the_wall(web):
    P.fetch(wall())
    files = v2_build.build(check=False)
    out = v2_build.BUILD
    people = json.loads((out / "people.json").read_text())["people"]
    ann = next(p for p in people if p["tag"] == "person:ann-lead")
    assert (ann["from"], ann["to"], ann["profile"], ann["family"]) == (1960, 1961, False, "horn") and "mbid" not in ann
    assert ann["portrait"]["author"] == "Pat Photo" and ann["portrait"]["560"] in files
    with Image.open(out / ann["portrait"]["240"]) as im:
        assert im.size == (240, 300)
    assert next(p for p in people if p["tag"] == "person:eli-king")["portrait"] is None
    rec = json.loads((out / "record/one.json").read_text())
    assert {p["tag"][7:]: bool(p["portrait"]) for p in rec["personnel"]} == {"ann-lead": True, "bo-side": True, "cy-once": False, "dee-desk": False}
    assert json.loads((out / "tag/person/ann-lead.json").read_text())["portrait"] == ann["portrait"]
    # The next build links the same file; another crop is another name.
    v2_build.build(check=False)
    assert json.loads((out / "people.json").read_text())["people"] == people
    P.PICKS.write_text("person:ann-lead: {crop: [0, 0, 0.5]}\n")
    v2_build.build(check=False)
    again = next(p for p in json.loads((out / "people.json").read_text())["people"] if p["tag"] == "person:ann-lead")
    assert again["portrait"]["240"] != ann["portrait"]["240"] and not (out / ann["portrait"]["240"]).exists()


def test_a_broken_picture_leaves_the_initials(web):
    P.fetch(wall())
    (P.FOLDER / "bo-side.jpg").write_bytes(b"not a picture")
    v2_build.build(check=False)
    bo = next(p for p in json.loads((v2_build.BUILD / "people.json").read_text())["people"] if p["tag"] == "person:bo-side")
    assert bo["portrait"] is None


def test_the_ingest_fetches_and_never_stops_for_it(db, monkeypatch):
    lines = []

    class Ctx:
        db = None
        log = staticmethod(lines.append)

    monkeypatch.setattr(v2_build, "build", lambda: {"a": 1})
    monkeypatch.setattr(store, "backup", lambda: None)
    monkeypatch.setattr(P, "fetch_missing", lambda db, echo: {"new": ["x"], "none": [], "failed": []})
    ST.build(Ctx())
    assert lines[0].startswith("portraits: 1 new") and lines[-1].startswith("build: 1 files")

    def down(db, echo):
        raise urllib.error.URLError("no route")

    monkeypatch.setattr(P, "fetch_missing", down)
    ST.build(Ctx())
    assert "not fetched, URLError" in lines[-2] and lines[-1].startswith("build:")
