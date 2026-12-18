"""Run the same extract, retrieve, or combined evidence paths on two external datasets."""
import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

from stateledger import llm, open_ledger as ol
from stateledger.mlx_batch import MLXBatchEngine

ROOT = Path(__file__).resolve().parents[1]
MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
EMBED = "BAAI/bge-m3"
BASELINE = (ROOT / "prompts/baseline_answer.txt").read_text()
METHODS = ("rag", "stateledger_open", "hybrid")
HISTORY_CONTROLS = ("all_active", "all_versions")
DIMS = ("dim1", "dim2", "dim3")
ANSWER_LIMIT = {"lme": 160, "stale": 2048}
EXTRACTION_LIMIT = {"lme": 512, "stale": 1024}


def visible_data(item: dict, dataset: str) -> dict:
    if dataset == "stale":
        sessions, dates = item["haystack_session"], item["timestamps"]
        queries = {d: item["probing_queries"][f"{d}_query"] for d in DIMS}
        uid, today = item["uid"], None
    else:
        sessions, dates = item["haystack_sessions"], item["haystack_dates"]
        queries = {"qa": item["question"]}
        uid, today = item["question_id"], item["question_date"]
    # Do not carry answer annotations, explanations, or gold session locations into prediction.
    history = [[{"role": m["role"], "content": m["content"] if m["role"] == "user" else ""}
                for m in session] for session in sessions]
    return dict(uid=uid, sessions=history, dates=dates, queries=queries, today=today)


def load_inputs(dataset: str, pilot: bool) -> tuple:
    if dataset == "stale":
        from stateledger import stale
        path = stale.RAW_PATH
        uids = json.loads((ROOT / "data/stale_subset50_seed0.json").read_text())
        rows = stale.load(uids=uids)
        if pilot:
            rows = [next(x for x in rows if x["type"] == k) for k in ("T1", "T2")]
        types = {x["uid"]: x["type"] for x in rows}
    else:
        path = ROOT / "data/raw/longmemeval/longmemeval_oracle.json"
        rows = [x for x in json.loads(path.read_text()) if x["question_type"] == "knowledge-update"]
        if pilot:
            rows = [next(x for x in rows if x["question_id"].endswith("_abs") == flag) for flag in (False, True)]
        types = {}
    public = [visible_data(x, dataset) for x in rows]
    if not public or len({r["uid"] for r in public}) != len(public):
        raise ValueError("Empty or duplicate item IDs")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return public, types, digest


def messages(dataset: str, method: str, raw: list, facts: list, dim: str, question: str, today: str,
             older: list | None = None) -> list:
    turns = "\n\n".join(r["text"] for r in raw)
    active = "\n".join(f"- {f['text']}" for f in facts) or "(No active facts extracted)"
    header = f" (question date: {today})" if today else ""
    blocks = []
    if method not in ("rag", "all_user"):
        blocks.append(f"Active user facts from StateLedger{header}:\n{active}")
    if method == "all_versions" and older:
        blocks.append("Inactive records from StateLedger:\n" + "\n".join("- " + r["text"] for r in older))
    if method in ("rag", "hybrid", "all_user"):
        blocks.append(f"Retrieved user turns{header}:\n{turns}")
    context = "\n\n".join(blocks)
    if dataset == "stale":
        from stateledger.full_context import build_messages
        return build_messages(context, dim, question)
    return [{"role": "system", "content": BASELINE},
            {"role": "user", "content": f"{context}\n\nQuestion: {question}"}]


def history_context(ledger: dict, selected: list) -> tuple:
    # Keep the original prompt prefix identical, including relevance ordering.
    active = selected + [r for r in ol.active_facts(ledger) if r not in selected]
    old = [dict(text=f"{key}: {v['value']} ({v['status']}, recorded {v['date']})")
           for key, versions in ledger.items() for v in versions if v["status"] != "active"]
    return active, old


def lme_controls(source: list, items: list) -> dict:
    by_id = {row["question_id"]: row for row in source}
    prompts = {"untruncated": [], "all_user": []}
    for item in items:
        row = by_id[item["uid"]]
        turns = ol.user_turns(item["sessions"], item["dates"])
        # Keep exactly the original tail baseline's framing and remove only the character cut.
        transcript = "\n\n".join(
            f"[Session {si+1} | {dt}]\n" + "\n".join(
                ("User" if t["role"] == "user" else "Assistant") + ": " + t["content"] for t in session)
            for si, (dt, session) in enumerate(zip(item["dates"], row["haystack_sessions"], strict=True)))
        today, question = item["today"], item["queries"]["qa"]
        text = f"Conversation history (question date: {today}):\n{transcript}\n\nQuestion: {question}"
        prompts["untruncated"].append([{"role": "system", "content": BASELINE}, {"role": "user", "content": text}])
        # Feed the entire user history in the same format as the top-five retrieval control.
        prompts["all_user"].append(messages("lme", "rag", turns, [], "qa", question, today))
    return prompts


