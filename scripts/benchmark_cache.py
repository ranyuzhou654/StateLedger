"""Measure wall time for empty and populated response caches on the same three dev dialogues."""
import hashlib
import json
import statistics
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from stateledger import llm
from stateledger.mlx_batch import MLXBatchEngine

ROOT = Path(__file__).resolve().parents[1]
MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
EMBED = "BAAI/bge-m3"
WARM_REPEATS = 3


@contextmanager
def private_cache():
    original = llm.CACHE_DIR, llm.EMBED_CACHE_DIR
    with tempfile.TemporaryDirectory(prefix="stateledger-bench-") as temp:
        try:
            llm.CACHE_DIR = Path(temp) / "generation"
            llm.EMBED_CACHE_DIR = Path(temp) / "vectors"
            yield
        finally:
            llm.CACHE_DIR, llm.EMBED_CACHE_DIR = original


def measure(method: str, dialogues: list, engine: MLXBatchEngine) -> dict:
    from run_ledgerdial_batch import (
        _aggregate_usage, _extract_all_turns, run_ablation_no_det, run_context_baseline,
        run_llm_free, run_stateledger_variant, run_summary,
    )

    start = time.perf_counter()
    if method.startswith("stateledger") or method == "ablation_no_det":
        grid, recs = _extract_all_turns(dialogues, engine)
        if method == "ablation_no_det":
            output = run_ablation_no_det(dialogues, engine, grid, recs)
        else:
            mode = method.removeprefix("stateledger_") if method != "stateledger" else "selective"
            output = run_stateledger_variant(dialogues, mode, engine, grid, recs)
    elif method == "summary":
        output = run_summary(dialogues, engine)
    elif method == "llm_free":
        output = run_llm_free(dialogues, engine)
    else:
        output = run_context_baseline(dialogues, method, engine, {"model": EMBED})
    elapsed = time.perf_counter() - start
    outputs = [(d["answers"], d["records"]) for d in output]
    sha = hashlib.sha256(json.dumps(outputs, sort_keys=True).encode()).hexdigest()
    return dict(seconds=round(elapsed, 6), usage=_aggregate_usage(output), sha256=sha)


def verify(cold: dict, warm: dict) -> None:
    if cold["sha256"] != warm["sha256"]:
        raise ValueError("Answers or ledgers changed on cache replay")
    for side in ("write", "read"):
        before, after = cold["usage"][side], warm["usage"][side]
        if before["cached_calls"]:
            raise ValueError(f"Cache hit during cold {side}")
        if after["cached_calls"] != after["calls"]:
            raise ValueError(f"Cache miss during warm {side}")
        for k in ("calls", "prompt_tokens", "completion_tokens"):
            if before[k] != after[k]:
                raise ValueError(f"Changed work on warm {side}/{k}")


def main():
    import mlx.core as mx
    from run_ledgerdial_batch import ALL_METHODS

    mx.set_cache_limit(512 * 1024**2)
    data = ROOT / "data/ledgerdial/dev.jsonl"
    subset = list(map(json.loads, data.read_text().splitlines()))[:3]
    out = ROOT / "results/cache_benchmark"
    out.mkdir(parents=True, exist_ok=True)
    config = dict(model=MODEL, embedding=EMBED, batch_size=12, ids=[d["id"] for d in subset],
                  data_sha256=hashlib.sha256(data.read_bytes()).hexdigest(), methods=ALL_METHODS,
                  turns=sum(len(d["turns"]) for d in subset), probes=sum(len(d["probes"]) for d in subset),
                  warm_repeats=WARM_REPEATS)
    dest = out / "results.json"
    report = {"config": config, "methods": {}}
    if dest.exists():
        report = json.loads(dest.read_text())
        if report["config"] != config:
            raise ValueError("Previous benchmark differs. Please keep its results separately.")
    engine = MLXBatchEngine(MODEL, batch_size=config["batch_size"])
    # Exclude model loading and a preliminary forward pass from both conditions.
    with private_cache():
        llm.embed(["Warmup"], model=EMBED)
        engine.chat_batch([[{"role": "user", "content": "Hello"}]], max_tokens=8)
    for method in ALL_METHODS:
        if method in report["methods"]:
            continue
        with private_cache():
            cold = measure(method, subset, engine)
            warm = [measure(method, subset, engine) for _ in range(WARM_REPEATS)]
            for run in warm:
                verify(cold, run)
        typical = statistics.median(row["seconds"] for row in warm)
        report["methods"][method] = dict(cold=cold, warm=warm, warm_median_s=typical)
        llm._atomic_write(dest, json.dumps(report, indent=2) + "\n")
        print(method, cold["seconds"], typical, flush=True)


if __name__ == "__main__":
    main()
