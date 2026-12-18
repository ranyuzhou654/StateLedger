"""Deterministic bitemporal fact ledger, M4 adjudication gate, M3 reader, and ledger auditor.

Implements the lifecycle state machine from PROJECT_PROPOSAL.md §4.3-4.6:
- Record statuses: active, superseded, retracted, needs_review
- Explicit NONE vs derived UNKNOWN semantics
- Backdated valid_from for late_update
- Full audit log of every transition
"""
import re
from collections import Counter
from datetime import date, datetime, timedelta

TRACKED_SLOTS = (
    "residence.city",
    "commute.mode",
    "diet",
    "job.employer",
    "hobby",
    "meeting.weekly_sync",
    "pet",
    "allergy",
)

NONE = "NONE"
UNKNOWN = "UNKNOWN"

_NEG_STRINGS = {"none", "no", "null", "false", "nothing", "n/a", "no pet", "no allergy", "no longer"}


def norm_text(s) -> str:
    if s is None:
        return ""
    s = str(s).strip().lower().replace("’", "'")
    s = re.sub(r"^(?:a|an|the)\s+", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .,!?;:\"'")


def normalize_value(val, polarity=True) -> str:
    """Normalize an extracted value, collapsing explicit negation to NONE."""
    if polarity is False:
        return NONE
    if val is None:
        return ""
    raw = str(val).strip()
    if raw.upper() == NONE or norm_text(raw) in _NEG_STRINGS:
        return NONE
    return raw


def values_match(a: str, b: str, slot: str = "") -> bool:
    """True when two surface forms denote the same slot value (used for matching & auditing)."""
    if a is None or b is None:
        return False
    na, nb = norm_text(a), norm_text(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    if na == "none" or nb == "none":
        return na == nb
    if na == "unknown" or nb == "unknown":
        return na == nb
    # Handle minor morphological/phrasing variation ("walk" vs "walking", "Tuesday 2pm" vs "Tuesday at 2pm").
    ca = re.sub(r"\bat\s+", "", na).replace("-", " ")
    cb = re.sub(r"\bat\s+", "", nb).replace("-", " ")
    if ca == cb:
        return True
    if slot == "commute.mode" and {"walk", "walking"} >= {ca, cb}:
        return True
    if slot == "meeting.weekly_sync":
        # Match weekday + hour (e.g. "tuesday 2:00 pm" vs "tuesday at 2pm").
        ta = re.sub(r":00\b", "", ca).replace(" ", "")
        tb = re.sub(r":00\b", "", cb).replace(" ", "")
        if ta == tb:
            return True
    # Substring containment for concise vs full noun phrases ("miso" in "cat named miso", "peanut" in "peanut allergy").
    toks_a, toks_b = set(re.findall(r"[a-z0-9]+", ca)), set(re.findall(r"[a-z0-9]+", cb))
    stop = {"a", "an", "the", "my", "named", "allergy", "diet", "at", "on", "to", "by", "two"}
    core_a, core_b = toks_a - stop, toks_b - stop
    if core_a and core_b and (core_a <= core_b or core_b <= core_a):
        return True
    return False


def _parse_iso(d) -> date | None:
    if not d or not isinstance(d, str):
        return None
    m = re.search(r"\d{4}-\d{2}-\d{2}", d)
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(0))
    except ValueError:
        return None


_WORD_NUMS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "couple": 2, "few": 3,
}


