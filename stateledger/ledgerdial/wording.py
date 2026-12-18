"""Construct rephrased prompts without changing the writer's history or score references."""
import hashlib
import re
from copy import deepcopy


def parse_form(text: str, templates: dict) -> tuple:
    matches = []
    for uid, template in templates.items():
        pattern = re.escape(template["source"])
        for key in ("date", "stale"):
            pattern = pattern.replace(re.escape("{" + key + "}"), f"(?P<{key}>.+)")
        match = re.fullmatch(pattern, text)
        if match:
            matches.append((uid, match.groupdict()))
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one source template for {text}")
    return matches[0]


def rephrase(dialogues: list, templates: dict, seen: set) -> tuple:
    changed = deepcopy(dialogues)
    info, supported = [], []
    for d in changed:
        for p in d["probes"]:
            uid, fields = parse_form(p["question"], templates)
            template = templates[uid]
            choices = [f for f in template["variants"] if f not in seen]
            if not choices:
                choices = [f for f in template["variants"] if f != template["source"]]
            digest = hashlib.sha256(("wording-v1|" + p["id"]).encode()).hexdigest()
            index = int(digest, 16) % len(choices)
            form = choices[index]
            p["question"] = form.format(**fields)
            info.append(dict(probe=p["id"], template=uid, style=template["variants"].index(form),
                             fresh=int(form not in seen)))
            if "stale" in fields:
                if fields["stale"] not in p["stale"] or fields["stale"] == p["gold"]:
                    raise ValueError("Original presupposition did not contain an outdated value")
                supported.append(dict(probe=p["id"], original=template["source"].format(stale=p["gold"]),
                                      alternative=form.format(stale=p["gold"])))
    return changed, info, supported
