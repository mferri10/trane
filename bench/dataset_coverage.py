"""Which tracks in the jazz folders on disk do the datasets cover? A title match, then a duration check.

Run: uv run python dataset_coverage.py > ../data/bench/coverage.txt
A match is a candidate. Only the bench tracks are verified against the audio (validate.py).
"""

import csv
import json
import re
import sqlite3
import subprocess

from common import DATASETS, MUSIC

FOLDERS = [
    "Sonny_Rollins__1956__Saxophone_Colossus", "Albert_Ayler_Trio__1964__Spiritual_Unity", "Miles_Davis__1959__Kind_of_Blue",
    "John_Coltrane__1959__Giant_Steps", "Thelonious_Monk__1957__Brilliant_Corners", "Charlie_Parker__2004__Complete_Jazz_at_Massey_Hall",
    "John_Coltrane__1961__Live_At_The_Village_Vanguard", "John_Coltrane__2008__A_Love_Supreme", "Charles_Mingus__1959__Mingus_Ah_Um",
    "Andrew_Hill__1964__Point_of_Departure", "Alice_Coltrane__1970__Journey_in_Satchidananda", "John_Coltrane__1998__Transcendence",
    "Ahmed__2026__Play_Monk", "Anthony_Braxton__1969__For_Alto", "Art_Ensemble_Of_Chicago__1982__Urban_Bushmen",
]


def norm(s: str) -> str:
    s = re.sub(r"^\d+[-.\s]*\d*[.\s-]*", "", s.lower())
    s = re.sub(r"\.(mp3|flac|m4a)$", "", s)
    s = s.replace("thelonious monk - ", "")
    return re.sub(r"[^a-z0-9]", "", s)


def dur(p) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout or 0)


def main():
    db = sqlite3.connect(DATASETS / "wjazzd.db")
    wj = {}
    for perf, title, rec in db.execute("select s.performer, s.title, r.recordtitle from solo_info s join record_info r on r.recordid=s.recordid"):
        wj.setdefault(norm(title), []).append(f"{perf} ({rec})")
    jsd = {}
    with open(DATASETS / "jsd" / "data" / "track_durations.csv") as fh:
        for row in csv.DictReader(fh):
            name = row["track_name"].rsplit("_", 1)[0]
            jsd[norm(name.split("_", 1)[1] if "_" in name else name)] = (row["track_name"], float(row["duration"]))
    jaah = {}
    for f in (DATASETS / "jaah" / "annotations").glob("*.json"):
        d = json.loads(f.read_text())
        jaah[norm(d["title"])] = (d["artist"], d["duration"])
    print(f"{'folder':48s} {'track':34s} {'dur':>6s}  wjazzd | jsd | jaah")
    n = covered = 0
    for folder in FOLDERS:
        p = MUSIC / folder
        if not p.exists():
            continue
        for f in sorted(p.iterdir()):
            if f.suffix.lower() not in (".mp3", ".flac", ".m4a"):
                continue
            n += 1
            k = norm(f.name)
            d = dur(f)
            hits = []
            if k in wj:
                hits.append("wjazzd:" + "; ".join(wj[k])[:60])
            if k in jsd:
                hits.append(f"jsd:{jsd[k][1]:.0f}s")
            if k in jaah:
                hits.append(f"jaah:{jaah[k][0]} {jaah[k][1]:.0f}s")
            if hits:
                covered += 1
                print(f"{folder[:48]:48s} {f.name[:34]:34s} {d:6.0f}  {' | '.join(hits)}")
    print(f"\n{covered} of {n} tracks in {len(FOLDERS)} folders have a title match in at least one dataset.")


if __name__ == "__main__":
    main()
