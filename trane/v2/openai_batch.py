"""The writer's calls on OpenAI's own key: one call now, or many calls as a batch at half the price (trane-a100).

The key is `OPENAI_API_KEY` in the environment or in .env. The ids keep OpenRouter's form (`openai/<model>`).

A bulk run does not hold one thread per answer. It keeps every answer on disk (`Replies`), and it runs the same code
again and again: `Chat` gives a kept answer, or notes the call and raises `ledger.Pending`. `rounds()` sends the calls
noted as a batch, waits, keeps the answers, and runs the code once more, until no call is missing. A text that fails
the check asks for its second call in the next round. A run that stops loses nothing: the answers and the ids of the
batches in flight are on disk.
"""

import datetime
import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from trane import sources
from trane.ask import model
from trane.v2 import ledger as ledger_mod

API = "https://api.openai.com/v1"
PREFIX = "openai/"
# USD per million tokens: input, cached input, output. The batch form costs half (OpenAI's model pages, 2026-12-25).
PRICES = {"gpt-6.3-astra": (8.0, 0.4, 40.0), "gpt-6.1-terra": (1.0, 0.05, 5.0), "gpt-6-luna": (0.1, 0.01, 0.5)}
CACHE_WRITE = 1.25             # a token written to the cache costs this much of a fresh one
# Explicit mode with no breakpoint: no cache write. Left alone, OpenAI writes every prompt to the cache and bills it at
# 1.25 of the input price; the pipeline sends hardly any prompt twice (5 % of the tokens of the canon batch were hits).
NO_CACHE = {"mode": "explicit"}
BATCH_SHARE = 0.5
POLL = 60                      # seconds between two looks at a batch
QUEUE_TOKENS = 1_500_000       # input tokens of one batch at most: the queue of a model has a limit per account
TRIES = 3                      # times one call goes into a batch before its error stands
ENDED = ("completed", "failed", "expired", "cancelled")
# The account cannot pay: a new try does not help.
NO_CREDIT = ("insufficient_quota", "credit_balance_exhausted", "billing_not_active", "billing_hard_limit_reached", "spend_limit")
QUEUE_FULL = ("token_limit_exceeded", "enqueued token limit")


class OutOfCredit(RuntimeError):
    """The OpenAI account cannot pay for more calls: the run pauses, and Marco decides."""


def _raise(code: int, text: str):
    if any(c in text for c in NO_CREDIT):
        raise OutOfCredit(f"OpenAI {code}: {text[:300]}")
    err = model.ModelError(f"OpenAI {code}: {text[:400]}")
    err.code = code
    raise err


