"""Batch CLI. Runs the stale stages for each selected track. Never called from a request.

    uv run python -m trane.evidence [<album>[/<track>] ...] [--stages a,b] [--force]

No selector means every content track. Stems take about 4x real time on CPU.
"""

import argparse

from trane.evidence import core


def main(argv=None):
    p = argparse.ArgumentParser(prog="trane.evidence")
    p.add_argument("select", nargs="*", help="<album> or <album>/<track>")
    p.add_argument("--stages", help="comma list; default all")
    p.add_argument("--force", action="store_true", help="re-run the named stages even when fresh")
    a = p.parse_args(argv)
    names = a.stages.split(",") if a.stages else None
    for t in core.select(a.select):
        if not t.audio.exists():
            print(f"{t.key}: audio missing, skipped")
            continue
        core.run(t, names, force=a.force)


if __name__ == "__main__":
    main()
