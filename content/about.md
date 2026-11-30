---
album: saxophone-colossus
track: blue-7
note: drum-frame
excerpt: schuller-frame
digest: |
  time  bar    lead  active           energy  pulse  tempo  notes      marks
  60.4  c1.10  horn  horn,bass          0.27   1.00    133  2 F3-G3
  62.2  c1.11  horn  horn,bass          0.29   1.00    130  3 E3-Ab3
  64.0  c1.12  horn  horn,bass          0.27   1.00    133  3 G3-G4
  65.8  c1.01  horn  horn,bass          0.32   1.00    133  1 Ab3-Ab3  D:chorus@65.8 D:sax@65.8 S:Rollins@65.8
  67.6  c1.02  horn  horn,bass          0.31   1.00    133  4 G3-E4
  69.4  c1.03  horn  horn,bass          0.31   0.95    133  4 F3-Bb4
  71.2  c1.04  horn  horn,piano,bass    0.25   0.63    136  3 C#4-F4
  73.0  c1.05  horn  horn,bass          0.50   0.59    136  5 A4-C#5
---
The notes are written by a model, and a model cannot hear. Code turns each recording into evidence that the model can read. Every claim must rest on that evidence. Here is one track, “Blue 7” from *Saxophone Colossus*, step by step.

## The recording
Each track starts as the stereo mix that was released. This is “Blue 7”, eleven minutes of it, as a waveform. Tap it to play from that point.

## Six parts from one mix
Demucs, a separation model, splits the mix into six parts on an ordinary processor, with no graphics card. From the parts, code measures who plays at each moment: horn, piano, bass, drums. The parts bleed into each other, so one lane alone is a hint, not a fact.

## Beats, bars and tempo
A beat tracker, beat_this, finds every beat and the start of every bar. Code then measures the loudness, the tempo and how steady the beat is. Here the bar lines run under the end of the theme and the start of the first solo by the saxophonist Sonny Rollins.

## Machine notes
A pitch tracker, basic-pitch, reads the horn part and writes down the notes it finds. About three notes in five match a hand transcription. The pale notes here are the theme, as the machine reads it. So a note never names a pitch on the machine's word alone.

## Hand-made truth
For five classic tracks, three public datasets hold truth that people wrote by ear. The Weimar Jazz Database transcribes each solo note by note. The Jazz Structure Dataset marks the sections, and Jazz Audio-Aligned Harmony the chords. The five: “Blue 7”, “St. Thomas”, “So What”, “Giant Steps” and “Mr. P.C.” They measure the machine, and they anchor the form of those five tracks.

## The reading
The model reads the evidence as a table, one row per bar, and as pictures of the sound. These rows are the end of the theme and the start of the solo by Rollins. At 65.8 seconds the dataset and the section start agree. Agents propose the form and the notes. A checker agent then reads the same evidence again and keeps, fixes or drops each note.

## Every quote is found
Each quote is found word for word in a stored copy of its source. A claim about history carries its author and year. Here the composer Gunther Schuller hears the four bars before the drum solo come back after it, as a frame.

## The note
The note sits at its moment of the track, and a tap plays it. A line under it says where it comes from: the analysis, a dataset or the literature, and whether a second check confirmed it. No note asks you to find something by ear.
