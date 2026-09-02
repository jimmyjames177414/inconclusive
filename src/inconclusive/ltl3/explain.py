"""Why a verdict is inconclusive, and what would settle it.

A third verdict that only says "don't know" is worse than a binary one, because it tells
you nothing you can act on. Every inconclusive verdict this tool produces carries at least
one :class:`Reason` with a non-empty ``would_settle`` sentence -- that invariant is
asserted directly in ``tests/test_explain.py`` over the whole LTL3 case table, not just on
a happy path.

There are exactly four ways a verdict lands inconclusive, and each has a distinct code so
a CI script can branch on it:

``unsettled_liveness``
    An ``eventually``-shaped obligation is still open. Settles true if a later step
    satisfies it; can never settle false while continuations exist.
``unsettled_safety``
    An ``always``/``never``-shaped obligation has held so far. Settles false if a later
    step violates it; can never settle true while continuations exist.
``unknown_predicate``
    A predicate could not be evaluated because the trace lacks the field it reads.
    Settles by recording that field.
``non_monitorable``
    The formula cannot be settled by *any* finite observation, in either direction. This
    is a property of what was specified, not of the run. ``after`` is the only v0.1
    construct that produces it.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..trace.events import Termination, Trace
from ..verdict import Kleene, Verdict
from .ast import (
    Always,
    And,
    Atom,
    Const,
    Eventually,
    Formula,
    Not,
    Or,
    Until,
    WeakUntil,
)
from .eval import _Machine

#: Every code :func:`explain` can emit. ``schemas/verdict.schema.json`` mirrors this, and
#: ``tests/test_schema_conformance.py`` asserts the two agree.
REASON_CODES: tuple[str, ...] = (
    "unsettled_liveness",
    "unsettled_safety",
    "unknown_predicate",
    "non_monitorable",
    "unsettled",
)


@dataclass(frozen=True)
class Reason:
    code: str
    #: What is unsettled, in one sentence.
    text: str
    #: What would settle it, in one sentence. Never empty.
    would_settle: str


def explain(formula: Formula, trace: Trace) -> list[Reason]:
    """Reasons a verdict is inconclusive. Empty list when the verdict is settled."""
    machine = _Machine(trace)
    machine.run(formula)
    if machine.verdict(formula) is not Verdict.INCONCLUSIVE:
        return []

    reasons: list[Reason] = []
    seen: set[tuple[str, str]] = set()

    def add(reason: Reason) -> None:
        marker = (reason.code, reason.text)
        if marker not in seen:
            seen.add(marker)
            reasons.append(reason)

    for reason in _unknown_predicates(formula, machine):
        add(reason)
    for reason in _structural(formula, machine, trace, 0):
        add(reason)

    if not reasons:
        # Unreachable for the v0.1 grammar, but the guarantee that an inconclusive
        # verdict always explains itself must not depend on that being true.
        add(
            Reason(
                code="unsettled",
                text=f"`{formula.describe()}` is not settled by the {len(trace)} observed step(s).",
                would_settle="a longer trace, or a trace marked termination: completed.",
            )
        )
    return reasons


def _unknown_predicates(formula: Formula, machine: _Machine) -> list[Reason]:
    out: list[Reason] = []
    for sub in _walk(formula):
        if not isinstance(sub, Atom):
            continue
        values = machine.atom_values(sub)
        steps = [i for i, v in enumerate(values) if v is Kleene.UNKNOWN]
        if not steps:
            continue
        where = _step_list(steps)
        hint = sub.predicate.unknown_hint or "the trace lacks the field this predicate reads"
        fix = sub.predicate.unknown_fix or "a trace that records the field this predicate reads"
        out.append(
            Reason(
                code="unknown_predicate",
                text=f"`{sub.key}` could not be evaluated at {where}: {hint}.",
                would_settle=f"{fix}.",
            )
        )
    return out


def _structural(formula: Formula, machine: _Machine, trace: Trace, index: int) -> list[Reason]:
    """Walk down to the temporal nodes that are themselves unsettled."""
    if machine.value_at(formula, index) is not Verdict.INCONCLUSIVE:
        return []

    if isinstance(formula, Const):  # pragma: no cover - constants are always settled
        return []

    if isinstance(formula, Atom):
        # Handled by _unknown_predicates; an atom is only unsettled when UNKNOWN.
        return []

    if isinstance(formula, Not):
        return _structural(formula.operand, machine, trace, index)

    if isinstance(formula, (And, Or)):
        out: list[Reason] = []
        for operand in formula.operands:
            out.extend(_structural(operand, machine, trace, index))
        return out

    if isinstance(formula, Eventually):
        return [
            Reason(
                code="unsettled_liveness",
                text=(
                    f"`{formula.describe()}` never became true in the "
                    f"{len(trace)} observed step(s), and the trace has not ended."
                ),
                would_settle=_liveness_settle(formula.operand, trace),
            )
        ]

    if isinstance(formula, Always):
        if _is_response_pattern(formula):
            return [_non_monitorable(formula)]
        return [
            Reason(
                code="unsettled_safety",
                text=(
                    f"`{formula.describe()}` held through all "
                    f"{len(trace)} observed step(s), but a later step could still break it."
                ),
                would_settle=_safety_settle(formula, trace),
            )
        ]

    if isinstance(formula, (Until, WeakUntil)):
        kind = "unsettled_liveness" if isinstance(formula, Until) else "unsettled_safety"
        return [
            Reason(
                code=kind,
                text=(f"`{formula.describe()}` is still open after {len(trace)} observed step(s)."),
                would_settle=_liveness_settle(formula.right, trace),
            )
        ]

    return []  # pragma: no cover - the grammar is closed


def _is_response_pattern(formula: Always) -> bool:
    """Recognise the ``after`` desugaring ``G(not trigger or F require)``.

    This is deliberately syntactic, not a monitorability decision procedure. ``after`` is
    the only construct the v0.1 grammar can produce that no finite observation settles --
    the inner ``F require`` can never be settled false while continuations exist, so the
    surrounding ``G`` can never be settled at all. Recognising the shape lets the tool say
    "your specification cannot be checked here" instead of "we don't know yet", which are
    very different messages to a user. Deciding monitorability in general is listed under
    "Not built yet".
    """
    inner = formula.operand
    if not isinstance(inner, Or) or len(inner.operands) != 2:
        return False
    first, second = inner.operands
    return isinstance(first, Not) and isinstance(second, Eventually)


def _non_monitorable(formula: Formula) -> Reason:
    return Reason(
        code="non_monitorable",
        text=(
            f"`{formula.describe()}` cannot be settled by any finite observation: "
            "no prefix makes it certainly true, and none makes it certainly false. "
            "This is a property of the specification, not of this run."
        ),
        would_settle=(
            "nothing this run could contain. Mark the trace `termination: completed` to "
            "get a finite-trace answer, or restate the property with a deadline "
            "(for example a `before` clause) so it becomes monitorable."
        ),
    )


def _liveness_settle(operand: Formula, trace: Trace) -> str:
    targets = [a.predicate.settles_hint or a.key for a in _atoms(operand)]
    ending = _ending_clause(trace)
    if not targets:  # pragma: no cover - every liveness operand contains an atom
        return f"a later step satisfying `{operand.describe()}`{ending}"
    return f"{_join(targets)}{ending}"


def _safety_settle(formula: Always, trace: Trace) -> str:
    targets = [a.predicate.settles_hint or a.key for a in _atoms(formula.operand)]
    tail = (
        " Marking the trace `termination: completed` would settle it TRUE instead."
        if trace.termination is not Termination.COMPLETED
        else ""
    )
    if not targets:  # pragma: no cover - every safety operand contains an atom
        return f"a later step violating `{formula.operand.describe()}`.{tail}"
    return f"{_join(targets)}, which would make it FALSE.{tail}"


def _ending_clause(trace: Trace) -> str:
    if trace.termination is Termination.TRUNCATED:
        reason = trace.termination_reason or "the run was cut off"
        return (
            f". The trace is marked truncated ({reason}), so the missing step may simply "
            "not have been recorded."
        )
    return (
        ". If the run really did finish, mark the trace `termination: completed` and this "
        "becomes FALSE."
    )


def _atoms(formula: Formula) -> list[Atom]:
    return [f for f in _walk(formula) if isinstance(f, Atom)]


def _walk(formula: Formula) -> list[Formula]:
    from .ast import subformulas

    return subformulas(formula)


def _join(items: list[str]) -> str:
    unique = list(dict.fromkeys(items))
    if len(unique) == 1:
        return unique[0]
    return ", or ".join(unique)


def _step_list(steps: list[int]) -> str:
    if len(steps) == 1:
        return f"step {steps[0]}"
    if len(steps) <= 4:
        return "steps " + ", ".join(str(s) for s in steps)
    return f"steps {steps[0]}-{steps[-1]} ({len(steps)} of them)"
