"""Durable admission accounting; failed or interrupted calls cannot regain budget."""

import uuid
from copy import deepcopy
from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from devfeed_core.ai_content import eligible_articles
from devfeed_core.analysis import snapshot_hash
from devfeed_core.article_topic_policy import proposal_condition
from devfeed_core.config import Settings, get_settings
from devfeed_core.inference_routing import total_tokens
from devfeed_core.json_types import JsonRecord
from devfeed_core.models import (
    Article,
    ArticleTag,
    Tag,
    TopicAnalysisJob,
    TopicDecisionRun,
    TopicMention,
    TopicProposal,
    utcnow,
)
from devfeed_core.pipeline_capacity import observe_capacity, topic_admission_limit
from devfeed_core.services import OperationConflict
from devfeed_core.topic_decisions import VERSION, DecisionDeferred


def initial_state(settings: Settings) -> JsonRecord:
    return {
        "version": VERSION,
        "limits": {
            "calls": settings.topic_decision_max_calls,
            "tokens": settings.topic_decision_max_tokens,
            "call_tokens": settings.topic_decision_call_tokens,
            "searches": settings.topic_decision_max_searches,
            "seconds": settings.topic_decision_max_seconds,
            "escalations": 1,
        },
        "calls": [],
    }


def reserve(
    state: JsonRecord,
    stage: str,
    *,
    escalated: bool = False,
    web: bool = False,
    minimum_tokens: int = 2000,
) -> JsonRecord:
    state = deepcopy(state)
    calls, limits = state["calls"], state["limits"]
    if any(call["status"] == "running" for call in calls):
        raise DecisionDeferred("interrupted_call_requires_review")
    if len(calls) >= limits["calls"]:
        raise DecisionDeferred("call_budget_exhausted")
    if escalated and sum(call["escalated"] for call in calls) >= limits["escalations"]:
        raise DecisionDeferred("escalation_budget_exhausted")
    tokens = min(
        limits["call_tokens"], limits["tokens"] - sum(call["charged_tokens"] for call in calls)
    )
    seconds = (
        limits["seconds"]
        - sum(call["seconds"] for call in calls)
        - state.get("evidence_seconds", 0)
    )
    searches = limits["searches"] - sum(call["charged_searches"] for call in calls)
    if tokens < minimum_tokens:
        raise DecisionDeferred("token_budget_exhausted")
    if seconds < 10:
        raise DecisionDeferred("time_budget_exhausted")
    if web and searches <= 0:
        raise DecisionDeferred("search_budget_exhausted")
    calls.append(
        {
            "stage": stage,
            "escalated": escalated,
            "status": "running",
            "reserved_tokens": tokens,
            "charged_tokens": tokens,
            "charged_searches": searches if web else 0,
            "seconds": min(seconds, get_settings().codex_timeout_seconds),
            "started_at": utcnow().isoformat(),
        }
    )
    return state


def settle(
    state: JsonRecord,
    index: int,
    *,
    usage: JsonRecord,
    searches: int,
    seconds: float,
    model: str | None,
    effort: str | None,
    succeeded: bool,
) -> JsonRecord:
    state = deepcopy(state)
    call = state["calls"][index]
    if call["status"] == "running":
        measured = total_tokens(usage)
        call.update(
            status="returned" if succeeded else "failed",
            tokens=usage,
            charged_tokens=(measured or call["reserved_tokens"])
            if succeeded
            else max(measured, call["reserved_tokens"]),
            charged_searches=searches if succeeded else max(searches, call["charged_searches"]),
            seconds=seconds,
            model=model,
            reasoning_effort=effort,
            finished_at=utcnow().isoformat(),
            usage_known=bool(measured),
        )
    return state


