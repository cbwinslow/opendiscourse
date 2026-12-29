"""Documents of the Federal Register as federalregister.gov describes them: rules, proposed rules, notices and presidential documents.

A document is known by its number and its publication date, because a few numbers were used on two dates. Agencies are the publisher's
own list. Presidents and signers are not matched to persons.
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

DOCUMENT = ("publication_date", "document_number")


def _evidence() -> list[Column]:
    return [
        Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
        Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    ]


def _lines(name: str, *columns: Column | Index) -> Table:
    """Lines under a document in published order; they go when the document is replaced."""
    return Table(
        name, SQLModel.metadata, Column("publication_date", Date, nullable=False), Column("document_number", Text, nullable=False), Column("entry", SmallInteger, nullable=False), *columns,
        PrimaryKeyConstraint(*DOCUMENT, "entry"),
        ForeignKeyConstraint(DOCUMENT, [f"core.federal_register_document.{name}" for name in DOCUMENT], ondelete="CASCADE"), schema="core")


core_federal_register_agency = Table(
    "federal_register_agency", SQLModel.metadata,
    Column("agency_id", Integer, primary_key=True, autoincrement=False), Column("name", Text, nullable=False), Column("short_name", Text), Column("slug", Text), Column("parent_id", Integer),
    Column("description", Text), Column("agency_url", Text), *_evidence(), schema="core")
core_federal_register_document = Table(
    "federal_register_document", SQLModel.metadata,
    Column("publication_date", Date, nullable=False), Column("document_number", Text, nullable=False),
    Column("document_type", Text), Column("subtype", Text), Column("title", Text), Column("abstract", Text), Column("action", Text), Column("dates", Text),
    Column("effective_on", Date), Column("comments_close_on", Date), Column("signing_date", Date),
    Column("citation", Text), Column("volume", SmallInteger), Column("start_page", Integer), Column("end_page", Integer), Column("page_length", Integer),
    Column("executive_order_number", Text), Column("proclamation_number", Text), Column("presidential_document_number", Text),
    Column("executive_order_notes", Text), Column("disposition_notes", Text), Column("significant", Boolean),
    Column("docket_ids", ARRAY(Text), nullable=False), Column("regulation_ids", ARRAY(Text), nullable=False), Column("topics", ARRAY(Text), nullable=False),
    Column("regulation_info", JSONB), Column("correction_of", Text), Column("corrections", ARRAY(Text), nullable=False),
    Column("toc_subject", Text), Column("toc_doc", Text), Column("not_received_for_publication", Boolean),
    Column("html_url", Text), Column("pdf_url", Text), Column("full_text_xml_url", Text), Column("raw_text_url", Text), Column("mods_url", Text), Column("comment_url", Text), Column("regulations_gov_url", Text),
    *_evidence(), PrimaryKeyConstraint(*DOCUMENT),
    Index("federal_register_document_number_idx", "document_number"), Index("federal_register_document_type_idx", "document_type", "publication_date"),
    Index("federal_register_document_order_idx", "executive_order_number", postgresql_where=text("executive_order_number IS NOT NULL")),
    Index("federal_register_document_regulation_idx", "regulation_ids", postgresql_using="gin"), Index("federal_register_document_docket_idx", "docket_ids", postgresql_using="gin"), schema="core")
#: ``agency_id`` is empty where the publisher prints a name it has not matched to its list.
core_federal_register_document_agency = _lines("federal_register_document_agency", Column("agency_id", Integer), Column("name", Text), Column("raw_name", Text), Index("federal_register_document_agency_idx", "agency_id"))
core_federal_register_document_cfr = _lines("federal_register_document_cfr", Column("cfr_title", SmallInteger), Column("cfr_part", Text), Column("cfr_chapter", Text), Index("federal_register_document_cfr_idx", "cfr_title", "cfr_part"))

TABLES = (core_federal_register_agency, core_federal_register_document, core_federal_register_document_agency, core_federal_register_document_cfr)
