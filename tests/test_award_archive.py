"""Yearly federal award files: summing, codes, recipient links and safe reloads."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from db_cluster import cloned_database

pytest.importorskip("duckdb", reason="needs the ingest extra")

from opendiscourse_research.catalog import sync_inventory
from opendiscourse_research.db import connect
from opendiscourse_research.ingestion import award_archive as aa
from opendiscourse_research.ingestion import award_fields as fields
from opendiscourse_research.ingestion.connector import run_connector
from opendiscourse_research.providers import (
    usaspending_archive as provider,
)


def _header(family: str) -> list[str]:
    officers = [f"highly_compensated_officer_{n}_{part}" for n in range(1, 6) for part in ("name", "amount")]
    recipient = [c for c in fields.RECIPIENT if c != "recipient_zip" and (family == "contracts" or c not in ("cage_code", "organizational_type"))]
    flags = sorted(fields.FLAGS) if family == "contracts" else []
    return list(dict.fromkeys(
        [*aa.COLUMNS[family].values(), *fields.EXTRA[family], *fields.LABELS[family].values(), *recipient, *flags, *officers, *fields.SKIPPED]))


def _zip(path: Path, family: str, parts: list[list[dict[str, str]]], header: list[str] | None = None) -> Path:
    names = aa.COLUMNS[family]
    with zipfile.ZipFile(path, "w") as out:
        for number, rows in enumerate(parts, start=1):
            text = io.StringIO()
            writer = csv.DictWriter(text, fieldnames=header or _header(family))
            writer.writeheader()
            for row in rows:
                writer.writerow({names.get(k, k): v for k, v in row.items()})
            out.writestr(f"part_{number}.csv", text.getvalue())
    return path


def _contract(txn: str, award: str, amount: str, day: str, **more: str) -> dict[str, str]:
    return {
        "txn": txn, "award_key": award, "amount": amount, "action_date": day, "type_code": "B", "recipient_uei": "AAAABBBBCCC1",
        "recipient_name": "ACME", "agency_code": "075", "sub_agency_code": "7523", "agency_name": "HHS", "sub_agency_name": "CDC",
        "place_state": "08", "place_county": "08069", "place_cd": "CO-02", **more,
    }


PARTS = [
    [_contract("t1", "CONT_AWD_1", "100.50", "2011-11-14", description='two\nlines, "quoted"'), _contract("t2", "CONT_AWD_2", "7", "2012-01-01")],
    [_contract("t3", "CONT_AWD_1", "-0.50", "2012-02-01", recipient_name="ACME INC", place_cd="CO-90"),
     _contract("t4", "CONT_IDV_3", "", "2012-02-01", type_code="", idv_code="B", recipient_uei="")],
]


def _read(work: Path) -> dict[str, list[str]]:
    with (work / "awards.csv").open(newline="") as source:
        return {row[0]: row for row in csv.reader(source)}


def test_transactions_sum_across_parts_and_the_latest_describes_the_award(tmp_path: Path) -> None:
    summary = aa.summarise(_zip(tmp_path / "a.zip", "contracts", PARTS), "contracts", tmp_path)
    assert (summary["transactions"], summary["awards"], summary["obligated"]) == (4, 3, Decimal("107.00"))
    rows = _read(tmp_path)
    first = rows["CONT_AWD_1"]
    assert (first[1], first[6], first[10], first[11], first[19], first[21]) == ("contracts", "ACME INC", "08069", "", "100.00", "2")
    assert (rows["CONT_AWD_2"][11], rows["CONT_IDV_3"][1]) == ("0802", "contract_vehicles")


def test_a_large_year_summed_in_batches_gives_the_same_awards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    whole, split = tmp_path / "whole", tmp_path / "split"
    whole.mkdir()
    split.mkdir()
    archive = _zip(tmp_path / "a.zip", "contracts", PARTS)
    expected = aa.summarise(archive, "contracts", whole)
    monkeypatch.setattr(aa, "LINES_PER_BATCH", 1)
    assert aa.summarise(archive, "contracts", split) == expected
    assert _read(split) == _read(whole)


def test_every_published_column_is_placed_and_changes_are_noticed(tmp_path: Path) -> None:
    for family in ("contracts", "assistance"):
        assert fields.classify(_header(family), family, set(aa.COLUMNS[family].values())) == {"new": [], "gone": []}
    with_new = _zip(tmp_path / "new.zip", "contracts", PARTS, [*_header("contracts"), "tariff_code"])
    assert aa.summarise(with_new, "contracts", tmp_path)["new_columns"] == ["tariff_code"]
    (tmp_path / "awards.duckdb").unlink()
    short = [c for c in _header("contracts") if c != "number_of_offers_received"]
    with pytest.raises(ValueError, match="no longer provides number_of_offers_received"):
        aa.summarise(_zip(tmp_path / "gone.zip", "contracts", PARTS, short), "contracts", tmp_path)


def test_unpadded_county_codes_and_loans(tmp_path: Path) -> None:
    row = {"txn": "t", "award_key": "ASST_1", "amount": "0", "loan": "900", "action_date": "2008-09-30", "type_code": "07",
           "recipient_state": "22", "recipient_county": "2273.0", "recipient_cd": "LA-05"}
    untyped = {**row, "txn": "u", "award_key": "ASST_2", "type_code": "-1"}
    aa.summarise(_zip(tmp_path / "a.zip", "assistance", [[row, untyped]]), "assistance", tmp_path)
    saved = _read(tmp_path)["ASST_1"]
    assert _read(tmp_path)["ASST_2"][1] == "unspecified"
    assert (saved[1], saved[7], saved[8], saved[20]) == ("loans", "22073", "2205", "900.00")


def test_repeated_transactions_are_refused(tmp_path: Path) -> None:
    same = _contract("t1", "CONT_AWD_1", "1", "2012-01-01")
    with pytest.raises(ValueError, match="1 distinct transactions"):
        aa.summarise(_zip(tmp_path / "a.zip", "contracts", [[same, same]]), "contracts", tmp_path)


def test_a_short_download_is_tried_again_then_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(provider.time, "sleep", lambda seconds: None)
    bodies = iter([b"PK", b"PKfull"])
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=next(bodies))))
    file = provider.ArchiveFile("f.zip", "https://example.gov/f.zip", "2026-12-16", 6)
    assert provider.download(file, tmp_path / "f", http=http) and (tmp_path / "f").read_bytes() == b"PKfull"
    short = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"PK")))
    with pytest.raises(RuntimeError, match="2 of 6 bytes"):
        provider.download(file, tmp_path / "g", http=short)


@pytest.fixture(scope="module")
def database() -> Iterator[None]:
    with cloned_database():
        sync_inventory()
        yield


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_reload_is_skipped_and_a_newer_file_replaces_the_year(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def load(name: str, parts: list[list[dict[str, str]]]) -> dict[str, object]:
        source = _zip(tmp_path / f"src-{name}", "contracts", parts)
        file = provider.ArchiveFile(name, f"https://example.gov/{name}", "2026-12-16", source.stat().st_size)
        monkeypatch.setattr(provider, "find", lambda year, family: file)

        def fetch(found: provider.ArchiveFile, dest: Path) -> str:
            import hashlib
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(source.read_bytes())
            return hashlib.sha256(source.read_bytes()).hexdigest()

        monkeypatch.setattr(provider, "download", fetch)
        connector = aa.AwardArchiveConnector(fiscal_year=2012, family="contracts", retain_dir=tmp_path / "kept")
        run_connector(connector)
        return connector.result

    detail = {
        "number_of_offers_received": "1", "potential_total_value_of_award": "900.5", "type_of_set_aside_code": "SBA",
        "type_of_set_aside": "SMALL BUSINESS SET ASIDE", "period_of_performance_potential_end_date": "2013-01-31 00:00:00",
        "current_total_value_of_award": "not a number", "woman_owned_business": "t", "foreign_owned": "f", "recipient_zip_4_code": "802020001",
        "highly_compensated_officer_1_name": "PAT DOE", "highly_compensated_officer_1_amount": "5",
        "prime_award_transaction_place_of_performance_cd_original": "CO-07", "prime_award_base_transaction_description": "first text",
    }
    rich = [[*PARTS[0]], [{**PARTS[1][0], **detail}, PARTS[1][1]]]
    first = load("one.zip", rich)
    assert first["unreadable_values"] == {"current_total_value_of_award": 1}
    with connect() as conn:
        award = conn.execute("SELECT * FROM fact.federal_award_year WHERE award_key = 'CONT_AWD_1'").fetchone()
        company = conn.execute("SELECT * FROM fact.federal_award_recipient_year").fetchall()
        code = conn.execute("SELECT label FROM fact.federal_award_code WHERE field = 'type_of_set_aside_code' AND code = 'SBA'").fetchone()
    assert (award["number_of_offers_received"], award["potential_total_value_of_award"]) == (1, Decimal("900.50"))
    assert (str(award["period_of_performance_potential_end_date"]), award["current_total_value_of_award"]) == ("2013-01-31", None)
    assert award["prime_award_transaction_place_of_performance_cd_original"] == "CO-07"
    assert len(company) == 1 and company[0]["business_kinds"] == ["woman_owned_business"] and company[0]["recipient_zip"] == "802020001"
    assert company[0]["officers"] == [{"name": "PAT DOE", "amount": "5"}] and company[0]["recipient_organization_id"]
    assert code["label"] == "SMALL BUSINESS SET ASIDE"
    assert (first["awards"], first["new_recipients"], first["linked_to_a_recipient"]) == (3, 1, 2)
    assert load("one.zip", rich)["already_loaded"] is True
    second = load("two.zip", [PARTS[0]])
    assert (second["awards"], second["new_recipients"]) == (2, 0)
    with connect() as conn:
        rows = conn.execute(
            "SELECT o.name, sum(a.obligated_amount) AS total FROM fact.federal_award_year a "
            "JOIN core.organization o ON o.organization_id = a.recipient_organization_id GROUP BY 1").fetchall()
    assert [(r["name"], r["total"]) for r in rows] == [("ACME INC", Decimal("107.50"))]
    assert not list((tmp_path / "kept").glob(".work*"))


def _mart(name: str) -> str:
    """A mart's SELECT without dbt; ref() becomes a stand-in table of the same name."""
    sql = (Path(__file__).parents[1] / f"dbt/models/marts/{name}.sql").read_text()
    sql = re.sub(r"\{\{\s*config\(.*?\)\s*\}\}", "", sql)
    sql = re.sub(r"\{\{\s*source\('(\w+)',\s*'(\w+)'\)\s*\}\}", r"\1.\2", sql)
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    assert "{{" not in sql
    return sql


