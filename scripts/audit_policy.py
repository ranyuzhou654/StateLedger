"""Recount the policy-only B3 prompt intervention using the same version and answer checks."""
import argparse
import hashlib
import json
import random
from collections import Counter

from scripts.audit_lifetimes import classify
from scripts.audit_preservation import B3, SL, distractors
from scripts.audit_writers import reference
from scripts.audit_question_mix import GROUPS
from scripts.replay_diagnostics import recount
from scripts.verify_report import ROOT, EVIDENCE, FIELDS, limits, paired
from stateledger.ledger import audit_ledger_dialogue
from stateledger.ledgerdial.diagnostics import dense_checkpoints
from stateledger.ledgerdial.explorer import archive_trace, load_trace

NEW = "policy"
SOURCE = ROOT / "data/ledgerdial/replication.jsonl"
RUNS = {"qwen": "ledgerdial_replication_policy", "phi": "ledgerdial_policy_phi"}
FLAGS = ("correct", "used_stale", "used_wrong")


def digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect_writes(histories: list) -> tuple:
    runs = {key: ROOT / "results" / name for key, name in RUNS.items()}
    meta = {k: dict(config=json.loads((f/"config.json").read_text()),
                    usage=json.loads((f/"usage_summary.json").read_text())) for k, f in runs.items()}
    rows = {k: list(map(json.loads, (f/"traces_policy.jsonl").read_text().splitlines())) for k, f in runs.items()}
    if (runs["phi"]/"answers_policy.jsonl").exists():
        raise ValueError("Unexpected Phi answers")
    packed = []
    for d, q, p in zip(histories, rows["qwen"], rows["phi"], strict=True):
        item = dict(id=d["id"], answers={})
        for name, trace in (("qwen", q), ("phi", p)):
            if trace["dialogue"] != d["id"] or trace["method"] != NEW:
                raise ValueError("Incorrect trace or method")
            item[name] = dict(records=trace["records"], usage=trace["usage"])
        packed.append(item)
    return meta, packed


def collect(histories: list) -> tuple:
    meta, packed = collect_writes(histories)
    qwen = ROOT / "results" / RUNS["qwen"]
    report = json.loads((qwen/"eval_summary.json").read_text())
    meta["judge"] = report["judge"]["model"]
    meta["matches"] = report["primary_matches"]
    meta["expected"] = {k: report["methods"][NEW][k] for k in ("overall_ok", "overall_n", "smr_bad", "smr_n")}
    predictions = list(map(json.loads, (qwen/"answers_policy.jsonl").read_text().splitlines()))
    grades = list(map(json.loads, (qwen/"judged_policy.jsonl").read_text().splitlines()))
    keyed = {}
    for answer, grade in zip(predictions, grades, strict=True):
        if (grade["probe"] in keyed or grade["method"] != NEW or not answer["answer"]
                or any(grade[k] != v for k, v in answer.items())):
            raise ValueError("Reordered, missing or duplicate grade")
        keyed[grade["probe"]] = grade
    for d, item in zip(histories, packed, strict=True):
        for probe in d["probes"]:
            g = keyed.pop(probe["id"])
            if g["dialogue"] != d["id"] or any(g[k] != probe[k] for k in ("type", "slot", "gold", "stale", "wrong")):
                raise ValueError("Incorrect question assignment")
            item["answers"][probe["id"]] = {k: g[k] for k in ("answer", *FLAGS)}
    if keyed:
        raise ValueError("Extraneous verdicts")
    return meta, packed


