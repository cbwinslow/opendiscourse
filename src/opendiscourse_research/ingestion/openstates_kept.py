"""Large tables of the OpenStates copy, stored row for row as published, from the monthly files we keep: people and bodies, votes, bills with their steps, sponsors and wording, and events.

``openstates_records`` reads the small tables about people. Here a month has tens of millions of rows of which few change, so a row names only the first
file that held it (``first_month``) and, once the publisher drops it, the first file without it (``gone_month``). A month that repeats the one before
writes nothing. A changed row takes the newest values; the older file keeps what was printed before.

A vote keeps the number of its voter and the last other number that an earlier file printed, with that file's month, so for a vote that is still published the order of loading does
not matter. Which person of ours that is, says the view ``core.openstates_vote_detail``.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from pathlib import Path
from typing import Any

from psycopg import sql

from ..db import connect
from ..feedback import spinner
from ..openstateslink import federal_bill_key
from ..openstatessnapshot import checksum
from ..repositories.artifacts import current_artifacts
from ..spans import span, traced
from .base import IngestionRun
from .openstates_promote import jurisdiction_code_from_ocd, parse_state_bill_identifier
from .openstates_records import SOURCE_ID, Reader, printed_rows, take


def _number(column: str, kind: str) -> str:
    """The UUID in a number such as ``ocd-vote/<uuid>``. Another kind of number is no UUID after the cut, and stops the load."""
    return f"substr(NULLIF(s.{column}, ''), {len(kind) + 6})::uuid"


def _text(column: str) -> str:
    return f"NULLIF(s.{column}, '')"


def _of_bill(**values: str) -> dict[str, str]:
    return {"openstates_id": "s.id::uuid", "bill_number": _number("bill_id", "bill"), **values}


def _web_copy(parent: str) -> dict[str, str]:
    return {"openstates_id": "s.id::uuid", parent.replace("_id", "_number"): f"s.{parent}::uuid", "media_type": _text("media_type"), "url": "s.url"}


#: Group -> table in core -> the published table and, for each column, the published value. The first column is the key.
KEPT: dict[str, dict[str, tuple[str, dict[str, str]]]] = {
    "votes": {
        "openstates_vote_event": ("opencivicdata_voteevent", {
            "vote_event_id": _number("id", "vote"), "identifier": _text("identifier"), "motion_text": _text("motion_text"),
            "motion_classification": "s.motion_classification::text[]", "start_printed": _text("start_date"), "result": _text("result"),
            "bill_number": _number("bill_id", "bill"), "bill_action_number": "s.bill_action_id::uuid", "session_number": "s.legislative_session_id::uuid",
            "organization_ocd_id": "s.organization_id", "position": 's."order"::integer', "dedupe_key": _text("dedupe_key"),
            "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)", "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz",
        }),
        "openstates_vote": ("opencivicdata_personvote", {
            "openstates_id": "s.id::uuid", "vote_event_id": _number("vote_event_id", "vote"), "voter_number": _number("voter_id", "person"),
            "voter_name": "s.voter_name", "option": "s.option", "note": _text("note"),
        }),
        "openstates_vote_count": ("opencivicdata_votecount", {
            "openstates_id": "s.id::uuid", "vote_event_id": _number("vote_event_id", "vote"), "option": "s.option", "value": "s.value::integer"}),
        "openstates_vote_source": ("opencivicdata_votesource", {
            "openstates_id": "s.id::uuid", "vote_event_id": _number("vote_event_id", "vote"), "url": "s.url", "note": _text("note")}),
    },
    "register": {
        "openstates_jurisdiction": ("opencivicdata_jurisdiction", {
            "jurisdiction_ocd_id": "s.id", "name": "s.name", "url": _text("url"), "classification": _text("classification"), "division_ocd_id": _text("division_id"), "latest_bill_update": "s.latest_bill_update::timestamptz", "latest_people_update": "s.latest_people_update::timestamptz", "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)", "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz"}),
        "openstates_division": ("opencivicdata_division", {
            "division_ocd_id": "s.id", "name": "s.name", "country": _text("country"), "subtype1": _text("subtype1"), "subid1": _text("subid1"), "subtype2": _text("subtype2"), "subid2": _text("subid2"), "subtype3": _text("subtype3"), "subid3": _text("subid3"), "subtype4": _text("subtype4"), "subid4": _text("subid4"), "subtype5": _text("subtype5"), "subid5": _text("subid5"), "subtype6": _text("subtype6"), "subid6": _text("subid6"), "subtype7": _text("subtype7"), "subid7": _text("subid7"), "redirect_ocd_id": _text("redirect_id")}),
        "openstates_organization": ("opencivicdata_organization", {
            "organization_ocd_id": "s.id", "name": "s.name", "classification": _text("classification"), "jurisdiction_ocd_id": _text("jurisdiction_id"), "parent_ocd_id": _text("parent_id"), "links": "NULLIF(s.links::jsonb, '[]'::jsonb)", "sources": "NULLIF(s.sources::jsonb, '[]'::jsonb)", "other_names": "NULLIF(s.other_names::jsonb, '[]'::jsonb)", "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)", "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz"}),
        "openstates_post": ("opencivicdata_post", {
            "post_ocd_id": "s.id", "label": _text("label"), "role": _text("role"), "division_ocd_id": _text("division_id"), "organization_ocd_id": "s.organization_id", "maximum_memberships": "s.maximum_memberships::integer", "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)", "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz"}),
        "openstates_person": ("opencivicdata_person", {
            "person_number": _number("id", "person"), "name": "s.name", "family_name": _text("family_name"), "given_name": _text("given_name"), "image": _text("image"), "gender": _text("gender"), "biography": _text("biography"), "birth_printed": _text("birth_date"), "death_printed": _text("death_date"), "primary_party": _text("primary_party"), "current_jurisdiction_ocd_id": _text("current_jurisdiction_id"), "role_now": "NULLIF(s.current_role::jsonb, '{}'::jsonb)", "email": _text("email"), "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)", "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz"}),
        "openstates_person_identifier": ("opencivicdata_personidentifier", {
            "openstates_id": "s.id::uuid", "person_number": _number("person_id", "person"), "identifier": "s.identifier", "scheme": "s.scheme"}),
    },
    "bill-records": {
        "openstates_session": ("opencivicdata_legislativesession", {
            "session_number": "s.id::uuid", "jurisdiction_ocd_id": "s.jurisdiction_id", "identifier": "s.identifier", "name": "s.name", "classification": _text("classification"),
            "start_printed": _text("start_date"), "end_printed": _text("end_date"), "active": "s.active::boolean"}),
        "openstates_bill": ("opencivicdata_bill", {
            "bill_number": _number("id", "bill"), "session_number": "s.legislative_session_id::uuid", "identifier": "s.identifier", "title": "s.title",
            "classification": "NULLIF(s.classification::text[], '{}')", "subjects": "NULLIF(s.subject::text[], '{}')", "from_organization_ocd_id": _text("from_organization_id"),
            "first_action_printed": _text("first_action_date"), "latest_action_printed": _text("latest_action_date"), "latest_action_description": _text("latest_action_description"),
            "latest_passage_printed": _text("latest_passage_date"), "citations": "NULLIF(s.citations::jsonb, '[]'::jsonb)", "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)",
            "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz"}),
        "openstates_bill_action": ("opencivicdata_billaction", _of_bill(
            position='s."order"::integer', date_printed=_text("date"), description="s.description", classification="NULLIF(s.classification::text[], '{}')", organization_ocd_id="s.organization_id")),
        "openstates_bill_sponsorship": ("opencivicdata_billsponsorship", _of_bill(
            name="s.name", entity_type=_text("entity_type"), is_primary='s."primary"::boolean', classification=_text("classification"),
            organization_ocd_id=_text("organization_id"), person_number=_number("person_id", "person"))),
        "openstates_bill_document": ("opencivicdata_billdocument", _of_bill(
            note=_text("note"), date_printed=_text("date"), classification=_text("classification"), extras="NULLIF(s.extras::jsonb, '{}'::jsonb)")),
    },
    "bills": {
        "openstates_bill_abstract": ("opencivicdata_billabstract", _of_bill(abstract="s.abstract", note=_text("note"))),
        "openstates_bill_identifier": ("opencivicdata_billidentifier", _of_bill(identifier="s.identifier")),
        "openstates_bill_source": ("opencivicdata_billsource", _of_bill(url="s.url", note=_text("note"))),
        "openstates_bill_title": ("opencivicdata_billtitle", _of_bill(title="s.title", note=_text("note"))),
        "openstates_bill_version": ("opencivicdata_billversion", _of_bill(
            note=_text("note"), date_printed=_text("date"), classification=_text("classification"), extras="NULLIF(s.extras::jsonb, '{}'::jsonb)")),
        "openstates_bill_version_link": ("opencivicdata_billversionlink", _web_copy("version_id")),
        "openstates_bill_document_link": ("opencivicdata_billdocumentlink", _web_copy("document_id")),
        "openstates_bill_relation": ("opencivicdata_relatedbill", _of_bill(
            identifier="s.identifier", legislative_session="s.legislative_session", relation_type="s.relation_type", related_bill_number=_number("related_bill_id", "bill"))),
        "openstates_bill_action_entity": ("opencivicdata_billactionrelatedentity", {
            "openstates_id": "s.id::uuid", "action_number": "s.action_id::uuid", "name": "s.name", "entity_type": _text("entity_type"),
            "organization_ocd_id": _text("organization_id"), "person_number": _number("person_id", "person")}),
    },
    "events": {
        "openstates_event": ("opencivicdata_event", {
            "event_number": _number("id", "event"), "jurisdiction_ocd_id": "s.jurisdiction_id", "name": "s.name", "description": _text("description"), "classification": _text("classification"), "start_printed": "s.start_date", "end_printed": _text("end_date"), "all_day": "s.all_day::boolean", "status": _text("status"), "deleted": "s.deleted::boolean", "location_number": "s.location_id::uuid", "dedupe_key": _text("dedupe_key"), "upstream_id": _text("upstream_id"), "links": "NULLIF(s.links::jsonb, '[]'::jsonb)", "sources": "NULLIF(s.sources::jsonb, '[]'::jsonb)", "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)", "publisher_created_at": "s.created_at::timestamptz", "publisher_updated_at": "s.updated_at::timestamptz"}),
        "openstates_event_location": ("opencivicdata_eventlocation", {
            "openstates_id": "s.id::uuid", "jurisdiction_ocd_id": "s.jurisdiction_id", "name": _text("name"), "url": _text("url"), "coordinates_printed": _text("coordinates")}),
        "openstates_event_agenda_item": ("opencivicdata_eventagendaitem", {
            "openstates_id": "s.id::uuid", "event_number": _number("event_id", "event"), "position": 's."order"::integer', "description": _text("description"), "classification": "NULLIF(s.classification::text[], '{}')", "subjects": "NULLIF(s.subjects::text[], '{}')", "notes": "NULLIF(s.notes::text[], '{}')", "extras": "NULLIF(s.extras::jsonb, '{}'::jsonb)"}),
        "openstates_event_agenda_media": ("opencivicdata_eventagendamedia", {
            "openstates_id": "s.id::uuid", "agenda_item_number": "s.agenda_item_id::uuid", "offset_seconds": 's."offset"::integer', "note": _text("note"), "date_printed": _text("date"), "classification": _text("classification"), "links": "NULLIF(s.links::jsonb, '[]'::jsonb)"}),
        "openstates_event_document": ("opencivicdata_eventdocument", {
            "openstates_id": "s.id::uuid", "event_number": _number("event_id", "event"), "note": _text("note"), "date_printed": _text("date"), "classification": _text("classification"), "links": "NULLIF(s.links::jsonb, '[]'::jsonb)"}),
        "openstates_event_media": ("opencivicdata_eventmedia", {
            "openstates_id": "s.id::uuid", "event_number": _number("event_id", "event"), "offset_seconds": 's."offset"::integer', "note": _text("note"), "date_printed": _text("date"), "classification": _text("classification"), "links": "NULLIF(s.links::jsonb, '[]'::jsonb)"}),
        "openstates_event_participant": ("opencivicdata_eventparticipant", {
            "openstates_id": "s.id::uuid", "event_number": _number("event_id", "event"), "name": "s.name", "entity_type": _text("entity_type"), "note": _text("note"), "organization_ocd_id": _text("organization_id"), "person_number": _number("person_id", "person")}),
        "openstates_event_agenda_entity": ("opencivicdata_eventrelatedentity", {
            "openstates_id": "s.id::uuid", "agenda_item_number": "s.agenda_item_id::uuid", "name": "s.name", "entity_type": _text("entity_type"), "note": _text("note"), "bill_number": _number("bill_id", "bill"), "organization_ocd_id": _text("organization_id"), "person_number": _number("person_id", "person"), "vote_event_number": _number("vote_event_id", "vote")}),
    },
    # One text per bill. The publisher's search index (``search_vector``) is not stored: it repeats these words and can be built from them.
    "bill-texts": {
        "openstates_bill_text": ("opencivicdata_searchablebill", {
            "text_number": "s.id::integer", "bill_number": _number("bill_id", "bill"), "version_link_number": "s.version_link_id::uuid", "titles": _text("all_titles"),
            "body": _text("raw_text"), "is_error": "s.is_error::boolean", "publisher_created_at": "s.created_at::timestamptz"}),
    },
}
#: The column of a table of which the last other value is kept too, as ``former_<column>`` with ``former_month``.
FORMER = {"openstates_vote": "voter_number"}


FEDERAL = "ocd-jurisdiction/country:us/government"
MANY = 1_000_000  # from this many written rows on, a table's indexes are dropped and built once at the end
FEW = 50_000  # below this many never, whatever the size of the table


def _rebuilds(written: int, held: int) -> bool:
    """Whether building the indexes once is quicker than changing them row by row: for many rows, or for one in fifty of the table.

    With little memory for the database each changed row costs several reads and writes all over the disk: some 300 rows a second were measured."""
    return written >= min(MANY, max(FEW, held // 50))


def _drop_indexes(cur: Any, target: str) -> list[dict[str, Any]]:
    """Drop the indexes of a table until ``_build_indexes``. Kept up to date row by row, in random order, they took hours for the votes.

    Both happen in one transaction: a failure brings the indexes back. Until it ends, others wait for this table."""
    table = f"core.{target}"
    indexes = cur.execute(
        "SELECT x.indexrelid::regclass::text AS name, pg_get_indexdef(x.indexrelid) AS made, c.conname, pg_get_constraintdef(c.oid) AS rule "
        "FROM pg_index x LEFT JOIN pg_constraint c ON c.conindid = x.indexrelid AND c.conrelid = x.indrelid WHERE x.indrelid = %s::regclass", (table,)).fetchall()
    for index in indexes:
        cur.execute(sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(sql.Identifier("core", target), sql.Identifier(index["conname"])) if index["conname"] else f"DROP INDEX {index['name']}")
    return indexes


def _build_indexes(cur: Any, target: str, indexes: list[dict[str, Any]]) -> None:
    """Build what ``_drop_indexes`` dropped."""
    cur.execute("SET LOCAL maintenance_work_mem = '1GB'")
    for index in indexes:
        cur.execute(sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} {}").format(sql.Identifier("core", target), sql.Identifier(index["conname"]), sql.SQL(index["rule"])) if index["conname"] else index["made"])
    cur.execute(f"ANALYZE core.{target}")


def _fill(cur: Any, target: str, names: list[str], month: str, after: str | None) -> int:
    """Store the first month, sorted by what the rows belong to, so that the lines of one vote or bill lie together."""
    indexes = _drop_indexes(cur, target)
    added = cur.execute(
        f"INSERT INTO core.{target} ({', '.join(names)}, first_month, gone_month) SELECT {', '.join(names)}, %s, %s FROM _new ORDER BY {names[1]}, {names[0]}", (month, after)).rowcount
    _build_indexes(cur, target, indexes)
    return added


def _merge(cur: Any, target: str, published: tuple[str, dict[str, str]], month: str, loaded: Collection[str], *, repair: bool = False, replaced_file: bool = False) -> dict[str, int]:
    """Bring one table to what the file of ``month`` prints and prove it. ``loaded`` are the months stored so far, in any order of loading.

    A row holds the values of the last month that has it. ``gone_month`` is the loaded month after that one, so the last month that has a
    row is the one before ``gone_month``, or the newest where that is empty. A row that only a replaced file of a month had is gone in that same month.

    In a ``repair`` (see ``months_to_read``) what a row holds may come from a file that was replaced, so it is never kept as the former voter;
    the earlier months, which are read after this one, bring the former voter back."""
    source, values = published
    names, key = list(values), next(iter(values))
    after = min((m for m in loaded if m > month), default=None)
    cur.execute("SET LOCAL work_mem = '256MB'")  # with the usual 4 MB, comparing 48 million votes wrote its sorting to disk again and again
    # Every join here is between whole months by key. For ``gone_month IS NOT DISTINCT FROM NULL`` the planner expects one row, also where all match, and a nested loop took hours.
    cur.execute("SET LOCAL enable_nestloop = off")
    cur.execute(f"CREATE TEMP TABLE _new ON COMMIT DROP AS SELECT {', '.join(f'{value} AS {name}' for name, value in values.items())} FROM _os_{source} s")
    cur.execute(f"DROP TABLE _os_{source}")
    cur.execute("ANALYZE _new")
    count = cur.execute("SELECT count(*) AS n FROM _new").fetchone()["n"]
    parameters = {"month": month, "after": after, "loaded": sorted(set(loaded) - {month})}
    if replaced_file and (column := FORMER.get(target)):
        cur.execute(f"UPDATE core.{target} SET former_{column} = NULL, former_month = NULL WHERE former_month <= %(month)s", parameters)
    if cur.execute(f"SELECT NOT EXISTS (SELECT 1 FROM core.{target}) AS empty").fetchone()["empty"]:
        return _finish(cur, target, names, month, after, count, _fill(cur, target, names, month, after), changed=0)
    other = " OR ".join(f"t.{n} IS DISTINCT FROM n.{n}" for n in names[1:])
    # No later month has the row: this file has its last values. That also holds for a row that only a replaced file had (gone in its first month).
    last = "TRUE" if after is None else "coalesce(t.gone_month <= %(after)s OR t.gone_month = t.first_month, false)"
    differs = "t.gone_month IS NOT NULL OR " + other if after is None else f"t.first_month > %(month)s OR t.gone_month < %(after)s OR (t.gone_month = %(after)s AND ({other}))"
    put = f"{', '.join(f'{n} = CASE WHEN {last} THEN n.{n} ELSE t.{n} END' for n in names[1:])}, first_month = LEAST(t.first_month, %(month)s), gone_month = CASE WHEN {last} THEN %(after)s ELSE t.gone_month END"
    if column := FORMER.get(target):
        # The month that printed what the row holds: the last before it went away.
        held_in = "(SELECT max(m) FROM unnest(%(loaded)s::text[]) m WHERE t.gone_month IS NULL OR m < t.gone_month)"
        replaced = "FALSE" if repair else f"({last} AND t.gone_month IS DISTINCT FROM t.first_month AND t.{column} IS DISTINCT FROM n.{column} AND t.{column} IS NOT NULL)"
        newer = f"(NOT {last} AND t.{column} IS DISTINCT FROM n.{column} AND n.{column} IS NOT NULL AND (t.former_month IS NULL OR t.former_month < %(month)s))"
        put += (f", former_{column} = CASE WHEN {replaced} THEN t.{column} WHEN {newer} THEN n.{column} ELSE t.former_{column} END"
                f", former_month = CASE WHEN {replaced} THEN {held_in} WHEN {newer} THEN %(month)s ELSE t.former_month END")
        differs += f" OR {newer}"
    current = "t.gone_month IS NOT DISTINCT FROM %(after)s AND t.first_month <= %(month)s"  # the rows that _finish marks as gone where this file lacks them
    found = cur.execute(
        f"SELECT count(*) FILTER (WHERE t.{key} IS NULL OR {differs}) AS writes, count(*) FILTER (WHERE {current}) AS stay FROM _new n LEFT JOIN core.{target} t ON t.{key} = n.{key}", parameters).fetchone()
    held = cur.execute(f"SELECT count(*) AS n, count(*) FILTER (WHERE {current}) AS current FROM core.{target} t", parameters).fetchone()
    indexes = _drop_indexes(cur, target) if _rebuilds(found["writes"] + held["current"] - found["stay"], held["n"]) else []
    changed = cur.execute(f"UPDATE core.{target} t SET {put} FROM _new n WHERE n.{key} = t.{key} AND ({differs})", parameters).rowcount
    added = cur.execute(
        f"INSERT INTO core.{target} ({', '.join(names)}, first_month, gone_month) SELECT {', '.join(f'n.{n}' for n in names)}, %(month)s, %(after)s FROM _new n "
        f"WHERE NOT EXISTS (SELECT 1 FROM core.{target} t WHERE t.{key} = n.{key})", parameters).rowcount
    done = _finish(cur, target, names, month, after, count, added, changed)
    if indexes:
        _build_indexes(cur, target, indexes)
    return done


def _finish(cur: Any, target: str, names: list[str], month: str, after: str | None, count: int, added: int, changed: int) -> dict[str, int]:
    """Mark what this file no longer has, and prove that every row of the file is stored as it is published."""
    key, parameters = names[0], {"month": month, "after": after}
    equal = " AND ".join(f"t.{n} IS NOT DISTINCT FROM n.{n}" for n in names[1:])
    gone = cur.execute(
        f"UPDATE core.{target} t SET gone_month = %(month)s WHERE t.gone_month IS NOT DISTINCT FROM %(after)s AND t.first_month <= %(month)s "
        f"AND NOT EXISTS (SELECT 1 FROM _new n WHERE n.{key} = t.{key})", parameters).rowcount
    if after is None:
        same = cur.execute(f"SELECT count(*) AS n FROM _new n JOIN core.{target} t ON t.{key} = n.{key} AND t.gone_month IS NULL AND {equal}").fetchone()["n"]
        held = cur.execute(f"SELECT count(*) AS n FROM core.{target} WHERE gone_month IS NULL").fetchone()["n"]
    else:  # a later month may print other values of a row, and that later month is the one stored
        same = held = cur.execute(
            f"SELECT count(*) AS n FROM _new n JOIN core.{target} t ON t.{key} = n.{key} AND t.first_month <= %(month)s "
            f"AND (t.gone_month IS NULL OR t.gone_month > %(after)s OR (t.gone_month = %(after)s AND {equal}))", parameters).fetchone()["n"]
    if not count == same == held:
        raise ValueError(f"{target}: the file of {month} has {count:,} rows, {same:,} are stored as published and {held:,} are held as current")
    cur.execute("DROP TABLE _new")
    return {"published": count, "new": added, "changed": changed, "gone": gone}


def _link_votes(cur: Any) -> dict[str, int]:
    """Point the vote events at our roll calls, by the publisher's number."""
    cur.execute(
        "UPDATE core.openstates_vote_event e SET roll_call_id = r.roll_call_id FROM core.roll_call r "
        "WHERE r.ocd_id = 'ocd-vote/' || e.vote_event_id AND e.roll_call_id IS DISTINCT FROM r.roll_call_id")
    return dict(cur.execute(
        "SELECT count(*) AS events, count(*) FILTER (WHERE gone_month IS NULL) AS published, count(*) FILTER (WHERE roll_call_id IS NULL) AS without_roll_call "
        "FROM core.openstates_vote_event").fetchone())


