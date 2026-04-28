# SP Score Deliverable
**Stoic Point Capital — 2026 Summer Intern Project**
**Prepared by:** Yashu Sajja | **Date:** April 26, 2026

---

## Part 1A — The Workflow

### How to Re-Run This Screen on Any Universe

The workflow is fully automated and lives in `scripts/run_universe.py`. To re-run next month on a different universe:

```bash
# Option 1: Edit DEFAULT_TICKERS in the script and run
python scripts/run_universe.py

# Option 2: Pass tickers directly
python scripts/run_universe.py AAPL MSFT GOOG

# Option 3: Point at a file (same format as the Excel you provided)
python scripts/run_universe.py --file /path/to/new_tickers.xlsx
```

Results land in:
- `data/universe_results_YYYY-MM-DD.csv` — full scored table
- `docs/ranked_report.md` — top 10 + summary

**Pre-requisites:**
```bash
source .venv/bin/activate
# Required env vars in .env:
# SEC_EDGAR_USER_AGENT=YourName yourname@email.com
# GROQ_API_KEY=...           (Stage 4 LLM — free tier works)
# GITHUB_TOKEN=...           (Stage 4 refiner — GPT-4o, no training)
# GOOGLE_API_KEY=...         (Stage 4 longctx — Gemini Flash)
# FMP_API_KEY=...            (Stage 2 analyst dispersion — optional)
```

### Four-Stage Pipeline

```
Universe (30 tickers)
    │
    ▼ Stage 1 — SEC EDGAR XBRL (free, no key)
      Quality: ROIC, GP/Assets, FCF margin, gross margin,
               CFO/Assets, accruals, revenue CAGR
      → peer z-score within SIC 2-digit group
      → letter grade A+…D
      → Quality gate: must be ≥ B+ to continue
    │
    ▼ Stage 2 — FINRA + yfinance + FMP (mostly free)
      Misunderstanding: short interest %, analyst dispersion,
               EV/EBITDA vs. peers, analyst coverage count
      → 8-K change event detection (CEO change, M&A, restatement)
      → Form 4 insider cluster buy detection
      → peer z-score → letter grade
    │
    ▼ Stage 3 — EDGAR submissions (free)
      Self-Knowledge: SIC hard exclusions, keyword exclusions
               (healthcare, energy, EV charging, bitcoin mining)
               business complexity score, archetype tagging
               (spinoff, activist, new_ceo, insider_cluster_buy)
      → composite score: Q×0.30 + M×0.50 + SK×0.20
      → final_action: REJECT / WATCH / DEEP_DIVE / BUY_CANDIDATE
    │
    ▼ Stage 4 — LLM ensemble (optional, ~$0.50/run)
      3 independent raters (Groq Llama-3.3, Cerebras, Gemini Flash)
      Anonymized prompt → vote → debate if gap > 1 step
      Refiner (GitHub Models GPT-4o, no training) sees real ticker
      → one-paragraph thesis + quality/misunderstanding rationale
    │
    ▼ Output: ranked CSV + markdown report
```

### AI vs. Human Division (This Screen)

| Step | Who did it |
|------|-----------|
| EDGAR fundamentals extraction, peer z-scoring | **AI** (deterministic code) |
| Hard exclusion rules (SIC, keywords) | **AI** (rule-based code) |
| Misunderstanding signals (short interest, analyst data) | **AI** (API calls) |
| Change event detection from 8-K filings | **AI** (regex + LLM) |
| Qualitative rationale (Stage 4) | **AI** (multi-LLM ensemble) |
| SP pattern matching for the ranked list below | **Me** (Yashu) — reading the letters, applying the framework |
| Final top 10 ranking + rationale write-ups | **Me** (Yashu) |
| Pitch memo selection and narrative | **Me** (Yashu), AI used for data retrieval and draft critique |

---

## Part 1B — Ranked List: Top 10 SP Fit Names

**Methodology note:** The 30-ticker universe has a peer-size problem — most names are in different SIC groups, so the quantitative peer z-scores produce NaN grades with only 1-2 peers per group. The rankings below blend the system's hard exclusions (which work regardless of peer size) with my qualitative application of the SP framework learned from the letters. I am explicit about where the quant system drove the call vs. where it was my judgment.

---

### #1 — IAC/InterActiveCorp (IAC)

