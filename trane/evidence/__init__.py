"""Evidence: what the model reads about a recording before it writes a note.

Stages live in `stages.py`, the cache in `core.py`, the CLI in `__main__.py`.
The heavy stages run in a separate ML venv through `_ml.py`. This file stays stdlib-free of
imports, because the ML venv imports it too.
"""
