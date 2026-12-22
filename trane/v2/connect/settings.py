"""Every weight of the connection engine, in one file (trane-a91).

37 records are few. A scale that fits 37 may not fit 100: change a number here, run the engine again, read the
report (`docs/connections-review.md`). No other module of `trane/v2/connect/` holds a weight.
"""

VERSION = 1

# ---------------------------------------------------------------- the sum

LAYER_MIN = 0.1          # a layer counts for a connection from this score
MIN_LAYERS = 2           # a connection needs factors on this many layers
# A pair of records with a tune layer of this score or more is a connection by itself: it needs no second layer and
# passes the aligned floor (trane-a103, Marco: *Play Monk* plays six Monk tunes and shares nothing else with
# *Reflections*). Its aligned sum stays the sum of its layers. A pair of tracks keeps its rules.
TUNE_ALONE = 0.8
# The date is context, not a reason. Two records made in one season have a connection only when another layer gives
# a reason of this strength; and the common ground of an oppositional connection does not count the date.
CONTEXT = ("historical",)
REASON_MIN = 0.4         # the sum of the scores of the layers that are not context, at least (0: the rule is off)
FACTOR_MIN = 0.05        # a weaker factor is not stored

# Every connection above a floor shows (pre-brief, 2026-12-17: no fixed number per record).
# `aligned` is the sum of the aligned layer scores.
# `oppositional` is CONTRAST_WEIGHT times the contrast, plus the common ground up to GROUND_CAP.
FLOOR = {
    "record": {"aligned": 0.9, "oppositional": 1.2},
    "track": {"aligned": 1.8, "oppositional": 2.4},
}
# An oppositional connection needs common ground and one audible measure that is far apart.
# A record is the mean of its tracks, so its contrast is smaller than the contrast of two tracks.
CONTRAST_MIN = {"record": 0.2, "track": 0.5}   # the oppositional score of the sound layer, at least
CONTRAST_WEIGHT = 2.0    # the contrast is what an oppositional connection is for: it counts double
GROUND_MIN = 0.3         # the sum of the aligned scores, at least
# True: a contrast that a critic states (a `contrast` factor of the critical layer) makes a connection oppositional
# also with no far measure (Marco, 2026-12-17). False: only a far measure of the sound layer does.
CONTRAST_BY_CRITIC = True
GROUND_CAP = 1.0         # common ground counts up to here: past it, the contrast must rank the connection
# A track connection needs one factor of its own (sound, tune, a quote on the track); the layers of its two
# records count as the second layer. Its own layers must reach this sum, in either direction.
TRACK_OWN_MIN = 0.5

# ---------------------------------------------------------------- social

ROLE = {"leader": 1.0, "front": 0.7, "rhythm": 0.6, "guest": 0.3}   # the weight of a shared player, by the role
RHYTHM = ("piano", "double bass", "bass", "drums", "drum set", "guitar", "banjo", "tuba", "percussion", "congas",
          "organ", "celesta", "harpsichord", "timpani")
NOT_RHYTHM = ("bass clarinet", "bass saxophone", "bass drum", "bass trombone")   # "bass" in the name of a horn
STAFF = ("producer", "engineer", "recording", "liner notes", "mastering", "artwork", "photography", "design", "art direction",
         "graphic design", "transfer", "remixer", "arranger", "conductor")
GUEST_SHARE = 0.5        # a player on less than this share of the tracks is a guest
GUEST_TITLES = 2         # a credit line that names this many tracks or fewer, in brackets, is a guest's
PLACE = 0.5              # a shared studio or venue, times how rare the place is
PRODUCER = 0.4           # a shared producer, times how rare
SESSION = 0.8            # the same first session date and a shared player

# ---------------------------------------------------------------- historical

DATE_SPAN_DAYS = 3 * 365.25   # two first sessions this far apart, or more, make no factor
ERA = 0.4                     # a shared era tag, times how rare the era is
ERA_MAX_YEARS = 10            # an era joins two records made this many years apart at most: the last era has no end
STYLE = 0.4                   # a shared style tag, times how rare the style is
STYLE_MIN_SOURCES = 2         # an era or a style counts on a record that this many independent sources name so (trane-a93)

