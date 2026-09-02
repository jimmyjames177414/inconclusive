"""The shipped schemas must actually describe the shipped files and the real output.

A schema nobody validates against is documentation that drifts. These tests run the real
CLI over the real examples and validate the result, so the schemas cannot fall behind.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from inconclusive.cli import main

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
EXAMPLES = ROOT / "examples"
TRACES = EXAMPLES / "traces"


def schema(name: str) -> Draft202012Validator:
    payload = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(payload)
    return Draft202012Validator(payload)


def errors(validator: Draft202012Validator, instance: object) -> list[str]:
    return [f"{list(e.path)}: {e.message}" for e in validator.iter_errors(instance)]


@pytest.mark.parametrize("name", ["pr-success", "pr-truncated", "pr-merge-without-tests"])
def test_example_traces_validate(name: str) -> None:
    instance = json.loads((TRACES / f"{name}.json").read_text(encoding="utf-8"))
    assert errors(schema("trace"), instance) == []


def test_example_contract_validates() -> None:
    instance = yaml.safe_load((EXAMPLES / "safe-pr-workflow.yaml").read_text(encoding="utf-8"))
    assert errors(schema("contract"), instance) == []


@pytest.mark.parametrize("name", ["pr-success", "pr-truncated", "pr-merge-without-tests"])
def test_real_cli_output_validates(name: str) -> None:
    out = io.StringIO()
    main(
        [
            "verify",
            str(EXAMPLES / "safe-pr-workflow.yaml"),
            str(TRACES / f"{name}.json"),
            "--format",
            "json",
        ],
        stdout=out,
    )
    assert errors(schema("verdict"), json.loads(out.getvalue())) == []


def test_verdict_schema_admits_all_three_values() -> None:
    """Guard against a schema change that quietly reintroduces a binary verdict."""
    payload = json.loads((SCHEMAS / "verdict.schema.json").read_text(encoding="utf-8"))
    assert payload["$defs"]["verdict"]["enum"] == ["true", "false", "inconclusive"]
    assert payload["properties"]["exit_code"]["enum"] == [0, 1, 2]


def test_declared_reason_codes_match_the_schema() -> None:
    from inconclusive.ltl3.explain import REASON_CODES

    payload = json.loads((SCHEMAS / "verdict.schema.json").read_text(encoding="utf-8"))
    allowed = payload["$defs"]["reason"]["properties"]["code"]["enum"]
    assert sorted(allowed) == sorted(REASON_CODES)


def test_every_code_actually_emitted_is_declared() -> None:
    """Runtime check across the whole semantics table, not a scan of the source."""
    from conftest import make_trace
    from inconclusive.ltl3.explain import REASON_CODES, explain
    from test_ltl3 import CASES

    emitted = {
        reason.code
        for case in CASES
        for reason in explain(case.formula, make_trace(case.word, case.termination))
    }
    assert emitted, "the case table produced no explanations at all"
    assert emitted <= set(REASON_CODES), f"undeclared codes: {emitted - set(REASON_CODES)}"
