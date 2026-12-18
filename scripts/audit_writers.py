"""Score only version histories. This audit imports no inference or grading clients."""
import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from scripts.audit_lifetimes import classify, windows
from scripts.audit_preservation import distractors
from scripts.verify_report import EVIDENCE, ROOT, paired
from stateledger.ledger import audit_ledger_dialogue, values_match
from stateledger.ledgerdial.diagnostics import active_at, dense_checkpoints
from stateledger.ledgerdial.explorer import load_trace

SL, B3, NEVER = "stateledger", "llm_free", "stateledger_never"
FIELDS = {"fir": ("false_invalidations", "fir_checks"), "strict": ("strict_miss", "expected_live"),
          "mur": ("missed_updates", "required_updates"), "extra": ("spurious_live", "expected_empty"),
          "start": ("start_miss", "versions"), "end": ("end_miss", "versions"), "lost": ("lost", "versions"),
          "lost_strict": ("lost_strict", "versions"), "both": ("matched_lost", "matched"),
          "shared": ("shared_lost", "shared_start")}


def reference(folder: Path) -> list:
    rows = []
    for d in load_trace(folder / "primary-trace.jsonl.xz"):
        if d["split"] != "replication":
            continue
        stores = {SL: d["records"], B3: d["others"][B3], NEVER: d["others"][NEVER]}
        rows.append(dict(id=d["id"], stores=stores, usage=d["usage"]))
    return rows


def loss_context(d: dict, stores: dict) -> dict:
    """Count each shared loss once, by the last transition out of a correct state."""
    snapshots = {m: {e["turn"]: active_at(store, e["turn"]) for e in d["events"]} for m, store in stores.items()}
    tags = {e["turn"]: e["type"] for e in d["events"]}
    totals = {m: Counter() for m in stores}
    for v in windows(d):
        def hit(method, turn):
            value = snapshots[method][turn].get(v["slot"], {}).get("value")
            return values_match(value, v["value"], v["slot"])

        if not all(hit(m, v["source"]) for m in stores):
            continue
        for m in stores:
            if not hit(m, v["end"]):
                loss = 1 + max(t for t in range(v["source"], v["end"]) if hit(m, t))
                totals[m]["loss_at_"+tags[loss]] += 1
    return totals


def measure(d: dict, record: dict) -> dict:
    stores = record["stores"]
    if record["id"] != d["id"] or set(stores) != {SL, B3, NEVER}:
        raise ValueError("Unaligned histories or writers")
    measured = {}
    for m, versions in stores.items():
        c = Counter(audit_ledger_dialogue(d, versions))
        c.update(dense_checkpoints(d, versions))
        if (c["fir_checks"], c["false_invalidations"]) != (c["expected_live"], c["loose_miss"]):
            raise ValueError("Disagreement between chronological and snapshot audits")
        costs = record["usage"][m]
        for k in ("calls", "prompt_tokens", "completion_tokens"):
            c[k] = costs["write"][k]
        c["reviews"] = costs["adjudicator"]["triggers"]
        measured[m] = c
    joint = {m: stores[m] for m in (SL, B3)}
    for v in classify(d, joint):
        # Limit this secondary comparison to versions both writers can initially lose.
        shared = not any(v[m+"_start_miss"] for m in joint)
        for m in joint:
            measured[m]["versions"] += 1
            if shared:
                measured[m].update(shared_start=1, shared_lost=v[m+"_lost"])
            for key in ("start_miss", "end_miss", "lost", "lost_strict"):
                measured[m][key] += v[m+"_"+key]
    for m, events in loss_context(d, joint).items():
        if events.total() != measured[m]["shared_lost"]:
            raise ValueError("Unaccounted version loss")
        measured[m].update(events)
    for case in distractors(d, joint):
        if case[SL+"_before"] and case[B3+"_before"]:
            for m in joint:
                measured[m].update(matched=1, matched_lost=1-case[m+"_after"])
    return measured


