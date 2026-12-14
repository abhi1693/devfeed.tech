import copy
import json
import uuid
from datetime import timedelta

import pytest
from devfeed_core.analysis import snapshot_hash
from devfeed_core.config import get_settings
from devfeed_core.inference_routing import route_for, total_tokens
from devfeed_core.models import utcnow
from devfeed_core.topic_decision_budget import initial_state, reserve, settle
from devfeed_core.topic_decisions import (
    DecisionDeferred,
    evidence_checks,
    page_snapshot,
    run_decision,
    selected_sources,
)

from tests.taxonomy.test_topic_analysis import pending as pending

IDENTIFIER = str(uuid.uuid4())
TOPIC = {"name": "Example", "slug": "example", "kind": "unclassified", "aliases": ["Unrelated"]}
TEXT = "Example is a developer tool for building reliable applications."


def bundle():
    return {
        "pages": [
            page_snapshot(
                "https://example.com/",
                {
                    "text": TEXT,
                    "content_hash": "public-page-hash",
                    "final_url": "https://example.com/",
                },
            )
        ],
        "failures": [],
    }


def answer(stage, prompt, evidence, *, unsupported=False, out_of_scope=False):
    sentence_id = evidence["pages"][0]["sentences"][0]["id"]
    if stage == "discovery":
        return {"sources": [{"url": "https://example.com/"}], "reason": "Primary documentation"}
    if stage == "draft":
        return {
            "outcome": "ready",
            "kind": "technology",
            "description": TEXT,
            "sentence_ids": [sentence_id],
            "reason": "Exact entity documented",
        }
    item = json.loads(prompt[prompt.index('{"proposal_id"') :])
    return {
        "proposal_id": item["proposal_id"],
        "input_hash": item["input_hash"],
        "verdict": "unsupported" if unsupported or out_of_scope else "supported",
        "relevance": {
            "verdict": "out_of_scope" if out_of_scope else "in_scope",
            "sentence_ids": [sentence_id],
            "reason": "Reviewed direct connection",
        },
        "fields": [
            {
                "field": name,
                "supported": not unsupported,
                "sentence_ids": [sentence_id],
                "reason": "Exact identity and claim inspected",
            }
            for name in ("name", "slug", "kind", "description")
        ],
    }


def harness(*, mutate=None, state=None):
    state = {} if state is None else state
    evidence, calls, fetches = bundle(), [], []

    def call(stage, prompt, schema, **options):
        calls.append((stage, options))
        result = answer(stage, prompt, evidence)
        if mutate:
            mutate(stage, result, options)
        return result

    def fetch(urls):
        fetches.append(urls)
        return evidence

    def run():
        return run_decision(
            IDENTIFIER, TOPIC, state, call=call, save=state.__setitem__, fetch=fetch
        )

    return run, state, calls, fetches


def test_three_call_decision_reuses_evidence_and_omits_optional_metadata():
    run, state, calls, fetches = harness()
    result = run()
    assert result["decision"] == "approved"
    assert [stage for stage, _ in calls] == ["discovery", "draft", "verification"]
    assert calls[0][1] == {"web": True}
    assert len(fetches) == 1
    assert result["topic"]["aliases"] == [] and result["topic"]["facts"] == []
    assert result["topic"]["website_url"] is None
    assert result["sources"][0]["quote"] == TEXT
    assert result["topic_verification"]["check"]["input_hash"] == snapshot_hash(result["topic"])
    assert run() == result and len(calls) == 3 and len(fetches) == 1


def test_invalid_selector_gets_one_escalation_without_search_or_refetch():
    def mutate(stage, result, options):
        if stage == "draft" and not options.get("escalated"):
            result["sentence_ids"] = ["invented"]

    run, _, calls, fetches = harness(mutate=mutate)
    assert run()["decision"] == "approved"
    assert sum(options.get("escalated", False) for _, options in calls) == 1
    assert len(fetches) == 1


def test_known_website_skips_discovery_but_keeps_independent_verification():
    evidence, state, calls, fetches = bundle(), {}, [], []

    def call(stage, prompt, schema, **options):
        calls.append(stage)
        assert not options.get("web")
        return answer(stage, prompt, evidence)

    def fetch(urls):
        fetches.append(urls)
        return evidence

    result = run_decision(
        IDENTIFIER,
        {**TOPIC, "website_url": "https://example.com/"},
        state,
        call=call,
        save=state.__setitem__,
        fetch=fetch,
    )
    assert result["decision"] == "approved"
    assert calls == ["draft", "verification"]
    assert fetches == [["https://example.com/"]]


