"""The store of the new version: one SQLite file, `data/v2/trane.sqlite`.

The new version is generated data: a job writes it when a record is ingested, with no session present. The store
holds records, tracks, the works they play and who wrote them, sources and their quotes, tags, taggings, factors,
connections, texts, paths, features and ingest jobs. It sits beside the legacy content (`content/`) and never writes there.

One writer at a time: `writer()` takes an exclusive file lock beside the database and opens one immediate
transaction. Readers open the file read only and never wait for the lock (WAL mode).

The schema grows by numbered migrations in `MIGRATIONS`. `connect()` applies the missing ones.
"""

import contextlib
import fcntl
import json
import sqlite3
import time
from pathlib import Path

from trane import content

DIR = content.ROOT / "data" / "v2"
DB = DIR / "trane.sqlite"

TAG_TYPES = ("person", "label", "place", "era", "style", "term", "tune", "event")
ORIGINS = ("quote", "measurement", "discography")
LAYERS = ("social", "historical", "sound", "critical", "tune")
DIRECTIONS = ("aligned", "oppositional")
TEXT_KINDS_1 = ("essay", "featured", "note", "panel", "path")                 # migration 1
TEXT_KINDS_12 = (*TEXT_KINDS_1, "connection")                                 # migration 12
TEXT_KINDS = (*TEXT_KINDS_12, "era")                                          # migration 14
CURATED_LISTS = ("alike", "apart")       # the two lists of a record (trane-a108)
CURATED_BASIS = ("grounded", "memory")   # memory: the pair is no candidate of the store, or no point of its story has a ground
CLASS_RELATIONS = ("likens", "contrasts", "names")                          # migration 2
READ_RELATIONS = ("likens", "contrasts", "groups", "names", "misread")      # migration 9
WORK_ROLES = ("composer", "writer", "lyricist")
NAMED_BY = ("critic", "artist")            # who names a record with an era or a style
DISSENTS = ("denies", "artist rejects")    # a quote that refuses the name
TAG_RELATIONS = ("applies", "denies", "artist rejects", "mentions")
LINK_HOW = ("select", "index", "wanted")   # a harvest link: a model said yes, the Ask index names the record, a book to fetch
JOB_STATUS = ("queued", "running", "waiting", "done", "failed", "stopped")   # waiting: for the machine with the graphics card; stopped: the spend limit
NOTE_REASONS = ("source", "form", "outlier")
CLAIM_RELATIONS = ("first", "break", "from", "against", "brought")   # what a source says about people and ideas (trane-a107)
CLAIM_KINDS = ("person", "group", "record", "label", "place", "style", "era", "term", "idea")
CLAIM_SIDES = ("music", "society")       # society: the business, the politics and the life around the music
PATH_STATUS = ("shown", "dropped")       # dropped: a chain that the model refused, or whose text failed the check


def _in(col: str, values: tuple) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