def _request(path: str, data: bytes | None = None, kind: str = "application/json", timeout: float = 120) -> bytes:
    req = urllib.request.Request(API + path, data=data, headers={"Authorization": f"Bearer {sources.env('OPENAI_API_KEY')}"}
                                 | ({"Content-Type": kind} if data is not None else {}))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        _raise(e.code, e.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise model.ModelError(f"OpenAI unreachable: {e}") from e


def body_of(model_id: str, messages: list, effort: str = "low") -> dict:
    """The body of one call, the same in both forms. No output cap (standing rule 34)."""
    return {"model": model_id.removeprefix(PREFIX), "messages": messages, "reasoning_effort": effort,
            "response_format": {"type": "json_object"}, "prompt_cache_options": NO_CACHE}


def cost(model_id: str, usage: dict, share: float = 1.0) -> float:
    name = model_id.removeprefix(PREFIX)
    if name not in PRICES:
        raise model.ModelError(f"no price for {model_id}: the call is not counted as free")
    fresh, cached, out = PRICES[name]
    hit = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    wrote = (usage.get("prompt_tokens_details") or {}).get("cache_write_tokens") or 0
    n = (usage.get("prompt_tokens", 0) - hit - wrote) * fresh + wrote * fresh * CACHE_WRITE + hit * cached + usage.get("completion_tokens", 0) * out
    return round(n / 1e6 * share, 6)


def _reply(model_id: str, body: dict, share: float) -> dict:
    choice = body["choices"][0]
    usage = body.get("usage") or {}
    return {"message": {"content": choice["message"].get("content") or ""}, "finish": choice.get("finish_reason"), "usage": usage,
            "cost": cost(model_id, usage, share)}


def has_audio(messages: list) -> bool:
    return any(p.get("type") == "input_audio" for m in messages if isinstance(m["content"], list) for p in m["content"])


def audio_body(model_id: str, messages: list, effort: str) -> dict:
    """The body of a call that sends audio. OpenAI takes audio in the Responses API only (its guide, 2026-12-25)."""
    def part(p):
        if p["type"] == "input_audio":
            a = p["input_audio"]
            return {"type": "input_audio", "audio_url": f"data:audio/{'mpeg' if a['format'] == 'mp3' else a['format']};base64,{a['data']}"}
        return {"type": "input_text", "text": p["text"]}
    return {"model": model_id.removeprefix(PREFIX), "reasoning": {"effort": effort}, "text": {"format": {"type": "json_object"}}, "store": False,
            "prompt_cache_options": NO_CACHE,
            "input": [{"role": m["role"], "content": [part(p) for p in (m["content"] if isinstance(m["content"], list) else
                                                                        [{"type": "text", "text": m["content"]}])]} for m in messages]}


def _audio_reply(model_id: str, body: dict) -> dict:
    """The answer of the Responses API in the shape of the chat form."""
    if body.get("status") not in ("completed", "incomplete"):
        raise model.ModelError(f"OpenAI: {body.get('status')}: {json.dumps(body.get('error'))[:300]}")
    u = body.get("usage") or {}
    usage = {"prompt_tokens": u.get("input_tokens", 0), "completion_tokens": u.get("output_tokens", 0),
             "prompt_tokens_details": u.get("input_tokens_details") or {}, "completion_tokens_details": u.get("output_tokens_details") or {}}
    text = "".join(c.get("text", "") for o in body.get("output") or [] if o.get("type") == "message" for c in o.get("content") or [])
    return {"message": {"content": text}, "finish": "stop" if body["status"] == "completed" else "length", "usage": usage,
            "cost": cost(model_id, usage)}


def chat(model_id: str, messages: list, effort: str = "low", timeout: float = 600, json_reply: bool = True) -> dict:
    """One call now, at the plain price. The same shape as `trane.ask.model.chat`."""
    heard = has_audio(messages)
    data = json.dumps((audio_body if heard else body_of)(model_id, messages, effort)).encode()
    for attempt in (1, 2, 3):
        try:
            got = json.loads(_request("/responses" if heard else "/chat/completions", data, timeout=timeout))
            return _audio_reply(model_id, got) if heard else _reply(model_id, got, 1.0)
        except model.ModelError as e:
            if attempt == 3 or getattr(e, "code", 503) not in (429, 500, 502, 503, 504):
                raise
            time.sleep(10 * attempt)
    raise AssertionError


# ---------------- the answers on disk ----------------


def key_of(model_id: str, messages: list, effort: str) -> str:
    return hashlib.sha256(json.dumps([model_id, effort, messages], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:32]


class Replies:
    """The answers of a bulk run (`replies.jsonl`) and its batches in flight (`batches.json`), in one folder."""

    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.file, self.batches_file, self.billed_file = folder / "replies.jsonl", folder / "batches.json", folder / "billed.txt"
        self.lock = threading.Lock()
        self.got = {}
        if self.file.exists():
            for line in self.file.read_text().splitlines():
                try:
                    row = json.loads(line)
                except ValueError:   # a line cut by a crash: that call is asked again
                    continue
                self.got[row["key"]] = row
        self.billed = set(self.billed_file.read_text().split()) if self.billed_file.exists() else set()
        self.batches = json.loads(self.batches_file.read_text()) if self.batches_file.exists() else {}

    def keep(self, key: str, **row) -> None:
        with self.lock:
            self.got[key] = {"key": key} | row
            with open(self.file, "a") as f:
                f.write(json.dumps(self.got[key], ensure_ascii=False) + "\n")

    def save_batches(self) -> None:
        tmp = self.batches_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.batches, indent=1))
        tmp.replace(self.batches_file)


class Chat:
    """The chat function of a bulk run: a kept answer, or `Pending` and the call is noted in `missing`."""

    def __init__(self, replies: Replies):
        self.replies, self.missing = replies, {}

    def __call__(self, model_id: str, messages: list, effort: str = "low", timeout: float = 0, json_reply: bool = True) -> dict:
        key = key_of(model_id, messages, effort)
        with self.replies.lock:
            row = self.replies.got.get(key)
            if row is None:
                self.missing[key] = (model_id, messages, effort)
                raise ledger_mod.Pending(key)
            if row.get("error"):
                raise model.ModelError(row["error"])
            again = key in self.replies.billed   # the ledger gets one line per answer, also over two runs
            if not again:
                self.replies.billed.add(key)
                with open(self.replies.billed_file, "a") as f:
                    f.write(key + "\n")
        return row["reply"] | {"replay": again}


# ---------------- the batches ----------------


def _size(call: tuple) -> int:
    return sum(len(m["content"]) for m in call[1]) // 3   # tokens, on the high side


def chunks(calls: dict, limit: int = QUEUE_TOKENS) -> list:
    """The calls in batches of one model, `limit` input tokens at most each."""
    out, now, size = [], {}, 0
    for key, call in sorted(calls.items(), key=lambda x: (x[1][0], x[0])):
        if now and (size + _size(call) > limit or next(iter(now.values()))[0] != call[0]):
            out.append(now)
            now, size = {}, 0
        now[key] = call
        size += _size(call)
    return out + ([now] if now else [])