def check_usage(key: str, meta: dict, rows: list, histories: list) -> None:
    phi = json.loads((ROOT / "data/ledgerdial/phi_manifest.json").read_text())
    models = {"qwen": "mlx-community/Qwen3-4B-Instruct-2507-4bit", "phi": phi["model"]+"@"+phi["revision"]}
    qa = key == "qwen"
    target = dict(data=str(SOURCE.relative_to(ROOT)), data_sha256=digest(SOURCE), methods=[NEW], temperature=0,
                  extra_sha256=digest(ROOT / "prompts/b3_policy.txt"), base_sha256=digest(ROOT / "prompts/b3_free_update.txt"),
                  reader_sha256=digest(ROOT / "prompts/baseline_answer.txt") if qa else None,
                  model=models[key], batch_size=12, answer=qa, write_limit=384, read_limit=160 if qa else 0)
    if target != meta["config"]:
        raise ValueError(f"Incorrect prompt, model, or parameters for {key}")
    usage = meta["usage"][NEW]
    for side in ("write", "read", "adjudicator"):
        for field, total in usage[side].items():
            if field != "latency" and sum(r[key]["usage"][side][field] for r in rows) != total:
                raise ValueError(f"Incorrect usage for {key}/{side}/{field}")
    schema = meta["usage"]["schema"]
    if (usage["adjudicator"]["triggers"] or schema["items"] != sum(len(d["turns"]) for d in histories)
            or schema["items"] + schema["retries"] != usage["write"]["calls"]
            or any(r[key]["usage"]["read"]["calls"] != (len(d["probes"]) if qa else 0)
                   for r, d in zip(rows, histories, strict=True))):
        raise ValueError("Wrong controller trial workload")


def check_answers(d: dict, original: dict, current: dict) -> dict:
    if (d["id"] != original["id"] or set(current) != {p["id"] for p in d["probes"]}):
        raise ValueError("Wrong or incomplete prompt sample")
    totals = {m: Counter() for m in (B3, NEW, SL)}
    for probe, q in zip(d["probes"], original["questions"], strict=True):
        v = current[probe["id"]]
        if q["id"] != probe["id"] or q["type"] != probe["type"] or not v["answer"].strip():
            raise ValueError("Wrong or empty prompt answer")
        families = [name for name, types in GROUPS.items() if probe["type"] in types]
        if len(families) != 1:
            raise ValueError("Prompt comparison needs one family per question")
        family = families[0]
        for old in q["answers"].values():
            if old["answer"] == v["answer"] and any(v[k] != old[k] for k in FLAGS):
                raise ValueError("Identical predictions at the same probe received different grades")
        for m in totals:
            score = recount(probe, v if m == NEW else q["answers"][m])
            totals[m].update(score)
            totals[m][family+"_ok"] += score["ok"]
            totals[m][family+"_n"] += score["n"]
    return totals


def measure(d: dict, base: dict, run: dict) -> dict:
    if not d["id"] == base["id"] == run["id"]:
        raise ValueError("Wrong prompt pairing")
    stores = {B3: base["stores"][B3], SL: base["stores"][SL], NEW: run["records"]}
    scores = {}
    for m, versions in stores.items():
        c = Counter(audit_ledger_dialogue(d, versions))
        c.update(dense_checkpoints(d, versions))
        if c["false_invalidations"] != c["loose_miss"]:
            raise ValueError("Inconsistent active checkpoint counts")
        cost = (run["usage"] if m == NEW else base["usage"][m])["write"]
        for field in ("calls", "prompt_tokens", "completion_tokens"):
            c[field] = cost[field]
        scores[m] = c
    # Follow-up partition after observing the effect of instructions. Keep the frozen FIR denominator.
    for version in classify(d, stores):
        for m in stores:
            c = scores[m]
            c["versions"] += 1
            c["version_loss"] += version[m+"_lost"]
            for k in ("start_miss", "recovered", "end_miss", "from_hit", "from_miss"):
                c[k] += version[m+"_"+k]
    for c in scores.values():
        if (c["from_hit"]+c["from_miss"] != c["false_invalidations"]
                or c["start_miss"]+c["version_loss"]-c["recovered"] != c["end_miss"]):
            raise ValueError("Inconsistent version partition")
    # Use a common set of targets for all three writers to keep the denominator fixed.
    original = distractors(d, stores)
    altered = distractors(d, {SL: stores[SL], B3: stores[NEW]})
    for a, b in zip(original, altered, strict=True):
        if a[SL+"_before"] and a[B3+"_before"] and b[B3+"_before"]:
            for m, after in ((SL, a[SL+"_after"]), (B3, a[B3+"_after"]), (NEW, b[B3+"_after"])):
                scores[m].update(common=1, lost=1-after)
    return scores


