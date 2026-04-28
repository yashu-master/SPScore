# Stoic Point SP Score Screening Prompt

**How to use:** Copy everything below the line, replace `[TICKER]` with the stock ticker,
paste into Claude / ChatGPT / Perplexity (with web search on for best CE scoring),
then copy the JSON block at the end into `data/ticker_annotations.json`.

---

You are scoring **[TICKER]** for Stoic Point Capital, a SMID-cap long/short fund.

Stoic Point's investment style — score ONLY against these criteria:

**QUALITY** — niche or category leadership, recurring/repeatable revenue, real customer value
proposition, improving unit economics and FCF/margin structure, durable market position.
Not just "good company." Must have an articulable moat or structural advantage.

**MISUNDERSTANDING** — market anchored to a stale narrative (2021 IPO baggage, shareholder
rotation, complexity, limited coverage, temporary issue overreaction). The stock optically
looks worse than the economic reality. There is room for re-rating once the narrative shifts.

**CHANGE EVENT** — specific event or inflection point with a 12–24 month catalyst window:
new CEO/CRO, restructuring, spin-off, asset sale, margin inflection, activist engagement,
lock-up expiry forcing sellers out, M&A resolution. Must be specific and dated, not vague.

**SELF-KNOWLEDGE** — a small fundamental team can actually underwrite this. Primary diligence
is feasible: customers, competitors, former employees, product usage. Not biotech, not pure
macro, not a black box. Business model is understandable enough to gain edge.

**STOIC FIT** — how similar is this to names Stoic has historically bought:
HGV (hospitality services, post-spin), PFGC (food distribution, post-complexity),
CMCSA (cable, coverage underweight), GDDY (software, narrative reset), PRGO (consumer health,
post-restructuring). Pattern: quality business + specific misunderstanding + concrete catalyst.

**RED FLAG PENALTY** — governance concerns, real balance-sheet stress (leverage >4x EBITDA
without clear deleveraging path), fraud/accounting overhang, structurally melting business model,
thesis depends entirely on multiple expansion with no business improvement, SPAC/de-SPAC baggage
with unresolved governance.

---

Scoring rules:
- Be skeptical. Generic AI optimism scores zero.
- Do NOT reward "AI pivot" narratives without revenue evidence.
- Penalize names that are cheap but low quality.
- Penalize names that are high quality but fully understood by the market.
- CE score above 7 requires a specific, named, datable catalyst.
- Red flag penalty above 5 should result in REJECT regardless of other scores.

---

Research [TICKER] using current public sources (SEC filings, IR site, recent earnings, news).
Then score each dimension 0–10 and fill the fields below.

Return the JSON block at the end — this gets pasted directly into the SP Score system.

```json
{
  "[TICKER]": {
    "llm_scores": {
      "quality": <0-10>,
      "misunderstanding": <0-10>,
      "change_event": <0-10>,
      "self_knowledge": <0-10>,
      "stoic_fit": <0-10>,
      "red_flag_penalty": <0-10>
    },
    "ce_extra_tags": [],
    "key_change_event": "<one sentence: what is the specific event and expected timing>",
    "why_misunderstood": "<one sentence: what stale narrative is anchoring the stock>",
    "next_90_day_tests": [
      "<observable check 1>",
      "<observable check 2>",
      "<observable check 3>"
    ],
    "key_risks": [
      "<specific risk 1>",
      "<specific risk 2>",
      "<specific risk 3>"
    ],
    "analyst_notes": "<3-5 sentences: event, thesis, why misunderstood, what proves you wrong>"
  }
}
```

For `ce_extra_tags`, include any that apply (leave empty array if none):
- `"spinoff_or_divestiture"` — spin-off, divestiture, asset sale announced or recent
- `"new_ceo"` — CEO or key C-suite change in past 180 days
- `"post_activist"` — activist investor has filed 13D/13G
- `"restatement"` — accounting restatement or non-reliance filing

Score rationale (required — written before the JSON, not inside it):
For each dimension, write 1-2 sentences explaining the score.
