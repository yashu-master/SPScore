"""
LLM enrichment layer: multi-provider router, ensemble scoring, and structured prompts.

Supports OpenAI, Anthropic, Groq, and Gemini via LiteLLM. All keys are optional;
the system degrades gracefully to zero LLM points when no keys are present.
"""
from __future__ import annotations
