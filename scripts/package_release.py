"""Bundle reading copies separately from reproducible, allow-listed research materials."""
import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

if __package__:
    from .verify_report import EVIDENCE, ROOT, check_hashes
else:
    from verify_report import EVIDENCE, ROOT, check_hashes

DEST = ROOT / "results/delivery"
SOURCE_PATHS = (".env.example", ".gitignore", ".gitattributes", "AGENTS.md", "README.md", "pyproject.toml",
                "requirements.txt", "constraints-macos-arm64-py311.txt", "prompts", "scripts", "tests", "stateledger",
                "docs/PROJECT_PROPOSAL.md", "docs/PROJECT_STATUS.md", "docs/STORY.md", "docs/steps", "docs/report",
                "docs/poster", "data/ledgerdial", "data/stale_subset50_seed0.json")
SECRET = re.compile(rb"(?:sk-[a-z0-9_-]{21,}|AIza[a-z0-9_-]{32,}|ghp_[a-z0-9]{32,}|hf_[a-z0-9]{26,})", re.I)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate(name: str, data: bytes) -> None:
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or "\\" in name or ".." in path.parts or str(path) != name
            or set(path.parts) & {".env", ".cache", ".git", ".venv", "__pycache__", "external", "raw", "proposal"}
            or path.suffix in {".safetensors", ".log", ".bin", ".key", ".pem", ".pyc"}
            or path.name == ".DS_Store"):
        raise ValueError(f"Unexpected artifact name: {name}")
    if SECRET.search(data) or (name.startswith("results/") and
                               any(k in data for k in (b'"/Users/', b'"api_key":', b'"Authorization":'))):
        raise ValueError(f"Inspect the contents of {name} before distribution")


def manifest(files: dict) -> bytes:
    return "".join(f"{sha(files[name])}  {name}\n" for name in sorted(files)).encode()


def package(dest: Path, files: dict) -> None:
    payload = {**files, "SHA256SUMS": manifest(files)}
    tmp = dest.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as archive:
        for name, data in sorted(payload.items()):
            validate(name, data)
            item = zipfile.ZipInfo(dest.stem + "/" + name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(tmp, "r") as archive:
        if len(archive.namelist()) != len(payload) or archive.testzip() is not None:
            raise ValueError("Failed archive check")
        for name, data in payload.items():
            if archive.read(dest.stem + "/" + name) != data:
                raise ValueError(f"Content mismatch after compression: {name}")
    tmp.replace(dest)
    print(dest.name, len(payload), "files", dest.stat().st_size, "bytes", sha(dest.read_bytes()))


def tracked() -> dict:
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).strip()
    blob = subprocess.check_output(["git", "archive", "--format=tar", revision.decode(), "--", *SOURCE_PATHS], cwd=ROOT)
    items = {"REVISION": revision + b"\n"}
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        for entry in tar:
            if entry.isfile():
                items[entry.name] = tar.extractfile(entry).read()
    if (EVIDENCE / "SHA256SUMS").read_bytes() != items["docs/report/evidence/SHA256SUMS"]:
        raise ValueError("Tracked evidence does not match current checksums")
    return items


def check_wheel(blob: bytes, sources: dict) -> None:
    """Accept only the library, identical prompt bytes and standard wheel metadata."""
    library = {p: b for p, b in sources.items() if p.startswith("stateledger/") and p.endswith(".py")}
    resources = {"stateledger/" + p: b for p, b in sources.items() if p.startswith("prompts/") and p.endswith(".txt")}
    expected = {**library, **resources}
    with zipfile.ZipFile(io.BytesIO(blob)) as wheel:
        names = wheel.namelist()
        if not library or not resources or len(names) != len(set(names)) or not set(expected) <= set(names):
            raise ValueError("Incomplete or duplicate entries in wheel")
        for name in names:
            data = wheel.read(name)
            validate(name, data)
            if name in expected:
                if data != expected[name]:
                    raise ValueError(f"Wheel and source disagree on {name}")
            elif not re.fullmatch(r"stateledger-[0-9.]+\.dist-info/(METADATA|WHEEL|RECORD|top_level\.txt)", name):
                raise ValueError(f"Unexpected wheel resource: {name}")


