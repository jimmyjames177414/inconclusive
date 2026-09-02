"""The canonical in-memory trace model.

A trace is a finite sequence of steps plus **how it ended**. That second part is not
decoration: it is the input that decides whether an unmet ``eventually`` is *false* or
*inconclusive*, so it is a required field of the format rather than an optional hint.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Termination(Enum):
    """How the observed run ended.

    ``COMPLETED``
        The agent finished of its own accord. The trace is the entire run; there is no
        unobserved continuation. Finite-trace (FLTL) semantics apply.
    ``TRUNCATED``
        The run was cut off -- step budget, timeout, crash, cancellation. Continuations
        exist that we did not observe. LTL3 prefix semantics apply.
    ``UNKNOWN``
        The trace does not say. Treated as ``TRUNCATED``, because assuming a run
        completed is the assumption that manufactures false failures.
    """

    COMPLETED = "completed"
    TRUNCATED = "truncated"
    UNKNOWN = "unknown"

    @property
    def is_closed(self) -> bool:
        """True when no continuation of this trace exists."""
        return self is Termination.COMPLETED


class EventType(Enum):
    TOOL_CALL = "tool_call"
    MESSAGE = "message"
    FILE_WRITE = "file_write"
    HTTP_REQUEST = "http_request"
    OTHER = "other"


class Status(Enum):
    OK = "ok"
    ERROR = "error"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Event:
    """One step of a trace.

    Every field except ``type`` is optional, and "absent" is meaningfully different from
    "empty": a predicate that needs a field the event does not carry returns
    ``Kleene.UNKNOWN`` rather than guessing.
    """

    type: EventType = EventType.OTHER
    name: str | None = None
    status: Status = Status.UNKNOWN
    path: str | None = None
    host: str | None = None
    cost_usd: float | None = None
    #: True when the payload was scrubbed before recording. Text-scanning predicates
    #: report UNKNOWN on such events instead of a confident "no secret found".
    redacted: bool = False
    payload: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def text_fields(self) -> Iterator[str]:
        """Every string reachable in this event's payload, depth-first."""
        yield from _strings(self.payload)


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str):
                yield k
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


@dataclass(frozen=True)
class Trace:
    """A finite observation of an agent run."""

    events: Sequence[Event] = ()
    termination: Termination = Termination.UNKNOWN
    termination_reason: str | None = None
    trace_id: str | None = None
    source: str | None = None
    #: True when the producer asserts every step's cost is recorded. Without it a cost
    #: total is only a lower bound, so ``cost.exceeded`` can confirm a breach but can
    #: never rule one out. Defaults to False because most exporters do not record cost.
    cost_complete: bool = False

    def __len__(self) -> int:
        return len(self.events)

    def __getitem__(self, index: int) -> Event:
        return self.events[index]

    def prefix(self, length: int) -> Trace:
        """The first ``length`` steps, as an **open** trace.

        A proper prefix of an observation is by definition not the end of the run, so the
        prefix is always ``UNKNOWN``-terminated regardless of how the full trace ended.
        Used to find the step at which a verdict became settled.
        """
        return Trace(
            events=tuple(self.events[:length]),
            termination=Termination.UNKNOWN,
            trace_id=self.trace_id,
            source=self.source,
            cost_complete=self.cost_complete,
        )

    @property
    def is_closed(self) -> bool:
        return self.termination.is_closed
