"""Relationship review tokens and eligibility follow the researched topic identities."""

import uuid
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from devfeed_core.models import Topic, TopicAnalysisJob, TopicRelationProposal
from devfeed_core.services import OperationConflict, RecordNotFound
from devfeed_core.topic_relationships import (
    RelationshipResearchResult,
    active_topic,
    approval_blocker,
    proposal_excludes,
    proposal_hash,
    proposal_view,
    research_current,
    topic_snapshot,
)
from pydantic import ValidationError

NOW = datetime(2026, 10, 22, 12, tzinfo=UTC)


def topic(name, *, kind="framework", status="active"):
    return Topic(
        id=uuid.uuid4(),
        name=name,
        slug=name.lower(),
        kind=kind,
        status=status,
        aliases=[],
        description=f"The {name} developer technology.",
        website_url=f"https://{name.lower()}.example/",
    )


@pytest.fixture
def researched():
    source, target = topic("React"), topic("JavaScript", kind="language")
    proposal = TopicRelationProposal(
        id=uuid.uuid4(),
        job_id=uuid.uuid4(),
        topic_id=source.id,
        related_topic_id=target.id,
        relation="uses_language",
        explanation="React components are written in JavaScript.",
        evidence_url="https://react.dev/learn",
        evidence_title="Writing React components",
        evidence_quote="React components are JavaScript functions that return markup.",
        topic_snapshot=topic_snapshot(source),
        related_topic_snapshot=topic_snapshot(target),
        status="pending",
        created_at=NOW - timedelta(hours=1),
        created_by={"subject": "research-requester"},
        reviewed_at=None,
        reviewed_by=None,
        review_note=None,
    )
    return proposal, {source.id: source, target.id: target}


class TopicLookup:
    """Supply already-loaded primary-key rows without implementing query behavior."""

    def __init__(self, topics):
        self.topics = topics

    def get(self, model, identifier):
        assert model is Topic
        return self.topics.get(identifier)


@pytest.mark.parametrize("endpoint", ["topic_id", "related_topic_id"])
@pytest.mark.parametrize("state", ["missing", "proposed", "rejected"])
def test_approval_requires_both_endpoints_to_remain_active(researched, endpoint, state):
    proposal, topics = researched
    identifier = getattr(proposal, endpoint)
    if state == "missing":
        topics.pop(identifier)
    else:
        topics[identifier].status = state
    result = proposal_view(proposal, topics)
    assert not result.can_approve
    assert result.approval_blocker == "Both topics must still be active before approval"
    assert proposal.status == "pending" and proposal.reviewed_at is None


@pytest.mark.parametrize("endpoint", ["topic_id", "related_topic_id"])
@pytest.mark.parametrize("field", ["name", "slug", "kind", "aliases", "description", "website_url"])
def test_topic_identity_changes_require_fresh_research_before_approval(researched, endpoint, field):
    proposal, topics = researched
    current = topics[getattr(proposal, endpoint)]
    changed = {
        "name": current.name + " platform",
        "slug": current.slug + "-platform",
        "kind": "technology",
        "aliases": [current.name + " platform"],
        "description": "A revised description clarifies which developer technology this denotes.",
        "website_url": current.website_url + "official/",
    }
    setattr(current, field, changed[field])
    blocker = approval_blocker(proposal, topics)
    assert (
        blocker == "A topic changed after research. Reject this suggestion and run research again"
    )
    result = proposal_view(proposal, topics)
    assert not result.can_approve and result.approval_blocker == blocker
    assert result.topic_name == proposal.topic_snapshot["name"]
    assert result.related_topic_name == proposal.related_topic_snapshot["name"]


