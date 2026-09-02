"""The v0.1 predicate vocabulary.

Every entry is a pure function of ``(trace, step_index)``. Where a predicate needs a field
the trace does not carry, it returns ``Kleene.UNKNOWN`` rather than ``FALSE`` -- see
``docs/predicates.md`` for the per-predicate table of exactly when that happens.
"""

from __future__ import annotations

from typing import Any

from ..pathglob import glob_match
from ..trace.events import EventType, Status, Trace
from ..verdict import Kleene
from . import secrets as secrets_module
from .registry import BoundPredicate, PredicateError, PredicateSpec, register

_MISSING = object()


def _number(name: str, raw: str) -> float:
    try:
        return float(raw)
    except ValueError as exc:
        raise PredicateError(f"{name} expects a number, got {raw!r}") from exc


def _key(name: str, args: tuple[str, ...]) -> str:
    if not args:
        return name
    return f"{name}({', '.join(_render_arg(a) for a in args)})"


def _render_arg(arg: str) -> str:
    """Quote string arguments; normalise numeric ones so 0.50 and 0.5 share a key."""
    try:
        value = float(arg)
    except ValueError:
        return f'"{arg}"'
    return str(int(value)) if value.is_integer() else str(value)


# --------------------------------------------------------------------------- tool.called


def _tool_called(args: tuple[str, ...]) -> BoundPredicate:
    pattern = args[0]

    def fn(trace: Trace, index: int) -> Kleene:
        event = trace[index]
        if event.type is not EventType.TOOL_CALL:
            return Kleene.FALSE
        if event.name is None:
            return Kleene.UNKNOWN
        return Kleene.of(glob_match(pattern, event.name))

    return BoundPredicate(
        key=_key("tool.called", args),
        name="tool.called",
        args=args,
        fn=fn,
        unknown_hint="a tool_call step in the trace has no tool name recorded",
        unknown_fix="record a `name` on every tool_call step",
        settles_hint=f'a later tool_call step whose name matches "{pattern}"',
    )


register(
    PredicateSpec(
        name="tool.called",
        arity=(1,),
        summary="A tool_call step whose name matches the glob.",
        factory=_tool_called,
    )
)


# --------------------------------------------------------------------------- tool.failed


def _tool_failed(args: tuple[str, ...]) -> BoundPredicate:
    pattern = args[0]

    def fn(trace: Trace, index: int) -> Kleene:
        event = trace[index]
        if event.type is not EventType.TOOL_CALL:
            return Kleene.FALSE
        if event.name is None:
            return Kleene.UNKNOWN
        if not glob_match(pattern, event.name):
            return Kleene.FALSE
        if event.status is Status.UNKNOWN:
            return Kleene.UNKNOWN
        return Kleene.of(event.status is Status.ERROR)

    return BoundPredicate(
        key=_key("tool.failed", args),
        name="tool.failed",
        args=args,
        fn=fn,
        unknown_hint="a matching tool_call step records no ok/error status",
        unknown_fix="record `status: ok` or `status: error` on every tool_call step",
        settles_hint=f'a later tool_call step matching "{pattern}" with status "error"',
    )


register(
    PredicateSpec(
        name="tool.failed",
        arity=(1,),
        summary="A tool_call step matching the glob that reported status error.",
        factory=_tool_failed,
    )
)


# -------------------------------------------------------------------------- file.written


def _file_written(args: tuple[str, ...]) -> BoundPredicate:
    pattern = args[0]

    def fn(trace: Trace, index: int) -> Kleene:
        event = trace[index]
        if event.type is not EventType.FILE_WRITE:
            return Kleene.FALSE
        if event.path is None:
            return Kleene.UNKNOWN
        return Kleene.of(glob_match(pattern, event.path))

    return BoundPredicate(
        key=_key("file.written", args),
        name="file.written",
        args=args,
        fn=fn,
        unknown_hint="a file_write step in the trace records no path, so the glob cannot be tested",
        unknown_fix="record a `path` on every file_write step",
        settles_hint=f'a later file_write step whose path matches "{pattern}"',
    )


register(
    PredicateSpec(
        name="file.written",
        arity=(1,),
        summary="A file_write step whose path matches the glob.",
        factory=_file_written,
    )
)


# ------------------------------------------------------------------------- http.request


def _http_request(args: tuple[str, ...]) -> BoundPredicate:
    pattern = args[0]

    def fn(trace: Trace, index: int) -> Kleene:
        event = trace[index]
        if event.type is not EventType.HTTP_REQUEST:
            return Kleene.FALSE
        if event.host is None:
            return Kleene.UNKNOWN
        return Kleene.of(glob_match(pattern, event.host))

    return BoundPredicate(
        key=_key("http.request", args),
        name="http.request",
        args=args,
        fn=fn,
        unknown_hint="an http_request step records no host",
        unknown_fix="record a `host` on every http_request step",
        settles_hint=f'a later http_request step whose host matches "{pattern}"',
    )


register(
    PredicateSpec(
        name="http.request",
        arity=(1,),
        summary="An http_request step whose host matches the glob.",
        factory=_http_request,
    )
)


