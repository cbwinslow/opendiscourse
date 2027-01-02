"""Story 3.2: politician-join sources are gated, and the gate is enforced."""

from __future__ import annotations

import copy

import pytest

from opendiscourse_research.catalog import load_inventory, validate_inventory
from opendiscourse_research.contracts import get_contract, load_contracts, validate_contracts
from opendiscourse_research.identitygate import (
    PERSON_JOIN_DATASETS,
    PersonJoinBlocked,
    person_join,
    require_person_join,
    validate_person_joins,
)


def _inventory(**gate: object) -> dict:
    """Real inventory with the FEC gate overridden (other optional ready gates are left out)."""
    inventory = copy.deepcopy(load_inventory())
    for provider in inventory["providers"]:
        for dataset in provider["datasets"]:
            if dataset["id"] == "fec.campaign_finance":
                dataset["person_join"] = {**dataset["person_join"], **gate}
            elif dataset["id"] == "disclosures.financial":  # ready in the real inventory; its contract is not passed in here
                dataset["person_join"] = {"state": "blocked", "key": "bioguide", "via": None, "blocked_by": ["test"]}
            elif dataset["id"] not in PERSON_JOIN_DATASETS:
                dataset.pop("person_join", None)  # optional gates are tested on their own
    return inventory


def test_shipped_inventory_validates() -> None:
    assert validate_inventory() == []


@pytest.mark.parametrize("dataset_id", ("elections.results",))
def test_every_unapproved_politician_source_is_blocked_with_reasons(dataset_id: str) -> None:
    gate = person_join(dataset_id)
    assert gate["state"] == "blocked" and gate["key"] == "bioguide"
    assert gate["blocked_by"], "a blocked gate must say what unblocks it"
    with pytest.raises(PersonJoinBlocked, match="blocked by"):
        require_person_join(dataset_id)


def test_fec_gate_is_ready_via_approved_contract() -> None:
    gate = require_person_join("fec.campaign_finance")
    assert gate["state"] == "ready"
    assert gate["key"] == "bioguide"
    assert gate["via"] == "fec"
    assert gate["contract"] == "fecsummary"


def test_house_trades_use_the_seat_bridge_and_an_approved_contract() -> None:
    gate = require_person_join("disclosures.financial")
    assert (gate["via"], gate["contract"], gate["key"]) == ("house_seat_term", "housetrades", "bioguide")


def test_fec_names_the_identifier_it_would_join_on() -> None:
    assert person_join("fec.campaign_finance")["via"] == "fec"


def test_undeclared_dataset_cannot_pass_the_runtime_gate() -> None:
    with pytest.raises(PersonJoinBlocked, match="declares no person_join"):
        require_person_join("census.acs_5")


def test_dropping_a_required_gate_is_an_error() -> None:
    inventory = _inventory()
    for provider in inventory["providers"]:
        for dataset in provider["datasets"]:
            dataset.pop("person_join", None) if dataset["id"] == "disclosures.financial" else None
    assert "disclosures.financial: must declare person_join" in validate_person_joins(inventory, [])


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"state": "maybe"}, "state must be one of"),
        ({"key": "full_name"}, "key must be bioguide"),
        ({"via": "full_name"}, "not a name"),
        ({"blocked_by": [], "state": "blocked"}, "non-empty blocked_by"),
    ],
)
def test_malformed_gate_is_rejected(override: dict, fragment: str) -> None:
    errors = validate_person_joins(_inventory(**override), [])
    assert any(fragment in e for e in errors), errors


def test_ready_needs_via_and_an_approved_contract() -> None:
    pending = [{"id": "fecjoin", "dataset": "fec.campaign_finance", "target": "core.x", "approval": "pending_review"}]
    errors = validate_person_joins(_inventory(state="ready", contract="fecjoin"), pending)
    assert any("approved contract" in e for e in errors)
    no_via = validate_person_joins(_inventory(state="ready", via=None, contract="fecjoin"), [])
    assert any("requires via" in e for e in no_via)
    approved = [{**pending[0], "approval": "approved"}]
    assert validate_person_joins(_inventory(state="ready", contract="fecjoin"), approved) == []


def test_ready_gate_passes_the_runtime_check() -> None:
    inventory = _inventory(state="ready", contract="fecjoin")
    assert require_person_join("fec.campaign_finance", inventory)["via"] == "fec"


def test_enabled_contract_may_not_write_core_while_blocked() -> None:
    contracts = [
        {"id": "a", "dataset": "fec.campaign_finance", "target": "stage.fec_row", "enabled": True},
        {"id": "b", "dataset": "fec.campaign_finance", "target": "fact.contribution", "enabled": True},
        {"id": "c", "dataset": "fec.campaign_finance", "target": "core.person", "enabled": False},
    ]
    errors = validate_person_joins(
        _inventory(state="blocked", blocked_by=["pending_review"]), contracts
    )
    assert len(errors) == 1 and "contract b writes fact.contribution" in errors[0]


def test_shipped_contracts_do_not_promote_blocked_sources() -> None:
    assert validate_person_joins() == []
    assert validate_contracts() == []


def test_fec_election_results_pending_contract_leaves_gate_blocked() -> None:
    gate = person_join("fec.election_results")
    assert gate["state"] == "blocked"
    assert gate["blocked_by"] == ["reviewed_join_contract"]
    with pytest.raises(PersonJoinBlocked, match="blocked by"):
        require_person_join("fec.election_results")
    contract = get_contract("fecelections")
    assert contract["dataset"] == "fec.election_results"
    assert contract["approval"] == "pending_review"
    assert contract["enabled"] is False
    assert contract["selection"]["identifier_namespace"] == "fec"
    assert contract["selection"]["target_key"] == "bioguide"
    assert contract["selection"]["name_matching"] is False
    # The shipped gate must not point at the pending contract yet.
    assert "contract" not in gate


def test_approving_the_fec_election_contract_requires_an_inventory_change() -> None:
    """Even an approved contract would not open the shipped blocked gate until the inventory changes."""
    contracts = [
        {**c, "approval": "approved", "enabled": True} if c["id"] == "fecelections" else c
        for c in load_contracts()
    ]
    errors = validate_person_joins(contracts=contracts)
    assert any("writes mart.mart_federal_election_results" in e for e in errors)
    with pytest.raises(PersonJoinBlocked):
        require_person_join("fec.election_results")
    ready = copy.deepcopy(load_inventory())
    for provider in ready["providers"]:
        for dataset in provider["datasets"]:
            if dataset["id"] == "fec.election_results":
                dataset["person_join"] = {"state": "ready", "key": "bioguide", "via": "fec", "contract": "fecelections"}
    assert validate_person_joins(ready, contracts) == []
    assert require_person_join("fec.election_results", ready)["contract"] == "fecelections"