def _count_register(cur: Any) -> dict[str, int]:
    """How many published people and organizations the tables shared with federal data do not have."""
    return dict(cur.execute(
        "SELECT (SELECT count(*) FROM core.openstates_person WHERE gone_month IS NULL) AS people, "
        "(SELECT count(*) FROM core.openstates_person p WHERE gone_month IS NULL AND NOT EXISTS (SELECT 1 FROM core.person_identifier i "
        "WHERE i.namespace IN ('openstates', 'ocd') AND i.external_id = 'ocd-person/' || p.person_number)) AS people_not_in_core, "
        "(SELECT count(*) FROM core.openstates_organization WHERE gone_month IS NULL) AS organizations, "
        "(SELECT count(*) FROM core.openstates_organization o WHERE gone_month IS NULL AND NOT EXISTS (SELECT 1 FROM core.organization_identifier i "
        "WHERE i.namespace = 'ocd' AND i.external_id = o.organization_ocd_id)) AS organizations_not_in_core").fetchone())


def _link_bills(cur: Any) -> dict[str, int]:
    """Point the published bills at ours: by the publisher's number, else by legislature, session, type and number as ``promote-openstates`` reads them.

    The second way finds federal bills, which we hold from Congress.gov without the publisher's number, and the second number of a bill that is listed twice.
    It is worked out again in every load, because the publisher may correct the number or session of a bill."""
    cur.execute(
        "CREATE TEMP TABLE _links ON COMMIT DROP AS SELECT o.bill_number AS number, b.bill_id FROM core.openstates_bill o "
        "JOIN core.bill b ON b.ocd_id = 'ocd-bill/' || o.bill_number WHERE o.bill_id IS DISTINCT FROM b.bill_id")
    rows = cur.execute(
        "SELECT o.bill_number, o.identifier, s.identifier AS session, s.jurisdiction_ocd_id FROM core.openstates_bill o JOIN core.openstates_session s USING (session_number) "
        "LEFT JOIN core.bill b ON b.ocd_id = 'ocd-bill/' || o.bill_number WHERE b.bill_id IS NULL").fetchall()
    cur.execute("CREATE TEMP TABLE _named (number uuid, jurisdiction text, session text, bill_type text, bill_number text) ON COMMIT DROP")
    with cur.copy("COPY _named FROM STDIN") as copy:
        for row in rows:
            federal = federal_bill_key(row["session"], row["identifier"]) if row["jurisdiction_ocd_id"] == FEDERAL else None
            state = "us" if row["jurisdiction_ocd_id"] == FEDERAL else jurisdiction_code_from_ocd(row["jurisdiction_ocd_id"])
            copy.write_row((row["bill_number"], state, *(federal or (row["session"], *parse_state_bill_identifier(row["identifier"])))))
    cur.execute("ANALYZE _named")
    cur.execute(
        "INSERT INTO _links SELECT o.bill_number, b.bill_id FROM _named n JOIN core.openstates_bill o ON o.bill_number = n.number LEFT JOIN core.bill b ON b.jurisdiction = n.jurisdiction "
        "AND b.legislative_session = n.session AND b.bill_type = n.bill_type AND b.bill_number = n.bill_number WHERE o.bill_id IS DISTINCT FROM b.bill_id")
    links = cur.execute("SELECT (SELECT count(*) FROM _links) AS new, (SELECT count(*) FROM core.openstates_bill) AS held").fetchone()
    cur.execute("ANALYZE _links")
    # The first load links every bill: as in `_merge`, the indexes are then built once instead of changed row by row.
    indexes = _drop_indexes(cur, "openstates_bill") if _rebuilds(links["new"], links["held"]) else []
    cur.execute("UPDATE core.openstates_bill o SET bill_id = l.bill_id FROM _links l WHERE o.bill_number = l.number")
    _build_indexes(cur, "openstates_bill", indexes)
    return dict(cur.execute(
        "SELECT count(*) AS bills, count(*) FILTER (WHERE gone_month IS NULL) AS published, count(*) FILTER (WHERE gone_month IS NULL AND bill_id IS NULL) AS without_bill "
        "FROM core.openstates_bill").fetchone())


