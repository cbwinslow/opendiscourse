"""Records of the OpenStates copy that have no table of their own elsewhere, stored as published with the publisher's numbers.

Each record is kept once, also after the publisher stops printing it. ``first_month`` and ``last_month`` are the first and last monthly file that
held it, ``still_published`` says that the newest file does. A record keeps the values of ``last_month``;
``former_person_ocd_ids`` are the numbers that earlier files print for its person, newest first. ``person_id`` is empty when we hold no such
person, or when the publisher joined two people whom we keep apart (``ingest.identity_conflict``); nobody is matched by name.
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel


def _of_person(name: str, *columns: Column) -> Table:
    return Table(
        f"openstates_{name}",
        SQLModel.metadata,
        Column("openstates_id", Text, primary_key=True),
        Column("person_ocd_id", Text),
        Column("former_person_ocd_ids", ARRAY(Text), nullable=False, server_default=text("'{}'")),
        Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id")),
        *columns,
        Column("first_month", Text, nullable=False),
        Column("last_month", Text, nullable=False),
        Column("still_published", Boolean, nullable=False),
        Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
        Index(f"openstates_{name}_person_idx", "person_id"),
        Index(f"openstates_{name}_ocd_idx", "person_ocd_id"),
        schema="core",
    )


#: A seat, office, party or committee of a person. ``*_printed`` holds a date that is not a full day, such as 2027-11.
core_openstates_membership = _of_person(
    "membership",
    Column("person_name", Text),
    Column("organization_ocd_id", Text, nullable=False),
    Column("organization_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.organization.organization_id")),
    Column("organization_name", Text),
    Column("organization_type", Text),
    Column("jurisdiction_ocd_id", Text),
    Column("post_ocd_id", Text),
    Column("post_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.post.post_id")),
    Column("post_label", Text),
    Column("post_role", Text),
    Column("division_ocd_id", Text),
    Column("role", Text),
    Column("start_date", Date),
    Column("end_date", Date),
    Column("start_printed", Text),
    Column("end_printed", Text),
    Column("extras", JSONB),
    Column("publisher_created_at", DateTime(timezone=True)),
    Column("publisher_updated_at", DateTime(timezone=True)),
)
Index("openstates_membership_organization_idx", core_openstates_membership.c.organization_id)
Index("openstates_membership_post_idx", core_openstates_membership.c.post_id)

#: Every other name of a person.
core_openstates_person_name = _of_person(
    "person_name",
    Column("name", Text, nullable=False),
    Column("note", Text),
    Column("start_date", Date),
    Column("end_date", Date),
    Column("start_printed", Text),
    Column("end_printed", Text),
)
#: Web pages of a person, and the pages the publisher read about them.
core_openstates_person_link = _of_person("person_link", Column("url", Text, nullable=False), Column("note", Text))
core_openstates_person_source = _of_person("person_source", Column("url", Text, nullable=False), Column("note", Text))
#: Public contact addresses: capitol, district, ...
core_openstates_person_office = _of_person(
    "person_office", Column("classification", Text), Column("name", Text), Column("address", Text), Column("voice", Text), Column("fax", Text)
)