def test_unchanged_pending_proposal_is_reviewable_without_implicitly_approving_it(researched):
    proposal, topics = researched
    result = proposal_view(proposal, topics)
    assert result.can_approve and result.approval_blocker is None
    assert result.status == proposal.status == "pending"
    assert result.content_hash == proposal_hash(proposal)
    assert (
        result.evidence_url == proposal.evidence_url
        and result.evidence_quote == proposal.evidence_quote
    )
    assert result.reviewed_by is None and result.reviewed_at is None


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_reviewed_history_remains_readable_without_offering_another_approval(researched, decision):
    proposal, topics = researched
    proposal.status = decision
    proposal.reviewed_at, proposal.reviewed_by, proposal.review_note = (
        NOW,
        {"subject": "editor"},
        "Reviewed the official documentation.",
    )
    topics[proposal.related_topic_id].description = "The topic evolved after the review."
    result = proposal_view(proposal, topics)
    assert result.status == decision and not result.can_approve and result.approval_blocker is None
    assert result.reviewed_by == {"subject": "editor"}
    assert result.review_note == proposal.review_note and result.reviewed_at == NOW


@pytest.mark.parametrize(
    "field,value",
    [
        ("relation", "related_to"),
        ("explanation", "Official documentation establishes this direct technical relationship."),
        ("evidence_url", "https://react.dev/reference/react"),
        ("evidence_title", "React reference documentation"),
        ("evidence_quote", "React lets you build user interfaces out of individual pieces."),
    ],
)
def test_review_token_changes_when_the_proposed_relationship_or_evidence_changes(
    researched, field, value
):
    proposal, _ = researched
    before = proposal_hash(proposal)
    setattr(proposal, field, value)
    assert proposal_hash(proposal) != before


@pytest.mark.parametrize("snapshot_field", ["topic_snapshot", "related_topic_snapshot"])
def test_review_token_binds_both_snapshots_and_is_independent_of_dictionary_order(
    researched, snapshot_field
):
    proposal, _ = researched
    before = proposal_hash(proposal)
    proposal.topic_snapshot = dict(reversed(list(proposal.topic_snapshot.items())))
    proposal.related_topic_snapshot = dict(reversed(list(proposal.related_topic_snapshot.items())))
    assert proposal_hash(proposal) == before
    setattr(
        proposal,
        snapshot_field,
        {**getattr(proposal, snapshot_field), "description": "The researched definition changed."},
    )
    assert proposal_hash(proposal) != before


def test_pending_suggestions_block_duplicates_until_their_review_is_resolved(researched):
    proposal, topics = researched
    snapshots = {str(identifier): topic_snapshot(value) for identifier, value in topics.items()}
    snapshots[str(proposal.related_topic_id)]["description"] = "The catalog has since changed."
    assert proposal_excludes(proposal, snapshots)


@pytest.mark.parametrize("endpoint", ["topic_id", "related_topic_id"])
def test_rejected_suggestion_is_not_repeated_until_a_researched_identity_changes(
    researched, endpoint
):
    proposal, topics = researched
    proposal.status, proposal.reviewed_at, proposal.reviewed_by = (
        "rejected",
        NOW,
        {"subject": "editor"},
    )
    proposal.review_note = "The source does not establish a direct dependency."
    snapshots = {str(identifier): topic_snapshot(value) for identifier, value in topics.items()}
    assert proposal_excludes(proposal, snapshots)
    snapshots[str(getattr(proposal, endpoint))]["description"] = (
        "A materially changed topic definition."
    )
    assert not proposal_excludes(proposal, snapshots)


def test_topic_snapshot_uses_research_identity_without_operational_or_branding_metadata():
    current = topic("React")
    before = topic_snapshot(current)
    assert before["aliases"] == [] and before["id"] == str(current.id)
    current.managed_logo = {"source_url": "https://images.example/react.png"}
    current.updated_at = NOW
    assert topic_snapshot(current) == before
    assert "managed_logo" not in before and "updated_at" not in before


@pytest.mark.parametrize("state", ["active", "proposed", "rejected", "missing"])
def test_relationship_research_reads_only_existing_active_topics(state):
    current = topic("React", status=state if state != "missing" else "active")
    lookup = TopicLookup({current.id: current} if state != "missing" else {})
    if state == "active":
        assert active_topic(lookup, current.id) is current
    elif state == "missing":
        with pytest.raises(RecordNotFound, match="Topic not found"):
            active_topic(lookup, current.id)
    else:
        with pytest.raises(OperationConflict, match="requires active topics"):
            active_topic(lookup, current.id)


