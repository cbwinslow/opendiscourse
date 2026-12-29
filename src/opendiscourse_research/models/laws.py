"""Laws as passed: the Statutes at Large since 1789 and the laws of recent Congresses, in documents, pieces and the references they make."""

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

core_law_file = Table(
    "law_file", SQLModel.metadata,
    Column("file", Text, primary_key=True), Column("volume", SmallInteger), Column("congress", SmallInteger), Column("documents", Integer, nullable=False),
    Column("characters", Integer, nullable=False), Column("characters_kept", Integer, nullable=False), Column("left_out", JSONB, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")), schema="core")
#: ``kind``: law, resolution, presidential, preface, backMatter or other. ``law_number`` is Congress-number, as in ``core.bill_law``.
core_law_document = Table(
    "law_document", SQLModel.metadata,
    Column("file", Text, ForeignKey("core.law_file.file", ondelete="CASCADE"), nullable=False), Column("document", Integer, nullable=False), Column("member", Text),
    Column("kind", Text, nullable=False), Column("law_type", Text), Column("law_number", Text), Column("printed_number", Text), Column("congress", SmallInteger), Column("session", Text),
    Column("title", Text), Column("citation", Text), Column("page", Text), Column("document_date", Date), Column("date_printed", Text), Column("meta", JSONB, nullable=False),
    PrimaryKeyConstraint("file", "document"), Index("law_document_number_idx", "law_number", "law_type"), Index("law_document_citation_idx", "citation"), Index("law_document_date_idx", "document_date"), schema="core")
core_law_piece = Table(
    "law_piece", SQLModel.metadata,
    Column("file", Text, nullable=False), Column("document", Integer, nullable=False), Column("piece", Integer, nullable=False), Column("kind", Text, nullable=False),
    Column("number", Text), Column("heading", Text), Column("page", Text), Column("body", Text), Column("margin_notes", Text),
    PrimaryKeyConstraint("file", "document", "piece"), ForeignKeyConstraint(("file", "document"), ("core.law_document.file", "core.law_document.document"), ondelete="CASCADE"), schema="core")
#: ``target`` is the publisher's address, such as ``/us/usc/t42/s1395`` or ``/us/bill/98/s/884``.
core_law_reference = Table(
    "law_reference", SQLModel.metadata,
    Column("file", Text, nullable=False), Column("document", Integer, nullable=False), Column("piece", Integer, nullable=False), Column("entry", Integer, nullable=False),
    Column("target", Text), Column("printed", Text), Column("in_margin", Boolean, nullable=False), PrimaryKeyConstraint("file", "document", "piece", "entry"),
    ForeignKeyConstraint(("file", "document", "piece"), ("core.law_piece.file", "core.law_piece.document", "core.law_piece.piece"), ondelete="CASCADE"),
    Index("law_reference_target_idx", text("target text_pattern_ops")), schema="core")

TABLES = (core_law_file, core_law_document, core_law_piece, core_law_reference)
