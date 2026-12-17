"""The hand-made work links: `content/works-manual.yaml` (trane-a102).

Some recordings carry no work relation in MusicBrainz (*Play Monk*). A hand-made link gives such a track its works.
One entry per track:

    - track: ahmed-play-monk/bye-ya-epistrophy        # the track id in the store
      works:                                          # one work per tune; a medley has two
        - work: <MusicBrainz work id>
          title: Bye-Ya
          writers:                                    # as MusicBrainz gives them for the work
            - {name: Thelonious Monk, mbid: <MusicBrainz artist id>, role: composer}
      by: who made the link (a person, or a session on Marco's word)
      date: YYYY-MM-DD                                # when
      why: one line (the release names the tune)

The rules. A person, or a session on Marco's word, makes each link; the file shows who. The work id and its writers
come from MusicBrainz, looked up by hand, never from memory. Code never matches a tune by its title. A hand-made link
never replaces a link that MusicBrainz gives: the import skips the entry of a track that has a MusicBrainz work.

The fact of a row that an entry makes is `manual:works/<track id>`. The v2 check resolves it against this file.
"""

import datetime
import re

from trane import content
from trane.v2.store import WORK_ROLES

FILE = "works-manual.yaml"
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def fact(track: str) -> str:
    return f"manual:works/{track}"


def load() -> tuple[dict, list]:
    """(track id -> entry, problems). An entry with a problem is left out."""
    raw = content.load_yaml(FILE, []) or []
    out, problems = {}, []
    if not isinstance(raw, list):
        return {}, [f"{FILE}: not a list"]
    for n, e in enumerate(raw):
        why = _problem(e)
        where = f"{FILE} entry {n + 1}" + (f" ({e.get('track')})" if isinstance(e, dict) and e.get("track") else "")
        if why:
            problems.append(f"{where}: {why}")
        elif e["track"] in out:
            problems.append(f"{where}: a second entry for the track")
        else:
            out[e["track"]] = e
    return out, problems


def _problem(e) -> str | None:
    if not isinstance(e, dict):
        return "not a mapping"
    for k in ("track", "works", "by", "date", "why"):
        if not e.get(k):
            return f"no {k}"
    if "/" not in str(e["track"]):
        return "the track is not <record>/<slug>"
    if not isinstance(e["date"], datetime.date):
        try:
            datetime.date.fromisoformat(str(e["date"]))
        except ValueError:
            return "the date is not YYYY-MM-DD"
    if not isinstance(e["works"], list):
        return "works is not a list"
    for w in e["works"]:
        if not isinstance(w, dict) or not UUID.match(str(w.get("work", ""))):
            return "a work with no MusicBrainz work id"
        if not w.get("title"):
            return f"work {w['work']}: no title"
        for p in w.get("writers") or []:
            if not isinstance(p, dict) or not p.get("name") or not UUID.match(str(p.get("mbid", ""))):
                return f"work {w['work']}: a writer with no name or no MusicBrainz artist id"
            if p.get("role") not in WORK_ROLES:
                return f"work {w['work']}: the role of {p['name']} is not one of {', '.join(WORK_ROLES)}"
    return None
