"""
Misunderstanding factor computation: quantitative signals that proxy for market mispricing.

Signals: short interest %, analyst EPS dispersion, low analyst coverage, EV/EBITDA discount,
insider cluster buying, activist 13-D presence, and 8-K change events (180d).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from sp_score.factors.quality.grading import (
    boost_grade,
    grade_from_percentile,
    peer_z,
    percentile_rank,
    winsorise,
)


@dataclass
class MisunderstandingSignals:
    ticker: str
    peer_group: str
    short_interest_pct: float | None = None   # fraction of float (e.g. 0.12 = 12%)
    analyst_dispersion: float | None = None   # (eps_high - eps_low) / |eps_avg|
    coverage_count: int | None = None         # number of analyst estimates
    ev_ebitda: float | None = None            # EV / EBIT proxy
    insider_cluster_buy: bool = False
    activist_13d: bool = False
    change_events_180d: list[str] = field(default_factory=list)


# (signal_field, higher_is_more_misunderstood)
_M_METRICS: list[tuple[str, bool]] = [
    ("short_interest_pct", True),
    ("analyst_dispersion", True),
    ("ev_ebitda", False),           # cheaper vs peers = more misunderstood
]


def _inv_coverage(count: int | None) -> float | None:
    """Transform coverage_count so that lower coverage → higher score."""
    if count is None or count <= 0:
        return None
    return 1.0 / count


def compute_misunderstanding_scores(
    all_signals: list[MisunderstandingSignals],
) -> list[dict]:
    """
    Peer-z score misunderstanding signals, grade from universe percentile,
    then apply change-event / activist / insider boost (+1 grade step).
    """
    # Augment each record with the transformed inverse-coverage metric
    augmented = [
        {
            **s.__dict__,
            "inv_coverage": _inv_coverage(s.coverage_count),
        }
        for s in all_signals
    ]

    metrics_with_inv: list[tuple[str, bool]] = _M_METRICS + [("inv_coverage", True)]

    scored: list[dict] = []
    for row in augmented:
        pg = row["peer_group"]
        peers = [r for r in augmented if r["peer_group"] == pg]
        # Fall back to full universe when peer group is too small for z-scoring
        if len(peers) < 5:
            peers = augmented

        z_parts: list[float] = []
        for field_name, higher_better in metrics_with_inv:
            val = row[field_name]
            if val is None or (isinstance(val, float) and math.isnan(val)):
                continue
            peer_vals = [
                p[field_name]
                for p in peers
                if p[field_name] is not None
                and not (isinstance(p[field_name], float) and math.isnan(p[field_name]))
            ]
            z = peer_z(float(val), [float(v) for v in peer_vals])
            if not math.isnan(z):
                z_parts.append(z if higher_better else -z)

        composite_z = (
            winsorise(sum(z_parts) / len(z_parts)) if z_parts else float("nan")
        )
        scored.append({**row, "misunderstanding_z": composite_z})

    # Grade vs full screened universe
    all_z = [
        r["misunderstanding_z"]
        for r in scored
        if not math.isnan(r["misunderstanding_z"])
    ]
    result: list[dict] = []
    for row in scored:
        z = row["misunderstanding_z"]
        p = percentile_rank(z, all_z) if not math.isnan(z) else float("nan")
        base_grade = grade_from_percentile(p)

        # Boost: change event, activist 13D, or insider cluster all trigger +1 step
        has_boost = (
            bool(row["change_events_180d"])
            or row["activist_13d"]
            or row["insider_cluster_buy"]
        )
        final_grade = boost_grade(base_grade) if has_boost else base_grade

        result.append(
            {
                **row,
                "misunderstanding_grade": final_grade,
                "misunderstanding_score_0_to_1": p if not math.isnan(p) else 0.0,
            }
        )
    return result
