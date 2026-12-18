"""STALE dataset helpers: loading, subsetting, and the official haystack formatting/trimming."""
import json
import random
from pathlib import Path

import tiktoken

ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "data/raw/stale/T1_T2_400_FULL.json"
DIMS = ["dim1", "dim2", "dim3"]


def load(path=RAW_PATH, uids=None) -> list:
    items = json.loads(Path(path).read_text(encoding="utf-8"))
    if uids is None:
        return items
    by_uid = {it["uid"]: it for it in items}
    return [by_uid[u] for u in uids]


def stratified_uids(items: list, n: int, seed: int) -> list:
    """Equal numbers of T1 and T2 so the six Type x Dimension cells stay balanced."""
    rng = random.Random(seed)
    out = []
    for t in ("T1", "T2"):
        pool = sorted(it["uid"] for it in items if it["type"] == t)
        out += rng.sample(pool, n // 2)
    return out


def format_session(idx: int, session: list, timestamp: str) -> str:
    # Must match STALE/Evaluation/run_target_model.py:format_haystack byte for byte.
    text = f"\n=== Session {idx + 1} [Time: {timestamp}] ===\n"
    for turn in session:
        role = "User" if turn["role"] == "user" else "Assistant"
        text += f"{role}: {turn['content']}\n"
    return text


def format_haystack(sessions: list, timestamps: list) -> str:
    return "".join(format_session(i, s, timestamps[i]) for i, s in enumerate(sessions) if s)


def trim_haystack(item: dict, max_tokens: int, seed: int = 0):
    """Drop noise sessions until the history fits, never touching the two evidence sessions.

    Same order as STALE's trim_middle_noise_to_token_limit: up to 2 head sessions,
    up to 2 tail sessions, then random sessions between the evidence pair.
    Returns (kept_indices, history_tokens).
    """
    sessions, stamps = item["haystack_session"], item["timestamps"]
    # Loading or sampling the dataset should not fetch tokenizer weights.
    enc = tiktoken.get_encoding("o200k_base")
    cost = {i: len(enc.encode(format_session(i, s, stamps[i]))) for i, s in enumerate(sessions)}
    kept = list(range(len(sessions)))
    old, new = item["relevant_session_index"]
    total = lambda: sum(cost[i] for i in kept)

    for i in [i for i in kept if i < old][:2]:
        if total() <= max_tokens:
            break
        kept.remove(i)
    for i in [i for i in reversed(kept) if i > new][:2]:
        if total() <= max_tokens:
            break
        kept.remove(i)
    rng = random.Random(seed)
    middle = [i for i in kept if old < i < new]
    while total() > max_tokens and middle:
        i = rng.choice(middle)
        middle.remove(i)
        kept.remove(i)
    return kept, total()