def _count_bills(cur: Any) -> dict[str, int]:
    """How many versions belong to a bill that is not joined with ours."""
    return dict(cur.execute(
        "SELECT count(*) AS versions, count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM core.openstates_bill b WHERE b.bill_number = v.bill_number AND b.bill_id IS NOT NULL)) AS without_bill "
        "FROM core.openstates_bill_version v WHERE v.gone_month IS NULL").fetchone())


def _count_events(cur: Any) -> dict[str, int]:
    """How many bills on an agenda are named only in print, or belong to a bill that is not joined with ours."""
    return dict(cur.execute(
        "SELECT count(*) AS bills_on_agendas, count(*) FILTER (WHERE bill_number IS NULL) AS only_in_print, "
        "count(*) FILTER (WHERE bill_number IS NOT NULL AND NOT EXISTS (SELECT 1 FROM core.openstates_bill b WHERE b.bill_number = e.bill_number AND b.bill_id IS NOT NULL)) AS without_bill "
        "FROM core.openstates_event_agenda_entity e WHERE entity_type = 'bill' AND gone_month IS NULL").fetchone())


def _count_texts(cur: Any) -> dict[str, int]:
    """How many bills have their wording, how many the publisher could not read, and how many texts belong to a bill that is not joined with ours."""
    return dict(cur.execute(
        "SELECT count(*) AS texts, count(*) FILTER (WHERE body IS NOT NULL) AS with_words, count(*) FILTER (WHERE is_error) AS unreadable, "
        "count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM core.openstates_bill b WHERE b.bill_number = t.bill_number AND b.bill_id IS NOT NULL)) AS without_bill "
        "FROM core.openstates_bill_text t WHERE gone_month IS NULL").fetchone())


