from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sp_score.llm.ensemble import (
    LLMOutput,
    _action_rank,
    _call_model,
    ensemble_score,
)
from sp_score.llm.prompts import anonymize_ticker, build_scoring_prompt


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_output(action: str = "WATCH") -> LLMOutput:
    return LLMOutput(
        quality_rationale="Strong ROIC vs peers driven by asset-light model.",
        misunderstanding_rationale="Low analyst coverage creates pricing gap.",
        self_knowledge_excluded=False,
        exclusion_reasons=[],
        self_knowledge_note="Simple recurring revenue model, low complexity.",
        one_paragraph_summary="Quality business with identifiable catalyst.",
        final_action=action,
    )


def _mock_router(outputs: list[LLMOutput | Exception]) -> MagicMock:
    router = MagicMock()
    side_effects = []
    for o in outputs:
        if isinstance(o, Exception):
            side_effects.append(o)
        else:
            mock_resp = MagicMock()
            mock_resp.choices[0].message.content = o.model_dump_json()
            side_effects.append(mock_resp)
    router.acompletion = AsyncMock(side_effect=side_effects)
    return router


# ---------------------------------------------------------------------------
# Action rank
# ---------------------------------------------------------------------------

def test_action_rank_order():
    assert _action_rank("REJECT") < _action_rank("WATCH")
    assert _action_rank("WATCH") < _action_rank("DEEP_DIVE")
    assert _action_rank("DEEP_DIVE") < _action_rank("BUY_CANDIDATE")


# ---------------------------------------------------------------------------
# _call_model
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_call_model_success():
    output = _make_output("DEEP_DIVE")
    mock_resp = MagicMock()
    mock_resp.choices[0].message.content = output.model_dump_json()
    router = MagicMock()
    router.acompletion = AsyncMock(return_value=mock_resp)

    result = await _call_model(router, "synth-fast", "prompt")
    assert isinstance(result, LLMOutput)
    assert result.final_action == "DEEP_DIVE"


@pytest.mark.asyncio
async def test_call_model_returns_exception_on_failure():
    router = MagicMock()
    router.acompletion = AsyncMock(side_effect=RuntimeError("timeout"))

    result = await _call_model(router, "synth-fast", "prompt")
    assert isinstance(result, Exception)


# ---------------------------------------------------------------------------
# ensemble_score — consensus (no debate)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ensemble_consensus_no_debate():
    """Three raters agree → no refiner call, plurality returned."""
    outputs = [_make_output("DEEP_DIVE")] * 3
    router = _mock_router(outputs)

    result = await ensemble_score(router, "p1_prompt", "p0_prompt")
    assert result.final_action == "DEEP_DIVE"
    # refiner (4th call) should NOT have been called
    assert router.acompletion.call_count == 3


@pytest.mark.asyncio
async def test_ensemble_debate_triggered_on_large_gap():
    """REJECT vs BUY_CANDIDATE gap > 1 → refiner debate fires."""
    outputs = [
        _make_output("REJECT"),
        _make_output("WATCH"),
        _make_output("BUY_CANDIDATE"),
    ]
    debate_output = _make_output("WATCH")
    mock_resp = MagicMock()
    mock_resp.choices[0].message.content = debate_output.model_dump_json()

    router = MagicMock()
    call_count = 0
    responses = [o.model_dump_json() for o in outputs] + [debate_output.model_dump_json()]

    async def side_effect(**kwargs):
        nonlocal call_count
        resp = MagicMock()
        resp.choices[0].message.content = responses[call_count]
        call_count += 1
        return resp

    router.acompletion = AsyncMock(side_effect=side_effect)

    result = await ensemble_score(router, "p1_prompt", "p0_prompt")
    assert router.acompletion.call_count == 4  # 3 raters + 1 debate
    assert result.final_action == "WATCH"


@pytest.mark.asyncio
async def test_ensemble_all_fail_raises():
    router = MagicMock()
    router.acompletion = AsyncMock(side_effect=RuntimeError("all down"))

    with pytest.raises(RuntimeError, match="All three raters failed"):
        await ensemble_score(router, "p1", "p0")


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

def test_anonymize_ticker():
    prompt = "Company HGV reported strong earnings. hgv is cheap."
    result = anonymize_ticker(prompt, "HGV")
    assert "HGV" not in result
    assert "hgv" not in result
    assert "Company A" in result


def test_build_scoring_prompt_anonymized():
    prompt = build_scoring_prompt(
        ticker="HGV",
        quality_grade="A-",
        quality_score=0.82,
        misunderstanding_grade="B+",
        misunderstanding_score=0.67,
        short_interest_pct=0.08,
        analyst_dispersion=0.3,
        coverage_count=6,
        change_events=["DepartureOfDirectorsOrOfficers"],
        peer_group="SIC70",
        roic=0.18,
        fcf_margin=0.12,
        revenue_cagr_3y=0.09,
        anonymize=True,
    )
    assert "HGV" not in prompt
    assert "Company A" in prompt
    assert "A-" in prompt
    assert "DepartureOfDirectorsOrOfficers" in prompt


def test_build_scoring_prompt_not_anonymized():
    prompt = build_scoring_prompt(
        ticker="HGV",
        quality_grade="A-",
        quality_score=0.82,
        misunderstanding_grade="B+",
        misunderstanding_score=0.67,
        short_interest_pct=None,
        analyst_dispersion=None,
        coverage_count=None,
        change_events=[],
        peer_group="SIC70",
        roic=0.18,
        fcf_margin=0.12,
        revenue_cagr_3y=0.09,
        anonymize=False,
    )
    assert "HGV" in prompt
    assert "none detected" in prompt


def test_llm_output_excluded_company():
    out = LLMOutput(
        quality_rationale="Good.",
        misunderstanding_rationale="Gap exists.",
        self_knowledge_excluded=True,
        exclusion_reasons=["Healthcare sector"],
        self_knowledge_note="Complex regulatory environment.",
        one_paragraph_summary="Excluded due to sector constraints.",
        final_action="REJECT",
    )
    assert out.self_knowledge_excluded is True
    assert "Healthcare sector" in out.exclusion_reasons
