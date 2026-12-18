import pytest

from scripts.benchmark_cache import private_cache, verify
from stateledger import llm


def test_private_cache_is_empty_disposable_and_restored_on_exception():
    old = llm.CACHE_DIR, llm.EMBED_CACHE_DIR
    with pytest.raises(RuntimeError):
        with private_cache():
            local = llm.CACHE_DIR
            assert local != old[0] and llm.EMBED_CACHE_DIR != old[1]
            assert not local.exists() and not llm.EMBED_CACHE_DIR.exists()
            llm._atomic_write(local / "example", "cached")
            raise RuntimeError("simulated stop")
    assert old == (llm.CACHE_DIR, llm.EMBED_CACHE_DIR)
    assert not local.exists()


def test_warm_measurement_requires_equal_outputs_and_all_hits():
    request = dict(calls=1, cached_calls=0, prompt_tokens=3, completion_tokens=4)
    cold = {"sha256": "a", "usage": {"write": request, "read": request}}
    with pytest.raises(ValueError, match="miss"):
        verify(cold, cold)
    warm = {"sha256": "a", "usage": {k: dict(request, cached_calls=1) for k in ("write", "read")}}
    verify(cold, warm)
    with pytest.raises(ValueError, match="cold"):
        verify(warm, warm)
    with pytest.raises(ValueError, match="changed"):
        verify(cold, dict(warm, sha256="b"))
