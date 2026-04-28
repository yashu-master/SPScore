# SP Score

A structured screening and scoring system for SMID-cap equities, built around the Stoic Point Capital investment framework.

---

## What This Is

SP Score ranks a universe of small- and mid-cap stocks on three dimensions that Stoic Point looks for in every investment: **business quality**, **market misunderstanding**, and **a concrete change event** that could force price discovery within 12 to 24 months. The output is a 0–100 composite score, a five-component breakdown, an action label, and a drill-down memo for each name.

The system runs at **zero marginal cost**. All fundamental data comes from the SEC's free EDGAR API. The qualitative scoring layer uses Claude, ChatGPT, and Perplexity through their consumer interfaces — no paid API subscriptions required.

---

## The Scoring Rubric

The SP Score has five components summing to 100. Each has a quantitative sub-score derived from EDGAR data and a separate LLM sub-score entered manually via the annotation workflow.

| Component | Max | What It Measures |
|-----------|-----|-----------------|
| **Change Event (CE)** | 30 | Is there a concrete, datable event forcing price discovery? Activist filing, restructuring, spin-off, CEO change, forced-seller overhang clearing. |
| **Quality (Q)** | 25 | Is this a business worth owning? ROIC, gross margin, FCF margin, leverage, management alignment. |
| **Misunderstanding (M)** | 25 | Is there an articulable gap between consensus narrative and economic reality? Short interest, analyst coverage, stale anchoring narrative. |
| **Self-Knowledge (SK)** | 10 | Can we underwrite our own blind spots? Business complexity, SBC alignment, track-record depth, circle of competence. |
| **Stoic Point Fit (SPF)** | 10 | Does this look like names Stoic Point actually buys? Market cap band, sector, investor overlap. |

**Hard gates:** a Quality sub-score below 8/25, or a red-flag penalty of 5+, forces a REJECT regardless of total score.

**Action bands:**

| SP Score | Action |
|----------|--------|
| 85–100 | BUY_CANDIDATE |
| 70–84 | DEEP_DIVE |
| 55–69 | WATCH |
| 40–54 | MONITOR |
| < 40 | REJECT |

---

## For Investment Managers: How to Use This

The typical workflow for scoring a new name takes 30–60 minutes:

1. **Run the screen** — `make screen TICKERS="AAPL MSFT"` pulls EDGAR fundamentals automatically.
2. **Run the AI screen prompt** — open `prompts/sp_screen_prompt.md`, paste it into Claude or ChatGPT, replace `[TICKER]`, get back a JSON block with 0–10 scores per dimension.
3. **Paste the annotation** — go to the Streamlit dashboard (`make ui`), navigate to **Add Ticker**, paste the JSON. The system converts AI scores to internal sub-metric points.
4. **CE deep-dive (if CE ≥ 7)** — run `prompts/ce_deep_dive_prompt.md` in Perplexity Deep Research. This forces the AI to ground its analysis in actual SEC filings, named sellers, and specific dollar figures. Paste the `ce_sub_metrics` block back into the annotation.
5. **Score** — `make pipeline TICKERS="AAPL"` computes the final SP Score.
6. **Review** — open the Streamlit dashboard. The Drill-Down Memo shows the full breakdown, the auto-generated thesis/pass rationale, and analyst notes.

The annotation file (`data/ticker_annotations.json`) is the persistent record of all AI and human research. It is the most important file in the system.

---

## For Engineers: Setup and Architecture

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager

### Install

```bash
git clone https://github.com/yashu-master/SPScore.git
cd SPScore
uv sync
cp .env.example .env
# Edit .env with your SEC EDGAR user-agent string (required)
```

### Run

```bash
# Pull quant data for a ticker universe
make screen TICKERS="TTD NCNO WEAV IAC"

# Compute SP Scores (after annotating in the UI or editing ticker_annotations.json)
make pipeline TICKERS="TTD NCNO WEAV IAC"

# Launch the dashboard
make ui

# Run tests
make test
```

### Architecture