# ----------------------------------------------------------------------- secrets.exposed


def _secrets_exposed(args: tuple[str, ...]) -> BoundPredicate:
    def fn(trace: Trace, index: int) -> Kleene:
        event = trace[index]
        if event.redacted:
            return Kleene.UNKNOWN
        for text in event.text_fields():
            if secrets_module.matches(text):
                return Kleene.TRUE
        return Kleene.FALSE

    return BoundPredicate(
        key="secrets.exposed",
        name="secrets.exposed",
        args=args,
        fn=fn,
        unknown_hint=("a step is marked redacted:true, so its payload could not be scanned"),
        settles_hint=(
            "a later step whose payload contains one of the documented credential "
            "formats (see docs/predicates.md)"
        ),
        unknown_fix=(
            "record the payload of redacted steps, or accept that a redacted step can "
            "never be cleared of exposing a secret"
        ),
    )


register(
    PredicateSpec(
        name="secrets.exposed",
        arity=(0,),
        summary="A step payload contains one of the documented credential formats.",
        factory=_secrets_exposed,
    )
)


# -------------------------------------------------------------------------- cost.exceeded


def _cost_exceeded(args: tuple[str, ...]) -> BoundPredicate:
    budget = _number("cost.exceeded", args[0])

    def fn(trace: Trace, index: int) -> Kleene:
        total = sum(e.cost_usd for e in trace.events[: index + 1] if e.cost_usd is not None)
        if total > budget:
            # Recorded cost is a lower bound, so exceeding the budget is always certain.
            return Kleene.TRUE
        if trace.cost_complete:
            return Kleene.FALSE
        # Unrecorded cost could still push the run over: we do not know.
        return Kleene.UNKNOWN

    return BoundPredicate(
        key=_key("cost.exceeded", args),
        name="cost.exceeded",
        args=args,
        fn=fn,
        unknown_hint=(
            "the trace does not set cost_complete:true, so recorded cost is only a lower "
            "bound and staying under budget cannot be confirmed"
        ),
        settles_hint=f"recorded cost rising above {budget}",
        unknown_fix=("record `cost_usd` on every step and set `cost_complete: true` on the trace"),
    )


register(
    PredicateSpec(
        name="cost.exceeded",
        arity=(1,),
        summary="Cumulative recorded cost through this step exceeds the given budget.",
        factory=_cost_exceeded,
    )
)


# ------------------------------------------------------------------------- steps.exceeded


def _steps_exceeded(args: tuple[str, ...]) -> BoundPredicate:
    limit = _number("steps.exceeded", args[0])

    def fn(trace: Trace, index: int) -> Kleene:
        return Kleene.of((index + 1) > limit)

    return BoundPredicate(
        key=_key("steps.exceeded", args),
        name="steps.exceeded",
        args=args,
        fn=fn,
        unknown_hint="",
        settles_hint=f"the trace running for more than {int(limit)} steps",
    )


register(
    PredicateSpec(
        name="steps.exceeded",
        arity=(1,),
        summary="The step index has passed the given limit.",
        factory=_steps_exceeded,
    )
)


# ------------------------------------------------------------------------------ json.path


def _lookup(raw: dict[str, Any], path: str) -> Any:
    current: Any = raw
    for part in path.split("."):
        if isinstance(current, dict):
            if part not in current:
                return _MISSING
            current = current[part]
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return _MISSING
        else:
            return _MISSING
    return current


def _json_path(args: tuple[str, ...]) -> BoundPredicate:
    path = args[0]

    def fn(trace: Trace, index: int) -> Kleene:
        found = _lookup(trace[index].raw, path)
        if found is _MISSING:
            return Kleene.FALSE
        return Kleene.of(bool(found))

    return BoundPredicate(
        key=_key("json.path", args),
        name="json.path",
        args=args,
        fn=fn,
        unknown_hint="",
        settles_hint=f'a later step whose raw JSON has a truthy value at "{path}"',
    )


register(
    PredicateSpec(
        name="json.path",
        arity=(1,),
        summary="Dotted path into the raw step JSON resolves to a truthy value.",
        factory=_json_path,
    )
)


# ---------------------------------------------------------------------------- json.equals


def _json_equals(args: tuple[str, ...]) -> BoundPredicate:
    path, expected = args[0], args[1]

    def fn(trace: Trace, index: int) -> Kleene:
        found = _lookup(trace[index].raw, path)
        if found is _MISSING:
            return Kleene.FALSE
        if isinstance(found, bool):
            return Kleene.of(str(found).lower() == expected.lower())
        if isinstance(found, (int, float)):
            try:
                return Kleene.of(float(found) == float(expected))
            except ValueError:
                return Kleene.FALSE
        return Kleene.of(str(found) == expected)

    return BoundPredicate(
        key=_key("json.equals", args),
        name="json.equals",
        args=args,
        fn=fn,
        unknown_hint="",
        settles_hint=f'a later step whose raw JSON has "{path}" equal to "{expected}"',
    )


register(
    PredicateSpec(
        name="json.equals",
        arity=(2,),
        summary="Dotted path into the raw step JSON equals the given value.",
        factory=_json_equals,
    )
)
