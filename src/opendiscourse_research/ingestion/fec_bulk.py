"""Reproducible, evidence-first FEC 2023--2024 bulk pilot Connector."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import asdict
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from psycopg.types.json import Jsonb

from ..artifact_storage import validate_retained
from ..capacity import RemoteObject, storage_preview
from ..db import connect
from ..providers.fec import FECBulkFile, official_pilot_files
from ..repositories.artifacts import current_artifacts
from .base import IngestionRun
from .bulk import ArtifactSpec, data_root, download_retrying, register_local
from .connector import ConnectorContext

DATASET_ID = "fec.campaign_finance"
_SHAPE = official_pilot_files(lambda url: RemoteObject(url, 1))
FIELDS = {item.kind: item.fields for item in _SHAPE}
INNER_MEMBER = {item.kind: item.member for item in _SHAPE}
# Compatibility-only schemas for the hidden retired commands. They have no
# machine-path default and are not part of the new pilot selection.
FIELDS.update({
    "indiv": (
        "cmte_id", "amndt_ind", "rpt_tp", "transaction_pgi", "image_num", "transaction_tp", "entity_tp", "name", "city", "state", "zip_code", "employer", "occupation", "transaction_dt", "transaction_amt", "other_id", "tran_id", "file_num", "memo_cd", "memo_text", "sub_id",
    ),
    "oth": (
        "cmte_id", "amndt_ind", "rpt_tp", "transaction_pgi", "image_num", "transaction_tp", "entity_tp", "name", "city", "state", "zip_code", "employer", "occupation", "transaction_dt", "transaction_amt", "other_id", "tran_id", "file_num", "memo_cd", "memo_text", "sub_id",
    ),
    "oppexp": (
        "cmte_id", "amndt_ind", "rpt_yr", "rpt_tp", "image_num", "line_num", "form_tp_cd", "sched_tp_cd", "name", "city", "state", "zip_code", "transaction_dt", "transaction_amt", "transaction_pgi", "purpose", "category", "category_desc", "memo_cd", "memo_text", "entity_tp", "sub_id", "file_num", "tran_id", "back_ref_tran_id",
    ),
})
INNER_MEMBER.update({"indiv": "itcont.txt", "oth": "itoth.txt", "oppexp": "oppexp.txt"})


def parse_row(family: str, fields: list[str]) -> dict[str, str]:
    """Map a pipe-delimited FEC row onto its documented source fields."""
    schema = FIELDS[family]
    if len(fields) == len(schema) + 1 and fields[-1] == "":
        fields = fields[:-1]
    if len(fields) != len(schema):
        raise ValueError(
            f"{family} row has {len(fields)} fields, expected {len(schema)}"
        )
    return dict(zip(schema, fields, strict=True))


def discover_family(family: str, root: Path) -> list[dict[str, Any]]:
    """Inspect an explicitly supplied fixture directory, never a legacy lake."""
    if family not in FIELDS:
        raise ValueError(f"Unknown FEC bulk family: {family!r}")
    filename = {
        "candidate": "cn24.zip",
        "committee": "cm24.zip",
        "linkage": "ccl24.zip",
        "pas2": "pas224.zip",
    }[family]
    path = root / filename
    return (
        [
            {
                "family": family,
                "cycle": 2024,
                "path": path,
                "bytes": path.stat().st_size,
                "url": f"https://www.fec.gov/files/bulk-downloads/2024/{filename}",
            }
        ]
        if path.is_file()
        else []
    )


def preview_family(family: str, root: Path | None = None) -> dict[str, Any]:
    """Compatibility preview for an explicit local fixture directory only."""
    if root is None:
        raise ValueError("FEC legacy preview requires an explicit local fixture directory")
    entries = discover_family(family, root)
    return storage_preview(
        [RemoteObject(item["url"], item["bytes"], "fixture") for item in entries],
        stage_multiplier=1.0,
        database_multiplier=1.5,
    )


def register_family(family: str, root: Path) -> list[str]:
    """Compatibility registration for explicitly supplied local test fixtures."""
    keys = []
    for entry in discover_family(family, root):
        key = f"fec-{family}-{entry['cycle']}"
        register_local(
            ArtifactSpec(
                DATASET_ID, key, entry["url"], f"fixtures/{entry['path'].name}",
                metadata={"family": family, "cycle": entry["cycle"], "admission": "fixture"},
            ),
            entry["path"],
        )
        keys.append(key)
    return keys


def _registered_artifacts(family: str) -> list[dict[str, Any]]:
    """Return current usable evidence for a retired family without raw SQL ordering."""
    return sorted(
        (row for row in current_artifacts(DATASET_ID).values() if row.get("metadata", {}).get("family") == family),
        key=lambda row: int(row.get("metadata", {}).get("cycle", 0)),
    )


def stage_family(family: str) -> int:
    """Compatibility staging for existing explicitly registered fixture evidence."""
    if family not in FIELDS:
        raise ValueError(f"Unknown FEC bulk family: {family!r}")
    preview = preview_family(family)
    if not preview["approved"]:
        raise ValueError(f"FEC {family!r} capacity preview not approved")
    total = 0
    for artifact in _registered_artifacts(family):
        parsed, _inserted, _ids = _stage_rows(
            artifact["artifact_id"], family, Path(artifact["local_path"]), INNER_MEMBER[family]
        )
        total += parsed
    return total


def _insert(conn: Any, rows: list[tuple[Any, ...]]) -> int:
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO stage.fec_row (artifact_id, family, cycle, source_ordinal, raw) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            rows,
        )
        return cur.rowcount


def _stage_rows(
    artifact_id: Any, family: str, path: Path, member: str
) -> tuple[int, int, set[str]]:
    """Stage one retained FEC member and return parsed/inserted counts and IDs."""
    parsed_total, inserted_total, candidate_ids = 0, 0, set()
    with connect() as conn, ZipFile(path) as archive, archive.open(member) as binary:
        rows: list[tuple[Any, ...]] = []
        for ordinal, raw_line in enumerate(binary, start=1):
            line = raw_line.decode("utf-8", errors="replace").rstrip("\n\r")
            if not line:
                continue
            parsed = parse_row(family, line.split("|"))
            if parsed.get("cand_id"):
                candidate_ids.add(parsed["cand_id"])
            rows.append((artifact_id, family, 2024, ordinal, Jsonb(parsed)))
            if len(rows) == 5_000:
                inserted_total += _insert(conn, rows)
                parsed_total, rows = parsed_total + len(rows), []
        if rows:
            inserted_total += _insert(conn, rows)
            parsed_total += len(rows)
        conn.commit()
    return parsed_total, inserted_total, candidate_ids


class FECBulkConnector:
    """Ten-stage official four-file pilot; it never links people by name."""

    source_id = DATASET_ID

    def __init__(
        self,
        files: Iterable[FECBulkFile] | None = None,
        *,
        transfer_approved: bool = False,
        downloader: Callable[[ArtifactSpec], Path] = download_retrying,
        manifest_path: Path | None = None,
    ) -> None:
        self.files = tuple(files) if files is not None else ()
        self.transfer_approved = transfer_approved
        self.downloader = downloader
        self.manifest_path = manifest_path
        self.manifest: dict[str, Any] = {}

    def discover(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self.files:
            self.files = official_pilot_files()
        if [item.kind for item in self.files] != [
            "candidate",
            "committee",
            "linkage",
            "pas2",
        ]:
            raise ValueError(
                "FEC pilot must select candidate, committee, linkage, and pas2 exactly once"
            )
        for item in self.files:
            if not isinstance(item.bytes, int) or item.bytes <= 0:
                raise ValueError(
                    f"FEC publisher size is missing or invalid for {item.filename}"
                )
        return ctx

    def select(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.selected_ids = tuple(item.artifact_key for item in self.files)
        return ctx

    def plan(self, ctx: ConnectorContext) -> ConnectorContext:
        self.manifest = storage_preview(
            [RemoteObject(item.url, item.bytes, "fec") for item in self.files],
            stage_multiplier=1.0,
            database_multiplier=1.5,
        )
        self.manifest["items"] = [asdict(item) for item in self.files]
        manifest_path = self.manifest_path or (
            data_root() / "fec/campaign_finance/2024-pilot.manifest.json"
        )
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        partial = manifest_path.with_suffix(manifest_path.suffix + ".part")
        partial.write_text(json.dumps(self.manifest, indent=2, sort_keys=True) + "\n")
        partial.replace(manifest_path)
        self.manifest["manifest_path"] = str(manifest_path)
        if not self.manifest["approved"]:
            raise RuntimeError(f"FEC capacity gate: {self.manifest['reason']}")
        ctx.plan_id, ctx.artifact_urls = (
            "fec-2023-2024-pilot",
            tuple(item.url for item in self.files),
        )
        ctx.extras["manifest"] = self.manifest
        if isinstance(run := ctx.extras.get("ingestion_run"), IngestionRun):
            run.update_parameters(
                manifest=self.manifest, selected=list(ctx.selected_ids)
            )
        return ctx

    def extract(self, ctx: ConnectorContext) -> ConnectorContext:
        if not self.transfer_approved:
            raise RuntimeError(
                "FEC manifest is capacity-approved but not transfer-approved"
            )
        current = current_artifacts(DATASET_ID)
        paths: dict[str, str] = {}
        for item in self.files:
            reusable = current.get(item.artifact_key)
            if reusable and self._usable_current(item, reusable):
                paths[item.artifact_key] = str(reusable["local_path"])
                continue
            paths[item.artifact_key] = str(
                self.downloader(
                    ArtifactSpec(
                        DATASET_ID,
                        item.artifact_key,
                        item.url,
                        f"2024/{item.filename}",
                        metadata={"family": item.kind, "cycle": 2024, "pilot": True},
                        expected_bytes=item.bytes,
                        allowed_hosts=("www.fec.gov",),
                    )
                )
            )
        ctx.extras["paths"] = paths
        return ctx

    @staticmethod
    def _usable_current(item: FECBulkFile, row: dict[str, Any]) -> bool:
        """Accept only checksum-retained current evidence for this exact object."""
        checksum, path = row.get("checksum_sha256"), row.get("local_path")
        if (
            row.get("remote_url") != item.url
            or not isinstance(checksum, str)
            or not checksum
        ):
            return False
        if not isinstance(path, str) or not path:
            return False
        try:
            retained = Path(path)
            validate_retained(str(retained), checksum)
            return retained.stat().st_size == item.bytes
        except (OSError, ValueError):
            return False

    def evidence(self, ctx: ConnectorContext) -> ConnectorContext:
        evidence = current_artifacts(DATASET_ID)
        missing = [
            item.artifact_key
            for item in self.files
            if item.artifact_key not in evidence
        ]
        if missing:
            raise ValueError(f"FEC retained evidence is missing: {', '.join(missing)}")
        ctx.checksums = tuple(
            str(evidence[item.artifact_key]["checksum_sha256"]) for item in self.files
        )
        ctx.extras["evidence"] = evidence
        return ctx

    def stage(self, ctx: ConnectorContext) -> ConnectorContext:
        evidence = ctx.extras["evidence"]
        counts, reconciliation, candidate_ids = {}, {}, set()
        for item in self.files:
            row = evidence[item.artifact_key]
            parsed, inserted, identifiers = _stage_rows(
                row["artifact_id"], item.kind, Path(row["local_path"]), item.member
            )
            existing = parsed - inserted
            counts[item.kind] = parsed
            reconciliation[item.kind] = {
                "parsed": parsed,
                "inserted": inserted,
                "existing": existing,
            }
            candidate_ids.update(identifiers)
            if isinstance(run := ctx.extras.get("ingestion_run"), IngestionRun):
                run.record_target(
                    "stage.fec_row",
                    f"artifact={row['artifact_id']}",
                    parsed=parsed,
                    inserted=inserted,
                    existing=existing,
                )
        ctx.extras["stage_counts"] = counts
        ctx.extras["reconciliation"] = reconciliation
        ctx.extras["member_counts"] = {
            family: [count] for family, count in reconciliation.items()
        }
        ctx.extras["candidate_ids"] = candidate_ids
        return ctx

    def normalize(self, ctx: ConnectorContext) -> ConnectorContext:
        """Keep pilot rows source-shaped; final-table normalization is deferred."""
        return ctx

    def validate(self, ctx: ConnectorContext) -> ConnectorContext:
        candidate_ids = ctx.extras.get("candidate_ids", set())
        resolved: set[str] = set()
        if candidate_ids:
            with connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT external_id FROM core.person_identifier "
                    "WHERE namespace = 'fec' AND external_id = ANY(%s)",
                    (sorted(candidate_ids),),
                )
                resolved = {row[0] for row in cur.fetchall()}
        ctx.extras["identifier_bridge"] = {
            "candidate_ids": len(candidate_ids),
            "resolved": len(resolved),
            "unresolved": len(candidate_ids) - len(resolved),
        }
        return ctx

    def publish(self, ctx: ConnectorContext) -> ConnectorContext:
        """Publish nothing: this pilot creates only evidence-linked stage rows."""
        return ctx

    def checkpoint(self, ctx: ConnectorContext) -> ConnectorContext:
        ctx.cursor = {
            "completed": list(ctx.selected_ids),
            "stage_counts": ctx.extras.get("stage_counts", {}),
        }
        return ctx
