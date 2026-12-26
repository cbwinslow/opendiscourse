"""Find BLS series by words: ``fact.bls_search`` reads titles, or the meaning of the codes where a survey prints no title.

Revision ID: d5b9e7c1a264
Revises: c2f8a6d4b139
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op

revision = "d5b9e7c1a264"
down_revision = "c2f8a6d4b139"
branch_labels = None
depends_on = None

SEARCH = """
CREATE OR REPLACE FUNCTION fact.bls_search(p_words text[], p_limit integer DEFAULT 100, p_survey text DEFAULT NULL, p_largest integer DEFAULT 70000)
RETURNS TABLE (series_id text, title text, survey text, begin_year smallint, begin_period text, end_year smallint, end_period text) LANGUAGE plpgsql STABLE ROWS 100 SET jit = off AS $$
DECLARE v record; v_first bigint; v_titled boolean; v_like text[]; v_range text;
BEGIN
  SELECT array_agg('%' || replace(replace(replace(w, '\\', '\\\\'), '%', '\\%'), '_', '\\_') || '%') INTO v_like FROM unnest(p_words) w;
  IF v_like IS NULL THEN RETURN; END IF;
  -- jit off and the ROWS settings: compiling the many small queries took longer than running them.
  -- COLLATE "C" folds A to Z only and takes a third of the time.
  -- One survey after the other with its numbers written out: only then PostgreSQL opens that survey's part of the table alone.
  FOR v IN SELECT b.survey, b.survey_no, b.series_count FROM fact.bls_survey b WHERE CASE WHEN p_survey IS NULL THEN b.series_count <= p_largest ELSE b.survey = p_survey END ORDER BY b.survey LOOP
    v_first := v.survey_no * 1000000000::bigint;
    v_range := format('s.series_no >= %s AND s.series_no < %s', v_first, v_first + 1000000000);
    EXECUTE format('SELECT EXISTS (SELECT 1 FROM (SELECT s.title FROM fact.bls_series s WHERE %s AND s.codes IS NOT NULL LIMIT 1) one WHERE one.title IS NOT NULL)', v_range) INTO v_titled;
    IF v_titled THEN
      RETURN QUERY EXECUTE format('SELECT s.series_id::text, s.title, %L::text, s.begin_year, s.begin_period, s.end_year, s.end_period FROM fact.bls_series s WHERE %s AND s.title COLLATE "C" ILIKE ALL ($1)
        ORDER BY length(s.title), s.series_id LIMIT $2', v.survey, v_range) USING v_like, p_limit;
    ELSE
      RETURN QUERY EXECUTE format('SELECT d.series_id, d.words, %1$L::text, d.begin_year, d.begin_period, d.end_year, d.end_period FROM (
          SELECT s.series_id::text AS series_id, string_agg(coalesce(c.title, k.code), '', '' ORDER BY k.position) AS words, s.begin_year, s.begin_period, s.end_year, s.end_period
          FROM fact.bls_series s CROSS JOIN LATERAL unnest(s.codes) WITH ORDINALITY k(code, position) JOIN fact.bls_code_column n ON n.survey = %1$L AND n.position = k.position
          LEFT JOIN fact.bls_code c ON c.survey = %1$L AND c.name = n.name AND c.code = k.code WHERE %2$s AND k.code IS NOT NULL
          GROUP BY s.series_id, s.begin_year, s.begin_period, s.end_year, s.end_period) d WHERE d.words COLLATE "C" ILIKE ALL ($1) ORDER BY length(d.words), d.series_id LIMIT $2', v.survey, v_range) USING v_like, p_limit;
    END IF;
  END LOOP;
END $$
"""

DESCRIBE = """
CREATE OR REPLACE FUNCTION fact.bls_describe(p_series_id text)
RETURNS TABLE (series_id text, title text, survey text, begin_year smallint, begin_period text, end_year smallint, end_period text) LANGUAGE plpgsql STABLE ROWS 1 AS $$
DECLARE v_no bigint := fact.bls_find(p_series_id); v_survey text := lower(left(p_series_id, 2));
BEGIN
  IF v_no IS NULL THEN RETURN; END IF;
  RETURN QUERY EXECUTE format('SELECT s.series_id::text, coalesce(s.title, (
      SELECT string_agg(coalesce(c.title, k.code), '', '' ORDER BY k.position) FROM unnest(s.codes) WITH ORDINALITY k(code, position) JOIN fact.bls_code_column n ON n.survey = %1$L AND n.position = k.position
      LEFT JOIN fact.bls_code c ON c.survey = %1$L AND c.name = n.name AND c.code = k.code WHERE k.code IS NOT NULL), s.series_id::text), %1$L::text, s.begin_year, s.begin_period, s.end_year, s.end_period
    FROM fact.bls_series s WHERE s.series_no = %2$s', v_survey, v_no);
END $$
"""


def upgrade() -> None:
    """Create the two functions."""
    connection = op.get_bind().connection.cursor()  # as written: a colon or a percent sign starts no parameter
    for statement in (
        SEARCH,
        ("COMMENT ON FUNCTION fact.bls_search(text[], integer, text, integer) IS 'BLS series whose title has all the words, at most p_limit per survey: fact.bls_search(ARRAY[''gasoline'', ''average'']). "
         "Surveys with more than p_largest series are searched only when named with p_survey.'"),
        DESCRIBE,
        "COMMENT ON FUNCTION fact.bls_describe(text) IS 'Title and dates of one BLS series; where BLS prints no title, the meaning of its codes.'",
    ):
        connection.execute(statement)


def downgrade() -> None:
    """Remove them."""
    op.execute("DROP FUNCTION IF EXISTS fact.bls_describe(text)")
    op.execute("DROP FUNCTION IF EXISTS fact.bls_search(text[], integer, text, integer)")