MIGRATIONS = [
    # 1: the model of trane-a90.
    f"""
    CREATE TABLE records (
        id TEXT PRIMARY KEY,                  -- slug: kind-of-blue
        title TEXT NOT NULL,
        artist TEXT NOT NULL,
        year INTEGER,                         -- the recording year
        recorded TEXT NOT NULL DEFAULT '',    -- free text: dates, studio, label
        recorded_on TEXT,                     -- first session, YYYY-MM-DD
        label TEXT NOT NULL DEFAULT '',
        folder TEXT,                          -- the folder on the shelf
        jellyfin_id TEXT,
        mb_release_group TEXT,
        mb_release TEXT,
        mb_note TEXT NOT NULL DEFAULT '',     -- how the release was matched, or why not
        featured TEXT,                        -- a track id; trane-a91 picks it
        seed TEXT NOT NULL DEFAULT '',        -- the words that brought the record in
        came_from TEXT NOT NULL,              -- 'legacy' or 'ingest:<job id>'
        added_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    CREATE TABLE tracks (
        id TEXT PRIMARY KEY,                  -- <record>/<track slug>
        record TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        slug TEXT NOT NULL,
        disc INTEGER NOT NULL DEFAULT 1,
        position INTEGER NOT NULL,
        title TEXT NOT NULL,
        duration REAL,
        file TEXT,                            -- file name inside the record folder
        jellyfin_id TEXT,
        mb_recording TEXT,
        UNIQUE (record, slug),
        UNIQUE (record, disc, position)
    );
    CREATE TABLE track_works (
        track TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        mb_work TEXT NOT NULL,
        title TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (track, mb_work)
    );
    CREATE TABLE credits (                    -- who plays on what: the discography fact behind a person tag
        record TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        track TEXT REFERENCES tracks(id) ON DELETE CASCADE,  -- null: the whole record
        tag TEXT NOT NULL REFERENCES tags(id),
        role TEXT NOT NULL DEFAULT '',
        fact TEXT NOT NULL                    -- where it is stated: mb:release/<id>, legacy:records/<id>/personnel/<n>
    );
    CREATE UNIQUE INDEX credits_once ON credits(record, coalesce(track, ''), tag, role, fact);
    CREATE TABLE sources (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        title TEXT NOT NULL,
        author TEXT NOT NULL DEFAULT '',
        venue TEXT NOT NULL DEFAULT '',       -- legacy `in`
        year INTEGER,
        publisher TEXT NOT NULL DEFAULT '',
        url TEXT NOT NULL DEFAULT '',
        isbn TEXT NOT NULL DEFAULT '',
        doi TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '',
        stance TEXT NOT NULL DEFAULT 'unset',
        stance_from TEXT NOT NULL DEFAULT 'none',
        text_file TEXT,                       -- data/sources/<id>.txt when stored
        text_sha256 TEXT
    );
    CREATE TABLE quotes (
        id TEXT PRIMARY KEY,
        source TEXT NOT NULL REFERENCES sources(id),
        quote TEXT NOT NULL,
        page TEXT NOT NULL DEFAULT '',
        url TEXT NOT NULL DEFAULT '',
        why TEXT NOT NULL DEFAULT '',
        record TEXT REFERENCES records(id) ON DELETE CASCADE,  -- what the quote is about; null: no record
        track TEXT REFERENCES tracks(id) ON DELETE CASCADE,
        t REAL,                               -- a moment of the track
        found INTEGER NOT NULL DEFAULT 0,     -- 1: the check found it in the stored text
        CHECK (t IS NULL OR track IS NOT NULL),
        CHECK (track IS NULL OR record IS NOT NULL)
    );
    CREATE TABLE tags (
        id TEXT PRIMARY KEY,                  -- <type>:<slug>
        type TEXT NOT NULL CHECK ({_in('type', TAG_TYPES)}),
        name TEXT NOT NULL,
        short TEXT NOT NULL DEFAULT '',
        body TEXT NOT NULL DEFAULT '',        -- the panel text, light markdown
        aliases TEXT NOT NULL DEFAULT '[]',   -- JSON list
        mbid TEXT,                            -- a MusicBrainz artist, label, place or work
        span_from INTEGER,                    -- an era: first and last year
        span_to INTEGER,
        clip TEXT,                            -- JSON: record, track, start, end, label
        sources TEXT NOT NULL DEFAULT '[]',   -- JSON list of source and quote ids the body was written from
        extra TEXT NOT NULL DEFAULT '{{}}',   -- JSON: legacy fields with no column (a concept's tier, listen, later)
        CHECK (id = type || ':' || substr(id, length(type) + 2))
    );
    CREATE TABLE taggings (
        id INTEGER PRIMARY KEY,
        tag TEXT NOT NULL REFERENCES tags(id),
        record TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        track TEXT REFERENCES tracks(id) ON DELETE CASCADE,
        t_start REAL,
        t_end REAL,
        origin TEXT NOT NULL CHECK ({_in('origin', ORIGINS)}),
        origin_ref TEXT NOT NULL CHECK (length(origin_ref) > 0),  -- quote:<id>, feature:<id>, mb:…, legacy:…
        CHECK (t_start IS NULL OR track IS NOT NULL),
        CHECK (t_end IS NULL OR t_start IS NOT NULL),
        UNIQUE (tag, record, track, t_start, origin, origin_ref)
    );
    CREATE UNIQUE INDEX taggings_once ON taggings(tag, record, coalesce(track, ''), coalesce(t_start, -1), origin, origin_ref);
    CREATE TABLE features (
        id INTEGER PRIMARY KEY,
        track TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        value REAL,
        data TEXT,                            -- JSON for a series or a vector
        t_start REAL,
        t_end REAL,
        method TEXT NOT NULL,                 -- module and version that measured it
        computed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    CREATE TABLE factors (
        id INTEGER PRIMARY KEY,
        layer TEXT NOT NULL CHECK ({_in('layer', LAYERS)}),
        grain TEXT NOT NULL CHECK (grain IN ('record', 'track')),
        a TEXT NOT NULL,
        b TEXT NOT NULL,
        direction TEXT NOT NULL CHECK ({_in('direction', DIRECTIONS)}),
        strength REAL NOT NULL CHECK (strength >= 0 AND strength <= 1),
        evidence TEXT NOT NULL CHECK (json_valid(evidence) AND json_array_length(evidence) > 0),
        clip_a TEXT,                          -- JSON: start, end
        clip_b TEXT,
        line TEXT NOT NULL DEFAULT '',        -- what the factor is, made by code
        made_by TEXT NOT NULL,
        CHECK (a < b)
    );
    CREATE TABLE connections (
        grain TEXT NOT NULL CHECK (grain IN ('record', 'track')),
        a TEXT NOT NULL,
        b TEXT NOT NULL,
        strength REAL NOT NULL,
        direction TEXT NOT NULL CHECK ({_in('direction', DIRECTIONS)}),
        lines TEXT NOT NULL DEFAULT '{{}}',   -- JSON: layer -> one line
        factors TEXT NOT NULL DEFAULT '[]',   -- JSON list of factor ids
        PRIMARY KEY (grain, a, b),
        CHECK (a < b)
    );
    CREATE TABLE texts (
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL CHECK ({_in('kind', TEXT_KINDS_1)}),
        record TEXT REFERENCES records(id) ON DELETE CASCADE,
        track TEXT REFERENCES tracks(id) ON DELETE CASCADE,
        t REAL,
        tag TEXT REFERENCES tags(id),
        path TEXT REFERENCES paths(id) ON DELETE CASCADE,
        body TEXT NOT NULL,
        sources TEXT NOT NULL CHECK (json_valid(sources)),  -- JSON list of source and quote ids it was written from
        written_by TEXT NOT NULL,             -- model and prompt version
        written_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    CREATE TABLE paths (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    CREATE TABLE path_steps (
        path TEXT NOT NULL REFERENCES paths(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        track TEXT NOT NULL REFERENCES tracks(id),
        start REAL,
        end REAL,
        factor INTEGER REFERENCES factors(id),
        PRIMARY KEY (path, position)
    );
    CREATE TABLE jobs (
        id INTEGER PRIMARY KEY,
        record TEXT,
        request TEXT NOT NULL DEFAULT '{{}}', -- JSON: what was asked
        stage TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed')),
        log TEXT NOT NULL DEFAULT '',
        cost_usd REAL NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    CREATE INDEX taggings_record ON taggings(record);
    CREATE INDEX taggings_tag ON taggings(tag);
    CREATE INDEX quotes_record ON quotes(record);
    CREATE INDEX factors_a ON factors(grain, a);
    CREATE INDEX factors_b ON factors(grain, b);
    CREATE INDEX features_track ON features(track, name);
    """,
    # 2: the connection engine (trane-a91).
    f"""
    ALTER TABLE factors ADD COLUMN kind TEXT NOT NULL DEFAULT '';   -- what makes it: person:<slug>, measure:<name>, work:<mbid>
    ALTER TABLE factors ADD COLUMN data TEXT NOT NULL DEFAULT '{{}}' CHECK (json_valid(data));   -- JSON: what the factor shows
    CREATE UNIQUE INDEX factors_key ON factors(grain, a, b, layer, kind);
    ALTER TABLE connections ADD COLUMN aligned REAL NOT NULL DEFAULT 0;        -- the sum of the aligned layer scores
    ALTER TABLE connections ADD COLUMN oppositional REAL NOT NULL DEFAULT 0;   -- the contrast plus the common ground; 0: not oppositional
    ALTER TABLE connections ADD COLUMN layers TEXT NOT NULL DEFAULT '{{}}';    -- JSON: layer -> aligned, oppositional, own
    CREATE TABLE ranks (                      -- the place of a measured value in the library
        track TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        value REAL NOT NULL,
        place INTEGER NOT NULL,               -- 1: the highest value
        of INTEGER NOT NULL,                  -- how many tracks have the measure
        share REAL NOT NULL,                  -- the share of those tracks with a lower value, 0 to 1
        feature INTEGER NOT NULL REFERENCES features(id) ON DELETE CASCADE,
        t_start REAL,                         -- the window where the value holds; only for a value in a tail
        t_end REAL,
        PRIMARY KEY (track, name)
    );
    CREATE TABLE classes (                    -- what a model said that one linking quote or passage does with a pair
        key TEXT PRIMARY KEY,                 -- critical.key(a, b, text)
        grain TEXT NOT NULL,
        a TEXT NOT NULL,
        b TEXT NOT NULL,
        ref TEXT NOT NULL,                    -- quote:<id> or source:<id>
        text TEXT NOT NULL,
        relation TEXT NOT NULL CHECK ({_in('relation', CLASS_RELATIONS)}),
        words TEXT NOT NULL DEFAULT '',       -- the words of the text that show it, verbatim
        model TEXT NOT NULL,
        at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    """,
    # 3: the tag of an obvious connection (trane-a91, round 2).
    """
    ALTER TABLE connections ADD COLUMN same_leader INTEGER NOT NULL DEFAULT 0;   -- 1: one person leads both records
    """,
    # 4: who wrote a work (trane-a102).
    f"""
    CREATE TABLE work_credits (               -- who wrote a work: the discography fact behind a composer
        mb_work TEXT NOT NULL,                -- a work of track_works
        tag TEXT NOT NULL REFERENCES tags(id),  -- a person tag with its MusicBrainz artist id
        role TEXT NOT NULL CHECK ({_in('role', WORK_ROLES)}),
        fact TEXT NOT NULL,                   -- where it is stated: mb:work/<id>, manual:works/<track id>
        PRIMARY KEY (mb_work, tag, role)
    );
    CREATE INDEX work_credits_tag ON work_credits(tag);
    """,
    # 5: tags and their panels (trane-a93).
    f"""
    ALTER TABLE taggings ADD COLUMN named_by TEXT CHECK (named_by IS NULL OR {_in('named_by', NAMED_BY)});   -- an era or a style: who names the record so
    ALTER TABLE taggings ADD COLUMN dissent TEXT CHECK (dissent IS NULL OR {_in('dissent', DISSENTS)});      -- the quote denies the name, or says the artist rejects it
    ALTER TABLE texts ADD COLUMN basis INTEGER;   -- a panel: the independent sources of its pack when it was written
    CREATE TABLE tag_classes (                    -- what a model said that one sentence does with a record and an era or style name
        key TEXT PRIMARY KEY,                     -- tags.key(tag, record, text)
        tag TEXT NOT NULL,
        record TEXT NOT NULL,
        track TEXT,                               -- the sentence names a track of the record, not the record
        ref TEXT NOT NULL,                        -- quote:<id>, or passage:<source>#<chunk>
        source TEXT NOT NULL,
        pages TEXT NOT NULL DEFAULT '',
        text TEXT NOT NULL,
        relation TEXT NOT NULL CHECK ({_in('relation', TAG_RELATIONS)}),
        named_by TEXT,
        words TEXT NOT NULL DEFAULT '',           -- the words of the text that show it, verbatim
        model TEXT NOT NULL,
        at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    CREATE INDEX texts_tag ON texts(tag);
    """,
    # 6: the sources that belong to a record: the hand-over of the harvest to the pack (trane-a94).
    f"""
    CREATE TABLE record_sources (
        record TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        source TEXT NOT NULL REFERENCES sources(id),
        how TEXT NOT NULL CHECK ({_in('how', LINK_HOW)}),
        ref TEXT NOT NULL DEFAULT '',         -- what found it: the search query, or the index chunk
        made_by TEXT NOT NULL,                -- the harvest version, and the model that selected it
        at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        PRIMARY KEY (record, source)
    );
    CREATE INDEX record_sources_source ON record_sources(source);
    """,
    # 7: the ingest job (trane-a96). The jobs table of migration 1 was never filled: it is made again with the stages.
    # A note keeps where it stands in words and why it stands there.
    f"""
    DROP TABLE jobs;
    CREATE TABLE jobs (
        id INTEGER PRIMARY KEY,
        request INTEGER,                      -- the ingest request of data/home.sqlite, when one asked for the job
        album TEXT NOT NULL,                  -- the Jellyfin album id
        folder TEXT NOT NULL,                 -- the album folder under the music root
        title TEXT NOT NULL DEFAULT '',
        artist TEXT NOT NULL DEFAULT '',
        seed TEXT NOT NULL DEFAULT '',        -- the words that bring the record in
        user TEXT NOT NULL DEFAULT '',
        record TEXT,                          -- the record id, once the resolve stage made it
        stage TEXT NOT NULL DEFAULT '',       -- the stage that runs, or the stage that failed
        done TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(done)),      -- the stages done, in order
        status TEXT NOT NULL DEFAULT 'queued' CHECK ({_in('status', JOB_STATUS)}),
        costs TEXT NOT NULL DEFAULT '{{}}' CHECK (json_valid(costs)),  -- stage -> USD
        cost_usd REAL NOT NULL DEFAULT 0,
        limit_usd REAL NOT NULL,
        log TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '',
        result TEXT NOT NULL DEFAULT '{{}}' CHECK (json_valid(result)), -- what the stages report: failed texts, the separator, counts
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        started_at TEXT,
        updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        finished_at TEXT
    );
    CREATE INDEX jobs_status ON jobs(status);
    ALTER TABLE texts ADD COLUMN place TEXT;   -- a note: where it stands, in words ("the second chorus of the tenor")
    ALTER TABLE texts ADD COLUMN reason TEXT CHECK (reason IS NULL OR {_in('reason', NOTE_REASONS)});
    """,
    # 8: the paths (trane-a99). A path has a kind and a subject; they make its id. A step keeps the origins of its
    # moment (a term step), the line that code made for it, its score and the day it entered.
    f"""
    ALTER TABLE paths ADD COLUMN kind TEXT NOT NULL DEFAULT '';       -- player, term, measure, tune
    ALTER TABLE paths ADD COLUMN subject TEXT NOT NULL DEFAULT '';    -- person:<slug>, term:<slug>, measure:<name>, work:<mbid>
    ALTER TABLE paths ADD COLUMN status TEXT NOT NULL DEFAULT 'shown' CHECK ({_in('status', PATH_STATUS)});
    ALTER TABLE paths ADD COLUMN created_at TEXT;                     -- the day the path was made, YYYY-MM-DD
    ALTER TABLE paths ADD COLUMN changed_at TEXT;                     -- the day its steps last changed
    ALTER TABLE paths ADD COLUMN data TEXT NOT NULL DEFAULT '{{}}' CHECK (json_valid(data));   -- name, score, seen; a dropped chain: its tracks
    ALTER TABLE path_steps ADD COLUMN ground TEXT NOT NULL DEFAULT '{{}}' CHECK (json_valid(ground));   -- a term step: tag, refs
    ALTER TABLE path_steps ADD COLUMN why TEXT NOT NULL DEFAULT '';   -- what joins it with the step before, made by code
    ALTER TABLE path_steps ADD COLUMN score REAL NOT NULL DEFAULT 0;
    ALTER TABLE path_steps ADD COLUMN added_at TEXT;                  -- the day the track entered the path
    CREATE INDEX texts_path ON texts(path);
    """,
    # 9: what a linking text says (trane-a105). The old classes answered a smaller question, so their texts are read
    # again: the table is made new.
    f"""
    DROP TABLE classes;
    CREATE TABLE classes (                    -- what a model read in one linking quote or passage about a pair
        key TEXT PRIMARY KEY,                 -- critical.key(a, b, text)
        grain TEXT NOT NULL,
        a TEXT NOT NULL,
        b TEXT NOT NULL,
        ref TEXT NOT NULL,                    -- quote:<id> or source:<id>
        pages TEXT NOT NULL DEFAULT '',
        text TEXT NOT NULL,
        relation TEXT NOT NULL CHECK ({_in('relation', READ_RELATIONS)}),
        words TEXT NOT NULL DEFAULT '',       -- the words of the text that show it, verbatim
        said TEXT NOT NULL DEFAULT '',        -- what the text says about the pair, in one line; a misread: what the title stands for
        facts TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(facts)),   -- [{{kind, record, track, value, instrument, words}}]
        model TEXT NOT NULL,
        at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    """,
    # 10: two records that one chapter treats together (trane-a106). A hint for the curator: never a factor, and the
    # engine does not read it.
    """
    CREATE TABLE nominations (
        id INTEGER PRIMARY KEY,
        a TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        b TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        source TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
        chapter INTEGER,                      -- the number of the chapter; null: a window of a text with no chapters
        chapter_title TEXT NOT NULL DEFAULT '',
        first INTEGER NOT NULL,               -- the first and the last index chunk of the chapter or the window
        last INTEGER NOT NULL,
        chunks_a TEXT NOT NULL CHECK (json_valid(chunks_a) AND json_array_length(chunks_a) > 0),   -- JSON list of chunk ids that name a
        chunks_b TEXT NOT NULL CHECK (json_valid(chunks_b) AND json_array_length(chunks_b) > 0),
        times_a INTEGER NOT NULL,             -- how often the chapter names a, lists left out
        times_b INTEGER NOT NULL,
        years INTEGER,                        -- the years between the first sessions
        score REAL NOT NULL CHECK (score > 0 AND score <= 1),
        made_by TEXT NOT NULL,
        at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        CHECK (a < b AND first <= last),
        UNIQUE (a, b, source, first)
    );
    CREATE INDEX nominations_b ON nominations(b);
    """,
    # 11: what the literature claims about people and ideas (trane-a107): who was first, who broke with what, whose music
    # came out of whose. A claim is what one source says, never a fact of the store. A name that the store lacks stays a name.
    f"""
    CREATE TABLE claims (
        id TEXT PRIMARY KEY,                  -- a hash of the source, the relation, the names and the quote
        source TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
        chapter INTEGER,
        chapter_title TEXT NOT NULL DEFAULT '',
        pages TEXT NOT NULL DEFAULT '',
        relation TEXT NOT NULL CHECK ({_in('relation', CLAIM_RELATIONS)}),
        side TEXT NOT NULL DEFAULT 'music' CHECK ({_in('side', CLAIM_SIDES)}),
        subject TEXT NOT NULL CHECK (subject <> ''),       -- the name, as the source gives it, in full
        subject_kind TEXT NOT NULL CHECK ({_in('subject_kind', CLAIM_KINDS)}),
        subject_tag TEXT REFERENCES tags(id) ON DELETE SET NULL,
        subject_record TEXT REFERENCES records(id) ON DELETE SET NULL,
        object TEXT NOT NULL CHECK (object <> ''),
        object_kind TEXT NOT NULL CHECK ({_in('object_kind', CLAIM_KINDS)}),
        object_tag TEXT REFERENCES tags(id) ON DELETE SET NULL,
        object_record TEXT REFERENCES records(id) ON DELETE SET NULL,
        line TEXT NOT NULL,                   -- the claim in one sentence
        quote TEXT NOT NULL,                  -- verbatim
        speaker TEXT NOT NULL DEFAULT '',     -- the person quoted, when it is not the author
        weight INTEGER NOT NULL CHECK (weight IN (2, 3)),   -- 3: a listener would remember it, a historian could dispute it
        grp TEXT NOT NULL,                    -- the claims that make the same point; the id of the plainest one
        voices INTEGER NOT NULL DEFAULT 1 CHECK (voices > 0),   -- independent sources of the group
        made_by TEXT NOT NULL,
        at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    CREATE INDEX claims_source ON claims(source);
    CREATE INDEX claims_subject ON claims(subject_tag);
    CREATE INDEX claims_object ON claims(object_tag);
    CREATE INDEX claims_grp ON claims(grp);
    CREATE TABLE claim_disputes (             -- two groups that contradict each other
        a TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,       -- the head of a group
        b TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
        point TEXT NOT NULL CHECK (point <> ''),   -- what they disagree on, in a few words
        PRIMARY KEY (a, b),
        CHECK (a < b)
    );
    """,
    # 12: the curated lists (trane-a108). A record shows five connections alike and two apart at most, chosen by a
    # model from the engine's connections, the nominations and the claims. The text of a pair is a `texts` row of kind
    # `connection`. No foreign key to `records` here: the legacy import deletes a record and writes it again, and a
    # curated list must stay. The v2 check tests that each record resolves.
    f"""
    CREATE TABLE curated (                    -- one kept connection of one record
        record TEXT NOT NULL,
        other TEXT NOT NULL,
        list TEXT NOT NULL CHECK ({_in('list', CURATED_LISTS)}),
        position INTEGER NOT NULL CHECK (position > 0),   -- the order of the page, per list
        basis TEXT NOT NULL CHECK ({_in('basis', CURATED_BASIS)}),
        pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1)),   -- 1: a shown path uses the pair, so it cannot be displaced
        points TEXT NOT NULL CHECK (json_valid(points) AND json_array_length(points) > 0),   -- [{{text, memory, facts, grounds: [{{ref, kind, says, words, who, year, source}}]}}]
        tracks TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(tracks)),   -- [{{a, b, factor}}]: the track pairs that make it audible, a of record
        made_by TEXT NOT NULL,                -- the interpreter: harness:<model>, or the model id of the API route
        day TEXT NOT NULL,                    -- YYYY-MM-DD
        PRIMARY KEY (record, other),
        UNIQUE (record, list, position),
        CHECK (record <> other)
    );
    CREATE INDEX curated_other ON curated(other);
    CREATE TABLE curations (                  -- the last reading of each record
        record TEXT PRIMARY KEY,
        signature TEXT NOT NULL,              -- its candidates on that day: the record is due when they change
        made_by TEXT NOT NULL,
        day TEXT NOT NULL,
        left_out TEXT NOT NULL DEFAULT ''     -- the interpreter's words on what it did not keep
    );
    CREATE TABLE texts_12 (
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL CHECK ({_in('kind', TEXT_KINDS_12)}),
        record TEXT REFERENCES records(id) ON DELETE CASCADE,
        track TEXT REFERENCES tracks(id) ON DELETE CASCADE,
        t REAL,
        tag TEXT REFERENCES tags(id),
        path TEXT REFERENCES paths(id) ON DELETE CASCADE,
        body TEXT NOT NULL,
        sources TEXT NOT NULL CHECK (json_valid(sources)),
        written_by TEXT NOT NULL,
        written_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        basis INTEGER,
        place TEXT,
        reason TEXT CHECK (reason IS NULL OR {_in('reason', NOTE_REASONS)}),
        a TEXT,                               -- a connection: the pair of records, a < b
        b TEXT,
        head TEXT,                            -- a connection: 8 words at most
        sentences TEXT CHECK (sentences IS NULL OR json_valid(sentences)),   -- a connection: [{{text, memory, grounds: [refs]}}]
        seen TEXT,                            -- a connection: a hash of the points it was written from
        CHECK (kind <> 'connection' OR (a IS NOT NULL AND b IS NOT NULL AND a < b AND head IS NOT NULL AND sentences IS NOT NULL))
    );
    INSERT INTO texts_12 (id, kind, record, track, t, tag, path, body, sources, written_by, written_at, basis, place, reason)
        SELECT id, kind, record, track, t, tag, path, body, sources, written_by, written_at, basis, place, reason FROM texts;
    DROP TABLE texts;
    ALTER TABLE texts_12 RENAME TO texts;
    CREATE INDEX texts_tag ON texts(tag);
    CREATE INDEX texts_path ON texts(path);
    CREATE UNIQUE INDEX texts_pair ON texts(a, b) WHERE kind = 'connection';
    """,
    # 13: the eras of jazz (trane-a120). A record has one home: the record is the key. An era is no tag; it names the era
    # and style tags that it stands for. No foreign key to `records`, for the reason of migration 12.
    """
    CREATE TABLE eras (
        id TEXT PRIMARY KEY,                  -- a slug: hard-bop
        name TEXT NOT NULL UNIQUE CHECK (name <> ''),
        year_from INTEGER NOT NULL,           -- for the bar on the screen: a record outside the years is allowed
        year_to INTEGER NOT NULL,
        scope TEXT NOT NULL CHECK (scope <> ''),   -- what belongs and what does not: the filer reads it
        tags TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(tags)),       -- JSON list of era and style tag ids
        founded TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(founded)), -- an era of the filer: {record, reason, nearest: [{era, why}]}
        made_by TEXT NOT NULL,                -- session, or the model id
        made_on TEXT NOT NULL,                -- YYYY-MM-DD
        changed_on TEXT NOT NULL,
        CHECK (year_from <= year_to)
    );
    CREATE TABLE era_records (
        record TEXT PRIMARY KEY,
        era TEXT NOT NULL REFERENCES eras(id),
        reason TEXT NOT NULL CHECK (reason <> ''),   -- one line
        refs TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(refs)),   -- JSON list: quote:, claim:, record: (a kept connection), facts
        memory INTEGER NOT NULL DEFAULT 0 CHECK (memory IN (0, 1)),  -- 1: the reason rests on memory, in whole or in part
        filed_by TEXT NOT NULL,               -- marco, session, or the model id
        filed_on TEXT NOT NULL,               -- YYYY-MM-DD; the day of the move when the record moved
        moved_from TEXT REFERENCES eras(id)   -- the home before this one
    );
    CREATE INDEX era_records_era ON era_records(era);
    """,
    # 14: the text of an era (trane-a121): one `texts` row of kind `era` per era. `body` is the plain text; `sentences` holds
    # its parts: the usual story, the turn to the disputes, and each dispute with its passages and its tracks to hear.
    f"""
    CREATE TABLE texts_14 (
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL CHECK ({_in('kind', TEXT_KINDS)}),
        record TEXT REFERENCES records(id) ON DELETE CASCADE,
        track TEXT REFERENCES tracks(id) ON DELETE CASCADE,
        t REAL,
        tag TEXT REFERENCES tags(id),
        path TEXT REFERENCES paths(id) ON DELETE CASCADE,
        body TEXT NOT NULL,
        sources TEXT NOT NULL CHECK (json_valid(sources)),
        written_by TEXT NOT NULL,
        written_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        basis INTEGER,
        place TEXT,
        reason TEXT CHECK (reason IS NULL OR {_in('reason', NOTE_REASONS)}),
        a TEXT,                               -- a connection: the pair of records, a < b
        b TEXT,
        head TEXT,                            -- a connection: 8 words at most
        sentences TEXT CHECK (sentences IS NULL OR json_valid(sentences)),   -- a connection: [{{text, memory, grounds: [refs]}}]; an era: {{story, turn, disputes}}
        seen TEXT,                            -- a connection: a hash of the points it was written from
        era TEXT REFERENCES eras(id) ON DELETE CASCADE,
        CHECK (kind <> 'connection' OR (a IS NOT NULL AND b IS NOT NULL AND a < b AND head IS NOT NULL AND sentences IS NOT NULL)),
        CHECK ((kind = 'era') = (era IS NOT NULL)),
        CHECK (kind <> 'era' OR sentences IS NOT NULL)
    );
    INSERT INTO texts_14 (id, kind, record, track, t, tag, path, body, sources, written_by, written_at, basis, place, reason, a, b, head, sentences, seen)
        SELECT id, kind, record, track, t, tag, path, body, sources, written_by, written_at, basis, place, reason, a, b, head, sentences, seen FROM texts;
    DROP TABLE texts;
    ALTER TABLE texts_14 RENAME TO texts;
    CREATE INDEX texts_tag ON texts(tag);
    CREATE INDEX texts_path ON texts(path);
    CREATE UNIQUE INDEX texts_pair ON texts(a, b) WHERE kind = 'connection';
    CREATE UNIQUE INDEX texts_era ON texts(era) WHERE kind = 'era';
    """,
]


