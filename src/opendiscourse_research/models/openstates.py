"""Records of the OpenStates copy that have no table of their own elsewhere, stored as published with the publisher's numbers.

Each record is kept once, also after the publisher stops printing it. ``first_month`` and ``last_month`` are the first and last monthly file that
held it, ``still_published`` says that the newest file does. A record keeps the values of ``last_month``;
``person_by_month`` is the number of the person in each file that prints one. ``person_id`` is empty when we hold no such
person, or when the publisher joined two people whom we keep apart (``ingest.identity_conflict``); nobody is matched by name.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Table,
    Text,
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
        Column("person_by_month", JSONB, nullable=False),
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


def _kept(name: str, key: str, *columns: Column | Index, key_type: Any = None) -> Table:
    """A large table: ``first_month`` is the first monthly file with the row, ``gone_month`` the first one without it."""
    return Table(
        f"openstates_{name}", SQLModel.metadata, Column(key, key_type or PostgreSQLUUID(as_uuid=True), primary_key=True), *columns,
        Column("first_month", Text, nullable=False), Column("gone_month", Text), schema="core")


def _uuid(name: str, nullable: bool = True) -> Column:
    return Column(name, PostgreSQLUUID(as_uuid=True), nullable=nullable)


openstates_vote_event = _kept(
    "vote_event", "vote_event_id",
    Column("identifier", Text), Column("motion_text", Text), Column("motion_classification", ARRAY(Text)), Column("start_printed", Text), Column("result", Text),
    _uuid("bill_number"), _uuid("bill_action_number"), _uuid("session_number"), Column("organization_ocd_id", Text, nullable=False), Column("position", Integer),
    Column("dedupe_key", Text), Column("extras", JSONB), Column("publisher_created_at", DateTime(timezone=True)), Column("publisher_updated_at", DateTime(timezone=True)),
    Column("roll_call_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.roll_call.roll_call_id", ondelete="SET NULL")),
    Index("openstates_vote_event_roll_call_idx", "roll_call_id"), Index("openstates_vote_event_bill_idx", "bill_number"),
)
# No foreign key to the event: it would be checked for each of 54 million rows. The check openstates-votes-complete looks for votes without one.
openstates_vote = _kept(
    "vote", "openstates_id",
    _uuid("vote_event_id", False), _uuid("voter_number"), _uuid("former_voter_number"), Column("former_month", Text), Column("voter_name", Text, nullable=False),
    Column("option", Text, nullable=False), Column("note", Text),
    Index("openstates_vote_event_idx", "vote_event_id"), Index("openstates_vote_voter_idx", "voter_number"),
)
openstates_vote_count = _kept(
    "vote_count", "openstates_id", _uuid("vote_event_id", False), Column("option", Text, nullable=False), Column("value", Integer, nullable=False),
    Index("openstates_vote_count_event_idx", "vote_event_id"),
)
openstates_vote_source = _kept(
    "vote_source", "openstates_id", _uuid("vote_event_id", False), Column("url", Text, nullable=False), Column("note", Text),
    Index("openstates_vote_source_event_idx", "vote_event_id"),
)


# Details of bills. ``bill_number`` is that of ``core.openstates_bill``.
openstates_bill_abstract = _kept(
    "bill_abstract", "openstates_id", _uuid("bill_number", False), Column("abstract", Text, nullable=False), Column("note", Text),
    Index("openstates_bill_abstract_parent_idx", "bill_number"),
)
openstates_bill_identifier = _kept(
    "bill_identifier", "openstates_id", _uuid("bill_number", False), Column("identifier", Text, nullable=False),
    Index("openstates_bill_identifier_parent_idx", "bill_number"),
)
openstates_bill_source = _kept(
    "bill_source", "openstates_id", _uuid("bill_number", False), Column("url", Text, nullable=False), Column("note", Text),
    Index("openstates_bill_source_parent_idx", "bill_number"),
)
openstates_bill_title = _kept(
    "bill_title", "openstates_id", _uuid("bill_number", False), Column("title", Text, nullable=False), Column("note", Text),
    Index("openstates_bill_title_parent_idx", "bill_number"),
)
openstates_bill_version = _kept(
    "bill_version", "openstates_id", _uuid("bill_number", False), Column("note", Text), Column("date_printed", Text), Column("classification", Text), Column("extras", JSONB),
    Index("openstates_bill_version_parent_idx", "bill_number"),
)
openstates_bill_version_link = _kept(
    "bill_version_link", "openstates_id", _uuid("version_number", False), Column("media_type", Text), Column("url", Text, nullable=False),
    Index("openstates_bill_version_link_parent_idx", "version_number"),
)
openstates_bill_document_link = _kept(
    "bill_document_link", "openstates_id", _uuid("document_number", False), Column("media_type", Text), Column("url", Text, nullable=False),
    Index("openstates_bill_document_link_parent_idx", "document_number"),
)
openstates_bill_relation = _kept(
    "bill_relation", "openstates_id", _uuid("bill_number", False), Column("identifier", Text, nullable=False), Column("legislative_session", Text, nullable=False), Column("relation_type", Text, nullable=False), _uuid("related_bill_number"),
    Index("openstates_bill_relation_parent_idx", "bill_number"),
)
openstates_bill_action_entity = _kept(
    "bill_action_entity", "openstates_id", _uuid("action_number", False), Column("name", Text, nullable=False), Column("entity_type", Text), Column("organization_ocd_id", Text), _uuid("person_number"),
    Index("openstates_bill_action_entity_parent_idx", "action_number"),
)

# The wording of one version of each bill. ``version_link_number`` is that of ``core.openstates_bill_version_link``.
openstates_bill_text = _kept(
    "bill_text", "text_number", _uuid("bill_number"), _uuid("version_link_number"), Column("titles", Text), Column("body", Text),
    Column("is_error", Boolean, nullable=False), Column("publisher_created_at", DateTime(timezone=True)),
    Index("openstates_bill_text_parent_idx", "bill_number"), key_type=Integer,
)

# Hearings and other events. ``event_number`` is the UUID in the publisher's ``ocd-event/`` number.
openstates_event = _kept(
    "event", "event_number", Column("jurisdiction_ocd_id", Text, nullable=False), Column("name", Text, nullable=False), Column("description", Text), Column("classification", Text), Column("start_printed", Text, nullable=False), Column("end_printed", Text), Column("all_day", Boolean, nullable=False), Column("status", Text), Column("deleted", Boolean, nullable=False), _uuid("location_number"), Column("dedupe_key", Text), Column("upstream_id", Text), Column("links", JSONB), Column("sources", JSONB), Column("extras", JSONB), Column("publisher_created_at", DateTime(timezone=True)), Column("publisher_updated_at", DateTime(timezone=True)),
    Index("openstates_event_parent_idx", "jurisdiction_ocd_id"),
)
openstates_event_location = _kept(
    "event_location", "openstates_id", Column("jurisdiction_ocd_id", Text, nullable=False), Column("name", Text), Column("url", Text), Column("coordinates_printed", Text),
    Index("openstates_event_location_parent_idx", "jurisdiction_ocd_id"),
)
openstates_event_agenda_item = _kept(
    "event_agenda_item", "openstates_id", _uuid("event_number", False), Column("position", Integer, nullable=False), Column("description", Text), Column("classification", ARRAY(Text)), Column("subjects", ARRAY(Text)), Column("notes", ARRAY(Text)), Column("extras", JSONB),
    Index("openstates_event_agenda_item_parent_idx", "event_number"),
)
openstates_event_agenda_media = _kept(
    "event_agenda_media", "openstates_id", _uuid("agenda_item_number", False), Column("offset_seconds", Integer), Column("note", Text), Column("date_printed", Text), Column("classification", Text), Column("links", JSONB),
    Index("openstates_event_agenda_media_parent_idx", "agenda_item_number"),
)
openstates_event_document = _kept(
    "event_document", "openstates_id", _uuid("event_number", False), Column("note", Text), Column("date_printed", Text), Column("classification", Text), Column("links", JSONB),
    Index("openstates_event_document_parent_idx", "event_number"),
)
openstates_event_media = _kept(
    "event_media", "openstates_id", _uuid("event_number", False), Column("offset_seconds", Integer), Column("note", Text), Column("date_printed", Text), Column("classification", Text), Column("links", JSONB),
    Index("openstates_event_media_parent_idx", "event_number"),
)
openstates_event_participant = _kept(
    "event_participant", "openstates_id", _uuid("event_number", False), Column("name", Text, nullable=False), Column("entity_type", Text), Column("note", Text), Column("organization_ocd_id", Text), _uuid("person_number"),
    Index("openstates_event_participant_parent_idx", "event_number"),
)
openstates_event_agenda_entity = _kept(
    "event_agenda_entity", "openstates_id", _uuid("agenda_item_number", False), Column("name", Text, nullable=False), Column("entity_type", Text), Column("note", Text), _uuid("bill_number"), Column("organization_ocd_id", Text), _uuid("person_number"), _uuid("vote_event_number"),
    Index("openstates_event_agenda_entity_parent_idx", "agenda_item_number"),
    Index("openstates_event_agenda_entity_bill_idx", "bill_number"),
)

# Bills as published, with every field and in every kept month. ``bill_id`` is our bill: one of ours can have two published numbers.
openstates_session = _kept(
    "session", "session_number", Column("jurisdiction_ocd_id", Text, nullable=False), Column("identifier", Text, nullable=False), Column("name", Text, nullable=False), Column("classification", Text), Column("start_printed", Text), Column("end_printed", Text), Column("active", Boolean, nullable=False),
    Index("openstates_session_jurisdiction_idx", "jurisdiction_ocd_id"),
)
openstates_bill = _kept(
    "bill", "bill_number", _uuid("session_number", False), Column("identifier", Text, nullable=False), Column("title", Text, nullable=False), Column("classification", ARRAY(Text)), Column("subjects", ARRAY(Text)), Column("from_organization_ocd_id", Text), Column("first_action_printed", Text), Column("latest_action_printed", Text), Column("latest_action_description", Text), Column("latest_passage_printed", Text), Column("citations", JSONB), Column("extras", JSONB), Column("publisher_created_at", DateTime(timezone=True)), Column("publisher_updated_at", DateTime(timezone=True)), Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id", ondelete="SET NULL")),
    Index("openstates_bill_session_idx", "session_number"),
    Index("openstates_bill_bill_idx", "bill_id"),
)
openstates_bill_action = _kept(
    "bill_action", "openstates_id", _uuid("bill_number", False), Column("position", Integer, nullable=False), Column("date_printed", Text), Column("description", Text, nullable=False), Column("classification", ARRAY(Text)), Column("organization_ocd_id", Text, nullable=False),
    Index("openstates_bill_action_parent_idx", "bill_number"),
)
openstates_bill_sponsorship = _kept(
    "bill_sponsorship", "openstates_id", _uuid("bill_number", False), Column("name", Text, nullable=False), Column("entity_type", Text), Column("is_primary", Boolean, nullable=False), Column("classification", Text), Column("organization_ocd_id", Text), _uuid("person_number"),
    Index("openstates_bill_sponsorship_parent_idx", "bill_number"),
    Index("openstates_bill_sponsorship_person_idx", "person_number"),
)
openstates_bill_document = _kept(
    "bill_document", "openstates_id", _uuid("bill_number", False), Column("note", Text), Column("date_printed", Text), Column("classification", Text), Column("extras", JSONB),
    Index("openstates_bill_document_parent_idx", "bill_number"),
)

# Who and where, as published: legislatures and councils, districts, chambers and committees, seats, people and their numbers elsewhere.
openstates_jurisdiction = _kept(
    "jurisdiction", "jurisdiction_ocd_id", Column("name", Text, nullable=False), Column("url", Text), Column("classification", Text), Column("division_ocd_id", Text), Column("latest_bill_update", DateTime(timezone=True)), Column("latest_people_update", DateTime(timezone=True)), Column("extras", JSONB), Column("publisher_created_at", DateTime(timezone=True)), Column("publisher_updated_at", DateTime(timezone=True)),
    key_type=Text(),
)
openstates_division = _kept(
    "division", "division_ocd_id", Column("name", Text, nullable=False), Column("country", Text), Column("subtype1", Text), Column("subid1", Text), Column("subtype2", Text), Column("subid2", Text), Column("subtype3", Text), Column("subid3", Text), Column("subtype4", Text), Column("subid4", Text), Column("subtype5", Text), Column("subid5", Text), Column("subtype6", Text), Column("subid6", Text), Column("subtype7", Text), Column("subid7", Text), Column("redirect_ocd_id", Text),
    key_type=Text(),
)
openstates_organization = _kept(
    "organization", "organization_ocd_id", Column("name", Text, nullable=False), Column("classification", Text), Column("jurisdiction_ocd_id", Text), Column("parent_ocd_id", Text), Column("links", JSONB), Column("sources", JSONB), Column("other_names", JSONB), Column("extras", JSONB), Column("publisher_created_at", DateTime(timezone=True)), Column("publisher_updated_at", DateTime(timezone=True)),
    Index("openstates_organization_jurisdiction_idx", "jurisdiction_ocd_id"),
    Index("openstates_organization_parent_idx", "parent_ocd_id"),
    key_type=Text(),
)
openstates_post = _kept(
    "post", "post_ocd_id", Column("label", Text), Column("role", Text), Column("division_ocd_id", Text), Column("organization_ocd_id", Text, nullable=False), Column("maximum_memberships", Integer), Column("extras", JSONB), Column("publisher_created_at", DateTime(timezone=True)), Column("publisher_updated_at", DateTime(timezone=True)),
    Index("openstates_post_organization_idx", "organization_ocd_id"),
    Index("openstates_post_division_idx", "division_ocd_id"),
    key_type=Text(),
)
openstates_person = _kept(
    "person", "person_number", Column("name", Text, nullable=False), Column("family_name", Text), Column("given_name", Text), Column("image", Text), Column("gender", Text), Column("biography", Text), Column("birth_printed", Text), Column("death_printed", Text), Column("primary_party", Text), Column("current_jurisdiction_ocd_id", Text), Column("role_now", JSONB), Column("email", Text), Column("extras", JSONB), Column("publisher_created_at", DateTime(timezone=True)), Column("publisher_updated_at", DateTime(timezone=True)),
    Index("openstates_person_jurisdiction_idx", "current_jurisdiction_ocd_id"),
)
openstates_person_identifier = _kept(
    "person_identifier", "openstates_id", _uuid("person_number", False), Column("identifier", Text, nullable=False), Column("scheme", Text, nullable=False),
    Index("openstates_person_identifier_person_idx", "person_number"),
    Index("openstates_person_identifier_scheme_idx", "scheme", "identifier"),
)
