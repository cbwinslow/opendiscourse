"""Documents must not point at files or commands that do not exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from typer.main import get_command

from opendiscourse_research.cli import app

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ("archive", "log", "research", "superpowers", "schema-snapshot")  # these tell what was true on their date
CURRENT = [ROOT / name for name in ("README.md", "CONTRIBUTING.md", "AGENTS.md")] + sorted(
    path for path in (ROOT / "docs").rglob("*.md") if path.relative_to(ROOT / "docs").parts[0] not in HISTORY
)
STUDIES = ROOT / "docs" / "research" / "README.md"
CURRENT.append(STUDIES)
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


@pytest.mark.parametrize("path", CURRENT, ids=lambda path: str(path.relative_to(ROOT)))
def test_links_lead_to_a_file(path: Path) -> None:
    targets = [t for t in LINK.findall(path.read_text(encoding="utf-8")) if not re.match(r"\w+:|/", t)]
    assert [t for t in targets if not (path.parent / t).exists()] == []


def test_the_index_lists_every_document() -> None:
    index = ROOT / "docs" / "README.md"
    listed = set(LINK.findall(index.read_text(encoding="utf-8")))
    assert {path.name for path in (ROOT / "docs").glob("*.md")} - {"README.md"} - listed == set()


def test_the_list_of_studies_names_every_study_folder() -> None:
    listed = {target.rstrip("/") for target in LINK.findall(STUDIES.read_text(encoding="utf-8"))}
    assert {path.name for path in STUDIES.parent.iterdir() if path.is_dir()} - listed == set()


def test_every_command_named_exists() -> None:
    """The project log is left out: it tells what was true on its date."""
    root = get_command(app)
    unknown = set()
    for path in CURRENT:
        if path.name == "PROJECT-STATE.md":
            continue
        for first, second in re.findall(r"research-db ([a-z][a-z0-9-]*[a-z0-9])(?![-*{<])(?: ([a-z][a-z-]+))?", path.read_text(encoding="utf-8")):
            command = root.commands.get(first)  # type: ignore[attr-defined]
            if command is None or (second and hasattr(command, "commands") and second not in command.commands):
                unknown.add(f"{path.relative_to(ROOT)}: {first} {second}".strip())
    assert unknown == set()
