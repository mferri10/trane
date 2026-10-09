# Listening review: how the model maps a track

The model cannot hear. It reads evidence that code extracts from the audio. This review measures each
way to produce that evidence against known truth. It ends with one recommended stack and one rejected list.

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
   For a tune with a varied chord chart, the chart chroma finds it (0.67 overall, 0.82 to 1.00 on varied charts). See Bar 1 per span.
3. **Demucs htdemucs_6s stems**, run as a batch. Keep the lanes (who plays, 0.5 s steps) and the horn stem. Delete the WAV files after use, or keep them compressed.
4. **Picture sheets plus text digests** per 30 to 60 s window, read by the annotating Claude session. This is the most accurate reader measured.
5. **basic-pitch on the horn stem** for the solo lane (trane-a12). Mark it approximate.
6. **Imported truth** for the five covered tracks only.
7. **Qwen 3.8 Omni Flash as an optional second ear** on clips, for who leads. It is cheap and independent of the stems. It is slow, so run it as a batch.

## Bar 1 per span from the chord chart

The open lead of the first review is now tested (trane-a4, `trane/evidence/phase.py`, candidate `chart-phase`).
For each span, the method tries every bar grid the beats allow and every rotation of the chart. It scores each by
the mean cosine between bar chroma and the chord template of the chart bar. It uses no anchor. The chart is the
chords of the first truth chorus; the spans are the truth sections.

| Method | bar-1 hit | Median bar-1 error (beats) |
|---|---|---|
| beat_this, one anchor (`prod-beats`) | 0.48 | |
| beat_this, one exact anchor per section (simulated) | 0.83 | |
| **Chart chroma per section, no anchor (`chart-phase`)** | **0.67** | |

| Track | bar-1 hit | Median error |
|---|---|---|
| *Blue 7* | 0.32 | 1.05 |
| *St. Thomas* | 1.00 | 0.05 |
| *So What* | 0.33 | 1.00 |
| *Giant Steps* | 0.82 | 0.08 |
| *Mr. P.C.* | 0.88 | 0.06 |

- It works where the chart changes often: *St. Thomas*, *Giant Steps*, *Mr. P.C.*
- It fails where bars repeat: the blues of *Blue 7* (I and IV chords recur) and the two-chord modal form of *So What*.
  The `margin` field shows it: on *Blue 7* the best rotation leads the second by 0.000 to 0.015.
- On *St. Thomas* it hits every truth chorus start, so it agrees with the WJazzD bar phase in both Rollins solos, against JAAH (see Dataset disagreements).
- The span still needs a start within a few seconds. Section starts from content or from the lanes give that.
- How the app uses it is trane-a5's decision. The `phase` stage writes candidates only; nothing reads them yet.

Bar 1 for a track without a chart, or with a repetitive chart, stays unsolved.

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

## Rejected

| Method | Reason |
|---|---|
| librosa beat tracker for the grid | Half-tempo errors on fast and calypso tracks. Downbeat F 0.24 |
| One anchor per track | The grid drifts after any irregular chorus. Bar-1 hit 0.48 even with beat_this |
| Bass root per bar as a form check | 0.27 overall. Even hand-transcribed bass matches the chart only 34 to 66 % of the time |
| Audio models for timing or bar 1 | Bar-1 hit 0 to 12 %, change errors of 3 to 9 s |
| Gemini 3.8 Flash | Worse than Qwen on clips, fails a pitch test, costs about 1.5 to 3× more per call |
| Inkling Small | No working audio path on OpenRouter |
| Snapping anchors to the largest lane change | Bar-1 hit 0.15. Pickups and stem bleed mislead it |
| Stem lanes as final labels | They name the instrument family, not the role. Bleed causes false entries |
| Audio model + digest for Qwen | More false changes than audio alone |
| Dataset import as a general source | Covers 5 of 94 jazz tracks on disk |
