"""Identify the locally resolved snapshots and check pre-truncation lengths without model inference."""
import argparse
import hashlib
import json
from pathlib import Path

from scripts.run_ledgerdial_batch import _fmt_turn
from scripts.run_transfer import ANSWER_LIMIT, EMBED, MODEL, lme_controls, load_inputs, messages
from stateledger.open_ledger import user_turns

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    MODEL: ("added_tokens.json", "chat_template.jinja", "config.json", "generation_config.json", "merges.txt",
            "model.safetensors", "model.safetensors.index.json", "special_tokens_map.json", "tokenizer.json",
            "tokenizer_config.json", "vocab.json"),
    EMBED: ("config.json", "tokenizer.json", "pytorch_model.bin", "sentencepiece.bpe.model",
            "special_tokens_map.json", "tokenizer_config.json"),
}


def snapshot(name: str) -> dict:
    from huggingface_hub import hf_hub_download
    folder = Path(hf_hub_download(name, "config.json", local_files_only=True)).parent
    hashes = {}
    for key in FILES[name]:
        with (folder / key).open("rb") as stream:
            hashes[key] = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(snapshot=folder.name, sha256=hashes)


def budget(lengths: list, cap: int) -> dict:
    if not lengths or min(lengths) < 1 or cap < 1:
        raise ValueError("Expected positive token counts and a nonempty sample")
    return dict(items=len(lengths), minimum=min(lengths), maximum=max(lengths), limit=cap,
                capped=sum(n > cap for n in lengths), discarded=sum(max(0, n-cap) for n in lengths),
                retained=sum(min(n, cap) for n in lengths))


def embedding(tok, strings: list) -> dict:
    return budget([len(tok.encode(s)) for s in strings], 512)


def lengths() -> dict:
    from huggingface_hub import hf_hub_download
    from transformers import AutoTokenizer
    bge = AutoTokenizer.from_pretrained(EMBED, local_files_only=True)
    qwen = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    cfg = json.loads(Path(hf_hub_download(MODEL, "config.json", local_files_only=True)).read_text())
    limit = cfg["max_position_embeddings"]
    result = {}
    for split in ("test", "replication"):
        data = list(map(json.loads, (ROOT / f"data/ledgerdial/{split}.jsonl").read_text().splitlines()))
        turns = [_fmt_turn(t) for d in data for t in d["turns"]]
        queries = [q["question"] for d in data for q in d["probes"]]
        result[split] = dict(index=embedding(bge, turns), query=embedding(bge, queries))
    for dataset in ("lme", "stale"):
        data, _, digest = load_inputs(dataset, False)
        turns, queries = [], []
        controls = {"all_user": []}
        for item in data:
            user = user_turns(item["sessions"], item["dates"])
            turns.extend(r["text"] for r in user)
            queries.extend(item["queries"].values())
            if dataset == "stale":
                for dim, q in item["queries"].items():
                    controls["all_user"].append(messages(dataset, "all_user", user, [], dim, q, None))
        if dataset == "lme":
            source = ROOT / "data/raw/longmemeval/longmemeval_oracle.json"
            controls = lme_controls(json.loads(source.read_text()), data)
        out = dict(input_sha256=digest, index=embedding(bge, turns), query=embedding(bge, queries))
        for method, prompts in controls.items():
            lengths = [len(qwen.encode(qwen.apply_chat_template(p, tokenize=False, add_generation_prompt=True)))
                       for p in prompts]
            out[method] = budget(lengths, limit - ANSWER_LIMIT[dataset])
        result[dataset] = out
    return result


def check_costs(data: dict) -> None:
    for split, stats in data.items():
        if split in ("test", "replication"):
            base = ROOT / f"results/ledgerdial_{split}"
            rag = json.loads((base / "usage_summary.json").read_text())["rag"]
            if stats["index"]["retained"] != rag["write"]["prompt_tokens"]:
                raise ValueError(f"Indexing token discrepancy on {split}")
            continue
        folder = ROOT / f"results/transfer_{split}"
        usage = json.loads((folder / "rag/answers.json").read_text())["summary"]["usage"]
        for task, side in (("index", "indexing"), ("query", "query")):
            if stats[task]["retained"] != usage[side]["prompt_tokens"]:
                raise ValueError(f"Embedding discrepancy on {split}/{side}")
        for label in ("all_user", "untruncated"):
            if label in stats:
                meta = json.loads((folder / label / "answers.json").read_text())["summary"]
                actual = (meta["max_input_tokens"], meta["usage"]["generation"]["prompt_tokens"])
                if actual != (stats[label]["maximum"], stats[label]["retained"]) or stats[label]["capped"]:
                    raise ValueError(f"Context length discrepancy on {split}/{label}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-only", action="store_true", help="Verify weights and tokenizers without raw corpora")
    parser.add_argument("--check-runs", action="store_true", help="Also reconcile lengths with actual run metadata")
    args = parser.parse_args()
    if args.models_only and args.check_runs:
        parser.error("Run verification requires source data")
    info = dict(models={m: snapshot(m) for m in FILES})
    if not args.models_only:
        info["lengths"] = lengths()
        print(json.dumps(info["lengths"], indent=2))
        if args.check_runs:
            check_costs(info["lengths"])
    expected = ROOT / "docs/report/evidence/input-budget.json"
    if expected.exists():
        previous = json.loads(expected.read_text())
        if any(v != previous[k] for k, v in info.items()):
            raise ValueError("Resolved inputs differ from the published fingerprints")
    if not args.models_only:
        dest = ROOT / "results/final_analysis/input-budget.json"
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(json.dumps(info, indent=2) + "\n")
    print("Local snapshots", {m: v["snapshot"] for m, v in info["models"].items()})


if __name__ == "__main__":
    main()
