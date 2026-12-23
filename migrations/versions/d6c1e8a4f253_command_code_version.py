"""Record which version of the code ran each command.

Revision ID: d6c1e8a4f253
Revises: c4f7a2e9b816
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d6c1e8a4f253"
down_revision: str | Sequence[str] | None = "c4f7a2e9b816"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE ingest.command_run ADD COLUMN IF NOT EXISTS code_version text; "
        "COMMENT ON COLUMN ingest.command_run.code_version IS "
        "'Git commit of the checkout that ran the command (+edited when files had local changes), or the package version.'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE ingest.command_run DROP COLUMN IF EXISTS code_version")