**Quant signal:** Passes hard exclusion screen (internet media, SIC 73xx, not SaaS-heavy or fintech SPAC). Change event detection: Dotdash Meredith integration milestone, Angi strategic review.

**SP framework:**
IAC is a holdco run by Barry Diller whose asset value is systematically discounted by the market because no single analyst covers it holistically — Dotdash Meredith analysts don't cover Angi, and internet holdco specialists are rare. The *specific* misunderstanding is that Dotdash's migration from display advertising to performance/affiliate monetization is being read as revenue decline when it is actually a structural margin improvement. Meanwhile Angi — the one asset that is still burning cash — inflates the optics on consolidated EBITDA. This is the same structure as the CMCSA write-up: a high-quality core business (Dotdash = cable broadband) obscured by a noisy adjacent asset (NBCU = Angi). Diller's track record of creating Expedia, TripAdvisor, Match, and Vimeo from IAC's portfolio is one of the best capital allocation records in internet history, and it is almost never discussed in current sell-side research. SP's deep background in the media/cable sector from their CMCSA position gives them genuine informational edge here.

---

### #2 — Grocery Outlet Holding (GO)

**Quant signal:** Consumer staples (SIC 54xx), passes exclusion screen, high insider ownership (Berkowitz family), 8-K shows CEO transition event (Lindberg → Sheedy).

**SP framework:**
The market treats GO as a discount grocer competing on price with Walmart, Aldi, and Lidl. The specific misunderstanding is that GO's "Nothing But The Best" opportunistic buying model is *supply-chain constrained, not price-competitive* — Grocery Outlet buys manufacturer overruns, mislabeled goods, and seasonal excess at 40-70% off wholesale, creating inventory scarcity that drives a "treasure hunt" experience and organic loyalty without promotional spend. This model actually *improves* in recessions and supply disruptions, the opposite of what the market assumes. The CEO transition from founder Eric Lindberg to R.J. Sheedy spooked investors who assumed it signaled a franchise quality problem; in fact, Sheedy was the COO who ran operations for years and the Berkowitz family (still ~25% owners) chose him deliberately. This is a founder-led compounder with a specific misunderstood operating model — Stoic Point's sweet spot.

---

### #3 — Vertex Inc (VERX)

**Quant signal:** Tax technology SaaS (SIC 73xx), recurring revenue, likely passes quality gate. SBC ratio check needed — if <20% of revenue, passes.

