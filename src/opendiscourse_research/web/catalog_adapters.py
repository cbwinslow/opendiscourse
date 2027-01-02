"""Polymorphic catalog adapters for active federal providers missing from DCAT-US ``data.json``.

Fills the discovery gap in ``scripts/search_catalogs.py`` (which covers 28
agencies that publish ``data.json``) by reading checked-in manifests and
lightweight official endpoint registries for:

- **FRED** (``inventory/core_fred_series.yaml``)
- **BLS** (``inventory/bls_surveys.yaml``)
- **Treasury Fiscal Data** (``inventory/treasury_tables.json`` — includes column lists!)
- **Congress.gov**, **GovInfo**, **CBO**, **FBI Crime Data Explorer (CDE)**, and **BEA**

All lookups are fast, deterministic, and 100% offline (zero network calls during
browsing). Every entry conforms to the ``DatasetAdapter`` protocol in
``web/datasets.py`` so both the web UI and MCP server gain coverage automatically.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from ..dataset_board import ROOT
from .datasets import DatasetCard, _matches, _tokens
from .queries import ReadOnlyConnection

# A hand-written selection from providers without a DCAT-US ``data.json`` file. It is not
# their full list, and the page says so (``_SELECTION``).
_API_COLLECTIONS: tuple[dict[str, Any], ...] = (
    # Congress.gov
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "bill", "title": "Congressional Bills", "summary": "Bill metadata, actions, cosponsors, subjects, summaries, and text versions across Congresses.", "formats": ["json", "xml"], "join_keys": ["congress", "bill_id", "bioguide"], "url": "https://api.congress.gov/v3/bill"},
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "amendment", "title": "Congressional Amendments", "summary": "House and Senate amendments linked to parent bills, sponsors, and actions.", "formats": ["json", "xml"], "join_keys": ["congress", "bill_id", "bioguide"], "url": "https://api.congress.gov/v3/amendment"},
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "member", "title": "Members of Congress", "summary": "Current and historical House and Senate members keyed by BioGuide ID.", "formats": ["json"], "join_keys": ["bioguide", "state", "congressional_district"], "url": "https://api.congress.gov/v3/member"},
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "nomination", "title": "Presidential Nominations", "summary": "Senate nomination records, committees, nominees, and confirmation actions.", "formats": ["json"], "join_keys": ["congress"], "url": "https://api.congress.gov/v3/nomination"},
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "summaries", "title": "CRS Bill Summaries", "summary": "Congressional Research Service non-partisan bill summaries by action version.", "formats": ["json"], "join_keys": ["congress", "bill_id"], "url": "https://api.congress.gov/v3/summaries"},
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "treaty", "title": "Treaties", "summary": "International treaties submitted to the Senate for advice and consent.", "formats": ["json"], "join_keys": ["congress"], "url": "https://api.congress.gov/v3/treaty"},
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "committee-report", "title": "Committee Reports", "summary": "House, Senate, and Conference committee reports with bill links.", "formats": ["json", "xml"], "join_keys": ["congress", "bill_id"], "url": "https://api.congress.gov/v3/committee-report"},
    {"group": "congress.gov", "publisher": "Library of Congress (Congress.gov)", "id": "hearing", "title": "Congressional Hearings", "summary": "Published House and Senate committee hearings metadata and jackets.", "formats": ["json"], "join_keys": ["congress"], "url": "https://api.congress.gov/v3/hearing"},
    # GovInfo
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "BILLS", "title": "GovInfo Congressional Bills (BILLS)", "summary": "Full USLM/XML and PDF text of introduced, engrossed, and enrolled bills.", "formats": ["xml", "pdf", "json"], "join_keys": ["congress", "bill_id"], "url": "https://api.govinfo.gov/collections/BILLS"},
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "BILLSTATUS", "title": "GovInfo Bill Status (BILLSTATUS)", "summary": "Bulk XML bill status packages covering sponsors, actions, votes, and CBO links.", "formats": ["xml", "zip"], "join_keys": ["congress", "bill_id", "bioguide"], "url": "https://api.govinfo.gov/collections/BILLSTATUS"},
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "PLAW", "title": "GovInfo Public and Private Laws (PLAW)", "summary": "Enacted public and private laws with USLM/XML text and Statutes at Large citations.", "formats": ["xml", "pdf", "json"], "join_keys": ["congress", "law_number"], "url": "https://api.govinfo.gov/collections/PLAW"},
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "CREC", "title": "GovInfo Congressional Record (CREC)", "summary": "Daily House, Senate, and Extension of Remarks proceedings and floor speeches.", "formats": ["xml", "pdf", "json"], "join_keys": ["congress", "bioguide"], "url": "https://api.govinfo.gov/collections/CREC"},
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "CHRG", "title": "GovInfo Congressional Hearings (CHRG)", "summary": "Full-text transcripts and metadata of congressional committee hearings.", "formats": ["xml", "pdf", "json"], "join_keys": ["congress"], "url": "https://api.govinfo.gov/collections/CHRG"},
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "CFR", "title": "GovInfo Code of Federal Regulations (CFR)", "summary": "Annual federal regulatory titles organized by agency and section.", "formats": ["xml", "pdf", "json"], "join_keys": ["cfr_title"], "url": "https://api.govinfo.gov/collections/CFR"},
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "USCODE", "title": "GovInfo United States Code (USCODE)", "summary": "Official codified general and permanent federal laws of the United States.", "formats": ["xml", "pdf", "json"], "join_keys": ["usc_title"], "url": "https://api.govinfo.gov/collections/USCODE"},
    {"group": "govinfo", "publisher": "U.S. Government Publishing Office (GovInfo)", "id": "USCOURTS", "title": "GovInfo Federal Court Opinions (USCOURTS)", "summary": "Federal appellate, district, and bankruptcy court opinions from participating courts.", "formats": ["xml", "pdf", "json"], "join_keys": ["court_id"], "url": "https://api.govinfo.gov/collections/USCOURTS"},
    # CBO
    {"group": "cbo", "publisher": "Congressional Budget Office (CBO)", "id": "budget-and-economic-data", "title": "CBO Budget and Economic Outlook Data", "summary": "10-year federal budget projections, baseline revenues/outlays, deficit, and macroeconomic assumptions.", "formats": ["csv", "xlsx", "zip"], "join_keys": ["fiscal_year"], "url": "https://www.cbo.gov/data/budget-economic-data"},
    {"group": "cbo", "publisher": "Congressional Budget Office (CBO)", "id": "cost-estimates", "title": "CBO Cost Estimates", "summary": "Non-partisan budgetary impact estimates for reported congressional bills.", "formats": ["rss", "pdf", "json"], "join_keys": ["congress", "bill_id"], "url": "https://www.cbo.gov/cost-estimates"},
    # FBI Crime Data Explorer (CDE)
    {"group": "fbi.cde", "publisher": "FBI Crime Data Explorer", "id": "nibrs", "title": "FBI NIBRS Incident-Based Crime Data", "summary": "Offense, offender, victim, and arrest records reported by law enforcement agencies.", "formats": ["json", "csv"], "join_keys": ["ori", "state", "county"], "url": "https://cde.ucr.cjis.gov/LATEST/webapp/#/pages/downloads"},
    {"group": "fbi.cde", "publisher": "FBI Crime Data Explorer", "id": "summarized", "title": "FBI Summarized Crime Estimates (SRS)", "summary": "National and state-level violent and property crime rates over time.", "formats": ["json", "csv"], "join_keys": ["state", "ori"], "url": "https://api.usa.gov/crime/fbi/cde"},
    {"group": "fbi.cde", "publisher": "FBI Crime Data Explorer", "id": "hate-crime", "title": "FBI Hate Crime Statistics", "summary": "Bias-motivated criminal incidents reported annually by participating agencies.", "formats": ["json", "csv"], "join_keys": ["ori", "state"], "url": "https://cde.ucr.cjis.gov/LATEST/webapp/#/pages/downloads"},
    {"group": "fbi.cde", "publisher": "FBI Crime Data Explorer", "id": "agencies", "title": "FBI Law Enforcement Agencies Directory", "summary": "Participating police, sheriff, and federal agencies keyed by ORI code.", "formats": ["json"], "join_keys": ["ori", "state", "county"], "url": "https://api.usa.gov/crime/fbi/cde/agency/byStateAbbr"},
    # BEA
    {"group": "bea", "publisher": "Bureau of Economic Analysis (BEA)", "id": "NIPA", "title": "BEA National Income and Product Accounts (NIPA)", "summary": "GDP, personal income, federal receipts/expenditures, and savings tables.", "formats": ["json", "csv"], "join_keys": ["year", "quarter"], "url": "https://apps.bea.gov/api/data"},
    {"group": "bea", "publisher": "Bureau of Economic Analysis (BEA)", "id": "Regional", "title": "BEA Regional Economic Accounts", "summary": "State, metro, and county GDP and personal income statistics.", "formats": ["json", "csv"], "join_keys": ["fips", "state", "county"], "url": "https://apps.bea.gov/api/data"},
    {"group": "bea", "publisher": "Bureau of Economic Analysis (BEA)", "id": "FixedAssets", "title": "BEA Fixed Assets Accounts", "summary": "Private and government capital stocks, investment, and depreciation.", "formats": ["json", "csv"], "join_keys": ["year"], "url": "https://apps.bea.gov/api/data"},
)


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _slug_title(raw: str) -> str:
    return re.sub(r"\s+", " ", raw).strip()


_SELECTION = "provider catalog (a selection, not the full list)"
_MANIFESTS = ("core_fred_series.yaml", "bls_surveys.yaml", "treasury_tables.json")


def _load_records(root: Path) -> list[dict[str, Any]]:
    """Return the catalog records, reading the files again only after one of them changes."""
    paths = [root / "inventory" / name for name in _MANIFESTS]
    return _build_records(root, tuple(p.stat().st_mtime_ns if p.is_file() else 0 for p in paths))


@lru_cache(maxsize=4)
def _build_records(root: Path, _changed: tuple[int, ...]) -> list[dict[str, Any]]:
    """Build normalized catalog records from checked-in manifests and the selection above."""
    inventory = root / "inventory"
    records: list[dict[str, Any]] = []

    # 1. Curated active API collections (Congress.gov, GovInfo, CBO, FBI CDE, BEA)
    for item in _API_COLLECTIONS:
        records.append(
            {
                "group": item["group"],
                "id": f"{item['group']}/{item['id']}",
                "title": item["title"],
                "summary": item["summary"],
                "publisher": item["publisher"],
                "modified": "",
                "years": "",
                "formats": list(item["formats"]),
                "join_keys": list(item["join_keys"]),
                "url": item["url"],
                "label": _SELECTION,
                "fields": [],
                "raw_metadata": dict(item),
            }
        )

    # 2. FRED series manifest (inventory/core_fred_series.yaml)
    fred = _read_yaml(inventory / "core_fred_series.yaml")
    for s in fred.get("series") or []:
        sid = str(s.get("series_id") or "").strip()
        if not sid:
            continue
        label = _slug_title(str(s.get("label") or sid))
        category = str(s.get("category") or "macro")
        records.append(
            {
                "group": "fred",
                "id": f"fred/{sid}",
                "title": f"{sid} — {label}",
                "summary": f"FRED macroeconomic series ({category}, priority {s.get('priority', '')}).",
                "publisher": "Federal Reserve Bank of St. Louis (FRED)",
                "modified": "",
                "years": "",
                "formats": ["json", "csv"],
                "join_keys": ["date"],
                "url": f"https://fred.stlouisfed.org/series/{sid}",
                "label": _SELECTION,
                "fields": [],
                "raw_metadata": dict(s),
            }
        )

    # 3. BLS surveys manifest (inventory/bls_surveys.yaml)
    bls = _read_yaml(inventory / "bls_surveys.yaml")
    for code, meta in (bls.get("surveys") or {}).items():
        if not isinstance(meta, dict):
            continue
        title = _slug_title(str(meta.get("title") or f"BLS Survey {code}"))
        cols = [str(c) for c in (meta.get("series_columns") or [])]
        records.append(
            {
                "group": "bls",
                "id": f"bls/{code}",
                "title": f"BLS {code.upper()} — {title}",
                "summary": f"Bureau of Labor Statistics time-series survey '{code}'.",
                "publisher": "U.S. Bureau of Labor Statistics (BLS)",
                "modified": "",
                "years": "",
                "formats": ["tsv", "txt"],
                "join_keys": ["series_id", "year", "period"],
                "url": f"https://download.bls.gov/pub/time.series/{code}/",
                "fields": [{"name": c, "status": "published", "tables": []} for c in cols],
                "raw_metadata": {"survey_code": code, **meta},
            }
        )

    # 4. Treasury Fiscal Data tables (inventory/treasury_tables.json)
    treasury = _read_json(inventory / "treasury_tables.json") or []
    for tbl in treasury:
        if not isinstance(tbl, dict):
            continue
        name = str(tbl.get("name") or tbl.get("dataset") or "").strip()
        if not name:
            continue
        path = str(tbl.get("path") or "")
        cols = tbl.get("columns") or []
        fields = [
            {"name": str(c.get("name") if isinstance(c, dict) else c), "status": "published", "tables": []}
            for c in cols
            if c
        ]
        summary = _slug_title(str(tbl.get("description") or tbl.get("row_means") or ""))
        if tbl.get("frequency"):
            summary = f"{summary} Updated: {tbl['frequency']}.".strip()
        records.append(
            {
                "group": "treasury",
                "id": f"treasury/{name}",
                "title": _slug_title(str(tbl.get("title") or name)),
                "summary": summary,
                "publisher": "U.S. Department of the Treasury (Fiscal Data)",
                "modified": "",
                "years": "",
                "formats": ["json", "csv"],
                "join_keys": ["record_date"],
                "url": f"https://api.fiscaldata.treasury.gov/services/api/fiscal_service{path}" if path else None,
                "fields": fields,
                "raw_metadata": dict(tbl),
            }
        )

    return records


class ProviderCatalogAdapter:
    """Offline polymorphic adapter over active OpenDiscourse API provider catalogs."""

    kind = "provider_catalog"

    def list_cards(
        self,
        conn: ReadOnlyConnection | None,
        *,
        q: str = "",
        status: str = "",
        catalog: str = "",
        join_key: str = "",
        root: Path = ROOT,
    ) -> tuple[list[DatasetCard], list[str]]:
        if status and status != "published":
            return [], []
        terms = _tokens(q)
        cards: list[DatasetCard] = []
        for rec in _load_records(root):
            if catalog and rec["group"] != catalog:
                continue
            if join_key and join_key not in rec["join_keys"]:
                continue
            field_names = " ".join(f["name"] for f in rec["fields"])
            hay = f"{rec['group']} {rec['id']} {rec['title']} {rec['summary']} {rec['publisher']} {field_names}"
            if not _matches(hay, terms):
                continue
            summary = rec["summary"]
            if len(summary) > 220:
                summary = summary[:217].rstrip() + "..."
            cards.append(
                DatasetCard(
                    uid=f"provider_catalog:{rec['id']}",
                    kind="provider_catalog",
                    id=rec["id"],
                    title=rec["title"],
                    summary=summary,
                    status="published",
                    status_label=rec.get("label", "provider catalog"),
                    source_group=rec["group"],
                    publisher=rec["publisher"],
                    modified=rec["modified"],
                    years=rec["years"],
                    formats=rec["formats"],
                    join_keys=rec["join_keys"],
                    tables=[],
                    field_count=len(rec["fields"]),
                    has_preview=False,
                    url=rec["url"],
                )
            )
        return cards, []

    def get_detail(
        self,
        conn: ReadOnlyConnection | None,
        dataset_id: str,
        *,
        root: Path = ROOT,
    ) -> dict[str, Any] | None:
        rec = next((r for r in _load_records(root) if r["id"] == dataset_id), None)
        if rec is None:
            return None
        return {
            "uid": f"provider_catalog:{rec['id']}",
            "kind": "provider_catalog",
            "id": rec["id"],
            "title": rec["title"],
            "summary": rec["summary"],
            "status": "published",
            "status_label": rec.get("label", "provider catalog"),
            "source_group": rec["group"],
            "publisher": rec["publisher"],
            "modified": rec["modified"],
            "years": rec["years"],
            "licence": "not recorded here; check the publisher's terms",
            "access": "official API / bulk download",
            "formats": rec["formats"],
            "join_keys": rec["join_keys"],
            "tables": [],
            "previewable_tables": [],
            "fields": rec["fields"],
            "guides": [],
            "load_state": None,
            "url": rec["url"],
            "file_urls": [rec["url"]] if rec["url"] else [],
            "raw_metadata": rec["raw_metadata"],
        }
