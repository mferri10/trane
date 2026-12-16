"""A second encoding of the bench records, for the test "a measure survives another pressing" (trane-a87).

Run from bench/: <ml python> second.py
The library holds no recording in two pressings (no MusicBrainz recording sits on two tracks). So the bench makes
a stand-in from each record of `tracks` and `free` in tracks.yaml: 4 dB more treble, 3 dB less bass, 6 dB quieter,
and a new mp3 at 96 kb/s. Writes data/bench/second/<id>.mp3. The id of such a track is `second-<id>`.
It is not a different pressing: the speed and the source tape are the same. A real second pressing may differ more.
"""

import subprocess

import yaml

from common import BENCH, DATA, MUSIC

OUT = DATA / "second"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cat = yaml.safe_load((BENCH / "tracks.yaml").read_text())
    for t in cat["tracks"] + cat.get("free", []):
        dest = OUT / f"{t['id']}.mp3"
        if not dest.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(MUSIC / t["audio"]), "-vn", "-map_metadata", "-1",
                            "-af", "treble=g=4,bass=g=-3,volume=-6dB", "-b:a", "96k", str(dest)], check=True)
            print(dest.name, flush=True)


if __name__ == "__main__":
    main()
