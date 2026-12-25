"""One chat call through OpenRouter, with its cost.

The key is `OPENROUTER_API_KEY` in the environment or in .env. OpenRouter reports the cost of each call
(`usage.cost`, USD). A call without a reported cost is priced from the public model list. A call that
neither prices is an error: an unpriced call is never counted as free.
"""

import json
import os
import urllib.error
import urllib.request

from trane import sources

URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_URL = "https://openrouter.ai/api/v1/models"
TIMEOUT = 45
_PRICES: dict = {}


class ModelError(RuntimeError):
    pass


RETRY_CODES = (502, 503, 504)


def _post(body: dict, timeout: float = TIMEOUT) -> dict:
    """POST once; a provider 502, 503 or 504 gets one retry (the eval saw Google time out now and then)."""
    try:
        return _post_once(body, timeout)
    except ModelError as e:
        if getattr(e, "code", None) in RETRY_CODES:
            return _post_once(body, timeout)
        raise


def _post_once(body: dict, timeout: float = TIMEOUT) -> dict:
    if os.environ.get("TRANE_NO_OPENROUTER") == "1":   # a batch that Marco pays on OpenAI's own key (trane-a100)
        raise ModelError(f"no call on OpenRouter in this run: {body.get('model')}")
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {sources.env('OPENROUTER_API_KEY')}",
            "X-Title": "trane ask",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        err = ModelError(f"OpenRouter {e.code}: {e.read()[:300].decode('utf-8', 'replace')}")
        err.code = e.code
        raise err from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise ModelError(f"OpenRouter unreachable: {e}") from e


def prices(model: str) -> tuple[float, float] | None:
    """USD per token (prompt, completion) from OpenRouter's public list, cached for the process."""
    if not _PRICES:
        try:
            with urllib.request.urlopen(MODELS_URL, timeout=20) as r:
                for m in json.load(r)["data"]:
                    p = m.get("pricing") or {}
                    _PRICES[m["id"]] = (float(p.get("prompt") or 0), float(p.get("completion") or 0))
        except (OSError, ValueError, KeyError):
            return None
    return _PRICES.get(model)


def cost(model: str, usage: dict) -> float:
    if isinstance(usage.get("cost"), (int, float)):
        return float(usage["cost"])
    p = prices(model)
    if p is None or p == (0.0, 0.0):
        raise ModelError(f"no price for {model}: the call is not counted as free")
    return usage.get("prompt_tokens", 0) * p[0] + usage.get("completion_tokens", 0) * p[1]


def chat(model: str, messages: list, tools: list | None = None, tool_choice: str = "auto", effort: str = "low",
         timeout: float = TIMEOUT, json_reply: bool = False) -> dict:
    """One call. Returns {message, finish, usage, cost}. `message` is the assistant message as sent back.

    No output cap (standing rule 34): the call gets everything the model allows. Low effort keeps the thinking short.
    `timeout` is the wait in seconds: Ask keeps 45; a long text or a long reading needs more. `json_reply` asks
    for one JSON object as the reply.
    """
    body = {"model": model, "messages": messages, "temperature": 0.2, "usage": {"include": True},
            "reasoning": {"effort": effort}}
    if tools:
        body |= {"tools": tools, "tool_choice": tool_choice}
    if json_reply:
        body["response_format"] = {"type": "json_object"}
    r = _post(body, timeout)
    if "choices" not in r or not r["choices"]:
        raise ModelError(f"OpenRouter returned no choice: {json.dumps(r)[:300]}")
    choice = r["choices"][0]
    usage = r.get("usage") or {}
    return {"message": choice["message"], "finish": choice.get("finish_reason"), "usage": usage, "cost": cost(model, usage)}


def tokens(usage: dict) -> dict:
    """The token counts of one call: in, out, and the hidden reasoning inside out (billed as output)."""
    details = usage.get("completion_tokens_details") or {}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return {"in": usage.get("prompt_tokens", 0), "out": usage.get("completion_tokens", 0),
            "reasoning": details.get("reasoning_tokens") or 0, "cached": cached}
