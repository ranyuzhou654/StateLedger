"""Unified memory systems for LedgerDial: B0-B4 baselines, ablations, and StateLedger (M1/M3/M4).

All systems share the exact same interface:
  ingest(turn: int, day: str, user: str, assistant: str)
  answer(question: str) -> str
  usage() -> {"write": ..., "read": ..., "adjudicator": ...}
  export_records() -> dict | None   (for structured ledger-level FIR/MUR auditing)
"""
import json
import math

from stateledger import llm, recovery
from stateledger.ledger import FactLedger, TRACKED_SLOTS, normalize_value, values_match
from stateledger.paths import PROMPTS


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def _cosine(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _fmt_turn(t: dict) -> str:
    return f"[Turn {t['turn']} | {t['time']}]\nUser: {t['user']}\nAssistant: {t['assistant']}"


class BaseMemory:
    def __init__(self, ep: dict):
        self.ep = ep
        self.read_ep = {"max_tokens": 160, "temperature": 0.0, **ep}
        self.write_records: list[dict] = []
        self.read_records: list[dict] = []
        self.adjudicator_records: list[dict] = []
        self.adjudicator_triggers: int = 0
        self.candidate_turns: int = 0

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        raise NotImplementedError

    def answer(self, question: str) -> str:
        raise NotImplementedError

    def answer_all(self, questions: list[str]) -> list[str]:
        return [self.answer(q) for q in questions]

    def export_records(self) -> dict | None:
        return None

    def usage(self) -> dict:
        return {
            "write": llm.sum_usage(self.write_records),
            "read": llm.sum_usage(self.read_records),
            "adjudicator": {
                **llm.sum_usage(self.adjudicator_records),
                "triggers": self.adjudicator_triggers,
                "candidate_turns": self.candidate_turns,
            },
        }


# ---------------------------------------------------------------------------
# B0: Sliding Window (last k turns)
# ---------------------------------------------------------------------------
class WindowMemory(BaseMemory):
    def __init__(self, ep: dict, k: int = 4):
        super().__init__(ep)
        self.k = k
        self.turns: list[dict] = []
        self._ans_prompt = _prompt("baseline_answer.txt")

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        self.turns.append({"turn": turn, "time": day, "user": user, "assistant": assistant})

    def answer(self, question: str) -> str:
        ctx = "\n\n".join(_fmt_turn(t) for t in self.turns[-self.k:])
        rec = llm.chat(
            [{"role": "system", "content": self._ans_prompt},
             {"role": "user", "content": f"Recent conversation turns:\n{ctx}\n\nQuestion: {question}"}],
            **self.read_ep,
        )
        self.read_records.append(rec)
        return rec["text"].strip()


# ---------------------------------------------------------------------------
# B1: Rolling Summary
# ---------------------------------------------------------------------------
class SummaryMemory(BaseMemory):
    def __init__(self, ep: dict):
        super().__init__(ep)
        self.summary = "(No facts yet.)"
        self._sum_prompt = _prompt("baseline_summary.txt")
        self._ans_prompt = _prompt("baseline_answer.txt")

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        msg = f"Previous summary:\n{self.summary}\n\nNew message [Turn {turn} | {day}]:\nUser: {user}"
        rec = llm.chat(
            [{"role": "system", "content": self._sum_prompt}, {"role": "user", "content": msg}],
            **{"max_tokens": 320, "temperature": 0.0, **self.ep},
        )
        self.write_records.append(rec)
        self.summary = rec["text"].strip()

    def answer(self, question: str) -> str:
        rec = llm.chat(
            [{"role": "system", "content": self._ans_prompt},
             {"role": "user", "content": f"User memory summary:\n{self.summary}\n\nQuestion: {question}"}],
            **self.read_ep,
        )
        self.read_records.append(rec)
        return rec["text"].strip()


# ---------------------------------------------------------------------------
# B2: Vector RAG (turn-level embedding retrieval)
# ---------------------------------------------------------------------------
class RagMemory(BaseMemory):
    def __init__(self, ep: dict, embed_ep: dict, top_k: int = 4):
        super().__init__(ep)
        self.embed_ep = embed_ep
        self.top_k = top_k
        self.turns: list[dict] = []
        self._vectors: list[list[float]] | None = None
        self._ans_prompt = _prompt("baseline_answer.txt")

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        self.turns.append({"turn": turn, "time": day, "user": user, "assistant": assistant})
        self._vectors = None

    def _ensure_index(self) -> None:
        if self._vectors is not None or not self.turns:
            return
        texts = [_fmt_turn(t) for t in self.turns]
        rec = llm.embed(texts, **self.embed_ep)
        self.write_records.append(rec)
        self._vectors = rec["vectors"]

    def _answer_with_vec(self, question: str, q_vec: list) -> str:
        scored = sorted(
            ((_cosine(q_vec, v), i, t) for i, (v, t) in enumerate(zip(self._vectors or [], self.turns))),
            key=lambda x: x[0], reverse=True,
        )[:self.top_k]
        # Present retrieved turns in chronological order so the reader sees dates clearly.
        chosen = [t for _, _, t in sorted(scored, key=lambda x: x[1])]
        ctx = "\n\n".join(_fmt_turn(t) for t in chosen)
        rec = llm.chat(
            [{"role": "system", "content": self._ans_prompt},
             {"role": "user", "content": f"Retrieved conversation turns:\n{ctx}\n\nQuestion: {question}"}],
            **self.read_ep,
        )
        self.read_records.append(rec)
        return rec["text"].strip()

    def answer(self, question: str) -> str:
        self._ensure_index()
        q_rec = llm.embed([question], **self.embed_ep)
        self.read_records.append(q_rec)
        return self._answer_with_vec(question, q_rec["vectors"][0])

    def answer_all(self, questions: list[str]) -> list[str]:
        if not questions:
            return []
        self._ensure_index()
        q_rec = llm.embed(questions, **self.embed_ep)
        self.read_records.append(q_rec)
        return [self._answer_with_vec(q, v) for q, v in zip(questions, q_rec["vectors"])]


# ---------------------------------------------------------------------------
# B4: Full Context Reference
# ---------------------------------------------------------------------------
class FullContextMemory(BaseMemory):
    def __init__(self, ep: dict):
        super().__init__(ep)
        self.turns: list[dict] = []
        self._ans_prompt = _prompt("baseline_answer.txt")

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        self.turns.append({"turn": turn, "time": day, "user": user, "assistant": assistant})

    def answer(self, question: str) -> str:
        ctx = "\n\n".join(_fmt_turn(t) for t in self.turns)
        rec = llm.chat(
            [{"role": "system", "content": self._ans_prompt},
             {"role": "user", "content": f"Full conversation transcript:\n{ctx}\n\nQuestion: {question}"}],
            **self.read_ep,
        )
        self.read_records.append(rec)
        return rec["text"].strip()


# ---------------------------------------------------------------------------
# B3: LLM Free-Update (Mem0-style ADD/UPDATE/DELETE/NOOP, -Semantics ablation)
# ---------------------------------------------------------------------------
class FreeUpdateMemory(BaseMemory):
    """Same 8-slot schema & backbone as StateLedger, but LLM freely chooses ADD/UPDATE/DELETE/NOOP."""

    def __init__(self, ep: dict):
        super().__init__(ep)
        self.records: dict[str, list[dict]] = {}
        self._write_prompt = _prompt("b3_free_update.txt")
        self._ans_prompt = _prompt("baseline_answer.txt")

    def _current_snapshot(self) -> dict:
        snap = {}
        for slot, versions in self.records.items():
            active = [v["value"] for v in versions if v["status"] == "active"]
            if active:
                snap[slot] = active[-1]
        return snap

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        payload = json.dumps({
            "turn": turn, "date": day, "user_message": user,
            "current_memory": self._current_snapshot(),
        }, ensure_ascii=False)
        data, recs = llm.chat_json(
            [{"role": "system", "content": self._write_prompt}, {"role": "user", "content": payload}],
            self.ep, temperature=0.0, max_tokens=384,
        )
        self.write_records.extend(recs)
        for op in data.get("ops") or []:
            if not isinstance(op, dict):
                continue
            action = str(op.get("action") or "NOOP").upper()
            slot = op.get("slot")
            if slot not in TRACKED_SLOTS or action == "NOOP":
                continue
            versions = self.records.setdefault(slot, [])
            active = [r for r in versions if r["status"] == "active"]
            val = normalize_value(op.get("value"), True)
            if action == "DELETE":
                for r in active:
                    r.update(status="retracted", closed_turn=turn)
            elif action in ("ADD", "UPDATE") and val:
                if active and values_match(active[-1]["value"], val, slot):
                    continue
                for r in active:
                    r.update(status="superseded", valid_to=day, closed_turn=turn)
                versions.append({
                    "value": val, "status": "active", "valid_from": day, "valid_to": None,
                    "source_turn": turn, "recorded_date": day, "closed_turn": None,
                })

    def export_records(self) -> dict:
        return {slot: list(vs) for slot, vs in self.records.items()}

    def answer(self, question: str) -> str:
        # Expose active + superseded facts (standard structured memory dump; deleted/retracted are gone as in Mem0).
        mem_view = {}
        for slot, versions in self.records.items():
            kept = [
                {k: v[k] for k in ("value", "status", "valid_from", "valid_to")}
                for v in versions if v["status"] != "retracted"
            ]
            if kept:
                mem_view[slot] = kept
        rec = llm.chat(
            [{"role": "system", "content": self._ans_prompt},
             {"role": "user", "content": f"Stored user memory:\n{json.dumps(mem_view, ensure_ascii=False, indent=1)}\n\nQuestion: {question}"}],
            **self.read_ep,
        )
        self.read_records.append(rec)
        return rec["text"].strip()


# ---------------------------------------------------------------------------
# StateLedger (M1 Semantic Extractor + M4 Adjudication Gate + Det Executor + M3 Reader)
# ---------------------------------------------------------------------------
class StateLedgerMemory(BaseMemory):
    """Use one M4 review policy, or try empty-turn recovery without M4."""

    def __init__(self, ep: dict, adjudicate: str = "selective"):
        super().__init__(ep)
        if adjudicate not in ("never", "selective", "always", "recover", "recover_names"):
            raise ValueError(f"Unknown adjudicate mode: {adjudicate}")
        self.adjudicate_mode = adjudicate
        self.recover_empty = adjudicate in ("recover", "recover_names")
        self.ledger = FactLedger()
        self._extract_prompt = _prompt("sl_extract.txt")
        self._adj_prompt = _prompt("sl_adjudicate.txt")
        self._ans_prompt = _prompt("sl_answer.txt")

    def _extract(self, turn: int, day: str, user: str) -> list[dict]:
        payload = json.dumps({"turn": turn, "date": day, "user_message": user}, ensure_ascii=False)
        data, recs = llm.chat_json(
            [{"role": "system", "content": self._extract_prompt}, {"role": "user", "content": payload}],
            self.ep, temperature=0.0, max_tokens=512,
            empty_on_invalid=self.recover_empty,
        )
        self.write_records.extend(recs)
        events = data.get("events") or []
        return [e for e in events if isinstance(e, dict) and e.get("slot") in TRACKED_SLOTS]

    def _adjudicate(self, turn: int, day: str, user: str, event: dict) -> dict | None:
        slot = event["slot"]
        existing = [
            {k: r[k] for k in ("value", "status", "valid_from", "valid_to", "source_turn", "recorded_date")}
            for r in self.ledger.slot_history("user", slot)
        ]
        payload = json.dumps({
            "turn": turn, "date": day, "user_message": user,
            "candidate_event": event, "existing_user_versions": existing,
        }, ensure_ascii=False)
        data, recs = llm.chat_json(
            [{"role": "system", "content": self._adj_prompt}, {"role": "user", "content": payload}],
            self.ep, temperature=0.0, max_tokens=512,
        )
        self.write_records.extend(recs)
        self.adjudicator_records.extend(recs)
        self.adjudicator_triggers += 1
        if not data.get("should_apply", True):
            return None
        resolved = data.get("event")
        return resolved if isinstance(resolved, dict) else event

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        events = self._extract(turn, day, user)
        if not events and self.recover_empty:
            response, records = llm.chat_json(recovery.messages(user), self.ep, temperature=0.0,
                                              max_tokens=recovery.LIMIT, empty_on_invalid=True)
            self.write_records.extend(records)
            event, _ = recovery.proposal(self.ledger, user, response)
            if event and (self.adjudicate_mode != "recover_names" or event["slot"] in recovery.PROPER_NAMES):
                events = [event]
        if not events:
            return
        self.candidate_turns += 1
        # All gate decisions and prompts see the pre-turn snapshot, as in the batch runner.
        direct, reviewed = [], []
        for event in events:
            should_review = self.adjudicate_mode == "always" or (
                self.adjudicate_mode == "selective" and self.ledger.needs_adjudication(event)[0]
            )
            if should_review:
                resolved = self._adjudicate(turn, day, user, event)
                if resolved is not None:
                    reviewed.append(resolved)
            else:
                direct.append(event)
        for event in direct + reviewed:
            self.ledger.apply_event(event, turn, day, source_text=user)

    def export_records(self) -> dict:
        return self.ledger.user_records_by_slot()

    def answer(self, question: str) -> str:
        ev = self.ledger.read_evidence(question)
        payload = json.dumps({"question": question, "ledger_evidence": ev}, ensure_ascii=False, indent=1)
        rec = llm.chat(
            [{"role": "system", "content": self._ans_prompt}, {"role": "user", "content": payload}],
            **self.read_ep,
        )
        self.read_records.append(rec)
        return rec["text"].strip()


# ---------------------------------------------------------------------------
# Ablation (-DetExec): Same M1 Extractor, LLM directly mutates version list
# ---------------------------------------------------------------------------
class AblationNoDetMemory(BaseMemory):
    """Ablation removing deterministic transition execution: LLM applies the typed event directly."""

    def __init__(self, ep: dict):
        super().__init__(ep)
        self.records: dict[str, list[dict]] = {}
        self._extract_prompt = _prompt("sl_extract.txt")
        self._update_prompt = _prompt("ablation_no_det.txt")
        self._ans_prompt = _prompt("baseline_answer.txt")

    def ingest(self, turn: int, day: str, user: str, assistant: str) -> None:
        # Reuse the same model input as the ledger variant.
        payload = json.dumps({"turn": turn, "date": day, "user_message": user}, ensure_ascii=False)
        data, recs = llm.chat_json(
            [{"role": "system", "content": self._extract_prompt}, {"role": "user", "content": payload}],
            self.ep, temperature=0.0, max_tokens=512,
        )
        self.write_records.extend(recs)
        events = [e for e in (data.get("events") or []) if isinstance(e, dict) and e.get("slot") in TRACKED_SLOTS]
        # Multiple proposals for the same slot must share one pre-turn snapshot.
        before = self.records.copy()
        for event in events:
            slot = event["slot"]
            existing = before.get(slot, [])
            upd_payload = json.dumps({
                "turn": turn, "date": day, "slot": slot,
                "existing_records": existing, "extracted_event": event,
            }, ensure_ascii=False)
            out, urecs = llm.chat_json(
                [{"role": "system", "content": self._update_prompt}, {"role": "user", "content": upd_payload}],
                self.ep, temperature=0.0, max_tokens=512,
            )
            self.write_records.extend(urecs)
            new_recs = out.get("records")
            if isinstance(new_recs, list):
                cleaned = []
                for r in new_recs:
                    if isinstance(r, dict) and "value" in r:
                        cleaned.append({
                            "value": normalize_value(r.get("value"), True) or str(r.get("value")),
                            "status": str(r.get("status") or "active").lower(),
                            "valid_from": str(r.get("valid_from") or day),
                            "valid_to": r.get("valid_to"),
                            "source_turn": int(r["source_turn"]) if r.get("source_turn") is not None else turn,
                            "closed_turn": int(r["closed_turn"]) if r.get("closed_turn") is not None else None,
                        })
                self.records[slot] = cleaned

    def export_records(self) -> dict:
        return {slot: list(vs) for slot, vs in self.records.items()}

    def answer(self, question: str) -> str:
        rec = llm.chat(
            [{"role": "system", "content": self._ans_prompt},
             {"role": "user", "content": f"Stored user memory:\n{json.dumps(self.records, ensure_ascii=False, indent=1)}\n\nQuestion: {question}"}],
            **self.read_ep,
        )
        self.read_records.append(rec)
        return rec["text"].strip()


def build_memory(method: str, ep: dict, embed_ep: dict = None) -> BaseMemory:
    if method == "window":
        return WindowMemory(ep, k=4)
    if method == "summary":
        return SummaryMemory(ep)
    if method == "rag":
        if not embed_ep:
            raise ValueError("rag requires embed_ep")
        return RagMemory(ep, embed_ep, top_k=4)
    if method == "llm_free":
        return FreeUpdateMemory(ep)
    if method == "ablation_no_det":
        return AblationNoDetMemory(ep)
    if method == "stateledger":
        return StateLedgerMemory(ep, adjudicate="selective")
    if method == "stateledger_never":
        return StateLedgerMemory(ep, adjudicate="never")
    if method == "stateledger_always":
        return StateLedgerMemory(ep, adjudicate="always")
    if method == "stateledger_recover":
        return StateLedgerMemory(ep, adjudicate="recover")
    if method == "stateledger_recover_names":
        return StateLedgerMemory(ep, adjudicate="recover_names")
    if method == "full_context":
        return FullContextMemory(ep)
    raise ValueError(f"Unknown method: {method}")
