"""Change only the writing instructions of the original four-action controller on R."""
import argparse
import json
from collections import Counter

from scripts.run_ledgerdial_batch import _aggregate_usage, run_llm_free
from scripts.run_writer_trial import PHI, QWEN, REVISION, ROOT, WEIGHTS, compare, sha, verify_model
from stateledger import llm
from stateledger.mlx_batch import MLXBatchEngine
from stateledger.replay import CacheReplay

BASE = (ROOT / "prompts/b3_free_update.txt").read_text()
EXTRA = (ROOT / "prompts/b3_policy.txt").read_text()
NAME = "policy"


class PolicyInput:
    def __init__(self, engine, answer: bool, extra: str):
        self.engine, self.answer, self.extra = engine, answer, extra
        self.calls = Counter()

    def chat_json_batch(self, requests: list, max_tokens: int) -> list:
        changed = []
        for prompt, payload in requests:
            if (prompt != {"role": "system", "content": BASE} or max_tokens != 384 or
                    set(json.loads(payload["content"])) != {"turn", "date", "user_message", "current_memory"}):
                raise ValueError("Unexpected B3 input or output limit")
            changed.append([dict(prompt, content=BASE+self.extra), payload])
        result = self.engine.chat_json_batch(changed, max_tokens=max_tokens)
        for obj, records in result:
            self.calls.update(items=1, retries=len(records)-1, format_error=int(not isinstance(obj.get("ops"), list)),
                              at_cap=sum(r["usage"]["completion_tokens"] >= max_tokens for r in records))
        return result

    def chat_batch(self, requests: list, **kwargs) -> list:
        if not self.answer:
            if requests:
                raise ValueError("Answer requests are disabled for the Phi comparison")
            return []
        return self.engine.chat_batch(requests, **kwargs)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", choices=["reference", "qwen", "phi"])
    args = ap.parse_args()
    source = ROOT / "data/ledgerdial/replication.jsonl"
    original = ROOT / "results/ledgerdial_replication"
    meta = json.loads((original / "config.json").read_text())
    if sha(source) != meta["data_sha256"] or meta["backbone"]["model"] != QWEN:
        raise ValueError("Changed reference run")
    histories = list(map(json.loads, source.read_text().splitlines()))
    if args.model == "reference":
        rows = run_llm_free(histories, PolicyInput(CacheReplay(QWEN), True, ""))
        compare(original / "traces_llm_free.jsonl", rows)
        answers = [a for d in rows for a in d["answers"]]
        if answers != list(map(json.loads, (original / "answers_llm_free.jsonl").read_text().splitlines())):
            raise ValueError("Unchanged B3 produced different answers")
        print("Unchanged B3 replayed exactly:", len(rows), "stores,", len(answers), "answers.")
        return

    import mlx.core as mx
    mx.set_cache_limit(512 * 1024**2)
    phi = args.model == "phi"
    config = dict(data=meta["data"], data_sha256=sha(source), methods=[NAME], temperature=0,
                  extra_sha256=sha(ROOT / "prompts/b3_policy.txt"), base_sha256=sha(ROOT / "prompts/b3_free_update.txt"),
                  reader_sha256=sha(ROOT / "prompts/baseline_answer.txt") if not phi else None, batch_size=12,
                  model=PHI+"@"+REVISION if phi else QWEN, answer=not phi, write_limit=384, read_limit=0 if phi else 160)
    out = ROOT / ("results/ledgerdial_policy_phi" if phi else "results/ledgerdial_replication_policy")
    out.mkdir(parents=True, exist_ok=True)
    path = out / "config.json"
    if path.exists() and json.loads(path.read_text()) != config:
        raise ValueError("Prompt trial configuration changed")
    llm._atomic_write(path, json.dumps(config, indent=2)+"\n")
    if phi:
        verify_model(False)
        histories = [dict(d, probes=[]) for d in histories]
    backend = MLXBatchEngine(str(WEIGHTS) if phi else QWEN, batch_size=12)
    backend.model_id = config["model"]
    wrapper = PolicyInput(backend, not phi, "\n"+EXTRA)
    rows = run_llm_free(histories, wrapper)
    traces = [dict({k: v for k, v in row.items() if k != "answers"}, method=NAME) for row in rows]
    answers = [dict(a, method=NAME) for row in rows for a in row["answers"]]
    if len(answers) != sum(len(d["probes"]) for d in histories) or any(not a["answer"] for a in answers):
        raise ValueError("Empty or incomplete answers")
    for prefix, contents in (("traces", traces), ("answers", answers)):
        if contents:
            llm._atomic_write(out / f"{prefix}_{NAME}.jsonl", "".join(json.dumps(v, ensure_ascii=False)+"\n" for v in contents))
    stats = dict(policy=_aggregate_usage(rows), schema=wrapper.calls)
    llm._atomic_write(out / "usage_summary.json", json.dumps(stats, indent=2)+"\n")
    print(len(rows), "stores,", len(answers), "answers,", dict(wrapper.calls), flush=True)


if __name__ == "__main__":
    main()