LINK = {"register": _count_register, "votes": _link_votes, "bill-records": _link_bills, "bills": _count_bills, "events": _count_events, "bill-texts": _count_texts}


#: Month -> file -> when that file was first and last loaded, for months that are complete.
History = Mapping[str, Mapping[str, tuple[Any, Any]]]


def load_history(conn: Any, tables: Iterable[str]) -> dict[str, dict[str, tuple[Any, Any]]]:
    """The complete loads of these tables of core."""
    targets = [f"core.{table}" for table in tables]
    rows = conn.execute(
        "SELECT month, file, min(at) AS first, max(at) AS last FROM (SELECT t.coverage_key AS month, r.parameters->>'artifact_id' AS file, max(t.recorded_at) AS at "
        "FROM ingest.run_target t JOIN ingest.run r USING (run_id) WHERE r.dataset_id = %s AND r.status = 'succeeded' AND t.status = 'succeeded' AND t.target = ANY(%s) "
        "GROUP BY r.run_id, 1, 2 HAVING count(DISTINCT t.target) = %s) loads GROUP BY 1, 2", (SOURCE_ID, targets, len(targets))).fetchall()
    conn.commit()
    history: dict[str, dict[str, tuple[Any, Any]]] = {}
    for row in rows:
        history.setdefault(row["month"], {})[row["file"]] = (row["first"], row["last"])
    return history


