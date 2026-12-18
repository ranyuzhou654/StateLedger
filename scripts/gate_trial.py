"""Compare all local review choices at fixed, observed Selective prefixes."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from stateledger import llm
from stateledger.history import records_at
from stateledger.ledger import FactLedger, _ops_match
from stateledger.ledgerdial.diagnostics import UPDATE_TYPES, observed_ops
from stateledger.mlx_batch import MLXBatchEngine
from stateledger.replay import CacheReplay

ROOT = Path(__file__).resolve().parents[1]


def prompt(turn: dict, candidate: dict, before: dict) -> list:
    system = (ROOT / "prompts/sl_adjudicate.txt").read_text()
    keys = ("value", "status", "valid_from", "valid_to", "source_turn", "recorded_date")
    versions = [{k: v[k] for k in keys} for v in before.get(candidate["slot"], [])]
    query = dict(turn=turn["turn"], date=turn["time"], user_message=turn["user"],
                 candidate_event=candidate, existing_user_versions=versions)
    return [dict(role="system", content=system), dict(role="user", content=json.dumps(query, ensure_ascii=False))]


def at_prefix(before: dict) -> FactLedger:
    ledger = FactLedger()
    ledger.records = {f"user|{s}": [dict(v, confirmed_turns=list(v["confirmed_turns"])) for v in versions]
                      for s, versions in before.items()}
    return ledger


def local_choices(before: dict, turn: dict, evs: list, reviews: list, expected: list, actual: list) -> dict:
    """Feedback from an intervention is deliberately confined to a single turn."""
    if len(evs) != len(reviews) or len(evs) > 8:
        raise ValueError("Need aligned, small candidate sets")
    gate = at_prefix(before)
    triggers = [gate.needs_adjudication(ev)[0] for ev in evs]
    chosen = sum(int(t) << k for k, t in enumerate(triggers))
    flags = []
    for mask in range(1 << len(evs)):
        ledger = at_prefix(before)
        immediate = [e for j, e in enumerate(evs) if not mask & (1 << j)]
        reviewed = []
        for j, (raw, choice) in enumerate(zip(evs, reviews)):
            if mask & (1 << j) and choice.get("should_apply", True):
                reviewed.append(choice["event"] if isinstance(choice.get("event"), dict) else raw)
        for event in immediate + reviewed:
            ledger.apply_event(event, turn["turn"], turn["time"], turn["user"])
        ops = observed_ops(ledger.user_records_by_slot())[turn["turn"]]
        if mask == chosen and sorted(ops) != sorted(actual):
            raise ValueError(f"Could not reproduce Selective at turn {turn['turn']}")
        flags.append(int(_ops_match(expected, ops)))
    return dict(k=len(evs), chosen=chosen, reviewed=chosen.bit_count(), outcomes=flags)


def random_budget(turns: list) -> Counter:
    """Exact count of correct turns for each equally probable allocation in one dialogue."""
    budget = sum(t["reviewed"] for t in turns)
    count = sum(t["k"] for t in turns)
    mass = Counter({(0, 0): 1})
    for row in turns:
        if len(row["outcomes"]) != 1 << row["k"]:
            raise ValueError("Missing a potential outcome")
        next_mass = Counter()
        for (used, correct), ways in mass.items():
            for mask, ok in enumerate(row["outcomes"]):
                n = used + mask.bit_count()
                if n <= budget:
                    next_mass[n, correct + ok] += ways
        mass = next_mass
    result = Counter({correct: ways for (n, correct), ways in mass.items() if n == budget})
    if sum(result.values()) != comb(count, budget):
        raise ValueError("Allocation count mismatch")
    return result


def summarize(rows: list) -> dict:
    totals = Counter()
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["dialogue"]].append(row)
        flag = bool(row["reviewed"])
        outcomes = row["outcomes"]
        no, gated, all_decisions = outcomes[0], outcomes[row["chosen"]], outcomes[-1]
        totals.update(turns=1, candidates=row["k"], reviewed=row["reviewed"], triggered_turns=int(flag),
                      no_review=no, selective=gated, all_review=all_decisions,
                      any_fix=int(not no and any(outcomes)), fixed=int(gated > no), broken=int(gated < no),
                      fixable_skipped=int(not flag and not no and any(outcomes)),
                      triggered_on_wrong=int(flag and not no), required=int(row["required"]),
                      required_triggered=int(flag and row["required"]),
                      no_candidate_errors=int(not row["k"] and not no))
    mass = Counter({0: 1})
    for cluster in grouped.values():
        other = random_budget(cluster)
        combined = Counter()
        for n, ways in mass.items():
            for score, extra in other.items():
                combined[n+score] += ways * extra
        mass = combined
    n = sum(mass.values())
    def quantile(per_mille):
        cumulative = 0
        for k, count in sorted(mass.items()):
            cumulative += count
            if 1000 * cumulative >= per_mille * n:
                return k
    return dict(totals=totals, random=dict(allocations=str(n), expected=sum(k * w for k, w in mass.items()) / n,
                                        interval=[quantile(25), quantile(975)],
                                        at_least_gated=sum(w for k, w in mass.items() if k >= totals["selective"]) / n))


def main():
    from run_ledgerdial_batch import _extract_all_turns

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("dev", "test", "replication"))
    parser.add_argument("--infer", action="store_true", help="Obtain missing decisions from the local model")
    args = parser.parse_args()
    folder = ROOT / f"results/ledgerdial_{args.split}"
    cfg = json.loads((folder / "config.json").read_text())
    path = ROOT / cfg["data"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != cfg["data_sha256"]:
        raise ValueError("Data mismatch")
    ds = list(map(json.loads, path.read_text().splitlines()))
    traces = list(map(json.loads, (folder / "traces_stateledger.jsonl").read_text().splitlines()))
    model = cfg["backbone"]["model"]
    engine = CacheReplay(model)
    grid, _ = _extract_all_turns(ds, engine)
    cases, prompts = [], []
    for d, groups, tr in zip(ds, grid, traces, strict=True):
        if d["id"] != tr["dialogue"]:
            raise ValueError("Dialogue order mismatch")
        observed = observed_ops(tr["records"])
        for turn, evs, gold in zip(d["turns"], groups, d["events"], strict=True):
            t = turn["turn"]
            before = records_at(tr["records"], t - 1)
            target = [(o["op"], o["slot"], o["value"]) for o in d["transitions"][str(t)]
                      if o["entity"] == "user"]
            cases.append((d["id"], turn, evs, before, target, observed[t], gold["type"] in UPDATE_TYPES))
            prompts.extend(prompt(turn, ev, before) for ev in evs)
    params = dict(max_tokens=512, response_format={"type": "json_object"})
    missing = sum(not (llm.CACHE_DIR / f"{llm.cache_key(model, p, 0.0, params)}.json").is_file() for p in prompts)
    print(f"{len(prompts)} requests at Selective prefixes, {missing} first attempts missing")
    if missing and not args.infer:
        raise SystemExit("Rerun with --infer for missing local predictions")
    if args.infer:
        engine = MLXBatchEngine(model, batch_size=10)
    responses = engine.chat_json_batch(prompts, max_tokens=512)
    rows, i = [], 0
    for uid, turn, evs, before, target, actual, required in cases:
        reviews = [data for data, _ in responses[i:i+len(evs)]]
        choices = local_choices(before, turn, evs, reviews, target, actual)
        rows.append(dict(dialogue=uid, turn=turn["turn"], required=int(required), **choices))
        i += len(evs)
    stats = summarize(rows)
    if stats["totals"]["reviewed"] != sum(t["usage"]["adjudicator"]["triggers"] for t in traces):
        raise ValueError("Inconsistent review count")
    stats["config"] = dict(model=model, batch_size=10, data_sha256=cfg["data_sha256"],
                           response_tokens=512, prefix="stateledger", random_budget="per-dialogue candidates")
    stats["usage"] = llm.sum_usage([rec for _, records in responses for rec in records])
    print(stats)
    dest = ROOT / "results/final_analysis"
    dest.mkdir(exist_ok=True, parents=True)
    (dest / f"{args.split}_gate.json").write_text(json.dumps(stats, indent=2) + "\n")
    with (dest / f"{args.split}_gate.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow(dict(r, outcomes="".join(map(str, r["outcomes"]))))


if __name__ == "__main__":
    main()
