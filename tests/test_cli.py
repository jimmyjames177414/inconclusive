"""Command line behaviour beyond exit codes."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from inconclusive.cli import main
from inconclusive.verdict import EXIT_TOOL_ERROR

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CONTRACT = EXAMPLES / "safe-pr-workflow.yaml"
TRACES = EXAMPLES / "traces"


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    return main(list(argv), stdout=out), out.getvalue()


def test_text_report_lists_every_clause() -> None:
    _, output = run("verify", str(CONTRACT), str(TRACES / "pr-success.json"))
    assert output.count("TRUE") >= 6
    assert "6 true, 0 false, 0 inconclusive" in output


def test_explain_is_off_by_default_but_advertised() -> None:
    _, plain = run("verify", str(CONTRACT), str(TRACES / "pr-truncated.json"))
    assert "re-run with --explain" in plain
    assert "would settle:" not in plain

    _, explained = run("verify", str(CONTRACT), str(TRACES / "pr-truncated.json"), "--explain")
    assert "would settle:" in explained
    assert "re-run with --explain" not in explained


def test_a_report_that_names_a_step_says_where_counting_starts(tmp_path: Path) -> None:
    note = "step numbers start at 0"
    _, settled = run("verify", str(CONTRACT), str(TRACES / "pr-success.json"))
    assert "settled at step 4" in settled
    assert note in settled

    budget = tmp_path / "budget.yaml"
    budget.write_text("version: 0.1\nbudget:\n  dollars: 0.5\n", encoding="utf-8")
    _, plain = run("verify", str(budget), str(TRACES / "pr-truncated.json"))
    assert note not in plain
    _, explained = run("verify", str(budget), str(TRACES / "pr-truncated.json"), "--explain")
    assert "at steps 0-5" in explained
    assert note in explained


def test_every_inconclusive_clause_in_the_demo_is_explained() -> None:
    _, output = run(
        "verify", str(CONTRACT), str(TRACES / "pr-truncated.json"), "--explain", "--format", "json"
    )
    payload = json.loads(output)
    inconclusive = [c for c in payload["clauses"] if c["verdict"] == "inconclusive"]
    assert inconclusive
    for clause in inconclusive:
        assert clause["reasons"], clause["label"]
        for reason in clause["reasons"]:
            assert reason["would_settle"].strip()


def test_settled_clauses_carry_no_reasons_in_json() -> None:
    _, output = run("verify", str(CONTRACT), str(TRACES / "pr-success.json"), "--format", "json")
    payload = json.loads(output)
    assert all(c["reasons"] == [] for c in payload["clauses"])


def test_json_records_which_reading_was_used() -> None:
    _, open_output = run(
        "verify", str(CONTRACT), str(TRACES / "pr-truncated.json"), "--format", "json"
    )
    _, closed_output = run(
        "verify", str(CONTRACT), str(TRACES / "pr-success.json"), "--format", "json"
    )
    assert json.loads(open_output)["semantics"]["reading"] == "open"
    assert json.loads(closed_output)["semantics"]["reading"] == "closed"


def test_otel_traces_are_detected_and_verified() -> None:
    code, output = run("verify", str(CONTRACT), str(TRACES / "otel-genai-spans.json"))
    assert code == 2
    assert "termination truncated" in output


def test_trace_format_can_be_forced() -> None:
    code, _ = run(
        "verify",
        str(CONTRACT),
        str(TRACES / "otel-genai-spans.json"),
        "--trace-format",
        "json",
    )
    assert code == EXIT_TOOL_ERROR


def test_predicates_command_lists_the_vocabulary() -> None:
    code, output = run("predicates")
    assert code == 0
    for name in (
        "tool.called",
        "tool.failed",
        "file.written",
        "http.request",
        "secrets.exposed",
        "cost.exceeded",
        "steps.exceeded",
        "json.path",
        "json.equals",
    ):
        assert name in output


def test_version_flag() -> None:
    from inconclusive import __version__

    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__


def test_no_subcommand_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == EXIT_TOOL_ERROR
