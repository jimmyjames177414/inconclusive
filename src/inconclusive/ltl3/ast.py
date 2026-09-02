"""Formula tree for the LTL3 fragment this tool supports.

Nodes are frozen and hashable so the evaluator can memoise on shared subformulas. Every
surface construct in the contract YAML desugars into this tree, which means the evaluator
only ever sees eight node kinds and the test table only has to cover eight node kinds.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..predicates.registry import BoundPredicate


class Formula:
    """Base class. Subclasses are frozen dataclasses."""

    def describe(self) -> str:  # pragma: no cover - overridden everywhere
        raise NotImplementedError


@dataclass(frozen=True)
class Const(Formula):
    value: bool

    def describe(self) -> str:
        return "true" if self.value else "false"


TRUE = Const(True)
FALSE = Const(False)


@dataclass(frozen=True)
class Atom(Formula):
    """A predicate applied at a single step.

    ``key`` is the canonical source text (``tool.called("run_tests")``) and is the only
    field used for equality, so two parses of the same expression share memo entries.
    """

    key: str
    predicate: BoundPredicate = field(compare=False, hash=False)

    def describe(self) -> str:
        return self.key


@dataclass(frozen=True)
class Not(Formula):
    operand: Formula

    def describe(self) -> str:
        return f"not {self.operand.describe()}"


@dataclass(frozen=True)
class And(Formula):
    operands: tuple[Formula, ...]

    def describe(self) -> str:
        return "(" + " and ".join(o.describe() for o in self.operands) + ")"


@dataclass(frozen=True)
class Or(Formula):
    operands: tuple[Formula, ...]

    def describe(self) -> str:
        return "(" + " or ".join(o.describe() for o in self.operands) + ")"


@dataclass(frozen=True)
class Always(Formula):
    """``G phi`` -- phi holds at every step from here on."""

    operand: Formula

    def describe(self) -> str:
        return f"always {self.operand.describe()}"


@dataclass(frozen=True)
class Eventually(Formula):
    """``F phi`` -- phi holds at some step from here on."""

    operand: Formula

    def describe(self) -> str:
        return f"eventually {self.operand.describe()}"


@dataclass(frozen=True)
class Until(Formula):
    """``phi U psi`` -- strong until: psi must eventually hold."""

    left: Formula
    right: Formula

    def describe(self) -> str:
        return f"({self.left.describe()} until {self.right.describe()})"


@dataclass(frozen=True)
class WeakUntil(Formula):
    """``phi W psi`` -- weak until: psi need never hold if phi holds forever."""

    left: Formula
    right: Formula

    def describe(self) -> str:
        return f"({self.left.describe()} weak-until {self.right.describe()})"


def never(operand: Formula) -> Formula:
    """``never phi`` is sugar for ``always not phi``."""
    return Always(Not(operand))


def before(trigger: Formula, require: Formula) -> Formula:
    """``require`` must hold at a step strictly before the first step where ``trigger`` holds.

    Encoded as ``(not trigger) W (require and not trigger)``. If ``trigger`` never occurs
    the obligation is discharged, which is why it is a *weak* until: "you may not merge
    before running tests" must not become a demand that you merge.
    """
    return WeakUntil(Not(trigger), And((require, Not(trigger))))


def after(trigger: Formula, require: Formula) -> Formula:
    """After any step where ``trigger`` holds, ``require`` must hold at some later-or-equal step.

    Encoded as ``G (not trigger or F require)``. Note this formula is **not monitorable**
    in the sense of Bauer et al.: on an open trace no finite observation can settle it in
    either direction, so it is inconclusive by construction. See ``docs/semantics.md``.
    """
    return Always(Or((Not(trigger), Eventually(require))))


def subformulas(formula: Formula) -> list[Formula]:
    """``formula`` and every subformula in post-order: children before parents.

    The evaluator fills arrays in this order, so a shared subformula is always ready
    before the node that reads it. Duplicates are removed, which is why memoisation on
    formula equality is safe.
    """
    out: list[Formula] = []
    seen: set[Formula] = set()

    def walk(f: Formula) -> None:
        if f in seen:
            return
        seen.add(f)
        for child in children(f):
            walk(child)
        out.append(f)

    walk(formula)
    return out


def children(formula: Formula) -> tuple[Formula, ...]:
    if isinstance(formula, (Not, Always, Eventually)):
        return (formula.operand,)
    if isinstance(formula, (And, Or)):
        return formula.operands
    if isinstance(formula, (Until, WeakUntil)):
        return (formula.left, formula.right)
    return ()