def schedule_decisions(
    factory: sessionmaker[Session], *, capacity: dict[str, int | bool] | None = None
) -> int:
    from devfeed_core.topic_branding import identity_proposal_condition

    settings = get_settings()
    if not (
        settings.ai_enabled and settings.full_automation and settings.ai_bounded_topics_enabled
    ):
        return 0
    limit = topic_admission_limit(observe_capacity() if capacity is None else capacity)
    if not limit:
        return 0
    with factory.begin() as session:
        if not session.scalar(select(func.pg_try_advisory_xact_lock(0x444643, 0))):
            return 0
        pending = session.scalar(
            select(func.count())
            .select_from(TopicAnalysisJob)
            .where(
                TopicAnalysisJob.proposal_id.in_(
                    select(TopicProposal.id).where(proposal_condition())
                ),
                TopicAnalysisJob.status.in_(["queued", "running"]),
            )
        )
        slots = min(settings.automation_batch_size, max(0, limit - (pending or 0)))
        if not slots:
            return 0
        attempted = (
            select(TopicDecisionRun.proposal_id)
            .where(TopicDecisionRun.proposal_id == TopicProposal.id)
            .exists()
        )
        busy = (
            select(TopicAnalysisJob.id)
            .where(
                TopicAnalysisJob.proposal_id == TopicProposal.id,
                TopicAnalysisJob.status.in_(["queued", "running"]),
            )
            .exists()
        )
        base = select(TopicProposal).where(
            TopicProposal.status == "pending",
            proposal_condition(),
            identity_proposal_condition(),
            ~attempted,
            ~busy,
        )
        # Reserve at least one slot for the oldest untouched work on every admission.
        # The remaining slots prefer exact-tag demand; priority never confers approval.
        fifo = max(1, (slots + 3) // 4)
        proposals = list(
            session.scalars(
                base.order_by(TopicProposal.created_at, TopicProposal.id)
                .limit(fifo)
                .with_for_update(skip_locked=True)
            ).all()
        )
        remaining = slots - len(proposals)
        if remaining and len(proposals) == fifo:
            mentions = (
                select(TopicMention.slug, func.count().label("articles"))
                .group_by(TopicMention.slug)
                .subquery()
            )
            demand = (
                select(
                    Tag.slug.label("slug"), func.count(func.distinct(Article.id)).label("articles")
                )
                .join(ArticleTag, ArticleTag.tag_id == Tag.id)
                .join(Article, Article.id == ArticleTag.article_id)
                .where(
                    Article.review_status == "pending",
                    Article.publication_status == "unpublished",
                    eligible_articles(),
                    Tag.auto_link_topic.is_(True),
                )
                .group_by(Tag.slug)
                .subquery()
            )
            ranked = base.outerjoin(mentions, mentions.c.slug == TopicProposal.slug)
            priority: ColumnElement[int] = func.coalesce(mentions.c.articles, 0)
            if settings.article_topic_proposals_enabled:
                ranked = ranked.outerjoin(demand, demand.c.slug == TopicProposal.slug)
                priority = case(
                    (TopicProposal.origin == "article_subject", priority),
                    else_=func.coalesce(demand.c.articles, 0),
                )
            proposals.extend(
                session.scalars(
                    ranked.where(TopicProposal.id.not_in([p.id for p in proposals]))
                    .order_by(
                        priority.desc(),
                        TopicProposal.created_at,
                        TopicProposal.id,
                    )
                    .limit(remaining)
                    .with_for_update(of=TopicProposal, skip_locked=True)
                ).all()
            )
        for proposal in proposals:
            session.add(
                TopicAnalysisJob(
                    proposal_id=proposal.id,
                    input_hash=snapshot_hash(proposal.proposed),
                    input_snapshot={"topic": deepcopy(proposal.proposed), "evidence": []},
                    requested_by={
                        "subject": VERSION,
                        "issuer": "devfeed",
                        "organization_id": "system",
                        "name": "Bounded topic review",
                    },
                    prompt_version=VERSION,
                )
            )
            proposal.research_requested = False
        recovered = 0
        if len(proposals) < slots:
            recoverable = session.scalars(
                select(TopicDecisionRun.proposal_id)
                .join(TopicProposal, TopicProposal.id == TopicDecisionRun.proposal_id)
                .where(
                    TopicProposal.status == "pending",
                    proposal_condition(),
                    identity_proposal_condition(),
                    ~busy.correlate(TopicProposal),
                    TopicDecisionRun.status == "deferred",
                    TopicDecisionRun.reason.in_(RECOVERABLE_REASONS),
                    func.coalesce(func.jsonb_array_length(TopicDecisionRun.state["grants"]), 0) < 2,
                )
                .order_by(TopicDecisionRun.updated_at, TopicDecisionRun.proposal_id)
                .limit(slots - len(proposals))
            ).all()
            for identifier in recoverable:
                try:
                    grant_budget(
                        session,
                        identifier,
                        calls=2,
                        tokens=min(64000, settings.topic_decision_max_tokens),
                        actor="topic-automation",
                        note="Resume independent topic verification.",
                        automatic=True,
                    )
                except OperationConflict:
                    continue
                recovered += 1
        return len(proposals) + recovered


def actionable_topic_backlog(session: Session) -> bool:
    """Deferred/manual cases do not block background research forever."""
    from devfeed_core.topic_branding import identity_proposal_condition

    return bool(
        session.scalar(
            select(TopicProposal.id)
            .outerjoin(TopicDecisionRun, TopicDecisionRun.proposal_id == TopicProposal.id)
            .where(
                TopicProposal.status == "pending",
                proposal_condition(),
                identity_proposal_condition(),
                (TopicDecisionRun.proposal_id.is_(None)) | (TopicDecisionRun.status == "active"),
            )
            .limit(1)
        )
    )


def relationship_allowance(session: Session) -> bool:
    """Check operational policy before the final PostgreSQL quota reservation."""
    settings = get_settings()
    if settings.ai_quota_pacing_enabled:
        from devfeed_core.quota_pacing import current_pause_reason

        return current_pause_reason(settings) is None
    if not settings.ai_bounded_topics_enabled:
        return True
    if settings.relationship_pause_for_topic_backlog and actionable_topic_backlog(session):
        return False
    # Exact admission is serialized immediately before transport. This cheap
    # preflight avoids querying analytics while holding a business transaction.
    return settings.relationship_daily_call_budget > 0


def _relationship_policy_allowed() -> bool:
    from devfeed_core.db import session_factory

    with session_factory().begin() as session:
        return relationship_allowance(session)


async def admit_relationship_call(values: JsonRecord, *, settings: Settings) -> bool:
    """Check pacing and commit the reservation before dispatch."""
    import asyncio

    import psycopg
    from sqlalchemy.exc import SQLAlchemyError

    from devfeed_core.inference_ledger import InferenceLedger

    try:
        if not await asyncio.to_thread(_relationship_policy_allowed):
            return False
        limit = (
            None if settings.ai_quota_pacing_enabled else settings.relationship_daily_call_budget
        )
        return await InferenceLedger(settings).admit(values, limit)
    except (psycopg.Error, SQLAlchemyError, TimeoutError, TypeError, ValueError):
        return False


BUDGET_REASONS = {
    "token_budget_exhausted",
    "inference_token_budget_exhausted",
    "call_budget_exhausted",
    "time_budget_exhausted",
    "search_budget_exhausted",
}
RECOVERABLE_REASONS = BUDGET_REASONS | {
    "evidence_unavailable",
    "identity_sources_unavailable",
    "evidence_expired",
    "decision_dependency_failure",
}


def _fresh_checkpoint(state: JsonRecord, max_age: int) -> bool:
    pages = (state.get("evidence") or {}).get("pages") or []
    try:
        return bool(pages) and all(
            0 <= (utcnow() - datetime.fromisoformat(page["fetched_at"])).total_seconds() < max_age
            for page in pages
        )
    except (KeyError, ValueError, TypeError):
        return False


def grant_budget(
    session: Session,
    proposal_id: uuid.UUID,
    *,
    calls: int,
    tokens: int,
    note: str,
    actor: str,
    automatic: bool = False,
) -> JsonRecord:
    """Explicit operator recovery. Preserve all spent budget and earlier evidence audits."""

    if not (
        1 <= calls <= 5
        and 2000 <= tokens <= 64000
        and 1 <= len(note.strip()) <= 500
        and 1 <= len(actor.strip()) <= 100
    ):
        raise ValueError("Supply 1-5 calls, 2000-64000 tokens, an actor and a bounded reason")
    # Lock every existing job before the proposal, matching worker lock order.
    jobs = session.scalars(
        select(TopicAnalysisJob)
        .where(TopicAnalysisJob.proposal_id == proposal_id)
        .order_by(TopicAnalysisJob.id)
        .with_for_update()
    ).all()
    proposal = session.get(TopicProposal, proposal_id, with_for_update=True)
    run = session.get(TopicDecisionRun, proposal_id, with_for_update=True)
    if (
        proposal is None
        or proposal.status != "pending"
        or run is None
        or run.status not in {"deferred", "review"}
    ):
        raise OperationConflict(
            "Only a pending deferred or manual-review decision can receive budget"
        )
    if any(job.status in {"queued", "running"} for job in jobs):
        raise OperationConflict("Wait for the current job before granting budget")
    if automatic and (run.status != "deferred" or run.reason not in RECOVERABLE_REASONS):
        raise OperationConflict("Topic decision no longer needs automatic recovery")
    state = deepcopy(run.state)
    if len(state.get("grants", [])) >= 2:
        raise OperationConflict(
            "Two additional budgets were already granted; review this topic manually"
        )
    previous_hash = run.input_hash
    state.setdefault("grants", []).append(
        {
            "actor": actor,
            "note": note,
            "granted_at": utcnow().isoformat(),
            "calls": calls,
            "tokens": tokens,
            "previous_input_hash": previous_hash,
            "previous_state_hash": snapshot_hash(run.state),
            "previous_call_tokens": state["limits"]["call_tokens"],
            "call_tokens": get_settings().topic_decision_call_tokens,
        }
    )
    for call in state["calls"]:
        if call["status"] == "running":
            call["status"] = "unknown"  # Retain full reservations for the lost invocation.
    # Only resume checkpoints for the same proposal and still-current evidence.
    # Explicit operator grants retain their fresh-research semantics.
    resume = (
        automatic
        and run.reason in BUDGET_REASONS
        and previous_hash == snapshot_hash(proposal.proposed)
        and _fresh_checkpoint(state, get_settings().topic_evidence_max_age_seconds)
    )
    if not resume:
        for key in (
            "discovery",
            "evidence",
            "hint_evidence",
            "draft",
            "draft_verification",
            "escalated_draft",
            "escalated_draft_verification",
            "escalated_verification",
        ):
            state.pop(key, None)
        if automatic:
            urls = list(
                dict.fromkeys(
                    item["url"]
                    for item in proposal.evidence
                    if item.get("article_id") and isinstance(item.get("url"), str)
                )
            )[:3]
            if urls:
                state["discovery"] = {
                    "sources": [{"url": url} for url in urls],
                    "reason": "Evaluate the articles linked to this topic proposal.",
                }
    for key, extra in {
        "calls": calls,
        "tokens": tokens,
        "searches": 4,
        "seconds": 240,
        "escalations": 1,
    }.items():
        state["limits"][key] += extra
    # An explicit grant adopts the current per-call guard, without forgiving any
    # consumed capacity. Otherwise an old undersized guard can never be repaired.
    state["limits"]["call_tokens"] = get_settings().topic_decision_call_tokens
    run.state, run.status, run.reason = state, "active", None
    run.input_hash, run.updated_at = snapshot_hash(proposal.proposed), utcnow()
    job = TopicAnalysisJob(
        proposal_id=proposal.id,
        input_hash=run.input_hash,
        input_snapshot={"topic": deepcopy(proposal.proposed), "evidence": []},
        requested_by={
            "subject": actor,
            "issuer": "devfeed",
            "organization_id": "system",
            "name": "Explicit budget grant",
        },
        prompt_version=VERSION,
    )
    session.add(job)
    session.flush()
    return {"proposal_id": str(proposal.id), "job_id": str(job.id), "limits": state["limits"]}
