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
| `clips.py` | Builds the clip set of the reader bench: 60 s clips, their edits and the truth of each |
| `doctor.py` | The four edits of a clip (cut, speed, mute, swap) and what each does to the truth |
| `candidates/audio_llm.py` | Sends the clips to hearing models (models that take audio in). Keeps a spend ledger |
| `candidates/code_reader.py` | The code stack answers the same clips in the same shape |
| `listen_score.py` | Scores every reader. Writes `data/bench/listen_scores.json` |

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
- `jazzsamba/JazzSAMBA/`: Zenodo record `10.5281/zenodo.24626406`. Take `JazzSAMBA-catalog.zip`,
  `JazzSAMBA-async.zip` (10.8 GB) and `JazzSAMBA-async-derived.zip`, and unzip them into that one folder.
  The licence is CC BY-NC-SA 4.0: the bench reads the files, and none of them enters git or the app.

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
uv run python score.py                      # hearing models: see "The reader bench" below
```

The production stages (`trane/evidence`, since trane-a4) run as candidates too. From the repo root, with the
app's venv and the shared ML venv (`~/.local/share/trane/ml`, see `trane/evidence/requirements-ml.txt`):

```
uv run python bench/candidates/production.py   # prod-beats, prod-grid, prod-lanes, prod-notes, chart-phase
cd bench && uv run python score.py prod-beats prod-grid prod-lanes prod-notes chart-phase
```

Its evidence lands in `data/bench/evidence/<track>/`. `chart-phase` takes each tune's chart from the chords of
the first truth chorus and the truth sections as spans; it uses no anchor.

## The reader bench

A reader is a way to get facts from audio: a hearing model, or the code stack. The reader bench asks
which reader gives each fact that the connections need: the instruments, the leader, the pulse, the tempo,
what the bass does, how fast the harmony moves, the form. Code is the judge; no ear is.

```
uv run python truth.py                                   # the truth files gain `chords` and `lineup_wjazzd`
uv run python clips.py                                   # 106 clips into data/bench/clips/ (Demucs for the mutes)
uv run python clips.py full                              # nine whole tracks
OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py listen astra --edit base --sends 3
OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py listen astra            # the edited clips, once
OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py listen astra --titled --edit base --edit speed --edit swap --edit mute
OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py listen astra --full
uv run python candidates/audio_llm.py spend              # tokens and USD per minute of audio, per reader
cd .. && uv run python bench/candidates/code_reader.py   # the code stack, about 40 s per clip
cd bench && uv run python listen_score.py
```

- **Clips.** Three kinds of track, in `tracks.yaml`: `tracks` with dataset truth (three clips each), `samba`
  (JazzSAMBA songs, two clips each) and the tracks with no truth (`no_truth` and `free`, two clips each).
  A clip starts 20 s before a change of leader, where the truth knows one.
- **Truth by construction.** A JazzSAMBA song is recorded one instrument at a time. Its mix is the plain sum
  of its stems. So the bench knows when each instrument sounds, and a muted stem leaves nothing behind.
- **Doctored audio.** The first clip of every track gets four edits. The edit is the truth: the answer to
  the edited clip must differ from the answer to the base clip in the way the edit says. This test needs
  no dataset, so it is the only test on a free track.
  - `cut`: the first 10 s are gone. Every time moves by 10 s.
  - `speed`: 5 % faster. The audio is resampled, so the pitch rises by 0.84 semitone. The tempo rises by 5 %.
  - `mute`: one instrument is silent from 20 s to 50 s. On a record the stem comes from Demucs, and it bleeds.
  - `swap`: the two halves change places.
- **No title.** The prompt names no recording. A model that knows the title can answer from memory.
- **Memory probe.** `--titled` sends the doctored clips again with the title. The score counts the answers
  that go back to the original record.
- **Repeatability.** `--sends 3` sends a clip three times. An answer that changes between sends is not a
  measurement.
- **Spend.** The ledger `data/bench/llm/spend.jsonl` records the tokens and the cost of every call. A run
  stops before the total passes `CAP_USD`. No call caps the output tokens.
- **The code stack** runs the production `stems`, `beats`, `curves` and `lanes` stages on each clip. Plain
  rules turn them into the same answer. It names horns as one family, so its instrument scores fold the horns.

## Truth rules

- WJazzD solo notes are matched to our audio by pitch and time. That gives one speed and one offset per solo.
- JAAH is aligned by chroma DTW, then shifted onto the WJazzD beats (its beat marks lag on some tracks).
- Bar phase: WJazzD wins inside its solos. When JAAH's bars sit a whole number of beats off in every
  solo, JAAH is moved onto WJazzD's phase. When the offsets disagree, JAAH's downbeats outside the
  solos are not scored (`downbeat_uncertain`).
- Sections: WJazzD solo spans first, then JAAH parts, then JSD segments. Where JAAH and JSD name a
  different leader outside the WJazzD solos, the span is `disputed` and not scored.

## The writing bench

`bench/writing/` tests the writing of the new version on three records with heavy, medium and thin stored literature (`records.yaml`). Marco is the judge: he reads the new texts beside the present ones. The rules are in `docs/writing-guide.md`. Run from the repo root, with the main environment (no bench environment is needed):

```
uv run python bench/writing/run.py pack [--reader flash|astra] [--record ID] [--again]   # the source packs
uv run python bench/writing/run.py compare                                              # the two readers, in numbers
uv run python bench/writing/hear.py [--record ID] [--track SLUG]                        # the section maps of the hearing model
uv run python bench/writing/run.py write --round N [--effort low] [--essay 500] [--featured 200] [--note 60] [--max-notes 5] [--max-form 2] [--only notes] [--hearing 2]
uv run python bench/writing/run.py pages --round N                                      # the reading pages
uv run python bench/writing/run.py cost                                                 # the ledger
```

| Path | Role |
|---|---|
| `writing/records.yaml` | The three records |
| `writing/run.py` | The runner and the reading page |
| `writing/packs/<record>.<reader>.json` | The source packs (committed) |
| `writing/rounds/<N>/<record>.json` | The texts of a round, with the result of the check of each |
| `writing/rounds/<N>/rules.md` | The prompts and the limits that wrote the round |
| `writing/ledger.jsonl` | One line per model call: tokens in, tokens out, reasoning tokens, USD |
| `writing/hear.py` | Sends each track once to the hearing reader (Gemini 4 Carbon, low reasoning; no title in the prompt) for a section map |
| `writing/hearing/<record>.json` | The section maps (committed). `write --hearing` gives them to the notes |

A reader is the model that extracts the claims of a pack: `flash` (`deepseek/deepseek-v4.1-flash`) or `astra` (`openai/gpt-6.3-astra`). Both read the same passages. The verified claims of each reading stay in `data/bench/writing/reads/` (ignored by git), so a pack can be grouped again with no new reading. The reading pages are generated into `data/bench/writing/pages/round-<N>/` (ignored by git): one page per record, the new texts on the left and the present texts on the right, and the cost of the record on top.

No call starts once the ledger holds `CAP_USD` (15 USD, the budget of trane-a92).
