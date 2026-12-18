"""Freeze or extract distinct single-change messages. No answers, reviews or grading."""
import argparse
import hashlib
import json

from scripts.audit_calendar_trial import FORMS, ROOT, SEED, examples, requests
from scripts.run_ledgerdial_batch import _extract_all_turns
from scripts.run_writer_trial import PHI, QWEN, REVISION, WEIGHTS, WriteOnly, sha, verify_model
from stateledger import llm
from stateledger.ledgerdial.explorer import archive_trace
from stateledger.mlx_batch import MLXBatchEngine

DEST = ROOT / "results/calendar_trial"


def manifest() -> dict:
    def digest(data):
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    return dict(forms=sha(FORMS), seed=SEED, unique=len(requests()), rows=len(examples()),
                all_fields=digest(examples()), visible_fields=digest(requests()),
                prompt=sha(ROOT / "prompts/sl_extract.txt"), qwen=QWEN, phi=PHI, revision=REVISION,
                temperature=0, max_tokens=512)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=("freeze", "qwen", "phi"))
    parser.add_argument("--batch-size", type=int, default=12)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("Use a positive batch size")
    spec = manifest()
    if args.model == "freeze":
        print(json.dumps(spec, indent=2))
        return
    if spec != json.loads((FORMS.parent / "calendar_manifest.json").read_text()):
        raise ValueError("Calendar specification changed")
    import mlx.core as mx
    mx.set_cache_limit(512 * 1024**2)
    DEST.mkdir(parents=True, exist_ok=True)
    items = requests()
    if args.model == "phi":
        verify_model(False)
        engine = MLXBatchEngine(str(WEIGHTS), batch_size=args.batch_size)
        engine.model_id = f"{PHI}@{REVISION}"
    else:
        engine = MLXBatchEngine(QWEN, batch_size=args.batch_size)
    writer = WriteOnly(engine)
    events, usage = _extract_all_turns([dict(turns=[request]) for request in items.values()], writer)
    traces = [dict(key=uid, events=ev[0]) for uid, ev in zip(items, events, strict=True)]
    archive_trace(traces, DEST / f"calendar-{args.model}.jsonl.xz")
    cost = llm.sum_usage([r for group in usage for r in group[0]])
    summary = dict(config=spec, model=args.model, batch_size=args.batch_size, schema=writer.calls, usage=cost)
    (DEST / f"{args.model}.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(args.model, writer.calls["sl_extract.txt"], cost)


if __name__ == "__main__":
    main()
