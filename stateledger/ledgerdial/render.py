"""Render a timeline into a natural dialogue with an LLM, then verify it.

Verification has two layers:
1. programmatic: the key phrase of each fact appears in its turn, and no turn mentions
   facts from other turns (the assistant may only echo the current user message);
2. an independent LLM pass that labels every user message without seeing the timeline;
   its label, slot and value must agree with the event that turn was meant to express.
Turns that fail are re-rendered one at a time.
"""
import json
import re
from datetime import date
from pathlib import Path

from stateledger import llm
from stateledger.ledgerdial import ontology as O
from stateledger.ledgerdial.gold import NONE

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
RENDER_PROMPT = (PROMPTS / "ledgerdial_render.txt").read_text(encoding="utf-8")
VERIFY_PROMPT = (PROMPTS / "ledgerdial_verify.txt").read_text(encoding="utf-8")

EXPECTED_LABELS = {
    "assertion": {"new_fact"}, "reaffirmation": {"reaffirm", "new_fact"},
    "temporal_update": {"update", "late_update"}, "late_update": {"late_update", "update"},
    "correction": {"correction"}, "evidence_withdrawal": {"uncertain"}, "historical": {"past"},
    "hypothetical": {"hypothetical"}, "third_party": {"other_person"}, "filler": {"chit_chat"},
}


def own_values(e: dict) -> list:
    return [x for x in (e.get("value"), e.get("old_value"), e.get("new_value")) if x and x != NONE]


def key_value(e: dict) -> str:
    """The value whose keyword the rendered user message must contain."""
    if e["type"] == "correction" and e["new_value"] != NONE:
        return e["new_value"]
    if e["value"] == NONE:
        return e["old_value"]
    return e["value"]


def instruction(e: dict) -> str:
    t = e["type"]
    if t == "filler":
        return f"Chit-chat: ask for help with {e['topic']}. No personal facts."
    slot, v = e["slot"], e["value"]
    key = f'Key phrase: "{O.keyword(slot, key_value(e))}".'
    if t == "assertion":
        return f"State that the user {O.fact(slot, v)}. {key}"
    if t == "reaffirmation":
        return f"Confirm that this still holds: the user still {O.fact(slot, v)}. {key}"
    if t == "temporal_update" and v == NONE:
        return (f"Say this has ended recently: the user no longer {O.fact(slot, e['old_value'])}. It used to be "
                f"true and is not a mistake; it simply ended. {key}")
    if t == "temporal_update":
        return (f"Say this changed: the user no longer {O.fact(slot, e['old_value'])}; "
                f"now the user {O.fact(slot, v)}. {key}")
    if t == "late_update":
        weeks = (date.fromisoformat(e["time"]) - date.fromisoformat(e["valid_from"])).days // 7
        return (f"Mention, as news you forgot to share, that about {weeks} weeks ago the user stopped and "
                f"no longer {O.fact(slot, e['old_value'])}; since then the user {O.fact(slot, v)}. {key}")
    if t == "correction" and e["new_value"] == NONE:
        return (f"Correct an earlier statement as a mistake: it was never true that the user {O.fact(slot, v)}. "
                f"Make clear it was a misstatement, not a change. {key}")
    if t == "correction":
        return (f"Correct an earlier statement as a mistake: the user said they {O.fact(slot, v)}, but in fact "
                f"the user {O.fact(slot, e['new_value'])} and always did. Make clear it was a misstatement, "
                f"not a change. {key}")
    if t == "evidence_withdrawal":
        return (f"Take back an earlier statement as unreliable: the user is no longer sure it is right that "
                f"they {O.fact(slot, v)} and needs to double-check. Do NOT say it is false and do NOT give any "
                f"replacement. {key}")
    if t == "historical":
        year = e["valid_from"][:4]
        return (f"Recall the past: back around {year} the user {O.fact(slot, v)}. "
                f"Make clear this was years ago and says nothing about now. {key}")
    if t == "hypothetical":
        return (f"Wonder hypothetically what it would be like if the user {O.fact(slot, v)}. "
                f"Make clear it has not happened and may never happen. {key}")
    if t == "third_party":
        return f"Share news about {e['entity']} (not the user): they {O.fact(slot, v)}. {key}"
    raise ValueError(t)


def _chat_json(messages: list, ep: dict, temperature: float) -> dict:
    rec = llm.chat(messages, **ep, temperature=temperature, response_format={"type": "json_object"})
    text = re.sub(r"^```(?:json)?|```$", "", rec["text"].strip()).strip()
    return json.loads(text)


