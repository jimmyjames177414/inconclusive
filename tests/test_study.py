"""The replication harness, and a guard that ``docs/finding.md`` reports what it measured.

The last test is the important one: it re-runs the study and asserts the exact output is
present verbatim in the finding document. A number in that document can therefore never be
stale, hand-edited, or invented -- if it does not match a live run, CI fails.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
STUDY_PATH = ROOT / "examples" / "replication" / "run_study.py"
CORPUS = ROOT / "examples" / "replication" / "corpus.json"
FINDING = ROOT / "docs" / "finding.md"


def load_study() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_study", STUDY_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["run_study"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def study() -> ModuleType:
    return load_study()


@pytest.fixture(scope="module")
def result(study: ModuleType) -> dict[str, object]:
    return study.run(CORPUS)


def test_every_corpus_case_produces_exactly_one_clause(result: dict[str, object]) -> None:
    """The corpus design says one clause per case; counts are meaningless otherwise."""
    import json

    cases = json.loads(CORPUS.read_text(encoding="utf-8"))["cases"]
    rows = result["rows"]
    assert isinstance(rows, list)
    assert len(rows) == len(cases)
    assert len({r["case_id"] for r in rows}) == len(cases)


def test_headline_numbers_are_recomputable_from_the_rows(result: dict[str, object]) -> None:
    rows = result["rows"]
    totals = result["totals"]
    assert isinstance(rows, list) and isinstance(totals, dict)
    assert totals["clauses"] == len(rows)
    assert totals["baseline_failures"] == sum(1 for r in rows if r["baseline"] == "fail")
    assert totals["reclassified_failures"] == sum(
        1 for r in rows if r["classification"] == "reclassified_failure"
    )
    assert totals["unconfirmed_passes"] == sum(
        1 for r in rows if r["classification"] == "unconfirmed_pass"
    )


def test_a_settled_violation_is_never_reclassified(result: dict[str, object]) -> None:
    """LTL3 must not soften a real failure. This is the property that makes it safe to adopt."""
    rows = result["rows"]
    assert isinstance(rows, list)
    for case_id in (
        "safety-violated-truncated",
        "safety-violated-completed",
        "ordering-violated-truncated",
        "liveness-unmet-completed",
    ):
        row = next(r for r in rows if r["case_id"] == case_id)
        assert row["baseline"] == "fail"
        assert row["ltl3"] == "false", f"{case_id} was softened to {row['ltl3']}"


def test_reclassification_only_happens_for_a_reason(result: dict[str, object]) -> None:
    """Every reclassified failure is either an open liveness clause or missing data."""
    rows = result["rows"]
    assert isinstance(rows, list)
    reclassified = [r for r in rows if r["classification"] == "reclassified_failure"]
    assert reclassified
    for row in reclassified:
        open_trace = row["termination"] in {"truncated", "unknown"}
        missing_data = "budget" in row["case_id"]
        assert open_trace or missing_data, row


def test_the_baseline_is_the_tool_under_the_closed_reading(study: ModuleType) -> None:
    """The comparison is honest only if both columns share parser, predicates and evaluator."""
    from inconclusive.verdict import Verdict

    assert study.binary_baseline(Verdict.TRUE) == "pass"
    assert study.binary_baseline(Verdict.FALSE) == "fail"
    assert study.binary_baseline(Verdict.INCONCLUSIVE) == "fail"


def test_finding_document_contains_the_verbatim_output_of_a_live_run(
    study: ModuleType, result: dict[str, object]
) -> None:
    """No number in docs/finding.md can be stale, hand-edited or invented."""
    rendered = study.render(result)
    finding = FINDING.read_text(encoding="utf-8")
    assert rendered in finding, (
        "docs/finding.md does not contain the current study output verbatim. "
        "Re-run: python examples/replication/run_study.py"
    )


def test_finding_document_states_the_corpus_is_synthetic() -> None:
    text = FINDING.read_text(encoding="utf-8").lower()
    assert "synthetic" in text
    assert "has not been run" in text