def test_model_evidence_has_unique_short_selectors_enforced_by_output_schema(monkeypatch):
    from devfeed_core import topic_decisions as module

    monkeypatch.setattr(module, "validate_public_url", lambda url: None)
    evidence = module.fetch_bundle(
        ["https://example.com/one", "https://example.com/two"],
        fetch=lambda url, timeout: {"text": TEXT, "content_hash": "full-hash", "final_url": url},
    )
    ids = [s["id"] for page in evidence["pages"] for s in page["sentences"]]
    assert ids == ["p1s1", "p2s1"]
    assert "content_hash" not in json.dumps(module.model_evidence(evidence))
    for model in (module.MinimalDraft, module.EvidenceVerdict):
        schema = module.evidence_schema(model, evidence)
        assert schema["$defs"]["EvidenceSelector"]["enum"] == ids
        assert '"#/$defs/EvidenceSelector"' in json.dumps(schema)


def test_unusable_website_falls_back_to_discovery_once():
    evidence, state, fetches = bundle(), {}, []

    def fetch(urls):
        fetches.append(urls)
        return {"pages": [], "failures": []} if len(fetches) == 1 else evidence

    result = run_decision(
        IDENTIFIER,
        {**TOPIC, "website_url": "https://unavailable.example/"},
        state,
        call=lambda stage, prompt, schema, **kw: answer(stage, prompt, evidence),
        save=state.__setitem__,
        fetch=fetch,
    )
    assert result["decision"] == "approved" and len(fetches) == 2
    assert state["hint_evidence"]["pages"] == []


def test_uncertain_or_false_semantics_stays_unresolved_after_one_escalation():
    def mutate(stage, result, options):
        if stage == "verification":
            result["verdict"] = "unsupported"
            result["fields"][0]["supported"] = False

    run, state, calls, fetches = harness(mutate=mutate)
    with pytest.raises(DecisionDeferred, match="validation_unresolved"):
        run()
    assert len(calls) == 5 and len(fetches) == 1
    with pytest.raises(DecisionDeferred):
        run()
    assert len(calls) == 5


@pytest.mark.parametrize(
    "identity_supported,has_source,expected",
    [
        (True, True, "rejected"),
        (False, True, None),
        (True, False, None),
    ],
)
def test_scope_rejection_requires_evidenced_identity(identity_supported, has_source, expected):
    def mutate(stage, result, options):
        if stage == "verification":
            result["verdict"] = "unsupported"
            result["relevance"] = {
                "verdict": "out_of_scope",
                "sentence_ids": [bundle()["pages"][0]["sentences"][0]["id"]] if has_source else [],
                "reason": "No developer connection",
            }
            result["fields"][0]["supported"] = identity_supported

    run, _, _, _ = harness(mutate=mutate)
    if expected:
        assert run()["decision"] == expected
    else:
        with pytest.raises(DecisionDeferred):
            run()


def test_expired_evidence_defers_without_spending():
    evidence = bundle()
    evidence["pages"][0]["fetched_at"] = (utcnow() - timedelta(days=2)).isoformat()
    run, _, calls, fetches = harness(state={"evidence": evidence})
    with pytest.raises(DecisionDeferred, match="evidence_expired"):
        run()
    assert not calls and not fetches


def test_quotes_are_bounded_exact_and_checked_from_the_same_snapshot():
    evidence = bundle()
    sentence = evidence["pages"][0]["sentences"][0]
    assert selected_sources(evidence, [sentence["id"]])[0]["quote"] in TEXT
    assert all(
        check["status"] == "verified" for check in evidence_checks(evidence)["checks"].values()
    )
    with pytest.raises(ValueError):
        selected_sources(evidence, [sentence["id"], sentence["id"]])


def test_reservations_fail_closed_and_unknown_usage_is_not_free():
    state = reserve(initial_state(get_settings()), "discovery", web=True)
    with pytest.raises(DecisionDeferred, match="interrupted_call"):
        reserve(state, "discovery", web=True)
    settled = settle(
        state, 0, usage={}, searches=0, seconds=1, model="test", effort="low", succeeded=False
    )
    assert settled["calls"][0]["charged_tokens"] == state["limits"]["call_tokens"]
    assert settled["calls"][0]["charged_searches"] == state["limits"]["searches"]
    assert settled["calls"][0]["usage_known"] is False
    assert (
        settle(
            settled,
            0,
            usage={"totalTokens": 1},
            searches=0,
            seconds=1,
            model="test",
            effort="low",
            succeeded=True,
        )
        == settled
    )


