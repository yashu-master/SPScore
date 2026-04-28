# Change Event Deep-Dive Prompt

**When to use:** Run this AFTER the main screen for any name that scored CE ≥ 6.
Best run in Perplexity (web search on) or ChatGPT with browsing.
Produces granular CE sub-metric scores that replace the simple CE score from the main prompt.

---

You are evaluating the change event situation for **[TICKER]** for Stoic Point Capital.

Stoic Point's change event framework — a name earns full CE points only if:
1. There is a SPECIFIC mispricing-generating event (not just "things might improve")
2. The event creates forced or motivated sellers (overhang, index exclusion, spin-off)
3. There is a clear catalyst that forces price discovery within 12–24 months
4. The business may look materially different in 12 months than it does today

Research [TICKER] specifically for:
- Any activist 13D or 13G filings in the past 18 months (check SEC EDGAR)
- Any spin-off, merger, divestiture, or asset sale announced or completed in past 12 months
- Any CEO, CFO, or CRO change in the past 12 months
- Any accounting restatement or SEC comment letters
- Any significant lock-up expiry or insider selling patterns
- Any analyst coverage initiation, drop, or consensus revision
- Evidence of hidden asset value not in consensus (segment-level SOTP)
- Any restructuring program with named cost targets or headcount reduction

Score each sub-metric 0–3:

**HIDDEN VALUE / SOTP (0–3)**
Does the company have asset value or earnings power that consensus is not fully pricing?
3 = Specific SOTP identified with supporting evidence (e.g. segment A worth $X, segment B worth $Y)
2 = Probable hidden value — consolidation of complexity, real assets at discount
1 = Possible — needs work to confirm
0 = No hidden value; consensus likely has it right

**CATALYST CLOCK (0–3)**
Is there a hard, datable event that forces price discovery within 12–24 months?
3 = Specific hard catalyst with known or estimated date (spin-off close, proxy vote, lock-up, reporting milestone)
2 = Probable catalyst — management has signaled timeline
1 = Soft catalyst — inflection likely but no date
0 = No clear catalyst; thesis depends on market eventually "getting it"

**RESTRUCTURING EVIDENCE (0–3)**
Is there a McKinsey-style operational restructuring or cost transformation underway?
3 = Confirmed: named program in filings, headcount targets, margin guidance raised
2 = Likely: cost language escalating in transcripts, consultant engagement visible
1 = Possible: management signaling change but no program yet
0 = No restructuring

---

Return the JSON block — merge these into the existing annotation under `ce_sub_metrics`:

```json
{
  "[TICKER]": {
    "ce_sub_metrics": {
      "hidden_value_pts": <0-3>,
      "catalyst_clock_pts": <0-3>,
      "restructuring_pts": <0-3>
    },
    "ce_extra_tags": ["<any applicable tags>"],
    "ce_deep_dive_notes": "<2-3 sentences: what is the specific event, who are the forced sellers, what is the hard catalyst and its expected timing>"
  }
}
```

Write your evidence and reasoning for each sub-metric BEFORE the JSON.
Cite specific filings, dates, and dollar amounts where available.
