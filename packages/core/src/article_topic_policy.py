"""Reversible pause for article-derived taxonomy proposals, independent of full automation."""

from __future__ import annotations

from sqlalchemy import true
from sqlalchemy.sql.elements import ColumnElement

from devfeed_core.config import get_settings
from devfeed_core.models import TopicProposal

ARTICLE_ORIGINS = ("article_enrichment", "ai_analysis")


def proposal_allowed(proposal: TopicProposal) -> bool:
    if proposal.origin == "article_subject":
        return get_settings().topic_subject_discovery_enabled
    return get_settings().article_topic_proposals_enabled or proposal.origin not in ARTICLE_ORIGINS


def proposal_condition() -> ColumnElement[bool]:
    legacy = (
        true()
        if get_settings().article_topic_proposals_enabled
        else TopicProposal.origin.not_in(ARTICLE_ORIGINS)
    )
    return (
        legacy
        if get_settings().topic_subject_discovery_enabled
        else legacy & (TopicProposal.origin != "article_subject")
    )
