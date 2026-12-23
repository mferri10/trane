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
| `candidates/stems.py` | One runner for every separator of the separator bench. Runs on the machine with the graphics card |
| `sep_score.py` | Scores each separator against the true stems of the JazzSAMBA songs. Writes `data/bench/sep_scores.json` |
| `made.py` | Builds 33 clips with a made truth: a made swing ratio, a made pedal bass, a muted bass |
| `second.py` | Builds a second encoding of each record of the bench, for the test "a measure survives another pressing" |
| `candidates/features.py` | The measured features (`trane/evidence/features.py`) on the bench tracks, per source of stems |
| `feature_score.py` | Scores the measures against their truth. Writes `data/bench/feature_scores.json` |
| `hearing_bench.py` | The section map of the hearing reader: its truth test and its repeat test. Keeps a spend ledger |
| `candidates/embed.py` | Embeddings of the library tracks with each candidate model |
| `embed_score.py` | Asks what the nearest neighbours of an embedding follow. Writes `data/bench/embed_scores.json` |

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
.venvs/ml/bin/python candidates/stems.py --separator htdemucs_6s   # Demucs on the processor, ~3 min per long track
.venvs/ml/bin/python candidates/beat_this_run.py
.venvs/ml/bin/python candidates/stem_lanes.py --separator htdemucs_6s   # lanes@…, bassroot-truthbars@…
.venvs/ml/bin/python candidates/transcribe.py --separator htdemucs_6s   # notes@…, notes-mix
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

## The separator bench (trane-a87)

It asks if another separator gives better stems than Demucs `htdemucs_6s`. `candidates/stems.py --list` names the
candidates, with the source and the licence of each. The stems of a candidate go to
`data/bench/stems/<separator>/<track>/<stem>.flac` (mono, 44.1 kHz), with `run.json`: the run time and the peak
memory of the graphics card.

- **One decode.** ffmpeg decodes every track once, and every tool reads that WAV. Demucs reads an mp3 by itself
  without the skip of the encoder delay; its stems then come 25 ms late, and that lag raised its note score.
- **The machine.** The candidates run on ayler (a graphics card with 16 GB). ayler is NixOS: the Python comes from
  nix, and the wheels find their libraries through `LD_LIBRARY_PATH` (`/run/opengl-driver/lib`, the gcc library,
  zlib). One environment per tool, because their pins differ:

```
uv venv --python <nix python3.12> venv-demucs && VIRTUAL_ENV=venv-demucs uv pip install torch torchaudio demucs soundfile librosa pyyaml
uv venv --python <nix python3.12> venv-sep    && VIRTUAL_ENV=venv-sep uv pip install "audio-separator[gpu]" audioread pyyaml   # needs gcc for diffq
git clone https://github.com/ZFTurbo/Music-Source-Separation-Training msst                       # the 53-stem model
uv venv --python <nix python3.12> venv-msst   && VIRTUAL_ENV=venv-msst uv pip install torch torchaudio numpy soundfile ml_collections tqdm omegaconf beartype rotary_embedding_torch einops librosa pyyaml scipy pandas matplotlib loralib
uv venv --python <nix python3.12> venv-embed  && VIRTUAL_ENV=venv-embed uv pip install torch torchaudio "transformers<5" muq nnAudio soundfile librosa pyyaml
```

  `TRANE_DEMUCS_PY`, `TRANE_SEP_BIN`, `TRANE_MSST`, `TRANE_MSST_PY` and `TRANE_WEIGHTS` name them for `stems.py`;
  `TRANE_MUSIC` names the copy of the bench audio. The checkpoint of the 53-stem model comes from the release
  `v1.0.21` of the MSST repository.
- **The run.** On ayler, from `bench/`: `python candidates/stems.py --separator <name> --device cuda`. Copy
  `data/bench/stems/<name>/` home with rsync. At home, in the ML venv:

```
<ml python> candidates/stem_lanes.py --separator <name>     # lanes@<name>, and lanes@<name>+split when the horns split
<ml python> candidates/transcribe.py --separator <name>     # notes@<name>
<ml python> score.py                                         # who_acc_h, who_split, note_f, note_f_al, root_acc
<ml python> sep_score.py                                     # SDR and onset F against the true stems of JazzSAMBA
```

- **The whole library.** `python candidates/stems.py --separator <name> --device cuda --tracks library-tracks.tsv`
  separates every track of the store. The list comes from the store at home:
  `sqlite3 -separator $'\t' data/v2/trane.sqlite "select t.id, r.folder || '/' || t.file from tracks t join records r on r.id = t.record"`.
  At home, `TRANE_STEMS_FROM=<that folder> uv run python -m trane.evidence --store --stages stems` takes them in.

