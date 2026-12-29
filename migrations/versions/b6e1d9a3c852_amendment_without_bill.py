"""Keep an amendment that Congress.gov lists without the bill or treaty it changes.

Senate amendment 4204 of the 107th Congress is such a record. It is stored with ``names_no_bill`` in its metadata;
an amendment without a bill, a treaty or that mark is still refused.

Revision ID: b6e1d9a3c852
Revises: f4c8b1d6e903
"""

from __future__ import annotations

from alembic import op

revision = "b6e1d9a3c852"
down_revision = "f4c8b1d6e903"
branch_labels = None
depends_on = None

_KNOWN = "bill_id IS NOT NULL OR (treaty_congress IS NOT NULL AND treaty_number IS NOT NULL)"


def _replace(rule: str) -> None:
    op.execute(
        "ALTER TABLE core.bill_amendment DROP CONSTRAINT IF EXISTS bill_amendment_changes_something, "
        f"ADD CONSTRAINT bill_amendment_changes_something CHECK ({rule})"
    )


def upgrade() -> None:
    """Accept the mark beside a bill and a treaty."""
    _replace(f"{_KNOWN} OR metadata ? 'names_no_bill'")


def downgrade() -> None:
    """Refused by the database while such an amendment is stored: its row would be lost."""
    _replace(_KNOWN)