def observations() -> dict:
    """Keep original LedgerDial model predictions. External datasets provide only aggregate evidence and scores."""
    keep = set()
    for split in ("test", "replication"):
        check_hashes(ROOT, EVIDENCE / f"{split}-sources.sha256")
        root = f"results/ledgerdial_{split}"
        keep.update(root + "_guard/" + s for s in (
            "config.json", "summary.json", "dialogues.csv", "judged_stateledger_guard.jsonl",
            "judged_stateledger_never_guard.jsonl"))
        for suffix in ("", "_cross", "_operations"):
            keep.update(root + suffix + "/" + name for name in ("config.json", "eval_summary.json", "usage_summary.json"))
        for line in (EVIDENCE / f"{split}-sources.sha256").read_text().splitlines():
            _, name = line.split("  ", 1)
            if name.startswith(root):
                keep.add(name)
        for key in ("", "_gate", "_names", "_misuse", "_versions"):
            keep.update(f"results/final_analysis/{split}{key}.{ext}" for ext in ("json", "csv"))
        for key in ("_extraction", "_histories", "_preservation", "_snapshots"):
            keep.add(f"results/final_analysis/{split}{key}.json")
        for suffix in ("", "-changes"):
            keep.add(f"results/final_analysis/judge_{split}{suffix}.json")
    for tag in ("contrast", "wording"):
        inputs = EVIDENCE / f"{tag}-sources.sha256"
        check_hashes(ROOT, inputs)
        keep.update(line.split("  ", 1)[1] for line in inputs.read_text().splitlines())
        keep.update(f"results/final_analysis/{tag}.{ext}" for ext in ("json", "csv"))
    keep.update("results/final_analysis/" + item for item in (
        "splits.json", "event_audit.json", "event_audit.csv", "routing.json", "routing_nearest.json",
        "routing_repeat.json", "routing_nearest_repeat.json", "memory_parity.json", "citation_diff.json",
        "question_mix.json"))
    keep.add("results/cache_benchmark/results.json")
    keep.update("results/calendar_trial/" + m + ".json" for m in ("qwen", "phi"))
    keep.update("results/final_analysis/" + study + ext for study in ("boundaries", "calendar")
                for ext in (".json", ".csv"))
    keep.update("results/ledgerdial_phi/" + n for n in ("config.json", "summary.json", "writers.jsonl.xz"))
    keep.add("results/final_analysis/ledgerdial_phi.json")
    for root in ("results/ledgerdial_replication_policy/", "results/ledgerdial_policy_phi/"):
        keep.update(root + name for name in ("config.json", "usage_summary.json", "traces_policy.jsonl"))
    keep.update("results/ledgerdial_replication_policy/" + name for name in
                ("answers_policy.jsonl", "judged_policy.jsonl", "eval_summary.json"))
    keep.update("results/final_analysis/policy."+ext for ext in ("json", "jsonl.xz"))
    views = "results/ledgerdial_replication_views/"
    keep.update(views + name + ".json" for name in ("config", "ledgers", "eval_summary", "usage_summary"))
    keep.update(f"{views}{prefix}_{writer}_{view}.jsonl" for prefix in ("answers", "judged")
                for writer in ("fixed", "open") for view in ("active", "all"))
    keep.update("results/final_analysis/views."+ext for ext in ("json", "jsonl.xz"))
    keep.add("results/final_analysis/output-limits.json")
    keep.add("results/final_analysis/policy_writes.json")
    keep.add("results/final_analysis/storage.json")
    keep.add("results/final_analysis/recovery_api.json")
    keep.add("results/final_analysis/recovery_costs.json")
    keep.update("results/ledgerdial_dev_recovery/"+n for n in
                ("config.json", "usage_summary.json", "decisions_stateledger_recover.jsonl", "dev_summary.json"))
    for tag in ("test", "replication", "phi"):
        base = f"results/ledgerdial_{tag}_recovery/"
        keep.update(base+n for n in ("config.json", "usage_summary.json", "traces_stateledger_recover.jsonl",
                                     "decisions_stateledger_recover.jsonl"))
        if tag != "phi":
            keep.update(base+n for n in ("answers_stateledger_recover.jsonl", "judged_stateledger_recover.jsonl",
                                         "eval_summary.json"))
            named = f"results/ledgerdial_{tag}_named_answers/"
            keep.update(named+n for n in ("config.json", "usage_summary.json", "eval_summary.json",
                                          "stores.jsonl", "answers_stateledger_recover_names.jsonl",
                                          "judged_stateledger_recover_names.jsonl"))
    keep.update("results/final_analysis/named-answers."+ext for ext in ("json", "jsonl.xz"))
    keep.update("results/final_analysis/recovery"+ext for ext in (".json", ".jsonl.xz", "_writes.json"))
    return {name: (ROOT / name).read_bytes() for name in sorted(keep)}