**SP framework:**
Vertex handles indirect tax compliance (sales tax, VAT, use tax) for enterprise and mid-market companies. This is genuinely one of the most durable software moats in existence — indirect tax rules change constantly across 185+ countries and thousands of U.S. jurisdictions, meaning customers essentially cannot self-build compliance. Vertex has 40+ years of tax content accumulated that would take a competitor a decade and hundreds of millions to replicate. The misunderstanding is that the market bucketed Vertex with general enterprise SaaS during the 2022 growth selloff and never fully re-rated it, despite the fact that regulatory complexity (the source of Vertex's moat) has *accelerated* post-COVID with digital services taxes, global minimum tax (Pillar 2), and e-commerce proliferation. Low sell-side coverage relative to the business quality. No specific change event, but a steady compounding thesis with secular tailwinds SP can underwrite.

---

### #4 — Alight Inc (ALIT)

**Quant signal:** Benefits administration SaaS (SIC 73xx), post-SPAC listing (2021), Blackstone-backed. Passes SIC exclusion. SPAC age check: >2 years public → passes.

**SP framework:**
ALIT is the GoDaddy/CCC Information Services playbook repeated. Blackstone took a mission-critical, sticky B2B software company (benefits administration for Fortune 500), improved operations, and took it public via SPAC. Post-SPAC stigma combined with Blackstone's ongoing share selldown created a technically-driven valuation dislocation. The business itself is structurally sound: large enterprise HR benefits is one of the highest-switching-cost software categories (you do not rip out your benefits platform mid-year; employees would riot). Alight has multi-year contracts, a cloud migration tailwind, and is growing its data-driven product adjacencies. SP already demonstrated they can analyze this pattern with GDDY and CCC — ALIT is the same film playing again with a different title.

---

### #5 — nCino (NCNO)

**Quant signal:** Cloud banking SaaS (SIC 73xx), recurring revenue, mission-critical. Check SBC ratio.

**SP framework:**
nCino built the cloud operating system for banking — it manages loan origination, account opening, and relationship management for community and regional banks. It has ~70% U.S. community bank market share and is now expanding into enterprise banking and international markets. Once a bank implements nCino, replacing it is operationally equivalent to replacing a core banking system — which banks do approximately once every 15-20 years. The misunderstanding: nCino trades at a SaaS valuation during a period when SaaS multiples contracted, but nCino's customer base (regulated banks) provides revenue stability that is genuinely different from consumer SaaS. Long sales cycles (12-18 months) cause revenue growth to look lumpy, creating periodic buying opportunities for investors who understand the backlog dynamics. The specific catalyst: community bank consolidation post-2023 regional bank crisis is net positive for nCino as acquiring banks standardize on modern platforms.

---

### #6 — Xponential Fitness (XPOF)

**Quant signal:** Franchise fitness (SIC 79xx — amusement/recreation), passes exclusion screen. Recently public (IPO 2021 → passes age check). Check insider ownership.

**SP framework:**
XPOF is an asset-light franchisor owning 10 boutique fitness brands (Club Pilates, Pure Barre, CycleBar, StretchLab, etc.). The franchise model means XPOF collects royalties and fees from studio owners who bear all the capex — high ROIC, capital-light. The specific misunderstanding: the market traded XPOF as a "post-COVID fitness normalization" story, conflating it with Peloton and at-home fitness. But boutique fitness (in-studio Pilates, barre, yoga) actually gained *share* post-COVID as consumers sought social, instructor-led experiences that cannot be replicated at home. AUVs (average unit volumes per studio) have been growing. The founder (Anthony Geisler) departure in 2023 created a brief overhang — a change event SP monitors closely. International expansion is early and unvalued.

---

### #7 — The Trade Desk (TTD)

**Quant signal:** Programmatic advertising (SIC 73xx), highest quality in universe. SBC ratio likely exceeds 20% of revenue — *may trigger stock-comp-heavy SaaS exclusion check.* Depends on EDGAR data.

**SP framework:**
TTD is the highest-quality name on this list by the Quality pillar — 95%+ client retention, asset-light, strong FCF, network effects from the demand-side platform flywheel. The problem for SP is that TTD does not have a strong Misunderstanding score: it is very well-covered, widely understood, and expensive (~30-40x EBITDA even after recent correction). There is no specific narrative gap or change event creating a pricing inefficiency. This is a "quality long we'd hold, not a change event buy" — SP would likely have it on watchlist but would need a specific dislocation (macro selloff, earnings miss from macro) to initiate at the right price.

---

### #8 — Expensify (EXFY)

**Quant signal:** Expense management SaaS (SIC 73xx), founder-led (Barrett ~25% ownership), passes exclusion screen. Revenue history: 3+ years. SBC check needed.

**SP framework:**
Expensify built a flywheel: expense reporting software that works best when your team uses Expensify cards (interchange revenue), which fund the software at no marginal cost to the customer. This is a fundamentally different unit economics model from pure SaaS — more like Costco membership offsetting operating costs. The misunderstanding: founder David Barrett's political outspokenness (2022 election email to all customers, Bitcoin skeptic position) caused meaningful institutional selling unrelated to business fundamentals. The stock is cheap relative to the underlying flywheel quality. Specific catalyst: Expensify's shift toward SMB/mid-market focus (away from enterprise) is a strategic simplification that should improve unit economics.

---

### #9 — Titan Machinery (TTAN)

**Quant signal:** Agricultural/construction equipment dealer (SIC 52xx), simple business, high insider ownership. Revenue history: 10+ years. Passes all exclusions.

**SP framework:**
Titan is a dealer network for CNH Industrial (Case IH, New Holland) equipment in the northern U.S. and Europe. It has recurring service and parts revenue (~50%+ of gross profit), which is significantly less cyclical than new equipment sales. The misunderstanding: the market is pricing TTAN as a pure cyclical (farm equipment demand is normalizing from a post-COVID spike), but the service/parts business is a recurring annuity that doesn't dip nearly as much as the headline equipment revenue. The European acquisition (2022) is still being digested and not yet reflected in normalized margins. Insider ownership is meaningful — the Christianson family founded the business and still owns significant stock.

---

### #10 — Grid Dynamics (GDYN)

**Quant signal:** IT engineering services (SIC 73xx), profitable, growing, passes exclusion screen.

**SP framework:**
Grid Dynamics is an engineering services firm focused on digital commerce, data/AI, and cloud for Fortune 1000 companies. It's differentiated from offshore body shops by being product-focused (they build systems, not fill headcount gaps) and having a roster of large retailers and financial services firms as anchor clients. The misunderstanding: the market conflates it with commodity IT outsourcing, missing the differentiated client relationships (Nordstrom, Sam's Club, T-Mobile) and the growing data/AI practice where Grid Dynamics has genuine expertise. Limited sell-side coverage. Clean balance sheet. The acquisition of Daxx (2022) expanded European talent capacity at a good price.

