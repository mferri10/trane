"""The social layer: who made the two records, and where.

Factors, all between records and all aligned:
  person:<slug>    a player on both, weighted by the role on each (leader, front line, rhythm section, guest).
                   The leader is the artist of the record: a "featuring" credit makes no leader
  producer:<slug>  the same producer, weighted by how rare the producer is in the library
  place:<slug>     the same studio or venue (a place tag from MusicBrainz), weighted by how rare the place is
  session          the same first session date and a shared player

The evidence is the discography fact of each credit (`mb:…`, `legacy:…`) or the tagging of the place. The label
makes no factor yet: the store holds the label of the matched release, which is often a reissue label.
"""

import collections
import itertools
import math
import re

from trane.v2.connect import settings as S
from trane.v2.connect.core import Library, factor, rarity, title

LAYER = "social"


def _first(role: str) -> str:
    return re.split(r"[(;,/]", role, maxsplit=1)[0].strip().lower()


def _is_staff(role: str) -> bool:
    return _first(role) in S.STAFF


def _is_rhythm(role: str) -> bool:
    """True when every instrument of the role line is one of the rhythm section."""
    text = re.sub(r"\([^)]*\)", " ", role.lower())
    for horn in S.NOT_RHYTHM:
        if horn in text:
            return False
    parts = [p.strip() for p in re.split(r"[;,/]| and ", text) if p.strip()]
    return bool(parts) and all(any(re.search(rf"\b{re.escape(k)}\b", p) for k in S.RHYTHM) for p in parts)


def _few_tracks(role: str) -> bool:
    """True for a credit line that names one or two tracks in brackets, or says "only". A line that takes tracks
    away ("all but Naima", "not on Angels") is a whole credit."""
    m = re.search(r"\(([^)]*)\)", role)
    if not m:
        return False
    inside = m.group(1).lower()
    if " only" in f" {inside}" or inside.endswith("only"):
        return True
    if inside.startswith(("all but", "not on", "not credited", "with ", "some sources", "drum set")) or re.match(r"\d", inside):
        return False
    return inside.count(",") + inside.count(";") < S.GUEST_TITLES and "first " not in inside and " sides" not in inside


def _show(role: str) -> str:
    """A role as a line prints it: "drums (drum set)" is "drums"."""
    return re.sub(r"\s*\([^)]*\)", "", role.split(";")[0]).strip().lower()


def people(lib: Library) -> dict:
    """record -> {person tag: {cls, roles, facts, producer}}. `cls` is leader, front, rhythm, guest, or None for
    a person who only has a staff credit."""
    out: dict = collections.defaultdict(dict)
    for c in lib.credits:
        if lib.tags.get(c["tag"], {}).get("type") != "person":
            continue
        p = out[c["record"]].setdefault(c["tag"], {"roles": [], "tracks": set(), "whole": False, "facts": [], "staff_facts": [],
                                                    "producer": False, "leader": False, "only": False})
        role = c["role"] or ""
        if _first(role) == "leader":
            p["leader"] = True
            p["facts"].append(c["fact"])
            continue
        if _is_staff(role):
            p["staff_facts"].append(c["fact"])
            p["producer"] = p["producer"] or _first(role) == "producer"
            continue
        if role and role not in p["roles"]:
            p["roles"].append(role)
        if c["fact"] not in p["facts"]:
            p["facts"].append(c["fact"])
        if c["track"]:
            p["tracks"].add(c["track"])
        elif _few_tracks(role):
            p["only"] = True       # a line for one or two tracks: "bass (Bemsha Swing)", "tenor saxophone (Driva' Man only)"
        else:
            p["whole"] = True
    for rid, persons in out.items():
        artist = lib.records[rid]["artist"].lower()
        n = max(1, len(lib.by_record[rid]))
        for tag, p in persons.items():
            name = lib.tags[tag]["name"].lower()
            plays = bool(p["roles"]) or p["leader"]
            if not plays:
                p["cls"] = None
            elif name in artist or artist in name:
                p["cls"] = "leader"   # the artist of the record, or the band that carries the name ("Cecil Taylor Quartet")
            elif not p["whole"] and (p["only"] or p["tracks"]) and len(p["tracks"]) / n < S.GUEST_SHARE:
                p["cls"] = "guest"
            elif p["roles"] and all(_is_rhythm(r) for r in p["roles"]):
                p["cls"] = "rhythm"
            else:
                p["cls"] = "front"
    return out


