"""The LTL3 three-valued evaluator. This is the product.

Semantics (Bauer, Leucker & Schallhart, *Runtime Verification for LTL and TLTL*,
ACM TOSEM 20(4), 2011). For a finite observation ``u`` and formula ``phi``::

    [u |= phi] = true          if every infinite continuation of u satisfies phi
    [u |= phi] = false         if no infinite continuation of u satisfies phi
    [u |= phi] = inconclusive  otherwise

The classic consequence, and the reason this repo exists: ``eventually p`` on a trace that
ended without ``p`` is **inconclusive**, not false. Some continuations contain ``p`` and
some do not, so the observation settles nothing.

How it is computed
------------------

For each subformula the evaluator fills two boolean arrays over positions ``0..n``:

``must[i]``
    phi holds at position i under **every** continuation -- i.e. settled true.
``may[i]``
    phi holds at position i under **some** continuation -- i.e. not settled false.

Then ``[u |= phi] = true`` if ``must[0]``, ``false`` if ``not may[0]``, else inconclusive.
Position ``n`` is "past the last observed step"; the value there is the only thing that
differs between the two readings below, which is what makes the reading a one-function
decision rather than a fork in the evaluator.

Temporal operators are filled backwards from ``n`` to ``0``, so trace length costs no
Python stack. Complexity is ``O(|phi| * n)``.

Two readings, chosen by the trace, not by a flag
------------------------------------------------

``Termination.TRUNCATED`` / ``UNKNOWN`` -> **open** reading (strict LTL3). Continuations
exist, so past position ``n`` an atomic proposition is unconstrained.

``Termination.COMPLETED`` -> **closed** reading (finite-trace LTL, the "neutral" view of
Eisner et al., *Reasoning with Temporal Logic on Truncated Paths*, CAV 2003). The run
finished; there is no continuation; ``always`` is vacuously true past the end and
``eventually`` is vacuously false.

This is a deliberate extension of LTL3, which is defined only over prefixes of infinite
words. It is documented in ``docs/semantics.md`` and is the single most consequential
design decision in the repo: without it every safety property would be permanently
inconclusive and the tool would be pedantic rather than useful.

Exactness
---------

The past-the-end values are computed structurally on the assumption that atomic
propositions are **freely and independently assignable in unobserved future states**. That
holds for this vocabulary -- predicates read fields of a future step that has not happened
-- but it would not hold for a logic where one atom implies another. With that assumption
the computation is exact LTL3 for this grammar, not an approximation.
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
    subformulas,
)


@dataclass(frozen=True)
class Evaluation:
    """The verdict for one formula over one trace, plus where it became settled."""

    verdict: Verdict
    #: Number of steps that were enough to settle the verdict, or None when the verdict
    #: was only determined by the trace being closed (or is not settled at all).
    settled_after: int | None = None

    @property
    def settled_at_step(self) -> int | None:
        """0-indexed step that settled the verdict, or None."""
        if self.settled_after is None or self.settled_after == 0:
            return None
        return self.settled_after - 1


class _Machine:
    """Fills ``must``/``may`` arrays for every subformula of one formula over one trace."""

    def __init__(self, trace: Trace) -> None:
        self.trace = trace
        self.n = len(trace)
        self.closed = trace.is_closed
        self._must: dict[Formula, list[bool]] = {}
        self._may: dict[Formula, list[bool]] = {}
        self._atoms: dict[Formula, list[Kleene]] = {}

    # -- public ------------------------------------------------------------------

    def run(self, formula: Formula) -> None:
        for sub in subformulas(formula):
            self._fill(sub)

    def verdict(self, formula: Formula) -> Verdict:
        if self._must[formula][0]:
            return Verdict.TRUE
        if not self._may[formula][0]:
            return Verdict.FALSE
        return Verdict.INCONCLUSIVE

    def value_at(self, formula: Formula, index: int) -> Verdict:
        if self._must[formula][index]:
            return Verdict.TRUE
        if not self._may[formula][index]:
            return Verdict.FALSE
        return Verdict.INCONCLUSIVE

    def atom_values(self, formula: Formula) -> list[Kleene]:
        return self._atoms.get(formula, [])

    # -- filling -----------------------------------------------------------------

    def _fill(self, f: Formula) -> None:
        if f in self._must:
            return
        n = self.n
        must = [False] * (n + 1)
        may = [False] * (n + 1)
        end_must, end_may = self._past_end(f)
        must[n], may[n] = end_must, end_may

        if isinstance(f, Const):
            for i in range(n):
                must[i], may[i] = f.value, f.value
        elif isinstance(f, Atom):
            values = [f.predicate(self.trace, i) for i in range(n)]
            self._atoms[f] = values
            for i, value in enumerate(values):
                must[i] = value is Kleene.TRUE
                may[i] = value is not Kleene.FALSE
        elif isinstance(f, Not):
            sub_must, sub_may = self._must[f.operand], self._may[f.operand]
            for i in range(n):
                must[i] = not sub_may[i]
                may[i] = not sub_must[i]
        elif isinstance(f, And):
            for i in range(n):
                must[i] = all(self._must[o][i] for o in f.operands)
                may[i] = all(self._may[o][i] for o in f.operands)
        elif isinstance(f, Or):
            for i in range(n):
                must[i] = any(self._must[o][i] for o in f.operands)
                may[i] = any(self._may[o][i] for o in f.operands)
        elif isinstance(f, Always):
            sub_must, sub_may = self._must[f.operand], self._may[f.operand]
            for i in range(n - 1, -1, -1):
                must[i] = sub_must[i] and must[i + 1]
                may[i] = sub_may[i] and may[i + 1]
        elif isinstance(f, Eventually):
            sub_must, sub_may = self._must[f.operand], self._may[f.operand]
            for i in range(n - 1, -1, -1):
                must[i] = sub_must[i] or must[i + 1]
                may[i] = sub_may[i] or may[i + 1]
        elif isinstance(f, (Until, WeakUntil)):
            # Until and weak-until unroll identically; they differ only past the end.
            left_must, left_may = self._must[f.left], self._may[f.left]
            right_must, right_may = self._must[f.right], self._may[f.right]
            for i in range(n - 1, -1, -1):
                must[i] = right_must[i] or (left_must[i] and must[i + 1])
                may[i] = right_may[i] or (left_may[i] and may[i + 1])
        else:  # pragma: no cover - the grammar is closed
            raise TypeError(f"unhandled formula node: {type(f).__name__}")

        self._must[f] = must
        self._may[f] = may

    def _past_end(self, f: Formula) -> tuple[bool, bool]:
        """Value of ``f`` at position ``n``, i.e. beyond the last observed step.

        Open reading: the future is arbitrary, so an atom is unconstrained -- it may hold
        and it may not. Closed reading: there is no future, so the finite-trace fixpoints
        apply.
        """
        if isinstance(f, Const):
            return f.value, f.value
        if isinstance(f, Atom):
            # No state exists past the end under either reading. Only reachable for an
            # empty trace, where a bare proposition is genuinely undetermined.
            return False, True
        if isinstance(f, Not):
            inner_must, inner_may = self._past_end(f.operand)
            return (not inner_may), (not inner_must)
        if isinstance(f, And):
            parts = [self._past_end(o) for o in f.operands]
            return all(m for m, _ in parts), all(y for _, y in parts)
        if isinstance(f, Or):
            parts = [self._past_end(o) for o in f.operands]
            return any(m for m, _ in parts), any(y for _, y in parts)
        if isinstance(f, Always):
            if self.closed:
                return True, True
            return self._past_end(f.operand)
        if isinstance(f, Eventually):
            if self.closed:
                return False, False
            return self._past_end(f.operand)
        if isinstance(f, Until):
            if self.closed:
                return False, False
            return self._past_end(f.right)
        if isinstance(f, WeakUntil):
            if self.closed:
                return True, True
            left = self._past_end(f.left)
            right = self._past_end(f.right)
            return (left[0] or right[0]), (left[1] or right[1])
        raise TypeError(f"unhandled formula node: {type(f).__name__}")  # pragma: no cover


def evaluate(formula: Formula, trace: Trace) -> Evaluation:
    """LTL3 verdict for ``formula`` over ``trace``. Pure: no I/O, no clock, no network.

    ``settled_after`` is the shortest observed prefix that already forces the verdict,
    found by re-evaluating prefixes under the open reading. It is ``None`` when the
    verdict depended on the trace being closed, which the report prints as
    "at end of trace".
    """
    machine = _Machine(trace)
    machine.run(formula)
    verdict = machine.verdict(formula)
    if verdict is Verdict.INCONCLUSIVE:
        return Evaluation(verdict, None)
    return Evaluation(verdict, _settling_prefix(formula, trace, verdict))


def _settling_prefix(formula: Formula, trace: Trace, verdict: Verdict) -> int | None:
    """Shortest prefix length whose open-reading verdict already equals ``verdict``."""
    for length in range(len(trace) + 1):
        prefix = trace.prefix(length)
        machine = _Machine(prefix)
        machine.run(formula)
        if machine.verdict(formula) is verdict:
            return length
    return None


def evaluate_closed(formula: Formula, trace: Trace) -> Verdict:
    """Verdict a two-valued checker would produce: treat the trace as the whole run.

    This is not what ``inconclusive`` reports. It exists so the replication harness in
    ``examples/replication/`` can compare LTL3 against the binary behaviour of every
    checker surveyed in ``NOVELTY.md``, using the same parser and the same predicates.
    """
    closed = Trace(
        events=trace.events,
        termination=Termination.COMPLETED,
        trace_id=trace.trace_id,
        source=trace.source,
        cost_complete=trace.cost_complete,
    )
    machine = _Machine(closed)
    machine.run(formula)
    return machine.verdict(formula)
