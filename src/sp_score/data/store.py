"""
DuckDB persistence layer for factor scores and fundamental cache.

Provides upsert-on-conflict writes and dated queries so that re-runs on the same
asof_date overwrite stale rows rather than duplicating them.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import polars as pl
from loguru import logger

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cik_ticker (
    cik        INTEGER PRIMARY KEY,
    ticker     VARCHAR NOT NULL,
    title      VARCHAR,
    sic        INTEGER
);

CREATE TABLE IF NOT EXISTS fundamentals_cache (
    cik              INTEGER NOT NULL,
    ticker           VARCHAR,
    fy               INTEGER NOT NULL,
    period_end       DATE,
    revenue          DOUBLE,
    gross_profit     DOUBLE,
    ebit             DOUBLE,
    interest_expense DOUBLE,
    pretax_income    DOUBLE,
    income_tax       DOUBLE,
    net_income       DOUBLE,
    cfo              DOUBLE,
    capex            DOUBLE,
    assets           DOUBLE,
    equity           DOUBLE,
    total_debt       DOUBLE,
    cash             DOUBLE,
    fetched_at       TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (cik, fy)
);

CREATE TABLE IF NOT EXISTS factor_scores (
    ticker                  VARCHAR NOT NULL,
    cik                     INTEGER,
    asof_date               DATE    NOT NULL,
    peer_group              VARCHAR,
    roic                    DOUBLE,
    gross_profit_to_assets  DOUBLE,
    fcf_margin              DOUBLE,
    gross_margin            DOUBLE,
    interest_coverage       DOUBLE,
    cfo_to_assets           DOUBLE,
    accruals                DOUBLE,
    revenue_cagr_3y         DOUBLE,
    qmj_quality_z           DOUBLE,
    quality_grade           VARCHAR,
    quality_score_0_to_1    DOUBLE,
    quality_rationale       VARCHAR,
    -- Misunderstanding pillar
    short_interest_pct      DOUBLE,
    analyst_dispersion      DOUBLE,
    coverage_count          INTEGER,
    ev_ebitda               DOUBLE,
    insider_cluster_buy     BOOLEAN,
    activist_13d            BOOLEAN,
    change_events_180d      VARCHAR,  -- JSON array
    misunderstanding_z      DOUBLE,
    misunderstanding_grade  VARCHAR,
    misunderstanding_score_0_to_1 DOUBLE,
    -- Self-Knowledge pillar
    sk_excluded             BOOLEAN,
    sk_exclusion_reasons    VARCHAR,  -- JSON array
    sk_grade                VARCHAR,
    sk_score_0_to_1         DOUBLE,
    sk_business_complexity  DOUBLE,
    sk_archetype_tags       VARCHAR,  -- JSON array
    -- Composite
    composite_score         DOUBLE,
    composite_letter        VARCHAR,
    final_action            VARCHAR,
    pillar_dispersion       DOUBLE,
    -- LLM enrichment
    one_paragraph_summary   VARCHAR,
    -- SK sub-metric inputs
    sbc_ratio               DOUBLE,
    ipo_years_ago           DOUBLE,
    -- SP Score rubric (0-100, 5 components)
    market_cap              DOUBLE,
    ce_score                DOUBLE,
    q_points                DOUBLE,
    m_points                DOUBLE,
    sk_points               DOUBLE,
    spf_score               DOUBLE,
    spf_reasoning           VARCHAR,
    red_flag_penalty        DOUBLE,
    sp_score                DOUBLE,
    analyst_notes           VARCHAR,
    created_at              TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (ticker, asof_date)
);
"""

