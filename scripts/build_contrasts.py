"""Write matched, frozen continuations derived from the replication histories."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from stateledger.ledgerdial.contrast import contrasts

ROOT = Path(__file__).resolve().parents[1]


def main():
    src = ROOT / "data/ledgerdial/replication.jsonl"
    raw = list(map(json.loads, src.read_text().splitlines()))
    rows = [r for d in raw for r in contrasts(d)]
    out = ROOT / "results/ledgerdial_contrast"
    out.mkdir(parents=True, exist_ok=True)
    file = out / "contrast.jsonl"
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
    if file.exists() and file.read_bytes() != data:
        raise ValueError("Contrast inputs changed. Preserve the previous run separately.")
    file.write_bytes(data)
    seen = {t["user"] for split in ("dev", "test", "replication")
            for d in map(json.loads, (src.parent / f"{split}.jsonl").read_text().splitlines()) for t in d["turns"]}
    unique = {r["turns"][-1]["user"] for r in rows}
    summary = dict(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(), sha256=hashlib.sha256(data).hexdigest(),
                   sources=len(raw), n=len(rows), turns=sum(len(r["turns"]) for r in rows),
                   probes=sum(len(r["probes"]) for r in rows), conditions=Counter(r["condition"] for r in rows),
                   families=Counter(r["family"] for r in rows), min_turns=min(len(r["turns"]) for r in rows),
                   max_turns=max(len(r["turns"]) for r in rows), unique_final_text=len(unique),
                   repeated_final_text=len(unique & seen))
    (out / "design.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(summary)


if __name__ == "__main__":
    main()