def _open(path: Path, readonly: bool) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    else:
        conn = sqlite3.connect(path, timeout=30, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def migrate(conn: sqlite3.Connection) -> int:
    """Apply the missing migrations in one transaction each. Returns the schema version."""
    have = conn.execute("PRAGMA user_version").fetchone()[0]
    for n, sql in enumerate(MIGRATIONS[have:], start=have + 1):
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _statements(sql):
                conn.execute(stmt)
            conn.execute(f"PRAGMA user_version={n}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return len(MIGRATIONS)


def _statements(sql: str) -> list:
    out, buf = [], ""
    for line in sql.splitlines(keepends=True):
        buf += line
        if sqlite3.complete_statement(buf):
            out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return out


def reader(path: Path | None = None) -> sqlite3.Connection:
    """A read-only connection. The store must exist."""
    return _open(path or DB, readonly=True)


@contextlib.contextmanager
def writer(path: Path | None = None):
    """The one writer: an exclusive lock beside the database, then one immediate transaction.

    The body commits on a clean exit and rolls back on an exception. A second writer waits for the lock.
    """
    path = path or DB
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        conn = _open(path, readonly=False)
        try:
            migrate(conn)
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()


def upsert(conn: sqlite3.Connection, table: str, row: dict) -> None:
    """Insert a row, or update the columns given when its primary key `id` exists. Never a delete, so no cascade."""
    keys = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    updates = ", ".join(f"{k} = excluded.{k}" for k in row if k != "id")
    conn.execute(f"INSERT INTO {table} ({keys}) VALUES ({marks}) ON CONFLICT(id) DO UPDATE SET {updates}", list(row.values()))


def add_tagging(conn, tag: str, record: str, origin: str, ref: str, track=None, t=None, end=None, named_by=None, dissent=None) -> int:
    """One tagging, once. SQLite's UNIQUE treats two NULLs as different, so the duplicate test is explicit (`IS`).

    The origin is required: the table refuses an unknown origin kind and an empty reference. `named_by` (an era or a
    style: `critic` or `artist`) and `dissent` (`denies`, `artist rejects`) belong to a tagging from a quote.
    """
    row = conn.execute(
        "SELECT id FROM taggings WHERE tag = ? AND record = ? AND track IS ? AND t_start IS ? AND origin = ? AND origin_ref = ?",
        (tag, record, track, t, origin, ref),
    ).fetchone()
    if row:
        return row[0]
    return conn.execute(
        "INSERT INTO taggings (tag, record, track, t_start, t_end, origin, origin_ref, named_by, dissent) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (tag, record, track, t, end, origin, ref, named_by, dissent),
    ).lastrowid


BACKUPS = DIR / "backups"
KEEP = 14


def backup(path: Path | None = None, folder: Path | None = None, keep: int = KEEP) -> Path | None:
    """An online snapshot of the store (SQLite's backup API: consistent while readers run).

    It goes to `data/v2/backups/trane-<UTC time>.sqlite`; the newest `keep` stay. Returns the new file, or None when
    there is no store yet. The ingest runner calls it after each write job, and `scripts/push-cloud.sh` before the
    push, which copies the newest snapshot to the cloud host as the off-site copy.
    """
    path = path or DB
    if not path.exists():
        return None
    folder = folder or path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = folder / f"trane-{stamp}.sqlite"
    n = 1
    while out.exists():
        out = folder / f"trane-{stamp}-{n}.sqlite"
        n += 1
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    for old in sorted(folder.glob("trane-*.sqlite"))[:-keep]:
        old.unlink()
    return out


def latest_backup(folder: Path | None = None) -> Path | None:
    snaps = sorted((folder or BACKUPS).glob("trane-*.sqlite"))
    return snaps[-1] if snaps else None


def main(argv=None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description="The v2 store: create or migrate it, or take a snapshot.")
    ap.add_argument("command", choices=("migrate", "backup"))
    ap.add_argument("--db", type=Path, default=None)
    args = ap.parse_args(argv)
    if args.command == "migrate":
        with writer(args.db) as conn:
            print(f"schema version {conn.execute('PRAGMA user_version').fetchone()[0]}")
    else:
        out = backup(args.db)
        print(out if out else "no store: nothing to back up")


def catalogue(conn: sqlite3.Connection | None = None) -> dict:
    """Source id -> bibliographic record, in the shape of `content.load_sources()`.

    The legacy list (`content/sources.yaml`) first; then every source of the store that it lacks: those a harvest
    found (trane-a94). Without a store, the legacy list alone.
    """
    out = content.load_sources()
    own = conn is None
    if own:
        if not DB.exists():
            return out
        conn = reader()
    try:
        rows = conn.execute("SELECT * FROM sources").fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        if own:
            conn.close()
    for r in rows:
        if r["id"] in out:
            continue
        out[r["id"]] = {"id": r["id"], "kind": r["kind"], "title": r["title"], "author": r["author"], "in": r["venue"],
                        "year": r["year"], "publisher": r["publisher"], "url": r["url"], "isbn": r["isbn"], "doi": r["doi"],
                        "note": r["note"], "shelf": "", "stance": r["stance"], "stance_from": r["stance_from"]}
    return out


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def loads(text: str | None):
    return json.loads(text) if text else None


if __name__ == "__main__":
    main()