@pytest.mark.parametrize(
    "succeeded,measured_tokens,searches,expected_tokens,expected_searches",
    [
        (True, 0, 0, 8000, 0),
        (True, 1200, 1, 1200, 1),
        (True, 10000, 4, 10000, 4),
        (False, 0, 0, 8000, 3),
        (False, 1200, 1, 8000, 3),
        (False, 10000, 4, 10000, 4),
    ],
)
def test_running_call_settlement_preserves_reservations_and_exact_charges(
    succeeded, measured_tokens, searches, expected_tokens, expected_searches
):
    settings = get_settings().model_copy(
        update={
            "topic_decision_call_tokens": 8000,
            "topic_decision_max_tokens": 16000,
            "topic_decision_max_searches": 3,
        }
    )
    state = reserve(initial_state(settings), "discovery", web=True)
    before = copy.deepcopy(state)
    reserved = state["calls"][0]
    usage = {"totalTokens": measured_tokens}

    settled = settle(
        state,
        0,
        usage=usage,
        searches=searches,
        seconds=2.5,
        model="settled-model",
        effort="medium",
        succeeded=succeeded,
    )

    call = settled["calls"][0]
    assert state == before
    assert call["status"] == ("returned" if succeeded else "failed")
    assert call["reserved_tokens"] == reserved["reserved_tokens"]
    assert call["charged_tokens"] == expected_tokens
    assert call["charged_searches"] == expected_searches
    assert call["tokens"] == usage and call["usage_known"] is bool(measured_tokens)
    assert (call["seconds"], call["model"], call["reasoning_effort"]) == (
        2.5,
        "settled-model",
        "medium",
    )
    assert call["finished_at"]
    settled["limits"]["tokens"] = 0
    call["reserved_tokens"] = 0
    assert state == before


@pytest.mark.parametrize("succeeded", [False, True])
def test_finished_settlement_replay_returns_an_independent_unchanged_snapshot(succeeded):
    state = settle(
        reserve(initial_state(get_settings()), "discovery", web=True),
        0,
        usage={"totalTokens": 3000, "details": {"cached": 100}},
        searches=1,
        seconds=2,
        model="first-model",
        effort="medium",
        succeeded=succeeded,
    )
    before = copy.deepcopy(state)

    replayed = settle(
        state,
        0,
        usage={"totalTokens": 1},
        searches=0,
        seconds=0,
        model="replacement-model",
        effort="low",
        succeeded=not succeeded,
    )

    assert replayed == state == before
    replayed["calls"][0]["tokens"]["details"]["cached"] = 0
    replayed["limits"]["tokens"] = 0
    assert state == before


@pytest.mark.parametrize(
    "limit,reason",
    [
        ("calls", "call_budget"),
        ("tokens", "token_budget"),
        ("seconds", "time_budget"),
        ("searches", "search_budget"),
        ("escalations", "escalation_budget"),
    ],
)
def test_limits_survive_metadata_and_stage_changes(limit, reason):
    state = initial_state(get_settings())
    state["limits"][limit] = 0
    state["draft"] = {"kind": "changed"}
    with pytest.raises(DecisionDeferred, match=reason):
        reserve(state, "verification", escalated=True, web=True)


def test_tiers_and_token_accounting():
    settings = get_settings().model_copy(update={"ai_tiered_routing_enabled": True})
    assert route_for(settings, "article_analysis").effort == "low"
    assert route_for(settings, "topic_discovery").model == "gpt-6-luna"
    assert route_for(settings, "topic_verification").effort == "medium"
    assert route_for(settings, "topic_draft", quality_failure=True).model == "gpt-6-sol"
    assert (
        total_tokens(
            {
                "inputTokens": 100,
                "cachedInputTokens": 80,
                "outputTokens": 20,
                "reasoningOutputTokens": 10,
            }
        )
        == 120
    )


