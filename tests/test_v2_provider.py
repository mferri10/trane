"""Who runs the models of the pipeline (trane-a117)."""

import json

import pytest

from trane.ask import model
from trane.evidence import hearing
from trane.v2 import ledger as ledger_mod
from trane.v2 import openai_batch as O
from trane.v2 import provider
from trane.v2.ingest import batch as B
from trane.v2.ingest import job as J
from trane.v2.ingest import runner as R


def test_the_setting_is_openai_unless_it_says_openrouter(monkeypatch):
    monkeypatch.delenv("TRANE_MODELS", raising=False)
    assert provider.name() == "openai"
    assert all(m.startswith("openai/") for m in provider.ROLES["openai"].values())
    assert set(provider.ROLES["openai"]) == set(provider.ROLES["openrouter"])
    monkeypatch.setenv("TRANE_MODELS", "openrouter")
    assert provider.model_of("hearer") == "google/gemini-4-carbon"
    monkeypatch.setenv("TRANE_MODELS", "other")
    with pytest.raises(SystemExit, match="TRANE_MODELS"):
        provider.name()


def test_every_model_of_the_openai_setting_has_a_price():
    for m in provider.ROLES["openai"].values():
        assert O.cost(m, {"prompt_tokens": 1000, "completion_tokens": 10}) > 0


def test_openai_sends_no_call_to_another_house(monkeypatch):
    monkeypatch.setenv("TRANE_MODELS", "openai")
    assert provider.chat_for("openai/gpt-6.1-terra") is O.chat
    with pytest.raises(model.ModelError, match="no call to deepseek"):
        ledger_mod.call("deepseek/deepseek-v4.1-flash", [], ledger=None, what="read")


def test_openrouter_works_as_before(monkeypatch):
    monkeypatch.setenv("TRANE_MODELS", "openrouter")
    monkeypatch.delenv("TRANE_OPENAI_DIRECT", raising=False)
    assert provider.chat_for("deepseek/x") is model.chat and provider.chat_for("openai/gpt-6.3-astra") is model.chat
    monkeypatch.setenv("TRANE_OPENAI_DIRECT", "1")
    assert provider.chat_for("openai/gpt-6.3-astra") is O.chat and provider.chat_for("deepseek/x") is model.chat


@pytest.mark.parametrize("setting, hearer", [("openai", "openai/gpt-6.3-astra"), ("openrouter", "google/gemini-4-carbon")])
def test_the_hearer_follows_the_setting_and_the_map_names_it(monkeypatch, tmp_path, setting, hearer):
    monkeypatch.setenv("TRANE_MODELS", setting)
    seen = []

    def chat(model_id, messages, **kw):
        seen.append(model_id)
        return {"message": {"content": json.dumps({"sections": [{"start": 0, "kind": "theme", "lead": "piano", "change": [], "what": "x"}]})},
                "finish": "stop", "usage": {}, "cost": 0.01}
    got = hearing.hear(tmp_path / "x.mp3", 60.0, "piano", ledger=tmp_path / "l.jsonl", cap=1.0, mp3=b"x", chat=chat)
    assert seen == [hearer] and got["hearer"] == hearer


def test_the_budget_of_a_batch_bounds_every_call_on_openai(monkeypatch, tmp_path):
    monkeypatch.setattr(B, "folder", lambda name: tmp_path)
    monkeypatch.setattr(J, "ledger", lambda jid: tmp_path / f"{jid}.jsonl")
    monkeypatch.setattr(hearing, "ledger_path", lambda: tmp_path / "hearing.jsonl")
    monkeypatch.setattr(B, "jobs", lambda name, db=None: [{"id": 1, "record": "ra", "costs": {"evidence": 0.5}}, {"id": 2, "record": "rb", "costs": {"evidence": 0.3}}])
    for f, row in (("hearing", {"record": "ra/one", "model": "openai/gpt-6.3-astra", "usd": 0.5}),
                   ("hearing", {"record": "rb/one", "model": "google/gemini-4-carbon", "usd": 0.3}),
                   ("1", {"model": "openai/gpt-6.1-terra", "usd": 0.1}), ("ledger", {"model": "deepseek/x", "usd": 0.2})):
        ledger_mod._write(tmp_path / f"{f}.jsonl", row)
    monkeypatch.setenv("TRANE_MODELS", "openai")
    assert B.spent("t") == pytest.approx(1.1)
    monkeypatch.setenv("TRANE_MODELS", "openrouter")
    assert B.spent("t") == pytest.approx(0.5)


