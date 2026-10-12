"""One chat call through OpenRouter, with its cost.

The key is `OPENROUTER_API_KEY` in the environment or in .env. OpenRouter reports the cost of each call
(`usage.cost`, USD). A call without a reported cost is priced from the public model list. A call that
neither prices is an error: an unpriced call is never counted as free.
"""

import json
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


def _post(body: dict) -> dict:
    """POST once; a provider 502, 503 or 504 gets one retry (the eval saw Google time out now and then)."""
    try:
        return _post_once(body)
    except ModelError as e:
        if getattr(e, "code", None) in RETRY_CODES:
            return _post_once(body)
        raise


def _post_once(body: dict) -> dict:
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
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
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


def chat(model: str, messages: list, tools: list | None = None, tool_choice: str = "auto", max_tokens: int = 4000,
         effort: str = "low") -> dict:
    """One call. Returns {message, finish, usage, cost}. `message` is the assistant message as sent back.

    The cheap models think before they answer, and the thinking counts against `max_tokens`. Low effort keeps it short.
    """
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0.2, "usage": {"include": True},
            "reasoning": {"effort": effort}}
    if tools:
        body |= {"tools": tools, "tool_choice": tool_choice}
    r = _post(body)
    if "choices" not in r or not r["choices"]:
        raise ModelError(f"OpenRouter returned no choice: {json.dumps(r)[:300]}")
    choice = r["choices"][0]
    usage = r.get("usage") or {}
    return {"message": choice["message"], "finish": choice.get("finish_reason"), "usage": usage, "cost": cost(model, usage)}