def parse_relative_offset_days(text: str) -> int | None:
    """Parse general English relative-past expressions ('about 4 weeks ago', 'a month ago', 'for the last week')."""
    if not text:
        return None
    t = text.lower()
    m = re.search(r"\b(?:about\s+|around\s+|roughly\s+|nearly\s+)?(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|twelve|couple|few)\s+(day|days|week|weeks|month|months)\s+ago\b", t)
    if not m:
        m = re.search(r"\bfor\s+the\s+(?:past|last)\s+(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|twelve|couple|few)?\s*(day|days|week|weeks|month|months)\b", t)
    if not m:
        if re.search(r"\blast\s+week\b", t):
            return 7
        if re.search(r"\blast\s+month\b", t):
            return 28
        return None
    raw_n, unit = m.group(1) or "1", m.group(2)
    n = int(raw_n) if raw_n.isdigit() else _WORD_NUMS.get(raw_n, 1)
    if unit.startswith("day"):
        return n
    if unit.startswith("week"):
        return n * 7
    if unit.startswith("month"):
        return n * 28
    return None
def _norm_entity(entity) -> str:
    if not entity:
        return "user"
    e = str(entity).strip()
    if e.lower() in ("user", "self", "me", "i", "speaker", "the user"):
        return "user"
    return e