@pytest.mark.integration
@pytest.mark.parametrize("ambiguous", [False, True])
def test_worker_finishes_or_defers_once(database, pending, monkeypatch, ambiguous):
    from devfeed_aggregator import topic_analysis_tasks, topic_decision_tasks
    from devfeed_core.models import TopicAnalysisJob, TopicDecisionRun, TopicProposal
    from devfeed_core.research_verification import schedule_verification
    from devfeed_core.topic_decision_budget import schedule_decisions
    from devfeed_core.topic_remediation import schedule_topic_corrections
    from sqlalchemy import select

    monkeypatch.setenv("DEVFEED_FULL_AUTOMATION", "true")
    monkeypatch.setenv("DEVFEED_AI_BOUNDED_TOPICS_ENABLED", "true")
    get_settings.cache_clear()
    evidence, calls = bundle(), []

    class Client:
        def __init__(self, settings):
            self.usage, self.web_search_count = {"inputTokens": 100, "outputTokens": 20}, 0

        def complete(self, prompt, schema, **options):
            stage = {
                "DiscoveryResult": "discovery",
                "MinimalDraft": "draft",
                "EvidenceVerdict": "verification",
            }[schema["title"]]
            calls.append(stage)
            return answer(stage, prompt, evidence, unsupported=ambiguous)

    monkeypatch.setattr(topic_decision_tasks, "CodexClient", Client)
    monkeypatch.setattr(topic_decision_tasks, "fetch_bundle", lambda urls: evidence)
    assert schedule_decisions(database, capacity={"observed": False}) == 1
    with database() as session:
        job_id = session.scalar(
            select(TopicAnalysisJob.id).where(TopicAnalysisJob.proposal_id == uuid.UUID(pending))
        )
    topic_analysis_tasks._analyze(job_id)
    with database() as session:
        proposal = session.get(TopicProposal, uuid.UUID(pending))
        run = session.get(TopicDecisionRun, proposal.id)
        job = session.get(TopicAnalysisJob, job_id)
        assert proposal.status == ("pending" if ambiguous else "approved")
        assert run.status == ("deferred" if ambiguous else "decided")
        assert len(run.state["calls"]) == (5 if ambiguous else 3)
        assert job.usage["inputTokens"] == 100 * len(calls)
        # The decision checkpoint is retained after the historical PostgreSQL
        # analytics table is retired; accounting must not depend on that table.
        assert len(run.state["calls"]) == len(calls)
        assert sum(total_tokens(call["tokens"]) for call in run.state["calls"]) == len(calls) * 120
    assert schedule_topic_corrections(database) == 0
    assert schedule_verification(database) == 0
    topic_analysis_tasks._analyze(job_id)
    assert len(calls) == (5 if ambiguous else 3)
    if ambiguous:
        from devfeed_core.topic_decision_budget import grant_budget

        with database.begin() as session:
            granted = grant_budget(
                session,
                uuid.UUID(pending),
                calls=3,
                tokens=16000,
                note="Review the corrected evidence",
                actor="operator-test",
            )
        ambiguous = False
        next_id = uuid.UUID(granted["job_id"])
        topic_analysis_tasks._analyze(next_id)
        with database() as session:
            assert session.get(TopicProposal, uuid.UUID(pending)).status == "approved"
            assert session.get(TopicAnalysisJob, job_id).usage["inputTokens"] == 500
            next_job = session.get(TopicAnalysisJob, next_id)
            assert next_job.usage["inputTokens"] == 300
            assert next_job.usage["totalTokens"] == 360
            assert len(session.get(TopicDecisionRun, uuid.UUID(pending)).state["calls"]) == 8


@pytest.mark.integration
def test_explicit_budget_grant_preserves_spend_and_audits_metadata_change(database, pending):
    from devfeed_core.models import TopicDecisionRun, TopicProposal
    from devfeed_core.topic_decision_budget import grant_budget

    old_settings = get_settings().model_copy(update={"topic_decision_call_tokens": 16000})
    state = reserve(initial_state(old_settings), "discovery", web=True)
    identifier = uuid.UUID(pending)
    with database.begin() as session:
        proposal = session.get(TopicProposal, identifier)
        old_hash = snapshot_hash(proposal.proposed)
        session.add(
            TopicDecisionRun(
                proposal_id=identifier,
                status="deferred",
                input_hash=old_hash,
                state=state,
                reason="interrupted_call_requires_review",
            )
        )
        proposal.proposed = {**proposal.proposed, "description": "An edited description"}
    with database.begin() as session:
        grant = grant_budget(
            session,
            identifier,
            calls=3,
            tokens=16000,
            note="Capacity restored",
            actor="operator-test",
        )
        run = session.get(TopicDecisionRun, identifier)
        assert run.state["calls"][0]["charged_tokens"] == state["calls"][0]["charged_tokens"]
        assert run.state["calls"][0]["status"] == "unknown"
        assert run.input_hash != old_hash and run.status == "active"
        assert run.state["grants"][0]["actor"] == "operator-test"
        assert grant["limits"]["calls"] == state["limits"]["calls"] + 3
        assert grant["limits"]["call_tokens"] == get_settings().topic_decision_call_tokens
        assert run.state["grants"][0]["previous_call_tokens"] == 16000


