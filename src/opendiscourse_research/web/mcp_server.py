"""Read-only Model Context Protocol (MCP) stdio server for the OpenDiscourse warehouse.

Exposes the exact same allowlisted, read-only, identifier-keyed query layer as
the Investigative Explorer API over standard MCP JSON-RPC 2.0 (newline-delimited
JSON on stdin/stdout), with zero third-party MCP SDK dependencies so any citizen
can connect Claude, ChatGPT, Gemini, Cursor, or Codex via::

    uv run research-db mcp-serve
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from typing import Any, TextIO

import psycopg

from . import census, datasets, queries, series

SERVER_INFO = {
    "name": "opendiscourse-warehouse",
    "version": "0.1.0",
}

PROTOCOL_VERSION = "2024-11-05"

ConnFactory = Callable[[], AbstractContextManager[queries.ReadOnlyConnection]]

TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_warehouse_stats",
        "description": (
            "Return live OpenDiscourse warehouse coverage counts (people, federal members, "
            "organizations, bills, votes, campaign finance, PAC transfers, IRS 990 nonprofits, "
            "Senate LDA lobbying, USAspending federal awards, and GovInfo bill clauses)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "search_entities",
        "description": (
            "Search canonical politicians, organizations, bills, and bill clauses. "
            "Returns official identifiers (bioguide, ein, uei, senate_lda_registrant, "
            "senate_lda_client, ocd, or federal bill keys) for follow-up dossier lookups."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Search query (name, official ID, or bill citation)."},
                "type": {
                    "type": "string",
                    "enum": ["all", "person", "organization", "bill", "clause"],
                    "default": "all",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["q"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_person_dossier",
        "description": (
            "Retrieve a complete, identifier-keyed politician dossier (overview, voting profile, "
            "1980-2026 campaign finance, separated PAC direct contributions vs. outside spending "
            "supporting/opposing, committees, sponsored bills, recent votes, and dated timeline)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string", "description": "Identifier namespace, e.g. 'bioguide' or 'fec'."},
                "external_id": {"type": "string", "description": "Official identifier, e.g. 'P000197'."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 250, "default": 50},
            },
            "required": ["namespace", "external_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_person_individual_donors",
        "description": (
            "Summarize cold-tier FEC Schedule A individual contributions (Parquet/DuckDB) for "
            "a politician's linked official FEC committees, including cycle totals, top donor "
            "states, top employers/occupations, and the mandatory 52 U.S.C. 30111(a)(4) notice."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string", "description": "Identifier namespace, e.g. 'bioguide' or 'fec'."},
                "external_id": {"type": "string", "description": "Official identifier, e.g. 'P000197'."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["namespace", "external_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_organization_dossier",
        "description": (
            "Retrieve a complete, identifier-keyed organization dossier (IRS Form 990 history, "
            "Senate LDA lobbying filings and bill links, USAspending federal awards, and timeline)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {
                    "type": "string",
                    "description": "Identifier namespace, e.g. 'ein', 'uei', 'senate_lda_registrant', 'senate_lda_client'.",
                },
                "external_id": {"type": "string", "description": "Official organization identifier."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 250, "default": 50},
            },
            "required": ["namespace", "external_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_bill_dossier",
        "description": (
            "Retrieve a federal bill dossier (overview, sponsors, actions, roll-call votes, "
            "who lobbied on it by Senate LDA reports, GovInfo clauses, and extracted U.S.C./Pub. L./dollar citations)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "congress": {"type": "integer", "minimum": 1, "description": "Congress number, e.g. 119."},
                "bill_type": {"type": "string", "description": "Bill type, e.g. 'hr', 's', 'hjres'."},
                "bill_number": {"type": "string", "description": "Bill number, e.g. '1'."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 250, "default": 50},
            },
            "required": ["congress", "bill_type", "bill_number"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_state_bill_dossier",
        "description": (
            "Retrieve a state/territory bill dossier from OpenStates (metadata, sponsors, "
            "governor signings/vetoes/overrides, legislative actions, and roll-call votes)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "jurisdiction": {"type": "string", "description": "Two-letter state/territory code, e.g. 'ca', 'tx', 'sd'."},
                "session": {"type": "string", "description": "Legislative session identifier, e.g. '2022', '20232024'."},
                "bill_type": {"type": "string", "description": "State bill type, e.g. 'hb', 'sb', 'ab'."},
                "bill_number": {"type": "string", "description": "Bill number, e.g. '1174'."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 250, "default": 50},
            },
            "required": ["jurisdiction", "session", "bill_type", "bill_number"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_bill_timeline",
        "description": (
            "Everything that happened to one federal or state bill in date order: actions, recorded votes, amendments, "
            "texts, summaries and cost estimates. Takes the bill_id a bill dossier returns."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bill_id": {"type": "string", "description": "The bill's UUID, from get_bill_dossier or get_state_bill_dossier."},
                "kinds": {"type": "array", "items": {"type": "string", "enum": list(queries.TIMELINE_KINDS)}, "description": "Only these kinds of step; default is all."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 200},
            },
            "required": ["bill_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_amendment_words",
        "description": (
            "The words of one Senate amendment as the Congressional Record prints them, with the page. Status not_found: the Record of that day does not show them, or that issue was not held; "
            "not_loaded: not looked for. House amendments are not held. Read the notes of each version before quoting."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "congress": {"type": "integer", "minimum": 104, "description": "For example 117."},
                "number": {"type": "string", "description": "The Senate amendment number, for example 5194."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200000, "default": 20000, "description": "Characters of each version."},
            },
            "required": ["congress", "number"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_law_effects",
        "description": (
            "What a public law did: the sections of the current U.S. Code whose source credit names it (role parent_act: a later law added the section to it), the federal regulations whose authority line names it, "
            "the rules since 1994 that change those regulations, and apart from them (regulations_by_section) the regulations that cite a section the law created. Rules of the last group are not counted; read the notes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "law_number": {"type": "string", "description": "Congress and number, for example 111-148."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50, "description": "Newest rules to list; the totals are always complete."},
            },
            "required": ["law_number"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_member_report_card",
        "description": (
            "A member of Congress's votes, bills, cosponsoring, left-right position and campaign money in one Congress, each beside the median "
            "of the same chamber and party. Never a score or rank: read the notes, and do not compare where why_not_compared is given."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bioguide": {"type": "string", "description": "BioGuide id, for example P000197. Names are not accepted."},
                "congress": {"type": "integer", "minimum": 93, "description": "One Congress; default is every Congress served since the 93rd."},
            },
            "required": ["bioguide"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_bill_clauses",
        "description": (
            "Full-text search across GovInfo federal bill clauses with highlighted excerpts, "
            "section headings, and primary-source links."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Full-text search query."},
                "congress": {"type": "integer", "minimum": 1, "description": "Optional Congress filter."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["q"],
            "additionalProperties": False,
        },
    },
    {
        "name": "find_series",
        "description": (
            "Find national economic series (GDP, prices, unemployment, income, federal budget, interest rates, money, bank loans, industry) "
            "by words or publisher code. Returns ids for get_series."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Words that must all occur, or a code such as A191RC."},
                "source": {"type": "string", "enum": sorted(series.SOURCES), "description": "Optional publisher: bea, bls or frb."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["q"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_series",
        "description": "Read the values of one national series by its id, newest first, in full units, with the publisher's files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series_id": {"type": "string", "description": "Id from find_series, such as bea:A191RC:Q or census:MARTS:SM.44X72.US.SA."},
                "start": {"type": "string", "format": "date"},
                "end": {"type": "string", "format": "date"},
                "limit": {"type": "integer", "minimum": 1, "maximum": series.MAX_VALUES, "default": 200},
            },
            "required": ["series_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "find_census_figures",
        "description": "Find Census survey (ACS) figures by words, such as 'median household income', or by table id. Returns ids and the releases held.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Words that must all occur, or a table id such as B19013 to list its lines."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 25},
            },
            "required": ["q"],
            "additionalProperties": False,
        },
    },
    {
        "name": "find_census_places",
        "description": "Find places in the Census survey by name or official code: states, counties, cities, tracts, districts, ZIP areas. Returns geo_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Name, FIPS code, ZIP code or geo_id."},
                "level": {"type": "string", "description": f"Optional kind of place: {', '.join(census.LEVELS)}, or a three-digit summary level."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 25},
            },
            "required": ["q"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_census_place_history",
        "description": (
            "One Census figure for one place in every release held, with margins of error. Five-year averages and single years are separate lists: never combine them."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "figure": {"type": "string", "description": "Id from find_census_figures, such as B19013_001."},
                "geo_id": {"type": "string", "description": "Id from find_census_places, such as 0500000US51059."},
            },
            "required": ["figure", "geo_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_census_figure_by_place",
        "description": "One Census figure for every place of one kind in one release, highest first, with margins of error.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "figure": {"type": "string", "description": "Id from find_census_figures, such as B19013_001."},
                "level": {"type": "string", "description": f"Kind of place: {', '.join(census.LEVELS)}, or a three-digit summary level."},
                "year": {"type": "integer", "description": "Release year; the newest held when left out."},
                "window": {"type": "integer", "enum": [1, 5], "default": 5, "description": "5: average over five years, all places. 1: one year, places of 65,000 people or more."},
                "state": {"type": "string", "description": "Optional two-digit state code."},
                "lowest_first": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 50},
            },
            "required": ["figure", "level"],
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_datasets",
        "description": (
            "Browse internal warehouse datasets (inventory, charters, field lists) and published "
            "federal agency catalogs (catalog.published_dataset) through one unified shape, with "
            "facet counts and optional filters."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "default": ""},
                "kind": {"type": "string", "enum": ["", "internal", "provider_catalog", "published"], "default": ""},
                "status": {"type": "string", "default": ""},
                "catalog": {"type": "string", "default": ""},
                "join_key": {"type": "string", "default": ""},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 30},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_dataset_detail",
        "description": "Return full metadata, field inventory, guides, and live load/check state for one dataset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["internal", "provider_catalog", "published"]},
                "id": {"type": "string", "description": "Dataset ID (e.g. 'census.acs_5' or 'cdc/places-2025')."},
            },
            "required": ["kind", "id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "preview_table",
        "description": (
            "Return a bounded read-only sample (max 100 rows) with column names, PostgreSQL types, "
            "and estimated row count for an allowlisted warehouse table or view "
            "(schemas: core, fact, mart, catalog)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "string", "enum": sorted(datasets.ALLOWED_PREVIEW_SCHEMAS)},
                "table": {"type": "string", "description": "Table or view name inside the allowlisted schema."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
            "required": ["schema", "table"],
            "additionalProperties": False,
        },
    },
]


def call_tool(
    name: str,
    arguments: dict[str, Any] | None,
    *,
    conn_factory: ConnFactory | None = None,
) -> dict[str, Any]:
    """Dispatch one allowlisted read-only warehouse tool call."""
    args = arguments or {}
    open_conn: ConnFactory = conn_factory or queries.connect_readonly

    with open_conn() as conn:
        if name == "browse_datasets":
            return datasets.browse_datasets(
                conn,
                q=str(args.get("q", "")),
                kind=str(args.get("kind", "")),
                status=str(args.get("status", "")),
                catalog=str(args.get("catalog", "")),
                join_key=str(args.get("join_key", "")),
                limit=int(args.get("limit", 30)),
                offset=int(args.get("offset", 0)),
            )
        if name == "get_dataset_detail":
            detail = datasets.get_dataset_detail(conn, str(args.get("kind", "")), str(args.get("id", "")))
            if detail is None:
                raise ValueError(f"Dataset {args.get('kind')}:{args.get('id')} was not found")
            return detail
        if name == "preview_table":
            return datasets.preview_table(
                conn,
                str(args.get("schema", "")),
                str(args.get("table", "")),
                limit=int(args.get("limit", 25)),
            )
        if name == "get_warehouse_stats":
            return queries.get_warehouse_stats(conn)
        if name == "search_entities":
            return queries.search_entities(
                conn,
                str(args.get("q", "")),
                entity_type=str(args.get("type", "all")),
                limit=int(args.get("limit", 25)),
            )
        if name == "get_person_dossier":
            return queries.get_person_dossier(
                conn,
                str(args.get("namespace", "")),
                str(args.get("external_id", "")),
                limit=int(args.get("limit", 50)),
            )
        if name == "get_person_individual_donors":
            return queries.get_person_individual_donors(
                conn,
                str(args.get("namespace", "")),
                str(args.get("external_id", "")),
                limit=int(args.get("limit", 25)),
            )
        if name == "get_organization_dossier":
            return queries.get_organization_dossier(
                conn,
                str(args.get("namespace", "")),
                str(args.get("external_id", "")),
                limit=int(args.get("limit", 50)),
            )
        if name == "get_bill_dossier":
            return queries.get_bill_dossier(
                conn,
                int(args["congress"]),
                str(args.get("bill_type", "")),
                str(args.get("bill_number", "")),
                limit=int(args.get("limit", 50)),
            )
        if name == "get_state_bill_dossier":
            return queries.get_state_bill_dossier(
                conn,
                str(args.get("jurisdiction", "")),
                str(args.get("session", "")),
                str(args.get("bill_type", "")),
                str(args.get("bill_number", "")),
                limit=int(args.get("limit", 50)),
            )
        if name == "get_bill_timeline":
            return queries.get_bill_timeline(conn, str(args.get("bill_id", "")), kinds=args.get("kinds"), limit=min(int(args.get("limit", 200)), 1000))
        if name == "get_amendment_words":
            return queries.get_amendment_words(conn, int(args.get("congress", 0)), str(args.get("number", "")), limit=int(args.get("limit", 20000)))
        if name == "get_law_effects":
            return queries.get_law_effects(conn, str(args.get("law_number", "")), limit=int(args.get("limit", 50)))
        if name == "get_member_report_card":
            return queries.get_member_report_card(conn, str(args.get("bioguide", "")), congress=int(args["congress"]) if args.get("congress") is not None else None)
        if name == "search_bill_clauses":
            congress_val = args.get("congress")
            return queries.search_bill_clauses(
                conn,
                str(args.get("q", "")),
                congress=int(congress_val) if congress_val is not None else None,
                limit=int(args.get("limit", 25)),
            )
        if name == "find_series":
            return series.find_series(conn, str(args.get("q", "")), source=args.get("source"), limit=int(args.get("limit", 25)))
        if name == "get_series":
            found = series.get_series(
                conn,
                str(args.get("series_id", "")),
                start=date.fromisoformat(args["start"]) if args.get("start") else None,
                end=date.fromisoformat(args["end"]) if args.get("end") else None,
                limit=int(args.get("limit", 200)),
            )
            if found is None:
                raise ValueError(f"No series {args.get('series_id')}")
            return found
        if name == "find_census_figures":
            return census.find_figures(conn, str(args.get("q", "")), limit=int(args.get("limit", 25)))
        if name == "find_census_places":
            return census.find_places(conn, str(args.get("q", "")), level=args.get("level"), limit=int(args.get("limit", 25)))
        if name == "get_census_place_history":
            history = census.get_place_history(conn, str(args.get("figure", "")), str(args.get("geo_id", "")))
            if history is None:
                raise ValueError(f"No figure {args.get('figure')} or no place {args.get('geo_id')}")
            return history
        if name == "get_census_figure_by_place":
            compared = census.get_figure_by_place(
                conn,
                str(args.get("figure", "")),
                str(args.get("level", "")),
                year=int(args["year"]) if args.get("year") else None,
                window=int(args.get("window", 5)),
                state=args.get("state"),
                lowest_first=bool(args.get("lowest_first", False)),
                limit=int(args.get("limit", 50)),
            )
            if compared is None:
                raise ValueError(f"No release held with {args.get('figure')}")
            return compared
    raise KeyError(f"Unknown tool: {name}")


def handle_jsonrpc_message(
    message: dict[str, Any],
    *,
    conn_factory: ConnFactory | None = None,
) -> dict[str, Any] | None:
    """Process one MCP JSON-RPC 2.0 request and return a response dict (or None for notifications)."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        try:
            data = call_tool(tool_name, arguments, conn_factory=conn_factory)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, indent=2)}],
                    "isError": False,
                },
            }
        except (LookupError, ValueError, TypeError, psycopg.Error) as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }

    if msg_id is None:
        return None

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    conn_factory: ConnFactory | None = None,
) -> None:
    """Run the MCP JSON-RPC 2.0 stdio loop until EOF."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write(json.dumps(err) + "\n")
            out_stream.flush()
            continue
        response = handle_jsonrpc_message(message, conn_factory=conn_factory)
        if response is not None:
            out_stream.write(json.dumps(response) + "\n")
            out_stream.flush()
