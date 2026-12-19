"""Compare the optional named-slot policy to each archived write, without generating answers."""
import json
from unittest.mock import patch

from scripts.audit_recovery import EVIDENCE, NEVER, ROOT, SAMPLES, STATS, USE, bundle, lines, replay
from stateledger import llm
from stateledger.ledgerdial.explorer import load_trace
from stateledger.memory import build_memory


def check() -> dict:
    meta, *rows = bundle(True)
    primary = load_trace(EVIDENCE / "primary-trace.jsonl.xz")
    phi = load_trace(EVIDENCE / "phi-writers.jsonl.xz")
    result = {}
    for tag in SAMPLES:
        config = meta[tag]["config"]
        source = lines(ROOT / config["data"])
        baseline = (phi if tag == "phi" else
                    [dict(id=d["id"], usage=d["usage"], stores={NEVER: d["others"][NEVER]})
                     for d in primary if d["split"] == tag])
        total = 0
        for d, r, b in zip(source, [item for item in rows if item["tag"] == tag], baseline, strict=True):
            _, names, _, _ = replay(d, r, b)
            mem = build_memory("stateledger_recover_names", {"model": config["model"]})
            for t in d["turns"]:
                mem.ingest(t["turn"], t["time"], t["user"], t["assistant"])
            usage = mem.usage()
            if (mem.export_records() != names or usage["read"]["calls"]
                    or any(usage["write"][k] != r["usage"]["write"][k] for k in USE)
                    or usage["write"]["calls"] != usage["write"]["cached_calls"]):
                raise ValueError(f"Inconsistent replay at {tag}/{d['id']}")
            total += usage["write"]["calls"]
        result[tag] = dict(histories=len(source), cached_writes=total, reads=0)
    return result


if __name__ == "__main__":
    with patch.object(llm, "_client", side_effect=SystemExit("Missing archived model response")):
        stats = check()
    (STATS / "recovery_api.json").write_text(json.dumps(stats, indent=2)+"\n")
    print(stats)