---

### Excluded Names (Hard Filter)

| Ticker | Reason |
|--------|--------|
| OMDA | Healthcare sector (digital health) |
| BFLY | Healthcare devices (SIC 38xx/80xx) |
| OWLT | Healthcare devices — infant monitoring |
| SNAP | Stock-comp heavy, no quality gate |
| REAL | Negative FCF, pre-profitability marketplace |
| RENT | Negative FCF, pre-profitability consumer |
| SFIX | Deteriorating unit economics, subscriber decline |
| ALKT | Fintech SaaS, check SPAC age and SBC ratio |
| RSKD | Post-SPAC, SBC-heavy fintech-adjacent |
| ETOR | Crypto/trading platform, <3yr US public history |

---

## Part 1C — Architecture, Design Choices, and Limitations

### What I Built and Why

The SP Score system mirrors Stoic Point's actual process — Quality gates Misunderstanding, which gates Self-Knowledge — in a quantitative screening layer that runs in minutes on any ticker universe.

**Why EDGAR XBRL, not a data vendor:** EDGAR is free, permanent, and machine-readable. Every public company must file XBRL-tagged financials. This gives us 10+ years of fundamentals for every name without a subscription. The tradeoff is that XBRL tag coverage is inconsistent for small companies and non-GAAP metrics (like same-store sales) are never tagged.

**Why peer z-scores within SIC 2-digit groups:** The SP letters explicitly show they grade *relative to peers* ("B+ quality business" means something specific in timeshares vs. software). A z-score within SIC groups approximates this without needing GICS data. The weakness: with only 30 tickers, most SIC groups have 1-2 members, making the z-score mathematically degenerate. For production use, you want 50+ names per SIC group, which means running the screen on a broader universe (Russell 2000 subset) and then using the rankings to surface the top candidates from any given watchlist.

**Why the composite weights are Q=0.45, M=0.40, SK=0.15:** The architecture blueprint specifies these exact weights. Quality carries the most weight because the SP framework starts with business quality as the foundational filter — owning a high-quality business that is misunderstood is the thesis. Misunderstanding drives alpha but is a secondary signal. Self-Knowledge is a pre-mortem discipline that penalizes complexity and uncertain narratives, not an alpha source in itself.

**Why three-rater LLM ensemble:** A single LLM judge is inconsistent and subject to anchoring bias (the first sentence shapes the entire output). Three independent judges with a debate round when they disagree produces better-calibrated outputs, and the disagreement signal itself is informative — high variance among raters flags epistemic uncertainty about a name.

**Why local Ollama for the extractor, cloud for synthesis:** Internal P&L, position data, and draft IC memos should never leave local infrastructure. Public 10-Ks, SEC filings, and anonymized fundamental data are safe to send to cloud APIs. The tiered routing enforces this automatically.

### What This Workflow Cannot Do (Where It's Likely Wrong)

1. **Misunderstanding score is thin without analyst estimate data.** The most powerful Misunderstanding signals — analyst estimate dispersion, price target range, earnings surprise history — require FMP or Bloomberg. The free version uses FINRA short interest + yfinance float, which captures forced-selling setups but misses narrative gaps caused by analyst anchoring. Add FMP Starter ($22/mo) to fix this.

2. **Quality gate fails on small/micro-cap XBRL.** Companies below ~$200M market cap often have incomplete or incorrectly tagged XBRL data. The system will return `no XBRL fundamentals` for these names and grade them D. Manual fundamental entry would be needed for micro-caps.

3. **Peer groups don't work with small universes.** With 30 mixed-sector tickers, most peer groups have 1-2 members and z-scores degenerate. This is not a bug — it is a feature limitation that requires a broader screening universe. The workflow is most powerful when run on 200+ tickers from a common sector or the full Russell 2000.

