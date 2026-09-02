"""Shared trace builders.

Traces here are deliberately trivial -- one tool call per step, named by a single letter --
so that a case in the LTL3 table can be read as a word over an alphabet of propositions
and checked by hand against the semantics in ``docs/semantics.md``.
"""

from __future__ import annotations

from collections.abc import Iterable

from inconclusive.ltl3.ast import Formula
from inconclusive.ltl3.parser import parse_expression
from inconclusive.trace.events import Event, EventType, Status, Termination, Trace


def make_trace(
    word: str | Iterable[str],
    termination: Termination = Termination.UNKNOWN,
    *,
    cost_complete: bool = False,
    trace_id: str = "test",
) -> Trace:
    """Build a trace from a word: each symbol becomes one ``tool_call`` step of that name."""
    events = tuple(
        Event(type=EventType.TOOL_CALL, name=symbol, status=Status.OK) for symbol in word
    )
    return Trace(
        events=events,
        termination=termination,
        trace_id=trace_id,
        cost_complete=cost_complete,
    )


def atom(name: str) -> Formula:
    """The proposition "this step is a tool call named ``name``"."""
    return parse_expression(f'tool.called("{name}")')