# ---------------------------------------------------------------- critical

NAME_WINDOW = 700        # characters: two records named this close in a stored text are "in one passage"
LIST_LIMIT = 5           # a window that names this many records is a list, not a statement
PROSE_MIN = 0.45         # a passage with a smaller share of plain lower-case words is a list, an index or a discography
PASSAGES_KEPT = 4        # passages kept on a factor, one per independent source
SNIPPET_WORDS = 90       # the most words of a kept passage; more only when the two names stand further apart
TERM_MAX_SHARE = 0.2     # a term on more than this share of the records makes no factor
TERM_UNIT = 0.35         # one shared term, times how rare it is, to the power TERM_POWER
TERM_POWER = 2.0         # above 1, a common glossary term ("the bridge", "dynamics") counts for almost nothing
TERMS_CAP = 0.6          # the most that shared terms give
# What one independent source gives, by what its text does with the two records (`classify.py` reads it). Sources add
# up under 1. A text that states a relation counts more than a usual drum measure: 0.6 from one source, 0.84 from two.
# A text that only names both is thin: 0.14 from two passages (Marco, 2026-12-22). A misread and a text that nobody
# has read make no factor.
STATED = 0.6
NAMED = {"quote": 0.15, "passage": 0.075}
UNREAD = {"quote": 0.6, "passage": 0.3}   # the engine with no reading at all (`--no-classes`)
USE_CLASSES = True       # False: every linking quote and passage is an aligned factor
CLASSIFIER = "deepseek/deepseek-v4.1-flash"
CREDIT_SOURCES = 2       # independent texts for a new player on a record whose line-up the discography holds; else one

# ---------------------------------------------------------------- nominations (trane-a106): no factor, no weight in the sum

NOMINATE_TIMES = 2       # a chapter must name each of the two records this often; a mention in a list does not count
NOMINATE_AROUND = 60     # words around a title: their share of plain words says whether it stands in a list (PROSE_MIN)
NOMINATE_NEAR = 300      # characters: a title that is also a tune or plain words needs its artist this near
NOMINATE_ERAS = 10       # years between the first sessions: from here on the two are of different eras
NOMINATE_SAME_ERA = 0.6  # what a pair of one era keeps of its score
NOMINATE_TUNE = 0.7      # what a pair keeps for each record whose title is also a tune
NOMINATE_LENGTH = 30     # chunks: a longer chapter says less (about 10,500 words)
# Reference books and pages go by artist or by tune: their neighbours come from the alphabet (Marco, 2026-12-22). The
# stance `reference` names them. Three books of that stance tell a story or hold essays.
NOMINATE_NOT = ("reference",)
NOMINATE_YET = ("gioia-2011-history", "deveaux-2009-jazz", "blumenthal-2000-oxford")
NOMINATE_NEVER = ("hull-2004-penguindiffs",)

# ---------------------------------------------------------------- tune

WORK_TRACK = 1.0         # the same MusicBrainz work on two tracks
WORK_RECORD = 0.6        # two records that play the same work
CONTRAFACT = 0.8         # a stored source says that one tune stands on the chords of the other
# Two records of tunes by one composer (trane-a102). A record counts when this share of its tracks, and this many
# tracks at least, play works by the composer: one shared standard stays under it. The strength is the smaller share,
# times COMPOSER. No factor when the composer leads both records: that is the same leader again.
COMPOSER = 1.0
COMPOSER_MIN = 0.5
COMPOSER_MIN_TRACKS = 2
COMPOSER_ROLES = ("composer", "writer")   # a lyricist makes no factor: the words of a song are not its tune

# ---------------------------------------------------------------- sound