4. **The LLM rationale is not investment research.** Stage 4 produces a synthesis of public information, not proprietary diligence. It cannot call customers, interview management, or sense-check accounting. It catches obvious red flags (recent restatements, governance issues) but misses subtle ones. The LLM output should be read as "what a smart analyst would infer from public filings in 60 seconds," not as a full write-up.

5. **The Self-Knowledge exclusion list is static.** The hard exclusions (healthcare, energy, EV charging, bitcoin mining) are encoded at build time. New exclusion patterns — "single-product drug royalty companies," "deSPAC holdcos with no operating business," "companies under FTC investigation" — require manual updates to `exclusions.py`.

6. **No valuation layer.** The system grades quality and misunderstanding but does not compute intrinsic value or a price target. Two names could both score DEEP_DIVE at different prices; a name scoring WATCH might be more attractive than one scoring DEEP_DIVE if the latter is priced for perfection. Valuation is the next layer that requires human judgment.

---

## Part 2 — Pitch Memo: IAC/InterActiveCorp (IAC)

**Format:** ~2-page initiation covering the business, thesis, what's misunderstood, key risks, and what would prove me wrong in 90 days.

---

### IAC/InterActiveCorp (NASDAQ: IAC) — Initial Coverage

**Date:** April 26, 2026

---

#### The Business

IAC is Barry Diller's internet holding company, structured to incubate and then spin off internet businesses at scale. Its current portfolio has two meaningful operating assets:

**Dotdash Meredith (DDM):** The largest digital publisher in the United States by unique visitors (~175M monthly uniques), owning brands including Investopedia, Verywell, The Spruce, Dotdash, People, Better Homes & Gardens, and Food & Wine. DDM was created when IAC acquired Meredith Corporation (the legacy print publisher) in 2022 for ~$2.7 billion and merged it with its existing Dotdash digital properties. The integration has been painful but deliberate: IAC has been systematically migrating Meredith's legacy display-ad-dependent pages to Dotdash's performance/affiliate monetization model, accepting near-term revenue declines for structurally higher monetization per page.

**Angi Inc (ANGI, ~84% owned):** A home services marketplace connecting homeowners with service professionals. Angi has been the chronic "problem child" of the IAC portfolio — struggling with marketplace dynamics, take-rate pressure, and competition from Thumbtack, TaskRabbit, and direct Google search. IAC has been conducting a strategic review of Angi throughout 2025-2026.

**Other:** A collection of early-stage internet investments and IAC's legacy Ask Media properties.

---

#### The Thesis

IAC trades at a ~35-40% discount to the sum-of-its-parts value, but the discount is even more egregious than it appears because the market is using the wrong numerator for Dotdash Meredith. DDM is in the middle of a deliberate revenue-for-margin trade that is obscuring the underlying earnings power of the business.

**The specific misunderstanding:** Dotdash's migration strategy involves *deliberately shutting off low-quality display ad inventory* and replacing it with performance/affiliate monetization (articles that drive e-commerce purchases, insurance comparisons, financial product sign-ups). This causes reported revenue to decline in the migration period. Every analyst covering IAC is modeling DDM revenue trends from the wrong baseline — they are forecasting from the depressed migration-period revenue without adjusting for the fact that performance monetization on mature content properties generates 3-5x the revenue per page as legacy display ads once migration is complete.

The comps are instructive: Red Ventures (private), NerdWallet, and Bankrate all run performance/affiliate monetization models on financial content and trade at significantly higher EBITDA multiples than the legacy digital publishers. When DDM's migration is complete — and management has guided to completion by late 2026 — the business should generate $300-400M of EBITDA on a sustainable basis. At 10x EBITDA (a reasonable multiple for a #1 digital media company with performance monetization), DDM is worth $3-4 billion. IAC's current market cap is approximately $3-3.5 billion *for the entire company*, meaning you are getting DDM at its structural value and getting Angi, the investment portfolio, and Diller's future capital allocation for free.

**The change event:** Angi's strategic review. If IAC separates Angi (via spinoff, sale, or merger), two things happen: (1) the chronic Angi losses stop dragging consolidated EBITDA; (2) a cleanly separated DDM would attract media/internet specialist investors who currently don't model holdcos. This is the Diller playbook — it is how Match Group, Expedia, TripAdvisor, and Vimeo were created. The review is live.

