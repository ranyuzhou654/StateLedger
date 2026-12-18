"""Run with python -I to check either installation using only core dependencies."""
import argparse
import importlib
import pkgutil
from pathlib import Path

import stateledger
from stateledger import llm
from stateledger.memory import build_memory
from stateledger.paths import PROMPTS, ROOT

SOURCE = Path(__file__).resolve().parents[1]
METHODS = ("window", "summary", "rag", "llm_free", "ablation_no_det",
           "full_context", "stateledger", "stateledger_always", "stateledger_never")


def check_resources(expected: Path, installed: Path) -> int:
    names = {p.name for p in expected.glob("*.txt")}
    if not names or {p.name for p in installed.glob("*.txt")} != names:
        raise ValueError("Missing or unexpected prompt files")
    for name in names:
        if (expected / name).read_bytes() != (installed / name).read_bytes():
            raise ValueError(f"Changed prompt: {name}")
    return len(names)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("wheel", "editable"))
    args = parser.parse_args()
    package = Path(stateledger.__file__).resolve().parent
    installed = args.mode == "wheel"
    if installed == (package == SOURCE / "stateledger"):
        raise ValueError("Imported the wrong distribution")
    if (ROOT, PROMPTS) != ((Path.home() / ".stateledger", package / "prompts") if installed else
                          (SOURCE, SOURCE / "prompts")) or llm.CACHE_DIR != ROOT / ".cache/llm":
        raise ValueError("Unexpected runtime or resource location")
    n = check_resources(SOURCE / "prompts", PROMPTS)
    modules = [m.name for m in pkgutil.walk_packages(stateledger.__path__, prefix="stateledger.")]
    for name in modules:
        importlib.import_module(name)
    for method in METHODS:
        memory = build_memory(method, {"model": "mock"}, {"model": "mock"})
        if memory.answer_all([]) != []:
            raise ValueError(f"Failed empty request: {method}")
    print(f"{args.mode}: {len(modules)} modules, {n} identical prompts, {len(METHODS)} methods")


if __name__ == "__main__":
    main()
