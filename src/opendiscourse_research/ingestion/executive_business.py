"""Load nominations, treaties and the amendments of 1981-2002 from Congress.gov, with everything Congress.gov lists under each.

Later amendments come with GovInfo's bill files. A treaty is not a bill, so those files leave out the amendments to treaties: they are read here too.

One retained file holds every reply about one record, as sent. A rerun reads the lists again and fetches only the records whose
update date changed, so the same command backfills and refreshes. Replies are checked against the fields we know: a new field does
not stop the load, but it is reported and the run is marked partial.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from itertools import islice
from pathlib import Path
from typing import Any

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from ..artifact_storage import retain_downloaded_bytes, retained_path
from ..config import settings
from ..db import connect
from ..models.executive_business import AMENDMENT, NOMINATION, TREATY
from ..providers.congress_api import CongressServerError
from ..providers.congress_bills import ORIGIN, CongressBillClient
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

CONGRESSES = {"nomination": range(97, 1000), "treaty": range(81, 1000), "amendment": range(97, 1000), "amendment-text": range(108, 1000)}
BILL_FILES = 108  # from this Congress on, GovInfo's bill files bring every amendment to a bill, without the addresses of its texts
SOURCES = {"nomination": "congress.nominations", "treaty": "congress.treaties", "amendment": "congress.congress_gov_amendments", "amendment-text": "congress.congress_gov_amendments"}
LISTS = {"nomination": "nominations", "treaty": "treaties", "amendment": "amendments"}
#: Lists under a record. A treaty's committees are asked for always, because its reply does not say whether there are any.
PARTS = {"nomination": ("actions", "committees", "hearings"), "treaty": ("actions", "committees"), "amendment": ("actions", "cosponsors", "textVersions")}
ADDRESSES = {"textVersions": "text"}
WINDOW = 24  # records fetched at once; the shared hourly allowance sets the real pace
Rows = dict[str, list[dict[str, Any]]]


class Fields:
    """Reads published records and remembers every field nobody asked for."""

    def __init__(self) -> None:
        self.unknown: set[str] = set()

    def take(self, record: dict[str, Any], where: str, *names: str, ignore: tuple[str, ...] = ()) -> list[Any]:
        self.unknown.update(f"{where}.{name}" for name in record if name not in names and name not in ignore)
        return [None if record.get(name) == "" else record.get(name) for name in names]


def _day(value: str | None) -> str | None:
    return value[:10] if value else None


def _actions(items: list[dict[str, Any]], where: str, fields: Fields) -> list[dict[str, Any]]:
    rows = []
    for item in items:
        day, code, kind, text, one, many = fields.take(item, where, "actionDate", "actionCode", "type", "text", "committee", "committees")
        codes = [committee.get("systemCode") or committee["name"] for committee in [*([one] if one else []), *(many or [])]]
        rows.append({"action_date": _day(day), "action_code": code, "action_type": kind, "text": text, "committee_codes": codes or None})
    return rows


def _committees(items: list[dict[str, Any]], where: str, fields: Fields) -> list[dict[str, Any]]:
    """One row for each thing a committee did, or one row for a committee without any."""
    rows = []
    for item in items:
        code, name, kind, chamber, activities, below = fields.take(item, where, "systemCode", "name", "type", "chamber", "activities", "subcommittees", ignore=("url",))
        committee = {"committee_code": code, "committee_name": name, "committee_type": kind, "chamber": chamber}
        for activity in activities or [{}]:
            what, at = fields.take(activity, f"{where}.activities", "name", "date")
            rows.append({**committee, "activity": what, "activity_at": at})
        rows += _committees([{"chamber": chamber, "type": "Subcommittee", **item} for item in below or []], f"{where}.subcommittees", fields)
    return rows


def read_nomination(replies: dict[str, Any], base: str, fields: Fields) -> Rows:
    """The rows of one nomination from its replies, keyed by address."""
    item = replies[base]["nomination"]
    kind, latest, people = item.get("nominationType") or {}, item.get("latestAction") or {}, item.get("nominees") or []
    citation, description, organization, received, authority, calendar, updated, privileged, is_list = fields.take(
        item, "nomination", "citation", "description", "organization", "receivedDate", "authorityDate", "executiveCalendarNumber", "updateDate", "isPrivileged", "isList",
        ignore=("congress", "number", "partNumber", "nominationType", "latestAction", "nominees", "actions", "committees", "hearings"))
    civilian, military = fields.take(kind, "nomination.nominationType", "isCivilian", "isMilitary")
    acted, action = fields.take(latest, "nomination.latestAction", "actionDate", "text")
    rows: Rows = {"nomination": [{
        "citation": citation, "description": description, "organization": organization, "received_date": _day(received), "authority_date": _day(authority),
        "executive_calendar_number": None if calendar is None else str(calendar), "is_civilian": bool(civilian), "is_military": bool(military),
        "is_privileged": bool(privileged), "is_list": bool(is_list), "latest_action_date": _day(acted), "latest_action_text": action, "source_updated_at": updated,
    }], "nomination_position": [], "nominee": [], "nomination_hearing": []}
    for entry, position in enumerate(people, start=1):
        title, office, division, intro, count = fields.take(position, "position", "positionTitle", "organization", "division", "introText", "nomineeCount", ignore=("ordinal", "url"))
        rows["nomination_position"].append({"position_title": title, "organization": office, "division": division, "intro_text": intro, "nominee_count": count})
        for person in (replies.get(_address(position.get("url"))) or {}).get("nominees") or []:
            names = ("ordinal", "prefix", "firstName", "middleName", "lastName", "suffix", "state", "effectiveDate", "predecessorName", "corpsCode")
            ordinal, prefix, first, middle, last, suffix, state, effective, predecessor, corps = fields.take(person, "nominee", *names)
            rows["nominee"].append({
                "position_entry": entry, "ordinal": ordinal, "prefix": prefix, "first_name": first, "middle_name": middle, "last_name": last, "suffix": suffix,
                "state": state, "effective_date": _day(effective), "predecessor_name": predecessor, "corps_code": corps})
    for hearing in (replies.get(f"{base}/hearings") or {}).get("hearings") or []:
        chamber, printed, number, part, day, jacket = fields.take(hearing, "hearing", "chamber", "citation", "number", "partNumber", "date", "jacketNumber")
        rows["nomination_hearing"].append({
            "chamber": chamber, "citation": printed, "hearing_number": number, "part_number": None if part is None else str(part), "hearing_date": _day(day), "jacket_number": jacket})
    rows["nomination_action"] = _actions(_list(replies, f"{base}/actions", "actions"), "nomination.action", fields)
    rows["nomination_committee"] = _committees(_list(replies, f"{base}/committees", "committees"), "nomination.committee", fields)
    return rows


def read_treaty(replies: dict[str, Any], base: str, fields: Fields) -> Rows:
    """The rows of one treaty, or of one part of a treaty."""
    item = replies[base]["treaty"]
    item = item[0] if isinstance(item, list) else item
    considered, topic, sent, force, resolution, old, shown, countries, terms, related, titles, updated = fields.take(
        item, "treaty", "congressConsidered", "topic", "transmittedDate", "inForceDate", "resolutionText", "oldNumber", "oldNumberDisplayName", "countriesParties",
        "indexTerms", "relatedDocs", "titles", "updateDate", ignore=("congressReceived", "number", "suffix", "actions", "parts"))
    return {
        "treaty": [{
            "congress_considered": considered, "topic": topic, "transmitted_date": _day(sent), "in_force_date": _day(force), "resolution_text": resolution,
            "old_number": old.strip() if old else None, "old_number_display": shown, "countries": [country["name"] for country in countries or []],
            "index_terms": [term["name"] for term in terms or []],
            "related_documents": [document.get("citation") or json.dumps(document) if isinstance(document, dict) else str(document) for document in related or []],
            "source_updated_at": updated,
        }],
        "treaty_title": [dict(zip(("title_type", "title"), fields.take(title, "treaty.title", "titleType", "title"), strict=True)) for title in titles or []],
        "treaty_action": _actions(_list(replies, f"{base}/actions", "actions"), "treaty.action", fields),
        "treaty_committee": _committees(_list(replies, f"{base}/committees", "treatyCommittees"), "treaty.committee", fields),
    }


def read_amendment(replies: dict[str, Any], base: str, fields: Fields) -> Rows:
    """The rows of one amendment. ``bill`` names the bill it changes; it is empty when the amendment changes a treaty."""
    item = replies[base]["amendment"]
    bill, latest, sponsors, amended = item.get("amendedBill") or {}, item.get("latestAction") or {}, item.get("sponsors") or [], item.get("amendedAmendment")
    treaty = item.get("amendedTreaty") or {}
    treaty_congress, treaty_number = fields.take(treaty, "amendment.amendedTreaty", "congress", "treatyNumber", ignore=("url",))
    chamber, purpose, description, submitted, proposed, updated, links, notes = fields.take(
        item, "amendment", "chamber", "purpose", "description", "submittedDate", "proposedDate", "updateDate", "links", "notes",
        ignore=("congress", "type", "number", "amendedBill", "amendedTreaty", "latestAction", "sponsors", "amendedAmendment", "actions", "cosponsors", "textVersions", "amendmentsToAmendment"))
    day, action = fields.take(latest, "amendment.latestAction", "actionDate", "text", ignore=("actionTime", "links"))
    metadata: dict[str, Any] = {"amended_amendment": {name: str(amended[name]) for name in ("congress", "type", "number")}} if amended else {}
    if names := [sponsor.get("fullName") or sponsor.get("name") for sponsor in sponsors if not sponsor.get("bioguideId")]:
        metadata["sponsors_without_id"] = names
    if others := [sponsor["bioguideId"] for sponsor in sponsors if sponsor.get("bioguideId")][1:]:
        metadata["further_sponsors"] = others
    if links:
        metadata["links"] = [link["name"] for link in links]
    if notes:
        metadata["notes"] = notes
    if not bill and treaty_number is None:
        metadata["names_no_bill"] = True  # Congress.gov lists it without what it changes
    rows: Rows = {
        "bill": [{"congress": str(bill.get("congress")), "type": str(bill.get("type")).lower(), "number": str(bill.get("number"))}] if bill else [],
        "bill_amendment": [{
            "chamber": chamber, "purpose": purpose, "description": description, "submitted_at": submitted, "proposed_at": proposed, "update_date": updated,
            "latest_action_date": _day(day), "latest_action_text": action, "sponsor_bioguide_id": next((s["bioguideId"] for s in sponsors if s.get("bioguideId")), None), "metadata": metadata,
            "treaty_congress": treaty_congress, "treaty_number": treaty_number}],
        "amendment_action": [], "amendment_cosponsor": [], "amendment_text": []}
    for line in _list(replies, f"{base}/actions", "actions"):
        day, time, code, kind, text, votes, committees = fields.take(
            line, "amendment.action", "actionDate", "actionTime", "actionCode", "type", "text", "recordedVotes", "committees", ignore=("sourceSystem",))
        codes = [committee.get("systemCode") or committee["name"] for committee in committees or []] or None
        for vote in votes or [{}]:
            chamber, congress, session, roll, at = fields.take(vote, "amendment.vote", "chamber", "congress", "sessionNumber", "rollNumber", "date", ignore=("url",))
            rows["amendment_action"].append({
                "action_date": _day(day), "action_time": time, "action_code": code, "action_type": kind, "text": text, "committee_codes": codes, "vote_chamber": chamber.lower() if chamber else None,
                "vote_congress": congress, "vote_session": session, "vote_roll": roll, "vote_at": at})
    for person in _list(replies, f"{base}/cosponsors", "cosponsors"):
        bioguide, name, party, state, district, since, original, withdrawn = fields.take(
            person, "amendment.cosponsor", "bioguideId", "fullName", "party", "state", "district", "sponsorshipDate", "isOriginalCosponsor", "sponsorshipWithdrawnDate",
            ignore=("firstName", "middleName", "lastName", "url"))
        rows["amendment_cosponsor"].append({
            "bioguide_id": bioguide, "name": name, "party": party, "state": state, "district": district, "sponsored_on": _day(since), "is_original": original, "withdrawn_on": _day(withdrawn)})
    rows["amendment_text"] = read_amendment_texts(replies, base, fields)
    return rows


def read_amendment_texts(replies: dict[str, Any], base: str, fields: Fields) -> list[dict[str, Any]]:
    """The addresses of an amendment's printed texts: one line for each version and format."""
    rows = []
    for version in _list(replies, f"{base}/text", "textVersions"):
        kind, at, formats = fields.take(version, "amendment.text", "type", "date", "formats")
        for form in formats or [{}]:
            shape, url = fields.take(form, "amendment.text.formats", "type", "url")
            rows.append({"version_type": kind, "published_at": at, "format": shape, "url": url})
    return rows


