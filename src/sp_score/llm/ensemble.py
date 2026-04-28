"""
Ensemble LLM scorer.

Fires the same structured prompt at up to three models concurrently and takes
the median of numeric sub-scores to reduce single-model hallucination risk.
"""
from __future__ import annotations

import asyncio
import json
import statistics
from typing import Any, Literal

from loguru import logger
from pydantic import BaseModel, Field

from sp_score.factors.quality.grading import GRADE_RANK

Letter = Literal["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "D"]


class SPEnrichmentOutput(BaseModel):
    # CE sub-metrics
    ce_hidden_value_pts: int = 0
    ce_catalyst_clock_pts: int = 0
    ce_restructuring_pts: int = 0
    ce_rationale: str = ""
    # Q sub-metrics
    q_moat_pts: int = 0
    q_capital_allocation_pts: int = 0
    q_rationale: str = ""
    # M sub-metrics
    m_expectations_gap_pts: int = 0
    m_narrative_divergence_pts: int = 0
    m_rationale: str = ""
    # SK sub-metrics
    sk_premortem_pts: int = 0
    sk_rationale: str = ""
    # SPF sub-metrics
    spf_name_similarity_pts: int = 0
    spf_investor_overlap_pts: int = 0
    spf_rationale: str = ""
    # Summaries
    analyst_notes: str = ""
    quality_rationale: str = ""

    @property
    def ce_llm_pts(self) -> int:
        return min(self.ce_hidden_value_pts + self.ce_catalyst_clock_pts + self.ce_restructuring_pts, 9)

    @property
    def q_llm_pts(self) -> int:
        return min(self.q_moat_pts + self.q_capital_allocation_pts, 6)

    @property
    def m_llm_pts(self) -> int:
        return min(self.m_expectations_gap_pts + self.m_narrative_divergence_pts, 10)

    @property
    def sk_llm_pts(self) -> int:
        return min(self.sk_premortem_pts, 4)

    @property
    def spf_llm_pts(self) -> int:
        return min(self.spf_name_similarity_pts + self.spf_investor_overlap_pts, 6)

    @property
    def combined_rationale(self) -> str:
        parts = []
        if self.ce_rationale:
            parts.append(f"CE: {self.ce_rationale}")
        if self.q_rationale:
            parts.append(f"Q: {self.q_rationale}")
        if self.m_rationale:
            parts.append(f"M: {self.m_rationale}")
        if self.sk_rationale:
            parts.append(f"SK: {self.sk_rationale}")
        if self.spf_rationale:
            parts.append(f"SPF: {self.spf_rationale}")
        return " | ".join(parts)
GRADE_ORDER = ["D", "C", "C+", "B-", "B", "B+", "A-", "A", "A+"]
GRADE_IDX = {g: i for i, g in enumerate(GRADE_ORDER)}


class LLMOutput(BaseModel):
    quality_rationale: str
    misunderstanding_rationale: str
    self_knowledge_excluded: bool = False
    exclusion_reasons: list[str] = Field(default_factory=list)
    self_knowledge_note: str = ""
    one_paragraph_summary: str
    final_action: Literal["REJECT", "WATCH", "DEEP_DIVE", "BUY_CANDIDATE"]


async def _call_model(
    router: Any, model_name: str, prompt: str
) -> LLMOutput | Exception:
    try:
        resp = await router.acompletion(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        raw = resp.choices[0].message.content
        data = json.loads(raw)
        return LLMOutput.model_validate(data)
    except Exception as e:
        logger.warning(f"{model_name} failed: {e}")
        return e


def _action_rank(action: str) -> int:
    return {"REJECT": 0, "WATCH": 1, "DEEP_DIVE": 2, "BUY_CANDIDATE": 3}.get(action, 0)


async def ensemble_score(
    router: Any,
    prompt_p1: str,   # anonymized — safe for synth-fast + extractor
    prompt_p0: str,   # real ticker — refiner only
) -> LLMOutput:
    """
    Fire 3 raters concurrently (extractor, synth-fast, longctx).
    If final_action spread > 1 step → debate round using refiner.
    Otherwise → take plurality/median result.
    """
    candidates_raw = await asyncio.gather(
        _call_model(router, "extractor", prompt_p1),
        _call_model(router, "synth-fast", prompt_p1),
        _call_model(router, "longctx", prompt_p1),
        return_exceptions=True,
    )

    candidates = [c for c in candidates_raw if isinstance(c, LLMOutput)]

    if not candidates:
        raise RuntimeError("All three raters failed — cannot produce LLM output")

    if len(candidates) == 1:
        logger.warning("Only one rater succeeded — skipping debate check")
        return candidates[0]

    actions = [c.final_action for c in candidates]
    ranks = [_action_rank(a) for a in actions]
    max_gap = max(ranks) - min(ranks)

    if max_gap > 1:
        logger.info(f"Rater disagreement (gap={max_gap}): {actions} — running debate")
        debate_prompt = (
            f"{prompt_p0}\n\n"
            f"Three analysts produced these assessments:\n"
            + "\n".join(
                f"- {c.final_action}: {c.one_paragraph_summary}" for c in candidates
            )
            + "\n\nReconcile. Be especially strict on QUALITY ≥ B+ gate."
        )
        final_raw = await _call_model(router, "refiner", debate_prompt)
        if isinstance(final_raw, LLMOutput):
            return final_raw
        logger.warning("Refiner debate failed — falling back to plurality")

    # No debate needed (or debate failed) — take plurality action
    action_counts: dict[str, int] = {}
    for a in actions:
        action_counts[a] = action_counts.get(a, 0) + 1
    plurality_action = max(action_counts, key=action_counts.get)  # type: ignore
    best = next(c for c in candidates if c.final_action == plurality_action)

    # Use the summary from the most detailed response (longest one_paragraph_summary)
    best_summary = max(candidates, key=lambda c: len(c.one_paragraph_summary))
    return LLMOutput(
        quality_rationale=best.quality_rationale,
        misunderstanding_rationale=best.misunderstanding_rationale,
        self_knowledge_excluded=best.self_knowledge_excluded,
        exclusion_reasons=best.exclusion_reasons,
        self_knowledge_note=best.self_knowledge_note,
        one_paragraph_summary=best_summary.one_paragraph_summary,
        final_action=plurality_action,
    )
