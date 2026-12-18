"""Use the original transcript only when a known attribute has no recorded user version."""
import json
from pathlib import Path

from stateledger.ledger import FactLedger, UNKNOWN

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


def guarded_messages(ledger: FactLedger, question: str, turns: list) -> tuple:
    """Select one generation context without reading any gold metadata or candidate answers."""
    evidence = ledger.read_evidence(question)
    slot = evidence["slot"]
    # An explicit withdrawal may leave UNKNOWN with a nonempty history. Never reopen it here.
    if slot and evidence["resolved_value"] == UNKNOWN and not ledger.slot_history("user", slot):
        route = "full_context"
        prompt = "baseline_answer.txt"
        text = "\n\n".join(f"[Turn {t['turn']} | {t['time']}]\nUser: {t['user']}\nAssistant: {t['assistant']}"
                            for t in turns)
        content = f"Full conversation transcript:\n{text}\n\nQuestion: {question}"
    else:
        route = "ledger"
        prompt = "sl_answer.txt"
        content = json.dumps({"question": question, "ledger_evidence": evidence}, ensure_ascii=False, indent=1)
    return route, [{"role": "system", "content": (PROMPTS / prompt).read_text(encoding="utf-8")},
                   {"role": "user", "content": content}]
