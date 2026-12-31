"""Studies are found by the bills they name, and by nothing else."""

from __future__ import annotations

from pathlib import Path

import pytest

from opendiscourse_research.web.studies import studies_of_bill


@pytest.mark.unit
def test_a_study_is_found_by_each_bill_it_names_and_the_newest_comes_first(tmp_path: Path) -> None:
    (tmp_path / "2026-01-02-old.md").write_text("# An old question?\n\nDate: 2026-01-02\nBills: 111 HR 3590, 117 hr 5376\n")
    (tmp_path / "2026-03-04-new.md").write_text("# A new question?\n\nBills: 111 HR 3590\n")
    (tmp_path / "2026-05-06-other.md").write_text("# Another\n\nThis mentions 111 HR 3590 only in its text.\n" + "\n" * 20 + "Bills: 111 HR 3590\n")
    assert [s["title"] for s in studies_of_bill(111, "hr", "3590", tmp_path)] == ["A new question?", "An old question?"]
    [found] = studies_of_bill(117, "HR", "5376", tmp_path)
    assert (found["date"], found["url"].rsplit("/", 1)[1]) == ("2026-01-02", "2026-01-02-old.md")
    assert studies_of_bill(111, "hr", "359", tmp_path) == studies_of_bill(111, "s", "3590", tmp_path) == []
    assert studies_of_bill(111, "hr", "3590", tmp_path / "absent") == []
