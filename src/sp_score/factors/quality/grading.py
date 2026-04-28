"""
Quality grade assignment: converts raw factor values to peer-relative z-scores and letter grades.

z-scores require a peer group of ≥ 5 tickers; single-ticker runs produce null z-scores
and fall back to absolute thresholds in scoring.py.
"""
from __future__ import annotations

import math
import statistics
from typing import Sequence

# Cumulative percentile cuts: percentile >= cut → grade
GRADE_PERCENTILES: list[tuple[str, float]] = [
    ("A+", 0.95),
    ("A", 0.90),
    ("A-", 0.80),
    ("B+", 0.65),
    ("B", 0.50),
    ("B-", 0.35),
    ("C+", 0.20),
    ("C", 0.10),
    ("D", 0.00),
]

# D=0, C=1, C+=2, ... A+=8
GRADE_RANK: dict[str, int] = {
    g: i for i, (g, _) in enumerate(reversed(GRADE_PERCENTILES))
}


def percentile_rank(x: float, universe: Sequence[float]) -> float:
    """Fraction of universe values strictly below x."""
    xs = [v for v in universe if not math.isnan(v)]
    if not xs:
        return float("nan")
    return sum(1 for v in xs if v < x) / len(xs)


def grade_from_percentile(p: float) -> str:
    if math.isnan(p):
        return "D"
    for g, cut in GRADE_PERCENTILES:
        if p >= cut:
            return g
    return "D"


def peer_z(value: float, peers: Sequence[float]) -> float:
    """Z-score of value within peers. Returns nan if fewer than 5 valid peers."""
    if math.isnan(value):
        return float("nan")
    xs = [v for v in peers if not math.isnan(v)]
    if len(xs) < 5:
        return float("nan")
    m = statistics.mean(xs)
    s = statistics.pstdev(xs) or 1.0
    return (value - m) / s


def winsorise(z: float, cap: float = 3.0) -> float:
    if math.isnan(z):
        return z
    return max(min(z, cap), -cap)


def boost_grade(g: str, steps: int = 1) -> str:
    """Boost a letter grade by `steps` positions (capped at A+)."""
    rank = GRADE_RANK[g]
    new_rank = min(rank + steps, GRADE_RANK["A+"])
    return list(GRADE_RANK.keys())[list(GRADE_RANK.values()).index(new_rank)]
