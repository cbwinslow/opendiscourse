"""Unit, FastAPI TestClient, and MCP stdio tests for the Investigative Explorer."""

from __future__ import annotations

import io
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from opendiscourse_research.web import api, brief, mcp_server, queries


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[dict[str, Any]]:
        return list(self._rows)


class _FakeConn:
    """In-memory stub implementing ``execute(sql, params)`` for deterministic tests."""

    def __init__(self, responses: list[list[dict[str, Any]]]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _FakeResult:
        self.calls.append((sql, params))
        if not self._responses:
            return _FakeResult([])
        return _FakeResult(self._responses.pop(0))


def _factory(responses: list[list[dict[str, Any]]]):
    conn = _FakeConn(responses)

    @contextmanager
    def _open():
        yield conn

    return _open, conn


@pytest.mark.unit
def test_parse_bill_query_and_congress_url() -> None:
    assert queries.parse_bill_query("H.R. 1") == (None, "hr", "1")
    assert queries.parse_bill_query("119 S. 25") == (119, "s", "25")
    assert queries.parse_bill_query("hjres 12") == (None, "hjres", "12")
    assert queries.parse_bill_query("medicare spending") is None
    assert (
        queries.congress_gov_bill_url(119, "hr", "1")
        == "https://www.congress.gov/bill/119th-congress/house-bill/1"
    )
    assert queries.congress_gov_bill_url("119", "unknown", "1") is None


@pytest.mark.unit
def test_api_health_and_stats() -> None:
    open_conn, _ = _factory(
        [
            [
                {
                    "people_count": 26569,
                    "federal_members_count": 1533,
                    "organizations_count": 922723,
                    "bills_count": 160000,
                    "member_votes_estimate": 31000000,
                    "campaign_finance_rows": 10455,
                    "campaign_finance_total_receipts": 25360000000.0,
                    "pac_transfer_rows": 1760700,
                    "nonprofit_organizations_count": 916393,
                    "nonprofit_filings_count": 5864872,
                    "lobbying_filings_count": 2000,
                    "federal_awards_count": 1437,
                    "bill_clauses_estimate": 943322,
                }
            ]
        ]
    )
    client = TestClient(api.create_app(conn_factory=open_conn))

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "read_only": True}

    stats = client.get("/api/stats")
    assert stats.status_code == 200
    body = stats.json()
    assert body["counts"]["organizations_count"] == 922723
    assert body["coverage_notes"]


@pytest.mark.unit
def test_api_search_rejects_invalid_type_and_returns_canonical_ids() -> None:
    open_conn, _ = _factory(
        [
            [
                {
                    "person_id": "11111111-1111-1111-1111-111111111111",
                    "full_name": "Nancy Pelosi",
                    "primary_namespace": "bioguide",
                    "primary_external_id": "P000197",
                    "career_recorded_votes": 18000,
                    "career_bills_sponsored": 120,
                    "fec_total_receipts": 50000000.0,
                    "fec_cycles_reported": 19,
                    "reliability_tier": "established",
                }
            ]
        ]
    )
    client = TestClient(api.create_app(conn_factory=open_conn))

    bad = client.get("/api/search", params={"q": "pelosi", "type": "invalid"})
    assert bad.status_code == 400

    ok = client.get("/api/search", params={"q": "pelosi", "type": "person"})
    assert ok.status_code == 200
    data = ok.json()
    assert data["total_results"] == 1
    assert data["people"][0]["primary_namespace"] == "bioguide"
    assert data["people"][0]["primary_external_id"] == "P000197"


@pytest.mark.unit
def test_known_gaps_come_from_the_newest_failed_checks() -> None:
    def rows(status: str, problems: list[str], count: int) -> list[list[dict[str, Any]]]:
        return [[{"check_id": "bills-numbered-without-gap", "status": status, "problem_count": count, "problems": problems, "checked_on": "2026-12-31"}]]

    found = ["94 s: 64 numbers missing, the first 284 (run `x`)"]
    said = queries.get_known_gaps(_FakeConn(rows("fail", found, 1)))
    assert said == ["64 federal bills are known to be missing, by Congress and kind: 94 S (64). Checked 2026-12-31."]
    assert queries.get_known_gaps(_FakeConn(rows("fail", found, 25)))[0].startswith("At least 64 federal bills")
    assert queries.get_known_gaps(_FakeConn(rows("pass", [], 0))) == []  # loaded since
    amendments = [[{"check_id": "amendments-listed-are-held", "status": "fail", "problem_count": 1, "problems": ["111 samdt: 69 amendments missing, the first 4683 (CLO-331: nothing loads them yet)"], "checked_on": "2026-12-31"}]]
    assert queries.get_known_gaps(_FakeConn(amendments)) == ["69 amendments are known to be missing, by Congress and kind: 111 SAMDT (69). Checked 2026-12-31."]
    assert queries.get_known_gaps(_FakeConn(rows("fail", ["the check could not run"], 1))) == []


