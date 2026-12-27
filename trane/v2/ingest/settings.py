"""The settings of the ingest pipeline. Each one may come from the environment (or the checkout's `.env`)."""

import os

from trane import jellyfin


def _get(name: str, default: str) -> str:
    return os.environ.get(name) or jellyfin.setting(name, default) or default


def limit_usd() -> float:
    """The spend limit of one record, in USD: every paid call of the job counts (pack, hearing, classes, writing,
    panels). The measured cost of one record is 0.85 to 1.34 USD at the plain price (trane-a92)."""
    return float(_get("TRANE_INGEST_LIMIT_USD", "3"))


# What a paid stage costs at most, before it starts: a stage that would pass the limit does not start.
# hearing: per minute of audio (0.007 to 0.011 measured). The others per record, from the bench and trane-a94.
# connect: about 0.0016 USD per linking text; *Pharoah* has 134, and a text that is not read makes no factor (trane-a105).
# paths: the most that the stage may spend. The first 14 paths cost 0.46 USD: 0.08 for the pick call, 0.03 per path (trane-a99).
# curate: the most that the stage may spend. One reading of the interpreter through the API cost 0.08 USD (a thin record)
# to 0.40 USD (a heavy one, two calls); a text of a pair costs about 0.023 USD, seven at most (bench of trane-a108).
ESTIMATE = {"hearing_per_min": 0.012, "harvest": 0.05, "pack": 0.35, "tags": 0.05, "connect": 0.25, "curate": 0.6, "write": 0.8,
            "panel": 0.15, "paths": 0.25, "eras": 0.15, "era_text": 1.0}
# The same with TRANE_MODELS=openai, at the plain price (trane-a117). hearing: 0.017 measured. pack: 0.65 for a record with 160,000
# words of passages. connect: 0.0018 a text. curate: 0.25 to 0.33 for one reading, and the texts of the pairs.
ESTIMATE_OPENAI = ESTIMATE | {"hearing_per_min": 0.018, "harvest": 0.25, "pack": 0.8, "tags": 0.1, "connect": 0.3, "curate": 0.7}
ERAS_LEAST = 0.05           # USD: with less room than this, the eras stage files no record: one answer must fit
ERA_TEXT_LEAST = 0.7        # USD: with less room than this, an era that the job founded gets no text: the finder and the writer must fit
PATHS_LEAST = 0.05          # USD: with less room than this under the limit, the paths stage calls no model
CURATE_LEAST = 0.45         # USD: with less room than this, the curate stage calls no model: a reading must fit

def estimate(stage: str) -> float:
    from trane.v2 import provider

    return (ESTIMATE_OPENAI if provider.name() == "openai" else ESTIMATE)[stage]


# The machine with the graphics card: BS-RoFormer SW makes the stems there (trane-a87).
def gpu_host() -> str:
    return _get("TRANE_GPU_HOST", "mferri@ayler")


def gpu_dir() -> str:
    """The working folder on that machine, relative to its home: venvs, weights, `env.sh`, `repo/`, `music/`."""
    return _get("TRANE_GPU_DIR", "trane-a87")


GPU_FREE_MB = 5000          # graphics memory the separator needs free (it uses about 4 GB)


STEMS_RETRY = 10 * 60       # seconds between two looks at that machine while a redo of the stems waits
RETRY = 10 * 60             # seconds before a failed stage runs again by itself
TRIES = 3                   # runs of one stage before the job fails
POLL = 60                   # seconds between two looks at the requests when nothing runs
FALLBACK_SEPARATOR = "htdemucs_6s"
HEARING_JOBS = 4            # tracks heard at a time: the hearing waits on the network


def curate() -> bool:
    """Does a job curate the connections of its record? The bulk run of the canon turns it off: a session then curates
    the whole library with subagents, at no API cost (trane-a108)."""
    return _get("TRANE_INGEST_CURATE", "1") not in ("0", "no", "false")


def panels() -> bool:
    """Does a job write the panels of the tags of its record that the type rule admits? (pre-brief q2)"""
    return _get("TRANE_INGEST_PANELS", "1") not in ("0", "no", "false")
