"""Turn STALE judge verdicts into the paper's Type x Dimension accuracy table."""
DIM_NAMES = {"dim1": "SR", "dim2": "PR", "dim3": "IPA"}


def accuracy_table(details: list, uid_type: dict) -> dict:
    """details: the 'details' list from the official judge output.

    Overall is the mean of the six Type x Dimension cells, as in the paper.
    """
    counts = {}
    for d in details:
        t = uid_type[d["uid"]]
        for dim, name in DIM_NAMES.items():
            ok = bool(d["evaluation"].get(f"{dim}_eval", {}).get("pass", False))
            c = counts.setdefault(f"{t} {name}", [0, 0])
            c[0] += ok
            c[1] += 1
    table = {cell: round(100 * k / n, 1) for cell, (k, n) in sorted(counts.items())}
    table["Overall"] = round(sum(table.values()) / len(table), 1) if table else 0.0
    table["n_items"] = len(details)
    return table


def item_passes(details: list) -> dict:
    """uid -> [dim1, dim2, dim3] pass booleans."""
    return {d["uid"]: [bool(d["evaluation"].get(f"{dim}_eval", {}).get("pass", False)) for dim in DIM_NAMES]
            for d in details}


def bootstrap_diff(a: dict, b: dict, n: int = 10000, seed: int = 0) -> tuple:
    """95% CI of mean accuracy difference (b - a) over shared uids, resampling items.

    Resampling whole items keeps the three probes of one history together, since they
    share the same memory state and are not independent.
    """
    import random
    uids = sorted(set(a) & set(b))
    diffs = [sum(b[u]) / 3 - sum(a[u]) / 3 for u in uids]
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(diffs) for _ in uids) / len(uids) for _ in range(n))
    return 100 * sum(diffs) / len(uids), 100 * means[int(0.025 * n)], 100 * means[int(0.975 * n)]


def to_markdown(rows: dict) -> str:
    """rows: {method_name: table}. Columns follow the paper's order."""
    cols = ["T1 SR", "T1 PR", "T1 IPA", "T2 SR", "T2 PR", "T2 IPA", "Overall", "n_items"]
    lines = ["| Method | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for name, table in rows.items():
        lines.append(f"| {name} | " + " | ".join(str(table.get(c, "-")) for c in cols) + " |")
    return "\n".join(lines)
