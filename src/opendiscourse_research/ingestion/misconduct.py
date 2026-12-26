"""Congressional misconduct and disciplinary actions from GovTrack (``govtrack.misconduct``).

Wraps the public-domain ``govtrack/misconduct`` YAML dataset (CC0-1.0), retains the raw bytes
with SHA-256 checksum, preserves every published field (plus full ``raw_record`` JSONB), and
links each case strictly by official ``govtrack`` ID in ``core.person_identifier``.
"""

from __future__ import annotations

import datetime
import hashlib
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from ..artifact_storage import retained_path
from ..capacity import MiB, RemoteObject, storage_preview
from ..config import settings
from ..db import connect
from ..providers.govtrack_misconduct import GovTrackMisconductClient
from ..repositories import misconduct as repo
from ..repositories.artifacts import current_artifacts
from ..repositories.legislation import register_artifact
from .connector import BaseConnector, ConnectorContext

SOURCE_ID = "govtrack.misconduct"
ARTIFACT_KEY = "govtrack-misconduct-yaml"
TYPICAL_BYTES = 512 * 1024  # ~350 KB YAML

_YYYY_MM_RE = re.compile(r"^(\d{4})-(\d{2})$")
_YYYY_MM_DD_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_YYYY_RE = re.compile(r"^(\d{4})$")


def _json_safe(value: Any) -> Any:
    """Convert YAML-loaded dates/scalars into JSON-serializable primitives."""
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _parse_tags(raw: Any) -> tuple[str | None, list[str]]:
    """Return ``(raw_text, normalized_tag_list)`` without dropping source text."""
    if raw is None:
        return None, []
    if isinstance(raw, list):
        tags = [str(item).strip() for item in raw if str(item).strip()]
        return (" ".join(tags) or None), tags
    text = str(raw).strip()
    if not text:
        return None, []
    return text, text.split()


def _parse_action_date(raw: Any) -> tuple[datetime.date | None, int | None, str | None]:
    """Parse exact date, year-month, or year without inventing missing calendar parts."""
    if raw is None:
        return None, None, None
    if isinstance(raw, datetime.datetime):
        d = raw.date()
        return d, d.year, d.isoformat()
    if isinstance(raw, datetime.date):
        return raw, raw.year, raw.isoformat()
    if isinstance(raw, int):
        if 1700 <= raw <= 2200:
            return None, raw, str(raw)
        raise ValueError(f"out-of-range misconduct consequence year: {raw!r}")
    text = str(raw).strip()
    if not text:
        return None, None, None
    if m := _YYYY_MM_DD_RE.match(text):
        d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return d, d.year, text
    if m := _YYYY_MM_RE.match(text):
        return None, int(m.group(1)), text
    if m := _YYYY_RE.match(text):
        return None, int(m.group(1)), text
    raise ValueError(f"unrecognized misconduct consequence date format: {raw!r}")


