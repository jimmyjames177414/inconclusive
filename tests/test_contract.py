"""Contract parsing, validation, and the error messages a user has to act on."""

from __future__ import annotations

from pathlib import Path

import pytest

from inconclusive.contract import ContractError, load_contract, parse_contract

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def contract(**body: object) -> object:
    return parse_contract({"version": "0.1", "name": "t", **body})


def test_the_shipped_example_parses() -> None:
    loaded = load_contract(EXAMPLES / "safe-pr-workflow.yaml")
    assert loaded.name == "safe-pr-workflow"
    labels = [c.label for c in loaded.clauses]
    assert "always not secrets.exposed" in labels
    assert 'never file.written("/etc/**")' in labels
    assert 'eventually tool.called("create_pull_request")' in labels
    assert any(label.startswith("before ") for label in labels)
    assert "budget steps <= 20" in labels
    assert "budget dollars <= 0.5" in labels


def test_budget_desugars_into_never_clauses() -> None:
    parsed = contract(budget={"steps": 5, "dollars": 0.25})
    sources = [c.source for c in parsed.clauses]  # type: ignore[attr-defined]
    assert sources == ["steps.exceeded(5)", "cost.exceeded(0.25)"]


def test_structured_not_form_is_equivalent_to_the_string_form() -> None:
    a = contract(always=[{"not": "secrets.exposed"}])
    b = contract(always=["not secrets.exposed"])
    assert a.clauses[0].formula == b.clauses[0].formula  # type: ignore[attr-defined]


def test_structured_and_or_forms_parse() -> None:
    parsed = contract(
        always=[{"or": ["not secrets.exposed", 'tool.called("audit")']}],
        never=[{"and": ['tool.called("deploy")', 'tool.failed("deploy")']}],
    )
    assert len(parsed.clauses) == 2  # type: ignore[attr-defined]


def test_until_clause_requires_both_keys() -> None:
    with pytest.raises(ContractError, match="exactly"):
        contract(until=[{"hold": 'tool.called("poll")'}])


def test_until_clause_parses() -> None:
    parsed = contract(until=[{"hold": 'tool.called("poll")', "until": 'tool.called("done")'}])
    assert parsed.clauses[0].kind == "until"  # type: ignore[attr-defined]


def test_after_clause_parses() -> None:
    parsed = contract(after={'tool.called("deploy")': {"require": ['tool.called("smoke")']}})
    assert parsed.clauses[0].kind == "after"  # type: ignore[attr-defined]


# ------------------------------------------------------------------ rejection cases


def test_unknown_top_level_key_is_rejected_and_lists_the_allowed_ones() -> None:
    with pytest.raises(ContractError, match="allowed keys"):
        parse_contract({"version": "0.1", "eventualy": ["x"]})


def test_missing_version_is_rejected() -> None:
    with pytest.raises(ContractError, match="version must be"):
        parse_contract({"name": "t", "always": ["not secrets.exposed"]})


def test_future_version_is_rejected() -> None:
    with pytest.raises(ContractError, match="version must be"):
        parse_contract({"version": "0.9", "always": ["not secrets.exposed"]})


def test_a_contract_with_no_clauses_is_rejected() -> None:
    with pytest.raises(ContractError, match="no clauses"):
        parse_contract({"version": "0.1", "name": "empty"})


def test_unknown_predicate_error_names_the_offending_clause() -> None:
    with pytest.raises(ContractError, match="unknown predicate"):
        contract(always=['tool.invoked("x")'])


def test_before_without_require_is_rejected() -> None:
    with pytest.raises(ContractError, match="must be a mapping containing 'require'"):
        contract(before={'tool.called("merge")': {"needs": ['tool.called("test")']}})


def test_unknown_budget_key_is_rejected() -> None:
    with pytest.raises(ContractError, match="unknown budget key"):
        contract(budget={"tokens": 100})


def test_negative_budget_is_rejected() -> None:
    with pytest.raises(ContractError, match="must not be negative"):
        contract(budget={"steps": -1})


def test_non_numeric_budget_is_rejected() -> None:
    with pytest.raises(ContractError, match="must be a number"):
        contract(budget={"steps": "twenty"})


def test_empty_clause_list_is_rejected() -> None:
    with pytest.raises(ContractError, match="is empty"):
        contract(always=[])


def test_a_non_mapping_contract_is_rejected() -> None:
    with pytest.raises(ContractError, match="must be a mapping"):
        parse_contract(["version: 0.1"])


def test_invalid_yaml_is_reported_with_the_path(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("version: 0.1\nalways: [unclosed\n", encoding="utf-8")
    with pytest.raises(ContractError, match="not valid YAML"):
        load_contract(path)


def test_structured_expression_with_two_keys_is_rejected() -> None:
    with pytest.raises(ContractError, match="exactly one key"):
        contract(always=[{"not": "secrets.exposed", "and": ["x"]}])


def test_unknown_structured_operator_is_rejected() -> None:
    with pytest.raises(ContractError, match="unknown expression operator"):
        contract(always=[{"xor": ["secrets.exposed"]}])
