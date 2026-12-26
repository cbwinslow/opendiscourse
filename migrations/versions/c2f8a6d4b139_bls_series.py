"""Every BLS time series: surveys, codes, series, values and what BLS adds to a value (ADR 0016).

Revision ID: c2f8a6d4b139
Revises: f1b9d3e7a268
"""

from __future__ import annotations

from alembic import op

revision = "c2f8a6d4b139"
down_revision = "f1b9d3e7a268"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS fact.bls_survey ( survey TEXT NOT NULL, survey_no SMALLINT NOT NULL, title TEXT, series_count INTEGER NOT NULL, value_count
    BIGINT NOT NULL, aspect_count BIGINT NOT NULL, undescribed_count INTEGER NOT NULL, first_year SMALLINT, last_year SMALLINT, loaded_at TIMESTAMP WITH
    TIME ZONE DEFAULT now() NOT NULL, PRIMARY KEY (survey), UNIQUE (survey_no) )
    """,
    """COMMENT ON TABLE fact.bls_survey IS 'The BLS surveys that are loaded, each as a whole.'""",
    """COMMENT ON COLUMN fact.bls_survey.survey IS 'The two letters BLS uses, such as cu; every series ID starts with them.'""",
    """COMMENT ON COLUMN fact.bls_survey.survey_no IS 'Series numbers of a survey run from survey_no * 1,000,000,000.'""",
    """COMMENT ON COLUMN fact.bls_survey.title IS 'The name in BLS''s own guide; empty where the folder has none.'""",
    """COMMENT ON COLUMN fact.bls_survey.undescribed_count IS 'Series that have values but no line in the published list of series; they are stored with their ID alone.'""",
    """
    CREATE TABLE IF NOT EXISTS fact.bls_file ( survey TEXT NOT NULL, file_name TEXT NOT NULL, use TEXT NOT NULL, line_count BIGINT, source_artifact_id
    UUID NOT NULL, PRIMARY KEY (survey, file_name), FOREIGN KEY(survey) REFERENCES fact.bls_survey (survey) ON DELETE CASCADE, FOREIGN
    KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    """COMMENT ON TABLE fact.bls_file IS 'The kept files each BLS survey was loaded from.'""",
    """COMMENT ON COLUMN fact.bls_file.use IS 'series, value, aspect, code, or kept (a guide or list that is kept as a file and not read).'""",
    """COMMENT ON COLUMN fact.bls_file.line_count IS 'Lines read, without the header. The same value can be printed in several files and is stored once.'""",
    """
    CREATE TABLE IF NOT EXISTS fact.bls_code_column ( survey TEXT NOT NULL, position SMALLINT NOT NULL, name TEXT NOT NULL, PRIMARY KEY (survey,
    position), FOREIGN KEY(survey) REFERENCES fact.bls_survey (survey) ON DELETE CASCADE )
    """,
    """COMMENT ON TABLE fact.bls_code_column IS 'What each place in bls_series.codes holds, for each survey.'""",
    """COMMENT ON COLUMN fact.bls_code_column.position IS 'Place in bls_series.codes, from 1.'""",
    """COMMENT ON COLUMN fact.bls_code_column.name IS 'The published column without _code; the same name in bls_code explains its codes.'""",
    """
    CREATE TABLE IF NOT EXISTS fact.bls_code ( survey TEXT NOT NULL, name TEXT NOT NULL, line_no INTEGER NOT NULL, code TEXT, title TEXT, details JSONB,
    PRIMARY KEY (survey, name, line_no), FOREIGN KEY(survey) REFERENCES fact.bls_survey (survey) ON DELETE CASCADE )
    """,
    """COMMENT ON TABLE fact.bls_code IS 'What each BLS code means.'""",
    """COMMENT ON COLUMN fact.bls_code.name IS 'The file the code comes from, such as area, item, period or footnote.'""",
    """COMMENT ON COLUMN fact.bls_code.line_no IS 'Line in the file, which is BLS''s own order.'""",
    """COMMENT ON COLUMN fact.bls_code.details IS 'The other columns of the line under their published names, such as display_level and naics_code.'""",
    """
    CREATE TABLE IF NOT EXISTS fact.bls_series ( series_no BIGINT NOT NULL, series_id TEXT COLLATE "C" NOT NULL, title TEXT, codes TEXT[], notes TEXT,
    begin_year SMALLINT, begin_period TEXT, end_year SMALLINT, end_period TEXT, PRIMARY KEY (series_no) )
    """,
    """COMMENT ON TABLE fact.bls_series IS 'Every BLS series. Look one up with fact.bls_find(series_id).'""",
    """COMMENT ON COLUMN fact.bls_series.series_no IS 'Survey number * 1,000,000,000 plus the place of the ID in the sorted survey. It can change when a survey is loaded again.'""",
    """COMMENT ON COLUMN fact.bls_series.codes IS 'The survey''s codes in the order of bls_code_column.'""",
    """COMMENT ON COLUMN fact.bls_series.notes IS 'Footnote codes, explained in bls_code under the name footnote.'""",
    """
    CREATE TABLE IF NOT EXISTS fact.bls_value ( series_no BIGINT NOT NULL, year SMALLINT NOT NULL, period TEXT COLLATE "C" NOT NULL, value NUMERIC, notes
    TEXT, PRIMARY KEY (series_no, year, period) )
    """,
    """COMMENT ON TABLE fact.bls_value IS 'Every published BLS value once, by series and period.'""",
    """COMMENT ON COLUMN fact.bls_value.period IS 'M01-M12 months, M13 the year''s average, Q01-Q04 quarters, S01-S02 half years, A01 the year; bls_code under the name period has the survey''s own list.'""",
    """COMMENT ON COLUMN fact.bls_value.value IS 'As printed, with its decimals. Empty where BLS prints a dash or nothing.'""",
    """COMMENT ON COLUMN fact.bls_value.notes IS 'Footnote codes, explained in bls_code under the name footnote.'""",
    """
    CREATE TABLE IF NOT EXISTS fact.bls_aspect ( series_no BIGINT NOT NULL, year SMALLINT NOT NULL, period TEXT COLLATE "C" NOT NULL, aspect_type TEXT
    COLLATE "C" NOT NULL, value_text TEXT, value NUMERIC, notes TEXT, PRIMARY KEY (series_no, year, period, aspect_type) )
    """,
    """COMMENT ON TABLE fact.bls_aspect IS 'More about a BLS value, such as its standard error or a 12-month change.'""",
    """COMMENT ON COLUMN fact.bls_aspect.period IS 'M01-M12 months, M13 the year''s average, Q01-Q04 quarters, S01-S02 half years, A01 the year; bls_code under the name period has the survey''s own list.'""",
    """COMMENT ON COLUMN fact.bls_aspect.value_text IS 'The entry where it is not a number, such as S-Jan. 2012.'""",
    """COMMENT ON COLUMN fact.bls_aspect.value IS 'As printed, with its decimals. Empty where BLS prints a dash or nothing.'""",
    """COMMENT ON COLUMN fact.bls_aspect.notes IS 'Footnote codes, explained in bls_code under the name footnote.'""",
)

