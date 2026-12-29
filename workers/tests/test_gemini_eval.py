"""The Gemini evaluation against its fake server. Google Cloud is never contacted here."""
import importlib.util
import json
import pathlib
import sys

import pytest

EVAL = pathlib.Path(__file__).resolve().parents[2] / "eval"
sys.path.insert(0, str(EVAL))
spec = importlib.util.spec_from_file_location("gemini_eval", EVAL / "gemini_eval.py")
gemini = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gemini)

PROMPTS = [{"question_id": f"Q{n}", "system": "s", "user": f"question {n}", "passages": []} for n in range(3)]


def client(url, key="", max_calls=30, waits=None):
    return gemini.Client(url, key, per_minute=1e9, max_calls=max_calls, use_proxy=False,
                         sleep=lambda s: waits.append(s) if waits is not None else None)


def rows(folder):
    return [json.loads(line) for line in (folder / "rows.jsonl").open()]


def test_retries_a_429_and_saves_raw_replies(tmp_path):
    with gemini.fake_gemini(refuse=(2,)) as (url, seen):
        assert gemini.run(client(url), PROMPTS, "gemini-3.5-flash", "MINIMAL", tmp_path, {}) == ""
    assert [r["attempts"] for r in rows(tmp_path)] == [1, 2, 1]
    assert rows(tmp_path)[0]["raw"]["candidates"]
    path, body = seen[0]
    assert path == "/v1/publishers/google/models/gemini-3.5-flash:generateContent"  # and no key
    assert body["generationConfig"] == {"temperature": 0, "seed": 42, "maxOutputTokens": 120,
                                        "thinkingConfig": {"thinkingLevel": "MINIMAL"}}


def test_the_budget_counts_retries_and_a_second_run_continues(tmp_path):
    with gemini.fake_gemini(refuse=(1,)) as (url, seen):
        assert "maximum" in gemini.run(client(url, max_calls=2), PROMPTS, "m", "LOW", tmp_path, {})
        assert (len(seen), len(rows(tmp_path))) == (2, 1)
        assert gemini.run(client(url), PROMPTS, "m", "LOW", tmp_path, {}) == ""
    assert [r["question_id"] for r in rows(tmp_path)] == ["Q0", "Q1", "Q2"]
    assert json.loads((tmp_path / "meta.json").read_text())["complete"] is True


def test_the_key_is_sent_but_never_shown(tmp_path, capfd):
    with gemini.fake_gemini() as (url, seen):
        gemini.run(client(url, key="s3cret/key"), PROMPTS, "m", "LOW", tmp_path, {})
    assert seen[0][0].endswith("?key=s3cret%2Fkey")
    shown = capfd.readouterr()
    saved = "".join(p.read_text() for p in tmp_path.iterdir())
    assert "s3cret" not in shown.out + shown.err + saved


def test_the_proxy_of_the_environment_is_used(monkeypatch):
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    with gemini.fake_gemini() as (proxy, seen):
        monkeypatch.setenv("http_proxy", proxy)
        reply, *_ = gemini.Client("http://gemini.invalid", "", 1e9, 1).generate("m", {})
    assert reply["candidates"]
    assert seen[0][0].startswith("http://gemini.invalid/v1/publishers/")


def test_a_wrong_key_stops_at_once():
    with gemini.fake_gemini(refuse=(1,), code=403) as (url, seen), pytest.raises(gemini.Stop, match="HTTP 403"):
        client(url).generate("m", {})
    assert len(seen) == 1


def test_calls_are_spaced():
    waits = []
    with gemini.fake_gemini(refuse=()) as (url, _):
        slow = gemini.Client(url, "", per_minute=6, max_calls=2, use_proxy=False, sleep=waits.append)
        slow.generate("m", {})
        slow.generate("m", {})
    assert waits[0] == 0
    assert waits[1] == pytest.approx(10, abs=1)


def test_a_reply_without_text_is_not_a_success():
    row = gemini.row_for(PROMPTS[0], {"promptFeedback": {"blockReason": "SAFETY"}}, 1, 0.1)
    assert (row["status"], row["error"]) == ("BLOCKED", "no text, reason: SAFETY")


@pytest.mark.parametrize(("proxy", "bypass", "want"), [
    ("http://proxy:3128", "", False),
    ("https://proxy:3129", "", True),
    ("https://proxy:3129", "api.example", False),
])
def test_a_proxy_reached_over_tls_is_refused(monkeypatch, proxy, bypass, want):
    for name in ("https_proxy", "HTTPS_PROXY"):
        monkeypatch.setenv(name, proxy)
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(name, bypass)
    assert gemini.unsupported_proxy("https://api.example") is want
