"""Explicit per-task routes. Validation, not model confidence, permits escalation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from devfeed_core.config import Settings


@dataclass(frozen=True)
class Route:
    model: str | None
    effort: str | None
    escalated: bool = False


def route_for(settings: Settings, operation: str, *, quality_failure: int = 0) -> Route:
    if not settings.ai_tiered_routing_enabled:
        return Route(settings.codex_model, None)
    if quality_failure:
        if (
            operation == "article_analysis"
            and quality_failure == 1
            and settings.ai_article_retry_model
        ):
            return Route(settings.ai_article_retry_model, "medium", True)
        return Route(settings.ai_escalation_model, "medium", True)
    if settings.ai_verification_model and operation in {
        "research_verification",
        "relationship_verification",
        "topic_verification",
    }:
        return Route(settings.ai_verification_model, "medium")
    research = operation in {
        "topic_research",
        "topic_discovery",
        "relationship_research",
        "research_verification",
        "relationship_verification",
        "topic_verification",
    }
    return Route(
        settings.ai_research_model if research else settings.ai_fast_model,
        "medium" if research else "low",
    )


def total_tokens(usage: Mapping[str, object]) -> int:
    """Cached input is included in input; reasoning is included in output."""

    def count(key: str) -> int:
        value = usage.get(key, 0)
        return value if type(value) is int and value >= 0 else 0

    return max(count("totalTokens"), count("inputTokens") + count("outputTokens"))
