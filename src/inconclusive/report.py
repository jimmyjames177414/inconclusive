"""Run a contract against a trace and render the result.

Clause verdicts are combined with strong-Kleene conjunction: one false clause makes the
contract false even if others are unsettled, and otherwise a single unsettled clause makes
the whole contract inconclusive. That ordering matters -- a real violation must not be
downgraded to "don't know" just because something else was also unsettled.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from typing import Any

from ._version import __version__
from .contract import Clause, Contract
from .ltl3.eval import evaluate
from .ltl3.explain import Reason, explain
from .predicates.registry import VOCABULARY_VERSION
from .trace.events import Trace
from .verdict import Verdict, conjoin

VERDICT_ORDER = (Verdict.TRUE, Verdict.FALSE, Verdict.INCONCLUSIVE)

#: Clause labels are the user's own contract text, so they can be arbitrarily long. Past
#: this width the settle note moves to its own line instead of widening the report.
LABEL_WIDTH = 48


@dataclass(frozen=True)
class ClauseResult:
    clause: Clause
    verdict: Verdict
    settled_after: int | None
    reasons: tuple[Reason, ...]

    @property
    def settled_at_step(self) -> int | None:
        if self.settled_after is None or self.settled_after == 0:
            return None
        return self.settled_after - 1


@dataclass(frozen=True)
class Result:
    contract: Contract
    trace: Trace
    clauses: tuple[ClauseResult, ...]
    verdict: Verdict

    @property
    def exit_code(self) -> int:
        return self.verdict.exit_code

    def counts(self) -> dict[str, int]:
        return {v.value: sum(1 for c in self.clauses if c.verdict is v) for v in VERDICT_ORDER}


def verify(contract: Contract, trace: Trace) -> Result:
    """Evaluate every clause of ``contract`` against ``trace``."""
    results: list[ClauseResult] = []
    for clause in contract.clauses:
        evaluation = evaluate(clause.formula, trace)
        reasons = (
            tuple(explain(clause.formula, trace))
            if evaluation.verdict is Verdict.INCONCLUSIVE
            else ()
        )
        results.append(
            ClauseResult(
                clause=clause,
                verdict=evaluation.verdict,
                settled_after=evaluation.settled_after,
                reasons=reasons,
            )
        )
    return Result(
        contract=contract,
        trace=trace,
        clauses=tuple(results),
        verdict=conjoin(r.verdict for r in results),
    )


# ---------------------------------------------------------------------------- rendering


def render_text(result: Result, show_explain: bool = False) -> str:
    lines: list[str] = []
    lines.append(f"{result.verdict.value.upper()}  {result.contract.name}")
    lines.append(_trace_line(result.trace))
    lines.append("")

    width = min(max((len(c.clause.label) for c in result.clauses), default=0), LABEL_WIDTH)
    for clause_result in result.clauses:
        label = clause_result.clause.label
        note = _settle_note(clause_result)
        verdict = clause_result.verdict.value.upper()
        if len(label) <= width:
            lines.append(f"  {verdict:<14}{label:<{width}}  {note}".rstrip())
        else:
            # Long clause labels get their note on a continuation line rather than
            # pushing the report past a comfortable terminal width.
            lines.append(f"  {verdict:<14}{label}".rstrip())
            if note:
                lines.append(f"{' ' * 18}{note}")
        if show_explain and clause_result.reasons:
            lines.append("")
            for reason in clause_result.reasons:
                lines.extend(_wrap(reason.text, "      "))
                lines.extend(_wrap(f"would settle: {reason.would_settle}", "      "))
                lines.append("")

    while lines and not lines[-1]:
        lines.pop()

    counts = result.counts()
    lines.append("")
    lines.append(
        f"  {counts['true']} true, {counts['false']} false, {counts['inconclusive']} inconclusive"
    )
    if _names_a_step(result, show_explain):
        lines.append("  step numbers start at 0")
    if not show_explain and counts["inconclusive"]:
        lines.append("  re-run with --explain to see what would settle each one")
    lines.append("")
    lines.append(f"exit {result.exit_code}")
    return "\n".join(lines)


def _trace_line(trace: Trace) -> str:
    name = trace.trace_id or trace.source or "trace"
    reason = f" ({trace.termination_reason})" if trace.termination_reason else ""
    return f"trace {name}: {len(trace)} step(s), termination {trace.termination.value}{reason}"


def _settle_note(clause_result: ClauseResult) -> str:
    if clause_result.verdict is Verdict.INCONCLUSIVE:
        return ""
    step = clause_result.settled_at_step
    if step is not None:
        return f"settled at step {step}"
    if clause_result.settled_after == 0:
        return "settled before any step"
    return "at end of trace"


def _names_a_step(result: Result, show_explain: bool) -> bool:
    """Whether the report prints a step number, next to a step count that starts at 1."""
    return any(
        c.settled_at_step is not None
        or (show_explain and any(r.code == "unknown_predicate" for r in c.reasons))
        for c in result.clauses
    )


def _wrap(text: str, indent: str, width: int = 88) -> list[str]:
    return textwrap.wrap(text, width=width, initial_indent=indent, subsequent_indent=indent) or [
        indent + text
    ]


def to_dict(result: Result) -> dict[str, Any]:
    """Machine-readable result. Mirrors ``schemas/verdict.schema.json``."""
    trace = result.trace
    return {
        "tool": {"name": "inconclusive", "version": __version__},
        "verdict": result.verdict.value,
        "exit_code": result.exit_code,
        "semantics": {
            "logic": "LTL3",
            "reading": "closed" if trace.is_closed else "open",
            "vocabulary_version": VOCABULARY_VERSION,
        },
        "contract": {
            "name": result.contract.name,
            "version": result.contract.version,
            "path": result.contract.path,
        },
        "trace": {
            "trace_id": trace.trace_id,
            "source": trace.source,
            "steps": len(trace),
            "termination": trace.termination.value,
            "termination_reason": trace.termination_reason,
            "cost_complete": trace.cost_complete,
        },
        "clauses": [
            {
                "kind": c.clause.kind,
                "label": c.clause.label,
                "source": c.clause.source,
                "verdict": c.verdict.value,
                "settled_at_step": c.settled_at_step,
                "reasons": [
                    {
                        "code": r.code,
                        "text": r.text,
                        "would_settle": r.would_settle,
                    }
                    for r in c.reasons
                ],
            }
            for c in result.clauses
        ],
        "summary": result.counts(),
    }
