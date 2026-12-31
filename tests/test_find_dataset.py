"""Finding data by subject: the best match first, stored data with its table and guide, plans named as plans, and no false match."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from opendiscourse_research.find_dataset import find_datasets, render_text


def _tree(root: Path) -> Path:
    inventory, guides = root / "inventory", root / "docs" / "datasets"
    for folder in (inventory / "fields", inventory / "charters", inventory / "contracts", guides):
        folder.mkdir(parents=True)

    def write(path: str, content: object) -> None:
        (inventory / path).write_text(yaml.safe_dump(content))

    write("sources.yaml", {"providers": [{"name": "Census", "datasets": [
        {"id": "census.poor", "title": "Poverty estimates", "notes": "Every county."}, {"id": "census.other", "title": "Trade", "notes": "Mentions poverty and each county once."}]}]})
    write("dataset-roadmap.yaml", {"datasets": [{"id": "x.planned", "title": "Poverty by county, planned", "status": "planned"}]})
    write("candidate-datasets.yaml", {"candidates": [{"id": "y.idea", "what": "county jails"}], "excluded": []})
    write("fields/census.poor.yaml", {"dataset": "census.poor", "fields": [
        {"name": "median household income", "where": "fact.poverty_estimate"}, {"name": "people_in_poverty", "where": "fact.poverty_estimate and fact.poverty_school"}, {"name": "phone_number", "status": "not_stored", "where": "fact.wrong"},
        {"name": "treasurer", "status": "whole_record_only", "reason": "Kept in stage.poor_row."}, {"name": "postal code", "status": "whole_record_only"}, {"name": "footnote", "status": "typed", "where": "the file"}],
        "capture": {"whole_record": "stage.poor_record.raw"}})
    write("charters/z.loans.yaml", {"source_id": "z.loans", "grain": "one row per loan", "coverage": {"vintages": ["Paycheck Protection Program"]}})
    write("charters/_template.yaml", {"source_id": "template", "grain": "paycheck"})
    (guides / "statistics.md").write_text("# Statistics\n\nUse `fact.poverty_estimate` and `fact.poverty_school`.\nChild poverty in each county, 2024.\n")
    (guides / "README.md").write_text("# Guides\npoverty county\n")
    return root


def test_the_best_match_comes_first_and_stored_data_with_its_table_and_guide(tmp_path: Path) -> None:
    found = find_datasets(["poverty", "county"], _tree(tmp_path))
    assert [(d["id"], d["state"]) for d in found["datasets"]] == [("x.planned", "needs_source"), ("census.poor", "stored"), ("census.other", "registered")], "words in the title count most"
    poor = found["datasets"][1]
    assert [f["name"] for f in poor["fields"]] == ["people_in_poverty"] and poor["tables"] == ["fact.poverty_estimate", "fact.poverty_school"] and poor["guides"] == ["docs/datasets/statistics.md"]
    assert [(g["path"], g["line"]) for g in found["guides"]] == [("docs/datasets/statistics.md", "Child poverty in each county, 2024.")]
    text = render_text(found)
    assert "    planned\n" in text and "not confirmed as stored" in text and "stored in fact.poverty_estimate, fact.poverty_school" in text


def test_a_field_is_never_given_a_table_that_does_not_hold_it(tmp_path: Path) -> None:
    root = _tree(tmp_path)

    def tables(word: str) -> list[str]:
        return find_datasets([word], root)["datasets"][0]["tables"]

    assert tables("treasurer") == ["stage.poor_row"] and tables("postal") == ["stage.poor_record"], "the table the reason names, else that of the whole record"
    assert tables("phone") == [] and tables("footnote") == []
    text = render_text(find_datasets(["phone"], root))
    assert "fields we do not store: phone_number" in text and "fact." not in text
    assert "names no table" in render_text(find_datasets(["footnote"], root))


def test_a_word_matches_at_its_start_and_a_field_name_with_underscores(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    assert [d["id"] for d in find_datasets(["people in pov"], root)["datasets"]] == ["census.poor"]
    assert find_datasets(["overty"], root)["datasets"] == [], "not in the middle of a word"
    assert [(d["id"], d["title"]) for d in find_datasets(["paycheck"], root)["datasets"]] == [("z.loans", "one row per loan")], "a charter counts, its template does not"


def test_what_holds_only_some_of_the_words_is_said_to(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    some = find_datasets(["paycheck", "zebra"], root)
    assert some["words_matched"] == 1 and render_text(some).startswith("Nothing holds all of these words. These hold 1 of the 2:")
    guide_only = find_datasets(["2024", "zebra"], root)
    assert guide_only["datasets"] == [] and guide_only["guides"] and render_text(guide_only).startswith("Nothing holds all")
    none = render_text(find_datasets(["zebra"], root))
    assert none.startswith("Nothing here holds 'zebra'") and "search_catalogs.py search zebra" in none
    with pytest.raises(ValueError, match="at least one word"):
        find_datasets([" "], root)


def test_the_real_lists_answer_common_questions() -> None:
    for words, dataset in ((["uninsured"], "census.sahie"), (["lobbying"], "senate.lda_lobbying"), (["median", "household", "income"], "census.saipe"), (["paycheck"], "sba.loans")):
        assert dataset in [d["id"] for d in find_datasets(words)["datasets"]], words
    from opendiscourse_research.cli import app

    result = CliRunner().invoke(app, ["find-dataset", "uninsured", "--json"])
    assert result.exit_code == 0 and "fact.health_insurance_estimate" in result.output
    capped = json.loads(CliRunner().invoke(app, ["find-dataset", "poverty", "county", "--limit", "1", "--json"]).output)
    assert len(capped["datasets"]) == len(capped["guides"]) == 1 < capped["datasets_found"]