**Barry Diller as a quality signal.** In SP's framework, management quality is a first-order input to the Quality grade. Diller has compounded capital at mid-teens IRR across internet cycles for 25 years. He has not sold IAC shares. The IAC structure is his life's work. This is the opposite of a founder who went on to other things.

---

#### What's Misunderstood

1. **DDM revenue decline is structural improvement, not structural decline.** The market reads declining DDM revenue as evidence of a broken business in an industry with secular headwinds. The correct read is that IAC is deliberately trading revenue for monetization quality — migrating from $2-3 RPM display ads to $15-25 RPM performance pages. Investors anchored to media revenue trends are applying the wrong mental model.

2. **Holdco structure creates artificial complexity.** IAC files a consolidated 10-K that combines DDM and Angi financials. Angi's losses (-$100M+ EBITDA) appear in the same line as DDM's improving profitability. No single analyst builds a sum-of-parts model with segment-level monetization assumptions. The result is that IAC trades as though it is a portfolio of mediocre assets when DDM is a genuinely dominant #1 digital publisher.

3. **Diller's track record is under-appreciated by this cohort of investors.** The analysts covering IAC today are mostly media coverage, not internet/holdco specialists. The capital allocation story — that Diller finds undervalued internet assets, improves them, and spins them off at full value — is not being fully credited in the price.

---

#### Key Risks

1. **DDM migration fails or takes longer than guided.** If Dotdash's content properties don't achieve the projected performance monetization lift, the thesis loses its primary valuation driver. The 3-5x RPM uplift is a management claim, not yet fully demonstrated at DDM scale.

2. **AI disrupts the content monetization model.** AI-generated content and AI search assistants (Google SGE, Perplexity) could structurally reduce organic search traffic to DDM properties, undermining performance affiliate clicks. This is the most important secular risk to monitor.

3. **Angi strategic review produces no clean outcome.** If Angi cannot be sold or spun at an acceptable value, IAC is stuck managing a chronically loss-making marketplace. Prolonged Angi losses continue to distort the consolidated picture.

4. **Holdco structure may persist.** If Diller doesn't follow through on Angi separation, the valuation discount could remain for years. Holdco discounts rarely compress without a catalyst.

---

#### What Would Prove Me Wrong in 90 Days

1. DDM's Q1 2026 earnings (if reporting in May) show performance monetization revenue declining rather than improving — meaning the migration is failing, not succeeding in the transition period.

2. IAC announces Angi strategic review is "ongoing with no changes to structure" with no timeline — signaling the catalyst is pushed out indefinitely.

3. A major traffic decline at DDM properties is disclosed, attributable to AI search (Google SGE) pulling organic visitors away from health, finance, or food verticals. A 15%+ decline in organic sessions at Investopedia or Verywell would require a fundamental model revision.

4. Diller announces significant share sales.

---

#### AI vs. Human Attribution

**What AI did:**
- Provided the EDGAR XBRL data structure for extracting DDM financials
- Summarized Dotdash's migration strategy from 10-K filings
- Flagged the Angi strategic review as a change event in the 8-K parser
- Helped draft the initial risk list which I then filtered for specificity

**What I did:**
- Read the SP letters and identified that IAC fits the CMCSA pattern (quality core + noisy adjacent asset + management track record)
- Identified the *specific* misunderstanding (DDM migration being read as decline not improvement) from reading DDM segment disclosures — AI's first draft of the thesis was generic ("holdco discount, good management")
- Applied judgment on Diller's capital allocation record as a Quality input
- Wrote the 90-day proof points from first principles

**Bonus — AI for ongoing research and thesis monitoring:**
- Set up an 8-K alert in the system for IAC/Angi (any Item 1.01, 2.01, or 8.01 filing signals Angi separation news)
- Build a DDM monetization tracker: scrape DDM investor day slides quarterly and use the LLM extractor to parse RPM/performance revenue disclosures
- Monitor Google Search Console trends for Investopedia and Verywell via SimilarWeb API (free tier) as a leading indicator of the AI search traffic headwind
- Run the ensemble LLM scorer on IAC quarterly to check if the Misunderstanding score is narrowing (i.e., the thesis is being recognized)

---

*This memo reflects my genuine analysis applying the Stoic Point framework. It does not constitute investment advice.*

---

*Yashu Sajja | Cornell Dyson '27 | Stoic Point Capital Summer Intern 2026*
