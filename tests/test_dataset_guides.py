"""The dataset guides: every guide is in the index and every link leads to a file."""

from __future__ import annotations

import re
from pathlib import Path

GUIDES = Path(__file__).parents[1] / "docs" / "datasets"


def test_the_index_lists_every_guide() -> None:
    index = (GUIDES / "README.md").read_text(encoding="utf-8")
    assert not [path.name for path in sorted(GUIDES.glob("*.md")) if path.name != "README.md" and f"]({path.name})" not in index]


def test_every_link_to_a_file_works() -> None:
    broken = []
    for guide in sorted(GUIDES.glob("*.md")):
        for target in re.findall(r"\]\(([^)\s]+)\)", guide.read_text(encoding="utf-8")):
            if not re.match(r"https?://|#", target) and not (guide.parent / target.split("#")[0]).exists():
                broken.append(f"{guide.name}: {target}")
    assert not broken


def test_every_command_in_a_guide_exists() -> None:
    import typer

    from opendiscourse_research.cli import app

    known = set(typer.main.get_command(app).commands)  # type: ignore[attr-defined]
    text = "\n".join(path.read_text(encoding="utf-8") for path in GUIDES.glob("*.md"))
    assert not sorted(set(re.findall(r"research-db ([a-z][a-z0-9-]+)", text)) - known)
