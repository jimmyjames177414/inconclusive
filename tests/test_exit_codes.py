"""Exit codes 0 / 1 / 2 must be distinct, and 3 must never be a verdict.

This is the interface CI depends on. If these collapse, the third verdict has no way of
reaching a pipeline and the whole tool is decoration.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from inconclusive.cli import main
from inconclusive.verdict import EXIT_TOOL_ERROR, Verdict

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CONTRACT = EXAMPLES / "safe-pr-workflow.yaml"


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    code = main(list(argv), stdout=out)
    return code, out.getvalue()


def test_the_three_verdicts_map_to_three_distinct_codes() -> None:
    codes = {verdict: verdict.exit_code for verdict in Verdict}
    assert sorted(codes.values()) == [0, 1, 2]
    assert len(set(codes.values())) == 3


def test_tool_error_code_is_not_a_verdict_code() -> None:
    assert EXIT_TOOL_ERROR not in {v.exit_code for v in Verdict}


@pytest.mark.parametrize(
    ("trace_name", "expected_code", "expected_word"),
    [
        ("pr-success.json", 0, "TRUE"),
        ("pr-merge-without-tests.json", 1, "FALSE"),
        ("pr-truncated.json", 2, "INCONCLUSIVE"),
    ],
)
def test_demo_traces_produce_all_three_codes(
    trace_name: str, expected_code: int, expected_word: str
) -> None:
    code, output = run("verify", str(CONTRACT), str(EXAMPLES / "traces" / trace_name))
    assert code == expected_code
    assert output.splitlines()[0].startswith(expected_word)
    assert f"exit {expected_code}" in output


def test_the_three_demo_runs_really_do_differ() -> None:
    """Belt and braces: assert the codes are pairwise distinct, not just individually right."""
    codes = [
        run("verify", str(CONTRACT), str(EXAMPLES / "traces" / name))[0]
        for name in ("pr-success.json", "pr-merge-without-tests.json", "pr-truncated.json")
    ]
    assert len(set(codes)) == 3, codes


def test_a_missing_trace_file_is_a_tool_error_not_a_false_verdict() -> None:
    code, _ = run("verify", str(CONTRACT), str(EXAMPLES / "traces" / "nope.json"))
    assert code == EXIT_TOOL_ERROR


def test_a_malformed_contract_is_a_tool_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text('version: 0.1\nalways:\n  - tool.invoked("x")\n', encoding="utf-8")
    code, _ = run("verify", str(bad), str(EXAMPLES / "traces" / "pr-success.json"))
    assert code == EXIT_TOOL_ERROR


@pytest.mark.parametrize(
    "argv",
    [
        ("verify", "contract.yaml"),
        ("verify", "contract.yaml", "trace.json", "--explan"),
        ("verify", "contract.yaml", "trace.json", "--format", "yaml"),
        ("verfy", "contract.yaml", "trace.json"),
    ],
)
def test_a_mistyped_command_is_a_tool_error_not_inconclusive(argv: tuple[str, ...]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(list(argv))
    assert exc.value.code == EXIT_TOOL_ERROR


def test_files_that_are_not_utf8_are_tool_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_bytes('{"trace_id": "café", "events": []}'.encode("latin-1"))
    good = EXAMPLES / "traces" / "pr-success.json"
    for argv in (
        (str(CONTRACT), str(bad)),
        (str(CONTRACT), str(bad), "--trace-format", "json"),
        (str(CONTRACT), str(bad), "--trace-format", "otel"),
        (str(bad), str(good)),
    ):
        code, output = run("verify", *argv)
        assert code == EXIT_TOOL_ERROR
        assert output == ""
        assert "bad.json: not valid UTF-8" in capsys.readouterr().err


def test_a_crash_is_a_tool_error_not_a_false_verdict(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def crash(*_: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("inconclusive.cli.verify", crash)
    code, _ = run("verify", str(CONTRACT), str(EXAMPLES / "traces" / "pr-success.json"))
    assert code == EXIT_TOOL_ERROR
    assert "RuntimeError: boom" in capsys.readouterr().err


def test_json_output_carries_the_same_exit_code() -> None:
    import json

    code, output = run(
        "verify", str(CONTRACT), str(EXAMPLES / "traces" / "pr-truncated.json"), "--format", "json"
    )
    payload = json.loads(output)
    assert code == 2
    assert payload["exit_code"] == 2
    assert payload["verdict"] == "inconclusive"