```
sp-score/
├── src/sp_score/
│   ├── data/
│   │   ├── edgar/          # EDGAR API client, XBRL parser, 8-K/Form4/events scrapers
│   │   ├── store.py        # DuckDB persistence layer (schema + upsert)
│   │   ├── analyst.py      # Analyst coverage and dispersion data
│   │   ├── finra.py        # Short interest data
│   │   └── prices.py       # Market cap / price data
│   ├── factors/
│   │   ├── scoring.py      # 5-component SP Score rubric (source of truth)
│   │   ├── quality/        # ROIC, margin, FCF, leverage sub-metrics
│   │   ├── misunderstanding/ # Short interest, coverage, dispersion sub-metrics
│   │   └── self_knowledge/ # SIC complexity, SBC ratio, IPO age, exclusions
│   ├── screen/
│   │   ├── daily.py        # Stage 1: pull quant data, compute Q + M scores
│   │   ├── pipeline.py     # Stage 2: load annotations, compute SP Score, persist
│   │   └── sp_enrich.py    # Stage 3 (optional): automated LLM enrichment via API
│   ├── llm/
│   │   ├── router.py       # LiteLLM router with privacy tiers
│   │   ├── ensemble.py     # Multi-model consensus scoring
│   │   └── prompts.py      # Prompt builders for each scoring dimension
│   └── ui/
│       └── streamlit_app.py # Dashboard: leaderboard, drill-down memo, annotation editor
├── data/
│   ├── ticker_annotations.json  # Manual AI scores and analyst notes (the key input file)
│   └── screen.duckdb            # Local database (gitignored)
├── prompts/
│   ├── sp_screen_prompt.md      # Screen prompt — run in Claude/ChatGPT
│   ├── ce_deep_dive_prompt.md   # CE deep-dive — run in Perplexity
│   └── annotation_guide.md     # Full annotation format reference
├── docs/
│   ├── SP_Score_Architecture.docx  # Architecture write-up
│   └── IAC_Initiation_Memo.docx    # Example initiation memo (IAC)
└── scripts/
    └── run_universe.py         # Batch runner for a full ticker universe
```

### Data Pipeline

```
EDGAR API  ──►  daily.py  ──►  DuckDB (factor_scores)
                                      │
ticker_annotations.json  ─────────────┤
                                      ▼
                              pipeline.py  ──►  SP Score (0-100)
                                      │
                                      ▼
                           streamlit_app.py (Dashboard)
```

**daily.py** fetches EDGAR company_facts for each ticker, computes fundamental ratios (ROIC, gross margin, FCF margin, interest coverage, revenue CAGR), and pulls misunderstanding signals (short interest, analyst coverage, 8-K change events detected in the prior 180 days). Results persist to DuckDB.

**pipeline.py** reads that day's quant rows, fetches SBC ratio and IPO age from EDGAR submissions, merges the manual annotation file, and runs the five-component scoring rubric. The final SP Score is upserted back into DuckDB.

**ticker_annotations.json** accepts two formats. The simple format uses `llm_scores` with 0–10 values per dimension (auto-converted to sub-metric points). The granular format uses direct sub-metric fields. When `ce_sub_metrics` is present (from the CE deep-dive), it overrides `llm_scores.change_event` for the CE component.

### Environment Variables

See `.env.example`. Only `SEC_EDGAR_USER_AGENT` is required for the standard workflow. LLM API keys are only needed if running the automated `sp_enrich.py` pipeline.

---

## Limitations

- **EDGAR structured data is incomplete for holding companies.** Tickers like IAC have null gross_margin and FCF from EDGAR because consolidated holdco financials don't always map to the XBRL taxonomy. These names receive artificially low quant quality scores.
- **The AI scoring is only as good as what it reads.** The screen prompt is not grounded in live data. Use Perplexity for the CE deep-dive specifically to ground the catalyst analysis in real filings.
- **The rubric weights are not backtested.** The 30/25/25/10/10 split is a design judgment. The score ranks research priority, not expected return.
- **Red flag penalties are subjective.** The 0–10 penalty is AI-assigned. Names near the threshold of 5 should be verified manually before treating as hard rejects.

---

## License

Private research tool. Not for distribution.
