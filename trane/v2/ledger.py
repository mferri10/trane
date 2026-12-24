"""The ledger of the model calls of the new version: one JSON line per call.

Every call of the pack and of the writer goes through `call()`. The line holds the tokens in, the tokens
out, the hidden reasoning tokens inside the output (a model bills them as output) and the cost in USD.
Only the ledger shows what a text costs.

    uv run python -m trane.v2.ledger <ledger.jsonl> [--by record|what|model]
"""

import argparse
import collections
import datetime
import json
import os
import re
import threading
from pathlib import Path

from trane.ask import model

_LOCK = threading.Lock()


class ReplyError(RuntimeError):
    pass


class Pending(Exception):
    """The answer of this call is not here yet: a bulk run sends it with the next batch (`trane.v2.openai_batch`)."""


def _default_chat(model_id: str):
    """OpenRouter, or OpenAI's own key for its models when TRANE_OPENAI_DIRECT is set (the canon batch, trane-a100)."""
    if model_id.startswith("openai/") and os.environ.get("TRANE_OPENAI_DIRECT") == "1":
        from trane.v2 import openai_batch

        return openai_batch.chat
    return model.chat


def parse_json(text: str) -> dict:
    """The JSON object of a reply. A model sometimes wraps it in a code fence or adds a line around it."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError:
        a, b = text.find("{"), text.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(text[a : b + 1])
            except ValueError:
                pass
    raise ReplyError(f"the reply is not JSON: {text[:200]!r}")


def call(model_id: str, messages: list, *, ledger: Path | None, what: str, record: str = "", effort: str = "low",
         timeout: float = 600, chat=None, **extra) -> dict:
    """One JSON call. Returns the parsed object. Writes one ledger line, also for a call that fails."""
    chat = chat or _default_chat(model_id)
    row = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "what": what, "record": record,
           "model": model_id, "effort": effort} | extra
    try:
        r = chat(model_id, messages, effort=effort, timeout=timeout, json_reply=True)
    except model.ModelError as e:
        _write(ledger, row | {"error": str(e)[:300], "in": 0, "out": 0, "reasoning": 0, "cached": 0, "usd": 0.0})
        raise
    row |= model.tokens(r["usage"]) | {"usd": round(r["cost"], 6), "finish": r["finish"]}
    if not r.get("replay"):   # a kept answer of a bulk run is billed once
        _write(ledger, row)
    if r["finish"] == "length":
        raise ReplyError(f"{what}: the reply was cut off at the model's limit")
    return parse_json(r["message"].get("content") or "")


def _write(ledger: Path | None, row: dict) -> None:
    if ledger is None:
        return
    with _LOCK:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with open(ledger, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def rows(ledger: Path) -> list:
    return [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()] if ledger.exists() else []


def total(items: list, by: str | None = None) -> dict:
    """Sums of calls, tokens and USD; with `by`, one sum per value of that field."""
    out = collections.defaultdict(lambda: {"calls": 0, "in": 0, "out": 0, "reasoning": 0, "usd": 0.0})
    for r in items:
        t = out[r.get(by, "") if by else "all"]
        t["calls"] += 1
        for k in ("in", "out", "reasoning"):
            t[k] += r.get(k, 0)
        t["usd"] = round(t["usd"] + r.get("usd", 0.0), 6)
    return dict(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ledger", type=Path)
    ap.add_argument("--by", default="what")
    args = ap.parse_args(argv)
    for key, t in sorted(total(rows(args.ledger), args.by).items()):
        print(f"{key:40} {t['calls']:4} calls  in {t['in']:9,}  out {t['out']:8,}  (reasoning {t['reasoning']:8,})  {t['usd']:8.4f} USD")
    t = total(rows(args.ledger))["all"] if rows(args.ledger) else None
    if t:
        print(f"{'total':40} {t['calls']:4} calls  in {t['in']:9,}  out {t['out']:8,}  (reasoning {t['reasoning']:8,})  {t['usd']:8.4f} USD")


if __name__ == "__main__":
    main()