def _person_line(lib, name: str, x: str, px: dict, y: str, py: dict) -> str:
    rx, ry = (_show(px["roles"][0]) if px["roles"] else ""), (_show(py["roles"][0]) if py["roles"] else "")
    if px["cls"] == "leader" and py["cls"] == "leader":
        return f"{name} leads both"
    if py["cls"] == "leader":
        x, px, rx, y, py, ry = y, py, ry, x, px, rx
    if px["cls"] == "leader":
        how = f"plays {ry} on" if ry else "plays on"
        guest = " as a guest" if py["cls"] == "guest" else ""
        return f"{name} leads {title(lib, 'record', x)} and {how} {title(lib, 'record', y)}{guest}"
    roles = f" ({rx})" if rx and rx == ry else (f" ({rx} on {title(lib, 'record', x)}, {ry} on {title(lib, 'record', y)})" if rx and ry else "")
    guest = [title(lib, "record", r) for r, p in ((x, px), (y, py)) if p["cls"] == "guest"]
    tail = f", as a guest on {' and '.join(guest)}" if guest else ""
    return f"{name} plays on both{roles}{tail}"


def factors(lib: Library) -> list:
    out = []
    who = people(lib)
    records = sorted(lib.records)

    # ---- a shared player, a shared producer
    produced = collections.Counter(tag for persons in who.values() for tag, p in persons.items() if p["producer"])
    for x, y in itertools.combinations(records, 2):
        shared = sorted(set(who.get(x, {})) & set(who.get(y, {})))
        players = []
        for tag in shared:
            px, py = who[x][tag], who[y][tag]
            name = lib.tags[tag]["name"]
            if px["cls"] and py["cls"]:
                players.append(tag)
                strength = math.sqrt(S.ROLE[px["cls"]] * S.ROLE[py["cls"]])
                side = lambda p: {"role": p["cls"], "plays": [_show(r) for r in p["roles"]]}  # noqa: E731
                out.append(factor(LAYER, "record", x, y, f"person:{tag.split(':', 1)[1]}", strength,
                                  px["facts"][:3] + py["facts"][:3], _person_line(lib, name, x, px, y, py),
                                  family=f"person:{tag}", data={"person": tag, "name": name}, sides=(side(px), side(py))))
            if px["producer"] and py["producer"]:
                out.append(factor(LAYER, "record", x, y, f"producer:{tag.split(':', 1)[1]}", S.PRODUCER * rarity(produced[tag], lib.n),
                                  px["staff_facts"][:2] + py["staff_facts"][:2], f"{name} produced both",
                                  family=f"producer:{tag}", data={"person": tag, "name": name, "records": produced[tag]}))
        rx, ry = lib.records[x], lib.records[y]
        if players and rx["recorded_on"] and rx["recorded_on"] == ry["recorded_on"]:
            out.append(factor(LAYER, "record", x, y, "session", S.SESSION, [f"record:{x}", f"record:{y}"],
                              f"both come from the session of {rx['recorded_on']}", data={"date": rx["recorded_on"]}))

    # ---- a shared studio or venue
    for tag, on in sorted(lib.tagged("place").items()):
        name = lib.tags[tag]["name"]
        for x, y in itertools.combinations(sorted(on), 2):
            out.append(factor(LAYER, "record", x, y, f"place:{tag.split(':', 1)[1]}", S.PLACE * rarity(len(on), lib.n),
                              [f"tagging:{on[x][0]}", f"tagging:{on[y][0]}"], f"both were recorded at {name}",
                              family=f"place:{tag}", data={"place": tag, "name": name, "records": len(on)}))
    return out
