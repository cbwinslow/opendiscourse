"""Official FEC bulk-download catalog adapter.

This module knows only the publisher's bounded 2023--2024 file URLs and
their advertised byte sizes. It deliberately has no database dependency.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..capacity import RemoteObject, remote_size

FEC_BULK_BASE = "https://www.fec.gov/files/bulk-downloads"
PILOT_CYCLE = 2024


@dataclass(frozen=True)
class FECBulkFile:
    """One official FEC ZIP selected for the reproducible pilot."""

    kind: str
    filename: str
    member: str
    fields: tuple[str, ...]
    url: str
    bytes: int | None

    @property
    def artifact_key(self) -> str:
        """Return the stable logical evidence key for this publisher object."""
        return f"fec-pilot-{PILOT_CYCLE}-{self.kind}"


PILOT_FILES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "candidate",
        "cn24.zip",
        "cn.txt",
        (
            "cand_id",
            "cand_name",
            "cand_pty_affiliation",
            "cand_election_yr",
            "cand_office_st",
            "cand_office",
            "cand_office_district",
            "cand_ici",
            "cand_status",
            "cand_pcc",
            "cand_st1",
            "cand_st2",
            "cand_city",
            "cand_st",
            "cand_zip",
        ),
    ),
    (
        "committee",
        "cm24.zip",
        "cm.txt",
        (
            "cmte_id",
            "cmte_nm",
            "tres_nm",
            "cmte_st1",
            "cmte_st2",
            "cmte_city",
            "cmte_st",
            "cmte_zip",
            "cmte_dsgn",
            "cmte_tp",
            "cmte_pty_affiliation",
            "cmte_filing_freq",
            "org_tp",
            "connected_org_nm",
            "cand_id",
        ),
    ),
    (
        "linkage",
        "ccl24.zip",
        "ccl.txt",
        (
            "cand_id",
            "cand_election_yr",
            "fec_election_yr",
            "cmte_id",
            "cmte_tp",
            "cmte_dsgn",
            "linkage_id",
        ),
    ),
    (
        "pas2",
        "pas224.zip",
        "itpas2.txt",
        (
            "cmte_id",
            "amndt_ind",
            "rpt_tp",
            "transaction_pgi",
            "image_num",
            "transaction_tp",
            "entity_tp",
            "name",
            "city",
            "state",
            "zip_code",
            "employer",
            "occupation",
            "transaction_dt",
            "transaction_amt",
            "other_id",
            "cand_id",
            "tran_id",
            "file_num",
            "memo_cd",
            "memo_text",
            "sub_id",
        ),
    ),
)


def official_pilot_files(
    size_probe: Callable[[str], RemoteObject] = remote_size,
) -> tuple[FECBulkFile, ...]:
    """Discover exactly the four official 2023--2024 pilot objects."""
    files: list[FECBulkFile] = []
    for kind, filename, member, fields in PILOT_FILES:
        url = f"{FEC_BULK_BASE}/{PILOT_CYCLE}/{filename}"
        probe = size_probe(url)
        if probe.url != url:
            raise ValueError(f"FEC size probe returned a different URL for {filename}")
        files.append(FECBulkFile(kind, filename, member, fields, url, probe.bytes))
    return tuple(files)
