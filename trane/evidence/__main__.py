"""Batch CLI. Runs the stale stages for each selected track. Never called from a request.

    uv run python -m trane.evidence [<album>[/<track>] ...] [--stages a,b] [--force] [--store] [--jobs N]

No selector means every content track. `--store` selects from the store of the new version: every audio file
of every record, `<record>/<slug>`. Stems take about 4x real time on CPU. A paid stage (`hearing`) runs only
when `--stages` names it. `--jobs` runs that many tracks at a time: use it for `hearing`, which waits on the
network, and never for a stage that fills the processor.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor

from trane.evidence import core


def one(t, names, force) -> None:
    if not t.audio.exists():
        print(f"{t.key}: audio missing, skipped", flush=True)
        return
    try:
        core.run(t, names, force=force)
    except core.Stop:
        raise
    except Exception as e:  # one bad track must not end a batch of hundreds
        print(f"{t.key}: FAILED {type(e).__name__}: {e}", flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(prog="trane.evidence")
    p.add_argument("select", nargs="*", help="<album> or <album>/<track>")
    p.add_argument("--stages", help="comma list; default all that cost nothing")
    p.add_argument("--force", action="store_true", help="re-run the named stages even when fresh")
    p.add_argument("--store", action="store_true", help="select from the store of the new version")
    p.add_argument("--jobs", type=int, default=1, help="tracks at a time")
    a = p.parse_args(argv)
    names = a.stages.split(",") if a.stages else None
    tracks = (core.select_store if a.store else core.select)(a.select)
    try:
        if a.jobs > 1:
            with ThreadPoolExecutor(max_workers=a.jobs) as pool:
                list(pool.map(lambda t: one(t, names, a.force), tracks))
        else:
            for t in tracks:
                one(t, names, a.force)
    except core.Stop as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
