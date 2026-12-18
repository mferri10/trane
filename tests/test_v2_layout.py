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


def test_the_map_fills_the_long_side_and_keeps_points_apart():
    places = layout.place(_records(12), PAIRS)
    xs, ys = [p[0] for p in places.values()], [p[1] for p in places.values()]
    assert min(xs) == 0 and max(xs) == 1 and min(ys) == 0 and max(ys) <= 1      # from nothing, x is the long side
    ids = sorted(places)
    # No two covers sit on each other in the box of the page.
    assert all(math.hypot(places[a][0] - places[b][0], (places[a][1] - places[b][1]) * layout.ASPECT) > 0.03
               for i, a in enumerate(ids) for b in ids[i + 1:])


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