def reading_files(sources: dict, trace: bytes) -> dict:
    files = {"index.html": sources["docs/report/delivery-template.html"], "StateLedger-Trace.html": trace}
    for lang, postfix in (("", ""), ("-ZH", "_zh")):
        report = f"StateLedger-Report{lang}.pdf"
        files[report] = sources["docs/report/" + report]
        brief = f"StateLedger-Brief{lang}.pdf"
        files[brief] = sources["docs/report/" + brief]
        files[f"StateLedger-Poster-A1{lang}.pdf"] = sources[f"docs/poster/stateledger{postfix}.pdf"]
        files[f"StateLedger-Handout-A4{lang}.pdf"] = sources[f"docs/poster/stateledger_a4{postfix}.pdf"]
    links = re.findall(r'href="([^"]+)"', files["index.html"].decode())
    if set(f.split("#")[0] for f in links) != set(files) - {"index.html"}:
        raise ValueError("Delivery index has missing or broken links")
    if any(f.partition("#")[2].encode() not in trace for f in links if "#" in f):
        raise ValueError("Missing trace example")
    if any(not b.startswith(b"%PDF-") for n, b in files.items() if n.endswith(".pdf")):
        raise ValueError("Empty or malformed reading copy")
    return files


def rebuild_interactive(payload: dict) -> tuple:
    # Build from the exact archive contents. A previous local viewer or a reviewer's
    # progress must never enter a new handout, even when the checkout is dirty.
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for name, data in payload.items():
            validate(name, data)
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        subprocess.run([sys.executable, "-E", "-S", "-m", "scripts.replay_trace", "--check-runs", "--html"],
                       cwd=folder, check=True)
        trace = (folder / "results/delivery/StateLedger-Trace.html").read_bytes()
        forms = {}
        for task in ("test", "replication", "messages"):
            subprocess.run([sys.executable, "-E", "-S", "-m", "scripts.review_packet", task], cwd=folder, check=True)
            forms[task+".html"] = (folder / f"results/review/{task}.html").read_bytes()
        return trace, forms


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, help="Include an optional local build after checking it against HEAD")
    args = parser.parse_args()
    check_hashes(EVIDENCE)
    sources = tracked()
    separate = {}
    if args.wheel:
        if not re.fullmatch(r"stateledger-[0-9.]+-py3-none-any\.whl", args.wheel.name):
            parser.error("Expected a StateLedger Python wheel")
        wheel = args.wheel.read_bytes()
        check_wheel(wheel, sources)
        sources["dist/" + args.wheel.name] = wheel
        separate[args.wheel.name] = wheel
    records = observations()
    payload = {**sources, **records}
    trace, forms = rebuild_interactive(payload)
    files = reading_files(sources, trace)
    DEST.mkdir(parents=True, exist_ok=True)
    public = DEST / "StateLedger-Team56.zip"
    research = DEST / "StateLedger-Reproduction.zip"
    blind = DEST / "StateLedger-Review.zip"
    package(blind, forms)
    package(public, files)
    package(research, payload)
    for name, data in {**files, **separate}.items():
        (DEST / name).write_bytes(data)
    (DEST / "SHA256SUMS").write_bytes(manifest({**files, **separate, public.name: public.read_bytes(),
                                                research.name: research.read_bytes(), blind.name: blind.read_bytes()}))


if __name__ == "__main__":
    main()