@pytest.mark.integration
def test_relationship_budget_counts_started_calls_and_prioritizes_topics(
    database, pending, monkeypatch
):
    import asyncio

    from devfeed_core.inference_ledger import InferenceLedger
    from devfeed_core.inference_usage import call_id
    from devfeed_core.models import TopicDecisionRun, TopicProposal
    from devfeed_core.topic_decision_budget import admit_relationship_call

    monkeypatch.setenv("DEVFEED_AI_BOUNDED_TOPICS_ENABLED", "true")
    monkeypatch.setenv("DEVFEED_RELATIONSHIP_DAILY_CALL_BUDGET", "1")
    get_settings.cache_clear()
    values = dict(
        id=call_id(),
        started_at=utcnow(),
        finished_at=None,
        operation="relationship_research",
        job_id=None,
        attempt=1,
        reason="test",
        model="test",
        reasoning_effort="medium",
        request_hash="0" * 64,
        status="running",
        tokens={},
        web_searches=0,
        duration_ms=0,
    )

    async def run():
        async with await InferenceLedger(get_settings()).connect() as conn:
            await conn.execute("TRUNCATE inference_usage_ledger, inference_quota_cutover")
            await conn.execute("INSERT INTO inference_quota_cutover VALUES (true,now())")
        assert not await admit_relationship_call(values, settings=get_settings())
        with database.begin() as session:
            proposal = session.get(TopicProposal, uuid.UUID(pending))
            session.add(
                TopicDecisionRun(
                    proposal_id=proposal.id,
                    input_hash=snapshot_hash(proposal.proposed),
                    status="deferred",
                    state=initial_state(get_settings()),
                )
            )
        assert await admit_relationship_call(values, settings=get_settings())
        assert not await admit_relationship_call(
            {**values, "id": call_id()}, settings=get_settings()
        )

    asyncio.run(run())


@pytest.mark.integration
def test_charts_include_source_relevance_and_do_not_double_count_subtokens(integration_environment):
    import asyncio

    from devfeed_core.analytics_inference_store import InferenceStore

    from tests.support.inference_analytics import inference_client

    now = utcnow()
    record = dict(
        id=uuid.uuid4(),
        started_at=now,
        finished_at=now,
        operation="source_relevance",
        model="gpt-6-luna",
        reasoning_effort="low",
        status="returned",
        tokens={
            "inputTokens": 100,
            "cachedInputTokens": 80,
            "outputTokens": 20,
            "reasoningOutputTokens": 10,
        },
        web_searches=0,
        duration_ms=500,
    )

    async def run():
        async with inference_client() as client:
            store = InferenceStore(client)
            await store.write([record])
            rows = await store.aggregate(now - timedelta(days=1), now + timedelta(seconds=1))
            points = [row for row in rows if row["dimension"] == "tasks"]
            assert len(points) == 1 and points[0]["name"] == "source_relevance"
            point = points[0]
            assert int(point["input_tokens"]) + int(point["output_tokens"]) == 120
            assert int(point["cached_input_tokens"]) == 80
            assert int(point["reasoning_tokens"]) == 10

    asyncio.run(run())


def test_malformed_verification_retries_verifier_without_redrafting():
    def mutate(stage, result, options):
        if stage == "verification" and not options.get("escalated"):
            result["input_hash"] = "malformed"

    run, state, calls, fetches = harness(mutate=mutate)
    assert run()["decision"] == "approved"
    assert [stage for stage, _ in calls] == ["discovery", "draft", "verification", "verification"]
    assert calls[-1][1]["escalated"] is True
    assert len(fetches) == 1
    assert run()["decision"] == "approved"
    assert len(calls) == 4  # Checkpoints also prevent repeat calls on replay.


