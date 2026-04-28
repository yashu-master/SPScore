"""
Shared data schemas and type aliases used across sp_score modules.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Letter = Literal["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "D"]


class PillarGrade(BaseModel):
    grade: Letter
    score_0_to_1: float = Field(ge=0, le=1)
    rationale: str


class QualityPillar(PillarGrade):
    roic: float | None
    gross_profit_to_assets: float | None
    fcf_margin: float | None
    gross_margin: float | None
    revenue_cagr_3y: float | None
    interest_coverage: float | None
    qmj_quality_z: float | None
    peer_group: str


class MisunderstandingPillar(PillarGrade):
    analyst_dispersion: float | None
    short_interest_pct: float | None
    ev_ebitda_vs_peer: float | None
    narrative_gap_score: float | None
    coverage_count: int | None
    insider_cluster_buy: bool
    activist_13d: bool
    change_events_180d: list[str] = []


class SelfKnowledgePillar(PillarGrade):
    excluded: bool
    exclusion_reasons: list[str] = []
    business_complexity: float | None
    archetype_tags: list[str] = []
    pre_mortem: str = ""
    portfolio_correlation_max: float | None = None


class SPScore(BaseModel):
    ticker: str
    cik: int
    as_of: datetime
    quality: QualityPillar
    misunderstanding: MisunderstandingPillar
    self_knowledge: SelfKnowledgePillar
    final_action: Literal["REJECT", "WATCH", "DEEP_DIVE", "BUY_CANDIDATE"]
    final_score_0_to_1: float = Field(ge=0, le=1)
    composite_letter: Letter
    pillar_dispersion: float
    one_paragraph_summary: str
    raw_signals: dict = {}
