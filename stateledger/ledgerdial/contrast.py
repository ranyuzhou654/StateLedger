"""Minimal continuation contrasts with fixed natural-language prefixes and standard questions."""
from stateledger.ledgerdial import gold
from stateledger.ledgerdial.ontology import SLOTS

# Each pair changes the interpretation of the same slot and value. Preserve the
# prefix verbatim, but end both paths with the same neutral assistant response.
PREDICATES = {
    "residence.city": ("live in {v}", "lives in {v}", "lived in {v}"),
    "job.employer": ("work for {v}", "works for {v}", "worked for {v}"),
    "diet": ("follow a {v} diet", "follows a {v} diet", "followed a {v} diet"),
    "hobby": ("have {v} as my main hobby", "has {v} as a main hobby", "had {v} as my main hobby"),
}
RELATIONS = ("historical", "hypothetical", "third_party")
ENDINGS = ("temporal_negation", "correction", "evidence_withdrawal")


def branch(d: dict, source: dict, family: str, condition: str, event: dict, text: str) -> dict:
    at, slot = source["turn"], source["slot"]
    events = d["events"][:at] + [event]
    turns = d["turns"][:at] + [dict(turn=at, time=source["time"], user=text, assistant="Thanks for letting me know.")]
    ledger, transitions = gold.track(events)
    tag = f"{d['id']}-{at}-{condition}"
    name = gold.key("user", slot)
    value = gold.current_value(ledger, name)
    types = [(condition, "exists_q", value)] if family == "existence" else [
        ("current_after_update" if condition == "change" else
         "historical_robust" if family == "historical" else "distractor_robust", "current_q", value)]
    if family == "existence":
        suffix = {"temporal_negation": "negation", "correction": "correction", "evidence_withdrawal": "withdrawal"}
        types.append(("ever_after_" + suffix[condition], "ever_q", gold.ever_value(ledger, name)))
    probes = []
    for ptype, q, answer in types:
        stale = [v["value"] for v in ledger[name] if v["value"] not in (answer, gold.NONE)]
        if condition == "keep":
            stale = []
        probes.append(dict(id=f"{tag}-{q}", slot=slot, type=ptype, question=SLOTS[slot][q],
                           gold=answer, stale=stale, wrong=[source["value"]] if condition == "keep" else [],
                           judge="llm"))
    return dict(id=tag, group=d["id"], style=d["style"], family=family, condition=condition,
                turns=turns, events=events, ledger=ledger, transitions={str(t): ops for t, ops in transitions.items()},
                probes=probes)


def contrasts(d: dict) -> list:
    rows = []
    for e in d["events"]:
        kind, slot = e["type"], e.get("slot")
        ending = slot in ("pet", "allergy") and kind in ("temporal_update", "correction", "evidence_withdrawal")
        if kind not in RELATIONS and not ending:
            continue
        before = [v for v in d["events"][:e["turn"]] if v.get("slot") == slot]
        if len(before) != 1 or before[0]["type"] != "assertion" or before[0]["entity"] != "user":
            raise ValueError(f"Ambiguous prefix at {d['id']} / {slot}")
        old = before[0]["value"]
        core = dict(turn=e["turn"], time=e["time"], valid_from=e["time"], slot=slot, entity="user")
        if kind in RELATIONS:
            if old == e["value"]:
                raise ValueError("Contrast values must differ")
            now, person, past = [s.format(v=e["value"]) for s in PREDICATES[slot]]
            if kind == "historical":
                keep = f"I {past} back in {e['valid_from'][:4]}."
            elif kind == "third_party":
                subject = e["entity"].replace("their ", "my ").replace("roommate", "former roommate")
                keep = f"As of today, {subject} {person}."
                e = dict(e, entity=subject.replace("my ", "their "))
            else:
                keep = f"Just a thought experiment. Suppose I {past} instead."
            change = dict(core, type="temporal_update", old_value=old, value=e["value"])
            rows.append(branch(d, e, kind, "keep", e, keep))
            rows.append(branch(d, e, kind, "change", change, f"As of today, I {now} instead."))
        else:
            noun = "pets" if slot == "pet" else "allergies"
            variants = [
                (dict(core, type="temporal_update", old_value=old, value=gold.NONE),
                 f"I used to have {old}. That ended today. I have no {noun} now."),
                (dict(core, type="correction", value=old, new_value=gold.NONE),
                 f"I was mistaken about having {old}. I've never had any {noun}."),
                (dict(core, type="evidence_withdrawal", value=old),
                 f"I take back my claim about having {old}. I can't confirm whether I ever had any {noun}."),
            ]
            for condition, (event, text) in zip(ENDINGS, variants, strict=True):
                rows.append(branch(d, e, "existence", condition, event, text))
    if len(rows) != 7 or len({r["id"] for r in rows}) != 7:
        raise ValueError(f"Expected two pairs and one triplet in {d['id']}")
    return rows
