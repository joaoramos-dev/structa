from pathlib import Path

from structa_llm.cache import ResponseCache


def test_key_is_stable_and_sensitive_to_every_field(tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path)
    base = {"model": "claude-opus-5-5", "user": "hello"}
    assert cache.key(base) == cache.key(dict(reversed(list(base.items()))))
    assert cache.key(base) != cache.key({**base, "model": "claude-sonnet-5-5"})


def test_round_trip_and_miss(tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path)
    key = cache.key({"user": "hello"})
    assert cache.get(key) is None
    cache.put(key, {"answer": "{}", "cost_usd": 0.01})
    assert cache.get(key) == {"answer": "{}", "cost_usd": 0.01}
    assert (tmp_path / f"{key}.json").read_bytes().endswith(b"\n")
