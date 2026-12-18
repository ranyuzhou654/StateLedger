"""Paired cluster resampling and exact label exchanges on matched count data."""
import random
from collections import Counter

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
