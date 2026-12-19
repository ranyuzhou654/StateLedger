"""Optional second read of turns for which the main extractor found no candidate."""
import json
import re

from stateledger.ledger import FactLedger, NONE, TRACKED_SLOTS, UNKNOWN, normalize_value
from stateledger.paths import PROMPTS

LIMIT = 96
PROPER_NAMES = frozenset(("residence.city", "job.employer"))


def messages(user: str) -> list:
    # Reconsider just the message. Neither an existing profile nor any later question is visible.
    return [dict(role="system", content=(PROMPTS / "sl_recover.txt").read_text(encoding="utf-8")),
            dict(role="user", content=json.dumps({"user_message": user}, ensure_ascii=False))]


def proposal(book: FactLedger, user: str, response: dict) -> tuple:
    """Allow a positive verbatim value only on a previously unseen user slot."""
    if not response:
        return None, "empty"
    if not isinstance(response, dict) or set(response) != {"slot", "value"}:
        return None, "schema"
    slot, raw = response["slot"], response["value"]
    if not isinstance(slot, str) or slot not in TRACKED_SLOTS or not isinstance(raw, str):
        return None, "schema"
    # A retraction can leave a key with no versions. Keep that history intact.
    if slot in book.user_records_by_slot():
        return None, "seen"
    value = normalize_value(raw)
    if value.upper() in (NONE, UNKNOWN) or not any(c.isalnum() for c in value):
        return None, "value"
    match = re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", user, flags=re.I)
    if match is None:
        return None, "absent"
    return dict(entity="user", slot=slot, value=match.group(), utterance_type="assertion",
                evidence_span=user), "accepted"