@pytest.mark.unit
def test_a_missing_bill_says_why_only_when_its_kind_is_known_to_be_incomplete() -> None:
    check = [{"status": "fail", "problem_count": 1, "problems": ["93 hr: 33 numbers missing, the first 79 (run `x`)"], "checked_on": "2026-12-31"}]

    def answer(url: str, found: list[dict[str, Any]]) -> str:
        @contextmanager
        def open_conn():
            yield _FakeConn([[], found])

        response = TestClient(api.create_app(conn_factory=open_conn)).get(url)
        assert response.status_code == 404
        return str(response.json()["detail"])

    assert "33 are known to be missing here (checked 2026-12-31)" in answer("/api/bills/93/hr/79", check)
    assert "the stored list is cut short" in answer("/api/bills/119/hr/79", [{**check[0], "problem_count": 21}])
    for url, found in (("/api/bills/93/s/79", check), ("/api/bills/94/hr/79", check), ("/api/bills/93/hr/79", [{**check[0], "status": "pass"}]), ("/api/bills/93/hr/79", [])):
        assert answer(url, found).endswith("79.")


@pytest.mark.unit
def test_a_bill_page_opens_when_the_lobbying_table_is_older_than_the_code() -> None:
    class _OldTable(_FakeConn):
        def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _FakeResult:
            if "mart_lobbying_bill_links" in sql:
                raise psycopg.errors.UndefinedColumn('column "posted_on" does not exist')
            return super().execute(sql, params)

    page = queries.get_bill_dossier(_OldTable([[{"bill_id": "b", "title": "A bill"}]]), 118, "hr", "1")
    assert (page["status"], page["bill"]["title"], page["lobbying"], page["lobbying_links"]) == ("resolved", "A bill", None, [])
    assert "Run `research-db build-marts`" in page["lobbying_problem"]


@pytest.mark.unit
def test_api_person_dossier_and_csv_export() -> None:
    responses = [
        [{"person_id": "11111111-1111-1111-1111-111111111111"}],  # resolve
        [{"person_id": "11111111-1111-1111-1111-111111111111", "full_name": "Nancy Pelosi"}],  # person
        [{"namespace": "bioguide", "external_id": "P000197"}],  # identifiers
        [{"bioguide_id": "P000197", "full_name": "Nancy Pelosi", "fec_total_receipts": 50000000}],  # overview
        [],  # voting_profiles
        [],  # state_voting_profiles
        [],  # executive_terms
        [],  # legislative_profiles
        [{"cycle": 2024, "fec_candidate_id": "H8CA05035", "total_receipts": 1000000, "reliability_tier": "established"}],  # cf
        [
            {
                "distinct_pacs": 50,
                "direct_contributions": 200000,
                "outside_spending_support": 50000,
                "outside_spending_oppose": 120000,
                "reliability_tier": "established",
            }
        ],  # pac_summary
        [],  # pac_transfers
        [],  # committees
        [
            {
                "bill_id": "22222222-2222-2222-2222-222222222222",
                "jurisdiction": "us",
                "legislative_session": "119",
                "bill_type": "hr",
                "bill_number": "1",
                "title": "Sample Act",
                "introduced_date": "2025-01-10",
                "role": "sponsor",
            }
        ],  # sponsored_bills
        [],  # recent_votes
    ]
    open_conn, _ = _factory(responses)
    client = TestClient(api.create_app(conn_factory=open_conn))

    resp = client.get("/api/person/bioguide/P000197")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "resolved"
    assert body["pac_summary"]["direct_contributions"] == 200000
    assert body["pac_summary"]["outside_spending_support"] == 50000
    assert body["pac_summary"]["outside_spending_oppose"] == 120000
    assert body["sponsored_bills"][0]["canonical_url"] == "https://www.congress.gov/bill/119th-congress/house-bill/1"

    open_conn_csv, _ = _factory(responses)
    client_csv = TestClient(api.create_app(conn_factory=open_conn_csv))
    csv_resp = client_csv.get("/api/person/bioguide/P000197/export", params={"format": "csv"})
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "Sample Act" in csv_resp.text


