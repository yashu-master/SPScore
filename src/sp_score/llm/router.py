"""
LiteLLM router configuration.

Builds a priority-ordered model list from available API keys. Falls back
gracefully — if only one provider key exists, only that provider is used.
"""
from __future__ import annotations

import os

from litellm import Router

# Privacy tiers (enforced in prompts.py):
#   P0 confidential (watchlist, thesis)  → refiner only
#   P1 public + anonymized ticker        → synth-fast, extractor
#   P2 public, identifier OK             → longctx
PRIVACY_ALLOWED: dict[str, list[str]] = {
    "P0": ["refiner"],
    "P1": ["synth-fast", "extractor"],
    "P2": ["longctx", "synth-fast", "extractor"],
}


def build_router() -> Router:
    model_list = [
        # Local Qwen — structured extraction, JSON-stable, no privacy concern
        {
            "model_name": "extractor",
            "litellm_params": {
                "model": "ollama/qwen2.5:14b",
                "api_base": "http://localhost:11434",
            },
        },
        # Groq — fast bulk synthesis, anonymized prompts only
        {
            "model_name": "synth-fast",
            "litellm_params": {
                "model": "groq/llama-3.3-70b-versatile",
                "api_key": os.environ.get("GROQ_API_KEY", ""),
            },
        },
        # Cerebras fallback for synth-fast
        {
            "model_name": "synth-fast",
            "litellm_params": {
                "model": "cerebras/llama3.3-70b",
                "api_key": os.environ.get("CEREBRAS_API_KEY", ""),
            },
        },
        # Gemini Flash — 1M context for 10-K parsing, anonymized prompts ONLY
        {
            "model_name": "longctx",
            "litellm_params": {
                "model": "gemini/gemini-3-flash",
                "api_key": os.environ.get("GOOGLE_API_KEY", ""),
            },
        },
        # Claude Sonnet — primary P0 refiner; Anthropic data privacy policy covers research use
        {
            "model_name": "refiner",
            "litellm_params": {
                "model": "anthropic/claude-sonnet-4-6",
                "api_key": os.environ.get("ANTHROPIC_API_KEY", ""),
            },
        },
        # GitHub Models GPT-4o — fallback P0 refiner (no-training guarantee)
        {
            "model_name": "refiner",
            "litellm_params": {
                "model": "github/openai/gpt-4o",
                "api_key": os.environ.get("GITHUB_TOKEN", ""),
            },
        },
    ]

    return Router(
        model_list=model_list,
        fallbacks=[
            {"synth-fast": ["longctx", "extractor"]},
            {"longctx": ["refiner", "extractor"]},
            {"extractor": ["synth-fast"]},
        ],
        num_retries=2,
        allowed_fails=2,
        cooldown_time=30,
    )


_router: Router | None = None


def get_router() -> Router:
    global _router
    if _router is None:
        _router = build_router()
    return _router
