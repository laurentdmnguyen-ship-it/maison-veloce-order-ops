"""Runtime settings, from the environment (.env). No secret is ever hard-coded."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

# USD per million tokens. Sources: Anthropic pricing as of 2026-11 (see README).
# cache_write = 5-minute TTL write (1.25x input). Haiku 5.5 cache read assumed at 0.1x input.
PRICING: dict[str, dict[str, float]] = {
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
}

# Models that accept the server-side refusal fallback (`fallbacks: "default"`).
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}


@dataclass
class Settings:
    model: str = "claude-sonnet-5-5"
    effort: str = "medium"
    prompt_version: str = "v1"
    caching: bool = True
    fallbacks: bool = True
    max_turns: int = 14
    max_tokens: int = 16000
    refund_threshold_eur: float = 500.0
    db_path: Path = field(default_factory=lambda: ROOT / "var" / "oms.sqlite")
    events_dir: Path = field(default_factory=lambda: ROOT / "var" / "events")
    theater_ws: str | None = "ws://127.0.0.1:7778"

    @classmethod
    def from_env(cls, **overrides: object) -> Settings:
        load_dotenv(ROOT / ".env")
        s = cls(
            model=os.getenv("AGENT_MODEL", cls.model),
            effort=os.getenv("AGENT_EFFORT", cls.effort),
            prompt_version=os.getenv("PROMPT_VERSION", cls.prompt_version),
            refund_threshold_eur=float(os.getenv("REFUND_APPROVAL_THRESHOLD_EUR", "500")),
            db_path=ROOT / os.getenv("OMS_DB_PATH", "var/oms.sqlite"),
            events_dir=ROOT / os.getenv("EVENTS_DIR", "var/events"),
            theater_ws=f"ws://127.0.0.1:{os.getenv('THEATER_WS_PORT', '7778')}",
        )
        for k, v in overrides.items():
            if v is not None:
                setattr(s, k, v)
        return s


def cost_usd(model: str, usage: dict[str, int]) -> float:
    p = PRICING.get(model)
    if p is None:
        return 0.0
    return (
        usage.get("input_tokens", 0) * p["input"]
        + usage.get("output_tokens", 0) * p["output"]
        + usage.get("cache_read_input_tokens", 0) * p["cache_read"]
        + usage.get("cache_creation_input_tokens", 0) * p["cache_write"]
    ) / 1_000_000
