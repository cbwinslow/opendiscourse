"""American Housing Survey records, 1973 onward: codes and numbers in typed lists, with every position named.

Revision ID: c5a9e2d7f418
Revises: b3f8d1a6e247
"""

from __future__ import annotations

from alembic import op

revision = "c5a9e2d7f418"
down_revision = "b3f8d1a6e247"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the file, column and record tables and the lookup of one named column."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.ahs_file (
            survey_year smallint NOT NULL,
            sample text NOT NULL,
            record_type text NOT NULL,
            source_member text NOT NULL,
            record_count integer NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            loaded_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ahs_file_pkey PRIMARY KEY (survey_year, sample, record_type),
            CONSTRAINT ahs_file_sample_check CHECK (sample IN ('national', 'metropolitan'))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.ahs_column (
            survey_year smallint NOT NULL,
            sample text NOT NULL,
            record_type text NOT NULL,
            column_name text NOT NULL,
            value_kind text NOT NULL,
            list_position smallint NOT NULL,
            file_position smallint NOT NULL,
            CONSTRAINT ahs_column_pkey PRIMARY KEY (survey_year, sample, record_type, column_name),
            CONSTRAINT ahs_column_value_kind_check CHECK (value_kind IN ('code', 'number')),
            CONSTRAINT ahs_column_file_fkey FOREIGN KEY (survey_year, sample, record_type)
                REFERENCES fact.ahs_file (survey_year, sample, record_type) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.ahs_record (
            survey_year smallint NOT NULL,
            sample text NOT NULL,
            record_type text NOT NULL,
            record_number integer NOT NULL,
            control text NOT NULL,
            codes text[] COMPRESSION lz4 NOT NULL,
            numbers numeric[] COMPRESSION lz4 NOT NULL,
            CONSTRAINT ahs_record_pkey PRIMARY KEY (survey_year, sample, record_type, record_number),
            CONSTRAINT ahs_record_file_fkey FOREIGN KEY (survey_year, sample, record_type)
                REFERENCES fact.ahs_file (survey_year, sample, record_type) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ahs_record_control_idx ON fact.ahs_record (survey_year, sample, control)")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fact.ahs_values(p_year integer, p_sample text, p_record_type text, p_column text)
        RETURNS TABLE (control text, record_number integer, code text, number numeric)
        LANGUAGE plpgsql STABLE AS $$
        DECLARE c fact.ahs_column;
        BEGIN
            SELECT * INTO c FROM fact.ahs_column a
            WHERE a.survey_year = p_year AND a.sample = p_sample AND a.record_type = p_record_type AND a.column_name = upper(p_column);
            IF NOT FOUND THEN
                RAISE EXCEPTION 'the % % % file has no column %', p_year, p_sample, p_record_type, p_column;
            END IF;
            RETURN QUERY SELECT r.control, r.record_number,
                CASE WHEN c.value_kind = 'code' THEN r.codes[c.list_position] END,
                CASE WHEN c.value_kind = 'number' THEN r.numbers[c.list_position] END
            FROM fact.ahs_record r
            WHERE r.survey_year = p_year AND r.sample = p_sample AND r.record_type = p_record_type;
        END $$
        """
    )
    op.execute(
        "COMMENT ON FUNCTION fact.ahs_values IS 'One named column of one American Housing Survey file, one row per record; "
        "join results by control (homes) or record_number (same file)'"
    )


def downgrade() -> None:
    """Drop the tables; every row can be loaded again from the retained files."""
    op.execute("DROP FUNCTION IF EXISTS fact.ahs_values(integer, text, text, text)")
    for table in ("ahs_record", "ahs_column", "ahs_file"):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
