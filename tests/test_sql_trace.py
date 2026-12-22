"""SQL-batch spans: operation/table parsing and traced bulk writes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from db_cluster import cloned_database
from psycopg import errors
from sqlalchemy import text

from opendiscourse_research import db, spans, sql_trace


def test_parse_sql_operation_and_table() -> None:
    assert sql_trace.parse_sql("INSERT INTO fact.x (a) VALUES (%s)") == ("INSERT", "fact.x")
    assert sql_trace.parse_sql('COPY "core"."document_chunk" (a) FROM STDIN') == (
        "COPY",
        "core.document_chunk",
    )
    assert sql_trace.parse_sql("UPDATE stage.y SET a = 1") == ("UPDATE", "stage.y")
    assert sql_trace.parse_sql("DELETE FROM fact.z WHERE a = 1") == ("DELETE", "fact.z")
    assert sql_trace.parse_sql("-- note\nINSERT INTO t VALUES (1)") == ("INSERT", "t")
    assert sql_trace.parse_sql("SELECT 1") == ("SELECT", "")
    assert sql_trace.parse_sql("COPY (SELECT 1) TO STDOUT") == ("COPY", "")
    assert sql_trace.parse_sql(b"INSERT INTO fact.b VALUES (1)") == ("INSERT", "fact.b")


@pytest.mark.db
class TestSqlSpans:
    @staticmethod
    @pytest.fixture(scope="class")
    def database():
        with cloned_database():
            yield

    def test_bulk_writes_become_nested_sql_spans(self, database, monkeypatch) -> None:
        monkeypatch.setattr(sql_trace, "MIN_EXECUTE_ROWS", 2)
        with db.connect() as conn:
            conn.execute("CREATE TEMP TABLE od_sql_trace_test (id int PRIMARY KEY, note text)")
            conn.commit()
            spans.reset()
            with spans.span("run", "outer"):
                with conn.cursor() as cur:
                    cur.executemany(
                        "INSERT INTO od_sql_trace_test (id, note) VALUES (%s, %s)",
                        [(1, "a"), (2, "b"), (3, "c")],
                    )
                    with cur.copy("COPY od_sql_trace_test (id, note) FROM STDIN") as copy:
                        copy.write_row((4, "d"))
                        copy.write_row((5, "e"))
                    cur.execute(
                        "INSERT INTO od_sql_trace_test (id, note) VALUES (%s, %s)", (6, "f")
                    )
                conn.execute(
                    "INSERT INTO od_sql_trace_test (id, note) VALUES (7, 'g'), (8, 'h')"
                )
            conn.commit()
        outer = spans.collected()[0]
        assert outer.kind == "run" and outer.name == "outer"
        sql = [item for item in spans.collected() if item.kind == "sql"]
        assert [item.name for item in sql] == [
            "INSERT od_sql_trace_test",
            "COPY od_sql_trace_test",
            "INSERT od_sql_trace_test",
        ]
        assert all(item.parent_seq == outer.seq and item.status == "ok" for item in sql)
        assert sql[0].fields["batch"] == "executemany"
        assert sql[0].fields["rows"] == 3 and sql[0].fields["rowcount"] == 3
        assert sql[1].fields["batch"] == "copy"
        assert sql[1].fields["rows"] == 2 and sql[1].fields["rowcount"] == 2
        assert sql[2].fields["batch"] == "execute" and sql[2].fields["rowcount"] == 2
        assert "rows" not in sql[2].fields

    def test_failed_executemany_records_error_span(self, database) -> None:
        with db.connect() as conn:
            conn.execute("CREATE TEMP TABLE od_sql_trace_err (id int PRIMARY KEY)")
            conn.commit()
            spans.reset()
            with conn.cursor() as cur, pytest.raises(errors.UniqueViolation):
                cur.executemany("INSERT INTO od_sql_trace_err (id) VALUES (%s)", [(1,), (1,)])
            conn.rollback()
        sql = [item for item in spans.collected() if item.kind == "sql"]
        assert len(sql) == 1 and sql[0].status == "error"
        assert sql[0].fields["batch"] == "executemany" and sql[0].fields["rows"] == 2

    def test_sqlalchemy_session_executemany_is_traced(self, database) -> None:
        spans.reset()
        with db.session() as active:
            active.execute(text("CREATE TEMP TABLE od_sql_trace_sa (id int, note text)"))
            active.execute(
                text("INSERT INTO od_sql_trace_sa (id, note) VALUES (:id, :note)"),
                [{"id": 1, "note": "a"}, {"id": 2, "note": "b"}],
            )
        sql = [item for item in spans.collected() if item.kind == "sql"]
        assert len(sql) == 1
        assert sql[0].name == "INSERT od_sql_trace_sa"
        assert sql[0].fields["batch"] == "executemany" and sql[0].fields["rows"] == 2

    def test_flush_does_not_trace_its_own_writes(self, database) -> None:
        command_id = uuid.uuid4().hex[:12]
        now = datetime.now(UTC)
        command = {
            "command_id": command_id,
            "command": "t",
            "argv": ["t"],
            "started_at": now,
            "finished_at": now,
            "seconds": 0.1,
            "exit_code": 0,
            "error": None,
            "os": "x",
            "python": "3",
        }
        spans.reset()
        spans.record("http", "GET host", 0.1)
        assert spans.flush(command)
        assert len(spans.collected()) == 1
        with db.connect() as conn:
            conn.execute("DELETE FROM ingest.command_run WHERE command_id = %s", (command_id,))
            conn.commit()


@pytest.mark.db
def test_copy_waits_for_the_server_instead_of_queueing_everything() -> None:
    from db_cluster import cloned_database

    from opendiscourse_research.db import connect

    row = b"x" * 1000 + b"\n"
    with cloned_database(), connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE paced (body text) ON COMMIT DROP")
        with cur.copy("COPY paced FROM STDIN") as copy:
            for _ in range(20):
                copy.write(row * 1000)
                assert conn.pgconn.flush() == 0
        assert cur.execute("SELECT count(*) AS n FROM paced").fetchone()["n"] == 20_000
