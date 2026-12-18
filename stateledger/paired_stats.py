"""Paired cluster resampling and exact label exchanges on matched count data."""
import random
from collections import Counter, defaultdict

import numpy as np


def exact_flip(deltas: list) -> float:
    """Two-sided test under exchangeability of paired method labels within each dialogue."""
    mass = Counter({0: 1})
    for x in deltas:
        if x:
            new = Counter()
            for current, ways in mass.items():
                new[current + x] += ways
                new[current - x] += ways
            mass = new
    observed = abs(sum(deltas))
    return sum(n for k, n in mass.items() if abs(k) >= observed) / sum(mass.values())


def resamples(n: int, draws: int = 10000) -> np.ndarray:
    rng = random.Random(0)
    return np.array([rng.choices(range(n), k=n) for _ in range(draws)])


def estimate(num: list, den: list, idx: np.ndarray) -> dict:
    if len(num) != len(den) or not sum(den):
        raise ValueError("Metric needs an aligned, nonempty denominator")
    n = np.asarray(num)[idx].sum(axis=1)
    d = np.asarray(den)[idx].sum(axis=1)
    values = np.sort(n[d > 0] * 100.0 / d[d > 0])
    return dict(num=sum(num), den=sum(den), pct=round(100 * sum(num) / sum(den), 3),
                ci=[round(float(values[int(len(values) * q)]), 3) for q in (.025, .975)])


def comparisons(rows: list, methods: list, base: str, population: set = None) -> dict:
    scores = defaultdict(Counter)
    # A conditional endpoint can have zero eligible probes in some sampled histories.
    if population is not None:
        if any(row["group"] not in population for row in rows):
            raise ValueError("Group outside the sampling frame")
        scores.update({g: Counter() for g in population})
    for row in rows:
        g = scores[row["group"]]
        g["n"] += 1
        for m in methods:
            g[m] += int(row[m])
    clusters = [scores[k] for k in sorted(scores)]
    idx = resamples(len(clusters))
    d = [g["n"] for g in clusters]
    out = dict(n=len(rows), groups=len(clusters), methods={}, against=base, deltas={})
    for m in methods:
        out["methods"][m] = estimate([g[m] for g in clusters], d, idx)
        if m != base:
            delta = [g[m] - g[base] for g in clusters]
            out["deltas"][m] = dict(**estimate(delta, d, idx), p_flip=exact_flip(delta),
                                     gained=sum(r[m] > r[base] for r in rows),
                                     lost=sum(r[m] < r[base] for r in rows))
    return out
