"""Cross the two writers with two views while holding dialogues and reader fixed."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from stateledger import open_ledger
from stateledger.ledgerdial.explorer import load_trace

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/ledgerdial/replication.jsonl"
TRACE = ROOT / "docs/report/evidence/primary-trace.jsonl.xz"
RUN = ROOT / "results/ledgerdial_replication_views"
MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
METHODS = ("fixed_active", "fixed_all", "open_active", "open_all")
WORK = ("calls", "prompt_tokens", "completion_tokens")


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def settings() -> dict:
    files = [SOURCE, TRACE, ROOT / "prompts/open_ledger_extract.txt", ROOT / "prompts/baseline_answer.txt"]
    return dict(methods=list(METHODS), model=MODEL, temperature=0, batch_size=12, write_limit=512,
                read_limit=160, files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})


def visible(d: dict) -> dict:
    # Treat a user turn as a dated session. Exclude questions, events and reference annotations.
    return dict(uid=d["id"], sessions=[[dict(role="user", content=t["user"])] for t in d["turns"]],
                dates=[t["time"] for t in d["turns"]])


def fixed(records: dict) -> dict:
    # Remove the fixed store's extra fields, including its valid-time inference.
    return {k.replace(".", "_"): [dict(value=v["value"], status=v["status"], session=v["source_turn"]+1,
                                      date=v["recorded_date"]) for v in versions]
            for k, versions in records.items()}


def inputs(d: dict, store: dict, all_versions: bool) -> list:
    from scripts.run_transfer import history_context, messages
    active, older = history_context(store, open_ledger.active_facts(store))
    mode = "all_versions" if all_versions else "all_active"
    return [messages("lme", mode, [], active, "qa", p["question"], None, older) for p in d["probes"]]


def cost(records: list) -> dict:
    return {k: sum(r[k] for r in records) for k in WORK}


def run(out: Path, engine, config: dict) -> None:
    from stateledger import llm
    from scripts.run_transfer import extract, dump
    data = list(map(json.loads, SOURCE.read_text().splitlines()))
    primary = [d for d in load_trace(TRACE) if d["split"] == "replication"]
    if [d["id"] for d in data] != [d["id"] for d in primary] or len(data) != 60:
        raise ValueError("Missing or misaligned replication dialogues")
    states = extract([visible(d) for d in data], engine, out, config["write_limit"])
    for state in states:
        state["write"] = cost([state["write"]])
    dump(out / "ledgers.json", states)
    usage = {}
    for method in METHODS:
        requests, tags, writes = [], [], []
        for d, t, s in zip(data, primary, states, strict=True):
            typed = method.startswith("fixed")
            store = fixed(t["records"]) if typed else s["ledger"]
            writes.append(t["usage"]["stateledger"]["write"] if typed else s["write"])
            requests.extend(inputs(d, store, method.endswith("_all")))
            tags.extend(dict(dialogue=d["id"], style=d["style"], method=method, probe=p["id"],
                             type=p["type"], slot=p["slot"]) for p in d["probes"])
        replies = engine.chat_batch(requests, max_tokens=config["read_limit"], json_mode=False)
        rows = []
        for tag, prompt, r in zip(tags, requests, replies, strict=True):
            if not r["text"].strip():
                raise ValueError(f"Empty response to {tag['probe']}")
            rows.append(dict(**tag, answer=r["text"].strip(), request_sha256=fingerprint(prompt),
                             input_tokens=r["usage"]["prompt_tokens"], output_tokens=r["usage"]["completion_tokens"]))
        llm._atomic_write(out / f"answers_{method}.jsonl", "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows))
        usage[method] = dict(write=cost(writes), read=cost([llm.sum_usage(replies)]))
        print(method, len(rows), "answers,", usage[method], flush=True)
    dump(out / "usage_summary.json", usage)


def main():
    from scripts.run_transfer import dump
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="Check all stored requests against local MLX cache")
    args = parser.parse_args()
    config = settings()
    RUN.mkdir(parents=True, exist_ok=True)
    path = RUN / "config.json"
    if path.exists() and config != json.loads(path.read_text()):
        raise ValueError("Changed inputs or configuration")
    if args.replay:
        from stateledger.replay import CacheReplay
        with tempfile.TemporaryDirectory() as folder:
            run(Path(folder), CacheReplay(MODEL), config)
            for p in Path(folder).iterdir():
                if p.read_bytes() != (RUN / p.name).read_bytes():
                    raise ValueError(f"Cache replay mismatch for {p.name}")
        print("All extracts, answers and logical costs replayed exactly.")
        return
    import mlx.core as mx
    from stateledger.mlx_batch import MLXBatchEngine
    mx.set_cache_limit(512 * 1024**2)
    dump(path, config)
    run(RUN, MLXBatchEngine(MODEL, batch_size=config["batch_size"]), config)


if __name__ == "__main__":
    main()