def contrasts(rows: list, fields: dict, draws: list) -> dict:
    report = dict(totals={}, effects={})
    for m in (B3, NEW, SL):
        total = Counter()
        for r in rows:
            total.update(r[m])
        report["totals"][m] = total
    for label, (num, den) in fields.items():
        n = [r[NEW][den] for r in rows]
        for a, b in ((NEW, B3), (SL, NEW)):
            if any(r[a][den] != r[b][den] for r in rows):
                raise ValueError("Unpaired denominator")
            report["effects"][label+"_"+a] = paired([r[a][num] for r in rows], [r[b][num] for r in rows],
                                                    n, draws) if sum(n) else None
    return report


def instruction_interaction(qwen: list, phi: list, draws: list) -> dict:
    """The Phi instruction effect minus the Qwen effect on the very same histories."""
    num, den = FIELDS["fir"]
    changes, sizes = [], []
    for q, p in zip(qwen, phi, strict=True):
        if len({arm[m][den] for arm in (q, p) for m in (B3, NEW)}) != 1:
            raise ValueError("Mismatched cross-model checkpoint counts")
        sizes.append(q[B3][den])
        changes.append((p[NEW][num] - p[B3][num]) - (q[NEW][num] - q[B3][num]))
    lo, hi = limits(changes, sizes, draws)
    return dict(net=sum(changes), den=sum(sizes), pp=round(100*sum(changes)/sum(sizes), 3), lo=lo, hi=hi)


def audit_writes(folder, histories: list, meta: dict, records: list) -> dict:
    if len(histories) != 60:
        raise ValueError("Expected 60 histories")
    rng = random.Random(0)
    draws = [rng.choices(range(len(histories)), k=len(histories)) for _ in range(10_000)]
    result, paired_rows = {}, {}
    for key, base in (("qwen", reference(folder)), ("phi", load_trace(folder/"phi-writers.jsonl.xz"))):
        check_usage(key, meta[key], records, histories)
        rows = [measure(d, t, dict(r[key], id=r["id"])) for d, t, r in zip(histories, base, records, strict=True)]
        paired_rows[key] = rows
        result[key] = contrasts(rows, dict(fir=FIELDS["fir"], mur=FIELDS["mur"], retention=("lost", "common"),
                                           strict=("strict_miss", "expected_live"), extra=("spurious_live", "expected_empty"),
                                           from_hit=("from_hit", "fir_checks"), from_miss=("from_miss", "fir_checks"),
                                           start=("start_miss", "versions"), end=("end_miss", "versions")), draws)
    result["interaction"] = instruction_interaction(paired_rows["qwen"], paired_rows["phi"], draws)
    return result


def verify_matches(prior: list, records: list, summary: dict) -> dict:
    """Reconstruct same-probe reuse and check the reported alternatives against other histories."""
    originals, decisions = {}, {}
    matched = set()
    for d, r in zip(prior, records, strict=True):
        for q in d["questions"]:
            key = q["id"]
            answer = r["answers"][key]["answer"]
            query = (q["question"], q["type"], q["gold"], tuple(q["stale"]), tuple(q["wrong"]), answer)
            originals[key] = (query, r["answers"][key])
            if any(a["answer"] == answer for a in q["answers"].values()):
                matched.add(key)
            for old in q["answers"].values():
                signature = (*query[:-1], old["answer"])
                decisions.setdefault(signature, set()).add(tuple(old[k] for k in FLAGS))
    if summary["matched"] != len(matched):
        raise ValueError("Wrong number of exact primary matches")
    seen = set()
    shift = dict.fromkeys(FLAGS, 0)
    for conflict in summary["conflicts"]:
        key = conflict["probe"]
        query, current = originals[key]
        same, other = conflict["same"], conflict["cache"]
        if (key in seen or key not in matched or current["answer"] != conflict["answer"]
                or same != {k: current[k] for k in FLAGS} or same == other
                or set(other) != set(FLAGS) or any(type(v) is not bool for v in other.values())
                or tuple(other[k] for k in FLAGS) not in decisions[query]):
            raise ValueError("Invalid alternate cross-probe judgment")
        seen.add(key)
        for k in FLAGS:
            shift[k] += int(other[k])-int(same[k])
    return dict(same_probe=len(matched), conflicting=len(seen), global_cache_minus_same=shift)