TAIL = 0.2               # a value in the lowest or the highest fifth of the library can make a factor
NOISE_K = 2.0            # a value in a tail must be this many times its noise away from the library's middle
RECORD_MIN = 0.2         # the mean depth of a record's tracks in one tail, at least
RECORD_COVER = 0.5       # a record needs the measure on this share of its tracks
RECORD_BOTH = 0.25       # tracks in the low tail and in the high tail, in this ratio or more: the record has no depth
RECORD_SHARE = 0.5       # a record sits in a tail only when this share of its tracks does: one track does not speak for it
EMBED_PARTS = ("horn", "piano", "drums", "mix")   # the bass vector follows nothing that has a name
EMBED_K = {"track": 5, "record": 3}               # each must be among the other's nearest k on other records
EMBED = 0.3              # the most that one embedding factor gives: it has no words, and it mostly follows a shared player
LEAD_MIN_TRACKS = 8      # an instrument must lead on this many tracks, on LEAD_MIN_RECORDS records, to make a factor
LEAD_MIN_RECORDS = 3
LEAD_MIN_SHARE = 0.4     # and it must lead this share of the track

# name: (family, noise, low words, high words, (number format, unit) or None when the value is only a rank).
# The noise is the worst difference of a second encoding (docs/listening-review.md, Stability).
MEASURES = {
    "grid_share":    ("pulse",   0.104, "almost no steady beat",             "a steady beat all through",        ("{:.2f}", "of the track on a steady beat")),
    "tempo_spread":  ("pulse",   0.013, "a tempo that holds",                "a tempo that moves all the time",  None),
    "tempo":         ("tempo",   1.752, "a slow tempo",                      "a fast tempo",                     ("{:.0f}", "beats a minute")),
    "swing_ratio":   ("swing",   0.098, "even or nearly even eighth notes",  "a hard swing",                     ("{:.2f}", "as the swing ratio")),
    "rate.piano":    ("piano",   0.072, "a sparse piano",                    "a busy piano",                     None),
    "density.piano": ("piano",   0.058, "few piano notes per beat",          "many piano notes per beat",        None),
    "rate.drums":    ("drums",   0.516, "sparse drums",                      "busy drums",                       None),
    "density.drums": ("drums",   0.064, "few drum strokes per beat",         "many drum strokes per beat",       None),
    "bass_out":      ("bass in", 0.077, "a bass that never lays out",        "little or no bass",    ("{:.2f}", "of the track with the bass out")),
    "bass_move":     ("bass",    0.027, "a bass that stays on its notes",    "a bass that moves on every beat",  None),
    "bass_hold":     ("bass",    0.007, "a bass with no home note",          "a bass that holds one note",       None),
    "bass_walk":     ("bass",    0.118, "a bass that does not walk",         "a walking bass all through",       ("{:.2f}", "of the track with a walking bass")),
    "bass_pedal":    ("bass",    0.025, "no pedal point",                    "long pedal points",                ("{:.2f}", "of the track on a pedal point")),
    "harmony_rate":  ("harmony", 0.016, "few chord changes per beat",        "many chord changes per beat",      None),
}
# What the bass does has a value of 0 on a track with no bass. Such a value says nothing about a bass: these
# measures are absent on a track where the bass is out for BASS_OUT_MAX of the time or more.
NEEDS_A_BASS = ("bass_move", "bass_hold", "bass_walk", "bass_pedal")
BASS_OUT_MAX = 0.5
# A measure whose low end is the usual case: only its high tail makes an aligned factor.
HIGH_ONLY = ("bass_out", "bass_pedal", "tempo_spread")
LEAD_NOISE = 0.124       # two hearings of a long track differ by this much on a lead share
FAMILY_WEIGHT = {"embed": 1.0}   # a family not named here weighs 1
# These measures follow the tempo (rank correlation of 0.44 to 0.60 on 323 tracks): a fast track has more onsets a
# second, fewer per beat and fewer chord changes per beat. When a pair has a tempo factor, a factor of one of these
# in the same direction says the tempo again: it joins the family of the tempo and counts once with it.
TEMPO_ECHO = ("rate.piano", "rate.drums", "density.piano", "density.drums", "harmony_rate")

# ---------------------------------------------------------------- clips

CLIP_SECONDS = 30.0
CLIP_PAD = 5.0           # a window of 20 s, with this much on each side
