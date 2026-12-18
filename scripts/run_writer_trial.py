"""Write the same histories with a second backbone. This study never generates or grades answers."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.run_ledgerdial_batch import _aggregate_usage, _extract_all_turns, run_llm_free, run_stateledger_variant
from stateledger.ledgerdial.explorer import archive_trace
from stateledger.mlx_batch import MLXBatchEngine
from stateledger.replay import CacheReplay

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "data/ledgerdial/phi_manifest.json").read_text())
PHI, REVISION = MANIFEST["model"], MANIFEST["revision"]
WEIGHTS = ROOT / ".cache/models" / (PHI.split("/")[-1] + "-" + REVISION[:12])
QWEN = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
METHODS = ("stateledger_never", "stateledger", "llm_free")
SCHEMA = {"sl_extract.txt": ("events", list), "b3_free_update.txt": ("ops", list),
          "sl_adjudicate.txt": ("should_apply", bool)}


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_model(fetch: bool) -> dict:
    files = MANIFEST["files"]
    if fetch:
        from huggingface_hub import snapshot_download
        snapshot_download(repo_id=PHI, revision=REVISION, allow_patterns=list(files),
                          local_dir=WEIGHTS, token=False, max_workers=2)
    present = {p.name for p in WEIGHTS.iterdir() if p.is_file() and not p.name.startswith(".")}
    if present != set(files):
        raise ValueError("Unexpected files in the pinned model directory")
    for name, digest in files.items():
        if sha(WEIGHTS / name) != digest:
            raise ValueError(f"Unexpected Phi file: {name}")
    return files


class WriteOnly:
    """Count token and format failures on unchanged MLX outputs and reject any read request."""
    def __init__(self, engine):
        self.engine = engine
        self.prompts = {(ROOT / "prompts" / file).read_text(): file for file in SCHEMA}
        self.calls = {file: Counter() for file in SCHEMA}

    def chat_batch(self, requests: list, **kwargs) -> list:
        if requests:
            raise ValueError("A write-only trial cannot answer questions")
        return []

    def chat_json_batch(self, requests: list, max_tokens: int) -> list:
        result = self.engine.chat_json_batch(requests, max_tokens=max_tokens)
        for messages, (obj, records) in zip(requests, result, strict=True):
            name = self.prompts[messages[0]["content"]]
            key, kind = SCHEMA[name]
            counts = self.calls[name]
            counts.update(items=1, retries=len(records)-1, empty=int(not obj),
                          format_error=int(not isinstance(obj.get(key), kind)),
                          at_cap=sum(r["usage"]["completion_tokens"] >= max_tokens for r in records))
        return result


def predict(data: list, engine: WriteOnly) -> dict:
    # These same runners also score ledgers after inference. Hide even the list of evaluation questions.
    histories = [dict(d, probes=[]) for d in data]
    grid, records = _extract_all_turns(histories, engine)
    print("Extraction", dict(engine.calls["sl_extract.txt"]), flush=True)
    runs = {}
    for method in METHODS:
        if method == "llm_free":
            runs[method] = run_llm_free(histories, engine)
        else:
            mode = "never" if method == "stateledger_never" else "selective"
            runs[method] = run_stateledger_variant(histories, mode, engine, grid, records)
        for d, row in zip(data, runs[method], strict=True):
            if row["dialogue"] != d["id"] or row["answers"] or row["usage"]["read"]["calls"]:
                raise ValueError("Inconsistent write-only output")
        print(method, _aggregate_usage(runs[method])["write"], flush=True)
    return runs


def compare(source: Path, rows: list) -> None:
    original = [json.loads(line) for line in source.read_text().splitlines()]
    for a, b in zip(original, rows, strict=True):
        if any(a[k] != b[k] for k in ("dialogue", "method", "records", "ledger_audit")):
            raise ValueError(f"Changed store: {a['dialogue']}")
        for side in ("adjudicator", "write"):
            for k, v in a["usage"][side].items():
                if k not in ("cached_calls", "latency") and v != b["usage"][side][k]:
                    raise ValueError(f"Changed logical cost: {a['dialogue']}/{side}/{k}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("phase", choices=("reference", "pilot", "main"))
    ap.add_argument("--fetch", action="store_true", help="Download the pinned model data only")
    ap.add_argument("--batch-size", type=int, default=12)
    args = ap.parse_args()
    if args.batch_size < 1 or (args.fetch and args.phase == "reference"):
        ap.error("Use a positive batch size and fetch only for Phi")
    source = ROOT / ("data/ledgerdial/dev.jsonl" if args.phase == "pilot" else "data/ledgerdial/replication.jsonl")
    sample = [json.loads(line) for line in source.read_text().splitlines()]
    if args.phase == "pilot":
        sample = sample[:3]
    prompts = {name: sha(ROOT / "prompts" / name) for name in SCHEMA}
    config = dict(phase=args.phase, dataset=source.name, data_sha256=sha(source), prompts=prompts,
                  dialogues=[d["id"] for d in sample], turns=sum(len(d["turns"]) for d in sample),
                  methods=list(METHODS), temperature=0)
    out = ROOT / "results" / ("ledgerdial_phi" + ("" if args.phase == "main" else "_" + args.phase))
    out.mkdir(exist_ok=True, parents=True)
    if args.phase == "reference":
        config.update(model=QWEN)
        backend = CacheReplay(QWEN)
    else:
        import mlx.core as mx
        mx.set_cache_limit(512 * 1024**2)
        config.update(model=PHI, revision=REVISION, files=verify_model(args.fetch), batch_size=args.batch_size)
        backend = MLXBatchEngine(str(WEIGHTS), batch_size=args.batch_size)
        backend.model_id = f"{PHI}@{REVISION}"
    meta = out / "config.json"
    if meta.exists() and json.loads(meta.read_text()) != config:
        raise ValueError("Trial settings changed. Keep the existing trial separately.")
    meta.write_text(json.dumps(config, indent=2) + "\n")
    engine = WriteOnly(backend)
    runs = predict(sample, engine)
    if args.phase == "reference":
        for m in METHODS:
            compare(ROOT / f"results/ledgerdial_replication/traces_{m}.jsonl", runs[m])
        print("All reference ledgers, audits and logical write costs match.")
    compact = [dict(id=d["id"], stores={m: runs[m][i]["records"] for m in METHODS},
                    usage={m: runs[m][i]["usage"] for m in METHODS}) for i, d in enumerate(sample)]
    archive_trace(compact, out / "writers.jsonl.xz")
    stats = dict(usage={m: _aggregate_usage(rows) for m, rows in runs.items()}, schema=engine.calls)
    (out / "summary.json").write_text(json.dumps(stats, indent=2) + "\n")
    print("Completed", out.name, {k: dict(v) for k, v in engine.calls.items()})


if __name__ == "__main__":
    main()