#: The survey's range of numbers is put into each query as fixed numbers, so PostgreSQL opens only that survey's part of the table.
FUNCTIONS = (
    """
    CREATE OR REPLACE FUNCTION fact.bls_find(p_series_id text) RETURNS bigint LANGUAGE plpgsql STABLE AS $$
    DECLARE v_first bigint; v_found bigint;
    BEGIN
      SELECT survey_no * 1000000000::bigint INTO v_first FROM fact.bls_survey WHERE survey = lower(left(p_series_id, 2));
      IF v_first IS NULL THEN RETURN NULL; END IF;
      EXECUTE format('SELECT series_no FROM fact.bls_series WHERE series_no >= %s AND series_no < %s AND series_id = %L', v_first, v_first + 1000000000, p_series_id) INTO v_found;
      RETURN v_found;
    END $$
    """,
    """COMMENT ON FUNCTION fact.bls_find(text) IS 'The number of a BLS series, from its published ID. Empty when the survey is not loaded or has no such series.'""",
    """
    CREATE OR REPLACE FUNCTION fact.bls_history(p_series_id text) RETURNS TABLE (year smallint, period text, period_name text, value numeric, notes text) LANGUAGE plpgsql STABLE AS $$
    DECLARE v_no bigint := fact.bls_find(p_series_id);
    BEGIN
      IF v_no IS NULL THEN RETURN; END IF;
      RETURN QUERY EXECUTE format(
        'SELECT v.year, v.period::text, c.title, v.value, v.notes FROM fact.bls_value v LEFT JOIN fact.bls_code c ON c.survey = %L AND c.name = ''period'' AND c.code = v.period
         WHERE v.series_no = %s ORDER BY v.year, v.period', lower(left(p_series_id, 2)), v_no);
    END $$
    """,
    """COMMENT ON FUNCTION fact.bls_history(text) IS 'All values of one BLS series, for example fact.bls_history(''CUSR0000SA0'').'""",
    """
    CREATE OR REPLACE FUNCTION fact.bls_match(p_survey text, VARIADIC p_codes text[]) RETURNS SETOF fact.bls_series LANGUAGE plpgsql STABLE AS $$
    DECLARE v_first bigint; v_part text; v_position smallint; v_where text := '';
    BEGIN
      SELECT survey_no * 1000000000::bigint INTO v_first FROM fact.bls_survey WHERE survey = p_survey;
      IF v_first IS NULL THEN RAISE EXCEPTION 'BLS survey % is not loaded', p_survey USING HINT = 'SELECT survey, title FROM fact.bls_survey'; END IF;
      FOREACH v_part IN ARRAY p_codes LOOP
        SELECT position INTO v_position FROM fact.bls_code_column WHERE survey = p_survey AND name = split_part(v_part, '=', 1);
        IF v_position IS NULL THEN RAISE EXCEPTION 'BLS survey % has no code named %', p_survey, split_part(v_part, '=', 1) USING HINT = 'The names are in fact.bls_code_column'; END IF;
        v_where := v_where || format(' AND codes[%s] = %L', v_position, substr(v_part, strpos(v_part, '=') + 1));
      END LOOP;
      RETURN QUERY EXECUTE format('SELECT * FROM fact.bls_series WHERE series_no >= %s AND series_no < %s', v_first, v_first + 1000000000) || v_where;
    END $$
    """,
    """COMMENT ON FUNCTION fact.bls_match(text, text[]) IS 'The series of a survey that have the given codes, for example fact.bls_match(''cu'', ''area=0000'', ''item=SA0'').'""",
)


def upgrade() -> None:
    """Create the tables and the three functions that find a series."""
    connection = op.get_bind().connection.cursor()  # as written: a colon or a percent sign starts no parameter
    for statement in STATEMENTS + FUNCTIONS:
        connection.execute(statement)


def downgrade() -> None:
    """Remove them; the kept files stay."""
    for function in ("bls_match(text, text[])", "bls_history(text)", "bls_find(text)"):
        op.execute(f"DROP FUNCTION IF EXISTS fact.{function}")
    for table in ("bls_aspect", "bls_value", "bls_series", "bls_code", "bls_code_column", "bls_file", "bls_survey"):
        op.execute(f"DROP TABLE IF EXISTS fact.{table}")
