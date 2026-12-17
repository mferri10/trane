"""The historical layer: when the two records were made.

Factors, between records, all aligned:
  date         the distance between the first session dates: 1 on the same day, 0 from `DATE_SPAN_DAYS` on
  era:<slug>   the same era tag, weighted by how rare the era is, for two records made ten years apart at most
  style:<slug> the same style tag, weighted by how rare the style is

An era or a style stands on a record where stored sentences name the record so (`trane.v2.tags`). The layer reads
a record that `STYLE_MIN_SOURCES` independent sources name so, as a whole record, with no dissent: one sentence is a
detail, and a name given to one track does not speak for the record.

The date and the era say one thing twice: they are one family, so the layer counts the stronger of the two. The
styles are a family of their own. A distance in time is no opposition: this layer makes no oppositional factor.
"""

import collections

import datetime
import itertools

from trane.v2.connect import settings as S
from trane.v2.connect import texts
from trane.v2.connect.core import Library, factor, rarity

LAYER = "historical"
FAMILY = "when"


def _date(r: dict):
    """The first session date; with only a year, the middle of that year. (date, exact)."""
    if r["recorded_on"]:
        try:
            return datetime.date.fromisoformat(r["recorded_on"]), True
        except ValueError:
            pass
    return (datetime.date(r["year"], 7, 1), False) if r["year"] else (None, False)


def _apart(days: int) -> str:
    if days == 0:
        return "on the same day"
    if days < 60:
        return f"{days} days apart"
    if days < 730:
        return f"{round(days / 30.44)} months apart"
    return f"{days / 365.25:.1f} years apart"


def factors(lib: Library) -> list:
    out = []
    dates = {rid: _date(r) for rid, r in lib.records.items()}
    for x, y in itertools.combinations(sorted(lib.records), 2):
        (dx, ex), (dy, ey) = dates[x], dates[y]
        if dx is None or dy is None:
            continue
        days = abs((dx - dy).days)
        strength = 1.0 - days / S.DATE_SPAN_DAYS
        if strength <= 0:
            continue
        about = "" if ex and ey else " (one date is only a year)"
        years = sorted({dx.year, dy.year})
        out.append(factor(LAYER, "record", x, y, "date", strength, [f"record:{x}", f"record:{y}"],
                          f"recorded {_apart(days)} ({'–'.join(map(str, years))}){about}",
                          family=FAMILY, data={"days": days}, sides=(dx.isoformat(), dy.isoformat())))
    for tag, on in sorted(named(lib, "era").items()):
        name = lib.tags[tag]["name"]
        for x, y in itertools.combinations(sorted(on), 2):
            yx, yy = lib.records[x]["year"], lib.records[y]["year"]
            if yx and yy and abs(yx - yy) > S.ERA_MAX_YEARS:
                continue   # the last era has no end: 1965 and 2000 are no neighbours
            out.append(factor(LAYER, "record", x, y, f"era:{tag.split(':', 1)[1]}", S.ERA * rarity(len(on), lib.n),
                              [f"tagging:{on[x][0]}", f"tagging:{on[y][0]}"], f"both belong to the era “{name}”",
                              family=FAMILY, data={"era": tag, "name": name, "records": len(on)}))
    for tag, on in sorted(named(lib, "style").items()):
        name = lib.tags[tag]["name"]
        for x, y in itertools.combinations(sorted(on), 2):
            out.append(factor(LAYER, "record", x, y, f"style:{tag.split(':', 1)[1]}", S.STYLE * rarity(len(on), lib.n),
                              [f"tagging:{on[x][0]}", f"tagging:{on[y][0]}"], f"sources name both “{name.lower()}”",
                              family="style", data={"style": tag, "name": name, "records": len(on)}))
    return out


def named(lib: Library, type_: str) -> dict:
    """tag id -> {record: [tagging ids]}: the eras or styles that STYLE_MIN_SOURCES independent sources give to the
    whole record, from stored quotes, with no dissent."""
    source_of = {q["id"]: q["source"] for q in lib.quotes}
    found = collections.defaultdict(lambda: collections.defaultdict(list))
    families = collections.defaultdict(set)
    for g in lib.taggings:
        if lib.tags[g["tag"]]["type"] != type_ or g["origin"] != "quote" or g["track"] or g.get("dissent"):
            continue
        sid = source_of.get(g["origin_ref"][6:])
        if sid is None:
            continue
        found[g["tag"]][g["record"]].append(g["id"])
        families[(g["tag"], g["record"])].add(texts.family(lib, sid))
    out = {}
    for tag, on in found.items():
        kept = {rid: ids for rid, ids in on.items() if len(families[(tag, rid)]) >= S.STYLE_MIN_SOURCES}
        if len(kept) >= 2:
            out[tag] = kept
    return out
