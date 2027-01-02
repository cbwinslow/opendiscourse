"""Ordered, resumable federal Congress refresh orchestrator (R6).

Runs the existing portable federal Connectors and post-load linkers in strict
dependency order:

1. ``legislators`` — BioGuide identities, terms, offices, and social history
2. ``committees`` — current committee and subcommittee assignments
3. ``billstatus`` — GovInfo BILLSTATUS metadata, actions, sponsors, laws, CBO
4. ``bill_text`` — GovInfo BILLS XML full text versions
5. ``house_votes`` — House Clerk official roll-call XML
6. ``senate_votes`` — Senate.gov official roll-call XML
7. ``link_bills`` — link House + Senate (direct & amendment) roll calls to bills
8. ``classify_votes`` — versioned ``vote_kind`` classification
9. ``nominations``, ``treaties``, ``treaty_amendments`` and ``amendment_texts`` — Senate executive business, and the addresses of the amendments'
   texts, from Congress.gov; late, and left out without a ``CONGRESS_API_KEY``, because nothing else needs them
10. ``amendment_words`` — the words of the Senate amendments, cut out of the Congressional Record issues already held
11. ``laws`` — the texts of new laws from GovInfo, which publishes them one to several weeks after signing; only from the 113th Congress,
    because older laws come in yearly volumes that no longer change

Every Congress has its own run of steps 3 to 11, the oldest first. A new Congress, for which the publishers have nothing yet, or
whose files fail, can therefore not hold up the one before it. Without ``--congress`` the date decides which Congresses are refreshed
(``congress_calendar.congresses_to_refresh``), so nobody has to change a number every two years.

Designed to run identically on any citizen's checkout (using ``sys.executable -m
opendiscourse_research.cli`` so no machine-specific paths are embedded). Each
step is independently idempotent; callers can pass ``--dry-run`` to inspect the
exact command plan without downloading a single byte, or ``--skip`` to resume.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from ..config import settings
from ..congress_calendar import congresses_to_refresh

STEP_ORDER: tuple[str, ...] = (
    "legislators",
    "committees",
    "billstatus",
    "bill_text",
    "house_votes",
    "senate_votes",
    "link_bills",
    "classify_votes",
    "nominations",
    "treaties",
    "treaty_amendments",
    "amendment_texts",
    "amendment_words",
    "laws",
)
FIRST_CONGRESS_OF_SINGLE_LAWS = 113
NEEDS_KEY = frozenset({"nominations", "treaties", "treaty_amendments", "amendment_texts"})


@dataclass(frozen=True)
class RefreshStep:
    """One ordered refresh step and the exact CLI argv that executes it."""

    name: str
    argv: tuple[str, ...]
    network: bool
    congress: int | None = None  # None: needed by every Congress, so its failure stops them all


def build_refresh_plan(
    congresses: Sequence[int] | None = None,
    *,
    skip: Sequence[str] = (),
    python_executable: str | None = None,
    has_key: bool | None = None,
) -> list[RefreshStep]:
    """Build the ordered list of refresh steps for the selected Congresses (default: what the date asks for)."""
    congresses = congresses_to_refresh() if congresses is None else congresses
    unknown = sorted(set(skip) - set(STEP_ORDER))
    if unknown:
        raise ValueError(f"unknown refresh step(s): {', '.join(unknown)}")
    if not congresses:
        raise ValueError("at least one Congress is required")
    for c in congresses:
        if c < 108:
            raise ValueError(
                f"Congress {c} is outside the GovInfo/official-votes refresh range (108+)"
            )

    py = python_executable or sys.executable
    base = (py, "-m", "opendiscourse_research.cli")
    steps = [
        RefreshStep("legislators", (*base, "load-legislators"), network=True),
        RefreshStep("committees", (*base, "sync-committee-membership"), network=True),
    ]
    for c in sorted(set(congresses)):
        flag = ("--congress", str(c))
        steps += [
            RefreshStep("billstatus", (*base, "sync-billstatus", *flag), True, c),
            RefreshStep("bill_text", (*base, "sync-bill-text", *flag), True, c),
            RefreshStep("house_votes", (*base, "sync-votes", "--chamber", "house", *flag), True, c),
            RefreshStep("senate_votes", (*base, "sync-votes", "--chamber", "senate", *flag), True, c),
            RefreshStep("link_bills", (*base, "link-vote-bills", *flag), False, c),
            RefreshStep("classify_votes", (*base, "classify-votes"), False, c),
            RefreshStep("nominations", (*base, "sync-executive-business", "nomination", *flag), True, c),
            RefreshStep("treaties", (*base, "sync-executive-business", "treaty", *flag), True, c),
            RefreshStep("treaty_amendments", (*base, "sync-executive-business", "amendment", *flag), True, c),
            RefreshStep("amendment_texts", (*base, "sync-executive-business", "amendment-text", *flag), True, c),
            RefreshStep("amendment_words", (*base, "load-amendment-words", *flag), False, c),
        ]
        if c >= FIRST_CONGRESS_OF_SINGLE_LAWS:
            steps.append(RefreshStep("laws", (*base, "sync-laws", *flag), True, c))
    skip_set = set(skip)
    if not (bool(settings.congress_api_key) if has_key is None else has_key):
        skip_set |= NEEDS_KEY
    return [step for step in steps if step.name not in skip_set]


def _default_runner(argv: Sequence[str]) -> tuple[int, str, str]:
    completed = subprocess.run(
        list(argv),
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode, completed.stdout, completed.stderr


def _not_published_yet(stdout: str) -> list[int]:
    """The Congresses a step reports as having nothing published yet, so that the daily report says so."""
    try:
        report = json.loads(stdout)
    except ValueError:
        return []
    return list(report.get("not_published_yet") or []) if isinstance(report, dict) else []


def run_refresh_congress(
    congresses: Sequence[int] | None = None,
    *,
    skip: Sequence[str] = (),
    dry_run: bool = False,
    stop_on_error: bool = True,
    runner: Callable[[Sequence[str]], tuple[int, str, str]] = _default_runner,
) -> dict[str, Any]:
    """Execute (or preview) the ordered federal Congress refresh pipeline."""
    congresses = congresses_to_refresh() if congresses is None else congresses
    plan = build_refresh_plan(congresses, skip=skip)
    if dry_run:
        return {
            "dry_run": True,
            "congresses": sorted(set(congresses)),
            "status": "planned",
            "steps": [
                {"name": s.name, "congress": s.congress, "network": s.network, "argv": list(s.argv), "status": "planned"}
                for s in plan
            ],
        }

    results: list[dict[str, Any]] = []
    any_failed = False
    any_partial = False

    stopped: set[int] = set()
    for step in plan:
        if step.congress in stopped:
            continue
        started = time.monotonic()
        rc, stdout, stderr = runner(step.argv)
        elapsed = round(time.monotonic() - started, 2)
        if rc == 0:
            status = "succeeded"
        elif rc == 2:
            status = "partial"
            any_partial = True
        else:
            status = "failed"
            any_failed = True
        entry: dict[str, Any] = {
            "name": step.name,
            "congress": step.congress,
            "network": step.network,
            "status": status,
            "exit_code": rc,
            "elapsed_seconds": elapsed,
        }
        if status != "succeeded":
            tail = (stderr or stdout).strip().splitlines()[-5:]
            entry["error_tail"] = "\n".join(tail)
        elif waiting := _not_published_yet(stdout):
            entry["not_published_yet"] = waiting
        results.append(entry)
        if status == "failed" and stop_on_error:
            if step.congress is None:
                break
            stopped.add(step.congress)

    overall = "failed" if any_failed else ("partial" if any_partial else "succeeded")
    return {
        "dry_run": False,
        "congresses": sorted(set(congresses)),
        "status": overall,
        "steps": results,
    }