def _list(replies: dict[str, Any], address: str, name: str) -> list[dict[str, Any]]:
    return (replies.get(address) or {}).get(name) or []


def _address(url: str | None) -> str:
    """``/nomination/118/882/1`` from the full web address of a reply."""
    return url.split("?", 1)[0].removeprefix(ORIGIN) if url else ""


def _merged(bodies: list[bytes]) -> dict[str, Any]:
    first, *others = (json.loads(body) for body in bodies)
    for page in others:
        for name, value in page.items():
            if isinstance(value, list) and isinstance(first.get(name), list):
                first[name].extend(value)
    return first


def fetch(client: CongressBillClient, kind: str, base: str, *, texts: bool = True) -> tuple[bytes, dict[str, Any]]:
    """Every reply about one record: the file to keep, and the same content for reading. Without ``texts``, the list of an amendment's texts is left out."""
    kept: dict[str, list[str]] = {}
    replies: dict[str, Any] = {}

    def read(address: str) -> dict[str, Any]:
        bodies = client.pages(address)
        kept[address], replies[address] = [body.decode() for body in bodies], _merged(bodies)
        return replies[address]

    item = read(base)[kind]
    item = item[0] if isinstance(item, list) else item
    for part in PARTS[kind]:
        if part == "textVersions" and not texts:
            continue
        if (item.get(part) or {}).get("count") or (kind == "treaty" and part == "committees"):
            read(f"{base}/{ADDRESSES.get(part, part)}")
    for position in item.get("nominees") or [] if kind == "nomination" else []:
        if position.get("url"):
            read(_address(position["url"]))
    return json.dumps(kept, indent=0).encode(), replies