@pytest.mark.parametrize("change", [None, "identity", "rejected", "deleted"])
def test_research_results_are_current_only_for_the_original_active_focal_topic(change):
    current = topic("React")
    peer = topic("JavaScript", kind="language")
    snapshots = {str(value.id): topic_snapshot(value) for value in (current, peer)}
    job = TopicAnalysisJob(
        id=uuid.uuid4(),
        topic_id=current.id,
        status="running",
        attempts=1,
        available_at=NOW - timedelta(minutes=1),
        created_at=NOW - timedelta(minutes=1),
        lease_token=uuid.uuid4(),
        lease_until=NOW + timedelta(minutes=5),
        input_snapshot={
            "topic": deepcopy(snapshots[str(current.id)]),
            "snapshots": snapshots,
            "catalog": [
                [str(value.id), value.name, value.slug, value.kind] for value in (current, peer)
            ],
            "excluded_edges": [],
            "related_topic_id": None,
        },
        requested_by={"subject": "research-requester"},
    )
    topics = {current.id: current}
    if change == "identity":
        current.description = "A different technology definition."
    elif change == "rejected":
        current.status = "rejected"
    elif change == "deleted":
        topics.clear()
    assert research_current(TopicLookup(topics), job) is (change is None)


def test_research_reason_budget_accepts_bounded_explanation_and_rejects_unbounded_output():
    accepted = RelationshipResearchResult(relationships=[], reasons=["x" * 500])
    assert accepted.relationships == [] and len(accepted.reasons[0]) == 500
    with pytest.raises(ValidationError, match="Research reasons must be bounded"):
        RelationshipResearchResult(relationships=[], reasons=["x" * 501])


@pytest.mark.parametrize(
    ("source", "peer", "url", "quote", "expected"),
    [
        (
            "Swift",
            "Chai",
            "https://gtk.gitlab.io/gtk-swift/",
            "This is a GTK+ language binding project for Swift programming language.",
            False,
        ),
        (
            "Swift",
            "GTK+",
            "https://gtk.gitlab.io/gtk-swift/",
            "This is a GTK+ language binding project for Swift programming language.",
            True,
        ),
        (
            "React",
            "JavaScript",
            "https://react.dev/learn",
            "JavaScript functions return markup.",
            True,
        ),
        (
            "JavaScript",
            "React",
            "https://react.dev/learn",
            "JavaScript functions return markup.",
            True,
        ),
        (
            "React",
            "JavaScript",
            "https://other.dev/",
            "React Native supports JavaScriptCore.",
            False,
        ),
        ("Azure", "Azure Functions", "https://other.dev/", "Deploy Azure Functions.", False),
        (
            "React",
            "JavaScript",
            "https://react.dev/",
            "React needs JavaScript " + "test " * 24,
            False,
        ),
        ("React", "JavaScript", "https://react.dev/", "", False),
        ("React", "JavaScript", "https://github.com/dev/react-ui/v2", "Use JavaScript.", False),
        ("React", "JavaScript", "https://github.com/dev/react/v2", "Use JavaScript.", True),
        ("Go", "CLI", "https://other.dev/", "A CLI to go anywhere.", False),
    ],
)
def test_research_must_bind_both_distinct_entities(source, peer, url, quote, expected):
    from devfeed_core.relationship_candidates import endpoint_evidence

    profiles = [
        {
            "name": name,
            "website_url": (
                "https://github.com/dev/react" if "github.com" in url else "https://react.dev/"
            )
            if name == "React"
            else None,
        }
        for name in (source, peer)
    ]
    assert endpoint_evidence(*profiles, url, quote) is expected


def test_profile_and_publication_leads_are_nontransitive_and_direction_independent():
    from devfeed_core.relationship_candidates import shortlist

    a, b, c, d, e, f, g = [uuid.uuid4() for _ in range(7)]
    profiles = {
        a: dict(
            name="Spinner",
            description="A plugin for Atlas Router.",
            website_url="https://tools.dev/spinner",
        ),
        b: dict(name="Route Library", aliases=["Atlas Router"]),
        c: dict(
            name="Widgets", description="Based on Spinner.", website_url="https://tools.dev/widgets"
        ),
        d: dict(name="Kits", description="Uses Widgets."),
        e: dict(name="CLI"),
        f: dict(name="tool", kind="technology"),
    }
    signals = shortlist({a}, profiles.items(), [(a, e, 2), (a, f, 1), (a, g, 2)])
    assert signals == {
        a: {
            b: ["description names peer"],
            c: ["peer description names topic", "same registered project site"],
            e: ["2 published articles cover both"],
        }
    }


