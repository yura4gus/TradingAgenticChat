"""LLM provider abstraction — multi-model support.

Supports:
  - Claude (Anthropic API) — production, paid
  - Qwen (OpenAI-compatible API) — free/open-source, for testing
  - Demo (no API) — rule-based fallback, always available
"""

from llm.factory import create_llm_provider, get_available_providers
from llm.provider import LLMProvider, LLMResponse

__all__ = [
    "LLMProvider",
    "LLMResponse",
    "create_llm_provider",
    "get_available_providers",
]