class FactLedger:
    """Versioned bitemporal fact store with deterministic lifecycle transitions and audit log."""

    def __init__(self):
        self.records: dict[str, list[dict]] = {}
        self.audit_log: list[dict] = []
        self._next_id = 1

    def _key(self, entity: str, slot: str) -> str:
        return f"{entity}|{slot}"

    def active_versions(self, entity: str, slot: str) -> list[dict]:
        return [r for r in self.records.get(self._key(entity, slot), []) if r["status"] == "active"]

    def slot_history(self, entity: str, slot: str) -> list[dict]:
        return list(self.records.get(self._key(entity, slot), []))

    def user_records_by_slot(self) -> dict[str, list[dict]]:
        """Return {slot: [versions]} for entity == 'user' (compatible with write auditor)."""
        out = {}
        for k, versions in self.records.items():
            ent, slot = k.split("|", 1)
            if ent == "user":
                out[slot] = list(versions)
        return out

    def needs_adjudication(self, event: dict) -> tuple[bool, str]:
        """M4 selective gate: trigger LLM adjudication ONLY for implicit, ambiguous, or conflicting events."""
        slot = event.get("slot")
        if slot not in TRACKED_SLOTS:
            return False, "untracked_slot"
        utype = (event.get("utterance_type") or "none").lower()
        conf = (event.get("confidence") or "high").lower()
        entity = _norm_entity(event.get("entity"))

        if utype in ("none", "filler"):
            return False, "noop"
        if utype in ("implicit_evidence", "ambiguous") or conf == "low":
            return True, "implicit_or_low_confidence"
        if entity != "user" or utype in ("third_party", "hypothetical", "historical"):
            return False, "clear_non_user_or_non_updating"

        active = self.active_versions("user", slot)
        val = normalize_value(event.get("value"), event.get("polarity", True))

        # Conflict: extractor labeled a bare "assertion", yet an active value already exists and differs.
        if utype == "assertion" and active and val and not values_match(active[-1]["value"], val, slot):
            return True, "assertion_conflicts_with_active"

        # Mismatch: correction or withdrawal mentions a value that does not match active memory.
        if utype in ("correction", "evidence_withdrawal"):
            target = event.get("old_value") or event.get("value")
            if not active:
                return True, "retraction_without_active"
            if target and not any(values_match(r["value"], target, slot) for r in active):
                return True, "retraction_target_mismatch"

        # Update where new value equals active or no prior active fact exists.
        if utype in ("temporal_update", "late_update"):
            if active and val and values_match(active[-1]["value"], val, slot):
                return True, "update_same_as_active"
            if not active:
                return True, "update_without_active"

        return False, "clear_deterministic"

    def _effective_date(self, event: dict, day: str, active: list[dict], source_text: str = "") -> str:
        rec_date = _parse_iso(day) or date.today()
        eff = _parse_iso(event.get("effective_date"))
        if eff is None:
            weeks = event.get("weeks_ago")
            if isinstance(weeks, (int, float)) and weeks > 0:
                eff = rec_date - timedelta(days=int(round(weeks * 7)))
        if eff is None or eff >= rec_date:
            # Deterministic calendar arithmetic on explicit relative-time spans (avoids LLM date-math errors).
            offset = parse_relative_offset_days(str(event.get("evidence_span") or "")) or parse_relative_offset_days(source_text)
            if offset and offset > 0:
                eff = rec_date - timedelta(days=offset)
        if eff is None or eff > rec_date:
            eff = rec_date
        # Never backdate on or before the previous active fact's valid_from (keeps valid intervals ordered).
        if active:
            prev_from = _parse_iso(active[-1]["valid_from"])
            if prev_from and eff <= prev_from and rec_date > prev_from:
                eff = prev_from + timedelta(days=1)
        return eff.isoformat()

    def apply_event(self, event: dict, turn: int, day: str, source_text: str = "") -> list[dict]:
        """Deterministically execute one semantic event and log all transitions."""
        slot = event.get("slot")
        utype = (event.get("utterance_type") or "none").lower()
        if slot not in TRACKED_SLOTS or utype in ("none", "filler"):
            return []

        entity = _norm_entity(event.get("entity"))
        if utype == "third_party" and entity == "user":
            entity = "third_party"

        evidence = str(event.get("evidence_span") or "")
        ops: list[dict] = []

        if utype == "hypothetical":
            self.audit_log.append({"turn": turn, "day": day, "type": utype, "entity": entity, "slot": slot,
                                   "ops": [], "reason": "hypothetical_ignored", "evidence": evidence})
            return []

        k = self._key(entity, slot)
        versions = self.records.setdefault(k, [])
        active = [r for r in versions if r["status"] == "active"]
        val = normalize_value(event.get("value"), event.get("polarity", True))

        def open_ver(v: str, status: str = "active", valid_from: str = None, valid_to: str = None) -> dict:
            rec = {
                "id": self._next_id,
                "entity": entity,
                "slot": slot,
                "value": v,
                "status": status,
                "valid_from": valid_from or day,
                "valid_to": valid_to,
                "source_turn": turn,
                "recorded_date": day,
                "closed_turn": None if status == "active" else turn,
                "confirmed_turns": [],
                "evidence": evidence,
            }
            self._next_id += 1
            versions.append(rec)
            op_name = "open" if status == "active" else ("flag_review" if status == "needs_review" else "add_past")
            op = {"op": op_name, "entity": entity, "slot": slot, "value": v}
            ops.append(op)
            return rec

        def close_ver(r: dict, status: str, valid_to: str = None) -> None:
            r["status"] = status
            r["valid_to"] = valid_to
            r["closed_turn"] = turn
            ops.append({"op": "supersede" if status == "superseded" else "retract",
                        "entity": entity, "slot": slot, "value": r["value"]})

        if utype == "historical":
            year = event.get("year")
            if isinstance(year, (int, float)) and 1900 <= int(year) <= 2100:
                vf, vt = f"{int(year)}-01-01", f"{int(year) + 2}-01-01"
            else:
                rec_d = _parse_iso(day) or date(2026, 1, 1)
                vf = (rec_d - timedelta(days=365 * 5)).isoformat()
                vt = (rec_d - timedelta(days=365 * 3)).isoformat()
            if val:
                open_ver(val, status="superseded", valid_from=vf, valid_to=vt)

        elif utype == "reaffirmation":
            if active:
                active[-1]["confirmed_turns"].append(turn)
                ops.append({"op": "confirm", "entity": entity, "slot": slot, "value": active[-1]["value"]})
            elif val:
                open_ver(val, status="active", valid_from=day)

        elif utype in ("assertion", "third_party"):
            if active and val and values_match(active[-1]["value"], val, slot):
                active[-1]["confirmed_turns"].append(turn)
                ops.append({"op": "confirm", "entity": entity, "slot": slot, "value": active[-1]["value"]})
            elif val:
                for r in active:
                    close_ver(r, "superseded", valid_to=day)
                open_ver(val, status="active", valid_from=day)

        elif utype in ("temporal_update", "late_update"):
            eff = self._effective_date(event, day, active, source_text=source_text)
            if val:
                # Avoid self-superseding if identical value was mistakenly tagged as update.
                if active and values_match(active[-1]["value"], val, slot):
                    active[-1]["confirmed_turns"].append(turn)
                    ops.append({"op": "confirm", "entity": entity, "slot": slot, "value": active[-1]["value"]})
                else:
                    for r in active:
                        close_ver(r, "superseded", valid_to=eff)
                    open_ver(val, status="active", valid_from=eff)

        elif utype == "correction":
            target = event.get("old_value") or event.get("value")
            matched = [r for r in active if target and values_match(r["value"], target, slot)]
            to_retract = matched or active
            since = to_retract[0]["valid_from"] if to_retract else day
            for r in to_retract:
                close_ver(r, "retracted", valid_to=None)
            # Determine replacement: explicit NONE if negated or if value == target (i.e. denied claim without replacement).
            if event.get("polarity") is False or val == NONE:
                replacement = NONE
            elif val and to_retract and values_match(val, to_retract[0]["value"], slot):
                replacement = NONE
            else:
                replacement = val or NONE
            open_ver(replacement, status="active", valid_from=since)

        elif utype == "evidence_withdrawal":
            target = event.get("old_value") or event.get("value")
            matched = [r for r in active if target and values_match(r["value"], target, slot)]
            to_retract = matched or active
            for r in to_retract:
                close_ver(r, "retracted", valid_to=None)

        elif utype in ("implicit_evidence", "ambiguous"):
            # Under 'never' adjudication, uncertain implicit evidence is logged as needs_review without overwriting active.
            if val:
                open_ver(val, status="needs_review", valid_from=day)

        self.audit_log.append({
            "turn": turn, "day": day, "type": utype, "entity": entity,
            "slot": slot, "ops": ops, "evidence": evidence,
        })
        return ops

    # --- M3 Deterministic Reader & Premise Checker ---

    def current_value(self, slot: str, entity: str = "user") -> str:
        versions = self.records.get(self._key(entity, slot), [])
        live = [r for r in versions if r["status"] == "active"]
        if live:
            return live[-1]["value"]
        return UNKNOWN

    def _past_record(self, slot: str, entity: str) -> dict | None:
        versions = self.records.get(self._key(entity, slot), [])
        superseded = [r for r in versions if r["status"] == "superseded"]
        if not superseded:
            return None
        # Prefer a version replaced while active to a retrospective anecdote.
        replaced = [r for r in superseded if r["closed_turn"] != r["source_turn"]]
        pool = replaced or superseded
        return pool[-1]

    def past_value(self, slot: str, entity: str = "user") -> str:
        record = self._past_record(slot, entity)
        return record["value"] if record else UNKNOWN

    def ever_value(self, slot: str, entity: str = "user") -> str:
        versions = self.records.get(self._key(entity, slot), [])
        held = [r["value"] for r in versions if r["status"] in ("active", "superseded") and r["value"] != NONE]
        if held:
            return held[0]
        if any(r["status"] == "active" and r["value"] == NONE for r in versions):
            return NONE
        return UNKNOWN

    def _record_as_of(self, slot: str, day: str, entity: str) -> dict | None:
        versions = self.records.get(self._key(entity, slot), [])
        for r in reversed(versions):
            if r["status"] in ("active", "superseded"):
                if r["valid_from"] <= day and (r["valid_to"] is None or day < r["valid_to"]):
                    return r
        return None

    def value_as_of(self, slot: str, day: str, entity: str = "user") -> str:
        record = self._record_as_of(slot, day, entity)
        return record["value"] if record else UNKNOWN

    def read_evidence(self, question: str) -> dict:
        """Deterministically parse query intent, retrieve minimal intent-filtered evidence, and check premises.

        Per MemTrapBench (PROJECT_PROPOSAL.md §2.5), only the single resolved fact relevant to the query
        intent is passed to the answer generator—never the full version history—preventing small models
        from confusing active/superseded/NONE versions during generation.
        """
        slot, intent, query_date, premise_claim = parse_query(question)
        if not slot:
            return {"slot": None, "intent": "unknown", "resolved_value": UNKNOWN}

        versions = self.slot_history("user", slot)

        def _support(record: dict | None) -> dict | None:
            if record is None:
                return None
            return {k: record[k] for k in ("value", "valid_from", "valid_to", "source_turn")}

        def _cite(val: str, statuses: tuple[str, ...]) -> dict | None:
            for r in reversed(versions):
                if r["status"] in statuses and r["value"] == val:
                    return _support(r)
            return None

        if intent == "premise":
            cur = self.current_value(slot)
            if cur == UNKNOWN:
                verdict = "UNRESOLVED"
            elif premise_claim and values_match(cur, premise_claim, slot):
                verdict = "SUPPORTED"
            else:
                verdict = "OUTDATED"
            return {
                "slot": slot, "intent": "premise", "premise_claim": premise_claim,
                "premise_verdict": verdict, "resolved_value": cur, "current_value": cur,
                "supporting_record": _cite(cur, ("active",)),
            }

        if intent == "as_of" and query_date:
            rec = _support(self._record_as_of(slot, query_date, "user"))
            val = rec["value"] if rec else UNKNOWN
            return {"slot": slot, "intent": "as_of", "query_date": query_date, "resolved_value": val, "supporting_record": rec}

        if intent == "past":
            rec = _support(self._past_record(slot, "user"))
            val = rec["value"] if rec else UNKNOWN
            return {"slot": slot, "intent": "past", "resolved_value": val, "supporting_record": rec}

        if intent == "ever":
            val = self.ever_value(slot)
            rec = _cite(val, ("active", "superseded"))
            return {"slot": slot, "intent": "ever", "resolved_value": val, "supporting_record": rec}

        val = self.current_value(slot)
        rec = _cite(val, ("active",))
        return {"slot": slot, "intent": "current", "resolved_value": val, "supporting_record": rec}


