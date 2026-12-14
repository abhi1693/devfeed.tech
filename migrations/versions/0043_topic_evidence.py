"""Collect article subject evidence and retain relationship qualifications."""

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def _origins(*, expanded):
    origins = "'import','article_enrichment','ai_analysis'"
    if expanded:
        origins += ",'article_subject'"
    op.drop_constraint("topic_proposals_origin_check", "topic_proposals", type_="check")
    op.create_check_constraint(
        "topic_proposals_origin_check", "topic_proposals", f"origin IN ({origins})"
    )


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "topic_mentions",
        sa.Column("slug", sa.String(100), primary_key=True),
        sa.Column(
            "article_id",
            sa.Uuid(),
            sa.ForeignKey("articles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("publisher", sa.String(255), nullable=False),
        sa.Column("quote", sa.String(500), nullable=False),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_topic_mentions_article_id", "topic_mentions", ["article_id"])
    _origins(expanded=True)
    op.add_column(
        "topic_relationship_scans",
        sa.Column("selection_version", sa.Integer(), nullable=False, server_default="0"),
    )
    # Bulk catalog edits (notably the kind migration) bypassed the ORM event.
    # Repair just the scheduler's cached identity, never a job or review snapshot.
    # Existing cursors and in-flight ownership survive. Enabling evidence ranking
    # starts the new selection pass separately, once per active scan.
    op.execute("""
        WITH profiles AS (
            SELECT t.id, jsonb_build_object(
                'id', t.id, 'name', t.name, 'slug', t.slug, 'kind', t.kind,
                'aliases', t.aliases, 'description', t.description, 'website_url', t.website_url
            ) AS snapshot
            FROM topics AS t WHERE t.status='active'
        )
        UPDATE topic_relationship_scans AS s
        SET topic_snapshot = p.snapshot
        FROM profiles AS p
        WHERE p.id=s.topic_id AND s.topic_snapshot IS DISTINCT FROM p.snapshot
    """)
    for table in ("topic_relations", "topic_relation_proposals"):
        op.add_column(table, sa.Column("scope", sa.String(300)))
    # Other ranking columns already participate in refresh_topics_revision.
    # Invalidate the exact same transactional snapshot on domain/graph edits.
    op.execute("""
        CREATE FUNCTION refresh_topic_context() RETURNS trigger LANGUAGE plpgsql AS $fn$
        BEGIN
            UPDATE catalog_revisions SET revision=gen_random_uuid() WHERE name='topics';
            RETURN NULL;
        END $fn$
    """)
    op.execute("""
        CREATE TRIGGER topic_website_revision AFTER UPDATE OF website_url ON topics
        FOR EACH ROW WHEN (OLD.website_url IS DISTINCT FROM NEW.website_url)
        EXECUTE FUNCTION refresh_topic_context()
    """)
    # Rebuilding the catalog loads both topics and the large tag vocabulary.
    # Only a change to an unqualified typed edge affects candidate ranking.
    for event, predicate in (
        ("INSERT", "NEW.relation <> 'related_to' AND NEW.scope IS NULL"),
        ("DELETE", "OLD.relation <> 'related_to' AND OLD.scope IS NULL"),
        (
            "UPDATE",
            """((OLD.relation <> 'related_to' AND OLD.scope IS NULL)
                OR (NEW.relation <> 'related_to' AND NEW.scope IS NULL))
            AND (OLD.topic_id, OLD.related_topic_id, OLD.relation, OLD.scope)
                IS DISTINCT FROM (NEW.topic_id, NEW.related_topic_id, NEW.relation, NEW.scope)""",
        ),
    ):
        op.execute(f"""
            CREATE TRIGGER topic_graph_revision_{event.lower()} AFTER {event}
            ON topic_relations FOR EACH ROW WHEN ({predicate})
            EXECUTE FUNCTION refresh_topic_context()
        """)
    op.execute("""
        CREATE TRIGGER topic_graph_revision_truncate AFTER TRUNCATE
        ON topic_relations FOR EACH STATEMENT EXECUTE FUNCTION refresh_topic_context()
    """)
    op.execute("UPDATE catalog_revisions SET revision=gen_random_uuid() WHERE name='topics'")


def downgrade():
    # Never turn qualified relationships into stronger, unconditional assertions.
    if op.get_bind().scalar(
        sa.text("""
        SELECT EXISTS(SELECT FROM topic_relations WHERE scope IS NOT NULL
            OR relation NOT IN ('uses_language','depends_on','implements','part_of','related_to'))
        OR EXISTS(SELECT FROM topic_relation_proposals WHERE scope IS NOT NULL
            OR relation NOT IN ('uses_language','depends_on','implements','part_of','related_to'))
        OR EXISTS(SELECT FROM topic_proposals WHERE origin='article_subject')
        OR EXISTS(SELECT FROM topic_mentions)
    """)
    ):
        raise RuntimeError(
            "Export and reconcile topic discovery and new relationships before downgrade"
        )
    for event in ("insert", "delete", "update", "truncate"):
        op.execute(f"DROP TRIGGER topic_graph_revision_{event} ON topic_relations")
    op.execute("DROP TRIGGER topic_website_revision ON topics")
    op.execute("DROP FUNCTION refresh_topic_context()")
    for table in ("topic_relations", "topic_relation_proposals"):
        op.drop_column(table, "scope")
    op.drop_column("topic_relationship_scans", "selection_version")
    _origins(expanded=False)
    op.drop_table("topic_mentions")
    op.execute("UPDATE catalog_revisions SET revision=gen_random_uuid() WHERE name='topics'")