def save(conn: Connection[Any], kind: str, key: dict[str, Any], rows: Rows, artifact_id: str) -> bool:
    """Replace one record and its lines. False when it changes a bill that is not loaded; the database is then as it was."""
    match = sql.SQL(" AND ").join(sql.SQL("{} = {}").format(sql.Identifier(name), sql.Placeholder(name)) for name in key)
    if kind == "amendment":
        bill = conn.execute("SELECT bill_id FROM core.bill WHERE jurisdiction = 'us' AND legislative_session = %(congress)s AND bill_type = %(type)s AND bill_number = %(number)s",
                            rows["bill"][0]).fetchone() if rows["bill"] else None
        amendment = rows["bill_amendment"][0]
        if bill is None and rows["bill"]:
            return False
        rows = {**{table: [{**line, "source_artifact_id": artifact_id} for line in lines] for table, lines in rows.items() if table.startswith("amendment_")},
                "bill_amendment": [{**amendment, "bill_id": bill["bill_id"] if bill else None, "source_artifact_id": artifact_id, "source_member": "/".join(map(str, key.values())), "source_ordinal": 1,
                                    "metadata": Jsonb(amendment["metadata"])}]}
        kind = "bill_amendment"
        for table in rows:
            conn.execute(sql.SQL("DELETE FROM core.{} WHERE ").format(sql.Identifier(table)) + match, key)
    else:
        conn.execute(sql.SQL("DELETE FROM core.{} WHERE ").format(sql.Identifier(kind)) + match, key)
        rows[kind][0]["source_artifact_id"] = artifact_id
    for table, lines in rows.items():
        if not lines:
            continue
        numbered = [{**key, **({} if table == kind else {"entry": entry}), **line} for entry, line in enumerate(lines, start=1)]
        names = list(numbered[0])
        with conn.cursor() as cursor:
            cursor.executemany(sql.SQL("INSERT INTO core.{} ({}) VALUES ({})").format(
                sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, names)), sql.SQL(", ").join(map(sql.Placeholder, names))), numbered)
    return True


