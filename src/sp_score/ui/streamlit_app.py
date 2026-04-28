"""
SP Score Dashboard

Run:
    streamlit run src/sp_score/ui/streamlit_app.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from sp_score.data.store import Store

ANNOTATIONS_PATH = Path(__file__).parents[3] / "data" / "ticker_annotations.json"

DB_PATH = Path(__file__).parents[3] / "data" / "screen.duckdb"

# Grade ordering for colour mapping
_GRADE_ORDER = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "D"]
_ACTION_COLOURS = {
    "BUY_CANDIDATE": "#1a7a4a",
    "DEEP_DIVE":     "#2e86ab",
    "WATCH":         "#f6ae2d",
    "MONITOR":       "#f4a261",
    "REJECT":        "#e84855",
}
_GRADE_COLOURS = {
    "A+": "#1a7a4a", "A": "#2d9e6b", "A-": "#56c487",
    "B+": "#2e86ab", "B": "#5ba4c7", "B-": "#8dc2e0",
    "C+": "#f6ae2d", "C": "#f9cc75",
    "D":  "#e84855",
}


def _load_data(days_back: int = 1) -> pd.DataFrame:
    if not DB_PATH.exists():
        return pd.DataFrame()
    with Store(DB_PATH) as store:
        df = store.query_factor_scores().to_pandas()
    if df.empty:
        return df
    cutoff = date.today() - timedelta(days=days_back - 1)
    df["asof_date"] = pd.to_datetime(df["asof_date"]).dt.date
    return df[df["asof_date"] >= cutoff].copy()


def _colour_grade(grade: str) -> str:
    return _GRADE_COLOURS.get(grade, "#888888")


def _render_grade_badge(grade: str) -> str:
    colour = _colour_grade(grade)
    return f'<span style="background:{colour};color:white;padding:2px 8px;border-radius:4px;font-weight:bold">{grade}</span>'


def _render_action_badge(action: str) -> str:
    colour = _ACTION_COLOURS.get(action, "#888888")
    return f'<span style="background:{colour};color:white;padding:2px 8px;border-radius:4px;font-weight:bold">{action}</span>'


# ---------------------------------------------------------------------------
# Page: Dashboard
# ---------------------------------------------------------------------------

def page_dashboard(df: pd.DataFrame):
    st.title("SP Score — SMID-Cap Screen")
    st.caption(f"Data as of: {df['asof_date'].max() if not df.empty else 'N/A'}")

    if df.empty:
        st.warning("No data yet. Run `python -m sp_score.screen.daily` then `python -m sp_score.screen.pipeline`.")
        return

    # Filters in sidebar
    with st.sidebar:
        st.header("Filters")
        actions = ["ALL"] + [a for a in ["BUY_CANDIDATE", "DEEP_DIVE", "WATCH", "MONITOR", "REJECT"] if a in df.get("final_action", pd.Series()).unique().tolist()]
        selected_action = st.selectbox("Final Action", actions)

        grades = ["ALL"] + [g for g in _GRADE_ORDER if g in df.get("composite_letter", pd.Series()).unique().tolist()]
        selected_grade = st.selectbox("Composite Grade", grades)

        show_excluded = st.checkbox("Show SK-Excluded", value=False)

    filtered = df.copy()
    if "sk_excluded" in filtered.columns and not show_excluded:
        filtered = filtered[filtered["sk_excluded"].fillna(False) == False]
    if selected_action != "ALL" and "final_action" in filtered.columns:
        filtered = filtered[filtered["final_action"] == selected_action]
    if selected_grade != "ALL" and "composite_letter" in filtered.columns:
        filtered = filtered[filtered["composite_letter"] == selected_grade]

    # KPI row
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Screened", len(df))
    for action, col in zip(["BUY_CANDIDATE", "DEEP_DIVE", "WATCH", "MONITOR"], [col2, col3, col4, col5]):
        count = len(df[df["final_action"] == action]) if "final_action" in df.columns else 0
        col.metric(action.replace("_", " ").title(), count)

    st.divider()

    # Grade heatmap
    if "quality_grade" in df.columns and "misunderstanding_grade" in df.columns and "sk_grade" in df.columns:
        st.subheader("Pillar Grade Heatmap")
        heatmap_df = df[["ticker", "quality_grade", "misunderstanding_grade", "sk_grade"]].copy()
        for col in ["quality_grade", "misunderstanding_grade", "sk_grade"]:
            heatmap_df[col] = heatmap_df[col].fillna("D")
        heatmap_df = heatmap_df.set_index("ticker")
        # Show as styled table
        def colour_cell(val):
            c = _GRADE_COLOURS.get(val, "#888888")
            return f"background-color: {c}; color: white; font-weight: bold; text-align: center"
        styled = heatmap_df.head(30).style.map(colour_cell)
        st.dataframe(styled, use_container_width=True)

    st.divider()

    # Candidates table
    st.subheader(f"Candidates ({len(filtered)} shown)")
    display_cols = [
        c for c in [
            "ticker", "sp_score", "final_action",
            "ce_score", "q_points", "m_points", "sk_points", "spf_score",
            "quality_grade", "misunderstanding_grade", "sk_grade",
            "roic", "fcf_margin", "short_interest_pct",
        ] if c in filtered.columns
    ]
    sort_col = "sp_score" if "sp_score" in filtered.columns else "composite_score"
    if display_cols:
        tbl = filtered[display_cols].sort_values(sort_col, ascending=False) if sort_col in filtered.columns else filtered[display_cols]
        st.dataframe(tbl, use_container_width=True, height=400)


# ---------------------------------------------------------------------------
# Page: Drill-Down Memo
# ---------------------------------------------------------------------------

def page_drilldown(df: pd.DataFrame):
    st.title("Drill-Down Memo")

    if df.empty:
        st.warning("No data loaded.")
        return

    tickers = sorted(df["ticker"].unique().tolist())
    selected = st.selectbox("Select Ticker", tickers)

    row = df[df["ticker"] == selected]
    if row.empty:
        st.error("Ticker not found in current data.")
        return

    r = row.iloc[0]

    # Header
    action = r.get("final_action", "—")
    sp_total = r.get("sp_score")
    composite = r.get("composite_letter", "—")
    col1, col2, col3 = st.columns(3)
    col1.markdown(f"**Ticker:** {selected}")
    col2.markdown(f"**Final Action:** {_render_action_badge(action)}", unsafe_allow_html=True)
    if sp_total is not None:
        col3.metric("SP Score", f"{sp_total:.1f} / 100")
    else:
        col3.markdown(f"**Composite:** {_render_grade_badge(composite)}", unsafe_allow_html=True)

    # SP Score component breakdown
    if sp_total is not None:
        ce = r.get("ce_score", 0) or 0
        q  = r.get("q_points", 0) or 0
        m  = r.get("m_points", 0) or 0
        sk = r.get("sk_points", 0) or 0
        spf = r.get("spf_score", 0) or 0
        rfp = r.get("red_flag_penalty", 0) or 0
        cols = st.columns(6)
        cols[0].metric("Change Event", f"{ce:.0f}/30", help="quant + LLM hidden value, catalyst clock, restructuring")
        cols[1].metric("Quality", f"{q:.0f}/25", help="quant + LLM moat source, capital allocation")
        cols[2].metric("Misunderstanding", f"{m:.0f}/25", help="quant + LLM expectations gap, narrative divergence")
        cols[3].metric("Self-Knowledge", f"{sk:.0f}/10", help="quant + LLM pre-mortem")
        cols[4].metric("SP Fit", f"{spf:.0f}/10", help="quant + LLM name similarity, investor overlap")
        if rfp > 0:
            cols[5].metric("Red Flag Penalty", f"-{rfp:.0f}", delta=f"-{rfp:.0f}", delta_color="inverse")

    st.divider()

    # Three pillars side by side
    c1, c2, c3 = st.columns(3)
    with c1:
        st.subheader("Quality")
        g = r.get("quality_grade", "—")
        st.markdown(_render_grade_badge(g), unsafe_allow_html=True)
        st.metric("Score", f"{r.get('quality_score_0_to_1', 0):.2f}")
        st.metric("ROIC", f"{r.get('roic', 0) * 100:.1f}%" if r.get("roic") else "—")
        st.metric("FCF Margin", f"{r.get('fcf_margin', 0) * 100:.1f}%" if r.get("fcf_margin") else "—")
        st.metric("Rev CAGR 3Y", f"{r.get('revenue_cagr_3y', 0) * 100:.1f}%" if r.get("revenue_cagr_3y") else "—")

    with c2:
        st.subheader("Misunderstanding")
        g = r.get("misunderstanding_grade", "—")
        st.markdown(_render_grade_badge(g), unsafe_allow_html=True)
        st.metric("Score", f"{r.get('misunderstanding_score_0_to_1', 0):.2f}")
        si = r.get("short_interest_pct")
        st.metric("Short Interest", f"{si * 100:.1f}%" if si else "—")
        cov = r.get("coverage_count")
        st.metric("Analyst Coverage", str(cov) if cov else "—")
        ev = r.get("ev_ebitda")
        st.metric("EV/EBITDA", f"{ev:.1f}x" if ev else "—")

    with c3:
        st.subheader("Self-Knowledge")
        g = r.get("sk_grade", "—")
        st.markdown(_render_grade_badge(g), unsafe_allow_html=True)
        sk_pts = r.get("sk_points")
        st.metric("Points", f"{sk_pts:.0f}/10" if sk_pts is not None else "—")
        excluded = r.get("sk_excluded", False)
        if excluded:
            reasons = json.loads(r.get("sk_exclusion_reasons") or "[]")
            st.error(f"EXCLUDED: {', '.join(reasons)}")
        complexity = r.get("sk_business_complexity")
        st.metric("Business Complexity", f"{complexity:.2f}" if complexity is not None else "—",
                  help="0=simple, 1=opaque. Drives understandability sub-score.")
        sbc = r.get("sbc_ratio")
        st.metric("SBC / Revenue", f"{sbc:.1%}" if sbc is not None else "—",
                  help="Stock-based comp as % of revenue. >15% penalises SK score.")
        ipo_yrs = r.get("ipo_years_ago")
        st.metric("Years Public", f"{ipo_yrs:.1f}" if ipo_yrs is not None else "—",
                  help="Years since IPO. ≥10yr = max track-record depth.")
        tags_raw = r.get("sk_archetype_tags")
        tags = json.loads(tags_raw) if tags_raw else []
        if tags:
            st.write("**Archetype tags:**", ", ".join(tags))

    st.divider()

    # Stoic Point Fit reasoning
    spf_reasoning = r.get("spf_reasoning")
    if spf_reasoning and spf_reasoning != "No data":
        spf_pts = r.get("spf_score", 0) or 0
        st.subheader(f"Stoic Point Fit  ({spf_pts:.0f}/10)")
        for line in spf_reasoning.split(";"):
            line = line.strip()
            if line:
                st.markdown(f"- {line}")
        st.divider()

    # Change events
    events_raw = r.get("change_events_180d")
    events = json.loads(events_raw) if events_raw else []
    if events:
        st.subheader("8-K Change Events (180d)")
        for ev in events:
            st.markdown(f"- `{ev}`")

    # LLM rationales (from annotations — populated by sp_enrich.py)
    ann_data = _load_annotations_raw()
    ann = {k: v for k, v in ann_data.get(selected, {}).items()}
    has_llm = any(ann.get(f"{'ce' if i==0 else 'q' if i==1 else 'm' if i==2 else 'sk' if i==3 else 'spf'}_rationale")
                  for i in range(5))
    if has_llm:
        with st.expander("LLM Sub-Metric Rationales", expanded=False):
            for label, key in [
                ("Change Event", "ce_rationale"),
                ("Quality", "q_rationale"),
                ("Misunderstanding", "m_rationale"),
                ("Self-Knowledge", "sk_rationale"),
                ("Stoic Point Fit", "spf_rationale"),
            ]:
                txt = ann.get(key)
                if txt:
                    st.markdown(f"**{label}:** {txt}")

    # Auto-generated rationale
    rationale_text = _generate_rationale(r, ann)
    action = r.get("final_action", "REJECT")
    if action != "REJECT":
        st.subheader("Why Spend Time Here")
        st.success(rationale_text)
    else:
        st.subheader("Why We Pass")
        st.error(rationale_text)

    # Analyst notes (from ticker_annotations.json)
    notes = r.get("analyst_notes") or ann.get("analyst_notes")
    if notes:
        st.subheader("Analyst Notes")
        st.info(notes)


# ---------------------------------------------------------------------------
# Page: Annotation Editor
# ---------------------------------------------------------------------------

def _load_annotations_raw() -> dict:
    if ANNOTATIONS_PATH.exists():
        try:
            return json.loads(ANNOTATIONS_PATH.read_text())
        except Exception:
            return {}
    return {}


def _save_annotations(data: dict) -> None:
    ANNOTATIONS_PATH.write_text(json.dumps(data, indent=2))


def page_annotations(df: pd.DataFrame):
    st.title("Annotation Editor")
    st.caption(
        "Paste AI scores here after running prompts from `prompts/sp_screen_prompt.md`. "
        "Re-run `python -m sp_score.screen.pipeline` after saving."
    )

    ann_data = _load_annotations_raw()

    # Show prompt links
    with st.expander("Prompt files (copy-paste into Claude / ChatGPT / Perplexity)", expanded=False):
        st.markdown("""
