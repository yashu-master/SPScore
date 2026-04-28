"""
Screening pipeline: daily quant fetch → LLM enrichment → composite SP Score.

Entry points:
  daily.py      — fetch fundamentals and compute quant factor scores
  sp_enrich.py  — LLM enrichment pass (optional; requires at least one LLM API key)
  pipeline.py   — final composite scoring and DuckDB persistence
"""
from __future__ import annotations
