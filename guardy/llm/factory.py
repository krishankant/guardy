from __future__ import annotations

import os
from typing import Literal

from guardy.llm.base import Model

Provider = Literal["ollama", "openai", "anthropic"]
DEFAULT_OLLAMA_URL = "http://localhost:11434/v1"


def make_model(provider: Provider, model: str, reasoning_effort: str | None = None,
               max_tokens: int | None = None) -> Model:
    """Build a live model. Keys come from the environment (.env), loaded by config."""
    if provider == "ollama":
        from guardy.llm.openai_compat import OpenAICompatModel

        # Ollama ignores the key, but the SDK insists on one.
        return OpenAICompatModel(model, base_url=os.environ.get("OLLAMA_URL", DEFAULT_OLLAMA_URL), api_key="ollama",
                                 reasoning_effort=reasoning_effort, max_tokens=max_tokens)
    if provider == "openai":
        from guardy.llm.openai_compat import OpenAICompatModel

        return OpenAICompatModel(model)
    if provider == "anthropic":
        from guardy.llm.anthropic_model import AnthropicModel

        return AnthropicModel(model)
    raise ValueError(f"Unknown provider {provider!r}: use ollama, openai or anthropic.")