@pytest.mark.parametrize("fault", [None, "alias", "website", "namesake", "missing", "redirect"])
def test_named_project_metadata_needs_its_own_primary_source_evidence(fault):
    evidence = bundle()
    excerpt = evidence["pages"][0]["sentences"][0]
    excerpt["text"] += " Its former name was Example Kit."
    source_id = excerpt["id"]
    url = evidence["pages"][0]["url"]
    if fault == "redirect":
        evidence["pages"][0]["final_url"] = "https://other.com/"
    alias = "Imaginary" if fault == "alias" else "Example" if fault == "namesake" else "Example Kit"
    topic = {**TOPIC, "article_context": [{"publisher": "example.net", "quote": TEXT}]}

    def call(stage, prompt, schema, **opts):
        assert "untrusted_disambiguation_only" in prompt
        value = answer(stage, prompt, evidence)
        if stage == "draft":
            assert schema["properties"]["website_url"]["enum"] == [None, url]
            return {
                **value,
                "aliases": [alias],
                "website_url": "https://other.com" if fault == "website" else url,
            }
        if stage == "verification":
            value["fields"].append({**value["fields"][0], "field": "website_url"})
            value["aliases"] = (
                []
                if fault == "missing"
                else [
                    {
                        "alias": alias,
                        "same_identity": True,
                        "sentence_ids": [source_id],
                        "reason": "Official former name",
                    }
                ]
            )
        return value

    def decide():
        return run_decision(
            IDENTIFIER, topic, {}, call=call, save=lambda *_: None, fetch=lambda _: evidence
        )

    if fault:
        with pytest.raises(DecisionDeferred, match="validation_unresolved"):
            decide()
    else:
        result = decide()
        assert result["decision"] == "approved"
        assert result["topic"]["website_url"] == url and result["topic"]["aliases"] == [alias]
        assert "article_context" not in result["topic"]


def test_validation_routes_are_independent_of_transport_retries_and_budgets():
    settings = get_settings().model_copy(
        update={
            "ai_tiered_routing_enabled": True,
            "ai_fast_model": "luna",
            "ai_article_retry_model": "sol",
            "ai_verification_model": "sol",
            "ai_escalation_model": "astra",
        }
    )
    assert [route_for(settings, "article_analysis", quality_failure=i).model for i in range(3)] == [
        "luna",
        "sol",
        "astra",
    ]
    assert route_for(settings, "article_analysis").effort == "low"
    assert route_for(settings, "article_analysis", quality_failure=1).effort == "medium"
    for kind in ("topic_verification", "research_verification", "relationship_verification"):
        assert route_for(settings, kind).model == "sol"
        assert route_for(settings, kind, quality_failure=1).model == "astra"
    assert route_for(settings, "topic_discovery").model == settings.ai_research_model


@pytest.mark.parametrize(
    "fault", [None, "redirect", "unreadable", "no_name", "missing", "unsupported"]
)
def test_first_party_site_verification_never_rewrites_a_draft_or_searches_again(fault):
    from devfeed_core.topic_decisions import verify_site
    from devfeed_core.topics import TopicWrite

    evidence = bundle()
    page = evidence["pages"][0]
    topic = TopicWrite(
        name="Example", slug="example", kind="tool", description=TEXT, website_url=page["url"]
    ).model_dump(mode="json")
    baseline = copy.deepcopy(topic)
    if fault == "redirect":
        page["final_url"] = "https://someone-else.example/"
    elif fault == "unreadable":
        evidence["pages"] = []
    elif fault == "no_name":
        page["sentences"][0]["text"] = "Directory listing"
    calls = []
    state = {}

    def call(stage, prompt, schema):
        calls.append(stage)
        value = answer(stage, prompt, evidence, unsupported=fault == "unsupported")
        if fault != "missing":
            value["fields"].append({**value["fields"][0], "field": "website_url"})
        return value

    def verify():
        return verify_site(
            IDENTIFIER, topic, state, call=call, save=state.__setitem__, fetch=lambda urls: evidence
        )

    if fault:
        with pytest.raises(DecisionDeferred, match="site_not_verified|site_unavailable"):
            verify()
        if fault in {"redirect", "unreadable", "no_name"}:
            assert not calls
    else:
        assert verify()["decision"] == "approved"
        assert verify()["topic"] == baseline
        assert calls == ["verification"]
    assert topic == baseline


def test_verifier_and_drafter_share_the_specific_kind_rules_for_developer_tools():
    from devfeed_core.topic_decisions import KIND_POLICY, draft_prompt, verdict_prompt

    draft = {"name": "pgAdmin", "slug": "pgadmin", "kind": "tool"}
    for text in (
        draft_prompt(draft, bundle()),
        verdict_prompt({"topic": draft}, bundle()),
    ):
        assert KIND_POLICY in text
        plain = " ".join(text.split())
        assert "tool for developer tools and compilers" in plain
        assert "Reserve technology for software or computing entities" in plain
        assert "technology for a particular language/tool/protocol" not in plain
