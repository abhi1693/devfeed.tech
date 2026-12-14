from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Annotated, Literal, TypedDict

from devfeed_core.models import Article, ArticleTopic, Topic, TopicRelation
from devfeed_core.publication import visible_article
from devfeed_core.schemas import MAX_OFFSET, TextInput
from devfeed_core.topics import TopicOut
from devfeed_core.user_settings import LanguageCode
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, literal, select

from devfeed_api.cache import CachedReadRoute, CachePolicy
from devfeed_api.dependencies import DB

router = APIRouter(prefix="/v1/topics", tags=["topics"], route_class=CachedReadRoute)


@router.get(
    "",
    response_model=list[TopicOut],
    openapi_extra=CachePolicy(
        namespace="topics", revision=1, ttl="metadata", normalize_query=True
    ).openapi_extra(),
)
def topics(
    session: DB,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    has_articles: bool = Query(
        False, description="Only topics with articles visible in their feed"
    ),
    sort: Literal["name", "articles"] = Query(
        "name", description="Sort alphabetically or by visible article count descending"
    ),
    q: Annotated[TextInput, Query(max_length=200)] = "",
    languages: Annotated[list[LanguageCode] | None, Query(min_length=1, max_length=75)] = None,
) -> Sequence[Topic]:
    statement = select(Topic).where(Topic.status == "active")
    if q.strip():
        statement = statement.where(Topic.name.icontains(q.strip(), autoescape=True))
    if sort == "articles":
        counts = (
            select(ArticleTopic.topic_id, func.count().label("article_count"))
            .join(Article, Article.id == ArticleTopic.article_id)
            .where(
                ArticleTopic.role.in_(["primary", "supporting"]),
                visible_article(),
                *([Article.language.in_(languages)] if languages else []),
            )
            .group_by(ArticleTopic.topic_id)
            .subquery()
        )
        statement = statement.join(
            counts, counts.c.topic_id == Topic.id, isouter=not (has_articles or languages)
        ).order_by(func.coalesce(counts.c.article_count, 0).desc())
    elif has_articles or languages:
        # Match the topic feed's publication, provenance and direct-assignment rules.
        statement = statement.where(
            select(literal(1))
            .select_from(ArticleTopic)
            .join(Article, Article.id == ArticleTopic.article_id)
            .where(
                ArticleTopic.topic_id == Topic.id,
                ArticleTopic.role.in_(["primary", "supporting"]),
                visible_article(),
                *([Article.language.in_(languages)] if languages else []),
            )
            # Keep a correlated early-exit lookup rather than aggregating every
            # visible assignment before applying the small discovery page limit.
            .limit(1)
            .correlate(Topic)
            .scalar_subquery()
            .is_not(None)
        )
    return session.scalars(
        statement.order_by(Topic.name, Topic.id).offset(offset).limit(limit)
    ).all()


@router.get(
    "/{slug}",
    response_model=TopicOut,
    openapi_extra=CachePolicy(
        namespace="topic", revision=1, ttl="metadata", normalize_query=True
    ).openapi_extra(),
)
def topic(slug: TextInput, session: DB, by_id: bool = False) -> Topic:
    """Read a public topic by canonical slug, or by stable UUID when by_id is true."""
    identity = Topic.slug == slug
    if by_id:
        try:
            identifier = uuid.UUID(slug)
        except ValueError:
            raise HTTPException(404, "Topic not found") from None
        identity = Topic.id == identifier
    result = session.scalar(select(Topic).where(identity, Topic.status == "active"))
    if result is None:
        raise HTTPException(404, "Topic not found")
    return result


class TopicRelationOut(BaseModel):
    relation: str
    topic: TopicOut
    scope: str | None
    evidence_url: str | None


class RelationData(TypedDict):
    relation: str
    topic: TopicOut
    scope: str | None
    evidence_url: str | None


@router.get(
    "/{slug}/relations",
    response_model=list[TopicRelationOut],
    openapi_extra=CachePolicy(
        namespace="topic-relations", revision=2, ttl="metadata", normalize_query=True
    ).openapi_extra(),
)
def relations(slug: TextInput, session: DB, include_scoped: bool = False) -> list[RelationData]:
    """List outgoing relations. Opt into conditional claims to receive their required scope."""
    current = topic(slug, session)
    statement = (
        select(TopicRelation, Topic)
        .join(Topic, Topic.id == TopicRelation.related_topic_id)
        .where(TopicRelation.topic_id == current.id, Topic.status == "active")
        .order_by(TopicRelation.relation, Topic.slug)
        .limit(500)
    )
    if not include_scoped:
        statement = statement.where(TopicRelation.scope.is_(None))
    rows = session.execute(statement).all()
    return [
        {
            "relation": link.relation,
            "scope": link.scope,
            "topic": TopicOut.model_validate(related),
            "evidence_url": link.evidence_url,
        }
        for link, related in rows
    ]
