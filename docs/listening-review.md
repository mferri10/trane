# Listening review: how the model maps a track

The annotating model cannot hear. It reads evidence that code extracts from the audio. This review measures each
way to produce that evidence against known truth. It ends with one recommended stack and one rejected list.
A hearing model (a model that takes audio in) is one such way. The reader bench (trane-a86) measures it fact by fact.

The bench lives in `bench/` (see `bench/README.md`). Every number here comes from `bench/score.py`,
`bench/clip_report.py` and `bench/validate.py`. A later change re-scores with the same scripts.

## Truth set

Seven tracks. Five take their truth from three public datasets. Two have no truth: no dataset covers
them, and ear truth by hand was not available. Every candidate runs on them; nothing on them is scored.

| Track | Style | Truth sources |
|---|---|---|
| *Blue 7* | medium blues | WJazzD (3 solos), JSD, JAAH |
| *St. Thomas* | calypso, then swing | WJazzD (2 solos), JSD, JAAH |
| *So What* | modal | WJazzD (3 solos), JSD |
| *Giant Steps* | fast swing | WJazzD (2 solos), JSD, JAAH |
| *Mr. P.C.* | fast swing | WJazzD (1 solo), JSD |
| *Ghosts: First Variation* | free | none |
| *Brilliant Corners* | irregular form, tempo switch | none |

- **WJazzD** (Weimar Jazz Database) holds note-level solo transcriptions with beats, bars, choruses, chords and bass notes.
- **JSD** (Jazz Structure Dataset) holds whole-track segments: theme, solo, soloist, band.
- **JAAH** (Jazz Audio-Aligned Harmony) holds whole-track beats, chords and named parts.

### Alignment

Each dataset uses its own copy of the recording. Our files differ in offset and sometimes in speed.

- WJazzD solo notes are matched to a pitch map of our audio. All 11 solos align far above chance (z from 10 to 40).
- *So What* on disk runs 2.1 % slower than the WJazzD copy. *Blue 7* runs 1.1 % slower.
- JAAH aligns by chroma DTW with a median residual of 17 to 25 ms.
- JAAH beat marks lag our onsets on some tracks. They are shifted onto the WJazzD beats (−149 to +89 ms).
- After the shift, WJazzD and JAAH beats agree within a median of 16 to 25 ms.

### Dataset disagreements

The datasets disagree in places. The bench records each case and does not score it.

- **Bar phase.** JAAH puts bar 1 one beat late in all of *Giant Steps*. A bass-root test confirms WJazzD's phase. JAAH is moved onto it.
- **Bar phase, St. Thomas.** JAAH is one beat late in Rollins's first solo and one beat early in his second. JAAH's downbeats outside the WJazzD solos are therefore not scored. A bass-root test favours WJazzD in the second solo and leans to JAAH in the first. The question stays open.
- **Solo length.** WJazzD gives Coltrane 11 choruses on *Giant Steps*. JAAH gives 10.
- **Re-entry.** In *St. Thomas*, WJazzD and JSD put Rollins's return after the drum solo at 233 s. JAAH puts it at 249 s.
- **Theme or solo.** JSD labels Rollins's thematic choruses in *Blue 7* as "theme". WJazzD and JAAH call them solo. This is Schuller's "thematic improvisation", read two ways.

Sections take WJazzD solo spans first, then JAAH parts, then JSD. Spans where JAAH and JSD name a different leader are `disputed`.

### Dataset coverage of the library

Only the five bench tracks are the same recordings as dataset entries. That is 5 of 94 tracks in 15 jazz folders on disk.
Other title matches are different versions (for example *Hot House*: 189 s in the datasets, 550 s at Massey Hall).
Imported truth is a benchmark tool. It is not a general source of annotations for this library.

## Metrics

| Metric | Meaning |
|---|---|
| beat F | Beat F-measure, 70 ms window |
| downbeat F | Downbeat F-measure, 70 ms window, where bar phase is known |
| bar-1 hit | Share of true chorus starts with a predicted start within half a beat |
| section F | Boundary F-measure, 3 s window, at changes of leader |
| who | Share of time where the predicted leader is right |
| who (family) | The same, with sax, trumpet, head and trade counted as "horn" |
| root | Share of bars where the bass root pitch class is right |
| note F | Note F-measure (onset 50 ms, pitch within 50 cents) inside the WJazzD solos |

Grid candidates get the help the app gets today: the form length and bar 1 of chorus 1.

## Results on the five dataset tracks

Means over the five tracks. Per-track numbers are in `data/bench/score_table.txt` after a run.

### Beats, bars and choruses

| Method | beat F | downbeat F | bar-1 hit |
|---|---|---|---|
| Today: librosa beats, app grid (`current`, Colossus only) | 0.63 | 0.30 | 0.04 |
| librosa beats, one anchor, 4 beats per bar | 0.61 | 0.24 | 0.22 |
| **beat_this**, one anchor | **0.91** | **0.89** | 0.48 |
| **beat_this, one anchor per section** (simulated form spans, exact anchors) | | | **0.83** |

