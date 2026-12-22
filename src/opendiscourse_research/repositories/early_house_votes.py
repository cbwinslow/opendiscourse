"""SQL for House member votes that only Voteview identifies (1990-2002)."""

from __future__ import annotations

from typing import Any

import psycopg

SOURCE_MARK = "Voteview: "


def save(conn: psycopg.Connection, congress: int, rows: list[tuple[int, str, str, str]], artifact_id: str) -> dict[str, Any]:
    """Replace this Congress's Voteview votes in the caller's transaction and compare every roll call with the Clerk's totals.

    ``rows`` hold roll number, ICPSR, position and position in words. Only roll calls and members Voteview already
    links to ours by number are used; rows from the Clerk are never touched. The file also lists the president's
    stated positions, which are not votes. A member who changed party has a second ICPSR, so BioGuide decides there.
    """
    with conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE early_vote (rollnumber int, icpsr text, position text, raw text) ON COMMIT DROP")
        with cur.copy("COPY early_vote FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute("ANALYZE early_vote")
        cur.execute(
            """
            CREATE TEMP TABLE early_linked ON COMMIT DROP AS
            SELECT r.roll_call_id, coalesce(m.person_id, i.person_id) AS person_id, v.position, v.raw, m.bioname, m.state_abbrev, m.party_code
            FROM early_vote v
            JOIN core.voteview_roll_call vr ON vr.congress = %(c)s AND lower(vr.chamber) = 'house' AND vr.rollnumber = v.rollnumber
            JOIN core.roll_call r ON r.roll_call_id = vr.roll_call_id AND r.roll_year < 2003
            LEFT JOIN core.voteview_member m ON m.congress = %(c)s AND lower(m.chamber) = 'house' AND m.icpsr = v.icpsr
            LEFT JOIN core.person_identifier i ON i.namespace = 'bioguide' AND i.external_id = m.bioguide
            WHERE NOT EXISTS (
                SELECT 1 FROM core.voteview_member p
                WHERE p.congress = %(c)s AND lower(p.chamber) = 'president' AND p.icpsr = v.icpsr)
            """,
            {"c": congress},
        )
        cur.execute(
            "DELETE FROM fact.member_vote d USING (SELECT DISTINCT roll_call_id FROM early_linked) r "
            "WHERE d.roll_call_id = r.roll_call_id AND d.position_raw LIKE %s",
            (SOURCE_MARK + "%",),
        )
        cur.execute(
            """
            INSERT INTO fact.member_vote (roll_call_id, person_id, position, position_raw, source_artifact_id, party_at_vote, state_at_vote, name_at_vote)
            SELECT roll_call_id, person_id, position, %s || raw, %s,
                   CASE party_code WHEN 100 THEN 'D' WHEN 200 THEN 'R' WHEN 328 THEN 'I' END, state_abbrev, bioname
            FROM early_linked WHERE person_id IS NOT NULL
            ON CONFLICT (roll_call_id, person_id) DO NOTHING
            """,
            (SOURCE_MARK, artifact_id),
        )
        saved = cur.rowcount
        report = cur.execute(
            """
            WITH counted AS (
                SELECT roll_call_id, count(*) FILTER (WHERE position = 'yes') AS yes, count(*) FILTER (WHERE position = 'no') AS no
                FROM early_linked GROUP BY 1
            )
            SELECT count(*) AS roll_calls,
                   count(*) FILTER (WHERE r.yea_total IS NOT NULL AND (c.yes, c.no) IS DISTINCT FROM (r.yea_total, r.nay_total)) AS different_totals,
                   count(*) FILTER (WHERE c.yes <= r.yea_total AND c.no <= r.nay_total
                                      AND r.yea_total + r.nay_total - c.yes - c.no = 1) AS one_vote_short,
                   coalesce(max(abs(c.yes - r.yea_total) + abs(c.no - r.nay_total)), 0) AS largest_difference,
                   (SELECT count(*) FROM early_linked WHERE person_id IS NULL) AS votes_without_a_known_member
            FROM counted c JOIN core.roll_call r USING (roll_call_id)
            """
        ).fetchone()
    assert report is not None
    return {"member_votes": saved, **report}
