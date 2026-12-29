"""Keep the revision that the live warehouse recorded on 2026-12-29; it changes nothing.

It began as a merge of two heads (the BLS tables and the CBO bridge view) and was installed before it was in the
repository. #384 has since put those two in one line, so it now only follows the BLS tables. Do not rename or remove it:
a database that recorded it could then no longer be upgraded.

Revision ID: d4a9e1b7c302
Revises: c2f8a6d4b139
"""

from __future__ import annotations

revision = "d4a9e1b7c302"
down_revision = "c2f8a6d4b139"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Nothing to change."""


def downgrade() -> None:
    """Nothing to change."""
