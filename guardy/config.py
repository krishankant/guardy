"""Settings, read from .env and the environment. Defaults use the free local Ollama model."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    provider: str
    model: str
    ollama_url: str
    cache_dir: Path
    runs_dir: Path
    suites_dir: Path


def load() -> Config:
    load_dotenv()  # keys live in .env, never the shell rc file
    return Config(
        provider=os.environ.get("GUARDY_PROVIDER") or "ollama",
        model=os.environ.get("GUARDY_MODEL") or "qwen3.5:4b",
        ollama_url=os.environ.get("OLLAMA_URL") or "http://localhost:11434/v1",
        cache_dir=Path(os.environ.get("GUARDY_CACHE_DIR") or "evals/cache"),
        runs_dir=Path(os.environ.get("GUARDY_RUNS_DIR") or "evals/runs"),
        suites_dir=Path("evals/suites"),
    )
