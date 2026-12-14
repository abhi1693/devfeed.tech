"""Resume pending articles and give every completed attempt an editorial outcome."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer, lazyload, sessionmaker

from devfeed_core.ai_content import eligible_article, eligible_articles
from devfeed_core.analysis import (
    PROMPT_VERSION,
    VALIDATION_VERSION,
    AnalysisCatalog,
    CatalogItem,
    SourceSnapshot,
    analysis_catalog_current,
    candidate_evidence,
    candidate_score,
    catalog,
    request_analysis,
    reuse_candidates,
    snapshot_hash,
    source_snapshot,
)
from devfeed_core.article_jobs import (
    EXTRACTION_VERSION,
    approved_sources,
    request_article_enrichment,
)
from devfeed_core.article_lifecycle import reconcile_processing
from devfeed_core.article_refresh_jobs import ordinary_job_condition
from devfeed_core.catalog_cache import reuse_snapshots, snapshot_current
from devfeed_core.catalog_cache import snapshot as catalog_snapshot
from devfeed_core.config import get_settings
from devfeed_core.editorial import EditorialDecision, decide_article, meaningful_text
from devfeed_core.models import (
    Article,
    ArticleAnalysisJob,
    ArticleContent,
    ArticleEnrichmentJob,
    ArticleOrigin,
    ArticleTag,
    Source,
    Tag,
    Topic,
    TopicProposal,
    utcnow,
)
from devfeed_core.publication_policy import apply_publication_policy, evaluate_publication
from devfeed_core.tag_topic_discovery import record_keys
from devfeed_core.topics import TopicWrite, lock_topics

CHECK_INTERVAL = timedelta(minutes=5)
TOPIC_WAIT = timedelta(hours=24)
SOURCE_ACTOR = "devfeed:source-automation"


def lock_article_catalog(session: Session) -> None:
    # Serialize only proposal creation; ordinary classification applications use
    # a shared catalog lock. Acquire this before any catalog lock to avoid upgrades.
    # DFR namespace, source proposals; lane 0 is topic decision admission.
    session.execute(select(func.pg_advisory_xact_lock(0x444652, 1)))
    lock_topics(session, read=True)


def pending_topic_matches(session: Session, snapshot: SourceSnapshot) -> bool:
    # Matching consumes identities only. Avoid transferring full descriptions,
    # facts and evidence for every pending draft while holding publication locks.
    proposed = TopicProposal.proposed
    statement = select(
        func.jsonb_build_object(
            "name",
            proposed["name"],
            "slug",
            proposed["slug"],
            "aliases",
            func.coalesce(proposed["aliases"], func.jsonb_build_array()),
            "keywords",
            func.coalesce(proposed["keywords"], func.jsonb_build_array()),
        )
    ).where(TopicProposal.status == "pending")
    candidates = catalog_snapshot(
        session, ("topic_proposals",), lambda: list(session.scalars(statement))
    )
    evidence = candidate_evidence(snapshot)
    return any(
        candidate_score(cast(CatalogItem, draft), snapshot, evidence=evidence) > 0
        for draft in candidates
    )


def propose_source_topics(session: Session, article: Article) -> int:
    """Serialize only actual proposal candidates; never approve identities."""
    if (
        not get_settings().full_automation
        or not get_settings().article_topic_proposals_enabled
        or not eligible_article(article)
    ):
        return 0
    statement = (
        select(Tag)
        .join(ArticleTag)
        .where(
            ArticleTag.article_id == article.id,
            ArticleTag.origin == "source",
            Tag.auto_link_topic.is_(True),
            Tag.topic_id.is_(None),
            ~select(TopicProposal.id).where(TopicProposal.slug == Tag.slug).exists(),
        )
        .order_by(Tag.id)
        .limit(get_settings().automation_batch_size)
    )
    if session.scalar(select(statement.exists())) is not True:
        return 0
    lock_article_catalog(session)
    tags = session.scalars(statement).all()
    if not tags:
        return 0
    slugs = [tag.slug for tag in tags]
    attempted = set(
        session.scalars(select(TopicProposal.slug).where(TopicProposal.slug.in_(slugs)))
    )
    keys = {tag.id: set(record_keys(tag)) for tag in tags}
    # Inactive catalog identities and previous rejections must not be recreated.
    existing = set()
    for terms in session.scalars(
        select(Topic.identity_keys).where(
            Topic.identity_keys.overlap(sorted(set().union(*keys.values())))
        )
    ):
        existing.update(terms)
    count = 0
    for tag in tags:
        if tag.slug in attempted or keys[tag.id] & existing:
            continue
        draft = TopicWrite(name=tag.name, slug=tag.slug, kind="unclassified")
        session.add(
            TopicProposal(
                batch_id=uuid.uuid4(),
                slug=tag.slug,
                action="create",
                origin="article_enrichment",
                source_name="Source tag discovery",
                proposed=draft.model_dump(mode="json"),
                evidence=[
                    {
                        "kind": "source_tag",
                        "tag_id": str(tag.id),
                        "article_id": str(article.id),
                        "url": article.canonical_url,
                    }
                ],
                created_by={
                    "subject": SOURCE_ACTOR,
                    "issuer": "devfeed",
                    "name": "Full automation",
                },
                research_requested=True,
            )
        )
        attempted.add(tag.slug)
        count += 1
    session.flush()
    return count


def schedule_source_admission(factory: sessionmaker[Session]) -> int:
    from devfeed_core.source_relevance import schedule_pending_reviews

    return schedule_pending_reviews(factory, get_settings().automation_batch_size)


def reject_known_paywalled_articles(factory: sessionmaker[Session]) -> int:
    """Apply the explicit paywall policy to pending records enriched before this policy."""
    latest_enrichment_id = (
        select(ArticleEnrichmentJob.id)
        .where(
            ArticleEnrichmentJob.article_id == Article.id,
            ordinary_job_condition(ArticleEnrichmentJob),
        )
        .order_by(ArticleEnrichmentJob.created_at.desc(), ArticleEnrichmentJob.id.desc())
        .limit(1)
        .correlate(Article)
        .scalar_subquery()
    )
    has_latest_paywall = (
        select(ArticleEnrichmentJob.id)
        .where(
            ArticleEnrichmentJob.id == latest_enrichment_id,
            ArticleEnrichmentJob.status == "succeeded",
            ArticleEnrichmentJob.result["paywalled"].astext == "true",
        )
        .exists()
    )
    with factory() as session:
        identifiers = session.scalars(
            select(Article.id)
            .where(
                Article.review_status == "pending",
                Article.publication_status == "unpublished",
                has_latest_paywall,
            )
            .order_by(Article.discovered_at, Article.id)
            .limit(get_settings().automation_batch_size)
        ).all()

    rejected = 0
    for identifier in identifiers:
        with factory.begin() as session:
            # Preserve the established source -> article lock order.
            approved_sources(session, identifier, lock=True)
            article = session.scalar(
                select(Article).where(Article.id == identifier).with_for_update(of=Article)
            )
            if (
                article is None
                or article.review_status != "pending"
                or article.publication_status != "unpublished"
            ):
                continue
            decision = apply_publication_policy(session, article, None)
            rejected += decision["status"] == "rejected"
    return rejected


def schedule_article_automation(factory: sessionmaker[Session]) -> dict[str, int]:
    with reuse_snapshots(), reuse_candidates():
        return _schedule_article_automation(factory)


def _prepare_article_candidates(
    factory: sessionmaker[Session], identifier: uuid.UUID
) -> tuple[AnalysisCatalog, SourceSnapshot] | None:
    from devfeed_core.analysis import analysis_candidates

    with factory() as session:
        article = session.scalar(
            select(Article).where(Article.id == identifier).options(lazyload("*"))
        )
        if article is None:
            return None
        analysis_status = session.scalar(
            select(ArticleAnalysisJob.status)
            .where(
                ArticleAnalysisJob.article_id == identifier,
                ordinary_job_condition(ArticleAnalysisJob),
            )
            .order_by(ArticleAnalysisJob.created_at.desc(), ArticleAnalysisJob.id.desc())
            .limit(1)
        )
        enrichment_status = session.scalar(
            select(ArticleEnrichmentJob.status)
            .where(
                ArticleEnrichmentJob.article_id == identifier,
                ordinary_job_condition(ArticleEnrichmentJob),
            )
            .order_by(ArticleEnrichmentJob.created_at.desc(), ArticleEnrichmentJob.id.desc())
            .limit(1)
        )
        if (
            analysis_status in {"queued", "running"}
            or enrichment_status in {"queued", "running"}
            or (analysis_status is None and enrichment_status is None)
        ):
            return None
        snapshot = source_snapshot(article, session.get(ArticleContent, identifier))
        taxonomy = catalog(session)
    # No row/catalog locks or open transaction during full-catalog ranking.
    analysis_candidates(taxonomy, snapshot)
    return taxonomy, snapshot


def _needs_topic_discovery(job: ArticleAnalysisJob) -> bool:
    """Replay only unmatched articles that have not reached the new specialist."""
    from devfeed_core.article_analysis_steps import DISCOVERY_VERSION

    return (
        get_settings().topic_subject_discovery_enabled
        and job.status == "succeeded"
        and job.outcome == "insufficient_evidence"
        and job.result.get("topic_match_status") in {"no_topic_match", "no_primary_topic"}
        and job.steps.get("topics", {}).get("prompt_version") != DISCOVERY_VERSION
    )


def _schedule_article_automation(factory: sessionmaker[Session]) -> dict[str, int]:
    counts = {
        "articles_checked": 0,
        "articles_published": 0,
        "articles_rejected": 0,
        "source_topics_proposed": 0,
    }
    # Access policy is independent of AI mode, source enablement and the AI date window.
    counts["articles_rejected"] += reject_known_paywalled_articles(factory)
    now = utcnow()
    origin = (
        select(ArticleOrigin.id)
        .join(Source)
        .where(
            ArticleOrigin.article_id == Article.id,
            Source.approval_status == "approved",
            Source.enabled.is_(True),
        )
    )
    with factory() as session:
        batch = get_settings().automation_batch_size
        due = (
            select(Article.id)
            .where(
                Article.review_status.in_(["pending", "approved"]),
                Article.publication_status == "unpublished",
                Article.automation_next_check_at <= now,
                eligible_articles(),
                origin.exists(),
            )
            .order_by(Article.automation_next_check_at, Article.id)
        )
        # Make room for first checks even when thousands of older articles
        # are due. The oldest work always retains at least half of the batch.
        fresh = (
            list(
                session.scalars(
                    due.where(Article.automation_started_at.is_(None)).limit(batch // 2)
                )
            )
            if get_settings().topic_retrieval_enabled and batch > 1
            else []
        )
        if fresh:
            due = due.where(Article.id.not_in(fresh))
        identifiers = [*fresh, *session.scalars(due.limit(batch - len(fresh))).all()]
    for identifier in identifiers:
        prepared = _prepare_article_candidates(factory, identifier)
        with factory.begin() as session:
            # Workers acquire job -> source -> article -> taxonomy. Use the same order.
            job = session.scalar(
                select(ArticleAnalysisJob)
                .options(
                    defer(ArticleAnalysisJob.input_snapshot),
                    defer(ArticleAnalysisJob.catalog_snapshot),
                    defer(ArticleAnalysisJob.result),
                    defer(ArticleAnalysisJob.usage),
                )
                .where(
                    ArticleAnalysisJob.article_id == identifier,
                    ordinary_job_condition(ArticleAnalysisJob),
                )
                .order_by(ArticleAnalysisJob.created_at.desc(), ArticleAnalysisJob.id.desc())
                .limit(1)
                .with_for_update()
            )
            approved_sources(session, identifier, lock=True)
            article = session.scalar(
                select(Article).where(Article.id == identifier).with_for_update(of=Article)
            )
            if (
                article is None
                or not eligible_article(article)
                or article.review_status not in {"pending", "approved"}
                or article.publication_status != "unpublished"
                or article.automation_next_check_at > now
                or not any(
                    o.source.enabled and o.source.approval_status == "approved"
                    for o in article.origins
                )
            ):
                continue
            article.automation_started_at = article.automation_started_at or now
            article.automation_next_check_at = now + CHECK_INTERVAL
            counts["articles_checked"] += 1
            reconcile_processing(session, article, taxonomy=prepared[0] if prepared else None)
            if not get_settings().full_automation or article.review_status == "approved":
                continue
            if job is not None and job.status in {"queued", "running"}:
                continue  # Includes provider cooldowns; durable retries own this work.
            enrichment = session.scalar(
                select(ArticleEnrichmentJob)
                .where(
                    ArticleEnrichmentJob.article_id == identifier,
                    ordinary_job_condition(ArticleEnrichmentJob),
                )
                .order_by(ArticleEnrichmentJob.created_at.desc(), ArticleEnrichmentJob.id.desc())
                .limit(1)
            )
            if enrichment is not None and enrichment.status in {"queued", "running"}:
                continue
            if enrichment is not None and enrichment.status == "failed":
                content = session.get(ArticleContent, identifier)
                if not meaningful_text(article.summary) and not meaningful_text(
                    content.text if content is not None else None
                ):
                    decide_article(
                        session,
                        identifier,
                        EditorialDecision(
                            action="reject",
                            actor="DevFeed automation",
                            note=(
                                "Article enrichment failed after retry exhaustion; no publisher "
                                f"summary or article text is available. {enrichment.error or ''}"
                            )[:1000],
                            expected_revision=article.editorial_revision,
                        ),
                        automation={
                            "policy": "article-enrichment-failure-v1",
                            "job_id": str(enrichment.id),
                            "error": enrichment.error,
                        },
                    )
                    counts["articles_rejected"] += 1
                    continue
            if job is None and enrichment is None:
                request_article_enrichment(session, identifier, automatic=True)
                continue
            negative = (
                job is not None
                and job.status == "succeeded"
                and (
                    job.result.get("developer_relevance") == "unrelated"
                    or job.result.get("page_kind") == "non_article"
                )
            )
            if not negative:
                counts["source_topics_proposed"] += propose_source_topics(session, article)
            lock_topics(session, read=True)
            snapshot = source_snapshot(article, session.get(ArticleContent, identifier))
            if (
                prepared is None
                or snapshot != prepared[1]
                or not snapshot_current(session, ("topics", "tags"), prepared[0])
            ):
                # Catalog/input changes must be ranked again outside these locks.
                # Leave the article due for the next tick rather than using stale data.
                article.automation_next_check_at = now
                continue
            taxonomy = prepared[0]
            evaluation = None
            if negative:
                decision = apply_publication_policy(session, article, job, taxonomy=taxonomy)
                if decision["status"] == "rejected":
                    counts["articles_rejected"] += 1
                    continue
            # Re-extract only records affected by the old description/code/truncation
            # bugs. The new job is stamped at creation, including terminal failures,
            # so unchanged pages cannot create an automatic enrichment loop.
            if (
                enrichment is not None
                and enrichment.status == "succeeded"
                and enrichment.result.get("extraction_version") != EXTRACTION_VERSION
                and (
                    enrichment.result.get("text_source") in {None, "description"}
                    or enrichment.result.get("sample_characters") == 2500
                )
                and (job is None or job.outcome == "insufficient_evidence")
            ):
                request_article_enrichment(session, identifier)
                continue
            feedback = (job.result or {}).get("validation_feedback", {}) if job else {}
            if (
                job is not None
                and job.status == "failed"
                and job.error == "invalid_analysis_result"
                and feedback.get("code") == "schema_validation"
                and feedback.get("fields") == ["result:value_error"]
                and (job.usage or {}).get("validation_version") != VALIDATION_VERSION
            ):
                replacement = request_analysis(
                    session, identifier, automatic=True, force=True, taxonomy=taxonomy
                )
                if replacement is not None:
                    replacement.usage = {
                        **replacement.usage,
                        "requested_reason": "title_validation_corrected",
                    }
                continue
            current = job is not None and (
                job.input_hash == snapshot_hash(snapshot)
                and job.editorial_revision == article.editorial_revision
                and analysis_catalog_current(job, taxonomy, snapshot)
                and job.prompt_version == PROMPT_VERSION
                and job.outcome not in {"superseded", "content_date_deferred"}
            )
            if not meaningful_text(snapshot["text"]):
                reasons = ["insufficient_source_text"]
            elif not current or (job is not None and _needs_topic_discovery(job)):
                # Only one active analysis can own this article. The worker
                # revalidates each transferred output against its own digest.
                replacement = request_analysis(
                    session, identifier, automatic=True, force=True, taxonomy=taxonomy
                )
                if (
                    get_settings().topic_retrieval_enabled
                    and job is not None
                    and replacement is not None
                    and job.editorial_revision == replacement.editorial_revision
                    and job.input_hash == replacement.input_hash
                    and job.status == "succeeded"
                ):
                    from devfeed_core.job_retries import preserve_analysis_steps

                    preserve_analysis_steps(job, replacement)
                    replacement.usage = {
                        **replacement.usage,
                        "previous_analysis": str(job.id),
                        "requested_reason": "topic_discovery"
                        if _needs_topic_discovery(job)
                        else "catalog_changed",
                    }
                continue
            elif job is not None and job.status == "failed":
                reasons = ["analysis_failed", job.error or "analysis_attempts_exhausted"]
            elif job is not None and job.result.get("topic_match_status") == "no_topic_match":
                reasons = ["no_supported_topic_match"]
            elif job is not None and job.result.get("topic_match_status") == "no_primary_topic":
                reasons = ["no_supported_primary_topic"]
            else:
                assert job is not None  # A current analysis above requires an existing job.
                evaluation = evaluate_publication(session, article, job, taxonomy=taxonomy)
                decision = evaluation
                if decision["status"] == "would_publish":
                    apply_publication_policy(
                        session, article, job, taxonomy=taxonomy, evaluation=evaluation
                    )
                    counts["articles_published"] += 1
                    continue
                reasons = decision["reasons"]
                if job.outcome == "insufficient_evidence":
                    reasons = ["insufficient_analysis_evidence"]
                # Allow matching topic research to finish before recording a blocked decision.
                if (
                    job.result.get("developer_relevance") != "unrelated"
                    and (
                        "missing_active_primary_topic" in reasons
                        or job.outcome == "insufficient_evidence"
                    )
                    and now < article.automation_started_at + TOPIC_WAIT
                    and pending_topic_matches(session, snapshot)
                ):
                    continue
            decision = apply_publication_policy(
                session,
                article,
                job,
                taxonomy=taxonomy,
                evaluation=evaluation,
            )
            if decision["status"] == "rejected":
                counts["articles_rejected"] += 1
            elif (
                get_settings().topic_retrieval_enabled
                and job is not None
                and current
                and job.outcome == "insufficient_evidence"
                and now >= article.automation_started_at + TOPIC_WAIT
            ):
                # Editorial changes and newly approved topics still wake the
                # article. Do not poll an unchanged blocked result every 5 min.
                article.automation_next_check_at = now + timedelta(hours=6)
    return counts
