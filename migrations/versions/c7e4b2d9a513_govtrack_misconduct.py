"""Congressional misconduct and disciplinary actions from GovTrack (CC0-1.0).

Revision ID: c7e4b2d9a513
Revises: d4b8e2f6a913
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "c7e4b2d9a513"
down_revision: str | Sequence[str] | None = "d4b8e2f6a913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create typed tables for Congressional misconduct cases and dated consequences."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.member_misconduct (
            misconduct_key text PRIMARY KEY,
            govtrack_id integer NOT NULL,
            person_id uuid REFERENCES core.person (person_id),
            link_status text NOT NULL CHECK (link_status IN ('linked', 'unmatched_govtrack_id')),
            published_name text NOT NULL,
            allegation text NOT NULL,
            summary_text text,
            tags_text text,
            tags text[] NOT NULL DEFAULT '{}',
            is_resolved boolean,
            first_action_year smallint,
            last_action_year smallint,
            consequence_count smallint NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id),
            raw_record jsonb NOT NULL,
            CHECK ((person_id IS NOT NULL) = (link_status = 'linked'))
        );

        CREATE INDEX IF NOT EXISTS member_misconduct_person_idx
            ON fact.member_misconduct (person_id, last_action_year)
            WHERE person_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS member_misconduct_govtrack_idx
            ON fact.member_misconduct (govtrack_id);
        CREATE INDEX IF NOT EXISTS member_misconduct_tags_gin_idx
            ON fact.member_misconduct USING gin (tags);

        CREATE TABLE IF NOT EXISTS fact.member_misconduct_consequence (
            misconduct_key text NOT NULL REFERENCES fact.member_misconduct (misconduct_key) ON DELETE CASCADE,
            ordinal smallint NOT NULL,
            action_date date,
            action_year smallint,
            action_date_text text,
            body text,
            action text,
            detail_text text,
            link text,
            tags_text text,
            tags text[] NOT NULL DEFAULT '{}',
            raw_record jsonb NOT NULL,
            PRIMARY KEY (misconduct_key, ordinal)
        );

        CREATE INDEX IF NOT EXISTS member_misconduct_consequence_year_idx
            ON fact.member_misconduct_consequence (action_year)
            WHERE action_year IS NOT NULL;

        COMMENT ON TABLE fact.member_misconduct IS
            'Congressional ethics investigations, censures, expulsions, and other misconduct cases from govtrack/misconduct (CC0-1.0), linked strictly by GovTrack ID.';
        COMMENT ON TABLE fact.member_misconduct_consequence IS
            'Dated institutional actions and outcomes for each misconduct case, retaining official committee/ethics links.';
        COMMENT ON COLUMN fact.member_misconduct_consequence.action_date IS
            'Populated only when the source gives a full YYYY-MM-DD date; partial dates (YYYY or YYYY-MM) stay in action_date_text and action_year.';
        """
    )


def downgrade() -> None:
    """Drop misconduct tables; retained YAML evidence stays in DATA_ROOT."""
    op.execute(
        "DROP TABLE IF EXISTS fact.member_misconduct_consequence; "
        "DROP TABLE IF EXISTS fact.member_misconduct;"
    )
