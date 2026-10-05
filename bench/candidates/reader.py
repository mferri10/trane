"""The blind reader: a fresh Claude session reads digests or sheets and answers the clip questions.

  uv run python candidates/reader.py pack <dir>             copy digests and sheets for every clip window to <dir>
  uv run python candidates/reader.py score <answers.json> <name>   score the reader's answers like an audio-model clip

The reader sees only <dir>: no truth, no audio. Its answers use the clip JSON of audio_llm.py,
with times in track seconds. Scores go to data/bench/llm/clip_results.json under the given name.
"""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from candidates.audio_llm import LLM, TITLES, score_clip, windows  # noqa: E402
from common import DATA, load_truth, tracks, write_json  # noqa: E402

QUESTION = """For each window file, answer with one JSON object keyed by the window name ("<track>@<start>"):
{
 "instruments": [instruments you believe play anywhere in the window],
 "lead_changes": [{"t": track seconds, "lead": one of head, sax, trumpet, piano, bass, drums, trade, collective}],
 "tempo_bpm": the quarter-note tempo,
 "feel": "swing" | "latin" | "straight" | "ballad" | "free",
 "pulse": "steady" | "rubato" | "free",
 "chorus_starts": [track seconds where bar 1 of a chorus falls]
}
"lead" is who carries the music: "head" when the band plays the composed theme together, otherwise the soloist.
The first lead_changes entry is at the window start and names who leads there.
"""


def pack(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    index = []
    for t in tracks():
        try:
            tr = load_truth(t["id"])
        except FileNotFoundError:
            continue
        for start, dur in windows(tr):
            name = f"{t['id']}@{start:.1f}"
            for ext in ("txt", "png"):
                src = DATA / "sheets" / t["id"] / f"{start:.1f}.{ext}"
                if src.exists():
                    shutil.copy(src, dest / f"{name}.{ext}")
            index.append(f"- {name}: {TITLES[t['id']]}, track seconds {start:.1f} to {start + dur:.1f}")
    (dest / "TASK.md").write_text("# Windows\n\n" + "\n".join(index) + "\n\n# Question\n\n" + QUESTION)
    print(f"packed {len(index)} windows into {dest}")


def score(answers: Path, name: str) -> None:
    ans = json.loads(answers.read_text())
    res_path = LLM / "clip_results.json"
    res = json.loads(res_path.read_text()) if res_path.exists() else {}
    for key, a in ans.items():
        tid, start = key.split("@")
        start = float(start)
        tr = load_truth(tid)
        # The reader answers in track seconds; the clip scorer wants seconds from the window start.
        local = dict(a)
        local["lead_changes"] = [{**c, "t": float(c["t"]) - start} for c in a.get("lead_changes", []) if "t" in c]
        local["chorus_starts"] = [float(c) - start for c in a.get("chorus_starts", []) if isinstance(c, (int, float))]
        res[f"{name}|{tid}|{start}"] = {"answer": a, "score": score_clip(tr, start, 60.0, local)}
    write_json(res_path, res)
    print(f"scored {len(ans)} windows as {name}")


if __name__ == "__main__":
    {"pack": lambda: pack(Path(sys.argv[2])), "score": lambda: score(Path(sys.argv[2]), sys.argv[3])}[sys.argv[1]]()