def audit(folder, histories: list, meta: dict, records: list) -> dict:
    if meta["judge"] != "gemini-3.1-flash-lite":
        raise ValueError("Different grading model")
    result = audit_writes(folder, histories, meta, records)
    rng = random.Random(0)
    draws = [rng.choices(range(len(histories)), k=len(histories)) for _ in range(10_000)]
    prior = [r for r in load_trace(folder/"primary-trace.jsonl.xz") if r["split"] == "replication"]
    questions = [check_answers(d, t, r["answers"]) for d, t, r in zip(histories, prior, records, strict=True)]
    fields = {k: FIELDS[k] for k in ("overall", "cfa", "smr", "pro", "wrong")}
    fields.update({k: (k+"_ok", k+"_n") for k in GROUPS})
    qa = contrasts(questions, fields, draws)
    for counts in qa["totals"].values():
        if any(sum(counts[k+"_"+metric] for k in GROUPS) != counts[metric] for metric in ("n", "ok")):
            raise ValueError("Prompt comparison changed sample or scores")
    total = qa["totals"][NEW]
    if [total[k] for k in ("ok", "n", "stale_bad", "stale_n")] != [
            meta["expected"][k] for k in ("overall_ok", "overall_n", "smr_bad", "smr_n")]:
        raise ValueError("Answer recount differs from the original grader summary")
    if meta["matches"]["primary_sha256"] != digest(folder/"primary-trace.jsonl.xz"):
        raise ValueError("Changed primary answers")
    qa["reused"] = verify_matches(prior, records, meta["matches"])
    result["qa"] = qa
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true", help="Rebuild the archive from the original two runs")
    mode.add_argument("--check-runs", action="store_true", help="Compare exports to both raw trials")
    mode.add_argument("--writes-only", action="store_true", help="Recount both raw writing runs before grading")
    args = ap.parse_args()
    histories = list(map(json.loads, SOURCE.read_text().splitlines()))
    if args.writes_only:
        result = audit_writes(EVIDENCE, histories, *collect_writes(histories))
        out = ROOT / "results/final_analysis"
        out.mkdir(parents=True, exist_ok=True)
        (out/"policy_writes.json").write_text(json.dumps(result, indent=2)+"\n")
        print("Phi minus Qwen instruction effect on FIR", result["interaction"])
        return
    if args.export:
        meta, records = collect(histories)
        result = audit(EVIDENCE, histories, meta, records)
        out = ROOT / "results/final_analysis"
        out.mkdir(parents=True, exist_ok=True)
        archive_trace(records, out/"policy.jsonl.xz")
        (out/"policy.json").write_text(json.dumps(dict(meta=meta, result=result), indent=2)+"\n")
    else:
        data = json.loads((EVIDENCE/"policy.json").read_text())
        records = load_trace(EVIDENCE/"policy.jsonl.xz")
        if args.check_runs and collect(histories) != (data["meta"], records):
            raise ValueError("Raw prompt-control results differ from archived records")
        result = audit(EVIDENCE, histories, data["meta"], records)
        if result != data["result"]:
            raise ValueError("Prompt trial did not reproduce")
    for key in ("qwen", "phi", "qa"):
        for field, diff in result[key]["effects"].items():
            print(key, field, diff)


if __name__ == "__main__":
    main()