## The measured features (trane-a87)

A measure is a named number of a track that a listener can hear. The bench proves each one against a truth before
it enters the `features` stage (`trane/evidence/features.py`; `ABOUT` lists what ships).

```
<ml python> made.py && <ml python> second.py                  # from bench/: the made clips, the second encodings
uv run python bench/candidates/features.py                    # from the repo root: every source of stems, `true`, `mix`
<ml python> bench/feature_score.py                            # the scores
```

- **Sources.** A measure that reads a stem runs once per separator, and on the true stems of JazzSAMBA (`true`).
  A measure that reads only the mix and the beats (the swing ratio, the tempo) runs as `mix`.
- **Truth.** The header of `feature_score.py` names the truth of each measure: the ground-truth drum and piano
  MIDI of JazzSAMBA, the hand-transcribed bass and solos of WJazzD, the chords of JAAH, and the made clips.
- **Three tests.** A measure stays when it agrees with its truth, when three runs give the same value
  (`stems.py --run 2`, `--run 3`), and when the second encoding gives the same value (`second-<track>`).
- The beats are the production `beats` stage on the bench audio (`data/bench/evidence/<track>/`).

## The section map (trane-a87)

`hearing_bench.py` sends 13 whole tracks three times to the hearing reader, with the prompt of the `hearing` stage.
Nine have the truth of the reader bench (who leads, and when); four have none and take part in the repeat test only.
`hearing_bench.py library` compares the maps of the writing bench with the maps of the stage, for the 16 long
tracks of its three records. `TRANE_HEARING_BUDGET_USD` is the budget: no budget, no call.

## The embeddings (trane-a87)

`candidates/embed.py --model mert|muq|clap --list library-tracks.tsv` computes one vector per library track on the
machine with the graphics card, and with `--stems <folder> --separator <name>` one per family of stems.
With `--evidence <evidence root>` it makes the vectors of the `embed` stage from the Opus stems of the stage
(`data/bench/embed/<model>@stage/`): copy them home and name the folder in `TRANE_EMBED_FROM`.
`embed_score.py` then asks what the nearest neighbours follow: the recording year, the line-up or the player.
With `TRANE_EVIDENCE` on an evidence root that holds the `features` stage, it also asks if the distance follows
the measured features. `embed_score.py --second` is the test of a second encoding: the vectors of the nine files
of `second.py` go to `data/bench/embed-second/<model>/<bench id>.json`, and the score says if the recording of
each one is its nearest library track (`data/bench/embed_second.json`).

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

## The panel bench (trane-a93)

`bench/panels/`: the packs and the written panels of a sample of 25 tags (8 persons, 4 labels, 5 styles, 6 terms with no legacy text, 2 tunes for a look), for Marco to read. Budget 5 USD with the classes of eras and styles (`data/v2/tags-ledger.jsonl`); the run stops while one more tag fits under it.

```
uv run python bench/panels/run.py packs  [--only TAG ...]   # the pack of each tag; the reading is kept in reads/
uv run python bench/panels/run.py write  [--only TAG ...]   # the panel of each tag that tags.due admits
uv run python bench/panels/run.py report                    # round-1.md
```

`packs/<type>-<slug>.json`, `reads/` (a second run reads nothing; a reading with a failed batch is not kept), `round-1/<type>-<slug>.json` (the verdict, the text, its check, its foot), `ledger.jsonl`, `round-1.md`.

## The curator bench (trane-a108)

`bench/connections/curator.py` and `bench/connections/curator/`: six records through the two roles of the curator, for Marco to read before anything was stored. Budget 3 USD; it spent 1.42.

```
uv run python bench/connections/curator.py packs               # the packs of the six records, no call
uv run python bench/connections/curator.py check               # the check of every reading
uv run python bench/connections/curator.py write [--manner told]   # the writer on every kept pair
uv run python bench/connections/curator.py api                 # the API route of the interpreter on two records
uv run python bench/connections/curator.py page --out DIR      # the page: today's lists beside the curated ones
```

Between `packs` and `check` a session gives each pack to an Opus subagent with `trane/v2/curate_prompt.md`; the subagent writes `<record>.reading.json`. `first-pass/` holds the first readings of two records, made before a rule changed. `texts.json` is the manner `plain`, `texts-told.json` the manner `told` on two records, `api/` the readings of the API route, `marks-session.json` the session's verdict on each memory sentence, `ledger.jsonl` every paid call. The packs and the readings are of 2026-12-23: a pack made today has other ref ids.
