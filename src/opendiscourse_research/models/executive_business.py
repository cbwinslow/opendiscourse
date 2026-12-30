"""Nominations and treaties the President sends to the Senate, and what happened to amendments, as Congress.gov publishes them.

A nomination is known by its Congress, number and part ("PN79-5" is part 5 of number 79; part 0 is an undivided one). A treaty is
known by the Congress that received it, its number and a letter for a part. Nominees are names as printed, not joined to persons.
The amendments themselves are in ``core.bill_amendment`` whatever their source; the tables here hold their actions, cosponsors and texts.
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

NOMINATION = ("congress", "number", "part")
TREATY = ("congress_received", "number", "suffix")
AMENDMENT = ("amendment_congress", "amendment_type", "amendment_number")


def _key(names: tuple[str, ...]) -> list[Column]:
    return [Column(name, Text if name == "suffix" else Integer if name == "number" else SmallInteger, nullable=False) for name in names]


def _source() -> list[Column]:
    return [
        Column("source_updated_at", DateTime(timezone=True)),
        Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
        Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    ]


def _part(name: str, parent: str, key: tuple[str, ...], *columns: Column | Index) -> Table:
    """Lines of one record in published order; they go when the record is replaced."""
    return Table(
        name,
        SQLModel.metadata,
        *_key(key),
        Column("entry", Integer, nullable=False),
        *columns,
        PrimaryKeyConstraint(*key, "entry"),
        ForeignKeyConstraint(key, [f"core.{parent}.{column}" for column in key], ondelete="CASCADE"),
        schema="core",
    )


def _action() -> list[Column]:
    return [Column("action_date", Date), Column("action_code", Text), Column("action_type", Text), Column("text", Text), Column("committee_codes", ARRAY(Text))]


def _committee() -> list[Column]:
    return [
        Column("committee_code", Text), Column("committee_name", Text), Column("committee_type", Text), Column("chamber", Text),
        Column("activity", Text), Column("activity_at", DateTime(timezone=True)),
    ]


core_nomination = Table(
    "nomination",
    SQLModel.metadata,
    *_key(NOMINATION),
    Column("citation", Text, nullable=False),
    Column("description", Text),
    Column("organization", Text),
    Column("received_date", Date),
    Column("authority_date", Date),
    Column("executive_calendar_number", Text),
    Column("is_civilian", Boolean, nullable=False),
    Column("is_military", Boolean, nullable=False),
    Column("is_privileged", Boolean, nullable=False),
    Column("is_list", Boolean, nullable=False),
    Column("latest_action_date", Date),
    Column("latest_action_text", Text),
    *_source(),
    PrimaryKeyConstraint(*NOMINATION),
    UniqueConstraint("congress", "citation"),
    schema="core",
)
core_nomination_position = _part(
    "nomination_position", "nomination", NOMINATION,
    Column("position_title", Text), Column("organization", Text), Column("division", Text), Column("intro_text", Text), Column("nominee_count", Integer),
)
core_nominee = _part(
    "nominee", "nomination", NOMINATION,
    Column("position_entry", Integer, nullable=False), Column("ordinal", Integer), Column("prefix", Text), Column("first_name", Text), Column("middle_name", Text),
    Column("last_name", Text), Column("suffix", Text), Column("state", Text), Column("effective_date", Date), Column("predecessor_name", Text),
    Column("corps_code", Text), Index("nominee_last_name_idx", "last_name"),
)
core_nomination_action = _part("nomination_action", "nomination", NOMINATION, *_action())
core_nomination_committee = _part("nomination_committee", "nomination", NOMINATION, *_committee())
core_nomination_hearing = _part(
    "nomination_hearing", "nomination", NOMINATION,
    Column("chamber", Text), Column("citation", Text), Column("hearing_number", Integer), Column("part_number", Text), Column("hearing_date", Date),
    Column("jacket_number", Integer),
)

core_treaty = Table(
    "treaty",
    SQLModel.metadata,
    *_key(TREATY),
    Column("congress_considered", SmallInteger),
    Column("topic", Text),
    Column("transmitted_date", Date),
    Column("in_force_date", Date),
    Column("resolution_text", Text),
    Column("old_number", Text),
    Column("old_number_display", Text),
    Column("countries", ARRAY(Text), nullable=False),
    Column("index_terms", ARRAY(Text), nullable=False),
    Column("related_documents", ARRAY(Text), nullable=False),
    *_source(),
    PrimaryKeyConstraint(*TREATY),
    schema="core",
)
core_treaty_title = _part("treaty_title", "treaty", TREATY, Column("title_type", Text), Column("title", Text))
core_treaty_action = _part("treaty_action", "treaty", TREATY, *_action())
core_treaty_committee = _part("treaty_committee", "treaty", TREATY, *_committee())



def _amendment_part(name: str, *columns: Column | Index) -> Table:
    """Lines about one amendment. ``core.bill_amendment`` has no unique key over the three columns, so nothing points at it."""
    return Table(
        name,
        SQLModel.metadata,
        Column("amendment_congress", Integer, nullable=False),
        Column("amendment_type", Text, nullable=False),
        Column("amendment_number", Text, nullable=False),
        Column("entry", Integer, nullable=False),
        *columns,
        Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
        PrimaryKeyConstraint(*AMENDMENT, "entry"),
        schema="core",
    )


#: ``vote_*`` name the roll call that decided the action, where one did.
core_amendment_action = _amendment_part(
    "amendment_action",
    Column("action_date", Date), Column("action_time", Text), Column("action_code", Text), Column("action_type", Text), Column("text", Text),
    Column("committee_codes", ARRAY(Text)), Column("vote_chamber", Text), Column("vote_congress", SmallInteger), Column("vote_session", SmallInteger), Column("vote_roll", Integer), Column("vote_at", DateTime(timezone=True)),
    Index("amendment_action_vote_idx", "vote_congress", "vote_chamber", "vote_session", "vote_roll", postgresql_where=text("vote_roll IS NOT NULL")),
)
core_amendment_cosponsor = _amendment_part(
    "amendment_cosponsor",
    Column("bioguide_id", Text), Column("name", Text), Column("party", Text), Column("state", Text), Column("district", SmallInteger), Column("sponsored_on", Date),
    Column("is_original", Boolean), Column("withdrawn_on", Date), Index("amendment_cosponsor_bioguide_idx", "bioguide_id"),
)
core_amendment_text = _amendment_part("amendment_text", Column("version_type", Text), Column("published_at", DateTime(timezone=True)), Column("format", Text), Column("url", Text))

#: The first Congress whose amendments Congress.gov links to a page.
WORDS_FROM = 104
#: ``words`` is empty where the linked page and that day's issue were searched without finding them.
core_amendment_words = Table(
    "amendment_words",
    SQLModel.metadata,
    Column("amendment_congress", Integer, nullable=False),
    Column("amendment_type", Text, nullable=False),
    Column("amendment_number", Text, nullable=False),
    Column("entry", Integer, nullable=False),
    Column("page_key", Text, nullable=False),
    Column("on_linked_page", Boolean, nullable=False),
    Column("layout", Text),
    Column("shared_with", SmallInteger),
    Column("doubtful", Boolean),
    Column("words", Text),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    PrimaryKeyConstraint(*AMENDMENT, "entry"),
    CheckConstraint("(words IS NULL) = (layout IS NULL) AND (words IS NULL) = (doubtful IS NULL) AND (words IS NULL) = (source_artifact_id IS NULL)", name="amendment_words_source"),
    Index("amendment_words_page_idx", "page_key"),
    schema="core",
)

TABLES = (
    core_nomination, core_nomination_position, core_nominee, core_nomination_action, core_nomination_committee, core_nomination_hearing,
    core_treaty, core_treaty_title, core_treaty_action, core_treaty_committee, core_amendment_action, core_amendment_cosponsor, core_amendment_text, core_amendment_words,
)
