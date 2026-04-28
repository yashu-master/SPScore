# Annotation Workflow Guide

## The 3-step manual enrichment process

```
Step 1: Run sp_screen_prompt.md  →  get llm_scores (0-10) + rationale
Step 2: For CE ≥ 6, run ce_deep_dive_prompt.md  →  get ce_sub_metrics (0-3 each)
Step 3: Paste JSON into data/ticker_annotations.json  →  re-run pipeline.py
```

---

## Recommended model assignment by task

| Task | Best model | Why |
|---|---|---|
| Initial screen (all 5 dimensions) | **Claude** (claude.ai) | Best structured reasoning, calibrated skepticism |
| CE deep-dive (recent events, filings) | **Perplexity Deep Research** | Grounded in real-time SEC + news sources |
| Cross-check / second opinion | **ChatGPT** (with browsing) | Good at finding recent earnings language |
| SPF / comp analysis | **Claude** | Best at matching company profiles to patterns |
| Red flag / governance check | **Gemini Deep Research** | Good at finding regulatory/legal filings |

Run the SAME ticker through 2 models and take the conservative (lower) score if they disagree
by more than 2 points on any dimension. If they agree within 2, use the average.

---

## Annotation JSON format

### Full format (after both prompts)

```json
{
  "NCNO": {
    "llm_scores": {
      "quality": 8,
      "misunderstanding": 8,
      "change_event": 7,
      "self_knowledge": 8,
      "stoic_fit": 7,
      "red_flag_penalty": 0
    },
    "ce_sub_metrics": {
      "hidden_value_pts": 2,
      "catalyst_clock_pts": 3,
      "restructuring_pts": 1
    },
    "ce_extra_tags": ["new_ceo"],
    "key_change_event": "New CRO hire Oct 2024 + agentic AI product launch (Digital Partners), with $100M ASR signaling conviction",
    "why_misunderstood": "Market anchored to 2024 slowdown and mortgage exposure; not pricing current ACV momentum or AI monetization runway",
    "next_90_day_tests": [
      "Q2 FY26 subscription growth vs prior quarter (need acceleration, not decel)",
      "Digital Partners named customer deployments and measurable time savings",
      "New CRO's first pipeline build — any commentary on sales cycle compression"
    ],
    "key_risks": [
      "Bank buying cycles lengthen again if rate environment shifts",
      "CRO transition creates 1-2Q pipeline hole before new relationships are built",
      "AI products stay in demo phase and don't generate incremental ACV"
    ],
    "analyst_notes": "nCino is a vertical banking workflow platform being re-rated from 'slowing fintech' to 'banking AI infrastructure.' The change event is a clean CRO-hire + agentic product launch combo, with management confidence signaled by $100M ASR at current prices. Misunderstanding: consensus still prices the 2024 mortgage slowdown cycle, not the current 17% ACV growth and 112% NRR trajectory. The SPF fit is high — same pattern as GDDY (software with narrative reset) and CMCSA (under-appreciated platform). Fails if Q2 bookings decelerate or Digital Partners stays in pilot stage."
  }
}
```

### Minimal format (just ran the screen prompt, no deep-dive yet)

```json
{
  "TICKER": {
    "llm_scores": {
      "quality": 7,
      "misunderstanding": 6,
      "change_event": 5,
      "self_knowledge": 8,
      "stoic_fit": 6,
      "red_flag_penalty": 0
    },
    "analyst_notes": "..."
  }
}
```

---

## Score → SP Score point mapping

When you provide `llm_scores`, the system converts them to internal sub-metric points:

| llm_scores field | Internal cap | Conversion |
|---|---|---|
| quality (0-10) | q_llm_pts max 6 | `round(val/10 * 6)` |
| misunderstanding (0-10) | m_llm_pts max 10 | `round(val/10 * 10)` = val |
| change_event (0-10) | ce_llm_pts max 9 | `round(val/10 * 9)` |
| self_knowledge (0-10) | sk_llm_pts max 4 | `round(val/10 * 4)` |
| stoic_fit (0-10) | spf_llm_pts max 6 | `round(val/10 * 6)` |
| red_flag_penalty (0-10) | deducted directly | subtracted from sp_score |

If `ce_sub_metrics` is present AND `llm_scores.change_event` is also present,
`ce_sub_metrics` takes precedence for the CE component (more granular).

---

## How to re-run after adding annotations

```bash
python -m sp_score.screen.pipeline [TICKER1] [TICKER2] ...
```

The pipeline automatically loads `data/ticker_annotations.json` and applies
all LLM scores and event tags before computing SP Score.

---

## Tips for better scores

- **CE is the hardest to score well.** Run the CE deep-dive prompt for any name
  you're seriously considering. A CE score of 9/10 requires a hard dated catalyst —
  don't accept vague "management is improving" as a CE.

- **Discount AI optimism on Quality.** Models tend to give 7-8/10 Quality to
  anything with decent revenue growth. Apply a -1 to -2 haircut unless the moat
  is truly specific and defensible.

- **Red flag penalty is a hard stop.** If red_flag_penalty ≥ 5, the system forces
  REJECT regardless of other scores (same as quality gate).

- **Use `next_90_day_tests` seriously.** These are your conviction stress tests.
  When you re-run the screen in 90 days, check each test. If any failed, re-score.
