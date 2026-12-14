"""Only quoted named subjects can enter independent topic review."""

import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from devfeed_core.article_subjects import (
    Subject,
    grounded_subjects,
    publisher_passages,
    record_subjects,
    subject_slug,
    wake_mentions,
)
from devfeed_core.article_topic_policy import proposal_allowed
from devfeed_core.config import get_settings
from devfeed_core.models import Article, ArticleAnalysisJob, TopicProposal
from sqlalchemy.dialects import postgresql


@pytest.mark.parametrize(
    "name,quote",
    [
        ("R", "R is great"),
        ("...", "A ..."),
        ("2026", "2026 release"),
        ("CVE-2026-1212", "CVE-2026-1212 issue"),
        ("GHSA-advisory", "GHSA-advisory issued"),
        ("Widget 2.1", "Widget 2.1 is here"),
        ("v1.2.30 preview", "v1.2.30 preview available"),
        ("Widget   V12.1", "Widget V12.1 released"),
        ("cve 2026-1010", "Patch for cve 2026-1010"),
        ("Widget", "Widgetry is a discipline"),
        ("Imaginary", "A product released today"),
        ("<Widget>", "Do not add <Widget>"),
    ],
)
def test_advisories_versions_noise_and_partial_identities_are_discarded(name, quote):
    assert grounded_subjects([Subject(name=name, evidence=quote)], {"title": quote}) == []


def test_normalization_keeps_punctuation_and_non_latin_text_distinct():
    assert subject_slug("C++") == "c-plus-plus"
    assert subject_slug("C#") == "c-sharp"
    assert subject_slug("分散式") != subject_slug("分布式")
    assert subject_slug("分散式").startswith("subject-")
    assert len(subject_slug("a" * 120)) <= 100
    quote = "  Web 開発\t  Kit supports Linux"
    subject = Subject(name="Web 開発 Kit", evidence=quote)
    assert grounded_subjects([subject, subject], {"text": quote}) == [
        {"name": "Web 開発 Kit", "evidence": "Web 開発 Kit supports Linux"}
    ]
    assert grounded_subjects([subject], {"text": "Another page."}) == []
    wire, passages = publisher_passages({"title": "a" * 350 + " b", "text": "Go"})
    assert wire["title"]["context"] == "b"
    assert wire["text"] == "Go" and list(passages.values()) == ["a" * 350]


@pytest.mark.parametrize(
    "existing,pending,headline,publishers,expected",
    [
        (True, False, True, 1, 0),
        (False, True, True, 1, 0),
        (False, False, False, 1, 0),
        (False, False, False, 2, 1),
        (False, False, True, 1, 1),
    ],
)
def test_review_requires_prominence_or_corroboration_and_ignores_tags(
    monkeypatch, existing, pending, headline, publishers, expected
):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "article_topic_proposals_enabled", False)
    monkeypatch.setattr(cfg, "topic_subject_discovery_enabled", True)
    session = MagicMock()
    session.scalar.side_effect = [existing, pending]
    job = ArticleAnalysisJob(input_hash="a" * 64)
    article = Article(
        id=uuid.uuid4(),
        title="New Atlas" if headline else "More on routing",
        canonical_url="https://www.example.com/atlas",
    )
    mentions = [
        SimpleNamespace(
            article_id=uuid.uuid4(),
            publisher=f"{i}.test",
            quote="New Atlas",
            input_hash=job.input_hash,
        )
        for i in range(publishers)
    ]
    monkeypatch.setattr("devfeed_core.article_subjects.current_mentions", lambda *_: mentions)
    assert (
        record_subjects(session, article, job, [{"name": "Atlas", "evidence": "New Atlas"}])
        == expected
    )
    if expected:
        proposal = session.add.call_args.args[0]
        assert isinstance(proposal, TopicProposal) and proposal.origin == "article_subject"
        assert proposal.research_requested and len(proposal.evidence) == publishers
        assert proposal_allowed(proposal)
        assert not proposal_allowed(TopicProposal(origin="ai_analysis"))
        monkeypatch.setattr(cfg, "topic_subject_discovery_enabled", False)
        assert not proposal_allowed(proposal)
        assert proposal_allowed(TopicProposal(origin="import"))
    else:
        session.add.assert_not_called()


def test_temporary_or_missing_publishers_and_wake_lock_order():
    session = MagicMock()
    assert record_subjects(session, Article(canonical_url=""), ArticleAnalysisJob(), []) == 0
    wake_mentions(session, "atlas")
    sql = str(session.execute.call_args.args[0].compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE OF articles SKIP LOCKED" in sql
    assert "topic_mentions.slug" in sql


def test_site_requires_assigned_primary_and_no_overwriting_existing_metadata():
    from devfeed_core.article_subjects import propose_site, site_hint
    from devfeed_core.models import Topic

    session = MagicMock()
    identifier = uuid.uuid4()
    public = {"id": str(identifier), "slug": "example"}
    url = "https://blog.example.org/docs"
    assert site_hint(url, [public], set()) is None
    assert site_hint("https://example.org.evil.test", [public], {str(identifier)}) is None
    assert site_hint("https://dev.to/example", [public], {str(identifier)}) is None
    hint = site_hint(url, [public], {str(identifier)})
    assert hint == (identifier, "https://example.org/")
    topic = Topic(
        id=identifier,
        status="active",
        name="Example",
        slug="example",
        description="A developer project.",
        kind="library",
        aliases=[],
        keywords=[],
        facts=[],
    )
    session.get.return_value = topic
    article = Article(id=uuid.uuid4())
    session.scalar.return_value = True
    assert not propose_site(session, hint, article)
    session.scalar.return_value = None
    assert propose_site(session, hint, article)
    proposal = session.add.call_args.args[0]
    assert proposal.proposed == {**proposal.baseline["draft"], "website_url": hint[1]}
    topic.website_url = "https://previous.test"
    assert not propose_site(session, hint, article)
    assert topic.website_url == "https://previous.test"
