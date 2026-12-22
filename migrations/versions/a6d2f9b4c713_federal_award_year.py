"""Every federal award, by fiscal year: ``fact.federal_award_year`` and its agency names.

One row per award and fiscal year, summed from the publisher's transactions, partitioned by year.

Revision ID: a6d2f9b4c713
Revises: f7a3d1c8e264
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a6d2f9b4c713"
down_revision: str | Sequence[str] | None = "f7a3d1c8e264"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the agency list, the partitioned award table and its year partitions."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.federal_award_agency (
            agency_code text NOT NULL,
            sub_agency_code text NOT NULL,
            agency_name text,
            sub_agency_name text,
            CONSTRAINT federal_award_agency_pkey PRIMARY KEY (agency_code, sub_agency_code)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.federal_award_year (
            fiscal_year smallint NOT NULL,
            award_key text NOT NULL,
            award_group text NOT NULL,
            award_type_code text,
            award_id text,
            recipient_uei text,
            recipient_organization_id uuid REFERENCES core.organization(organization_id),
            parent_uei text,
            recipient_name text,
            recipient_county_geoid text,
            recipient_district_geoid text,
            place_state_fips text,
            place_county_geoid text,
            place_district_geoid text,
            place_country_code text,
            agency_code text,
            sub_agency_code text,
            program_code text,
            product_code text,
            competition_code text,
            description text,
            obligated_amount numeric(20,2) NOT NULL,
            loan_face_value numeric(20,2),
            transaction_count integer NOT NULL,
            first_action_date date,
            last_action_date date,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            CONSTRAINT federal_award_year_pkey PRIMARY KEY (fiscal_year, award_key),
            CONSTRAINT federal_award_year_group_check CHECK (
                award_group IN ('contracts', 'contract_vehicles', 'grants', 'direct_payments', 'loans', 'other', 'unspecified')),
            CONSTRAINT federal_award_year_transactions_check CHECK (transaction_count > 0)
        ) PARTITION BY LIST (fiscal_year)
        """
    )
    for year in range(2007, 2031):
        op.execute(
            f"CREATE TABLE IF NOT EXISTS fact.federal_award_year_{year} PARTITION OF fact.federal_award_year FOR VALUES IN ({year})"
        )
    op.execute("CREATE INDEX IF NOT EXISTS federal_award_year_recipient_idx ON fact.federal_award_year (recipient_organization_id)")
    op.execute("CREATE INDEX IF NOT EXISTS federal_award_year_place_idx ON fact.federal_award_year (place_district_geoid, fiscal_year)")


def downgrade() -> None:
    """Drop both tables; their rows can be loaded again from the retained files."""
    op.execute("DROP TABLE IF EXISTS fact.federal_award_year")
    op.execute("DROP TABLE IF EXISTS fact.federal_award_agency")
