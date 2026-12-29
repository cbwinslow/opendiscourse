"""Add fact.cbo_spending_account_key view for CBO-to-USAspending joins (CLO-306).

Revision ID: c6e1a4f8b295
Revises: b5d0f3a2c948
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "c6e1a4f8b295"
down_revision = "b5d0f3a2c948"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE VIEW fact.cbo_spending_account_key AS
        SELECT
            p.snapshot_id,
            p.vintage,
            p.fiscal_year,
            p.tin,
            CASE
                WHEN p.tin ~ '^[0-9]{3}-[0-9]{4}-'
                THEN split_part(p.tin, '-', 1) || '-' || split_part(p.tin, '-', 2)
                ELSE NULL
            END AS federal_account_code,
            CASE
                WHEN p.tin ~ '^[0-9]{3}-[0-9]{4}-'
                THEN split_part(p.tin, '-', 1)
                ELSE NULL
            END AS treasury_agency_code,
            CASE
                WHEN p.tin ~ '^[0-9]{3}-[0-9]{4}-'
                THEN split_part(p.tin, '-', 2)
                ELSE NULL
            END AS main_account_code,
            p.agency,
            p.bureau,
            p.title,
            p.function_code,
            p.subfunction_code,
            p.disc_or_mand,
            p.category,
            p.off_budget,
            p.budget_authority_millions,
            p.outlays_millions
        FROM fact.cbo_spending_account_projection p
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS fact.cbo_spending_account_key")