def fetch_texts(client: CongressBillClient, base: str) -> tuple[bytes, dict[str, Any]]:
    """Only the list of an amendment's texts. It is asked for always: GovInfo's bill files say 0 for the 108th and 113th Congress, where there are texts."""
    bodies = client.pages(f"{base}/text")
    return json.dumps({f"{base}/text": [body.decode() for body in bodies]}, indent=0).encode(), {f"{base}/text": _merged(bodies)}


def save_texts(conn: Connection[Any], key: dict[str, Any], lines: list[dict[str, Any]], artifact_id: str) -> None:
    """Replace the text addresses of one amendment and nothing else: its other rows come from GovInfo's bill files."""
    conn.execute("DELETE FROM core.amendment_text WHERE amendment_congress = %(amendment_congress)s AND amendment_type = %(amendment_type)s AND amendment_number = %(amendment_number)s", key)
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO core.amendment_text (amendment_congress, amendment_type, amendment_number, entry, version_type, published_at, format, url, source_artifact_id) VALUES "
            "(%(amendment_congress)s, %(amendment_type)s, %(amendment_number)s, %(entry)s, %(version_type)s, %(published_at)s, %(format)s, %(url)s, %(source_artifact_id)s)",
            [{**key, "entry": entry, "source_artifact_id": artifact_id, **line} for entry, line in enumerate(lines, start=1)])


