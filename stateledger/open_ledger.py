"""Session-level open-schema adapter used in the external transfer experiments."""
import math
import re
from pathlib import Path

PROMPT = (Path(__file__).resolve().parents[1] / "prompts/open_ledger_extract.txt").read_text()


def cosine(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def topic_match(t1: str, t2: str) -> bool:
    if t1 == t2:
        return True
    s1 = {w for w in t1.split("_") if len(w) > 2}
    s2 = {w for w in t2.split("_") if len(w) > 2}
    return bool(s1 and s2 and len(s1 & s2) / min(len(s1), len(s2)) >= 0.67)


def user_turns(sessions: list, dates: list) -> list:
    return [{"session": si, "turn": ti, "date": dt,
             "text": f"[Session {si+1} | {dt}] User: {m['content']}"}
            for si, (session, dt) in enumerate(zip(sessions, dates, strict=True))
            for ti, m in enumerate(session) if m["role"] == "user"]


def extract_message(session: list, si: int, dt: str) -> list:
    text = "\n".join(f"- {m['content']}" for m in session if m["role"] == "user")[:6000]
    return [{"role": "system", "content": PROMPT},
            {"role": "user", "content": f"Session {si+1} (Date: {dt}):\n{text}"}]


def apply_session(ledger: dict, data: dict, si: int, dt: str) -> None:
    for ev in data.get("events") or []:
        if not isinstance(ev, dict):
            continue
        kind = str(ev.get("utterance_type") or "assertion").lower()
        topic = re.sub(r"[^a-z0-9]+", "_", str(ev.get("topic") or "").lower()).strip("_")
        val = str(ev.get("value") or "").strip()
        if not topic or not val or kind in ("hypothetical", "third_party"):
            continue
        # Use the original first compatible topic, retaining arrival order for ties.
        matched = next((k for k in ledger if topic_match(k, topic)), topic)
        versions = ledger.setdefault(matched, [])
        active = [v for v in versions if v["status"] == "active"]
        if kind == "reaffirmation" and active:
            continue
        if kind != "historical":
            for record in active:
                record["status"] = "retracted" if kind == "correction" else "superseded"
        status = "superseded" if kind == "historical" else "active"
        versions.append(dict(value=val, status=status, date=dt, session=si + 1, topic=topic))


def active_facts(ledger: dict) -> list:
    return [dict(text=f"{k}: {v['value']} (updated {v['date']})", session=v["session"] - 1)
            for k, vs in ledger.items() for v in vs if v["status"] == "active"]


def retrieve(rows: list, vectors: list, query: list, k: int, chronological: bool) -> list:
    if len(rows) != len(vectors):
        raise ValueError("Unaligned records and embeddings")
    best = sorted(range(len(rows)), key=lambda i: cosine(query, vectors[i]), reverse=True)[:k]
    return [rows[i] for i in (sorted(best) if chronological else best)]