def test_scope_is_covered_by_review_hash_and_independent_verification(researched):
    from devfeed_core.relationship_verification import verification_input
    from devfeed_core.topics import RelationWrite

    proposal, _ = researched
    original = proposal_hash(proposal)
    assert "scope" not in verification_input(proposal)
    proposal.scope = "Windows test builds"
    proposal.relation = "runs_on"
    expected = proposal_hash(proposal)
    proposal.scope = "Linux production builds"
    assert proposal_hash(proposal) not in {expected, original}
    assert verification_input(proposal)["scope"] == proposal.scope
    with pytest.raises(ValidationError):
        RelationWrite(
            topic_id=proposal.topic_id,
            related_topic_id=proposal.related_topic_id,
            relation="runs_on",
            scope="   ",
        )


@pytest.mark.parametrize(
    "state,marker",
    [
        ("transport_error", "temporarily unavailable"),
        ("quote_not_found", "could not be verified"),
        ("incomplete", "incomplete"),
        ("uncertain", "could not be confirmed"),
        ("unsupported", "different entities"),
        ("stale", "incomplete"),
    ],
)
def test_negative_semantics_are_distinct_from_unavailable_verification(researched, state, marker):
    from devfeed_core.relationship_verification import VERSION
    from devfeed_core.research_evidence import VERIFICATION_VERSION, citation_key
    from devfeed_core.topic_remediation import relationship_review_reason

    row, _ = researched
    key = citation_key(row.evidence_url, row.evidence_quote)
    citation = (
        {"status": "verified"}
        if state not in {"transport_error", "quote_not_found"}
        else {"status": "unverified", "reason": state}
    )
    check = {
        "input_hash": "0" * 64 if state == "stale" else proposal_hash(row),
        "exact_entities": False,
        "verdict": state,
        "reason": "A namesake appeared on the page.",
    }
    result = {
        "evidence_verification": {"version": VERIFICATION_VERSION, "checks": {key: citation}},
        "relationship_verification": {
            "version": VERSION,
            "checks": {} if state == "incomplete" else {str(row.id): check},
        },
    }
    reject, reason = relationship_review_reason(result, row, "timeout")
    assert reject == (state == "unsupported")
    assert marker in reason
    if reject:
        assert check["reason"] in reason


@pytest.mark.parametrize(
    "mode",
    [
        "supported",
        "missing-identity",
        "same",
        "unknown",
        "outside",
        "existing",
        "prior",
        "superseded",
        "changed",
        "removed",
        "inactive",
    ],
)
def test_evidence_selection_cannot_create_an_unbound_or_duplicate_proposal(
    researched, monkeypatch, mode
):
    from unittest.mock import Mock

    from devfeed_core.config import get_settings
    from devfeed_core.topic_relationships import apply_relationship_research

    monkeypatch.setattr(get_settings(), "relationship_evidence_ranking_enabled", True)
    proposal, topics = researched
    source, target = proposal.topic_id, proposal.related_topic_id
    snapshot = {
        "topic": proposal.topic_snapshot,
        "snapshots": {str(key): topic_snapshot(t) for key, t in topics.items()},
    }
    job = TopicAnalysisJob(
        id=proposal.job_id,
        topic_id=source,
        input_snapshot=snapshot,
        requested_by=proposal.created_by,
    )
    relationship = {
        "topic_id": source,
        "related_topic_id": target,
        "relation": "integrates_with",
        "scope": "Only with the optional adapter",
        "explanation": "React integrates with JavaScript via an adapter.",
        "evidence_url": proposal.evidence_url,
        "evidence_title": proposal.evidence_title,
        "evidence_quote": proposal.evidence_quote,
    }
    if mode == "same":
        relationship["related_topic_id"] = source
    elif mode == "outside":
        relationship["topic_id"] = uuid.uuid4()
    elif mode == "unknown":
        relationship["related_topic_id"] = uuid.uuid4()
    elif mode == "missing-identity":
        relationship["evidence_quote"] = "We use an optional adapter."
    elif mode == "superseded":
        topics[source].status = "rejected"
    elif mode == "changed":
        topics[target].name = "Different project"
    elif mode == "removed":
        del topics[target]
    elif mode == "inactive":
        topics[target].status = "rejected"
    session = Mock()
    session.get.side_effect = lambda _, identifier: topics.get(identifier)
    session.scalar.return_value = mode == "existing"
    session.scalars.return_value = [proposal] if mode == "prior" else []
    session.flush.side_effect = lambda: setattr(session.add.call_args.args[0], "id", proposal.id)
    result = RelationshipResearchResult(relationships=[relationship], reasons=[])
    if mode in {"same", "unknown", "outside"}:
        with pytest.raises(ValueError, match="focal"):
            apply_relationship_research(session, job, result)
        session.add.assert_not_called()
        return
    outcome, ids = apply_relationship_research(session, job, result)
    if mode == "supported":
        assert outcome == "enriched" and ids == [str(proposal.id)]
        assert session.add.call_args.args[0].scope == relationship["scope"]
    else:
        assert outcome == ("superseded" if mode == "superseded" else "no_additions")
        assert ids == []
        session.add.assert_not_called()
        assert bool((job.result or {}).get("unbound_evidence")) == (mode == "missing-identity")


