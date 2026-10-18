"""Full-context baseline: put the (trimmed) haystack in the prompt and ask the backbone directly.

Prompts follow STALE/Evaluation/run_target_model.py so numbers are comparable with the paper.
"""
from pathlib import Path

from stateledger import llm, stale

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
SYSTEM = {
    "question": (PROMPTS / "stale_target_question.txt").read_text(encoding="utf-8"),
    "task": (PROMPTS / "stale_target_task.txt").read_text(encoding="utf-8"),
}


def build_messages(history: str, dim: str, query: str) -> list:
    # dim3 is phrased as a user request, dims 1-2 as questions about the user.
    if dim == "dim3":
        system, header = SYSTEM["task"], "[Latest Query]"
    else:
        system, header = SYSTEM["question"], "[Question]"
    user = f"[Conversation History]\n{history}\n\n{header}\n{query}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def answer_item(item: dict, ep: dict, max_history_tokens: int) -> dict:
    """Answer all three probes of one STALE item; returns a STALE-format answer record."""
    kept, history_tokens = stale.trim_haystack(item, max_history_tokens)
    history = stale.format_haystack(
        [item["haystack_session"][i] for i in kept], [item["timestamps"][i] for i in kept])
    responses, meta = {}, {}
    for dim in stale.DIMS:
        rec = llm.chat(build_messages(history, dim, item["probing_queries"][f"{dim}_query"]), **ep)
        responses[f"{dim}_response"] = rec["text"]
        meta[f"{dim}_meta"] = {"elapsed_seconds": rec["latency"], "usage": rec["usage"], "cached": rec["cached"]}
    return {
        "uid": item["uid"],
        "type": item["type"],
        "target_model": ep["model"],
        "target_model_responses": responses,
        "target_model_meta": meta,
        "trim": {"kept_sessions": len(kept), "history_tokens": history_tokens},
    }