@pytest.mark.unit
def test_api_person_unresolved_returns_404() -> None:
    open_conn, _ = _factory([[]])
    client = TestClient(api.create_app(conn_factory=open_conn))
    resp = client.get("/api/person/bioguide/DOESNOTEXIST")
    assert resp.status_code == 404


@pytest.mark.unit
def test_ai_brief_unconfigured_degrades_gracefully() -> None:
    unconfigured = brief.AIConfig(base_url=None, model=None, api_key=None)
    result = brief.generate_brief(
        "person",
        {"person": {"full_name": "Test"}, "timeline": [{"canonical_url": "https://www.congress.gov/bill/119th-congress/house-bill/1"}]},
        config=unconfigured,
    )
    assert result["configured"] is False
    assert result["markdown"] is None
    assert result["sources"] == ["https://www.congress.gov/bill/119th-congress/house-bill/1"]


@pytest.mark.unit
def test_ai_brief_configured_calls_openai_compatible_endpoint() -> None:
    captured: dict[str, Any] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "## Brief\nVerified fact [1]."}}]},
        )

    transport = httpx.MockTransport(_handler)
    with httpx.Client(transport=transport) as http_client:
        cfg = brief.AIConfig(
            base_url="http://127.0.0.1:11434/v1",
            model="llama3.1",
            api_key="test-token",
        )
        result = brief.generate_brief(
            "person",
            {"person": {"full_name": "Test"}, "coverage_notes": ["note"]},
            question="Summarize campaign finance",
            config=cfg,
            http_client=http_client,
        )

    assert result["configured"] is True
    assert result["model"] == "llama3.1"
    assert "Verified fact [1]." in result["markdown"]
    assert captured["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert captured["auth"] == "Bearer test-token"
    assert "NEVER use verdict" in captured["body"]["messages"][0]["content"]


@pytest.mark.unit
def test_mcp_server_protocol_and_tools() -> None:
    open_conn, _ = _factory([[{"people_count": 100, "organizations_count": 200}]])
    requests_ndjson = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "get_warehouse_stats", "arguments": {}},
                }
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "drop_tables", "arguments": {}},
                }
            ),
        ]
    )
    out = io.StringIO()
    mcp_server.serve_stdio(stdin=io.StringIO(requests_ndjson), stdout=out, conn_factory=open_conn)
    lines = [json.loads(line) for line in out.getvalue().strip().splitlines()]

    assert len(lines) == 4  # notifications/initialized produces no response
    assert lines[0]["result"]["serverInfo"]["name"] == "opendiscourse-warehouse"
    tool_names = {t["name"] for t in lines[1]["result"]["tools"]}
    assert tool_names == {
        "get_warehouse_stats",
        "search_entities",
        "get_person_dossier",
        "get_person_individual_donors",
        "get_organization_dossier",
        "get_bill_dossier",
        "get_state_bill_dossier",
        "get_bill_timeline",
        "get_amendment_words",
        "get_law_effects",
        "get_member_report_card",
        "search_bill_clauses",
        "find_series",
        "get_series",
        "find_census_figures",
        "find_census_places",
        "get_census_place_history",
        "get_census_figure_by_place",
        "browse_datasets",
        "get_dataset_detail",
        "preview_table",
    }
    assert lines[2]["result"]["isError"] is False
    payload = json.loads(lines[2]["result"]["content"][0]["text"])
    assert payload["counts"]["organizations_count"] == 200
    assert lines[3]["result"]["isError"] is True
    assert "Unknown tool" in lines[3]["result"]["content"][0]["text"]


@pytest.mark.unit
def test_compiled_frontend_static_assets_and_spa_fallback() -> None:
    open_conn, _ = _factory([])
    client = TestClient(api.create_app(conn_factory=open_conn))

    root = client.get("/")
    assert root.status_code == 200
    assert "OpenDiscourse — Public-Policy Investigative Explorer" in root.text

    spa = client.get("/person/bioguide/P000197")
    assert spa.status_code == 200
    assert "OpenDiscourse — Public-Policy Investigative Explorer" in spa.text

    missing_api = client.get("/api/does-not-exist")
    assert missing_api.status_code == 404