def submit(calls: dict, request=_request) -> str:
    """Send the calls as one batch. Returns its id."""
    lines = "\n".join(json.dumps({"custom_id": k, "method": "POST", "url": "/v1/chat/completions", "body": body_of(*c)}, ensure_ascii=False)
                      for k, c in calls.items()) + "\n"
    mark = uuid.uuid4().hex
    form = (f'--{mark}\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n--{mark}\r\nContent-Disposition: form-data; '
            f'name="file"; filename="calls.jsonl"\r\nContent-Type: application/jsonl\r\n\r\n').encode() + lines.encode() + f"\r\n--{mark}--\r\n".encode()
    file_id = json.loads(request("/files", form, f"multipart/form-data; boundary={mark}", 600))["id"]
    return json.loads(request("/batches", json.dumps({"input_file_id": file_id, "endpoint": "/v1/chat/completions",
                                                      "completion_window": "24h"}).encode()))["id"]


def collect(batch: dict, calls: dict, replies: Replies, request=_request) -> dict:
    """Keep the answers of an ended batch. Returns {key: error} of the calls with no answer."""
    failed = {}
    for name in ("output_file_id", "error_file_id"):
        if not batch.get(name):
            continue
        for line in request(f"/files/{batch[name]}/content", None, "", 600).decode().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            key, resp = row["custom_id"], row.get("response") or {}
            if key not in calls:
                continue
            if resp.get("status_code") == 200 and (resp.get("body") or {}).get("choices"):
                replies.keep(key, reply=_reply(calls[key][0], resp["body"], BATCH_SHARE), batch=batch["id"])
            else:
                failed[key] = json.dumps(row.get("error") or resp.get("body") or resp)[:400]
    return failed | {k: f"batch {batch['status']}" for k in calls if k not in replies.got and k not in failed}


def send(calls: dict, replies: Replies, log=print, sleep=time.sleep, request=_request) -> None:
    """Send calls and wait for every answer. One batch is in the queue at a time: the queue of the account is limited.
    A batch that the queue refuses goes again in halves. The batches of an earlier run are awaited first."""
    todo = [(None, {k: tuple(c) for k, c in b["calls"].items()}, bid) for bid, b in replies.batches.items()]
    flying = {k for _, c, _ in todo for k in c}
    todo += [(None, c, None) for c in chunks({k: c for k, c in calls.items() if k not in flying and k not in replies.got})]
    tried: dict = {}
    while todo:
        _, part, bid = todo.pop(0)
        if bid is None:
            bid = submit(part, request)
            replies.batches[bid] = {"calls": part, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
            replies.save_batches()
            log(f"batch {bid}: {len(part)} calls sent")
        while True:
            try:
                b = json.loads(request(f"/batches/{bid}"))
            except model.ModelError as e:
                if getattr(e, "code", 503) in (400, 401, 403, 404):
                    raise
                log(f"batch {bid}: {e}; look again")
                sleep(POLL)
                continue
            if b["status"] in ENDED:
                break
            sleep(POLL)
        why = json.dumps(b.get("errors") or "")
        failed = collect(b, part, replies, request)
        replies.batches.pop(bid)
        replies.save_batches()
        log(f"batch {bid}: {b['status']}; {len(part) - len(failed)} answers, {len(failed)} without")
        if any(c in t for c in NO_CREDIT for t in [why, *failed.values()]):
            raise OutOfCredit(f"batch {bid}: {why[:200]} {next(iter(failed.values()), '')[:200]}")
        if any(c in why for c in QUEUE_FULL):
            if len(part) == 1:
                raise model.ModelError(f"batch {bid}: one call does not fit in the queue: {why[:200]}")
            items = list(part.items())
            half = len(items) // 2
            log(f"batch {bid}: the queue is full; again in two halves")
            todo[:0] = [(None, dict(items[:half]), None), (None, dict(items[half:]), None)]
            sleep(POLL)
            continue
        if b["status"] == "failed":
            raise model.ModelError(f"batch {bid} failed: {why[:400]}")
        again = {}
        for k, err in failed.items():
            tried[k] = tried.get(k, 0) + 1
            if tried[k] < TRIES:
                again[k] = part[k]
            else:
                replies.keep(k, error=f"no answer in {TRIES} batches: {err}")
        if again:
            todo.append((None, again, None))


def rounds(fn, replies: Replies, log=print, most: int = 8, before=None, **kw):
    """Run `fn(chat)` until none of its calls is missing. `fn` catches `Pending` per item and returns its result.
    `before(calls)` runs before a round is sent: it may stop the run."""
    for n in range(1, most + 1):
        c = Chat(replies)
        out = fn(c)
        if not c.missing:
            return out
        log(f"round {n}: {len(c.missing)} calls")
        if before:
            before(c.missing)
        send(c.missing, replies, log=log, **kw)
    raise RuntimeError(f"calls are still missing after {most} rounds")
