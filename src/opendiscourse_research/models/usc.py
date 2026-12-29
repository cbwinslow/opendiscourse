"""The U.S. Code: what the law says now, after each recent law, and in every yearly edition since 1994.

Most text stays the same between editions, so each distinct text is stored once in ``core.usc_text`` and the editions point to it.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    LargeBinary,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

core_usc_text = Table(
    "usc_text", SQLModel.metadata,
    Column("text_id", BigInteger, Identity(always=True), primary_key=True), Column("sha256", LargeBinary, nullable=False), Column("body", Text, nullable=False),
    UniqueConstraint("sha256", name="usc_text_sha256_key"), schema="core")
core_usc_text_reference = Table(
    "usc_text_reference", SQLModel.metadata,
    Column("text_id", BigInteger, ForeignKey("core.usc_text.text_id", ondelete="CASCADE"), nullable=False), Column("entry", Integer, nullable=False),
    Column("target", Text, nullable=False), Column("printed", Text), PrimaryKeyConstraint("text_id", "entry"),
    Index("usc_text_reference_target_idx", "target", postgresql_ops={"target": "text_pattern_ops"}), schema="core")
#: ``edition`` is a year, or the last law of a release such as ``119-154``. ``files_listed`` counts the files of text the publisher has (titles and appendices), ``only_pdf`` names those without text.
core_usc_edition = Table(
    "usc_edition", SQLModel.metadata,
    Column("edition", Text, primary_key=True), Column("kind", Text, nullable=False), Column("as_of", Date), Column("congress", SmallInteger), Column("files_listed", SmallInteger, nullable=False),
    Column("only_pdf", ARRAY(Text), nullable=False), CheckConstraint("kind IN ('annual', 'release')", name="usc_edition_kind_check"), schema="core")
core_usc_file = Table(
    "usc_file", SQLModel.metadata,
    Column("edition", Text, ForeignKey("core.usc_edition.edition", ondelete="CASCADE"), nullable=False), Column("file", Text, nullable=False), Column("current_through", Date),
    Column("units", Integer, nullable=False), Column("characters", Integer, nullable=False), Column("characters_kept", Integer, nullable=False), Column("left_out", JSONB, nullable=False),
    Column("meta", JSONB, nullable=False), Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")), PrimaryKeyConstraint("edition", "file"), schema="core")
#: ``parent`` is the entry of the unit around it in the same file. ``status`` is empty for a unit in force.
core_usc_unit = Table(
    "usc_unit", SQLModel.metadata,
    Column("edition", Text, nullable=False), Column("file", Text, nullable=False), Column("entry", Integer, nullable=False), Column("title", Text, nullable=False), Column("kind", Text, nullable=False),
    Column("number", Text), Column("identifier", Text), Column("heading", Text), Column("parent", Integer), Column("status", Text),
    Column("text_id", BigInteger, ForeignKey("core.usc_text.text_id")), Column("credit_id", BigInteger, ForeignKey("core.usc_text.text_id")),
    PrimaryKeyConstraint("edition", "file", "entry"), ForeignKeyConstraint(("edition", "file"), ["core.usc_file.edition", "core.usc_file.file"], ondelete="CASCADE"),
    Index("usc_unit_identifier_idx", "identifier", "edition"), Index("usc_unit_number_idx", "title", "number", "edition"), Index("usc_unit_text_idx", "text_id"),
    Index("usc_unit_credit_idx", "credit_id"), schema="core")
core_usc_note = Table(
    "usc_note", SQLModel.metadata,
    Column("edition", Text, nullable=False), Column("file", Text, nullable=False), Column("entry", Integer, nullable=False), Column("note", Integer, nullable=False), Column("topic", Text),
    Column("heading", Text), Column("text_id", BigInteger, ForeignKey("core.usc_text.text_id")),
    PrimaryKeyConstraint("edition", "file", "entry", "note"), ForeignKeyConstraint(("edition", "file", "entry"), [f"core.usc_unit.{name}" for name in ("edition", "file", "entry")], ondelete="CASCADE"),
    Index("usc_note_text_idx", "text_id"), schema="core")

TABLES = (core_usc_text, core_usc_text_reference, core_usc_edition, core_usc_file, core_usc_unit, core_usc_note)
