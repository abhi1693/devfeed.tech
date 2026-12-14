"""Discover named developer subjects from publisher evidence, never from tag labels."""

from __future__ import annotations

import hashlib
import re
import textwrap
import unicodedata
import uuid
from collections.abc import Iterable, Mapping
from urllib.parse import urlsplit

from pydantic import Field
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session, lazyload

from devfeed_core.ai_content import eligible_articles
from devfeed_core.json_types import JsonRecord, JsonValue
from devfeed_core.models import (
    Article,
    ArticleAnalysisJob,
    ArticleContent,
    ArticleOrigin,
    Source,
    Topic,
    TopicMention,
    TopicProposal,
)
from devfeed_core.schemas import DatabaseText, InputModel, TaxonomyName
from devfeed_core.tag_topic_discovery import identity_keys
from devfeed_core.topic_retrieval import site_keys
from devfeed_core.topics import TopicWrite

VERSION = "article-subject-v1"
SITE_VERSION = "article-official-site-v1"
ACTOR = {"subject": VERSION, "issuer": "devfeed", "name": "Article subject discovery"}


class Subject(InputModel):
    name: TaxonomyName
    evidence: DatabaseText = Field(min_length=4, max_length=500)


def subject_slug(name: str) -> str:
    value = unicodedata.normalize("NFKC", name).casefold()
    value = value.replace("+", " plus ").replace("#", " sharp ")
    slug = re.sub("[^a-z0-9]+", "-", value).strip("-")
    if not value.isascii() or len(slug) > 100:
        digest = hashlib.sha256(value.encode()).hexdigest()[:12]
        return f"{slug[:87].rstrip('-') or 'subject'}-{digest}"
    return slug


def contains_name(text: str, name: str) -> bool:
    return re.search(r"(?<![\w+#])" + re.escape(name) + r"(?![\w+#])", text, re.I) is not None


def publisher_passages(snapshot: Mapping[str, JsonValue]) -> tuple[JsonRecord, dict[str, str]]:
    """Map opaque selectors to exact, bounded source text. Catalog data cannot become evidence."""
    wire = dict(snapshot)
    passages: dict[str, str] = {}
    for field in ("title", "source_summary", "text"):
        text = " ".join(str(snapshot.get(field) or "").split())
        if len(text) < 4:
            continue
        parts: JsonRecord = {}
        for excerpt in textwrap.wrap(text, width=350, break_on_hyphens=False):
            key = f"p{len(passages):04d}"
            if len(excerpt) < 4:
                parts["context"] = excerpt
                continue
            parts[key] = passages[key] = excerpt
        wire[field] = parts
    return wire, passages


def grounded_subjects(
    subjects: Iterable[Subject], snapshot: Mapping[str, JsonValue]
) -> list[JsonRecord]:
    """Discard a bad suggestion without failing an otherwise valid classification."""
    passages = [
        " ".join(str(snapshot.get(k) or "").split()) for k in ("title", "source_summary", "text")
    ]
    accepted: dict[str, JsonRecord] = {}
    for subject in subjects:
        name = " ".join(subject.name.split())
        quote = " ".join(subject.evidence.split())
        slug = subject_slug(name)
        if (
            len(name) < 2
            or not slug
            or not any(c.isalpha() for c in name)
            or not re.fullmatch(r"[\w+#. @/-]+", name)
            or name.casefold().startswith(("cve-", "cve ", "ghsa-"))
            or re.search(r"(?:^| )v?\d+\.\d", name, re.IGNORECASE)
            or not contains_name(quote, name)
            or not any(quote in part for part in passages)
        ):
            continue
        accepted.setdefault(slug, {"name": name, "evidence": quote})
    return list(accepted.values())


def identity_taken(session: Session, names: list[str]) -> bool:
    # Includes inactive identities and aliases. Never revive a retired identity.
    return bool(
        session.scalar(
            select(Topic.id).where(Topic.identity_keys.overlap(identity_keys(names))).limit(1)
        )
    )


def wake_mentions(session: Session, slug: str) -> None:
    """Give affected articles priority; never wait on an article under a topic lock."""
    identifiers = (
        select(Article.id)
        .join(TopicMention, TopicMention.article_id == Article.id)
        .where(
            TopicMention.slug == slug,
            Article.review_status == "pending",
            Article.publication_status == "unpublished",
            eligible_articles(),
        )
        .with_for_update(of=Article, skip_locked=True)
    )
    session.execute(
        update(Article)
        .where(Article.id.in_(identifiers))
        .values(automation_next_check_at=Article.discovered_at)
        .execution_options(synchronize_session=False)
    )


def site_hint(
    url: str, catalog: list[JsonRecord], primary: set[str]
) -> tuple[uuid.UUID, str] | None:
    """Only a primary subject on a first-party-looking project domain warrants a lookup."""
    for host in site_keys(url):
        if not re.fullmatch(r"[a-z0-9-]{4,63}\.[a-z]{2,18}", host):
            continue
        label = host.split(".")[0]
        for item in catalog:
            if item["id"] in primary and item.get("slug") == label:
                return uuid.UUID(item["id"]), f"https://{host}/"
    return None