class ExecutiveBusinessConnector(BaseConnector):
    """Nominations, treaties or amendments of one Congress, or only the text addresses of its amendments (``amendment-text``)."""

    def __init__(self, kind: str, congress: int, *, client: CongressBillClient | None = None, report: Callable[[str], None] | None = None) -> None:
        super().__init__()
        if congress not in CONGRESSES.get(kind, ()):
            raise ValueError("Congress.gov has nominations and amendments from the 97th Congress and treaties from the 81st; the texts of amendments are "
                             f"read on their own (amendment-text) from the 108th on; not {kind} {congress}")
        self.texts = kind == "amendment-text"
        kind = "amendment" if self.texts else kind
        self.target = "core.amendment_text" if self.texts else f"core.{'bill_amendment' if kind == 'amendment' else kind}"
        self.kind, self.congress, self.source_id = kind, congress, SOURCES[kind]
        self.beside_bills = kind == "amendment" and not self.texts and congress >= BILL_FILES  # only what the bill files leave out
        self.client, self._owned, self.report = client or CongressBillClient(), client is None, report or (lambda _text: None)
        self.fields, self.published, self.entries, self.items = Fields(), 0, 0, {}

    def run_parameters(self) -> dict[str, Any]:
        return {"congress": self.congress}

    def _base(self, item: dict[str, Any]) -> str:
        return _address(item["url"])

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        """List the records. Pages can overlap while Congress.gov is being updated, so a short list is read again in another order.

        Congress.gov lists a few treaties twice, once with nothing but their number; its total counts both. The two entries have different dates,
        unlike an entry that two pages repeat, so they are counted as two and read once.
        """
        for order in ("", "?sort=updateDate+asc", "?sort=updateDate+desc"):
            pages = [json.loads(body) for body in self.client.pages(f"/{self.kind}/{self.congress}{order}")]
            self.published = max(int(page["pagination"]["count"]) for page in pages)
            listing = sorted((item for page in pages for item in page[LISTS[self.kind]]), key=lambda item: item.get("updateDate") or "")
            self.items.update({self._base(item): item for item in listing})  # the newest entry stands
            self.entries = max(self.entries, len(self.items), len({(self._base(item), item.get("updateDate")) for item in listing}))
            if self.entries >= self.published:
                break
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        """Only what is new, was updated since it was loaded, or has lost its row (a wiped table is filled again)."""
        if self.texts:
            with connect() as conn:
                filled = {str(row["source_artifact_id"]) for row in conn.execute(
                    "SELECT DISTINCT source_artifact_id FROM core.amendment_text WHERE amendment_congress = %s", (self.congress,)).fetchall()}
            asked = {key: row["metadata"].get("update_date") for key, row in current_artifacts(self.source_id).items()
                     if row["status"] == "loaded" and key.endswith("/text") and (not row["metadata"].get("lines") or str(row["artifact_id"]) in filled)}
            ctx.selected_ids = tuple(base for base, item in self.items.items() if asked.get(f"{base.strip('/')}/text", "") != item.get("updateDate"))
            return ctx
        table, column = ("bill_amendment", "amendment_congress") if self.kind == "amendment" else (self.kind, "congress_received" if self.kind == "treaty" else "congress")
        if self.beside_bills:
            with connect() as conn:
                rows = conn.execute("SELECT lower(amendment_type) AS kind, amendment_number AS number, source_artifact_id FROM core.bill_amendment WHERE amendment_congress = %s", (self.congress,)).fetchall()
            ours = {str(row["artifact_id"]): row["metadata"].get("update_date") for row in current_artifacts(self.source_id).values()}
            by_file = {f"/amendment/{self.congress}/{row['kind']}/{row['number']}": str(row["source_artifact_id"]) for row in rows}
            ctx.selected_ids = tuple(base for base, item in self.items.items() if base not in by_file or (by_file[base] in ours and ours[by_file[base]] != item.get("updateDate")))
            return ctx
        with connect() as conn:
            stored = {str(row["source_artifact_id"]) for row in conn.execute(sql.SQL("SELECT source_artifact_id FROM core.{} WHERE {} = %s").format(
                sql.Identifier(table), sql.Identifier(column)), (self.congress,)).fetchall()}
        held = {key: row["metadata"].get("update_date") for key, row in current_artifacts(self.source_id).items()
                if row["status"] == "loaded" and str(row["artifact_id"]) in stored}
        ctx.selected_ids = tuple(base for base, item in self.items.items() if held.get(base.strip("/"), "") != item.get("updateDate"))
        return ctx

    def _fetched(self, bases: tuple[str, ...]) -> Iterator[tuple[str, Future[tuple[bytes, dict[str, Any]]]]]:
        """Records in the order they arrive, with at most ``WINDOW`` under way."""
        waiting, running = iter(bases), {}
        with ThreadPoolExecutor(max_workers=WINDOW) as pool:
            try:
                while True:
                    for base in islice(waiting, WINDOW - len(running)):
                        running[pool.submit(fetch_texts, self.client, base) if self.texts else pool.submit(fetch, self.client, self.kind, base, texts=not self.beside_bills)] = base
                    if not running:
                        return
                    for done in wait(running, return_when=FIRST_COMPLETED).done:
                        yield running.pop(done), done
            finally:
                pool.shutdown(wait=True, cancel_futures=True)

    def _key(self, item: dict[str, Any]) -> dict[str, Any]:
        if self.kind == "nomination":
            return dict(zip(NOMINATION, (item["congress"], item["number"], int(item["partNumber"])), strict=True))
        if self.kind == "amendment":
            return dict(zip(AMENDMENT, (item["congress"], item["type"], str(item["number"])), strict=True))
        return dict(zip(TREATY, (item["congressReceived"], item["number"], item["suffix"] or ""), strict=True))

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        """Keep and save each record on its own, so an interrupted run goes on where it stopped."""
        run, saved, failed, with_bill = self.start_run(), 0, [], []
        folder = Path(settings.data_root) / "congress" / self.source_id.split(".")[1] / str(self.congress)
        try:
            with connect() as conn:
                for base, reply in self._fetched(ctx.selected_ids):
                    try:
                        content, replies = reply.result()
                    except CongressServerError as exc:
                        failed.append(f"{base}: {exc}")
                        continue
                    if self.beside_bills and replies[base]["amendment"].get("amendedBill"):
                        with_bill.append(base)  # a new one, usually: the bill file brings it
                        continue
                    if not self._save(conn, base, content, replies, folder):
                        failed.append(f"{base}: the bill it amends is not loaded")
                        continue
                    saved += 1
                    if saved % 50 == 0:
                        self.report(f"{self.congress}: {saved:,} of {len(ctx.selected_ids):,} {self.kind} records")
        finally:
            if self._owned:
                self.client.close()
        unknown = sorted(self.fields.unknown)
        missing = max(0, self.published - self.entries)
        if failed or unknown or missing:
            run.mark_partial()
        run.record_count = saved
        run.record_target(self.target, f"congress={self.congress}", inserted=saved, skipped=len(self.items) - len(ctx.selected_ids),
                          parsed=max(self.published, len(self.items)), rejected=len(failed) + len(with_bill), status="partial" if failed or missing else "succeeded")
        self.result = {"congress": self.congress, "kind": "amendment-text" if self.texts else self.kind, "published": self.published, "listed": len(self.items), "saved": saved,
                       "unchanged": len(self.items) - len(ctx.selected_ids), "failed": failed, "left_to_bill_files": with_bill, "unknown_fields": unknown, "complete": not (failed or missing)}
        return ctx

    def _save(self, conn: Connection[Any], base: str, content: bytes, replies: dict[str, Any], folder: Path) -> bool:
        item, checksum = self.items[base], hashlib.sha256(content).hexdigest()
        metadata = {"congress": self.congress, "update_date": item.get("updateDate")}
        if self.texts:
            lines = read_amendment_texts(replies, base, self.fields)
            address, metadata["lines"] = f"{base}/text", len(lines)
        else:
            rows, address = {"nomination": read_nomination, "treaty": read_treaty, "amendment": read_amendment}[self.kind](replies, base, self.fields), base
            if self.beside_bills:
                rows.pop("amendment_text")  # amendment-text keeps those
        path = retained_path(folder / f"{address.strip('/').replace('/', '-')}.json", checksum)
        retain_downloaded_bytes(content, checksum, path)
        artifact = register_artifact(self.source_id, f"{ORIGIN}{address}", str(path), address.strip("/"), status="loaded", checksum_sha256=checksum, bytes_downloaded=len(content),
                                     content_type="application/json", metadata=metadata, conn=conn)
        if self.texts:
            save_texts(conn, self._key(item), lines, str(artifact["artifact_id"]))
        elif not save(conn, self.kind, self._key(item), rows, str(artifact["artifact_id"])):
            conn.rollback()
            return False
        conn.commit()
        return True
