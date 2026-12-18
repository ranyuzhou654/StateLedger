"""Linguistic robustness of the frozen text router. No memory state or answer generation is required."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from stateledger import llm
from stateledger.ledger import parse_query
from stateledger.ledgerdial.ontology import SLOTS

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "data/ledgerdial/query_variants.json"
INTENTS = {"current_q": "current", "exists_q": "current", "ever_q": "ever",
           "past_q": "past", "as_of_q": "as_of", "premise_q": "premise"}
STYLES = ("neutral", "conversational", "concise", "formal")


def originals() -> dict:
    rows = [(s, k, t) for s, fields in SLOTS.items() for k, t in fields.items() if k in INTENTS]
    return {f"q{i:02}": dict(slot=s, intent=INTENTS[k], source=t) for i, (s, k, t) in enumerate(rows)}


def validate(questions: dict, variants: list) -> dict:
    grouped = {item["id"]: item["variants"] for item in variants}
    if set(grouped) != set(questions) or len(grouped) != len(variants):
        raise ValueError("Template IDs changed or repeated")
    out = {}
    for uid, template in questions.items():
        holes = sorted(re.findall(r"{[^}]*}", template["source"]))
        texts = grouped[uid]
        if len(texts) != len(STYLES) or len(set(texts)) != len(texts):
            raise ValueError(f"Missing or duplicate alternatives for {uid}")
        if any(not s.strip() or sorted(re.findall(r"{[^}]*}", s)) != holes for s in texts):
            raise ValueError(f"Inconsistent placeholders in {uid}")
        out[uid] = dict(template, variants=texts)
    return out


def render(out: Path, path: Path, repeat: bool) -> None:
    if path.exists():
        raise FileExistsError("Re-use the saved alternatives by omitting --generate")
    prompt = (ROOT / "prompts/paraphrase_questions.txt").read_text()
    questions = originals()
    items = [{"id": key, "question": t["source"]} for key, t in questions.items()]
    ep = llm.endpoint("GENERATOR")
    msgs = [{"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps({"items": items}, ensure_ascii=False)}]
    temperature = 0.85 if repeat else 0.0
    result, usage = llm.chat_json(msgs, ep, temperature=temperature, max_tokens=6144)
    config = dict(model=ep["model"], temperature=temperature, input=items,
                  prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(), usage=llm.sum_usage(usage))
    name = "query_generation_repeat.json" if repeat else "query_generation.json"
    (out / name).write_text(json.dumps(config, indent=2) + "\n")
    rows = validate(questions, result["items"])
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")


def routing(question: str, slot: str, intent: str, prediction: tuple = None) -> Counter:
    s, kind, day, _ = parse_query(question) if prediction is None else prediction
    slot_ok = s == slot
    intent_ok = kind == intent
    date_ok = day == ("2026-03-12" if intent == "as_of" else None)
    return Counter(n=1, slot=int(slot_ok), intent=int(intent_ok), joint=int(slot_ok and intent_ok and date_ok),
                   date_fail=int(not date_ok), unrecognized=int(s is None))


def nearest(templates: dict) -> tuple:
    """Compare against the nearest of the original forms. No variant is a retrieval prototype."""
    anchors = [q["source"].format(date="January 1, 2020", stale=SLOTS[q["slot"]]["values"][-1])
               for q in templates.values()]
    queries = [form.format(date="March 12, 2026", stale=SLOTS[item["slot"]]["values"][0])
               for item in templates.values() for form in [item["source"], *item["variants"]]]
    model = "BAAI/bge-m3"
    store = llm.embed(anchors, model=model)
    query = llm.embed(queries, model=model)
    predictions = {}
    for question, vector in zip(queries, query["vectors"], strict=True):
        # Local BGE-M3 vectors are L2-normalized before caching.
        scores = [sum(x * y for x, y in zip(vector, anchor, strict=True)) for anchor in store["vectors"]]
        item = list(templates.values())[scores.index(max(scores))]
        date = parse_query(question)[2] if item["intent"] == "as_of" else None
        predictions[question] = (item["slot"], item["intent"], date, None)
    return predictions, dict(model=model, anchors=anchors, write=llm.sum_usage([store]), read=llm.sum_usage([query]))


def combine(question: str, retrieved: tuple) -> tuple:
    """Keep explicit rule cues. Fill a missing slot and refine the default present intent."""
    slot, kind, day, claim = parse_query(question)
    slot = slot or retrieved[0]
    if kind == "current" and slot == retrieved[0] and retrieved[1] != "as_of":
        kind = retrieved[1]
    return slot, kind, day, claim


def evaluate(templates: dict, predictions: dict = None, seen: set = None) -> dict:
    grouped, types, failures = defaultdict(Counter), defaultdict(Counter), []
    unique = set()
    for uid, item in templates.items():
        slot, intent = item["slot"], item["intent"]
        param = dict(date="March 12, 2026", stale=SLOTS[slot]["values"][0])
        text = item["source"].format(**param)
        grouped["original"].update(routing(text, slot, intent, predictions[text] if predictions else None))
        for style, form in zip(STYLES, item["variants"], strict=True):
            wording = form.format(**param)
            unique.add(wording)
            prediction = predictions[wording] if predictions else parse_query(wording)
            result = routing(wording, slot, intent, prediction)
            grouped[style].update(result)
            grouped["all_variants"].update(result)
            if text != wording:
                grouped["changed_wording"].update(result)
            if seen is not None and form not in seen:
                grouped["new_wording"].update(result)
            types[intent].update(result)
            if not result["joint"]:
                failures.append(dict(template=uid, style=style, question=wording, prediction=prediction))
    return dict(groups=grouped, by_intent=types, distinct=len(unique), failures=failures)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--nearest", action="store_true", help="Exploratory retrieval-only intent diagnostic")
    parser.add_argument("--repeat", action="store_true", help="Use a second paraphrase draw at temperature 0.85")
    args = parser.parse_args()
    out = ROOT / "results/final_analysis"
    out.mkdir(parents=True, exist_ok=True)
    path = TEMPLATES.with_stem("query_variants_repeat") if args.repeat else TEMPLATES
    if args.generate:
        render(out, path, args.repeat)
        return
    rows = json.loads(path.read_text())
    if rows != validate(originals(), [dict(id=uid, variants=item["variants"]) for uid, item in rows.items()]):
        raise ValueError("Template metadata is inconsistent")
    prediction, metadata = nearest(rows) if args.nearest else (None, {})
    seen = {f for q in json.loads(TEMPLATES.read_text()).values() for f in [q["source"], *q["variants"]]}
    result = evaluate(rows, prediction, seen if args.repeat else None)
    if args.nearest:
        fused = {q: combine(q, match) for q, match in prediction.items()}
        result["combined"] = evaluate(rows, fused, seen if args.repeat else None)
    result["metadata"] = metadata
    print(result["groups"], result["by_intent"])
    name = "routing_nearest" if args.nearest else "routing"
    filename = name + ("_repeat" if args.repeat else "") + ".json"
    (out / filename).write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