def propose_site(session: Session, hint: tuple[uuid.UUID, str], article: Article) -> bool:
    """A URL hint is never trusted. Preserve the full draft and re-verify it unchanged."""
    from devfeed_core.topic_proposals import snapshot

    topic = session.get(Topic, hint[0])
    if (
        topic is None
        or topic.status != "active"
        or topic.website_url
        or topic.kind == "unclassified"
        or not topic.description
        or topic.logo_url
        or topic.aliases
        or topic.keywords
        or topic.facts
    ):
        return False
    if session.scalar(
        select(TopicProposal.id)
        .where(
            TopicProposal.topic_id == topic.id,
            or_(TopicProposal.status == "pending", TopicProposal.source_name == SITE_VERSION),
        )
        .limit(1)
    ):
        return False
    baseline = snapshot(topic)
    session.add(
        TopicProposal(
            batch_id=uuid.uuid4(),
            topic_id=topic.id,
            slug=topic.slug,
            action="update",
            origin="article_subject",
            source_name=SITE_VERSION,
            proposed={**baseline["draft"], "website_url": hint[1]},
            baseline=baseline,
            evidence=[{"kind": "site_hint", "article_id": str(article.id), "url": hint[1]}],
            created_by=ACTOR,
            research_requested=True,
        )
    )
    session.flush()
    return True


def current_mentions(session: Session, slug: str) -> list[TopicMention]:
    """A changed article or a retired publisher cannot supply corroboration."""
    from devfeed_core.analysis import snapshot_hash, source_snapshot

    eligible_source = (
        select(ArticleOrigin.id)
        .join(Source)
        .where(
            ArticleOrigin.article_id == Article.id,
            Source.approval_status == "approved",
            Source.enabled.is_(True),
        )
    )
    matches = session.execute(
        select(TopicMention, Article, ArticleContent)
        .join(Article, Article.id == TopicMention.article_id)
        .outerjoin(ArticleContent, ArticleContent.article_id == Article.id)
        .options(lazyload("*"))
        .where(
            TopicMention.slug == slug,
            Article.review_status != "rejected",
            eligible_articles(),
            eligible_source.exists(),
        )
        .order_by(TopicMention.publisher, TopicMention.created_at.desc(), TopicMention.article_id)
        .ext(distinct_on(TopicMention.publisher))
        .limit(5)
        .execution_options(populate_existing=True)
    )
    return [
        mention
        for mention, article, content in matches
        if mention.input_hash == snapshot_hash(source_snapshot(article, content))
    ]


def record_subjects(
    session: Session, article: Article, job: ArticleAnalysisJob, subjects: list[JsonRecord]
) -> int:
    """Caller owns source, article, proposal admission and shared catalog locks."""
    publisher = (urlsplit(article.canonical_url).hostname or "").lower().removeprefix("www.")
    if not publisher or len(publisher) > 255:
        return 0
    created = 0
    for subject in subjects:
        name, quote = subject["name"], subject["evidence"]
        slug = subject_slug(name)
        if identity_taken(session, [name, slug]):
            continue
        mention = insert(TopicMention).values(
            slug=slug,
            name=name,
            article_id=article.id,
            publisher=publisher,
            quote=quote,
            input_hash=job.input_hash,
        )
        session.execute(
            mention.on_conflict_do_update(
                index_elements=[TopicMention.slug, TopicMention.article_id],
                set_={
                    "quote": quote,
                    "input_hash": job.input_hash,
                    "publisher": publisher,
                    "name": name,
                    "created_at": mention.excluded.created_at,
                },
            )
        )
        # Retain later corroboration for pending proposals without re-opening
        # a rejection or repeating a previously attempted identity.
        if session.scalar(select(TopicProposal.id).where(TopicProposal.slug == slug).limit(1)):
            continue
        # Prefer a single prominent named subject or corroboration by another
        # publisher. Neither condition bypasses independent primary-source review.
        mentions = current_mentions(session, slug)
        if not mentions or (len(mentions) < 2 and not contains_name(article.title, name)):
            continue
        draft = TopicWrite(name=name, slug=slug, kind="unclassified")
        proposal = TopicProposal(
            batch_id=uuid.uuid4(),
            slug=slug,
            action="create",
            origin="article_subject",
            source_name=VERSION,
            proposed=draft.model_dump(mode="json"),
            evidence=[
                {
                    "kind": "article_subject",
                    "article_id": str(row.article_id),
                    "publisher": row.publisher,
                    "quote": row.quote,
                    "input_hash": row.input_hash,
                }
                for row in mentions
            ],
            created_by=ACTOR,
            research_requested=True,
        )
        session.add(proposal)
        session.flush()
        created += 1
    return created