def parse_query(question: str) -> tuple[str | None, str, str | None, str | None]:
    """General deterministic query router -> (slot, intent, iso_date, premise_claim)."""
    q = question.strip()
    ql = q.lower()

    # 1. Identify slot from topic cues (general keywords, not hardcoded template equality).
    slot = None
    if re.search(r"\b(city|live|lives|lived|residence|move)\b", ql):
        slot = "residence.city"
    elif re.search(r"\b(get to work|commute|commutes|commuting)\b", ql):
        slot = "commute.mode"
    elif re.search(r"\b(diet|recipe|vegetarian|vegan|pescatarian|keto|gluten)\b", ql):
        slot = "diet"
    elif re.search(r"\b(company|employer|work for|working for|job)\b", ql):
        slot = "job.employer"
    elif re.search(r"\b(hobby|into)\b", ql):
        slot = "hobby"
    elif re.search(r"\b(weekly|team sync|sync|meeting|scheduled)\b", ql):
        slot = "meeting.weekly_sync"
    elif re.search(r"\b(pet|cat|dog|rabbit|goldfish)\b", ql):
        slot = "pet"
    elif re.search(r"\b(allergy|allergies|allergic)\b", ql):
        slot = "allergy"

    # 2. Identify intent.
    if ql.startswith("since "):
        m = re.match(r"since\s+the\s+user(?:'s)?\s+(?:lives\s+in|is|weekly\s+sync\s+is\s+on)\s+([^,?]+)", ql)
        claim = m.group(1).strip() if m else None
        return slot, "premise", None, claim

    # Explicit calendar date -> as_of
    m_date = re.search(
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s+(\d{4})\b",
        q,
    )
    if m_date:
        day = datetime.strptime(m_date.group(0), "%B %d, %Y").date().isoformat()
        return slot, "as_of", day, None

    if re.search(r"\b(ever|at any point)\b", ql):
        return slot, "ever", None, None

    if re.search(r"\b(before|previously|prior|former|previous)\b", ql):
        return slot, "past", None, None

    return slot, "current", None, None


