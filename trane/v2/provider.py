"""Who runs the models of the pipeline: one setting for every paid call (trane-a117).

    TRANE_MODELS=openai        every call goes to OpenAI on its own key (`OPENAI_API_KEY`); no call reaches OpenRouter
    TRANE_MODELS=openrouter    the models of before, through OpenRouter (`OPENROUTER_API_KEY`)

The setting comes from the environment or the checkout's `.env`; unset, it is `openai`. The code asks here for the model
of a role and for the function that calls it, at each call. A process reads `.env` once: restart `trane-ingest` after
a change. Ask more is no part of the pipeline: it keeps its own model (`TRANE_ASK_MODEL`).

    uv run python -m trane.v2.provider      the setting, and the model of each role
"""

import os

from trane import jellyfin
from trane.ask import model

NAMES = ("openai", "openrouter")
PREFIX = "openai/"
# reader       reads passages for claims, groups the claims, picks the sources of a harvest
# classifier   says what one linking text or one tag sentence does
# hearer       hears a whole track and gives its sections (it must take audio in)
# writer       writes every text
# curator      picks the connections of a new record
ROLES = {
    "openai": {"reader": "openai/gpt-6.1-terra", "classifier": "openai/gpt-6.1-terra", "hearer": "openai/gpt-6.3-astra",
               "writer": "openai/gpt-6.3-astra", "curator": "openai/gpt-6.3-astra"},
    "openrouter": {"reader": "deepseek/deepseek-v4.1-flash", "classifier": "deepseek/deepseek-v4.1-flash",
                   "hearer": "google/gemini-4-carbon", "writer": "openai/gpt-6.3-astra", "curator": "anthropic/claude-opus-5.6"},
}


# The reasoning effort of the classifier. On 71 texts labelled by hand terra finds 62 right at low effort and 66 at
# medium, as many as DeepSeek at low (bench/connections/readings_truth.py, 2026-12-25).
CLASSIFIER_EFFORT = {"openai": "medium", "openrouter": "low"}


def name() -> str:
    got = (jellyfin.setting("TRANE_MODELS", "openai") or "openai").lower()
    if got not in NAMES:
        raise SystemExit(f"TRANE_MODELS is {got!r}: use one of {', '.join(NAMES)}")
    return got


def model_of(role: str) -> str:
    return ROLES[name()][role]


def classifier_effort() -> str:
    return CLASSIFIER_EFFORT[name()]


def chat_for(model_id: str):
    """The function that sends a call of this model. With the setting `openai`, a model of another house is refused:
    the call would need another account. With `openrouter`, TRANE_OPENAI_DIRECT=1 still sends OpenAI's models to
    OpenAI's own key (the canon batch, trane-a100)."""
    ours = model_id.startswith(PREFIX)
    if name() == "openai" and not ours:
        raise model.ModelError(f"the pipeline runs on OpenAI's own key (TRANE_MODELS=openai): no call to {model_id}")
    if name() == "openai" or (ours and os.environ.get("TRANE_OPENAI_DIRECT") == "1"):
        from trane.v2 import openai_batch

        return openai_batch.chat
    return model.chat


if __name__ == "__main__":
    print(f"TRANE_MODELS={name()}")
    for role, model_id in ROLES[name()].items():
        print(f"  {role:12} {model_id}")
