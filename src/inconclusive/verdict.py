"""Three-valued verdicts and strong-Kleene connectives.

`inconclusive` never reduces to two values. `Verdict` is what the tool reports for a
contract or a clause; `Kleene` is what a predicate reports about a single trace step.
They are separate types on purpose: a predicate says "I could not tell from this trace",
a verdict says "no continuation of this trace settles this property".
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum


class Kleene(Enum):
    """Truth value of a predicate at one trace step.

    ``UNKNOWN`` means the trace does not carry the information the predicate needs --
    e.g. ``cost.exceeded(0.50)`` on a trace with no cost fields. It does not mean "false".
    """

    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"

    @staticmethod
    def of(value: bool) -> Kleene:
        return Kleene.TRUE if value else Kleene.FALSE


class Verdict(Enum):
    """LTL3 verdict for a formula over a trace.

    ``INCONCLUSIVE`` is the third value from Bauer, Leucker & Schallhart (TOSEM 2011):
    some continuation of the observed trace would make the property true and some would
    make it false, so the observation does not settle it either way.
    """

    TRUE = "true"
    FALSE = "false"
    INCONCLUSIVE = "inconclusive"

    @property
    def exit_code(self) -> int:
        """Process exit code. 0 / 1 / 2 are deliberately distinct."""
        return _EXIT_CODES[self]

    @property
    def settled(self) -> bool:
        return self is not Verdict.INCONCLUSIVE


_EXIT_CODES: dict[Verdict, int] = {
    Verdict.TRUE: 0,
    Verdict.FALSE: 1,
    Verdict.INCONCLUSIVE: 2,
}

#: Exit code used when the tool itself failed (mistyped command, bad contract, unreadable
#: trace, crash). It is distinct from every verdict so none of them can be
#: mistaken for a "false" or "inconclusive" result.
EXIT_TOOL_ERROR = 3


def conjoin(verdicts: Iterable[Verdict]) -> Verdict:
    """Strong-Kleene conjunction over clause verdicts.

    One false clause makes the contract false even if others are unsettled; otherwise a
    single unsettled clause makes the whole contract inconclusive.
    """
    seen_inconclusive = False
    for v in verdicts:
        if v is Verdict.FALSE:
            return Verdict.FALSE
        if v is Verdict.INCONCLUSIVE:
            seen_inconclusive = True
    return Verdict.INCONCLUSIVE if seen_inconclusive else Verdict.TRUE