@pytest.mark.unit
def test_query_timeout_returns_504() -> None:
    import psycopg

    class _TimeoutConn:
        def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
            raise psycopg.errors.QueryCanceled("canceling statement due to statement timeout")

    @contextmanager
    def _timeout_factory():
        yield _TimeoutConn()

    client = TestClient(api.create_app(conn_factory=_timeout_factory))
    resp = client.get("/api/stats")
    assert resp.status_code == 504
    assert "timeout" in resp.json()["detail"].lower()


@pytest.mark.unit
def test_parse_state_bill_query_and_state_dossier_endpoints() -> None:
    assert queries.parse_state_bill_query("SD HB 1174") == ("sd", None, "hb", "1174")
    assert queries.parse_state_bill_query("CA 2024 AB 10") == ("ca", "2024", "ab", "10")
    assert queries.parse_state_bill_query("US HR 1") is None

    # Verify slash-containing OpenStates person IDs work on both dossier and /export routes
    os_responses = [
        [{"person_id": "33333333-3333-3333-3333-333333333333"}],  # resolve
        [{"person_id": "33333333-3333-3333-3333-333333333333", "full_name": "Constance Van Houten"}],
        [{"namespace": "openstates", "external_id": "ocd-person/5e54c6e7-01cb-42c8-b3ed-8137e6c995fd"}],
        [],  # federal overview
        [],  # federal voting_profiles
        [{"jurisdiction": "nh", "legislative_session": "2021", "chamber": "lower", "total_recorded_votes": 166}],
        [],  # executive_terms
        [],  # legislative_profiles
        [],  # campaign_finance
        [],  # pac_summary
        [],  # pac_transfers
        [],  # committees
        [],  # sponsored_bills
        [],  # recent_votes
    ]
    open_conn, _ = _factory(os_responses)
    client = TestClient(api.create_app(conn_factory=open_conn))
    os_resp = client.get("/api/person/openstates/ocd-person/5e54c6e7-01cb-42c8-b3ed-8137e6c995fd")
    assert os_resp.status_code == 200
    assert os_resp.json()["state_voting_profiles"][0]["jurisdiction"] == "nh"

    open_conn_exp, _ = _factory(os_responses)
    client_exp = TestClient(api.create_app(conn_factory=open_conn_exp))
    exp_resp = client_exp.get(
        "/api/person/openstates/ocd-person/5e54c6e7-01cb-42c8-b3ed-8137e6c995fd/export",
        params={"format": "json"},
    )
    assert exp_resp.status_code == 200
    assert "Constance Van Houten" in exp_resp.text

    # Verify state bill dossier endpoint + MCP tool
    state_bill_responses = [
        [
            {
                "bill_id": "44444444-4444-4444-4444-444444444444",
                "jurisdiction": "sd",
                "legislative_session": "2022",
                "bill_type": "hb",
                "bill_number": "1174",
                "title": "Catalytic converter sales",
                "sponsor_count": 2,
                "cosponsor_count": 1,
                "linked_roll_call_count": 3,
                "reliability_tier": "established",
            }
        ],
        [{"person_id": "33333333-3333-3333-3333-333333333333", "member_namespace": "openstates", "member_external_id": "ocd-person/abc", "role": "sponsor", "full_name": "Sponsor One"}],
        [{"bill_action_id": "55555555-5555-5555-5555-555555555555", "action_category": "signed", "description": "Signed by the Governor"}],
        [{"bill_action_id": "55555555-5555-5555-5555-555555555555", "description": "Signed by the Governor"}],
        [],
    ]
    open_conn_sb, _ = _factory(state_bill_responses)
    client_sb = TestClient(api.create_app(conn_factory=open_conn_sb))
    sb_resp = client_sb.get("/api/state-bills/sd/2022/hb/1174")
    assert sb_resp.status_code == 200
    sb_body = sb_resp.json()
    assert sb_body["status"] == "resolved"
    assert sb_body["governor_actions"][0]["action_category"] == "signed"

    open_conn_mcp, _ = _factory(state_bill_responses)
    mcp_res = mcp_server.call_tool(
        "get_state_bill_dossier",
        {"jurisdiction": "sd", "session": "2022", "bill_type": "hb", "bill_number": "1174"},
        conn_factory=open_conn_mcp,
    )
    assert mcp_res["bill"]["jurisdiction"] == "sd"
    assert mcp_res["governor_actions"][0]["action_category"] == "signed"


