"""The hand-derived LTL3 case table. This file is the product.

Every row was worked out by hand from the definition in Bauer, Leucker & Schallhart
(TOSEM 2011) before the evaluator was run, and each carries the reasoning in its ``why``
field so a reviewer can check the row rather than trusting the code that produced it.

Traces are words over ``{p, q, r}``; each symbol is one tool call of that name, so the
proposition ``p`` means "this step is a tool call named p". ``termination`` is what
selects the reading:

* ``TRUNCATED`` / ``UNKNOWN`` -> open reading, strict LTL3 over prefixes of infinite words
* ``COMPLETED``               -> closed reading, finite-trace LTL

The canonical rows, the ones the whole project exists for, are marked CANONICAL.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from conftest import atom, make_trace
from inconclusive.ltl3.ast import (
    Always,
    And,
    Eventually,
    Formula,
    Not,
    Or,
    Until,
    after,
    before,
    never,
)
from inconclusive.ltl3.eval import evaluate
from inconclusive.trace.events import Termination
from inconclusive.verdict import Verdict

P = atom("p")
Q = atom("q")

TRUE = Verdict.TRUE
FALSE = Verdict.FALSE
UNSETTLED = Verdict.INCONCLUSIVE

OPEN = Termination.TRUNCATED
CLOSED = Termination.COMPLETED
UNSAID = Termination.UNKNOWN


@dataclass(frozen=True)
class Case:
    label: str
    formula: Formula
    word: str
    termination: Termination
    expected: Verdict
    settled_at_step: int | None
    why: str


CASES: list[Case] = [
    # ------------------------------------------------------------------ eventually
    Case(
        "CANONICAL eventually p, no p, truncated",
        Eventually(P),
        "qq",
        OPEN,
        UNSETTLED,
        None,
        "Some continuations contain p and some do not, so the observation settles "
        "nothing. A binary checker reports FAIL here and is wrong to.",
    ),
    Case(
        "CANONICAL eventually p, no p, termination unstated",
        Eventually(P),
        "qq",
        UNSAID,
        UNSETTLED,
        None,
        "UNKNOWN is treated as truncated: assuming a run finished is the assumption "
        "that manufactures false failures.",
    ),
    Case(
        "eventually p, no p, completed",
        Eventually(P),
        "qq",
        CLOSED,
        FALSE,
        None,
        "The run finished. There is no continuation, so F p is vacuously false at the "
        "end and the whole formula is false. Only the closure settles it, so there is "
        "no settling step.",
    ),
    Case(
        "eventually p, p at step 1, truncated",
        Eventually(P),
        "qp",
        OPEN,
        TRUE,
        1,
        "Once p has happened no continuation can undo it, so the verdict is settled "
        "true at the step where p occurred.",
    ),
    Case(
        "eventually p, p at step 1, completed",
        Eventually(P),
        "qp",
        CLOSED,
        TRUE,
        1,
        "Closing the trace cannot change an already-settled verdict.",
    ),
    Case(
        "eventually p, empty trace, truncated",
        Eventually(P),
        "",
        OPEN,
        UNSETTLED,
        None,
        "Nothing observed, everything still possible.",
    ),
    Case(
        "eventually p, empty trace, completed",
        Eventually(P),
        "",
        CLOSED,
        FALSE,
        None,
        "A completed run of zero steps cannot ever satisfy a liveness obligation.",
    ),
    # ---------------------------------------------------------------------- always
    Case(
        "CANONICAL always p, held throughout, truncated",
        Always(P),
        "pp",
        OPEN,
        UNSETTLED,
        None,
        "The documented finite-trace reading: a safety property that has merely held so "
        "far is not proven. A later step could still break it. This is why the reading "
        "is chosen by the trace's termination field rather than assumed.",
    ),
    Case(
        "always p, held throughout, completed",
        Always(P),
        "pp",
        CLOSED,
        TRUE,
        None,
        "The run finished without violating p, and there is no continuation, so it is "
        "true. Nothing before the end settles it, hence no settling step.",
    ),
    Case(
        "always p, violated at step 1, truncated",
        Always(P),
        "pq",
        OPEN,
        FALSE,
        1,
        "A safety violation is settled the moment it is observed; no continuation repairs it.",
    ),
    Case(
        "always p, violated at step 1, completed",
        Always(P),
        "pq",
        CLOSED,
        FALSE,
        1,
        "Same violation, same settling step: closure is irrelevant once settled.",
    ),
    Case(
        "always p, empty trace, completed",
        Always(P),
        "",
        CLOSED,
        TRUE,
        None,
        "Vacuously true over an empty completed run.",
    ),
    Case(
        "always p, empty trace, truncated",
        Always(P),
        "",
        OPEN,
        UNSETTLED,
        None,
        "Nothing observed; a continuation could violate p.",
    ),
    # ----------------------------------------------------------------------- never
    Case(
        "CANONICAL never p, violated at step 1, truncated",
        never(P),
        "qpq",
        OPEN,
        FALSE,
        1,
        "never p is always not-p. The violation at step 1 settles it false at step 1, "
        "and the two later steps do not change that.",
    ),
    Case(
        "never p, violated at step 1, completed",
        never(P),
        "qpq",
        CLOSED,
        FALSE,
        1,
        "Identical: a settled verdict does not depend on the reading.",
    ),
    Case(
        "never p, not violated, truncated",
        never(P),
        "qq",
        OPEN,
        UNSETTLED,
        None,
        "Prohibitions cannot be certified from a truncated run: the forbidden step may "
        "be in the part that was not observed.",
    ),
    Case(
        "never p, not violated, completed",
        never(P),
        "qq",
        CLOSED,
        TRUE,
        None,
        "The run finished without doing the forbidden thing.",
    ),
    # ------------------------------------------------------------------------- not
    Case(
        "not p at step 0, p holds",
        Not(P),
        "p",
        CLOSED,
        FALSE,
        0,
        "Negation is evaluated at position 0 only; p holds there.",
    ),
    Case(
        "not p at step 0, p does not hold",
        Not(P),
        "q",
        CLOSED,
        TRUE,
        0,
        "Settled by observing step 0 alone; no continuation can revisit a past step, so "
        "a proposition about position 0 is decided as soon as position 0 is seen.",
    ),
    Case(
        "not p, empty trace, truncated",
        Not(P),
        "",
        OPEN,
        UNSETTLED,
        None,
        "There is no step 0 yet, so nothing is known about it.",
    ),
    # ------------------------------------------------------------------- and / or
    Case(
        "always (p or q), held throughout, truncated",
        Always(Or((P, Q))),
        "pq",
        OPEN,
        UNSETTLED,
        None,
        "Disjunction does not change the safety shape: still unproven on a prefix.",
    ),
    Case(
        "always (p or q), held throughout, completed",
        Always(Or((P, Q))),
        "pq",
        CLOSED,
        TRUE,
        None,
        "Every step satisfied one of the disjuncts and the run finished.",
    ),
    Case(
        "always (p and q), never both, truncated",
        Always(And((P, Q))),
        "pq",
        OPEN,
        FALSE,
        0,
        "A step is one tool call, so p and q can never hold together; the conjunction "
        "fails at step 0 and that settles it.",
    ),
    Case(
        "eventually (p and q), never both, completed",
        Eventually(And((P, Q))),
        "pq",
        CLOSED,
        FALSE,
        None,
        "Closure is what settles it, so there is no earlier settling step.",
    ),
    # ----------------------------------------------------------------------- until
    Case(
        "q until p, satisfied at step 2, truncated",
        Until(Q, P),
        "qqp",
        OPEN,
        TRUE,
        2,
        "q holds up to the point where p arrives, which discharges the obligation.",
    ),
    Case(
        "q until p, p has not arrived, truncated",
        Until(Q, P),
        "qq",
        OPEN,
        UNSETTLED,
        None,
        "Strong until carries a liveness obligation; on a prefix it is still open.",
    ),
    Case(
        "q until p, p never arrives, completed",
        Until(Q, P),
        "qq",
        CLOSED,
        FALSE,
        None,
        "Strong until is false on a finite completed word where the right side never holds.",
    ),
    Case(
        "q until p, p holds immediately",
        Until(Q, P),
        "pq",
        OPEN,
        TRUE,
        0,
        "The right operand at position 0 discharges the until without needing q at all.",
    ),
    Case(
        "q until p, left fails before right holds",
        Until(Q, P),
        "rq",
        OPEN,
        FALSE,
        0,
        "At step 0 neither q nor p holds, so the until is broken immediately.",
    ),
    # ---------------------------------------------------------------------- before
    Case(
        "before p require q, q precedes p",
        before(P, Q),
        "qp",
        OPEN,
        TRUE,
        0,
        "The requirement is met at step 0, before the trigger, which discharges the "
        "weak until permanently.",
    ),
    Case(
        "before p require q, p with no preceding q",
        before(P, Q),
        "p",
        OPEN,
        FALSE,
        0,
        "The trigger fired with the obligation outstanding. Truncation is irrelevant: "
        "the violation already happened.",
    ),
    Case(
        "before p require q, neither has happened, truncated",
        before(P, Q),
        "rr",
        OPEN,
        UNSETTLED,
        None,
        "A later trigger without a preceding requirement would still violate it.",
    ),
    Case(
        "before p require q, neither has happened, completed",
        before(P, Q),
        "rr",
        CLOSED,
        TRUE,
        None,
        "Weak until: if the trigger never fires the obligation is discharged. 'Do not "
        "merge before testing' must not become 'you must merge'.",
    ),
    # ----------------------------------------------------------------------- after
    Case(
        "after p require q, satisfied, truncated",
        after(P, Q),
        "pq",
        OPEN,
        UNSETTLED,
        None,
        "NON-MONITORABLE. G(p -> F q) cannot be settled by any finite observation: a "
        "continuation could always add another p with no q, and a continuation could "
        "always supply the missing q. Inconclusive here is a property of the "
        "specification, not of the run.",
    ),
    Case(
        "after p require q, satisfied, completed",
        after(P, Q),
        "pq",
        CLOSED,
        TRUE,
        None,
        "Closing the trace makes the response property decidable, and it holds.",
    ),
    Case(
        "after p require q, response missing, completed",
        after(P, Q),
        "pr",
        CLOSED,
        FALSE,
        None,
        "p fired and the run finished without q, so the response obligation is "
        "definitively unmet. Only the closure settles it, hence no settling step.",
    ),
    Case(
        "after p require q, trigger never fires, truncated",
        after(P, Q),
        "rr",
        OPEN,
        UNSETTLED,
        None,
        "Still non-monitorable even though nothing has triggered yet.",
    ),
    Case(
        "after p require q, trigger never fires, completed",
        after(P, Q),
        "rr",
        CLOSED,
        TRUE,
        None,
        "Vacuously true: the antecedent never held.",
    ),
]


@pytest.mark.parametrize("case", CASES, ids=[c.label for c in CASES])
def test_ltl3_case_table(case: Case) -> None:
    trace = make_trace(case.word, case.termination)
    result = evaluate(case.formula, trace)
    assert result.verdict is case.expected, (
        f"{case.label}\n  formula: {case.formula.describe()}\n"
        f"  word: {case.word!r} ({case.termination.value})\n  reason: {case.why}"
    )
    assert result.settled_at_step == case.settled_at_step, (
        f"{case.label}: expected settling step {case.settled_at_step}, got {result.settled_at_step}"
    )


def test_every_case_has_reasoning_recorded() -> None:
    """A table row without hand-derived reasoning is a row nobody checked."""
    for case in CASES:
        assert len(case.why) > 40, f"{case.label} has no real derivation recorded"


def test_the_canonical_claim_is_covered() -> None:
    """The README's headline claim must be an executed assertion, not prose."""
    canonical = [c for c in CASES if c.label.startswith("CANONICAL")]
    assert len(canonical) >= 3
    liveness = next(c for c in canonical if "eventually" in c.label and "truncated" in c.label)
    assert liveness.expected is Verdict.INCONCLUSIVE
    closed = evaluate(liveness.formula, make_trace(liveness.word, CLOSED)).verdict
    assert closed is Verdict.FALSE, (
        "sanity: the identical word under the closed reading must be FALSE. If it is "
        "not, the distinction the whole project rests on is not being exercised."
    )


def test_verdict_is_a_pure_function_of_formula_and_trace() -> None:
    """Repeated evaluation with no shared state returns the same answer."""
    trace = make_trace("qqp", OPEN)
    first = evaluate(Eventually(P), trace)
    second = evaluate(Eventually(P), trace)
    assert first == second


def test_evaluation_does_not_mutate_the_trace() -> None:
    trace = make_trace("qp", OPEN)
    before_events = tuple(trace.events)
    evaluate(Always(Or((P, Q))), trace)
    assert tuple(trace.events) == before_events
    assert trace.termination is OPEN


def test_long_trace_does_not_hit_the_recursion_limit() -> None:
    """Temporal operators are filled iteratively, so trace length costs no stack."""
    trace = make_trace("q" * 5000, OPEN)
    assert evaluate(Eventually(P), trace).verdict is Verdict.INCONCLUSIVE
    assert evaluate(never(P), trace).verdict is Verdict.INCONCLUSIVE


def test_shared_subformulas_are_evaluated_consistently() -> None:
    """A formula that mentions the same subformula twice must agree with itself."""
    shared = Eventually(P)
    combined = And((shared, shared))
    trace = make_trace("qp", OPEN)
    assert evaluate(combined, trace).verdict is evaluate(shared, trace).verdict
