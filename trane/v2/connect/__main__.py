"""`uv run python -m trane.v2.connect <command>`: see the package docstring."""

import argparse
import json
from pathlib import Path

from trane.v2 import store
from trane.v2.connect import aggregate, classify, critical, nominate
from trane.v2.connect import settings as S
from trane.v2.connect.core import passes


def packs_in(folder: Path | None) -> dict:
    """record -> the slug of its featured track, from the pack files of a folder (`<record>.json`, or
    `<record>.<reader>.json`: the first by name)."""
    out = {}
    for p in sorted(folder.glob("*.json")) if folder else []:
        try:
            pack = json.loads(p.read_text())
        except ValueError:
            continue
        rid = (pack.get("facts") or {}).get("id") or p.name.split(".")[0]
        if pack.get("featured") and rid not in out:
            out[rid] = pack["featured"]
    return out


def show(record: str, tracks: bool) -> None:
    conn = store.reader()
    grain = "track" if tracks else "record"
    like = f"{record}/%" if tracks else record
    rows = conn.execute(
        "SELECT * FROM connections WHERE grain = ? AND (a LIKE ? OR b LIKE ?) ORDER BY max(aligned, oppositional) DESC", (grain, like, like)).fetchall()
    for direction in ("aligned", "oppositional"):
        print(f"== {direction}")
        for c in sorted(rows, key=lambda c: -c[direction]):
            if not passes(grain, direction, c[direction], json.loads(c["layers"])):
                continue
            print(f"  {c[direction]:.2f}  {c['a']} — {c['b']}")
            for layer, line in json.loads(c["lines"]).items():
                print(f"        {layer:10s} {line}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="The connection engine.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="compute everything and write the store")
    r.add_argument("--no-classes", action="store_true", help="ignore the readings of the model: every linking text is aligned")
    r.add_argument("--packs", type=Path, default=None, help="a folder of source packs: each names the featured track of its record")
    c = sub.add_parser("classify", help="read the linking quotes and passages with a model")
    c.add_argument("--budget", type=float, required=True, help="USD: the run stops before the ledger crosses it")
    c.add_argument("--model", default=None)
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--again", choices=(*critical.RELATIONS, "all"), default=None, help="read the texts of this relation again")
    s = sub.add_parser("show", help="print the connections of one record")
    s.add_argument("record")
    s.add_argument("--tracks", action="store_true")
    n = sub.add_parser("nominate", help="find the pairs of records that one chapter treats together, and store them")
    n.add_argument("--show", action="store_true", help="print the best pairs of the store; compute nothing")
    n.add_argument("--most", type=int, default=50)
    a = ap.parse_args(argv)
    if a.cmd == "run":
        res = aggregate.run(packs=packs_in(a.packs), use_classes=False if a.no_classes else None)
        print(res.counts)
    elif a.cmd == "nominate":
        if not a.show:
            print(nominate.run())
        print(nominate.show(a.most))
    elif a.cmd == "classify":
        print(classify.run(a.budget, a.model, dry_run=a.dry_run, again=a.again))
    else:
        show(a.record, a.tracks)


if __name__ == "__main__":
    main()