@pytest.mark.parametrize(
    "mode", ["missing", "stale", "inactive", "approved", "rejected", "duplicate"]
)
def test_review_keeps_scope_and_never_overwrites_an_existing_edge(researched, mode):
    from unittest.mock import Mock

    from devfeed_core.topic_relationships import RelationshipReview, review_relationship

    proposal, topics = researched
    proposal.scope = "Windows builds only"
    proposal.relation = "compatible_with"
    decision = "rejected" if mode == "rejected" else "approved"
    review = RelationshipReview(decision=decision, expected_input_hash=proposal_hash(proposal))
    if mode == "stale":
        proposal.scope = "All platforms"
    elif mode == "inactive":
        topics[proposal.topic_id].status = "rejected"
    session = Mock()
    session.scalar.side_effect = [None if mode == "missing" else proposal, mode == "duplicate"]
    session.scalars.return_value = list(topics.values())
    session.get.side_effect = lambda _, identifier: topics.get(identifier)
    if mode in {"missing", "stale", "inactive"}:
        with pytest.raises(RecordNotFound if mode == "missing" else OperationConflict):
            review_relationship(session, proposal.id, review, {})
        session.add.assert_not_called()
        return
    value = review_relationship(session, proposal.id, review, {"name": "Editor"})
    assert value.status == decision and value.reviewed_by == {"name": "Editor"}
    if mode == "approved":
        assert session.add.call_args.args[0].scope == proposal.scope
    else:
        session.add.assert_not_called()


@pytest.mark.parametrize("mode", ["preserve", "clear", "replace", "reversed"])
def test_manual_symmetric_link_rejects_reverse_duplicate_and_honors_scope_presence(
    researched, mode
):
    from unittest.mock import Mock

    from devfeed_core.models import TopicRelation
    from devfeed_core.topics import RelationWrite, relate_topics

    proposal, topics = researched
    edge = TopicRelation(
        topic_id=proposal.topic_id,
        related_topic_id=proposal.related_topic_id,
        relation="alternative_to",
        scope="Python 3.11",
    )
    session = Mock()
    session.get.side_effect = [*topics.values(), edge if mode == "reversed" else None, edge]
    extras = (
        {}
        if mode in {"preserve", "reversed"}
        else {"scope": None if mode == "clear" else "Python 3.12"}
    )
    body = RelationWrite(
        topic_id=edge.topic_id,
        related_topic_id=edge.related_topic_id,
        relation=edge.relation,
        **extras,
    )
    if mode == "reversed":
        with pytest.raises(OperationConflict, match="reverse"):
            relate_topics(session, body)
    else:
        assert relate_topics(session, body).scope == extras.get("scope", "Python 3.11")
