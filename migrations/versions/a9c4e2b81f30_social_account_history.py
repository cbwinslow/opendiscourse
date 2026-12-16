"""Preserve historical social-media handles and retired accounts (R24).

``core.person_social_account`` holds the current roster from the latest
``legislators-social-media.yaml``. When a politician changes a handle or drops
an account, reloading overwrote or deleted that row. ``core.person_social_account_history``
keeps every observed (bioguide, network, handle, external_id) with first_seen_at,
last_seen_at, and retired_at, and backfills from existing current rows.

Revision ID: a9c4e2b81f30
Revises: f1b7d3e9a204
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a9c4e2b81f30"
down_revision: str | Sequence[str] | None = "f1b7d3e9a204"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create core.person_social_account_history (if absent) and backfill from current rows."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS core.person_social_account_history (
            person_social_account_history_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            person_id uuid REFERENCES core.person(person_id) ON DELETE CASCADE,
            bioguide text NOT NULL,
            network text NOT NULL,
            handle text,
            external_id text,
            first_seen_at timestamptz NOT NULL DEFAULT now(),
            last_seen_at timestamptz NOT NULL DEFAULT now(),
            retired_at timestamptz,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            run_id uuid NOT NULL REFERENCES ingest.run(run_id),
            CONSTRAINT person_social_account_history_bioguide_check CHECK (btrim(bioguide) <> ''),
            CONSTRAINT person_social_account_history_network_check CHECK (btrim(network) <> ''),
            CONSTRAINT person_social_account_history_value_check CHECK (handle IS NOT NULL OR external_id IS NOT NULL)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS person_social_account_history_identity_idx "
        "ON core.person_social_account_history (bioguide, network, handle, external_id) "
        "NULLS NOT DISTINCT"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS person_social_account_history_person_idx "
        "ON core.person_social_account_history (person_id)"
    )
    op.execute(
        """
        INSERT INTO core.person_social_account_history (
            person_id, bioguide, network, handle, external_id,
            first_seen_at, last_seen_at, retired_at, source_artifact_id, run_id
        )
        SELECT
            person_id, bioguide, network, handle, external_id,
            loaded_at, loaded_at, NULL, source_artifact_id, run_id
        FROM core.person_social_account
        ON CONFLICT (bioguide, network, handle, external_id) DO NOTHING
        """
    )


def downgrade() -> None:
    """Drop core.person_social_account_history."""
    op.execute("DROP INDEX IF EXISTS core.person_social_account_history_person_idx")
    op.execute("DROP INDEX IF EXISTS core.person_social_account_history_identity_idx")
    op.execute("DROP TABLE IF EXISTS core.person_social_account_history")