def dump(path: Path, obj) -> None:
    llm._atomic_write(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def extract(items: list, engine: MLXBatchEngine, out: Path, limit: int) -> list:
    ledgers = []
    # Bound the pending prompt list and checkpoint the per-item diagnostics.
    for i, item in enumerate(items):
        dt = item["dates"]
        requests = [ol.extract_message(s, si, dt[si]) for si, s in enumerate(item["sessions"])]
        start = time.perf_counter()
        output = engine.chat_json_batch(requests, max_tokens=limit)
        if len(output) != len(requests):
            raise ValueError(f"Incomplete extraction for {item['uid']}")
        ledger, attempts, audit = {}, [], Counter()
        for si, (data, records) in enumerate(output):
            attempts.extend(records)
            audit["sessions"] += 1
            audit["retries"] += len(records) - 1
            audit["attempts_at_limit"] += sum(rec["usage"]["completion_tokens"] >= limit for rec in records)
            audit["final_at_limit"] += int(records[-1]["usage"]["completion_tokens"] >= limit)
            audit["invalid_schema"] += int(not isinstance(data.get("events"), list))
            audit["empty_sessions"] += int(not data.get("events"))
            audit["truncated_sessions"] += int(len("\n".join(
                "- " + m["content"] for m in item["sessions"][si] if m["role"] == "user")) > 6000)
            ol.apply_session(ledger, data, si, dt[si])
        audit["active"] = len(ol.active_facts(ledger))
        audit["written"] = sum(len(vs) for vs in ledger.values())
        audit["merged_topics"] = sum(v["topic"] != k for k, vs in ledger.items() for v in vs)
        ledgers.append(dict(uid=item["uid"], ledger=ledger, audit=audit, write=llm.sum_usage(attempts)))
        if i == 0 or (i + 1) % 5 == 0 or i + 1 == len(items):
            print(f"Extracted {i + 1}/{len(items)}. Last history took {time.perf_counter() - start:.1f}s.", flush=True)
            dump(out / "ledgers.json", ledgers)
    return ledgers


def contexts(items: list, ledgers: list, dataset: str, methods: tuple, out: Path) -> tuple:
    trace, coords = [], []
    prompts = {m: [] for m in methods}
    usage = {m: {k: [] for k in ("extraction", "indexing", "query")} for m in methods}
    for item, state in zip(items, ledgers, strict=True):
        if item["uid"] != state["uid"]:
            raise ValueError("Misaligned history")
        turns = ol.user_turns(item["sessions"], item["dates"])
        facts = ol.active_facts(state["ledger"])
        t_rec = llm.embed([t["text"] for t in turns], model=EMBED)
        q_rec = llm.embed(list(item["queries"].values()), model=EMBED)
        f_rec = llm.embed([f["text"] for f in facts], model=EMBED) if len(facts) > 10 else None
        for method in methods:
            u = usage[method]
            if method == "all_user":
                continue
            if method != "rag":
                u["extraction"].append(state["write"])
                if f_rec:
                    u["indexing"].append(llm.sum_usage([f_rec]))
            if method in ("rag", "hybrid"):
                u["indexing"].append(llm.sum_usage([t_rec]))
            if f_rec or method in ("rag", "hybrid"):
                u["query"].append(llm.sum_usage([q_rec]))
        for (dim, question), qv in zip(item["queries"].items(), q_rec["vectors"], strict=True):
            raw = ol.retrieve(turns, t_rec["vectors"], qv, 5, True)
            active = ol.retrieve(facts, f_rec["vectors"], qv, 10, False) if f_rec else facts
            coords.append((item["uid"], dim))
            trace.append(dict(uid=item["uid"], dim=dim,
                              raw=[[t["session"], t["turn"]] for t in raw],
                              facts=[f["session"] for f in active],
                              fact_indices=[facts.index(f) for f in active]))
            for m in methods:
                if m == "all_user":
                    prompt = messages(dataset, m, turns, [], dim, question, item["today"])
                elif m in HISTORY_CONTROLS:
                    full, older = history_context(state["ledger"], active)
                    prompt = messages(dataset, m, [], full, dim, question, item["today"], older)
                else:
                    prompt = messages(dataset, m, raw, active, dim, question, item["today"])
                prompts[m].append(prompt)
    dump(out / "retrieval.json", trace)
    return coords, prompts, usage


def aggregate(rows: list) -> dict:
    return {key: round(sum(row[key] for row in rows), 3) for key in llm.sum_usage([])}


def generate(out: Path, config: dict, types: dict, engine: MLXBatchEngine,
             coords: list, prompts: dict, usage: dict) -> None:
    for method, requests in prompts.items():
        path = out / method
        path.mkdir(exist_ok=True)
        start = time.perf_counter()
        batch = engine.batch_size
        # Full transcripts can exceed ten thousand tokens before padding.
        if method == "untruncated":
            engine.batch_size = min(batch, 2)
        elif method == "all_user" and config["dataset"] == "stale":
            engine.batch_size = 1
        actual_batch = engine.batch_size
        output = engine.chat_batch(requests, max_tokens=config["answer_max_tokens"], json_mode=False)
        engine.batch_size = batch
        responses = {}
        for (uid, dim), rec in zip(coords, output, strict=True):
            if not rec["text"].strip():
                raise ValueError(f"Empty answer: {uid} {method} {dim}")
            responses.setdefault(uid, {})[dim] = rec["text"].strip()
        cost = {k: aggregate(v) for k, v in usage[method].items()}
        cost["generation"] = llm.sum_usage(output)
        cost["write"] = aggregate([cost["extraction"], cost["indexing"]])
        cost["read"] = aggregate([cost["query"], cost["generation"]])
        capped = [dict(uid=uid, dim=dim) for (uid, dim), rec in zip(coords, output, strict=True)
                  if rec["usage"]["completion_tokens"] >= config["answer_max_tokens"]]
        summary = dict(method=method, model=MODEL, usage=cost, max_length_outputs=len(capped), capped=capped,
                       answer_max_tokens=config["answer_max_tokens"], extract_max_tokens=config["extract_max_tokens"])
        summary.update(elapsed_s=round(time.perf_counter() - start, 3), batch_size=actual_batch,
                       max_input_tokens=max(rec["usage"]["prompt_tokens"] for rec in output))
        if config["dataset"] == "stale":
            rows = [dict(uid=uid, type=types[uid], target_model=MODEL,
                         target_model_responses={f"{dim}_response": data[dim] for dim in DIMS})
                    for uid, data in responses.items()]
        else:
            rows = [dict(id=uid, answer=data["qa"]) for uid, data in responses.items()]
            if method in ("rag", "stateledger_open"):
                original = ROOT / f"results/longmemeval_ku/judged_{method}.jsonl"
                if original.exists():
                    ref = {r["id"]: r["answer"] for r in map(json.loads, original.read_text().splitlines())}
                    if any(ref[row["id"]] != row["answer"] for row in rows):
                        raise ValueError(f"LongMemEval {method} differs from the original")
                    summary["verified_against_original"] = len(rows)
        dump(path / "answers.json", dict(summary=summary, data=rows))
        print(f"{method}: {len(requests)} answers in {time.perf_counter()-start:.1f}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", choices=("lme", "stale"))
    ap.add_argument("--phase", choices=("replay", "pilot", "main"), default="main")
    ap.add_argument("--batch-size", type=int, default=6)
    args = ap.parse_args()
    if args.batch_size < 1 or (args.phase == "replay" and args.dataset != "lme"):
        ap.error("Replay only covers the original LongMemEval run. Use a positive batch size.")
    start = time.perf_counter()
    items, types, raw_hash = load_inputs(args.dataset, args.phase == "pilot")
    suffix = "" if args.phase == "main" else "_" + args.phase
    out = ROOT / f"results/transfer_{args.dataset}{suffix}"
    out.mkdir(parents=True, exist_ok=True)
    methods = METHODS[:2] if args.phase == "replay" else METHODS
    controls = args.dataset == "lme" and args.phase != "replay"
    if controls:
        methods += HISTORY_CONTROLS
    if args.dataset == "stale":
        methods += ("all_user",)
    config = dict(dataset=args.dataset, phase=args.phase, model=MODEL, embed=EMBED, data_sha256=raw_hash,
                  n=len(items), batch_size=args.batch_size, untruncated_batch=min(args.batch_size, 2),
                  methods=list(methods) + (["untruncated", "all_user"] if controls else []),
                  answer_max_tokens=ANSWER_LIMIT[args.dataset], extract_max_tokens=EXTRACTION_LIMIT[args.dataset],
                  active_limit=10, raw_limit=5, uids=[r["uid"] for r in items], temperature=0)
    config_path = out / "config.json"
    if config_path.exists():
        previous = json.loads(config_path.read_text())
        for key in set(config) - {"batch_size", "untruncated_batch"}:
            if config[key] != previous.get(key):
                raise ValueError(f"Existing transfer settings differ for {key}. Retain the earlier run separately.")
    dump(config_path, config)
    if args.phase == "replay":
        from stateledger.replay import CacheReplay
        engine = CacheReplay(MODEL)
    else:
        import mlx.core as mx
        mx.set_cache_limit(512 * 1024**2)
        engine = MLXBatchEngine(MODEL, batch_size=args.batch_size)
    loaded = time.perf_counter()
    ledgers = extract(items, engine, out, config["extract_max_tokens"])
    extracted = time.perf_counter()
    coords, prompts, usage = contexts(items, ledgers, args.dataset, methods, out)
    if controls:
        extra = lme_controls(json.loads((ROOT / "data/raw/longmemeval/longmemeval_oracle.json").read_text()), items)
        prompts.update(extra)
        for m in extra:
            usage[m] = {k: [] for k in ("extraction", "indexing", "query")}
    prepared = time.perf_counter()
    generate(out, config, types, engine, coords, prompts, usage)
    finished = time.perf_counter()
    dump(out / "timing.json", dict(setup_s=loaded-start, extraction_s=extracted-loaded,
                                   context_s=prepared-extracted, generation_s=finished-prepared,
                                   total_s=finished-start))
    print(f"Finished in {finished-start:.1f}s", flush=True)


if __name__ == "__main__":
    main()