# All known columns in factor_scores (excluding PK and created_at)
_FACTOR_SCORE_COLUMNS = [
    "ticker", "cik", "asof_date", "peer_group",
    "roic", "gross_profit_to_assets", "fcf_margin", "gross_margin",
    "interest_coverage", "cfo_to_assets", "accruals", "revenue_cagr_3y",
    "qmj_quality_z", "quality_grade", "quality_score_0_to_1", "quality_rationale",
    "short_interest_pct", "analyst_dispersion", "coverage_count", "ev_ebitda",
    "insider_cluster_buy", "activist_13d", "change_events_180d",
    "misunderstanding_z", "misunderstanding_grade", "misunderstanding_score_0_to_1",
    "sk_excluded", "sk_exclusion_reasons", "sk_grade", "sk_score_0_to_1",
    "sk_business_complexity", "sk_archetype_tags",
    "composite_score", "composite_letter", "final_action", "pillar_dispersion",
    "one_paragraph_summary",
    "sbc_ratio", "ipo_years_ago",
    "market_cap", "ce_score", "q_points", "m_points", "sk_points",
    "spf_score", "spf_reasoning", "red_flag_penalty", "sp_score", "analyst_notes",
]

# Migration: add misunderstanding columns to pre-existing databases
_MIGRATION_SQL = """
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS short_interest_pct DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS analyst_dispersion DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS coverage_count INTEGER;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS ev_ebitda DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS insider_cluster_buy BOOLEAN;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS activist_13d BOOLEAN;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS change_events_180d VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS misunderstanding_z DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS misunderstanding_grade VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS misunderstanding_score_0_to_1 DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sk_excluded BOOLEAN;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sk_exclusion_reasons VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sk_grade VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sk_score_0_to_1 DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sk_business_complexity DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sk_archetype_tags VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS composite_score DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS composite_letter VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS final_action VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS pillar_dispersion DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS quality_rationale VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS one_paragraph_summary VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS market_cap DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS ce_score DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS q_points DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS m_points DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sk_points DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS spf_score DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS spf_reasoning VARCHAR;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sp_score DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS sbc_ratio DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS ipo_years_ago DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS red_flag_penalty DOUBLE;
ALTER TABLE factor_scores ADD COLUMN IF NOT EXISTS analyst_notes VARCHAR;
"""


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = duckdb.connect(str(db_path))
        self._conn.execute(_SCHEMA_SQL)
        self._conn.execute(_MIGRATION_SQL)
        logger.debug(f"Store opened at {db_path}")

    def upsert_factor_scores(self, df: pl.DataFrame) -> None:
        # Only insert columns that exist in both the DataFrame and the known schema
        cols = [c for c in _FACTOR_SCORE_COLUMNS if c in df.columns]
        non_pk = [c for c in cols if c not in ("ticker", "asof_date")]
        col_list = ", ".join(cols)
        update_set = ", ".join(f"{c} = excluded.{c}" for c in non_pk)
        sql = (
            f"INSERT INTO factor_scores ({col_list}) "
            f"SELECT {col_list} FROM _fs_stage "
            f"ON CONFLICT (ticker, asof_date) DO UPDATE SET {update_set}"
        )
        self._conn.register("_fs_stage", df.to_arrow())
        self._conn.execute(sql)
        self._conn.unregister("_fs_stage")
        logger.info(f"Upserted {len(df)} factor score rows")

    def query_factor_scores(self, asof_date: date | None = None) -> pl.DataFrame:
        if asof_date:
            return self._conn.execute(
                "SELECT * FROM factor_scores WHERE asof_date = ? ORDER BY quality_score_0_to_1 DESC",
                [asof_date],
            ).pl()
        return self._conn.execute(
            "SELECT * FROM factor_scores ORDER BY asof_date DESC, quality_score_0_to_1 DESC"
        ).pl()

    def query_fundamentals(self, cik: int) -> pl.DataFrame:
        return self._conn.execute(
            "SELECT * FROM fundamentals_cache WHERE cik = ? ORDER BY fy",
            [cik],
        ).pl()

    def upsert_fundamentals(self, df: pl.DataFrame) -> None:
        self._conn.register("_fund_stage", df.to_arrow())
        self._conn.execute("""
            INSERT INTO fundamentals_cache
            SELECT * FROM _fund_stage
            ON CONFLICT (cik, fy) DO UPDATE SET
                revenue = excluded.revenue,
                assets  = excluded.assets,
                fetched_at = current_timestamp
        """)
        self._conn.unregister("_fund_stage")

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *_) -> None:
        self.close()