def test_audio_goes_through_the_responses_api(monkeypatch):
    sent = []

    def request(path, data=None, timeout=0, **kw):
        sent.append((path, json.loads(data)))
        return json.dumps({"status": "completed", "output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
                           "usage": {"input_tokens": 1000, "output_tokens": 100, "input_tokens_details": {"cache_write_tokens": 400},
                                     "output_tokens_details": {"reasoning_tokens": 7}}}).encode()
    monkeypatch.setattr(O, "_request", request)
    msgs = [{"role": "user", "content": [{"type": "text", "text": "Hear it: JSON"}, {"type": "input_audio", "input_audio": {"data": "QUJD", "format": "mp3"}}]}]
    r = O.chat("openai/gpt-6.3-astra", msgs)
    path, body = sent[0]
    assert path == "/responses" and body["input"][0]["content"][1] == {"type": "input_audio", "audio_url": "data:audio/mpeg;base64,QUJD"}
    assert "max_output_tokens" not in body and body["store"] is False
    assert body["prompt_cache_options"] == O.body_of("openai/x", [])["prompt_cache_options"] == {"mode": "explicit"}   # no paid cache write
    assert r["finish"] == "stop" and r["message"]["content"] == "{}" and model.tokens(r["usage"])["reasoning"] == 7
    assert r["cost"] == pytest.approx((600 * 8 + 400 * 10 + 100 * 40) / 1e6)


def test_a_long_track_goes_to_openai_in_parts_and_comes_back_as_one_map(monkeypatch, tmp_path):
    cuts, prompts = [], []
    monkeypatch.setattr(hearing, "mp3_bytes", lambda audio, start=0.0, length=None, rate=None: cuts.append((start, length, rate)) or b"x")
    maps = [[{"start": 0, "kind": "theme", "lead": "piano"}, {"start": 600, "kind": "solo", "lead": "trumpet"}],
            [{"start": 0, "kind": "solo", "lead": "trumpet"}, {"start": 100, "kind": "solo", "lead": "piano"}]]

    def chat(model_id, messages, **kw):
        prompts.append(messages[0]["content"][0]["text"])
        return {"message": {"content": json.dumps({"sections": maps[len(prompts) - 1]})}, "finish": "stop", "usage": {}, "cost": 0.1}
    kw = {"ledger": tmp_path / "l.jsonl", "cap": 5.0, "chat": chat}
    got = hearing.hear(tmp_path / "x.mp3", 2000.0, "piano, trumpet", **kw)
    assert cuts == [(0.0, 1000.0, 24000), (1000.0, 1000.0, 24000)] and got["parts"] == 2
    assert [(s["start"], s["lead"]) for s in got["sections"]] == [(0.0, "piano"), (600.0, "trumpet"), (1100.0, "piano")]
    assert "part 1 of 2" in prompts[0] and "In the first two minutes" in prompts[0]
    assert "part 2 of 2" in prompts[1] and "first two minutes" not in prompts[1]
    monkeypatch.setenv("TRANE_MODELS", "openrouter")   # Gemini takes the whole track
    maps.append(maps[0])
    assert "parts" not in hearing.hear(tmp_path / "x.mp3", 2000.0, "piano, trumpet", **kw) and cuts[-1] == (0.0, None, None)