@pytest.mark.unit
def test_api_person_individual_donors_endpoint() -> None:
    open_conn, _ = _factory(
        [
            [{"person_id": "11111111-1111-1111-1111-111111111111"}],
            [{"committee_id": "C00213512"}],
        ]
    )
    client = TestClient(api.create_app(conn_factory=open_conn))
    resp = client.get("/api/person/bioguide/P000197/individual-donors")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "resolved"
    assert body["committee_ids"] == ["C00213512"]
    assert "52 U.S.C. 30111(a)(4)" in body["notice"]


@pytest.mark.unit
def test_bill_timeline_endpoint_tool_and_built_page() -> None:
    import psycopg

    bill = "44444444-4444-4444-4444-444444444444"
    step = {"occurred_on": "2022-08-16", "kind": "action", "description": "Signed by President."}
    open_conn, conn = _factory([[step, step, step]])
    client = TestClient(api.create_app(conn_factory=open_conn))
    body = client.get(f"/api/bill-timeline/{bill}", params={"kind": "action", "limit": 2}).json()
    assert (len(body["steps"]), body["more"], body["steps"][0]["description"]) == (2, True, "Signed by President.")
    assert "NOT is_repeat" in conn.calls[0][0] and conn.calls[0][1][1:] == (["action"], ["action"], 3)
    assert client.get("/api/bill-timeline/119-hr-1").status_code == 400
    assert client.get(f"/api/bill-timeline/{bill}", params={"kind": "rumour"}).status_code == 400

    open_mcp, _ = _factory([[step]])
    assert mcp_server.call_tool("get_bill_timeline", {"bill_id": bill}, conn_factory=open_mcp)["more"] is False

    class _NoView:
        def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
            raise psycopg.errors.UndefinedTable('relation "mart.mart_bill_timeline" does not exist')

    @contextmanager
    def _open():
        yield _NoView()

    unbuilt = TestClient(api.create_app(conn_factory=_open)).get(f"/api/bill-timeline/{bill}")
    assert unbuilt.status_code == 503 and "build-marts" in unbuilt.json()["detail"]
    assert any("/api/bill-timeline/" in f.read_text(encoding="utf-8") for f in (api.STATIC_DIR / "assets").glob("*.js")), "run `npm run build` in web/"


@pytest.mark.unit
def test_amendment_words_say_what_is_missing_cut_or_uncertain() -> None:
    row = {"entry": 1, "page_key": "CREC-2021-03-04-pt1-PgS1216-7", "layout": "SA", "shared_with": 0, "doubtful": False, "words": "SA 1000.", "characters": 8}  # gitleaks:allow (a Congressional Record page number)
    lost = {**row, "words": None, "layout": None, "shared_with": None, "doubtful": None, "characters": None}
    open_conn, conn = _factory([[row, {**row, "entry": 2, "doubtful": True, "shared_with": 4, "characters": 90}], [lost], []])
    client = TestClient(api.create_app(conn_factory=open_conn))
    held = client.get("/api/senate-amendment/117/1000/words", params={"limit": 8}).json()
    assert conn.calls[0][1] == (8, 117, "1000") and held["status"] == "held"
    assert held["versions"][0]["url"] == "https://www.govinfo.gov/content/pkg/CREC-2021-03-04/html/CREC-2021-03-04-pt1-PgS1216-7.htm"
    assert (held["versions"][0]["notes"], [n.split()[0] for n in held["versions"][1]["notes"]]) == ([], ["The", "The", "Only"])
    assert [client.get("/api/senate-amendment/117/1/words").json()["status"] for _ in range(2)] == ["not_found", "not_loaded"]
    assert client.get("/api/senate-amendment/117/x/words").status_code == 400
    open_mcp, _ = _factory([[row]])
    assert mcp_server.call_tool("get_amendment_words", {"congress": 117, "number": "1000"}, conn_factory=open_mcp)["status"] == "held"
    assert any("/api/senate-amendment/" in f.read_text(encoding="utf-8") for f in (api.STATIC_DIR / "assets").glob("*.js")), "run `npm run build` in web/"