@pytest.mark.db
@pytest.mark.usefixtures("database")
def test_summaries_count_a_loan_by_its_cost_and_keep_the_sum_lent_apart() -> None:
    with connect() as conn:
        source = conn.execute(
            "INSERT INTO ingest.artifact (dataset_id, artifact_key, remote_url, local_path, status) "
            "VALUES ('usaspending.awards', 'loan-test', 'https://example.gov/l', '/tmp/l', 'loaded') RETURNING artifact_id").fetchone()["artifact_id"]
        company = conn.execute(
            "INSERT INTO core.organization (name, organization_type) VALUES ('BORROWER LLC', 'company') RETURNING organization_id").fetchone()["organization_id"]
        for key, group, code, obligated, cost, lent in (
            ("CONT_AWD_L", "contracts", "B", 100, None, None), ("ASST_NON_G", "grants", "04", 40, 40, None), ("ASST_NON_L", "loans", "08", 0, 7, 5000)):
            conn.execute(
                "INSERT INTO fact.federal_award_year (fiscal_year, award_key, award_group, award_type_code, agency_code, sub_agency_code, obligated_amount, "
                "generated_pragmatic_obligations, loan_face_value, transaction_count, recipient_organization_id, source_artifact_id) "
                "VALUES (2020, %s, %s, %s, '073', '7300', %s, %s, %s, 1, %s, %s)", (key, group, code, obligated, cost, lent, company, source))
        awards = conn.execute(f"SELECT * FROM ({_mart('mart_federal_awards_by_district')}) m WHERE recipient_organization_id = %s", (company,)).fetchall()
        conn.execute("CREATE TEMP TABLE mart_nonprofit_organizations (organization_id uuid, filing_count int, return_types text[], earliest_tax_period text, latest_tax_period text)")
        conn.execute("CREATE TEMP TABLE mart_lobbying_filings (registrant_organization_id uuid, client_organization_id uuid, lobbying_income numeric, lobbying_expenses numeric, filing_year int)")
        total = conn.execute(f"SELECT * FROM ({_mart('mart_organization_overview')}) m WHERE organization_id = %s", (company,)).fetchone()
        conn.rollback()
    assert {a["award_group"]: (a["award_amount"], a["obligated_amount"], a["loan_face_value"]) for a in awards} == {
        "contracts": (100, 100, None), "grants": (40, 40, None), "loans": (7, 0, 5000)}
    assert (total["federal_award_count"], total["federal_award_total_amount"], total["federal_loan_face_value"]) == (3, 147, 5000)