def months_to_read(files: Mapping[str, str], history: History, *, again: bool = False) -> list[tuple[str, bool]]:
    """The months to load, in order, each with whether it is part of a repair.

    A repair is due where the file of a loaded month was replaced: a row that the new file leaves out has the values of the last earlier
    month that has it, and only that file knows them. So that month and all before it are read again, newest first. The ledger tells whether
    a repair was finished: every earlier month was loaded after the replacement. New months come after the repair, oldest first."""
    replaced = {m for m in files if m in history and files[m] not in history[m]}
    repaired_from = {m: history[m][files[m]][0] for m in files if m in history and m not in replaced and len(history[m]) > 1}
    waiting = {m for m in files if m in history and any(m < later and max(last for _, last in history[m].values()) < at for later, at in repaired_from.items())}
    newest = max(replaced | waiting, default="")
    repair = sorted((m for m in files if m <= newest), reverse=True)
    return [(m, True) for m in repair] + [(m, False) for m in sorted(files) if m > newest and (again or m not in history)]


@traced()
def load_kept_tables(group: str, *, again: bool = False, read: Reader = printed_rows) -> dict[str, Any]:
    """Load every kept month of a group that is not loaded yet, or whose file was replaced (see ``months_to_read``). ``again`` reads loaded months too."""
    tables = KEPT[group]
    sources = tuple(source for source, _ in tables.values())
    months: dict[str, dict[str, dict[str, int]]] = {}
    with connect() as conn:
        # One load of a group at a time: a second one waits, and then sees what the first has done. Closing the connection frees it.
        conn.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (f"openstates {group}",))
        history = load_history(conn, tables)
        kept = {key[5:]: row for key, row in current_artifacts(SOURCE_ID).items() if key.startswith("data-") and row["local_path"]}
        if not kept:
            raise FileNotFoundError("no monthly OpenStates file is kept: run `research-db bootstrap openstates-dump --data` first")
        done = set(history)
        for month, repair in months_to_read({m: str(row["artifact_id"]) for m, row in kept.items()}, history, again=again):
            row, file = kept[month], str(kept[month]["artifact_id"])
            path = Path(row["local_path"])
            parameters = {"step": group, "snapshot_key": f"data-{month}", "artifact_id": file}
            with IngestionRun(SOURCE_ID, parameters, mode="backfill") as run, spinner(f"OpenStates {month}: {group}"):
                if checksum(path) != row["checksum_sha256"]:
                    raise ValueError(f"{path.name} is not the file that was downloaded")
                with conn.transaction(), conn.cursor() as cur:
                    with span("parse", f"openstates.{group}.read", month=month):
                        take(cur, read(path, sources), sources)
                    counts = {}
                    for target, published in tables.items():
                        with span("promote", f"openstates.{group}.merge", month=month, table=target):
                            counts[target] = _merge(cur, target, published, month, done, repair=repair, replaced_file=month in history and file not in history[month])
                months[month] = counts
                run.record_count = sum(c["published"] for c in counts.values())
                for target, c in counts.items():
                    run.record_target(f"core.{target}", month, parsed=c["published"], inserted=c["new"], existing=c["published"] - c["new"])
            done.add(month)
        with conn.transaction(), conn.cursor() as cur:
            linked = LINK[group](cur)
    return {"months": months, "linked": linked}