@pytest.mark.unit
def test_law_effects_endpoint_tool_and_built_page() -> None:
    rule = {"publication_date": "2024-01-02", "document_number": "2024-1", "document_type": "Rule", "parts": ["45 CFR 160"], "title": "A rule", "html_url": None, "total": 9, "total_final": 4}
    open_conn, conn = _factory([[], [], [{"cfr_title": 45, "cfr_part": "156"}], [rule]])
    client = TestClient(api.create_app(conn_factory=open_conn))
    body = client.get("/api/law/111-148", params={"limit": 1}).json()
    assert body["rule_totals"] == {"documents": 9, "final_rules": 4} and "total" not in body["rules"][0], "the totals count every rule, not only those listed"
    assert conn.calls[3][1] == ("111-148", 1) and any("Their rules are not counted" in note for note in body["notes"])
    assert [r["cfr_part"] for r in body["regulations_by_section"]] == ["156"] and body["regulations"] == [], "the weaker link stays apart from the regulations that name the law"
    assert client.get("/api/law/Affordable Care Act").status_code == 400
    page = (Path(__file__).resolve().parents[1] / "web" / "src" / "components" / "BillDossier.tsx").read_text(encoding="utf-8")
    assert "bill.public_law_numbers" in page, "a private law bears the number of another, public law"
    open_mcp, _ = _factory([[], [], [], []])
    assert mcp_server.call_tool("get_law_effects", {"law_number": "117-169"}, conn_factory=open_mcp)["rule_totals"] == {"documents": 0, "final_rules": 0}
    assert any("/api/law/" in f.read_text(encoding="utf-8") for f in (api.STATIC_DIR / "assets").glob("*.js")), "run `npm run build` in web/"


@pytest.mark.unit
def test_report_card_endpoint_and_tool_group_by_seat_and_say_why_not() -> None:
    row = {"full_name": "Test Member", "congress": 117, "chamber": "house", "party": "I", "also_listed_as": "R", "state": "MI", "measure": "votes_missed", "unit": "share", "numerator": 5, "denominator": 100, "value": 0.05,
           "peer_median": None, "peer_members": None, "comparison": "independent", "fec_candidate_id": None, "election_cycle": None, "reliability_tier": "established", "metric_version": "v1"}
    rows = [row, {**row, "measure": "bills_introduced"}, {**row, "congress": 115, "party": "R", "also_listed_as": None, "comparison": "compared", "peer_median": 0.02, "peer_members": 200}]
    open_conn, conn = _factory([rows])
    client = TestClient(api.create_app(conn_factory=open_conn))
    body = client.get("/api/report-card/t000001").json()
    assert conn.calls[0][1] == ("T000001", None, None)
    assert [(s["congress"], len(s["measures"]), any("proxy" in n for n in s["notes"])) for s in body["seats"]] == [(117, 2, True), (115, 1, False)]
    first, compared = body["seats"][0]["measures"][0], body["seats"][1]["measures"][0]
    assert first["label"] == "Votes missed" and "no party group" in first["why_not_compared"] and compared["why_not_compared"] is None
    assert client.get("/api/report-card/Jane Doe").status_code == 400
    open_mcp, _ = _factory([[row]])
    assert mcp_server.call_tool("get_member_report_card", {"bioguide": "T000001", "congress": 117}, conn_factory=open_mcp)["full_name"] == "Test Member"
    assert any("/api/report-card/" in f.read_text(encoding="utf-8") for f in (api.STATIC_DIR / "assets").glob("*.js")), "run `npm run build` in web/"


@pytest.mark.unit
def test_a_slow_section_is_named_and_does_not_fail_the_member_page() -> None:
    import psycopg

    class _Slow(_FakeConn):
        def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _FakeResult:
            self.calls.append((sql, params))
            if "role = 'sponsor'" in sql:
                raise psycopg.errors.QueryCanceled("canceling statement due to statement timeout")
            if "FROM core.person_identifier" in sql or "FROM core.person\n" in sql:
                return _FakeResult([{"person_id": "p1", "full_name": "Test Member", "namespace": "bioguide", "external_id": "T000001"}])
            return _FakeResult([{"legislative_session": "119"}] if "mart_member_voting_profile\n" in sql else [])

    conn = _Slow([])
    page = queries.get_person_dossier(conn, "bioguide", "T000001")
    assert page["status"] == "resolved" and page["sponsored_bills"] == []
    assert page["coverage_notes"][0].startswith("Sponsored bills are missing here")
    votes = next(params for sql, params in conn.calls if "FROM fact.member_vote" in sql)
    assert votes[1] == ["118", "119", "120"]