def compare(data: list, records: list) -> dict:
    if not data or len({d["id"] for d in data}) != len(data):
        raise ValueError("Expected unique dialogue ids")
    rows = [measure(d, r) for d, r in zip(data, records, strict=True)]
    totals = {m: sum((r[m] for r in rows), Counter()) for m in (SL, B3, NEVER)}
    rng = random.Random(0)
    draws = [rng.choices(range(len(rows)), k=len(rows)) for _ in range(10_000)]
    comparisons = {}
    for label, (field, count) in FIELDS.items():
        for m in (B3, NEVER):
            if m == NEVER and label not in ("fir", "mur", "strict", "extra"):
                continue
            n = [r[SL][count] for r in rows]
            if n != [r[m][count] for r in rows]:
                raise ValueError("Unequal paired denominators")
            comparisons[label+"_"+m] = paired([r[SL][field] for r in rows], [r[m][field] for r in rows],
                                                n, draws) if sum(n) else None
    # Preserve explicitly measured zeroes when serializing Counter objects.
    for m, values in totals.items():
        for k, (num, den) in FIELDS.items():
            if m != NEVER or k in ("fir", "mur", "strict", "extra"):
                values.setdefault(num, 0)
                values.setdefault(den, 0)
        values.setdefault("reviews", 0)
    return dict(totals=totals, paired=comparisons)


def validate(data: list, records: list, config: dict, stats: dict) -> None:
    if config["dialogues"] != [d["id"] for d in data] or config["turns"] != sum(len(d["turns"]) for d in data):
        raise ValueError("Changed source cohort")
    for m in (SL, B3, NEVER):
        usage = [r["usage"][m] for r in records]
        if any(u["read"]["calls"] for u in usage):
            raise ValueError("Answer requests found during writer-only comparison")
        for side in ("write", "read", "adjudicator"):
            for k, total in stats["usage"][m][side].items():
                if k != "latency" and sum(u[side][k] for u in usage) != total:
                    raise ValueError(f"Wrong {m} cost {side}/{k}")
    schema = stats["schema"]
    for k in ("calls", "prompt_tokens", "completion_tokens"):
        actual = stats["usage"][SL]["write"][k]
        if actual != stats["usage"][NEVER]["write"][k] + stats["usage"][SL]["adjudicator"][k]:
            raise ValueError(f"Missing shared extraction or review work: {k}")
    for name, m in (("sl_extract.txt", NEVER), ("b3_free_update.txt", B3), ("sl_adjudicate.txt", SL)):
        check = schema[name]
        side = "adjudicator" if m == SL else "write"
        u = stats["usage"][m][side]
        if (check["items"] != (u["triggers"] if m == SL else config["turns"])
                or check["items"] + check["retries"] != u["calls"]):
            raise ValueError(f"Inconsistent model outputs at {name}")


def audit(folder: Path, config: dict, stats: dict, archive: Path) -> dict:
    raw = ROOT / "data/ledgerdial/replication.jsonl"
    if (config["dataset"] != raw.name or config["temperature"] != 0
            or set(config["methods"]) != {B3, SL, NEVER}
            or set(config["prompts"]) != {"sl_extract.txt", "b3_free_update.txt", "sl_adjudicate.txt"}
            or hashlib.sha256(raw.read_bytes()).hexdigest() != config["data_sha256"]):
        raise ValueError("Changed replication input")
    for name, expected in config["prompts"].items():
        if hashlib.sha256((ROOT / "prompts" / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Changed writer prompt: {name}")
    source = [json.loads(line) for line in raw.read_text().splitlines()]
    records = load_trace(archive)
    validate(source, records, config, stats)
    result = dict(config=config, stats=stats, qwen=compare(source, reference(folder)))
    if config["phase"] == "reference":
        if config["model"] != "mlx-community/Qwen3-4B-Instruct-2507-4bit" or compare(source, records) != result["qwen"]:
            raise ValueError("Qwen reference trial differs from original")
    else:
        manifest = json.loads((ROOT / "data/ledgerdial/phi_manifest.json").read_text())
        if config["phase"] != "main" or any(config[k] != value for k, value in manifest.items()):
            raise ValueError("Expected the fixed Phi writer trial")
        result["phi"] = compare(source, records)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, help="Score a fresh trial instead of verifying bundled results")
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    args = parser.parse_args()
    if args.run:
        config, stats = [json.loads((args.run / f"{name}.json").read_text()) for name in ("config", "summary")]
        result = audit(args.evidence, config, stats, args.run / "writers.jsonl.xz")
        dest = ROOT / "results/final_analysis" / (args.run.name + ".json")
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(json.dumps(result, indent=2) + "\n")
    else:
        expected = json.loads((args.evidence / "phi-scores.json").read_text())
        result = audit(args.evidence, expected["config"], expected["stats"], args.evidence / "phi-writers.jsonl.xz")
        if expected != result or "phi" not in result:
            raise ValueError("Changed writer-only results")
    for model in ("qwen", "phi"):
        if model not in result:
            continue
        for field in ("fir", "strict", "mur", "both", "shared", "start", "lost", "end"):
            print(model, field, result[model]["paired"][field+"_"+B3])


if __name__ == "__main__":
    main()
