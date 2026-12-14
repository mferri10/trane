"""The canon count (trane-a88): parsers, filters and caps, and the canon check. No network."""

from trane import canon, check


def test_section_matches_markers_across_blank_lines():
    text = "head\nCore collection\n\nCannonball Adderley\nSomethin' else\n|\nfoot"
    assert canon.section(text, "Core collection\nCannonball", None).startswith("Core collection")


def test_parse_ranked_keeps_a_title_that_looks_like_a_year():
    text = "header\n41\nHugh Hopper\n1984\n1973\n42\nBetty Davis\nThey say I'm different\n1974\n"
    rows = canon.parse_ranked(text)
    assert [(r["artist"], r["title"], r["year"]) for r in rows] == []  # ranks must start at 1
    text = "header\n1\nHugh Hopper\n1984\n1973\n2\nBetty Davis\nThey say I'm\ndifferent\n1974\n"
    rows = canon.parse_ranked(text)
    assert [(r["artist"], r["title"], r["year"]) for r in rows] == [
        ("Hugh Hopper", "1984", 1973), ("Betty Davis", "They say I'm different", 1974)]


def test_parse_dash_reads_both_orders_and_only_the_top_100():
    text = "Miles Davis - Kind of Blue\n1\nA Love Supreme - John Coltrane\n2\nSome Other List - By Date\n738\n"
    rows = canon.parse_dash(text)
    assert [(r["artist"], r["title"], r["rank"]) for r in rows] == [
        ("Miles Davis", "Kind of Blue", 1), ("A Love Supreme", "John Coltrane", 2)]
    assert all(r["either"] for r in rows)


def test_surname_drops_the_band_words():
    assert canon.surname("Albert Ayler Trio") == "ayler"
    assert canon.surname("Duke Ellington and His Orchestra") == "ellington"
    assert canon.surname("Thelonious Monk") == "monk"


def rec(artist, year, score=1, tags=(), held=None, vocal=False):
    k = f"pre:{canon.leader_name(artist)}" if year < canon.PRE_BEBOP_YEAR else f"x:{artist}|{year}"
    return {"key": k, "artist": artist, "leader": artist, "year": year, "score": score, "tags": list(tags),
            "held": held, "vocal": vocal, "drop": ""}


def test_drop_reason_fusion_deny_and_electric_miles():
    assert canon.drop_reason(rec("Weather Report", 1977, tags=["jazz fusion"])).startswith("fusion")
    assert canon.drop_reason(rec("Sarah Vaughan", 1954, tags=["pop"])) == ""
    assert canon.drop_reason(rec("Miles Davis", 1970, tags=["jazz fusion"])) == ""
    assert canon.drop_reason(rec("Miles Davis", 1981, tags=["jazz fusion"])).startswith("fusion")
    assert canon.drop_reason(rec("Kamasi Washington", 2015)) == "deny list"
    assert canon.drop_reason(rec("Weather Report", 1977, tags=["jazz fusion"], held="x")) == ""


def test_caps_leader_pre_bebop_and_vocal():
    held = [rec("John Coltrane", 1959 + i, held=f"c{i}") for i in range(5)]
    old = [rec(f"Old {i}", 1930) for i in range(10)]
    ranked = held + [rec("John Coltrane", 1965)] + old + [rec(f"New {i}", 1960) for i in range(20)] + [
        rec("Ella Fitzgerald", 1956, vocal=True)]
    canon.apply_caps(ranked)
    assert ranked[5]["cap"].startswith("leader cap")
    assert sum(1 for r in old if not r["cap"]) == canon.PRE_BEBOP_CAP
    assert ranked[-1]["cap"] == "vocal outside the top 20"


def test_check_canon_flags_missing_held_and_bad_ids():
    records = [{"id": "kind-of-blue"}]
    good = {"id": "x", "artist": "A", "title": "T", "year": 1960, "mbid": "0" * 8 + "-0000-0000-0000-" + "0" * 12,
            "lists": ["ratliff"], "by_hand": False}
    out = []
    check.check_canon([good, dict(good, id="x", mbid="nope", lists=["bogus"])], records, out)
    text = "\n".join(out)
    assert "duplicate id x" in text
    assert "held record kind-of-blue is missing" in text
    assert "not a MusicBrainz id" in text
    assert "unknown lists" in text
    assert "not 100" in text


def test_box_key_joins_box_sets_but_not_other_titles():
    assert canon.box_key("Miles Davis", "The Complete In a Silent Way Sessions") == canon.box_key("Miles Davis", "In a Silent Way")
    assert canon.box_key("Sonny Rollins", "Saxophone Colossus and More") == canon.box_key("Sonny Rollins", "Saxophone Colossus")
    assert canon.box_key("Ornette Coleman", "Ornette on Tenor") != canon.box_key("Ornette Coleman", "Ornette!")


def test_leader_name_and_pre_bebop_span():
    assert canon.leader_name("Louis Armstrong and His Hot Five") == "louis armstrong"
    assert canon.leader_name("Bill Coleman") != canon.leader_name("Ornette Coleman")
    assert canon.surname("The Ornette Coleman Double Quartet") == "coleman"
    assert not canon.pre_bebop({"title": "The Complete Savoy and Dial Studio Recordings 1944-1948", "year": 1944})
    assert canon.pre_bebop({"title": "Hot Fives", "year": 1925})
