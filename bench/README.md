# Listening bench

The bench measures how well a method maps a recording: beats, bars, choruses, sections, who leads,
bass roots, and solo notes. It scores every method against the same truth set. The report is
`docs/listening-review.md`.

## Layout

| Path | Role |
|---|---|
| `tracks.yaml` | Seven tracks: five with dataset truth, two (free, irregular) run without truth |
| `truth.py` | Builds `truth/<track>.json` from WJazzD, JSD and JAAH, aligned to our files |
| `validate.py` | Checks each WJazzD alignment against chance |
| `truth/` | Truth files (committed) |
| `candidates/` | One runner per method. Each writes `data/bench/pred/<candidate>/<track>.json` |
| `score.py` | Scores every candidate. Writes `data/bench/scores.json` |
| `dataset_coverage.py` | Lists the tracks on disk with a title match in a dataset |

Generated data lives in `data/bench/` (datasets, stems, predictions, sheets, model answers). Git ignores it.

## Environments

- `bench/.venv` (uv project, Python 3.12): librosa, mir_eval, the scoring, the truth builder.
- `bench/.venvs/ml` (plain venv, Python 3.12, 5.7 GB): torch, Demucs, beat_this, basic-pitch (ONNX).
  basic-pitch is installed with `--no-deps`: its TensorFlow pin has no Python 3.12 wheel.

```
cd bench
uv sync
uv venv --python 3.12 .venvs/ml
VIRTUAL_ENV=.venvs/ml uv pip install torch torchaudio demucs "beat_this @ git+https://github.com/CPJKU/beat_this.git" soundfile librosa mir_eval pyyaml onnxruntime pretty_midi resampy mido
VIRTUAL_ENV=.venvs/ml uv pip install --no-deps basic-pitch
```

## Datasets

Download into `data/bench/datasets/`:

- `wjazzd.db` from https://jazzomat.hfm-weimar.de/download/downloads/wjazzd.db
- `jsd/`: `git clone https://github.com/stefan-balke/jsd`
- `jaah/`: `git clone https://github.com/MTG/JAAH`

## Run

```
uv run python truth.py                      # truth for the dataset tracks
uv run python validate.py                   # alignment check
uv run python candidates/baseline.py        # librosa and current
.venvs/ml/bin/python candidates/stems.py    # Demucs, ~3 min per long track
.venvs/ml/bin/python candidates/beat_this_run.py
uv run python candidates/stem_lanes.py      # stems, bassroot, bassroot-mix, bassroot-truthbars
.venvs/ml/bin/python candidates/transcribe.py
uv run python candidates/sheets.py          # sheets and digests for the blind reader
OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py clip
OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py full
uv run python score.py
```

The production stages (`trane/evidence`, since trane-a4) run as candidates too. From the repo root, with the
app's venv and the shared ML venv (`~/.local/share/trane/ml`, see `trane/evidence/requirements-ml.txt`):

```
uv run python bench/candidates/production.py   # prod-beats, prod-grid, prod-lanes, prod-notes, chart-phase
cd bench && uv run python score.py prod-beats prod-grid prod-lanes prod-notes chart-phase
```

Its evidence lands in `data/bench/evidence/<track>/`. `chart-phase` takes each tune's chart from the chords of
the first truth chorus and the truth sections as spans; it uses no anchor.

## Truth rules

- WJazzD solo notes are matched to our audio by pitch and time. That gives one speed and one offset per solo.
- JAAH is aligned by chroma DTW, then shifted onto the WJazzD beats (its beat marks lag on some tracks).
- Bar phase: WJazzD wins inside its solos. When JAAH's bars sit a whole number of beats off in every
  solo, JAAH is moved onto WJazzD's phase. When the offsets disagree, JAAH's downbeats outside the
  solos are not scored (`downbeat_uncertain`).
- Sections: WJazzD solo spans first, then JAAH parts, then JSD segments. Where JAAH and JSD name a
  different leader outside the WJazzD solos, the span is `disputed` and not scored.