- beat_this raises beat F on every track: *St. Thomas* 0.46 → 0.94, *Giant Steps* 0.60 → 0.97.
- librosa tracks half tempo on *St. Thomas* and *Giant Steps*. The app grid on *St. Thomas* then misses by 43 beats.
- One anchor is not enough. The grid drifts after a drum solo or an irregular chorus (*Blue 7*: 0.04).
- One exact anchor per section fixes most of it. Median bar-1 error falls to 0.06 to 0.23 beats on every track.
- The anchor must be precise. Section starts snapped to the nearest beat_this downbeat give 0.76 when exact,
  0.60 at ±0.75 s error, 0.36 at ±1.5 s (the best reader's precision), 0.21 at ±3 s.
- Snapping a rough anchor to the downbeat with the largest change in the stem lanes fails (0.15). Pickups and bleed mislead it.
- *So What* is the weakest beat track (0.70). Its slow swing confuses every tracker.

### Who leads, and section changes

Whole tracks:

| Method | section F | who | who (family) |
|---|---|---|---|
| Today: YAML sections (Colossus only) | 0.49 | 0.89 | 0.94 |
| librosa novelty boundaries | 0.38 | | |
| Demucs stem lanes, plain rule | 0.35 | 0.15 | 0.78 |
| Qwen 3.8 Omni Flash, full track | 0.54 | 0.72 | 0.82 |
| Gemini 3.8 Flash, full track | 0.38 | 0.74 | 0.82 |

60-second clips, each around a known change of leader (14 clips):

| Reader | who | change found within 3 s | median change error | tempo right |
|---|---|---|---|---|
| **Claude reading picture sheets + digests (blind)** | **0.84** | **0.68** | **1.5 s** | **1.00** |
| Claude reading text digests only (blind) | 0.80 | 0.54 | 3.2 s | 1.00 |
| Qwen 3.8 Omni Flash, audio | 0.82 | 0.57 | 3.1 s | 0.67 (1.00 at half or double) |
| Qwen 3.8 Omni Flash, audio + digest | 0.65 | 0.54 | 8.0 s | 0.92 |
| Gemini 3.8 Flash, audio + digest | 0.76 | 0.50 | 6.4 s | 1.00 |
| Gemini 3.8 Flash, audio | 0.57 | 0.18 | 8.6 s | 0.75 |

- The blind reader is a fresh Claude session. It sees only the sheets and digests of the window. It knows the records in general.
- No reader finds bar 1 (0 to 12 % of chorus starts). Bar 1 comes from downbeats and an anchor, never from a reader.
- Stems tell the instrument family (0.78), not the role. A head and a sax solo look the same in the lanes.
- Stem bleed misleads: drums leak into the bass lane in *St. Thomas*, and piano leaks into the horn lane in *Mr. P.C.*
- Both audio models fail badly on one track each: Qwen on *St. Thomas* (0.43), Gemini on *Blue 7* (0.37).
- The digest helps Gemini and hurts Qwen: Qwen invents more changes (1.5 false changes per clip).

### Bass roots

| Method | root |
|---|---|
| Hand-transcribed bass (WJazzD), beat 1 against the chart root | 0.34 to 0.66 |
| pYIN on the Demucs bass stem | 0.27 (0.34 to 0.54 on *Blue 7*, *St. Thomas*, *So What*) |
| Low-register chroma on the bass stem | 0.28 |
| pYIN on the full mix | 0.26 |

- A walking bass meets the chart root on beat 1 only a third to two thirds of the time, even by hand.
- Root per bar cannot verify a form. On fast tracks it fails (*Giant Steps* 0.05, *Mr. P.C.* 0.0).
- pYIN locks near its lowest pitch on the quiet *Mr. P.C.* bass stem.

### Solo notes

| Method | note F |
|---|---|
| basic-pitch on the horn stem (Demucs other + vocals) | 0.58 (0.42 to 0.69) |
| basic-pitch on the full mix | 0.43 |

The stem adds 0.06 to 0.20 on every track. About three notes in five match. That is enough to show a motif return, marked as approximate.

### Free and irregular tracks

No result here covers free playing or an irregular form. The truth set holds no such track.
The recommended stack is therefore proven on swing, calypso, blues and modal tracks only.
On *Ghosts* and *Brilliant Corners* it is untested. Treat its output there as unverified.
The reader bench (trane-a86) runs doctored audio on four such tracks. It proves no reader there either.

## Cost on this box

16 cores, no GPU. Times per track.

| Stage | Time | Install | Other |
|---|---|---|---|
| librosa analysis (today) | 13 to 36 s | in the app | |
| Demucs htdemucs_6s | 85 to 196 s (about 4× real time) | torch, 5.7 GB venv, Python 3.12 | 0.7 GB of WAV stems per track |
| beat_this | 8 to 18 s | same venv | |
| Stem lanes | 2 to 5 s | none | |
| basic-pitch on solo spans | 2 to 3 s | same venv, `--no-deps` (TensorFlow pin blocks Python 3.12) | |
| Sheets and digests | about 2 s per 60 s window | matplotlib | |
| Qwen 3.8 Omni Flash | about 2 min per call | none | 0.003 to 0.007 USD per call |
| Gemini 3.8 Flash | 10 to 20 s per call | none | about 0.01 USD per call |

The whole review spent 0.65 USD on audio models.

## Failure cases

- **Audio models and cover art.** Google rejects an mp3 that carries embedded cover art ("invalid argument"). Strip it with `-vn -map_metadata -1`.
- **Inkling Small has no audio path.** Its only provider (DeepInfra) rejects every audio format. Text works.
- **Gemini 3.8 Flash is pitch-deaf in a test.** It names F3 for pure tones at E5 and D4. Qwen names both right.
- **Qwen reports no audio tokens.** It hears (it names the tones), and the cost rises with audio, but the token count shows 0.
- **Demucs mp3 output is slow.** Writing stems as mp3 takes longer than the separation. WAV is fast.

## Recommended stack

1. **beat_this** for beats and downbeats. It replaces the librosa beat tracker in the grid.
2. **Form spans with one anchor each** (trane-a5). Bars come from beat_this downbeats. The anchor needs sub-bar precision.
   For a tune with a varied chord chart, the chart chroma finds it about half the time (11 of 22 sections). See Bar 1 per span.
3. **BS-RoFormer SW stems** (trane-a87), made on ayler and taken in at home. The same six stems as Demucs
   htdemucs_6s, which is the fallback (`TRANE_SEPARATOR=htdemucs_6s`). Keep the lanes (who plays, 0.5 s steps) and
   the stems as Opus. See the separator bench.
4. **Picture sheets plus text digests** per 30 to 60 s window, read by the annotating Claude session. This is the most accurate reader measured.
5. **basic-pitch on the horn stem** for the solo lane (trane-a12). Mark it approximate.
6. **Imported truth** for the five covered tracks only.
7. **Gemini 4 Carbon at low reasoning as the hearing reader** (trane-a86), with no title in the prompt. It gives who leads
   and when the leader changes (0.5 s median miss), which horns and which piano play, and the chorus length and form of a
   whole track. One call per whole track costs 0.007 USD per minute of audio. It replaces Qwen 3.8 Omni Flash.
8. **Code keeps the timing and the rhythm section**: tempo and beats from beat_this, bar 1 from downbeats and anchors,
   bass and drums in or out from the stems. A hearing model is wrong on each of these.
9. **The section map of a whole track from the hearing reader** (trane-a87): where the music changes, who leads
   and what is heard. One call per track, 0.009 USD per minute. On a long free track one hearing is one opinion.
10. **Measured features from code** (trane-a87): tempo, the share of the track on a steady grid, the swing ratio,
    the bass state (out, moving, held, walking, pedal), the note rate of piano and drums, and the harmony rate of
    a whole track. Each met a truth. A track with no steady beat or with no one tempo has no measure "per beat": absent, never zero.
11. **MERT-v1-95M embeddings** (trane-a87) of the mix and of each stem family. They find tracks that sound alike;
    they give no words.
12. **Open facts**: the beats per bar off 4/4, the horn note density, the horn tone (vibrato, noise), the harmony
    rate inside a track, and the bass state at 250 beats a minute. No reader and no measure is proven on them.

## Bar 1 per span from the chord chart

`trane/evidence/phase.py` (candidate `chart-phase`) tries every bar grid the beats allow and every rotation of the chart, per span. It scores each by the mean cosine between bar chroma and the chord template of the chart bar. It uses no anchor. The spans are the truth sections.

**Correction (trane-a5).** trane-a4 reported 0.67 bar-1 hit, with *St. Thomas* at 1.00. The chart came from the first truth chorus, and on *St. Thomas* that chorus is the drum intro: every chord is N.C. Every candidate then scored 0, the first beat of each span won, and truth sections start on chorus lines. The bench now takes the first chorus that has chords. The re-run per truth section (bar 1 within half a beat):

| Grid the chart chooses on | Sections hit | |
|---|---|---|
| Every beat phase (trane-a4 method) | 10 of 22 | 0.45 |
| beat_this downbeats only (the chart picks which downbeat) | 11 of 22 | 0.50 |

- It hits on *Giant Steps*, *Mr. P.C.* and parts of *St. Thomas*. It misses on the repeating blues of *Blue 7* and on *So What*.
- The `margin` does not separate hits from misses: 0.000 to 0.016 on hits, 0.001 to 0.027 on misses. It is not a usable gate.
- The `phase` stage uses the downbeat grid, so a candidate agrees with the app's bar rule.

## Form spans (trane-a5)

One anchor per span, from the chain in `trane.spans`, fixes drift. Live grid bar-1 hit against the dataset chorus starts:

| Track | One anchor (trane-a4) | Spans |
|---|---|---|
| *St. Thomas* | 0.32 | 1.00 (18 of 18; six dataset anchors) |
| *Blue 7* | 0.04 | 0.96 (27 of 28; ten dataset anchors, dataset `barTimes` under the bass intro and the drum solo) |

The one *Blue 7* miss sits in the trades, which the datasets dispute.

Tracks without a dataset:

- Chroma self-similarity (mean cosine of bar chroma at each bar lag) finds the chorus length: 16 on *St. Thomas*, 12 on *Blue 7*, 16 (and 8) on *Moritat*.
- *Moritat*: anchors at tracked downbeats near the solo changes, each a whole number of choruses apart (8, 5, 2, 2, 3). The second Rollins solo starts two bars after the nearest downbeat: the chorus chroma says so, and the drum solo starts exactly two choruses after it. Roach's two choruses and Watkins's three match the notes.
- *Strode Rode*: AABA in 40 bars, 12-12-4-12 (AllSolos). The track repeats every 35.75 s, 40 bars at the tracked beat. Chorus starts chained by local repeat: 39.5, 79.0, 116.3, 152.0, 187.5, 222.5 s. The stem lanes put the bass-only duet at 39.5 to 77 s, Rollins's first improvised chorus as Nisenson describes it; the content had it at 112.5 s. After about 255 s the repeat no longer fits whole choruses.
- *You Don't Know What Love Is*: AABA in 32 bars. The track repeats every 103.5 s (32 bars at 73 bpm). The A sections match each other (0.83) and not the bridge (0.61). Piano enters on the bridge: its chroma matches bar 17 (0.72 against 0.62). A double-time feel (bars 1 to 16 of chorus 3) doubles the tracked tempo; that span counts 8 tracked beats per bar. The coda is rubato.
- *Ghosts*: one `free` span.
- *St. Thomas*: Roach's drum solo stays in the form (5.06 choruses of tracked bars between dataset chorus starts), as the note says. It is a chorus span, not a `break`.

## Production pipeline (trane-a4)

The recommended stack now runs as `trane/evidence` stages. `bench/candidates/production.py` scores the production
code on the same truth. Means over the five dataset tracks.

| Candidate | Metric | trane-a4 | First review |
|---|---|---|---|
| `prod-beats` | beat F | 0.91 | 0.91 |
| `prod-beats` | downbeat F | 0.89 | 0.89 |
| `prod-beats` | bar-1 hit, one anchor | 0.48 | 0.48 |
| `prod-lanes` (leader hint) | section F | 0.35 | 0.35 |
| `prod-lanes` (leader hint) | who (family) | 0.78 | 0.78 |
| `prod-notes` (whole track, horn stem) | note F | 0.59 | 0.58 (solo spans only) |

- Stems are kept as mono Opus at 40 kbit/s, not WAV. The lanes and notes read the Opus files. The scores do not move.
- `prod-grid` is the app's bar rule (`barStarts()`) with the bench anchors unsnapped: 0.31. An anchor one beat off the
  tracked phase keeps its own phase, and beat_this's phase is the better one on these tracks. So the content anchors
  sit on the nearest tracked downbeat.
- The live grid, after the change: *St. Thomas* bar-1 hit 0.05 → 0.32; *Blue 7* 0.04 → 0.04. One anchor per track
  still drifts. Form spans (trane-a5) fix that.
- Cost per track on this box: stems 95 to 217 s, beats 10 to 20 s, curves 13 to 35 s, lanes 5 to 12 s, notes 6 to 14 s.
  Stems take 8 to 16 MB per track as Opus (0.7 GB as WAV).

## Reader bench (trane-a86)

A reader is a way to get facts from audio. A hearing model is a model that takes audio in. The first review
tested two hearing models for timing and rejected them. This bench asks a wider question: which reader gives
each fact that the connections need? Code scores every reader. No ear is the judge.

The bench is `bench/clips.py`, `bench/doctor.py`, `bench/candidates/audio_llm.py`,
`bench/candidates/code_reader.py` and `bench/listen_score.py` (see `bench/README.md`). Run date: 2026-12-15.

### Readers

| Reader | What it is |
|---|---|
| Code stack | The production `stems`, `beats`, `curves` and `lanes` stages on each clip, plus plain rules |
| GPT-6.3 Astra | `openai/gpt-6.3-astra`, default reasoning |
| GPT-6.3 Astra, high | The same model with reasoning effort `high` |
| Gemini 4 Carbon, low | `google/gemini-4-carbon` with reasoning effort `low`. It then spends almost no reasoning tokens |
| Gemini 4 Neon, low | `google/gemini-4-neon` with reasoning effort `low` |

All models run through OpenRouter, at temperature 0 where the model takes it. A first small run (six clips,
five with truth) picked the two Gemini 4 models by price and score:

| Reader | who | USD per minute of audio |
|---|---|---|
| Gemini 4 Carbon, low | 0.94 | 0.016 |
| Gemini 4 Carbon, default | 0.91 | 0.146 |
| Gemini 4 Neon, default | 0.92 | 0.187 |
| Gemini 4 Neon, low | 0.84 | 0.029 |
| Gemini 4 Hydrogen, low | 0.80 | 0.013 |
| Gemini 4 Hydrogen, default | 0.78 | 0.054 |
| Gemini 4 Argon | 0.71 | 0.015 |

Default reasoning costs 5 to 9 times more on Carbon and Neon and adds nothing on these clips. Qwen 3.8 Omni
Flash was not run again (Marco, 2026-12-15).

### Clips and truth

106 clips of 60 s, from 17 tracks. A model hears each clip as 64 kb/s mono mp3. The prompt names no
recording: a model that knows the title can answer from memory.

| Tracks | Clips | Truth |
|---|---|---|
| The five dataset tracks | 14 | WJazzD, JSD, JAAH: leader, beats, chords, bass notes, line-up |
| Eight JazzSAMBA songs | 16 | By construction: every instrument has its own recording |
| *Ghosts*, *Brilliant Corners*, *Venus*, *The Father and the Son and the Holy Ghost* | 8 | None |
| The first clip of each track, with four edits | 68 | The edit |

- **JazzSAMBA** (arXiv 2609.34931, Zenodo `10.5281/zenodo.24626406`, CC BY-NC-SA 4.0) holds 76 standards.
  Each instrument is recorded alone, so the mix is the plain sum of the stems (checked: the rest is 73 dB down).
  The bench knows when each instrument sounds. It also has timed bars, chords, sections and soloists.
- The eight songs: *Impressions*, *Lazy Bird*, *Freddie Freeloader*, *Song for My Father*, *Take Five* (5/4),
  *My Favorite Things* (3/4), *A Sunday Kind of Love* (75 bpm), *Blue Bossa*.
- The truth files gained `chords` (every chord of every bar) and `lineup_wjazzd`. No other field moved.
- Each base clip went three times to Astra, Carbon and Neon, and once to Astra at high reasoning.

### Who leads, and when it changes

30 clips with truth; 26 hold a change of leader. "who" counts the role: the head, or the soloist's instrument.

| Reader | who | who (family) | change within 1 s | within 3 s | median miss | false changes per clip |
|---|---|---|---|---|---|---|
| Code stack | | 0.61 | 0.25 | 0.44 | 6.0 s | 0.90 |
| **Gemini 4 Carbon, low** | **0.83** | **0.93** | **0.73** | 0.86 | **0.5 s** | 0.34 |
| Gemini 4 Neon, low | 0.80 | 0.90 | 0.43 | 0.80 | 1.3 s | 0.34 |
| GPT-6.3 Astra | 0.76 | 0.84 | 0.53 | 0.86 | 1.1 s | 0.24 |
| GPT-6.3 Astra, high | 0.79 | 0.86 | 0.61 | 0.89 | 0.8 s | 0.20 |

Whole tracks, one call per track (the five dataset tracks and four JazzSAMBA songs):

| Reader | who | change within 3 s | median miss | false changes per track | chorus length right | form right |
|---|---|---|---|---|---|---|
| Gemini 4 Carbon, low | 0.92 | 0.92 | 0.4 s | 1.9 | 8 of 9 | 6 of 7 |
| Gemini 4 Neon, low | 0.91 | 0.72 | 1.4 s | 2.2 | 8 of 9 | 7 of 7 |
| GPT-6.3 Astra | 0.91 | 0.90 | 0.7 s | 1.6 | 8 of 9 | 6 of 7 |

- **Winner: a hearing model, and Carbon is the best of them.** Carbon against Astra, clip by clip: who +0.08
  (95 % interval −0.01 to +0.18), change within 1 s +0.20 (+0.06 to +0.34).
- Astra at high reasoning is not measurably better than Astra (who +0.03, interval −0.04 to +0.10).
- The first review measured a median miss of 3.1 s (Qwen 3.8, with the title in the prompt). Carbon misses by 0.5 s.
- The code stack names a family only. It cannot tell the head from a solo, or a sax from a trumpet.
- A model adds about two changes per track that the truth does not have.
- The form result has a limit: a model may know a famous tune by ear. The bench cannot rule that out.
- No reader was asked for bar 1. Bar 1 stays with the downbeats and the anchors.

### Instruments

| Reader | named and in the line-up | named set, F1 | by 10 s window, F1 | silent ones left out |
|---|---|---|---|---|
| Code stack | 0.85 | 0.77 | 0.78 | 0.09 |
| Gemini 4 Carbon, low | 0.98 | 0.97 | 0.97 | 0.88 |
| **Gemini 4 Neon, low** | **0.99** | **0.98** | **0.98** | **0.93** |
| GPT-6.3 Astra | 0.94 | 0.94 | 0.95 | 0.80 |
| GPT-6.3 Astra, high | 0.92 | 0.94 | 0.94 | 0.73 |

The first column covers 30 clips. The others need the JazzSAMBA stems (16 clips). The code stack's scores
count all horns as one family.

- **Winner: a hearing model** for the horns and the piano: which play, and when they stop.
- The mute test below limits this. A model does not notice a bass or a drum kit that stops.
- The code rule (a stem less than 20 dB under the mix sounds) names almost every family all the time.

### Pulse, tempo and beats per bar

| Reader | steady clips called steady | tempo within 8 % | with half and double | beats per bar |
|---|---|---|---|---|
| **Code stack** | 0.57 | **0.82** | **0.96** | 0.61 |
| Gemini 4 Carbon, low | 1.00 | 0.42 | 0.45 | 0.87 |
| Gemini 4 Neon, low | 1.00 | 0.29 | 0.30 | 0.86 |
| GPT-6.3 Astra | 1.00 | 0.39 | 0.48 | 0.81 |
| GPT-6.3 Astra, high | 1.00 | 0.46 | 0.61 | 0.82 |

- **Tempo: the code stack wins** (beat_this). A model's tempo is not a measurement: two sends of one clip
  agree within 4 % only half of the time, and a 5 % speed change moves the answer in 12 to 31 % of the cases.
- **Beats per bar: nobody is reliable off 4/4.** On JazzSAMBA, which has 3/4 and 5/4, Carbon scores 0.77
  and the code stack 0.44.
- **Pulse: no winner yet.** Every model calls a steady clip steady. The code rule (mean pulse steadiness of
  0.7 or more) fails on 43 % of the steady clips: a drum solo pulls the value down. Its value still
  separates in part: 0.06 to 0.49 on the eight clips with no truth, 0.77 at the median of the steady clips.
  A third of the steady clips are under 0.5 too.
  The free tracks have no truth, so the table below only reports what each reader says.

### Bass and harmony

| Reader | walking called walking | bass absent after a true mute | harmony: rank | harmony: class |
|---|---|---|---|---|
| Code stack | 0.91 | 0.78 | −0.25 | 0.17 |
| Gemini 4 Carbon, low | 1.00 | 0.00 | 0.40 | 0.52 |
| Gemini 4 Neon, low | 1.00 | 0.00 | 0.23 | 0.35 |
| GPT-6.3 Astra | 0.91 | 0.00 | 0.17 | 0.35 |
| GPT-6.3 Astra, high | 0.86 | 0.00 | 0.45 | 0.52 |

- Walking: 22 windows with hand-transcribed bass notes (WJazzD). Every one is a walking bass. The truth holds
  **no pedal**, so no reader is proven on walking against pedal.
- Absent: three JazzSAMBA clips with the true bass stem muted for 30 s. **No model reports it.** The code
  stack does, from the level of its bass stem.
- Harmony: chord changes per bar on 23 clips, from 0.04 (*So What*) to 2.2. "rank" is the rank correlation
  with the truth. "class" is one of four: static, slow, one a bar, fast.
- **Nobody gives the harmony rate.** The best rank is 0.45. The code rule (best triad per half bar) is worse
  than chance. This fact stays open for `trane-a87`.

### Doctored audio

`bench/doctor.py` changes one known thing in the first clip of each track. The answer to the edited clip
must differ from the answer to the base clip as the edit says. 17 tracks.

| Reader | cut: windows follow | cut: changes move | swap: follows | swap: keeps the old order | speed: tempo moves by 5 % | mute, true stem: gone | mute, Demucs stem: gone |
|---|---|---|---|---|---|---|---|
| Code stack | 0.67 | 0.47 | 0.78 | 0.14 | 0.59 | 0.72 | (1.00) |
| Gemini 4 Carbon, low | 0.69 | 0.82 | 0.79 | 0.11 | 0.12 | 0.28 | 0.04 |
| Gemini 4 Neon, low | 0.82 | 0.96 | 0.82 | 0.10 | 0.14 | 0.08 | 0.00 |
| GPT-6.3 Astra | 0.53 | 0.92 | 0.69 | 0.19 | 0.31 | 0.29 | 0.18 |
| GPT-6.3 Astra, high | 0.66 | 0.83 | 0.71 | 0.12 | 0.20 | 0.42 | 0.22 |

- **Cut** (the first 10 s removed). "windows follow": a window of the edited clip holds the leader and the
  bass state of the base window 10 s later. Two sends of one clip agree on about 0.83 of the windows, so
  a reader cannot score much above that. "changes move": a leader change moves by 10 s, within 2 s.
- **Swap** (the two halves change places). Counted on the windows where the swap changes the right answer.
- **Speed** (5 % faster by resampling, so the pitch rises by 0.84 semitone). Counted when the tempo ratio
  is 1.02 to 1.08.
- **Mute** (one instrument silent from 20 s to 50 s). Counted on the windows where the base answer names
  the instrument. The code stack's score on a Demucs mute is in brackets: its own separator made that mute.
- **A model follows the cut and the swap. It does not follow the speed change or the mute.**

The mute, clip by clip (share of the three muted windows where the instrument left the answer):

| Clip | Muted | Code | Carbon | Neon | Astra | Astra, high |
|---|---|---|---|---|---|---|
| *Blue Bossa* (JazzSAMBA) | trumpet, true stem | 0.00 | 1.00 | 0.67 | 0.67 | 0.67 |
| *Freddie Freeloader* (JazzSAMBA) | piano, true stem | | 1.00 | 0.00 | 0.67 | 0.67 |
| *Take Five* (JazzSAMBA) | piano, true stem | | 1.00 | 0.00 | 0.33 | 0.33 |
| *Lazy Bird* (JazzSAMBA) | drums, true stem | 1.00 | 0.00 | 0.00 | 0.33 | 1.00 |
| *A Sunday Kind of Love* (JazzSAMBA) | drums, true stem | 1.00 | 0.00 | 0.00 | 0.33 | 0.67 |
| *Impressions* (JazzSAMBA) | bass, true stem | 0.67 | 0.00 | 0.00 | 0.00 | 0.00 |
| *Song for My Father* (JazzSAMBA) | bass, true stem | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| *My Favorite Things* (JazzSAMBA) | bass, true stem | 0.67 | 0.00 | 0.00 | 0.00 | 0.00 |
| *Blue 7* | bass, Demucs | (1.00) | 0.33 | 0.00 | 1.00 | 0.67 |
| *Mr. P.C.* | bass, Demucs | (1.00) | 0.00 | 0.00 | 0.67 | 0.67 |
| *So What*, *Giant Steps*, *Ghosts*, *Brilliant Corners* | bass, Demucs | (1.00) | 0.00 | 0.00 | 0.00 | 0.00 |
| *St. Thomas*, *Venus* | drums, Demucs | (1.00) | 0.00 | 0.00 | 0.00 | 0.33 |
| *The Father and the Son and the Holy Ghost* | drums, Demucs | (1.00) | 0.00 | 0.00 | 0.00 | 0.00 |

- A blank cell: the base answer never named the instrument. The code stack hears no piano on those two clips.
- A model hears a trumpet or a piano that stops. It keeps a bass and a drum kit in the answer when they are
  gone. So a model's list is in part what a jazz group has, not what sounds.
- The code stack cannot see one horn stop while another plays: all horns share one stem.

### Tracks with no truth

No dataset covers these four. The table reports what each reader says over all sends of the two base clips.
Nothing here is a score.

| Track | Reader | pulse called free | names a bass | bass state by window |
|---|---|---|---|---|
| *Venus* (tenor and drums) | Code stack | 1.00 | 0.50 | absent 9, other 2, pedal 1 |
| | Carbon | 1.00 | 0.33 | absent 24, other 12 |
| | Neon | 0.83 | 0.67 | other 18, absent 12, walking 6 |
| | Astra | 0.83 | 0.33 | absent 24, walking 6, other 6 |
| | Astra, high | 1.00 | 0.50 | other 6, absent 6 |
| *The Father and the Son and the Holy Ghost* | Code stack | 1.00 | 1.00 | walking 8, other 4 |
| | Carbon | 1.00 | 1.00 | other 36 |
| | Neon | 1.00 | 1.00 | other 36 |
| | Astra | 0.50 | 1.00 | walking 18, other 18 |
| | Astra, high | 0.50 | 1.00 | walking 6, other 6 |
| *Ghosts* | Code stack | 1.00 | 1.00 | walking 6, other 6 |
| | Carbon | 0.50 | 1.00 | other 36 |
| | Neon | 0.17 | 1.00 | walking 12, other 24 |
| | Astra | 0.17 | 1.00 | walking 18, other 18 |
| | Astra, high | 0.00 | 1.00 | walking 6, other 6 |
| *Brilliant Corners* | Code stack | 1.00 | 1.00 | walking 6, other 5, absent 1 |
| | all four models | 0.00 | 1.00 | walking 29 or 30 of 36 |

- *Venus* has no bass player. Each reader names a bass in a third to two thirds of its sends.
- Astra reports a walking bass and a steady pulse on free tracks more often than Carbon does.
- The doctored tests on these four: a model follows the cut on about half of the windows. No model reports
  the muted instrument (0.08 at best). The swap test has nothing to count: each model gives the same answer
  for both halves of the clip.
- **A free track stays unproven for every reader.** The only hard result is negative: the mute.

### Repeatability

Three sends of each base clip (38 clips). The share of the answer on which two sends agree.

| Reader | leader | change time | instruments | playing by window | bass | pulse | beats per bar | harmony class | tempo within 4 % |
|---|---|---|---|---|---|---|---|---|---|
| Gemini 4 Carbon, low | 0.94 | 0.2 s | 0.96 | 0.97 | 0.88 | 1.00 | 0.98 | 0.78 | 0.52 |
| Gemini 4 Neon, low | 0.95 | 0.5 s | 0.96 | 0.96 | 0.92 | 0.96 | 0.96 | 0.91 | 0.46 |
| GPT-6.3 Astra | 0.94 | 0.3 s | 0.95 | 0.96 | 0.88 | 0.96 | 0.90 | 0.86 | 0.52 |

- The leader, the instruments and the pulse repeat. The tempo does not.
- The code stack is deterministic: it gives one answer.
- On the eight clips with no truth, Astra's pulse agrees on 0.83 and its tempo on 0.38. Carbon: 1.00 and 0.71.

### Memory probe

The doctored clips of the nine records went out again with the title in the prompt ("The recording is: So
What, Miles Davis, 1959."). Everything else in the prompt stays the same.

| Reader | prompt | who | harmony: rank | harmony: class | instruments in the line-up | speed: same tempo as the base clip |
|---|---|---|---|---|---|---|
| Gemini 4 Carbon, low | no title | 0.88 | 0.65 | 0.56 | 0.96 | 0.06 |
| | title | 0.98 | 0.97 | 1.00 | 1.00 | 0.60 |
| Gemini 4 Neon, low | no title | 0.93 | 0.85 | 0.67 | 0.97 | 0.00 |
| | title | 0.95 | 0.96 | 0.56 | 1.00 | 0.17 |
| GPT-6.3 Astra | no title | 0.83 | 0.65 | 0.56 | 0.95 | 0.25 |
| | title | 0.95 | 0.99 | 0.67 | 1.00 | 0.00 |

- **The title changes the answer.** The harmony rank goes from 0.65 to 0.97 or more. No model hears that:
  without the title it does not.
- With the title, Carbon gives the same tempo for the fast clip and the base clip in 3 of 5 cases. It states
  the tempo of the record.
- With the title, the muted instrument leaves the answer even less often (Astra: 0.18 to 0.11; Carbon: 0.04 to 0.00).
- The swap is followed with and without the title (0.62 to 0.91).
- So a model that gets the title answers in part from what it knows about the record. A statement about the
  sound is admissible only from a prompt with no title.

### Price

Measured tokens per minute of audio, from the ledger of every call. The 60 s clips carry a long prompt
(about 500 tokens) and a long answer. A whole track carries one short prompt and a short answer.

| Reader | Unit | tokens in | tokens out | of which hidden reasoning | USD per minute | seconds per call |
|---|---|---|---|---|---|---|
| Gemini 4 Carbon, low | 60 s clip | 2,186 | 412 | 2 % | 0.0170 | 11 |
| Gemini 4 Neon, low | 60 s clip | 2,149 | 1,463 | 72 % | 0.0284 | 16 |
| GPT-6.3 Astra | 60 s clip | 1,711 | 560 | 38 % | 0.0342 | 10 |
| GPT-6.3 Astra, high | 60 s clip | 1,716 | 2,419 | 82 % | 0.1139 | 50 |
| Gemini 4 Carbon, low | whole track | 1,629 | 27 | 0 % | 0.0071 | 8 |
| Gemini 4 Neon, low | whole track | 1,629 | 240 | 89 % | 0.0085 | 18 |
| GPT-6.3 Astra | whole track | 1,262 | 47 | 65 % | 0.0145 | 12 |

- **Audio alone: Astra bills 1,220 tokens per minute. Gemini 4 bills 1,590.** The unverified figure of
  1,200 for Astra holds.
- A record of 40 minutes as whole tracks: Astra 0.58 USD, Carbon 0.28 USD. As 60 s clips: 1.37 and 0.68 USD.
- OpenRouter lists a batch price at half of these for both models. The bench did not use it.
- The whole bench spent 35.27 USD of the 40 USD budget.

### Verdict: the reader for each fact

| Fact | Reader | Proven on |
|---|---|---|
| Who leads, and when the leader changes | Gemini 4 Carbon, low reasoning, no title | 30 clips, 9 whole tracks |
| Which horns and which piano play, and when they stop | Gemini 4 Carbon or Neon, no title | 16 JazzSAMBA clips, true mutes |
| Bass and drums: in or out | The stems (code) | True mutes |
| Tempo | beat_this (code) | 28 clips, the speed edit |
| Beats per bar | Nobody off 4/4 | JazzSAMBA 3/4 and 5/4 |
| Pulse: steady or free | Open. A model never calls a steady clip free; the code rule needs a new threshold | Steady clips only |
| Bass: walks or holds a pedal | Open. The truth has no pedal | |
| How fast the harmony moves | Nobody | 23 clips |
| Chorus length and form | A hearing model on the whole track | 9 tracks; it may know the tune |
| Bar 1 | Downbeats and anchors (unchanged) | |

Astra does not win. Carbon at low reasoning is equal or better on every scored fact, and it costs half.
Timing stays with code, and a model does the describing: the split that the brief expected.

Limits of this bench:

- 30 clips carry the facts. A difference under 0.1 between two models is inside the noise.
- The swing, blues, modal and Latin clips have truth. A free track has none.
- A JazzSAMBA song is a studio recording of 2026. A model may read a 1928 side or a dense collective worse.
- One prompt asks for every fact. A prompt for one fact may do better.

## Separator bench (trane-a87)

Does another separator give better stems than Demucs `htdemucs_6s`? The stems feed the lanes, the horn notes and,
since trane-a87, the measured features. The bench is `bench/candidates/stems.py` (one runner for every separator),
`candidates/stem_lanes.py`, `candidates/transcribe.py`, `score.py` and `sep_score.py` (see `bench/README.md`).
Run date: 2026-12-16. Machine: ayler, a laptop with one graphics card (16 GB), on NixOS.

### Candidates

| Name | What | Stems | Licence of the weights |
|---|---|---|---|
| `htdemucs_6s` | Demucs, one pass: production until now | drums, bass, piano, guitar, vocals, other | MIT |
| `htdemucs_6s-s10` | The same with ten shifted passes and an overlap of 0.5 | the same six | MIT |
| `htdemucs_ft` | Demucs fine-tuned, four stems | drums, bass, vocals, other: no piano | MIT |
| `bs-roformer-sw` | BS-RoFormer SW (jarredou), through `python-audio-separator` | the same six as Demucs | Not stated by the author |
| `mvsep-mega53` | MVSep Mega, BS-RoFormer with 53 stems (ZFTurbo, MSST release v1.0.21) | saxophone, trumpet, brass, woodwind, wind, double bass, harp, sitar and more | The repository is MIT; the release states none for the weights |

Not run:

- **SAM Audio** (Meta). Its weights sit behind a manual gate on the model hub. A session has no account there.
  Marco's account must ask for access.
- **The instrument models of the MVSep site** (saxophone, brass, wind). The site publishes no weights for them.
  The 53-stem model is the published one, and its release note says that it is weaker per stem than the site's models.

### One decode, and a fault in production

Demucs reads an mp3 by itself and does not skip the delay of the mp3 encoder. Its stems came **1,105 samples
(25 ms) after the audio** that librosa and a browser decode. The production stems of every mp3 had that lag
(measured on *Blue 7*: the production stem and the ayler stem both lag the mix by 1,105 samples). All 323
library files are mp3. The lanes have a step of 0.5 s and do not show it. The machine notes of the solo lane
were 25 ms late.

The lag also bent the note score. The hand-made notes of the truth sit about 25 ms after the onsets that
basic-pitch reports, on every candidate and on the mix. Demucs alone was 25 ms late, so it alone matched. With
the raw score, Demucs looked 0.04 better than the others; with one decode for all, the difference is gone.

- The bench now gives every tool one WAV that ffmpeg decoded.
- `score.py` has `note_f_al`: note F after the best constant shift of the predicted notes (-60 to +60 ms).
- The `stems` stage is at version 2: ffmpeg decodes first (`docs/architecture.md`, The separator).

### Results on the five dataset tracks

Mean of *Blue 7*, *St. Thomas*, *So What*, *Giant Steps* and *Mr. P.C.*; all candidates on the same decode.

| Candidate | who (family) | note F | note F, shift-free | bass root on truth bars | Speed on ayler | Graphics memory |
|---|---|---|---|---|---|---|
| `htdemucs_6s` | 0.768 | 0.547 | 0.607 | 0.281 | 42.2x the speed of the music | 1.6 GB |
| `htdemucs_6s-s10` | 0.793 | 0.544 | 0.609 | 0.295 | 2.2x the speed of the music (run beside other jobs) | 3.4 GB |
| `htdemucs_ft` | no piano stem | 0.485 | 0.540 | 0.311 | 10.7x the speed of the music | 8.6 GB |
| **`bs-roformer-sw`** | 0.915 | 0.545 | 0.611 | 0.411 | 6.6x the speed of the music | 4.0 GB |
| `mvsep-mega53` | 0.866 | 0.539 | 0.609 | 0.403 | 6.1x the speed of the music | 11.2 GB |
| The mix, no separator | | 0.430 | 0.483 | | | |

- **who (family)** is the share of time where the leader hint of the lanes names the right family.
  **bass root** is the share of truth bars where pYIN on the bass stem finds the root (the pitch tracking alone).
- **The horn notes are equal.** The stem adds 0.12 over the mix on every candidate (mix: 0.483 shift-free).
  No separator changes that. The transcriber is the limit, not the stem.
- **BS-RoFormer names the leader's family better**: 0.915 against 0.768. It is lower on one track, *So What*
  (0.636 against 0.737): the quiet piano there gets a near-silent stem from every candidate.
- **Demucs loses the bass on the two fast tracks.** Bass root on *Giant Steps* and *Mr. P.C.*: 0.07 and 0.005
  with Demucs, 0.32 and 0.38 with BS-RoFormer. With Demucs the bass has a pitch on 10 % and 4 % of the beats
  there; the measured features then say that the bass does not walk on *Giant Steps* (walk share 0.06 against 1.00).
- **Demucs between two runs** differs by 0.02 on who (family) (0.788 and 0.768): it shifts the audio at random.
- **Ten passes of Demucs add nothing**: who (family) 0.793, inside the run-to-run noise; notes and bass the same.
  **The fine-tuned Demucs** has no piano stem: its melody part holds the piano, and its notes are worse (0.540).
- A record of 40 minutes takes about 6 minutes with BS-RoFormer on ayler (40 / 6.6), about 1 minute with Demucs
  there, about 11 minutes with Demucs on the processor at home (40 / 3.5), and about 4 hours with BS-RoFormer on a
  processor (40 x 6.4 minutes).

### Against the true stems

A JazzSAMBA song is recorded one instrument at a time, and its mix is the plain sum of its stems (checked: the
residual is at -67 dB). So the true signal of each family is known. `sep_score.py`, median of the eight songs:
the signal-to-distortion ratio in dB, and the onset F (50 ms) of the stem against the true stem.

| Candidate | drums | bass | piano | horns | horns + piano | saxophone | trumpet |
|---|---|---|---|---|---|---|---|
| `htdemucs_6s` | 14.0 dB, 0.96 | 16.2 dB, 0.70 | 6.1 dB, 0.83 | 10.5 dB, 0.61 | 13.3 dB, 0.83 |  |  |
| `htdemucs_ft` | 14.5 dB, 0.97 | 17.2 dB, 0.75 |  | 3.9 dB, 0.47 | 16.9 dB, 0.85 |  |  |
| **`bs-roformer-sw`** | 16.9 dB, 0.98 | 17.9 dB, 0.81 | 16.4 dB, 0.97 | 18.0 dB, 0.85 | 18.3 dB, 0.94 |  |  |
| `mvsep-mega53` | 4.4 dB, 0.81 | 20.9 dB, 0.78 | 16.7 dB, 0.96 | 20.2 dB, 0.83 | 20.9 dB, 0.93 | 15.2 dB, 0.70 | 13.8 dB, 0.80 |

- Each cell: the SDR, then the onset F. The horn column of `htdemucs_ft` scores its melody part, which holds the
  piano too, against the horns alone.
- **Demucs gives a weak piano (6 dB) and weak horns (10 dB).** BS-RoFormer gives 16 and 18 dB. Onsets: the
  horn onsets of the true stem are found again at 0.61 in the Demucs stem and at 0.85 in the BS-RoFormer stem.
- **The 53-stem model has the best bass and horns, and no cymbals.** It has no cymbal stem, and its `drums`
  part (4 dB) lacks them. Its parts overlap: `bass` is right (16 to 22 dB) where `double-bass` is not (2 to 4 dB);
  `wind` holds the horns (20 dB); `woodwind` and `brass` split them (15 and 14 dB).
- "Beyond SDR" (arXiv 2609.04224) tested four separators on pop and rock: the onsets stay in place (F 0.91 on
  drums for Demucs, within 50 ms), the attack shape does not. It tested no six-stem model and no jazz, and no
  timing finer than 50 ms. The onset F above agrees for drums (0.96 to 0.98) and shows the loss on the horns.

### The horns in two

Only the 53-stem model splits the horns. With a reed lane (`woodwind`) and a brass lane (`brass`), the lanes name
the right horn on **0.942** of the time inside the solos of a saxophone or a trumpet (per track: 1.00, 1.00, 0.96,
0.88, 0.87). Its who (family) is 0.873 with the split and 0.866 without. This is a new result. It does not
enter the switch rule.

### Tracks with no truth

*Ghosts*, *Brilliant Corners*, *Venus* and *The Father and the Son and the Holy Ghost* ran through every
candidate with no crash and no silent family. One fault of the tool, not of a model: the 53-stem runner writes a
stem that peaks above full scale as WAV, whatever its `--flac_file` says. `stems.py` reads both. Before that fix
the loudest stems of three tracks were missing (drums and saxophone on *So What*).

### Verdict

The rule of the brief: switch when note F rises by 0.05 on the mean, falls on one track at most, and who
(family) does not fall. **By that rule nobody wins**: note F does not move (0.607 to 0.611, shift-free).

The stems now feed more than the notes, and there BS-RoFormer SW is better on every score: who (family) +0.15,
the bass found on the fast tracks, the piano +10 dB and the horns +7.5 dB against the true stems, and the same
six stems as Demucs, so no stage after `stems` changes. Its cost is the machine: it needs a graphics card.
On ayler it runs 6.6 times faster than the music plays; on 16 processor cores it runs 6.4 times slower (measured
on a clip of 60 s: 6 min 22 s). Demucs at home runs 3.5 times faster than the music plays.

**Marco's ruling, 2026-12-16:** "let's use ayler, that's what it's there for". The `stems` stage takes
BS-RoFormer SW. Its stems are made on ayler and taken in at home (`TRANE_STEMS_FROM`). Demucs is the fallback
behind `TRANE_SEPARATOR=htdemucs_6s`. The 53-stem model is not the separator: no cymbals, 11 GB of graphics
memory, no stated licence. Its split of the horns is the one thing no other candidate gives; a later action
may add it as a stage of its own.

## Measured features (trane-a87)

A measure is a named number of a track that a listener can hear. The sound layer of the connections reads
them. Each measure met a truth before it entered the `features` stage. The code is `trane/evidence/features.py`;
the bench is `bench/candidates/features.py`, `bench/feature_score.py`, `bench/made.py` and `bench/second.py`.

### The rule

A measure stays when it passes three tests:

1. It agrees with its truth.
2. Three runs give the same value.
3. A second encoding of the same recording gives the same value. The library holds no recording in two
   pressings (no MusicBrainz recording sits on two tracks). So the bench makes a stand-in: 4 dB more treble, 3 dB
   less bass, 6 dB quieter, a new mp3 at 96 kb/s. It is not a different pressing: the tape and the speed are the same.

A value that cannot be measured is a result. The stage stores it as absent with its reason, never as zero.

### Truth

| Truth | What it holds |
|---|---|
| JazzSAMBA, 8 songs | True stems; ground-truth drum and piano MIDI; a click, so every beat and the tempo are known; chords per bar |
| WJazzD, 5 tracks | The hand-transcribed bass pitch of every beat and the solo notes, inside the solos |
| JAAH and WJazzD chords | Chord changes on the five dataset tracks |
| Made clips, 33 (`made.py`) | Real stems of three JazzSAMBA songs with one part replaced by code: a ride pattern at a made swing ratio (1.0 to 3.5), a pedal bass, a two-note ostinato, a bass muted for 30 s |

The JazzSAMBA drummer swings at 1.83 to 2.04 on five songs and plays even eighths (1.07, 1.10) on two. No
dataset holds a ratio of 1.5 or of 3. The made clips fill that range.

### The beat first

Every measure "per beat" needs the quarter note. The tracker (beat_this) gives it wrong in three ways, and
`features.py` mends each before it measures:

- **A level change inside a track.** The tracker follows the quarter note, then the half note. `one_level`
  puts a beat in the middle of a beat of twice the median length, and drops every other beat of a run at half.
- **A fast swing tune at half its tempo** (*Impressions* at 130 for 250, *Lazy Bird* at 120 for 240).
  `beat_level` doubles the beats when 30 or more swing pairs fit half the tracked beat and the pairs at the
  tracked beat are even. A swing pair spans one quarter note; three quarter notes in a row are even.
- **A time grid of 20 ms.** The median beat length gives 300.0 for 289. The tempo is the median length of eight
  beats in a row.

With these, the tempo is within 4 % of the truth on **13 of 13** truth tracks (mean error 0.926 beats a minute; 0.142 on the eight songs with a click), and on 30 of the 33 made clips. Before them it was within 4 % on 10 of 13.
Three made clips miss, all of *Impressions* at 250: two with even eighths, where the tracker follows the half note and even pairs give no sign,
and the one with the bass muted for 30 s, where the tracker loses the beat and the track gets no tempo.

- **A free track has beats too.** The tracker gives beats on *Ghosts*, *Venus* and *The Father and the Son and the Holy Ghost*. They are no tempo.
  `has_tempo` says so when under 60 % of the beats are steady, or when the length of eight beats moves by more than half inside the track
  (`tempo_spread`). The steady bench tracks are at 0.24 or under on that spread; the free ones at 1.05 or over. Every measure "per beat" is then absent, with one of two reasons (see On the library): "no steady beat", or "no one tempo: the tempo changes inside the track".

The tracked bar length is not used: the reader bench found no reader for beats per bar off 4/4.

### Results

Stems of BS-RoFormer SW. "Rank" is the Spearman rank correlation with the truth; "mean error" is the mean absolute error.

| Measure | Truth | Result | Reads |
|---|---|---|---|
| `tempo` | The click of JazzSAMBA; the median truth beat | within 4 % on 13 of 13 tracks; mean error 0.926 beats a minute | the beats |
| `swing_ratio` | The ride strokes of the true drum MIDI (8 songs) | per track: mean error **0.072**; per window of 20 s: 0.109 on 89 windows; a value in 93 % of the windows that the truth has | the mix |
|  | Made ratios 1.0 to 3.5 at 135, 170 and 250 beats a minute (24 clips) | mean error **0.06**, rank 0.99, on 22 clips; absent on 2 (250, even eighths) |  |
| `bass_move` | The hand-transcribed bass pitch of each beat (WJazzD) | mean error **0.065** on 47 windows (Demucs: 0.07 on 32: it loses the bass on the fast tracks) | the bass stem |
| `bass_hold` | The same | mean error **0.047** on 47 windows |  |
|  | A made pedal and a made two-note ostinato, at 135 and 170 | move: mean error 0.014; hold: 0.0, on 4 clips. At 250 the made clips give no value: absent |  |
| `bass_out` | When the true bass stem is silent (JazzSAMBA); a bass muted for 30 s (3 made clips) | right on 100 % of 149 windows and on 100 % of 12 made windows. The reader bench found the same rule right on 0.78 of true mutes | the bass stem, the mix |
| `density.piano` | The notes of the true piano MIDI per beat | rank **0.93** over 146 windows, 0.88 over the 8 songs; it counts 72 % of the notes | the piano stem |
| `density.drums` | The hits of the true drum MIDI per beat | rank **0.9** over 150 windows, 1.0 over the 8 songs; it counts 69 % of the hits | the drum stem |
| `rate.piano`, `rate.drums` | The same notes per second | rank **0.93** and **0.86** over the windows; 0.93 and 0.86 over the songs | the stems; no beat |
| `harmony_rate` | Chord changes per four beats (JazzSAMBA chords, JAAH, WJazzD) | rank **0.8** over 13 tracks; only 0.48 over 230 windows | the piano and bass stems |
| `grid_share`, `tempo_spread` | Steady tracks against free tracks (the styles of `tracks.yaml`) | 13 steady tracks: grid 0.35 to 1.00, spread 0.01 to 0.22. Three free tracks: grid 0.01 to 0.05, spread above 1 | the beats |
| `lead_share` | The truth sections of the reader bench (9 whole tracks) | error 0.10 (see Section map) | the section map |

- **The swing ratio needs no stem.** The mix above 5 kHz gives the same value as the true drum stem (per track 0.072 against 0.064). No bar grid and no beat phase enters: only the length of a beat.
- **A count is a rank, not a count.** The onset detector finds about 70 % of the notes of a piano or of a drum kit. More notes still give more onsets.
- **Values on the records** (no truth there): *So What* swings at 2.90, *Blue 7* at 2.68, *Mr. P.C.* at 1.76, *Giant Steps* at 1.66, at 289 beats a minute. The ratio falls as the tempo rises, as the literature on swing says. The free tracks have no swing ratio.

### What stays out

| Measure | Why |
|---|---|
| Horn note density | Against the hand-transcribed solos: rank 0.58 over 40 windows, and it counts 58 % of the notes. The onsets of a legato horn line are not its notes |
| The curve of the harmony rate | Rank 0.48 per window of 20 s. The stage keeps the value of the track and leaves the curve out |
| `beat_steady` (the share of steady beats) | A second encoding of one free track moved it from 0.42 to 0.67: the beats of a free track are arbitrary. `grid_share` and `tempo_spread` hold |
| `tempo_drift` | A click has no drift, and the measure gave 0.12 on one of the eight click songs (a slow ballad with brushes, where the tracker wanders) |
| The bass state at 250 beats a minute | The made pedal and the made ostinato at that tempo give no value. Real fast tracks have values (*Giant Steps*: move 0.91); no truth has a fast pedal |
| Horn tone: vibrato rate and width, noise | Not benched. The brief asked for a report only, and the session ran out of room: an open item |
| The swing ratio of a tune in even eighths that the tracker follows at half tempo | Absent (2 of 24 made clips). Even pairs give no sign of the level |

### Stability

Five dataset tracks ran three times through each separator. Nine records got a second encoding (the five, and four with no truth).

| Measure | Three runs, BS-RoFormer | Three runs, Demucs: largest difference, mean (worst) | Second encoding, BS-RoFormer: difference, mean (worst) |
|---|---|---|---|
| `tempo` | the same | the same | 0.449 (worst 1.752) |
| `tempo_spread` | the same | the same | 0.004 (worst 0.013) |
| `grid_share` | the same | the same | 0.022 (worst 0.104) |
| `swing_ratio` | the same | the same | 0.036 (worst 0.098), 1 flip |
| `density.piano` | the same | 0.015 (0.032) | 0.015 (worst 0.058) |
| `density.drums` | the same | 0.02 (0.035) | 0.026 (worst 0.064) |
| `rate.piano` | the same | 0.042 (0.069) | 0.034 (worst 0.072) |
| `rate.drums` | the same | 0.09 (0.134) | 0.174 (worst 0.516) |
| `bass_out` | the same | 0.039 (0.143) | 0.009 (worst 0.077) |
| `bass_move` | the same | 0.038 (0.119) | 0.007 (worst 0.027) |
| `bass_hold` | the same | 0.025 (0.083) | 0.003 (worst 0.007) |
| `bass_walk` | the same | 0.017 (0.039) | 0.04 (worst 0.118) |
| `bass_pedal` | the same | 0.007 (0.024) | 0.008 (worst 0.025) |
| `harmony_rate` | the same | 0.02 (0.048) | 0.012 (worst 0.016) |

- **BS-RoFormer gives the same stems every time.** Demucs shifts the audio at random, so its stems and every measure on them move a little between runs.
- **The second encoding keeps every value that ships.** The one flip: *So What* has a swing ratio of 2.90 with a spread of 0.70, near the limit of 0.8; its second encoding is over the limit and has no value.
- The tempo is in beats a minute, the rates in onsets a second; the rest are shares or ratios.

### On the library

The stage ran on the 323 tracks of the 37 records, on BS-RoFormer stems. No truth here: this is what the
connections will find.

| | Tracks |
|---|---|
| One tempo: every measure "per beat" can have a value | 236 |
| "no steady beat" | 66 |
| "no one tempo: the tempo changes inside the track" | 20 |
| "no beat" (the tracker found under 16 beats) | 1 |

- **Five records have no steady beat on any track**: *For Alto*, *Interstellar Space*, *New Orbit*, *Spirits
  Rejoice*, *Spiritual Unity*. Eleven records have one tempo on every track.
- **"No one tempo" is not "free".** The 20 tracks are suites and tunes that change their tempo (*The Freedom
  Suite*, "Open Letter to Duke", "Oleo" over 25 minutes, three parts of *The Black Saint and the Sinner Lady*) and
  ballads that the tracker follows at two levels ("Naima", "Embraceable You"). Their beat is steady in long runs
  (`grid_share` of 0.35 or more). A connection that says "free" must read `grid_share` and `tempo_spread`, which
  always have a value, not the absence of the tempo.
- **The swing ratio has a value on 92 tracks**, 39 % of the tracks with one tempo. On 101 tracks the cymbal
  strokes make no steady pattern, on 43 there are too few offbeat strokes. The old recordings lose most: 9 of
  the 72 Ellington sides of 1940 to 1942 with a tempo have a value, 4 of 18 Armstrong sides. Their cymbals do not
  reach the band above 5 kHz that the measure reads. The values go from 1.04 to 3.60.
- **The bass facts** have a value on 213 tracks; on 22 more the bass lays out. The piano rate has a value on 240
  tracks, the drum rate on 270: the part does not sound on the others.
- One measure changed its reason after this run: before it, a track with a changing tempo said "no steady beat".

## Section map (trane-a87)

The `hearing` stage asks the hearing reader of the reader bench (Gemini 4 Carbon, low reasoning) for the section
map of a whole track: where the music changes, who leads, and what is heard. The prompt is version 2 of the
writing bench: no title, no tune, no player; the instrument list only; nothing about the bass, the drums or the
beat. `bench/hearing_bench.py` tests it. Run date: 2026-12-16.

### Against truth, and three hearings

13 whole tracks, three hearings each. Nine have truth (who leads, and when): the five dataset tracks and four
JazzSAMBA songs. Four have none: *Ghosts*, *Brilliant Corners*, *Venus*, *The Father and the Son and the Holy Ghost*.

| | Value | On |
|---|---|---|
| The map names the true leader (a `theme` section is the head) | 0.862 | 27 hearings of 9 tracks |
| The same with horns as one family | 0.875 | |
| A true change of leader has a section start within 3 s | 0.852, median miss 1.7 s | |
| Error of the lead shares (0: the same shares, 1: nothing in common) | 0.103 | |
| Sections per track; changes of leader in the map; true changes | 7.7; 6.1; 4.7 | |
| Two hearings name the same leader | 0.940 of the time | 27 pairs, tracks with truth |
| | 0.962 | 12 pairs, tracks with no truth |
| A change of leader of one hearing is within 3 s in the other | 0.946; 0.879 | with truth; with no truth |
| Difference of the lead shares between two hearings | 0.033; 0.033 | |

- Per track the leader is right on 0.70 to 0.99 of the time. The weak ones: *Blue Bossa* 0.70, *Freddie
  Freeloader* 0.71 (JazzSAMBA), *Mr. P.C.* 0.76.
- **The opening is split.** A map has 3.4 sections in the first two minutes; the truth has 2.8 leaders there.
  The fault of the writing bench (one section of 2:15 at the start of "Round Midnight") does not show on these tracks.

### Long tracks: the repeat is weaker

The writing bench heard 16 tracks of three records with the same prompt (`bench/writing/hearing/2/`). The stage
heard them again. `hearing_bench.py library` compares the two maps of each track.

| | Value |
|---|---|
| Two hearings name the same leader | 0.826 of the time (0.52 to 1.00 per track) |
| A change of leader of one hearing is within 3 s in the other | 0.644 |
| Difference of the lead shares | 0.124 |

- *Out to Lunch* repeats well (leader 0.71 to 0.99). The six tracks of *[Ahmed] plays Monk*, 8 to 30 minutes
  each, repeat at 0.52 to 0.87; "Friday the Thirteenth" got 23 sections in one hearing and 14 in the other.
- The two hearings did not get the same instrument list: the stage builds it from the credits of the track.
  So this is no clean repeat. It is the repeat that the pipeline will see.
- **What the notes may trust.** On a track of standard form the leader and the times of the map hold between
  hearings. On a long free track one hearing is one opinion: a note that rests on one section of such a track
  is not safe. Nothing scores `what`, the sentence of a section.

### Cost

The stage heard the 323 tracks of the library once: 2,010 minutes, 18.53 USD, **0.0092 USD per minute**; no call
failed. The bench cost 2.09 USD (0.0074 per minute on its longer tracks). A short track costs more per minute:
each call carries about 620 tokens of prompt and about 510 tokens of answer. Gemini 4 Carbon bills 1,950 tokens
per minute of audio at 4 USD per million, and the answer at 20 USD per million. The whole of trane-a87 spent
20.62 USD on hearing, of a budget of 25.

### Astra with the same prompt (trane-a117, 2026-12-25)

The nine whole tracks with truth, one hearing by GPT-6.3 Astra on OpenAI's own key, against the three hearings by Carbon:

| Hearer | who | who (family) | change within 3 s | median miss | error of the lead shares | sections | USD per minute |
|---|---|---|---|---|---|---|---|
| GPT-6.3 Astra | 0.89 | 0.90 | 0.88 | 1.6 s | 0.10 | 9.0 | 0.017 |
| Gemini 4 Carbon | 0.86 | 0.88 | 0.85 | 1.7 s | 0.10 | 7.7 | 0.008 |

- Equal within what nine tracks can show; Astra cuts a little finer and costs twice as much. Astra was heard once, so its repeat is not measured here.
- One track of 20 minutes (*Oska T.*, Ahmed) went out in two parts: the joined map has 17 sections, Carbon's 13, and the leaders agree on the large ones.
- The maps of the 101 records of the canon are Carbon's. A new record gets Astra's.

## Embeddings (trane-a87)

An embedding is a list of numbers that a neural network computes from audio. Two tracks with close lists sound
alike to that network. Nobody knows what "alike" means inside jazz. `bench/embed_score.py` asks what the
closeness follows, on the 323 tracks of the 37 records: the recording year, the line-up, or the player.

### Candidates

| Model | Weights | Licence | Size of a vector |
|---|---|---|---|
| MERT-v1-95M | `m-a-p/MERT-v1-95M` | CC BY-NC 4.0 | 768 |
| MuQ large | `OpenMuQ/MuQ-large-msd-iter` | CC BY-NC 4.0 | 1,024 |
| CLAP, the music checkpoint | `laion/larger_clap_music` | Apache 2.0 | 512 |

Marco allowed a non-commercial licence (pre-brief, 2026-12-16). One vector per track: the mean over windows of
30 s (10 s for CLAP) that sound. The mean vector of the library is taken off, and the cosine is the closeness.

### What the neighbours follow (the mix)

The nearest neighbour of each track among the tracks of the other records, with chance in brackets.

| Model | Neighbour on the same record | Same artist (0.01) | Shares a player (0.04) | Line-up overlap (0.24) | Years apart, median (19) |
|---|---|---|---|---|---|
| CLAP | 53 % | 0.02 | 0.07 | 0.24 | 16 |
| MERT | 88 % | 0.12 | 0.20 | 0.30 | 11 |
| MuQ | 78 % | 0.10 | 0.23 | 0.30 | 2 |

Between the 37 records (the mean vector of each): the share of the variance of the distance ranks that each
fact explains.

| Model | Years | Line-up | No shared player | All three |
|---|---|---|---|---|
| CLAP | 1 % | 1 % | 1 % | 2 % |
| MERT | 8 % | 11 % | 4 % | 15 % |
| MuQ | 17 % | 9 % | 5 % | 21 % |

- **CLAP follows nothing that we can name.** Its neighbours are at chance on every fact.
- **MuQ follows the year.** The nearest record is one made within 2 years (median). It hears the sound of an
  era: the room, the tape, the mastering.
- **MERT follows the record first** (88 % of the neighbours are on the same record), then the players (five
  times chance). The year explains 8 %.
- **Most of the distance follows none of the three facts**: 79 to 98 %. The next table asks if it follows the
  measured features.
- An embedding finds; it does not say what to listen for. A link made from it has no words.

### Does the distance follow the measures?

Over every pair of tracks of two different records: the rank correlation of the embedding distance with the
difference of a measure of the `features` stage, and the share of the variance of the distance ranks that a fit
explains. The fit takes the 167 tracks that have all nine of these measures: `tempo`, `tempo_spread`,
`grid_share`, `rate.piano`, `rate.drums`, `bass_out`, `bass_walk`, `bass_pedal`, `harmony_rate`. They are the
tracks with a steady beat, a piano and drums. The unit here is the track; in the table above it is the record.

| Model (the mix) | The three facts | The nine measures | Both | The measures that it follows most (rank correlation, all tracks that have the measure) |
|---|---|---|---|---|
| CLAP | 0 % | 1 % | 1 % | none above 0.08 |
| MERT | 9 % | 6 % | 15 % | `tempo` 0.20, `bass_out` 0.13, `rate.drums` 0.12, `harmony_rate` 0.12 |
| MuQ | 22 % | 25 % | 44 % | `tempo` 0.45, `grid_share` 0.34, `tempo_spread` 0.28, `rate.drums` 0.19 |

- **MuQ follows the tempo and the steadiness of the beat**, beside the year. Almost half of its distance has a name.
- **MERT follows them a little.** 85 % of its distance has no name that we hold. It is not the encoding (see the
  next test). It may be the room and the instruments of one session: 88 % of its neighbours are on the same record.

### A second encoding

The third test of the rule for a measure. `second.py` makes a second encoding of nine tracks (more treble, less
bass, quieter, a new mp3 at 96 kb/s). `embed_score.py --second` looks for the recording of each among the 323
library tracks.

| Model | Its own recording is the nearest | Cosine with it, mean (lowest) | Cosine with the nearest other track |
|---|---|---|---|
| CLAP | 2 of 9 | 0.505 (-0.105) | 0.901 |
| MERT | 9 of 9 | 0.952 (0.924) | 0.718 |
| MuQ | 9 of 9 | 0.966 (0.936) | 0.728 |

MERT and MuQ survive. CLAP does not: a change of tone and bit rate moves its vector past other tracks.

### Per family of stems

The `embed` stage makes one MERT vector for the mix and one for each family of the BS-RoFormer stems (the Opus
stems of the stage). A family that is silent on a whole track has no vector: 68 tracks have no piano vector, and 9
records have none on any track. The nearest neighbour on another record, with chance in brackets, and the share of the distance between
records that the three facts explain together:

| Part | Tracks with a vector | Neighbour on the same record | Same artist | Shares a player | Years apart, median | The three facts explain |
|---|---|---|---|---|---|---|
| The mix | 323 | 88 % | 0.11 (0.01) | 0.19 (0.04) | 11 (19) | 15 % |
| Horns | 312 | 80 % | 0.12 (0.01) | 0.26 (0.04) | 6 (18) | 30 % |
| Piano | 255 | 81 % | 0.08 (0.01) | 0.10 (0.04) | 16 (18) | 20 % |
| Bass | 275 | 77 % | 0.06 (0.01) | 0.14 (0.05) | 10 (14) | 4 % |
| Drums | 283 | 84 % | 0.06 (0.02) | 0.19 (0.05) | 6 (14) | 18 % |

- **The horn stem follows the player most**: the neighbour shares a player 0.26 of the time, six times chance, and
  the line-up explains 21 % of the distance between records. This is the vector for "sounds like this horn".
- **The piano stem follows the line-up** (20 %), not the year (4 %).
- **The drum stem follows the year** (15 %): the sound of a drum kit on tape dates a record.
- **The bass stem follows nothing that we can name** (4 %). The measures explain 7 % of it between tracks, the
  `tempo` most (0.21).
- The measured features explain 6 to 10 % of the distance of a stem between tracks (the fit of the section above).

### Verdict

**MERT-v1-95M** is the model of the `embed` stage: it follows the year least and the players most, it survives a
second encoding, and it runs on a processor (about 10 times faster than the music plays, over five parts: 3 to 4
minutes for a track of 7 minutes). The revision is pinned, because MERT loads model code from the hub.

**The case for MuQ is open.** Its distance has more names: the year, the tempo and the steadiness of the beat
explain 44 % of it, against 15 % for MERT. The sound layer already holds the tempo and the beat as measures, and
the year is the historical layer; an embedding that says them again adds little. MERT says something else, and we
cannot name it. The proof of the connections (`trane-a91`) will show if its links are worth a look. If they are
not, `TRANE_EMBEDDER=muq` changes the model; MuQ needs the graphics card.

The library vectors were made on ayler from the stems of the stage (`candidates/embed.py --evidence`), about 17 s
per track while the separator ran. One mp3 of the library has a damaged frame near its end ("I Could Write a Book",
*Our Man in Jazz*): the reader of the beat tracker and libsndfile give up on it. The `beats` stage, the mix of the
`features` stage and the embedding now send such a file through ffmpeg.

## Rejected

| Method | Reason |
|---|---|
| librosa beat tracker for the grid | Half-tempo errors on fast and calypso tracks. Downbeat F 0.24 |
| One anchor per track | The grid drifts after any irregular chorus. Bar-1 hit 0.48 even with beat_this |
| Bass root per bar as a form check | 0.27 overall. Even hand-transcribed bass matches the chart only 34 to 66 % of the time |
| Audio models for bar 1 | Bar-1 hit 0 to 12 % (first review). The 2026-12 models find a leader change within 0.5 s (reader bench), but no reader was asked for bar 1 again |
| Gemini 3.8 Flash | Worse than Qwen on clips, fails a pitch test, costs about 1.5 to 3× more per call |
| Qwen 3.8 Omni Flash as a second ear | Replaced by Gemini 4 Carbon (trane-a86). Not run again |
| Inkling Small | No working audio path on OpenRouter |
| Snapping anchors to the largest lane change | Bar-1 hit 0.15. Pickups and stem bleed mislead it |
| Stem lanes as final labels | They name the instrument family, not the role. Bleed causes false entries |
| Audio model + digest for Qwen | More false changes than audio alone |
| Dataset import as a general source | Covers 5 of 94 jazz tracks on disk |
| A hearing model for tempo (trane-a86) | Right within 8 % on 29 to 46 % of clips. Two sends agree half of the time. A 5 % speed change moves the answer in 12 to 31 % of the cases |
| A hearing model for bass and drums in or out | It keeps a muted bass in the answer on 3 of 3 true mutes, and a muted drum kit on most |
| A hearing model for the harmony rate | Rank correlation with the truth of 0.45 at best |
| The title in the prompt of a hearing model | The answer then comes in part from memory of the record: harmony rank 0.65 without it, 0.97 with it |
| GPT-6.3 Astra as the hearing reader | Not better than Gemini 4 Carbon on any scored fact, at twice the price. It reports a walking bass and a steady pulse on free tracks more often |
| GPT-6.3 Astra at high reasoning | 3.3 times the price of Astra for no measurable gain |
| Gemini 4 Carbon and Neon at default reasoning | 5 to 9 times the price of low reasoning, no gain on six clips |
| Gemini 4 Hydrogen and Argon | Weaker on who leads in the small run (0.71 to 0.80 against 0.94) |
| The code rules for instruments, pulse and harmony (`code_reader.py`) | Baselines only: every family named all the time, a third of steady clips called free, harmony worse than chance |
| Demucs htdemucs_6s as the separator (trane-a87) | BS-RoFormer SW is better on every stem against the true stems (piano +10 dB, horns +7.5 dB) and on who plays (0.92 against 0.77). Demucs stays as the fallback with no graphics card |
| Demucs with ten shifted passes, and htdemucs_ft | Ten passes: who (family) 0.793 against 0.768, inside the run-to-run noise of Demucs, at ten times the work. htdemucs_ft: four stems, no piano; note F 0.540 against 0.607 |
| The 53-stem MVSep model as the separator | No cymbals, 11 GB of graphics memory, no stated licence. Its split of the horns (saxophone, brass) is good: 0.94 |
| SAM Audio, and the instrument models of the MVSep site | Not run: gated weights; no public weights |
| Demucs reading an mp3 itself | Its stems are 25 ms late against the audio. ffmpeg decodes once for every tool (stage `stems` version 2) |
| CLAP (music) and MuQ as the embedding | CLAP: neighbours at chance on every fact. MuQ: the nearest record is one made within 2 years; it hears the era |
| Horn note density, `beat_steady`, `tempo_drift`, the curve of the harmony rate | Each failed its truth or the second encoding. See What stays out |