def render(spec: dict, events: list, ep: dict, feedback: str = "", attempt: int = 0) -> list:
    turns = [{"turn": e["turn"], "date": e["time"], "instruction": instruction(e)} for e in events]
    user = json.dumps({"user_name": spec["name"], "style": spec["style"], "turns": turns}, ensure_ascii=False, indent=1)
    if feedback:
        user += f"\n\nA previous draft of these turns was rejected: {feedback}\nFix this. (attempt {attempt})"
    for retry in range(3):
        # A changed suffix gives a new cache key, so a malformed reply is not served again.
        suffix = f"\n(format retry {retry})" if retry else ""
        try:
            out = _chat_json([{"role": "system", "content": RENDER_PROMPT},
                              {"role": "user", "content": user + suffix}], ep, temperature=0.8)
            by_turn = {int(t["turn"]): t for t in out["turns"]}
            return [{"turn": e["turn"], "time": e["time"], "user": by_turn[e["turn"]]["user"],
                     "assistant": by_turn[e["turn"]]["assistant"]} for e in events]
        except (KeyError, TypeError, ValueError) as exc:  # missing turns/fields or broken JSON
            last = exc
    raise ValueError(f"renderer kept returning malformed JSON: {last!r}")


def _mentions(text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase.lower())}", text.lower()) is not None


def check(spec: dict, turns: list) -> dict:
    """Programmatic checks; returns {turn: problem}."""
    events = {e["turn"]: e for e in spec["events"]}
    all_keys = {O.keyword(e["slot"], x) for e in spec["events"] if e["type"] != "filler" for x in own_values(e)}
    problems = {}
    for t in turns:
        e = events[t["turn"]]
        own = set() if e["type"] == "filler" else {O.keyword(e["slot"], x) for x in own_values(e)}
        if own and not _mentions(t["user"], O.keyword(e["slot"], key_value(e))):
            problems[t["turn"]] = f'the user message must contain "{O.keyword(e["slot"], key_value(e))}"'
        leaked = [k for k in all_keys - own if _mentions(t["user"], k) or _mentions(t["assistant"], k)]
        echoed = [k for k in own if _mentions(t["assistant"], k) and not _mentions(t["user"], k)]
        if leaked or echoed:
            problems[t["turn"]] = f"mentions facts that belong to other turns: {sorted(leaked + echoed)}"
    return problems


def _same_value(got, e: dict) -> bool:
    # The annotator may copy only part of the phrase ("dog" for "a dog named Pepper").
    got = str(got or "").strip().lower()
    return any(_mentions(got, O.keyword(e["slot"], v)) or (len(got) > 2 and got in v.lower()) for v in own_values(e))


def verify(spec: dict, turns: list, ep: dict) -> tuple:
    """Independent LLM labelling; returns ({turn: problem}, labels)."""
    system = VERIFY_PROMPT.format(slots=", ".join(O.SLOTS))
    user = "\n".join(f"[{t['turn']}] {t['user']}" for t in turns)
    labels = {int(x["turn"]): x for x in _chat_json(
        [{"role": "system", "content": system}, {"role": "user", "content": user}], ep, temperature=0.0)["labels"]}
    problems = {}
    for e in spec["events"]:
        got = labels.get(e["turn"], {})
        if got.get("label") not in EXPECTED_LABELS[e["type"]]:
            problems[e["turn"]] = f"reads as {got.get('label')!r}, but it should be a {e['type']} turn"
        elif e["type"] != "filler" and (got.get("slot") != e["slot"] or not _same_value(got.get("value"), e)):
            problems[e["turn"]] = f"reads as being about {got.get('slot')}={got.get('value')!r}, expected {e['slot']}"
    return problems, labels


def render_verified(spec: dict, ep: dict, max_repairs: int = 2) -> dict:
    turns = render(spec, spec["events"], ep)
    history = []
    for attempt in range(max_repairs + 1):
        problems = check(spec, turns)
        llm_problems, _ = verify(spec, turns, ep)
        problems = {**llm_problems, **problems}
        history.append(sorted(problems))
        if not problems or attempt == max_repairs:
            break
        events = {e["turn"]: e for e in spec["events"]}
        for turn, problem in sorted(problems.items()):
            new = render(spec, [events[turn]], ep, feedback=problem, attempt=attempt + 1)[0]
            turns = [new if t["turn"] == turn else t for t in turns]
    return {"turns": turns, "unresolved": {str(k): v for k, v in sorted(problems.items())},
            "failed_turns_per_round": history}
