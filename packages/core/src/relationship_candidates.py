"""Evidence for deciding what to research. Only primary sources can prove an edge."""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from devfeed_core.analysis import candidate_text
from devfeed_core.json_types import JsonRecord
from devfeed_core.models import (
    Article,
    ArticleTopic,
    Topic,
    TopicMention,
    TopicProposal,
    TopicRelationshipScan,
)
from devfeed_core.topic_retrieval import site_key

type Signals = dict[uuid.UUID, dict[uuid.UUID, list[str]]]
VERSION = 1


def _names(topic: JsonRecord) -> set[str]:
    return {s for s in (topic["name"], *topic.get("aliases", [])) if s.strip()}


def _anchors(topic: JsonRecord, quote: str) -> list[tuple[int, int]]:
    """Exact, non-substring matches. Short abbreviations must retain their case."""
    return [
        match.span()
        for name in _names(topic)
        for match in re.finditer(
            r"(?<![\w+#])" + re.escape(name) + r"(?![\w+#])",
            quote,
            flags=0 if len(name) < 3 else re.IGNORECASE,
        )
    ]


def _owner(topic: JsonRecord, url: str) -> bool:
    site = topic.get("website_url")
    key = site_key(site)
    if not key or site_key(url) != key:
        return False
    # The repository key already includes the full owner/project path.
    # On multi-project official sites, require the registered path as well.
    if "/" in key:
        return True
    prefix = urlsplit(str(site)).path.rstrip("/") + "/"
    return (urlsplit(url).path.rstrip("/") + "/").startswith(prefix)


def endpoint_evidence(a: JsonRecord, b: JsonRecord, url: str, quote: str) -> bool:
    if not 1 <= len(quote.split()) <= 25:
        return False
    left, right = _anchors(a, quote), _anchors(b, quote)
    # "Azure Functions" cannot by itself identify two distinct endpoints.
    if any(y <= u or v <= x for x, y in left for u, v in right):
        return True
    from_a, from_b = _owner(a, url), _owner(b, url)
    return (from_a and not from_b and bool(right) and not left) or (
        from_b and not from_a and bool(left) and not right
    )


def shortlist(
    targets: set[uuid.UUID],
    profiles: Iterable[tuple[uuid.UUID, JsonRecord]],
    shared_articles: Iterable[tuple[uuid.UUID, uuid.UUID, int]],
) -> Signals:
    """Index identities once. Lookup in both directions, never enumerate all pairs."""
    signals: Signals = {key: {} for key in targets}
    sites: dict[str, set[uuid.UUID]] = defaultdict(set)
    terms: dict[str, set[tuple[uuid.UUID, str]]] = defaultdict(set)
    docs: dict[uuid.UUID, str] = {}

    def add(left: uuid.UUID, right: uuid.UUID, signal: str) -> None:
        if left == right or left not in targets:
            return
        values = signals[left].setdefault(right, [])
        if signal not in values:
            values.append(signal)

    for key, topic in profiles:
        docs[key] = candidate_text(topic.get("description") or "")
        if site := site_key(topic.get("website_url")):
            sites[site].add(key)
        for spelling in _names(topic):
            term = candidate_text(spelling)
            # Avoid ambiguous initials and ordinary lowercase single words.
            if len(term.strip()) < 3 or (
                spelling.islower()
                and " " not in spelling
                and topic.get("kind") in {"concept", "technology", "unclassified"}
            ):
                continue
            terms[term.split()[0]].add((key, term))
    for key, doc in docs.items():
        for token in sorted(set(doc.split())):
            for other, term in terms.get(token, ()):
                if (other in targets or key in targets) and term in doc:
                    add(key, other, "description names peer")
                    add(other, key, "peer description names topic")
    for group in sites.values():
        # A publisher or foundation serving many projects is not specific.
        if 2 <= len(group) <= 5:
            for current in targets & group:
                for peer in group:
                    add(current, peer, "same registered project site")
    for current, peer, count in shared_articles:
        if count >= 2 and peer in docs:
            add(current, peer, f"{count} published articles cover both")
    return signals


def research_signals(session: Session, scans: Sequence[TopicRelationshipScan]) -> Signals:
    targets = {scan.topic_id for scan in scans}
    profiles = session.execute(
        select(TopicRelationshipScan.topic_id, TopicRelationshipScan.topic_snapshot)
        .join(Topic, Topic.id == TopicRelationshipScan.topic_id)
        .where(Topic.status == "active")
    )
    peer = aliased(ArticleTopic)
    articles = session.execute(
        select(ArticleTopic.topic_id, peer.topic_id, func.count())
        .select_from(ArticleTopic)
        .join(peer, peer.article_id == ArticleTopic.article_id)
        .join(Article, Article.id == ArticleTopic.article_id)
        .where(
            ArticleTopic.topic_id.in_(targets),
            peer.topic_id != ArticleTopic.topic_id,
            ArticleTopic.role.in_(["primary", "supporting"]),
            peer.role.in_(["primary", "supporting"]),
            or_(ArticleTopic.role == "primary", peer.role == "primary"),
            Article.review_status == "approved",
            Article.publication_status == "published",
        )
        .group_by(ArticleTopic.topic_id, peer.topic_id)
        .having(func.count() >= 2)
    )
    leads = shortlist(
        targets,
        ((key, value) for key, value in profiles),
        ((key, other, count) for key, other, count in articles),
    )
    # A brand new topic may not have two published classifications yet.
    # Look at the main subject of the article that surfaced it. A mention
    # selects a pair for research and can never serve as proof of an edge.
    for current, existing in session.execute(
        select(TopicProposal.topic_id, ArticleTopic.topic_id)
        .join(TopicMention, TopicMention.slug == TopicProposal.slug)
        .join(ArticleTopic, ArticleTopic.article_id == TopicMention.article_id)
        .join(Article, Article.id == ArticleTopic.article_id)
        .join(Topic, Topic.id == ArticleTopic.topic_id)
        .where(
            TopicProposal.topic_id.in_(targets),
            TopicProposal.origin == "article_subject",
            TopicProposal.action == "create",
            TopicProposal.status == "approved",
            Topic.status == "active",
            ArticleTopic.topic_id != TopicProposal.topic_id,
            ArticleTopic.role == "primary",
            Article.review_status == "approved",
            Article.publication_status == "published",
        )
        .distinct()
    ):
        assert current is not None  # Selected by the target ID predicate above.
        leads[current].setdefault(existing, []).append("primary subject of a discovery article")
    return leads
