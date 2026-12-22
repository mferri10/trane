"""The map of the records (trane-a98): `trane.v2.layout` places every record, with no random part."""

import math

from trane.v2 import layout


def _records(n):
    return [{"id": f"r{i:02d}", "recorded_on": f"{1950 + i}-03-01", "year": 1950 + i} for i in range(n)]


# Two groups of five that connections join inside, one weak link between them, and two records with no connection.
PAIRS = ([(f"r0{a}", f"r0{b}", 2.0) for a in range(5) for b in range(a + 1, 5)]
         + [(f"r0{a}", f"r0{b}", 2.0) for a in range(5, 10) for b in range(a + 1, 10)]
         + [("r04", "r05", 0.5)])


def _dist(places, a, b):
    return math.dist(places[a], places[b])


def test_the_same_input_gives_the_same_map():
    records = _records(12)
    first = layout.place(records, PAIRS)
    assert layout.place(list(reversed(records)), list(reversed(PAIRS))) == first
    assert set(first) == {r["id"] for r in records}


def test_the_map_fills_the_long_side():
    places = layout.place(_records(12), PAIRS)
    xs, ys = [p[0] for p in places.values()], [p[1] for p in places.values()]
    assert min(xs) == 0 and max(xs) == 1 and min(ys) == 0 and max(ys) <= 1      # from nothing, x is the long side


def _apart(at, air_x=layout.AIR_X):
    """No two cards stand nearer than a card with its air (half a px of slack, and the rounding)."""
    ids = sorted(at)
    return all(abs(at[a][0] - at[b][0]) >= layout.CARD_W + air_x - 1 or abs(at[a][1] - at[b][1]) >= layout.CARD_H + layout.AIR_Y - 1
               for i, a in enumerate(ids) for b in ids[i + 1:])


def test_every_arrangement_gives_each_card_its_room():
    records = _records(12)
    got = layout.arrange(records, layout.place(records, PAIRS))
    assert got["card"] == {"w": layout.CARD_W, "h": layout.CARD_H}
    wide, tall, years = (got["places"][k] for k in ("wide", "tall", "years"))
    assert set(wide) == set(tall) == set(years) == {r["id"] for r in records}
    assert _apart(wide) and _apart(tall) and _apart(years, layout.YEAR_AIR)
    span = lambda at, k: max(p[k] for p in at.values()) - min(p[k] for p in at.values())   # noqa: E731
    assert span(wide, 0) > span(wide, 1) and span(tall, 1) > span(tall, 0)      # a phone gets the long side down
    # Two connected records stay nearer than two records of different groups.
    assert math.dist(wide["r00"], wide["r01"]) < math.dist(wide["r00"], wide["r07"])


def test_by_year_stands_each_card_in_the_column_of_its_year():
    records = _records(5) + [{"id": "r05", "recorded_on": None, "year": 1950}, {"id": "r06", "recorded_on": "1960-01-01", "year": 1960},
                             {"id": "r07", "recorded_on": "1961-05-05", "year": None}]
    got = layout.arrange(records, layout.place(records, []))
    cols = {c["year"]: c for c in got["years"]}
    assert [c["year"] for c in got["years"]] == list(range(1950, 1962))
    assert [y for y, c in cols.items() if not c["has"]] == [1955, 1956, 1957, 1958, 1959]
    assert all(c["w"] == (layout.YEAR_W if c["has"] else layout.EMPTY_W) for c in cols.values())
    assert cols[1950]["x"] == layout.YEAR_W / 2 and cols[1951]["x"] == layout.YEAR_W * 1.5
    assert cols[1960]["x"] == 5 * layout.YEAR_W + 5 * layout.EMPTY_W + layout.YEAR_W / 2
    years = got["places"]["years"]
    for r in records:
        assert years[r["id"]][0] == cols[layout._year(r)]["x"]
    assert years["r07"][0] == cols[1961]["x"]                                   # no year: the year of its date
    assert abs(years["r00"][1] - years["r05"][1]) >= layout.CARD_H + layout.AIR_Y - 1   # two cards of one year


def test_the_same_records_give_the_same_arrangements():
    records = _records(12)
    places = layout.place(records, PAIRS)
    assert layout.arrange(list(reversed(records)), places) == layout.arrange(records, places)
    assert layout.arrange([], {}) == {"card": {"w": layout.CARD_W, "h": layout.CARD_H}, "places": {"wide": {}, "tall": {}, "years": {}}, "years": []}
    one = layout.arrange(_records(1), {"r00": [0.5, 0.0]})
    assert set(one["places"]["wide"]) == {"r00"} and len(one["years"]) == 1


def test_connected_records_sit_nearer_than_the_others():
    places = layout.place(_records(12), PAIRS)
    inside = [_dist(places, f"r0{a}", f"r0{b}") for a in range(5) for b in range(a + 1, 5)]
    across = [_dist(places, f"r0{a}", f"r0{b}") for a in range(5) for b in range(5, 10)]
    assert max(inside) < min(across)
    # The weak link joins the two groups by its two ends.
    assert _dist(places, "r04", "r05") == min(across)


def test_a_record_with_no_connection_has_a_place_at_the_rim():
    places = layout.place(_records(12), PAIRS)
    joined = [places[f"r{i:02d}"] for i in range(10)]
    cx, cy = sum(p[0] for p in joined) / 10, sum(p[1] for p in joined) / 10
    far = max(math.dist(p, (cx, cy)) for p in joined)
    for lone in ("r10", "r11"):
        assert math.dist(places[lone], (cx, cy)) > far * 0.8


def test_a_new_record_moves_the_map_little():
    records = _records(12)
    old = layout.place(records, PAIRS)
    more = records + [{"id": "r12", "recorded_on": "1957-01-01", "year": 1957}]
    new = layout.place(more, PAIRS + [("r12", "r01", 1.5), ("r12", "r02", 1.5)], old)
    moves = [_dist({"a": old[i], "b": new[i]}, "a", "b") for i in old]
    assert sum(moves) / len(moves) < 0.08 and max(moves) < 0.3
    # It sits with the records it is connected to.
    assert _dist(new, "r12", "r01") < _dist(new, "r12", "r07")
    # From nothing, the same records give one map again and again.
    assert layout.place(more, PAIRS + [("r12", "r01", 1.5), ("r12", "r02", 1.5)]) == layout.place(more, PAIRS + [("r12", "r02", 1.5), ("r12", "r01", 1.5)])


def test_few_records():
    assert layout.place([], []) == {}
    assert layout.place(_records(1), []) == {"r00": [0.5, 0.0]}
    two = layout.place(_records(2), [("r00", "r01", 1.0)])
    assert sorted(p[0] for p in two.values()) == [0.0, 1.0]
    assert set(layout.place(_records(3), [])) == {"r00", "r01", "r02"}


def test_when_reads_a_date_or_a_year():
    assert layout.when("1959-03-02", 1959) == 1959 + 2 / 12 + 1 / 365
    assert layout.when(None, 1964) == 1964.0 and layout.when(None, None) == 1960.0
