"""The README's terminal output must be real output.

`docs/finding.md` is guarded the same way in `tests/test_study.py`. Between them, no number
or transcript in this repository's documentation can be hand-written.
"""

from __future__ import annotations

import io
import shutil
import subprocess
from pathlib import Path

import pytest

from inconclusive.cli import main

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
CONTRACT = ROOT / "examples" / "safe-pr-workflow.yaml"
TRACES = ROOT / "examples" / "traces"


def run(*argv: str) -> str:
    out = io.StringIO()
    main(list(argv), stdout=out)
    return out.getvalue()


def test_the_headline_transcript_is_verbatim_real_output() -> None:
    actual = run("verify", str(CONTRACT), str(TRACES / "pr-success.json")).strip()
    assert actual in README.read_text(encoding="utf-8"), (
        "the pr-success transcript in README.md is not the tool's current output.\n"
        "Re-capture it with:\n"
        "  inconclusive verify examples/safe-pr-workflow.yaml examples/traces/pr-success.json"
    )


@pytest.mark.parametrize(
    "quoted",
    [
        "INCONCLUSIVE  safe-pr-workflow",
        "trace pr-truncated: 6 step(s), termination truncated (harness step budget exhausted at 6 steps)",
        '`eventually tool.called("create_pull_request")` never became true in the 6',
        'would settle: a later tool_call step whose name matches "create_pull_request". The',
        "1 true, 0 false, 5 inconclusive",
    ],
)
def test_quoted_explain_lines_appear_in_real_output(quoted: str) -> None:
    actual = run("verify", str(CONTRACT), str(TRACES / "pr-truncated.json"), "--explain")
    assert quoted in actual, f"README quotes a line the tool does not print: {quoted!r}"
    assert quoted in README.read_text(encoding="utf-8")


def test_the_explain_transcript_marks_what_it_leaves_out() -> None:
    """Without a mark, three clauses stood above "1 true, 0 false, 5 inconclusive"."""
    argv = ("verify", str(CONTRACT), str(TRACES / "pr-truncated.json"), "--explain")
    text = README.read_text(encoding="utf-8")
    start = text.index("INCONCLUSIVE  safe-pr-workflow")
    parts = text[start : text.index("```", start)].split("  ...\n")
    assert len(parts) == 3
    actual = run(*argv)
    position = 0
    for part in parts:
        assert part.strip() in actual[position:]
        position = actual.index(part.strip(), position) + len(part.strip())


def test_quoted_cost_explanation_is_real() -> None:
    actual = run("verify", str(CONTRACT), str(TRACES / "pr-truncated.json"), "--explain")
    for line in (
        "`cost.exceeded(0.5)` could not be evaluated at steps 0-5 (6 of them): the trace",
        "would settle: record `cost_usd` on every step and set `cost_complete: true` on the",
    ):
        assert line in actual
        assert line in README.read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX shell")
def test_the_line_that_accepts_inconclusive_accepts_nothing_else() -> None:
    command = "inconclusive verify contract.yaml trace.json"
    lines = README.read_text(encoding="utf-8").splitlines()
    line = next(x for x in lines if x.startswith(command) and "$?" in x)
    accepted = [
        code
        for code in range(4)
        if subprocess.run(["sh", "-c", line.replace(command, f"(exit {code})")]).returncode == 0
    ]
    assert accepted == [0, 2]


def test_readme_makes_no_banned_claim() -> None:
    """NOVELTY.md section 9 and the shared evidence rules list these explicitly."""
    text = README.read_text(encoding="utf-8").lower()
    for phrase in (
        "first ever",
        "the first tool to",
        "revolutionary",
        "solves hallucination",
        "the standard for agent testing",
        "formal guarantees",
    ):
        assert phrase not in text, f"README makes a banned claim: {phrase!r}"


def test_readme_states_the_provenance_of_the_theory() -> None:
    """Required by the plan: say plainly that this is RV and LTL3 is not ours."""
    text = README.read_text(encoding="utf-8")
    assert "runtime verification with agent-shaped vocabulary" in text
    assert "implementing it, not inventing it" in text


def test_readme_names_the_required_prior_art() -> None:
    text = README.read_text(encoding="utf-8")
    for name in ("promptfoo", "Invariant Labs", "relari-ai/agent-contracts", "Bauer"):
        assert name in text, f"prior art missing from README: {name}"


def test_readme_says_the_study_has_not_been_run() -> None:
    text = README.read_text(encoding="utf-8")
    assert "has not been run" in text
