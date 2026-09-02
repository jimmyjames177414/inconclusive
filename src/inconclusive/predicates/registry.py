"""The predicate vocabulary: named, versioned, documented bindings from trace steps to
propositions.

This is deliberately a *published vocabulary* rather than an escape hatch. Each predicate
is a small pure function of ``(trace, step_index)`` returning a three-valued
:class:`~inconclusive.verdict.Kleene`, and each carries two strings the explainer needs:
why it might be ``UNKNOWN``, and what a step would have to look like to make it ``TRUE``.

``UNKNOWN`` is not a failure mode. It is the honest answer when the trace does not carry
the field the predicate reads, and it is what lets the tool distinguish "no secret was
exposed" from "we never looked".
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from ..trace.events import Trace
from ..verdict import Kleene

VOCABULARY_VERSION = "0.1"


class PredicateError(ValueError):
    """Raised when a predicate expression names something unknown or is misapplied."""


@dataclass(frozen=True)
class BoundPredicate:
    """A predicate with its arguments already bound."""

    key: str
    name: str
    args: tuple[str, ...]
    fn: Callable[[Trace, int], Kleene] = field(compare=False, hash=False)
    #: Why this predicate can return UNKNOWN, phrased for a user reading --explain.
    unknown_hint: str = ""
    #: What a future step would have to contain for this to become TRUE.
    settles_hint: str = ""
    #: What to change about the trace so this predicate stops returning UNKNOWN.
    unknown_fix: str = ""

    def __call__(self, trace: Trace, index: int) -> Kleene:
        return self.fn(trace, index)


@dataclass(frozen=True)
class PredicateSpec:
    """Registry entry: how to build a :class:`BoundPredicate` from parsed arguments."""

    name: str
    arity: tuple[int, ...]
    summary: str
    factory: Callable[[tuple[str, ...]], BoundPredicate] = field(compare=False, hash=False)


_REGISTRY: dict[str, PredicateSpec] = {}


def register(spec: PredicateSpec) -> PredicateSpec:
    if spec.name in _REGISTRY:  # pragma: no cover - defensive, import-time only
        raise PredicateError(f"predicate already registered: {spec.name}")
    _REGISTRY[spec.name] = spec
    return spec


def registry() -> Mapping[str, PredicateSpec]:
    """The full vocabulary, for docs and for ``inconclusive predicates``."""
    from . import builtin  # noqa: F401  (import for side effect: registration)

    return dict(_REGISTRY)


def resolve(name: str, args: tuple[str, ...], key: str) -> BoundPredicate:
    """Look up ``name`` and bind ``args``, or raise a message a user can act on."""
    table = registry()
    spec = table.get(name)
    if spec is None:
        known = ", ".join(sorted(table))
        raise PredicateError(f"unknown predicate {name!r}. known predicates: {known}")
    if len(args) not in spec.arity:
        wanted = " or ".join(str(a) for a in sorted(spec.arity))
        raise PredicateError(
            f"predicate {name!r} takes {wanted} argument(s), got {len(args)} in {key!r}"
        )
    return spec.factory(args)
