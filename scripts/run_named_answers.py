"""Independent public API pass for the previously write-only two-attribute restriction."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from scripts.audit_recovery import ROOT, USE, fingerprint, lines
from stateledger.history import evidence_at

METHOD = "stateledger_recover_names"
TAGS = ("test", "replication")
MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
PROMPT = ROOT / "prompts/sl_answer.txt"


def folder(tag: str) -> Path:
    return ROOT / f"results/ledgerdial_{tag}_named_answers"


def settings(tag: str) -> dict:
    src = ROOT / f"data/ledgerdial/{tag}.jsonl"
    hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in
              (src, PROMPT, ROOT / "prompts/sl_extract.txt", ROOT / "prompts/sl_recover.txt")}
    return dict(sample=tag, model=MODEL, methods=[METHOD], temperature=0, read_limit=160,
                hashes=hashes, interface="ingest+answer_all", cache_only=True)


def request_hash(messages: list) -> str:
    return fingerprint(dict(model=MODEL, messages=messages, temperature=0, max_tokens=160))


def expected_hash(records: dict, p: dict, last: int) -> str:
    question = p["question"]
    message = dict(question=question, ledger_evidence=evidence_at(records, question, last))
    return request_hash([dict(role="system", content=PROMPT.read_text(encoding="utf-8")),
                         dict(role="user", content=json.dumps(message, ensure_ascii=False, indent=1))])


def predict(tag: str) -> dict:
    from stateledger import llm
    from stateledger.memory import build_memory

    answers, stores, writes, reads = [], [], Counter(), Counter()
    cached_chat = llm.chat
    for d in lines(ROOT / f"data/ledgerdial/{tag}.jsonl"):
        mem = build_memory(METHOD, {"model": MODEL})
        for t in d["turns"]:
            mem.ingest(t["turn"], t["time"], t["user"], t["assistant"])
        states = mem.export_records()
        requests = []

        def capture(messages: list, **params) -> dict:
            if params != dict(model=MODEL, temperature=0.0, max_tokens=160):
                raise ValueError("Reader arguments changed")
            requests.append(request_hash(messages))
            return cached_chat(messages, **params)

        with patch.object(llm, "chat", capture):
            texts = mem.answer_all([p["question"] for p in d["probes"]])
        usage = mem.usage()
        for side, totals in (("write", writes), ("read", reads)):
            if usage[side]["calls"] != usage[side]["cached_calls"]:
                raise ValueError("Uncached request")
            totals.update({k: usage[side][k] for k in (*USE, "cached_calls")})
        stores.append(dict(dialogue=d["id"], versions=fingerprint(states),
                           write={k: usage["write"][k] for k in USE}))
        for p, answer, key, rec in zip(d["probes"], texts, requests, mem.read_records, strict=True):
            if key != expected_hash(states, p, d["turns"][-1]["turn"]) or not answer:
                raise ValueError(f"Unexpected input or empty response at {p['id']}")
            answers.append(dict(dialogue=d["id"], style=d["style"], method=METHOD, probe=p["id"],
                                type=p["type"], slot=p["slot"], answer=answer,
                                request_sha256=key, **rec["usage"]))
    return {"config.json": settings(tag), "usage_summary.json": {METHOD: dict(write=writes, read=reads)},
            f"answers_{METHOD}.jsonl": answers, "stores.jsonl": stores}


def main():
    from stateledger import llm
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=TAGS)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    with patch.object(llm, "_client", side_effect=SystemExit("Uncached request. No fallback.")):
        files = predict(args.sample)
    target = folder(args.sample)
    target.mkdir(exist_ok=True, parents=True)
    for name, content in files.items():
        if name.endswith(".jsonl"):
            text = "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in content)
        else:
            text = json.dumps(content, indent=2)+"\n"
        path = target/name
        if args.replay or path.exists():
            if text != path.read_text(encoding="utf-8"):
                raise ValueError(f"Non-reproducible {path}")
        else:
            llm._atomic_write(path, text)
    print(args.sample, files["usage_summary.json"])


if __name__ == "__main__":
    main()
