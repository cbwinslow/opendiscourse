"""The Code of Federal Regulations as printed each year: which text stood under which number in which edition.

Most text stays the same from year to year, so each distinct text is stored once in ``core.cfr_text`` and an edition points to it.
A section whose ``text_id`` differs between two editions was changed between them.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

VOLUME = ("edition", "cfr_title", "volume")

core_cfr_text = Table(
    "cfr_text", SQLModel.metadata,
    Column("text_id", BigInteger, Identity(always=True), primary_key=True), Column("sha256", LargeBinary, nullable=False), Column("body", Text, nullable=False),
    UniqueConstraint("sha256", name="cfr_text_sha256_key"), schema="core")
core_cfr_volume = Table(
    "cfr_volume", SQLModel.metadata,
    *(Column(name, SmallInteger, nullable=False) for name in VOLUME),
    Column("revised", Text), Column("amended", Text), Column("units", Integer, nullable=False), Column("characters", Integer, nullable=False), Column("characters_kept", Integer, nullable=False),
    Column("left_out", JSONB, nullable=False), Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")), PrimaryKeyConstraint(*VOLUME), schema="core")
#: ``kind``: section, appendix, part, subpart, group, chapter, subchapter, subtitle, document (Title 3) or other.
core_cfr_unit = Table(
    "cfr_unit", SQLModel.metadata,
    *(Column(name, SmallInteger, nullable=False) for name in VOLUME), Column("entry", Integer, nullable=False),
    Column("kind", Text, nullable=False), Column("cfr_part", Text), Column("number", Text), Column("heading", Text), Column("authority", Text), Column("source_note", Text),
    Column("reserved", Boolean, nullable=False), Column("text_id", BigInteger, ForeignKey("core.cfr_text.text_id")),
    PrimaryKeyConstraint(*VOLUME, "entry"), ForeignKeyConstraint(VOLUME, [f"core.cfr_volume.{name}" for name in VOLUME], ondelete="CASCADE"),
    Index("cfr_unit_part_idx", "cfr_title", "cfr_part", "edition"), Index("cfr_unit_number_idx", "cfr_title", "number", "edition"), Index("cfr_unit_text_idx", "text_id"), schema="core")

TABLES = (core_cfr_text, core_cfr_volume, core_cfr_unit)