**Step 1 — Screen prompt** (`prompts/sp_screen_prompt.md`):
Run in **Claude** or **ChatGPT**. Replace `[TICKER]` with the stock ticker.
Produces 5 dimension scores (0-10) + JSON annotation block.

**Step 2 — CE deep-dive** (`prompts/ce_deep_dive_prompt.md`):
Run in **Perplexity** (web search on) for any CE score ≥ 6.
Produces granular sub-metric scores (0-3 each). Merge into annotation.

**Recommended models by task:**
- Initial screen → Claude (best structured reasoning)
- CE deep-dive → Perplexity Deep Research (grounded in real filings/news)
- Cross-check → ChatGPT with browsing
- Red flag check → Gemini Deep Research
        """)

    tickers = sorted(df["ticker"].unique().tolist()) if not df.empty else []
    if not tickers:
        st.warning("No tickers loaded. Run the screen first.")
        return

    selected = st.selectbox("Select Ticker", tickers)
    existing = ann_data.get(selected, {})
    ls = existing.get("llm_scores", {})
    ce_sub = existing.get("ce_sub_metrics", {})

    with st.form("annotation_form"):
        st.subheader(f"AI Scores for {selected}  (0–10 each)")
        st.caption("Fill from AI output. CE deep-dive sub-metrics override the CE score if provided.")

        sc1, sc2, sc3 = st.columns(3)
        q_score    = sc1.number_input("Quality (0-10)", 0, 10, int(ls.get("quality", 0)))
        m_score    = sc2.number_input("Misunderstanding (0-10)", 0, 10, int(ls.get("misunderstanding", 0)))
        ce_score   = sc3.number_input("Change Event (0-10)", 0, 10, int(ls.get("change_event", 0)))

        sc4, sc5, sc6 = st.columns(3)
        sk_score   = sc4.number_input("Self-Knowledge (0-10)", 0, 10, int(ls.get("self_knowledge", 0)))
        spf_score  = sc5.number_input("Stoic Fit (0-10)", 0, 10, int(ls.get("stoic_fit", 0)))
        rfp_score  = sc6.number_input("Red Flag Penalty (0-10)", 0, 10, int(ls.get("red_flag_penalty", 0)),
                        help="≥5 forces REJECT regardless of other scores")

        st.subheader("CE Deep-Dive Sub-Metrics (optional, from ce_deep_dive_prompt.md)")
        st.caption("If filled, these replace the CE score above for the change event component.")
        dc1, dc2, dc3 = st.columns(3)
        hv_pts = dc1.number_input("Hidden Value / SOTP (0-3)", 0, 3, int(ce_sub.get("hidden_value_pts", 0)))
        cc_pts = dc2.number_input("Catalyst Clock (0-3)", 0, 3, int(ce_sub.get("catalyst_clock_pts", 0)))
        rs_pts = dc3.number_input("Restructuring Evidence (0-3)", 0, 3, int(ce_sub.get("restructuring_pts", 0)))

        st.subheader("Context")
        ce_tags_default = ", ".join(existing.get("ce_extra_tags", []))
        ce_tags_input = st.text_input(
            "CE Event Tags (comma-separated)",
            value=ce_tags_default,
            help="spinoff_or_divestiture, new_ceo, post_activist, restatement",
        )
        key_ce = st.text_input("Key Change Event", value=existing.get("key_change_event", ""),
            help="One sentence: what is the event and expected timing")
        why_mis = st.text_input("Why Misunderstood", value=existing.get("why_misunderstood", ""),
            help="What stale narrative is anchoring the stock")
        notes = st.text_area("Analyst Notes / Full Memo", value=existing.get("analyst_notes", ""),
            height=150, help="3-5 sentences: event, thesis, expectations gap, catalysts, key risks")

        submitted = st.form_submit_button("Save Annotation")
        if submitted:
            ann = ann_data.get(selected, {})
            ann["llm_scores"] = {
                "quality": q_score, "misunderstanding": m_score, "change_event": ce_score,
                "self_knowledge": sk_score, "stoic_fit": spf_score, "red_flag_penalty": rfp_score,
            }
            if hv_pts or cc_pts or rs_pts:
                ann["ce_sub_metrics"] = {
                    "hidden_value_pts": hv_pts,
                    "catalyst_clock_pts": cc_pts,
                    "restructuring_pts": rs_pts,
                }
            ann["ce_extra_tags"] = [t.strip() for t in ce_tags_input.split(",") if t.strip()]
            if key_ce: ann["key_change_event"] = key_ce
            if why_mis: ann["why_misunderstood"] = why_mis
            if notes: ann["analyst_notes"] = notes
            ann_data[selected] = ann
            _save_annotations(ann_data)
            st.success(f"Saved. Now run: `python -m sp_score.screen.pipeline {selected}`")

    # Summary table
    annotated = {k: v for k, v in ann_data.items() if not k.startswith("_")}
    if annotated:
        st.divider()
        st.subheader("All Annotations")
        rows = []
        for t, a in annotated.items():
            ls2 = a.get("llm_scores", {})
            rows.append({
                "ticker": t,
                "quality": ls2.get("quality", "—"),
                "misund.": ls2.get("misunderstanding", "—"),
                "CE": ls2.get("change_event", "—"),
                "SK": ls2.get("self_knowledge", "—"),
                "fit": ls2.get("stoic_fit", "—"),
                "red_flag": ls2.get("red_flag_penalty", 0),
                "ce_tags": ", ".join(a.get("ce_extra_tags", [])),
                "key_event": (a.get("key_change_event", "") or "")[:60],
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True)


# ---------------------------------------------------------------------------
# Auto-generated rationale
# ---------------------------------------------------------------------------

def _generate_rationale(r: pd.Series, ann: dict) -> str:
    """
    Build a 2-4 sentence rationale explaining why to pursue or skip a name,
    derived entirely from structured score data and annotation fields.
    """
    ticker      = r.get("ticker", "")
    action      = r.get("final_action", "REJECT")
    sp          = r.get("sp_score") or 0
    q_pts       = r.get("q_points") or 0
    ce          = r.get("ce_score") or 0
    m           = r.get("m_points") or 0
    sk          = r.get("sk_points") or 0
    rfp         = r.get("red_flag_penalty") or 0
    q_grade     = r.get("quality_grade") or "—"
    sk_excluded = bool(r.get("sk_excluded"))
    sk_reasons  = json.loads(r.get("sk_exclusion_reasons") or "[]")
    key_event   = ann.get("key_change_event", "")
    why_mis     = ann.get("why_misunderstood", "")
    notes       = ann.get("analyst_notes", "")

    # Pull first sentence of analyst_notes as the thesis hook
    notes_first = notes.split(".")[0].strip() + "." if notes else ""

    if action != "REJECT":
        # Lead: score headline + strongest component
        components = {"Change Event": ce, "Quality": q_pts, "Misunderstanding": m, "Self-Knowledge": sk}
        strongest = max(components, key=components.get)
        sentences = [
            f"{ticker} scores {sp:.0f}/100 ({action.replace('_', ' ').title()}) "
            f"with {q_grade} quality and its strongest pillar being {strongest} ({components[strongest]:.0f} pts)."
        ]
        # Change event hook
        if key_event:
            sentences.append(key_event.split(".")[0].strip() + ".")
        elif ce >= 15:
            sentences.append(f"A change event score of {ce:.0f}/30 suggests a concrete catalyst worth investigating.")
        # Misunderstanding angle
        if why_mis:
            sentences.append(why_mis.split(".")[0].strip() + ".")
        elif m >= 12:
            sentences.append(f"The misunderstanding score ({m:.0f}/25) indicates an articulable gap between consensus and fundamentals.")
        # Thesis hook from notes
        if notes_first and len(sentences) < 4:
            sentences.append(notes_first)
        return " ".join(sentences[:4])

    else:
        # Lead: primary reason for rejection
        if sk_excluded:
            reason = f"excluded from SP's circle of competence ({', '.join(sk_reasons[:2]) if sk_reasons else 'sector screen'})"
        elif rfp >= 5:
            reason = f"a red flag penalty of {rfp:.0f} (governance, structure, or fraud risk above the hard-stop threshold)"
        elif q_pts < 8:
            reason = f"insufficient quality ({q_grade}, {q_pts:.0f}/25 quality points — below the 8-point gate)"
        else:
            reason = f"a composite SP Score of {sp:.0f}/100 below the 40-point monitor threshold"

        sentences = [f"{ticker} is passed due to {reason}."]

        # Add the main deficiency
        components = {"Change Event": ce, "Quality": q_pts, "Misunderstanding": m}
        weakest = min(components, key=components.get)
        if components[weakest] < 8:
            sentences.append(
                f"{weakest} is the weakest pillar at {components[weakest]:.0f} pts, "
                f"limiting the overall score regardless of other factors."
            )
        # Pull counterpoint from notes if exists
        if notes_first:
            sentences.append(f"Context: {notes_first}")
        # What would change the view
        if key_event and rfp < 5 and not sk_excluded:
            sentences.append(
                f"Could re-enter the screen if the change event resolves positively: "
                f"{key_event.split('.')[0].strip()}."
            )
        return " ".join(sentences[:4])


# ---------------------------------------------------------------------------
# Page: Add New Ticker
# ---------------------------------------------------------------------------

_SCREEN_PROMPT_PATH = Path(__file__).parents[3] / "prompts" / "sp_screen_prompt.md"
_CE_PROMPT_PATH     = Path(__file__).parents[3] / "prompts" / "ce_deep_dive_prompt.md"
_PROJECT_ROOT       = Path(__file__).parents[3]


def _run_cmd(cmd: list[str]) -> tuple[int, str, str]:
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(_PROJECT_ROOT))
    return result.returncode, result.stdout, result.stderr


def page_add_ticker(_df: pd.DataFrame):
    st.title("Add New Ticker")
    st.caption("Full workflow to onboard a new ticker from scratch into the SP Score system.")

    ann_data = _load_annotations_raw()

    # ── Step 1: Fetch quant data ────────────────────────────────────────────
    st.subheader("Step 1 — Fetch Quant Data from EDGAR")
    st.markdown(
        "Pulls fundamentals, misunderstanding signals, and change events for the ticker. "
        "Takes ~10–30 seconds."
    )
    col1, col2 = st.columns([2, 1])
    ticker_input = col1.text_input("Ticker Symbol", placeholder="e.g. AAPL").strip().upper()

    fetch_clicked = col2.button("Fetch Quant Data", type="primary", disabled=not ticker_input)
    if fetch_clicked and ticker_input:
        with st.spinner(f"Fetching quant data for {ticker_input}…"):
            rc, out, err = _run_cmd(
                ["uv", "run", "python", "-m", "sp_score.screen.daily", ticker_input]
            )
        if rc == 0:
            st.success(f"Quant data fetched for {ticker_input}.")
            if out.strip():
                st.code(out.strip(), language="text")
        else:
            st.error("daily.py failed — check the error below.")
            st.code(err or out, language="text")

    st.divider()

    # ── Step 2: Run AI screen prompt ────────────────────────────────────────
    st.subheader("Step 2 — Run the Screen Prompt (AI)")
    st.markdown(
        "Copy the prompt below, paste it into **Claude** or **ChatGPT**, replace `[TICKER]` with "
        f"`{ticker_input or 'YOUR_TICKER'}`, and paste the JSON output in Step 3."
    )
    if _SCREEN_PROMPT_PATH.exists():
        prompt_text = _SCREEN_PROMPT_PATH.read_text()
        with st.expander("sp_screen_prompt.md — click to expand / copy", expanded=False):
            st.code(prompt_text, language="markdown")
    else:
        st.warning(f"Prompt file not found at {_SCREEN_PROMPT_PATH}")

    st.divider()

    # ── Step 3: Paste annotation JSON ───────────────────────────────────────
    st.subheader("Step 3 — Paste Annotation JSON")
    st.markdown(
        "Paste the full JSON block returned by the AI. Accepted formats:\n"
        "- `{ \"llm_scores\": {...}, \"analyst_notes\": \"...\", ... }` (screen output)\n"
        "- `{ \"ce_sub_metrics\": {...}, \"ce_deep_dive_notes\": \"...\" }` (CE deep-dive)\n\n"
        "If you already have a CE deep-dive result, paste it here too — the system merges both."
    )

    existing_raw = json.dumps(ann_data.get(ticker_input, {}), indent=2) if ticker_input else ""
    json_input = st.text_area(
        "Paste annotation JSON here",
        value=existing_raw,
        height=250,
        placeholder='{\n  "llm_scores": { "quality": 7, "misunderstanding": 8, ... },\n  "analyst_notes": "..."\n}',
    )

    save_ann = st.button("Save Annotation", disabled=not (ticker_input and json_input.strip()))
    if save_ann:
        try:
            new_ann = json.loads(json_input)
            existing = ann_data.get(ticker_input, {})
            # Deep-merge: ce_sub_metrics / ce_extra_tags / llm_scores each update independently
            for key in ("llm_scores", "ce_sub_metrics"):
                if key in new_ann:
                    existing[key] = {**existing.get(key, {}), **new_ann.pop(key)}
            existing.update(new_ann)
            ann_data[ticker_input] = existing
            _save_annotations(ann_data)
            st.success(f"Annotation saved for {ticker_input}.")
        except json.JSONDecodeError as e:
            st.error(f"Invalid JSON: {e}")

    st.divider()

    # ── Step 4: CE deep-dive (optional) ─────────────────────────────────────
    with st.expander("Step 4 (optional) — CE Deep-Dive for CE ≥ 7", expanded=False):
        st.markdown(
            "If the AI screen gave a CE score ≥ 7, run the deep-dive prompt in **Perplexity Deep Research** "
            "for a grounded analysis. Paste the `ce_sub_metrics` block back into Step 3 above."
        )
        if _CE_PROMPT_PATH.exists():
            st.code(_CE_PROMPT_PATH.read_text(), language="markdown")
        else:
            st.warning(f"Prompt not found at {_CE_PROMPT_PATH}")

    st.divider()

    # ── Step 5: Run pipeline ─────────────────────────────────────────────────
    st.subheader("Step 5 — Score & Persist")
    st.markdown(
        "Once quant data and annotation are saved, run the pipeline to compute the final SP Score."
    )
    run_pipeline = st.button(
        f"Run Pipeline for {ticker_input or '…'}",
        type="primary",
        disabled=not ticker_input,
    )
    if run_pipeline and ticker_input:
        with st.spinner(f"Running pipeline for {ticker_input}…"):
            rc, out, err = _run_cmd(
                ["uv", "run", "python", "-m", "sp_score.screen.pipeline", ticker_input]
            )
        if rc == 0:
            st.success(f"Pipeline complete for {ticker_input}. Switch to Dashboard or Drill-Down to view.")
            if out.strip():
                st.code(out.strip(), language="text")
        else:
            st.error("pipeline.py failed.")
            st.code(err or out, language="text")

    # ── Summary of current annotation ────────────────────────────────────────
    if ticker_input and ticker_input in ann_data:
        st.divider()
        st.subheader(f"Current annotation for {ticker_input}")
        st.json(ann_data[ticker_input])


# ---------------------------------------------------------------------------
# App entry point
# ---------------------------------------------------------------------------

def main():
    st.set_page_config(
        page_title="SP Score",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    with st.sidebar:
        st.image("https://img.icons8.com/color/96/stock-share.png", width=60)
        st.title("SP Score")
        st.caption("Stoic Point Capital")
        st.divider()
        page = st.radio("Navigation", ["Dashboard", "Drill-Down Memo", "Annotate", "Add Ticker"])
        st.divider()
        days_back = st.slider("Days of history", 1, 30, 1)

    df = _load_data(days_back=days_back)

    if page == "Dashboard":
        page_dashboard(df)
    elif page == "Drill-Down Memo":
        page_drilldown(df)
    elif page == "Annotate":
        page_annotations(df)
    else:
        page_add_ticker(df)


if __name__ == "__main__":
    main()
