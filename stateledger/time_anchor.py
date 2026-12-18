"""Optional exact-date handling for a single, unambiguous change in English."""
import re
from datetime import date, timedelta

_CUE = re.compile(
    r"\b(?:(?:on|since|as of|effective)\s+(\d{4}-\d{2}-\d{2})|([1-9]\d{0,2}) (day|week)s? ago)\b",
    re.I,
)
_OTHER = re.compile(
    r"\d|\b(?:about|around|nearly|roughly|almost|approximately|last|over|under|more|less|than|"
    r"before|earlier|after|later|since|ago|within|yesterday|today|tomorrow|next|days?|weeks?|months?|years?|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|may|june|july|"
    r"august|september|october|november|december)\b", re.I,
)


def anchor_single_change(events: list, text: str, reported: str) -> list:
    """Override only the date field. Caller must limit use to messages about one change.

    This is a surface-form heuristic, not a way to infer change dates in general prose.
    Mixed times and estimates are left to the original policy. The frozen writer does not use this.
    """
    if len(events) != 1 or events[0].get("utterance_type") not in ("temporal_update", "late_update"):
        return events
    cue = _CUE.search(text)
    if cue is None or _OTHER.search(text[:cue.start()] + " " + text[cue.end():]):
        return events
    try:
        when = date.fromisoformat(reported)
        iso, count, unit = cue.groups()
        start = date.fromisoformat(iso) if iso else when - timedelta(days=int(count) * (7 if unit.lower() == "week" else 1))
    except (ValueError, OverflowError):
        return events
    if start >= when:
        return events
    return [dict(events[0], effective_date=start.isoformat())]