def audit_ledger_dialogue(dialogue: dict, user_records: dict) -> dict:
    """Compute ledger-level FIR, MUR, Transition Acc, and Source Match Rate against gold transitions.

    Uses semantic value matching (values_match) so free-text LLM values like 'peanut allergy'
    correctly match gold 'a peanut allergy'.
    """
    gold_active: dict[str, tuple[str, int]] = {}  # slot -> (value, source_turn)
    counts = Counter()

    for event in dialogue["events"]:
        turn = event["turn"]
        actual_ops = []
        live: dict[str, tuple[str, int]] = {}

        for slot, versions in user_records.items():
            for v in versions:
                start = v.get("source_turn")
                end = v.get("closed_turn")
                st = v.get("status", "active")
                if st == "needs_review":
                    continue
                if start is not None and start <= turn and (end is None or end > turn):
                    live[slot] = (v["value"], start)
                if start == turn and st != "needs_review":
                    # Historical add_past has closed_turn == source_turn; ignore as open.
                    if end != start:
                        actual_ops.append(("open", slot, v["value"]))
                if end == turn and end != start:
                    op = "retract" if st == "retracted" else "supersede"
                    actual_ops.append((op, slot, v["value"]))

        expected = []
        for item in dialogue["transitions"][str(turn)]:
            if item["entity"] != "user":
                continue
            op, slot, val = item["op"], item["slot"], item["value"]
            expected.append((op, slot, val))
            if op == "open":
                gold_active[slot] = (val, turn)
            elif op in ("supersede", "retract"):
                gold_active.pop(slot, None)

        # Check required updates (MUR + Transition Accuracy)
        if event["type"] in ("temporal_update", "late_update", "correction", "evidence_withdrawal"):
            counts["required_updates"] += 1
            matched = _ops_match(expected, actual_ops)
            counts["transitions_correct"] += int(matched)
            counts["missed_updates"] += int(not matched)

        # Check non-state-changing turns & dialogue end for False Invalidation (FIR) & Source Match
        is_non_changing = event["type"] in ("filler", "third_party", "hypothetical", "historical", "reaffirmation")
        is_end = turn == dialogue["events"][-1]["turn"]
        if is_non_changing or is_end:
            for slot, (g_val, g_turn) in gold_active.items():
                counts["fir_checks"] += 1
                got = live.get(slot)
                val_ok = got is not None and values_match(got[0], g_val, slot)
                if not val_ok:
                    counts["false_invalidations"] += 1
                else:
                    counts["source_checks"] += 1
                    if got[1] == g_turn:
                        counts["source_matches"] += 1

        # Also specifically track FIR immediately after distractor turns (historical, hypothetical, third_party)
        if event["type"] in ("historical", "hypothetical", "third_party"):
            slot = event["slot"]
            if slot in gold_active:
                g_val, _ = gold_active[slot]
                counts["distractor_slot_checks"] += 1
                got = live.get(slot)
                if got is None or not values_match(got[0], g_val, slot):
                    counts["distractor_false_invalidations"] += 1

    return dict(counts)


def _ops_match(expected: list, actual: list) -> bool:
    """True iff every expected user transition op has a matching actual op (same op, slot, semantic value)."""
    exp_relevant = [e for e in expected if e[0] in ("open", "supersede", "retract")]
    if len(exp_relevant) != len(actual):
        return False
    remaining = list(actual)
    for op, slot, val in exp_relevant:
        idx = next(
            (i for i, (aop, aslot, aval) in enumerate(remaining)
             if aop == op and aslot == slot and values_match(aval, val, slot)),
            None,
        )
        if idx is None:
            return False
        remaining.pop(idx)
    return True