def _misconduct_key(govtrack_id: int, allegation: str, summary_text: str | None, first_date: str | None) -> str:
    """Deterministic key stable across new entries prepended to ``misconduct.yaml``."""
    payload = "\0".join([str(govtrack_id), allegation.strip(), (summary_text or "").strip(), (first_date or "").strip()])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def parse_misconduct_yaml(raw_bytes: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse ``misconduct.yaml`` into normalized case and consequence rows.

    Raises ``ValueError`` on malformed YAML or missing required fields (``person``, ``allegation``).
    """
    loaded = yaml.safe_load(raw_bytes.decode("utf-8"))
    if not isinstance(loaded, list) or not loaded:
        raise ValueError("govtrack/misconduct YAML must be a non-empty list of entries")

    cases: list[dict[str, Any]] = []
    consequences: list[dict[str, Any]] = []
    seen_keys: dict[str, int] = {}

    for idx, entry in enumerate(loaded, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"govtrack/misconduct entry #{idx} is not a mapping")
        raw_person = entry.get("person")
        if raw_person is None or isinstance(raw_person, bool):
            raise ValueError(f"govtrack/misconduct entry #{idx} is missing integer 'person' (govtrack_id)")
        try:
            govtrack_id = int(raw_person)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"govtrack/misconduct entry #{idx} has non-integer 'person': {raw_person!r}") from exc

        allegation = str(entry.get("allegation") or "").strip()
        if not allegation:
            raise ValueError(f"govtrack/misconduct entry #{idx} (person={govtrack_id}) is missing 'allegation'")

        published_name = str(entry.get("name") or "").strip()
        if not published_name:
            raise ValueError(f"govtrack/misconduct entry #{idx} (person={govtrack_id}) is missing 'name'")

        summary_text = str(entry["text"]).strip() if entry.get("text") is not None else None
        tags_text, tags = _parse_tags(entry.get("tags"))
        is_resolved: bool | None = True if "resolved" in tags else False if "unresolved" in tags else None

        raw_cons = entry.get("consequences") or []
        if not isinstance(raw_cons, list):
            raise ValueError(f"govtrack/misconduct entry #{idx} (person={govtrack_id}) has non-list 'consequences'")

        parsed_cons: list[dict[str, Any]] = []
        years: list[int] = []
        first_date_text: str | None = None
        for ord_num, item in enumerate(raw_cons, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"govtrack/misconduct entry #{idx} consequence #{ord_num} is not a mapping")
            action_date, action_year, action_date_text = _parse_action_date(item.get("date"))
            if first_date_text is None and action_date_text is not None:
                first_date_text = action_date_text
            if action_year is not None:
                years.append(action_year)
            c_tags_text, c_tags = _parse_tags(item.get("tags"))
            parsed_cons.append(
                {
                    "ordinal": ord_num,
                    "action_date": action_date,
                    "action_year": action_year,
                    "action_date_text": action_date_text,
                    "body": str(item["body"]).strip() if item.get("body") is not None else None,
                    "action": str(item["action"]).strip() if item.get("action") is not None else None,
                    "detail_text": str(item["text"]).strip() if item.get("text") is not None else None,
                    "link": str(item["link"]).strip() if item.get("link") is not None else None,
                    "tags_text": c_tags_text,
                    "tags": c_tags,
                    "raw_record": _json_safe(item),
                }
            )

        base_key = _misconduct_key(govtrack_id, allegation, summary_text, first_date_text)
        dup = seen_keys.get(base_key, 0)
        seen_keys[base_key] = dup + 1
        key = base_key if dup == 0 else f"{base_key}-{dup + 1}"

        cases.append(
            {
                "misconduct_key": key,
                "govtrack_id": govtrack_id,
                "person_id": None,
                "link_status": "unmatched_govtrack_id",
                "published_name": published_name,
                "allegation": allegation,
                "summary_text": summary_text,
                "tags_text": tags_text,
                "tags": tags,
                "is_resolved": is_resolved,
                "first_action_year": min(years) if years else None,
                "last_action_year": max(years) if years else None,
                "consequence_count": len(parsed_cons),
                "raw_record": _json_safe(entry),
            }
        )
        for cons in parsed_cons:
            consequences.append({"misconduct_key": key, **cons})

    return cases, consequences


class GovTrackMisconductConnector(BaseConnector):
    """10-stage Connector wrapping ``govtrack/misconduct`` ``misconduct.yaml``."""

    source_id = SOURCE_ID

    def __init__(
        self,
        *,
        refresh: bool = False,
        client: GovTrackMisconductClient | None = None,
        retain_dir: Path | None = None,
        report: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.refresh = refresh
        self.retain_dir = retain_dir or (Path(settings.data_root) / "govtrack" / "misconduct")
        self._client = client or GovTrackMisconductClient()
        self._report = report or (lambda text: None)
        self._artifact: dict[str, Any] | None = None
        self._raw_bytes: bytes = b""
        self._cases: list[dict[str, Any]] = []
        self._consequences: list[dict[str, Any]] = []

    def run_parameters(self) -> dict[str, Any]:
        return {"product": "govtrack_misconduct", "refresh": self.refresh}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        known = current_artifacts(SOURCE_ID)
        if not self.refresh and ARTIFACT_KEY in known:
            candidate = known[ARTIFACT_KEY]
            if candidate.get("local_path") and Path(candidate["local_path"]).exists():
                self._artifact = candidate
        ctx.selected_ids = (ARTIFACT_KEY,)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._artifact is None:
            size = self._client.size() or TYPICAL_BYTES
            preview = storage_preview(
                [RemoteObject(url=self._client.url, bytes=size)],
                raw_path=self.retain_dir,
                stage_multiplier=0.0,
                database_multiplier=2.0,
                reserve_bytes=256 * MiB,
            )
            if not preview["approved"]:
                raise RuntimeError(f"capacity gate: {preview['reason']} for {preview['path']}")
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        if self._artifact is not None:
            self._raw_bytes = Path(self._artifact["local_path"]).read_bytes()
            return ctx
        self._report("Downloading govtrack/misconduct YAML")
        url, body = self._client.download()
        checksum = hashlib.sha256(body).hexdigest()
        self.retain_dir.mkdir(parents=True, exist_ok=True)
        path = retained_path(self.retain_dir / "misconduct.yaml", checksum)
        if not path.exists():
            path.write_bytes(body)
        saved = register_artifact(
            SOURCE_ID,
            url,
            str(path),
            ARTIFACT_KEY,
            status="downloaded",
            checksum_sha256=checksum,
            bytes_downloaded=len(body),
            content_type="application/yaml",
            metadata={"license": "CC0-1.0", "upstream_repo": "govtrack/misconduct"},
        )
        self._artifact = {"artifact_id": saved["artifact_id"], "local_path": str(path)}
        self._raw_bytes = body
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        self._report("Parsing govtrack/misconduct entries")
        self._cases, self._consequences = parse_misconduct_yaml(self._raw_bytes)
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        if len(self._cases) < 100:
            raise ValueError(
                f"govtrack/misconduct parsed only {len(self._cases)} entries; expected full historical archive (>= 100)"
            )
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        assert self._artifact is not None
        run = self.start_run()
        with connect() as conn:
            id_map = repo.govtrack_person_map(conn)
            for case in self._cases:
                person_id = id_map.get(case["govtrack_id"])
                if person_id is not None:
                    case["person_id"] = person_id
                    case["link_status"] = "linked"
                else:
                    case["person_id"] = None
                    case["link_status"] = "unmatched_govtrack_id"
            saved = repo.replace_misconduct(
                conn,
                self._cases,
                self._consequences,
                artifact_id=self._artifact["artifact_id"],
                run_id=run.run_id,
            )
            conn.commit()
        self.result = {
            "artifact_id": str(self._artifact["artifact_id"]),
            **saved,
        }
        run.record_count = saved["cases"]
        run.record_target("fact.member_misconduct", "all", parsed=saved["cases"], inserted=saved["cases"])
        run.record_target(
            "fact.member_misconduct_consequence",
            "all",
            parsed=saved["consequences"],
            inserted=saved["consequences"],
        )
        return ctx
