"""Canonical topic identities and explicit graph edges; never transitive feed matches."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, Field, StringConstraints, field_validator, model_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from devfeed_core.models import Topic, TopicRelation
from devfeed_core.schemas import (
    DatabaseText,
    ImageVariant,
    InputModel,
    Keyword,
    ORMModel,
    Slug,
    TaxonomyName,
    TopicKind,
    validate_database_text,
)
from devfeed_core.services import OperationConflict, RecordNotFound
from devfeed_core.topic_descriptions import plain_topic_description
from devfeed_core.urls import validate_public_url


class TopicFact(InputModel):
    name: Keyword
    value: DatabaseText = Field(min_length=1, max_length=500)
    source_url: str = Field(max_length=2048)
    retrieved_at: datetime
    _public_url = field_validator("source_url")(validate_public_url)

    @field_validator("retrieved_at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("retrieved_at requires a timezone")
        return value


class TopicWrite(InputModel):
    name: TaxonomyName
    slug: Slug
    kind: TopicKind
    aliases: list[Keyword] = Field(default_factory=list, max_length=50)
    keywords: list[Keyword] = Field(default_factory=list, max_length=100)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    website_url: str | None = Field(default=None, max_length=2048)
    logo_url: str | None = Field(default=None, max_length=2048)
    facts: list[TopicFact] = Field(default_factory=list, max_length=50)

    _plain_description = field_validator("description")(plain_topic_description)

    @field_validator("keywords", "aliases")
    @classmethod
    def unique_terms(cls, values: list[str]) -> list[str]:
        return list({value.casefold(): value for value in values}.values())

    @field_validator("website_url", "logo_url")
    @classmethod
    def public_url(cls, value: str | None) -> str | None:
        return validate_public_url(value) if value is not None else None


class TopicOut(ORMModel):
    managed_logo_output: ClassVar[bool] = True
    logo_variants: list[ImageVariant] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def managed_branding(cls, value: object) -> object:
        if not isinstance(value, Topic):
            return value
        from devfeed_core.logos import logo_url, logo_variants

        result = {name: getattr(value, name) for name in cls.model_fields if hasattr(value, name)}
        result["logo_variants"] = logo_variants(value)
        result["logo_url" if cls.managed_logo_output else "managed_logo_url"] = logo_url(value)
        return result

    id: uuid.UUID
    name: str
    slug: str
    kind: TopicKind
    aliases: list[str]
    keywords: list[str] = Field(default_factory=list)
    description: str | None
    ai_description: str | None
    website_url: str | None
    logo_url: str | None
    facts: list[TopicFact]

    # Legacy stored descriptions are normalized without rewriting research evidence.
    _plain_description = field_validator("description", "ai_description")(plain_topic_description)


RelationKind = Literal[
    "uses_language",
    "depends_on",
    "implements",
    "part_of",
    "related_to",
    "integrates_with",
    "runs_on",
    "maintained_by",
    "developed_by",
    "extends",
    "plugin_for",
    "compatible_with",
    "forked_from",
    "successor_of",
    "alternative_to",
]
SYMMETRIC_RELATIONS = frozenset({"related_to", "compatible_with", "alternative_to"})
RelationScope = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
    AfterValidator(validate_database_text),
]


class RelationWrite(InputModel):
    topic_id: uuid.UUID
    related_topic_id: uuid.UUID
    relation: RelationKind
    scope: RelationScope | None = None
    evidence_url: str | None = Field(default=None, max_length=2048)

    @field_validator("evidence_url")
    @classmethod
    def public_url(cls, value: str | None) -> str | None:
        return validate_public_url(value) if value is not None else None


def identity_terms(topic: Topic | TopicWrite) -> set[str]:
    """Canonical names/slugs are unique; searchable aliases may be shared."""
    return {value.strip().casefold() for value in [topic.name, topic.slug]}


def lock_topics(session: Session, *, read: bool = False) -> None:
    # Classification readers may coexist, but block all catalog writers until
    # their validated assignments commit. Never upgrade a shared lock to a writer.
    mode = "SHARE" if read else "SHARE ROW EXCLUSIVE"
    session.execute(text(f"LOCK TABLE topics IN {mode} MODE"))


def save_topic(
    session: Session,
    body: TopicWrite,
    identifier: uuid.UUID | None = None,
    *,
    initial_status: Literal["active", "proposed", "rejected"] = "active",
) -> Topic:
    # Serialize identity changes; a concurrent editor or proposal cannot create a
    # second canonical entity while this transaction is resolving identity.
    lock_topics(session)
    from devfeed_core.tag_topic_discovery import identity_keys

    # Indexed candidate selection is deliberately broader than canonical equality:
    # shared aliases and normalization collisions still use the existing check below.
    keys = identity_keys([body.name, body.slug])
    topics = session.scalars(select(Topic).where(Topic.identity_keys.overlap(keys))).all()
    current = session.get(Topic, identifier) if identifier is not None else None
    if identifier is not None and current is None:
        raise RecordNotFound("Topic not found")
    for topic in topics:
        if topic.id != identifier and identity_terms(topic) & identity_terms(body):
            field = "name" if body.name.strip().casefold() in identity_terms(topic) else "slug"
            raise OperationConflict(
                f'{field.capitalize()} "{getattr(body, field)}" already identifies topic '
                f'"{topic.name}" ({topic.slug}). Choose a different {field} '
                "or edit the existing topic."
            )
    if current is None:
        current = Topic(status=initial_status)
        session.add(current)
    for field, value in body.model_dump(mode="json").items():
        setattr(current, field, value)
    session.flush()
    return current


def relate_topics(session: Session, body: RelationWrite) -> TopicRelation:
    if body.topic_id == body.related_topic_id:
        raise OperationConflict("A topic cannot be related to itself")
    if any(
        session.get(Topic, identifier) is None
        for identifier in (body.topic_id, body.related_topic_id)
    ):
        raise RecordNotFound("Topic not found")
    if body.relation in SYMMETRIC_RELATIONS:
        lock_topics(session)
        reverse = (body.related_topic_id, body.topic_id, body.relation)
        if session.get(TopicRelation, reverse):
            raise OperationConflict("This symmetric relationship already exists in reverse")
    key = (body.topic_id, body.related_topic_id, body.relation)
    relation = session.get(TopicRelation, key)
    if relation is None:
        relation = TopicRelation(**body.model_dump())
        session.add(relation)
    else:
        relation.evidence_url = body.evidence_url
        if "scope" in body.model_fields_set:
            relation.scope = body.scope
    return relation
