"""HTTP adapter for GovInfo congressional hearings (CHRG), zero authentication.

A hearing is a GovInfo package like a committee report: listed in a sitemap per year, with a MODS record and, for hearings of about
1993 on, a text. The hearings of 1957-1987 are scans; GovInfo serves their MODS record and a PDF, and answers the request for a text
with an error page sent as HTTP 200, which the shared client recognises.
"""

from __future__ import annotations

from typing import Any

from .govinfo_collection import Collection, GovInfoCollectionClient, PackageUnavailable

HEARINGS = Collection("CHRG", "govinfo_hearing", "html/{package}.htm", "{package}.htm", 1957, "Congressional committee hearings")

__all__ = ["HEARINGS", "GovInfoHearingsClient", "PackageUnavailable"]


class GovInfoHearingsClient(GovInfoCollectionClient):
    """Thin, polite HTTP adapter for the GovInfo CHRG collection."""

    def __init__(self, **options: Any) -> None:
        super().__init__(HEARINGS, **options)
