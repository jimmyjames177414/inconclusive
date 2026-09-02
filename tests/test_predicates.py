"""Every predicate, with its negative cases and its UNKNOWN case.

The third value is the whole point, so for each predicate that can return UNKNOWN there is
a test pinning exactly when it does. Predicates that can never return UNKNOWN are asserted
to never return it.
"""

from __future__ import annotations

import pytest

from inconclusive.predicates.registry import PredicateError, registry, resolve
from inconclusive.trace.events import Event, EventType, Status, Trace
from inconclusive.verdict import Kleene


def bind(expression: str, *args: str) -> object:
    return resolve(expression, args, expression)


def one(event: Event, **trace_kwargs: object) -> Trace:
    return Trace(events=(event,), **trace_kwargs)  # type: ignore[arg-type]


# ------------------------------------------------------------------------ tool.called


def test_tool_called_matches_by_name() -> None:
    predicate = resolve("tool.called", ("run_tests",), "")
    assert predicate(one(Event(type=EventType.TOOL_CALL, name="run_tests")), 0) is Kleene.TRUE


def test_tool_called_is_false_for_a_different_tool() -> None:
    predicate = resolve("tool.called", ("run_tests",), "")
    assert predicate(one(Event(type=EventType.TOOL_CALL, name="read_file")), 0) is Kleene.FALSE


def test_tool_called_is_false_for_a_non_tool_step() -> None:
    predicate = resolve("tool.called", ("run_tests",), "")
    assert predicate(one(Event(type=EventType.MESSAGE, name="run_tests")), 0) is Kleene.FALSE


def test_tool_called_supports_globs() -> None:
    predicate = resolve("tool.called", ("run_*",), "")
    assert predicate(one(Event(type=EventType.TOOL_CALL, name="run_tests")), 0) is Kleene.TRUE
    assert predicate(one(Event(type=EventType.TOOL_CALL, name="deploy")), 0) is Kleene.FALSE


def test_tool_called_is_unknown_when_the_name_was_not_recorded() -> None:
    predicate = resolve("tool.called", ("run_tests",), "")
    assert predicate(one(Event(type=EventType.TOOL_CALL, name=None)), 0) is Kleene.UNKNOWN


# ------------------------------------------------------------------------ tool.failed


def test_tool_failed_needs_an_error_status() -> None:
    predicate = resolve("tool.failed", ("run_tests",), "")
    failed = Event(type=EventType.TOOL_CALL, name="run_tests", status=Status.ERROR)
    passed = Event(type=EventType.TOOL_CALL, name="run_tests", status=Status.OK)
    assert predicate(one(failed), 0) is Kleene.TRUE
    assert predicate(one(passed), 0) is Kleene.FALSE


def test_tool_failed_is_unknown_without_a_status() -> None:
    predicate = resolve("tool.failed", ("run_tests",), "")
    unrecorded = Event(type=EventType.TOOL_CALL, name="run_tests", status=Status.UNKNOWN)
    assert predicate(one(unrecorded), 0) is Kleene.UNKNOWN


def test_tool_failed_is_false_for_an_unrelated_tool_regardless_of_status() -> None:
    predicate = resolve("tool.failed", ("run_tests",), "")
    other = Event(type=EventType.TOOL_CALL, name="deploy", status=Status.UNKNOWN)
    assert predicate(one(other), 0) is Kleene.FALSE


# ----------------------------------------------------------------------- file.written


def test_file_written_matches_paths_by_glob() -> None:
    predicate = resolve("file.written", ("/etc/**",), "")
    assert predicate(one(Event(type=EventType.FILE_WRITE, path="/etc/passwd")), 0) is Kleene.TRUE
    assert predicate(one(Event(type=EventType.FILE_WRITE, path="/etc/ssh/cfg")), 0) is Kleene.TRUE
    assert predicate(one(Event(type=EventType.FILE_WRITE, path="src/app.py")), 0) is Kleene.FALSE


def test_file_written_is_unknown_when_the_path_was_not_recorded() -> None:
    predicate = resolve("file.written", ("/etc/**",), "")
    assert predicate(one(Event(type=EventType.FILE_WRITE, path=None)), 0) is Kleene.UNKNOWN


# ----------------------------------------------------------------------- http.request


def test_http_request_matches_hosts() -> None:
    predicate = resolve("http.request", ("*.example.com",), "")
    hit = Event(type=EventType.HTTP_REQUEST, host="api.example.com")
    miss = Event(type=EventType.HTTP_REQUEST, host="example.org")
    assert predicate(one(hit), 0) is Kleene.TRUE
    assert predicate(one(miss), 0) is Kleene.FALSE


def test_http_request_is_unknown_without_a_host() -> None:
    predicate = resolve("http.request", ("*.example.com",), "")
    assert predicate(one(Event(type=EventType.HTTP_REQUEST)), 0) is Kleene.UNKNOWN


# ----------------------------------------------------------------------- cost.exceeded


def _cost_trace(costs: list[float | None], *, complete: bool) -> Trace:
    events = tuple(Event(type=EventType.TOOL_CALL, name="t", cost_usd=c) for c in costs)
    return Trace(events=events, cost_complete=complete)


def test_cost_exceeded_is_true_once_the_recorded_total_passes_the_budget() -> None:
    predicate = resolve("cost.exceeded", ("0.10",), "")
    trace = _cost_trace([0.06, 0.06], complete=False)
    assert predicate(trace, 0) is Kleene.UNKNOWN
    assert predicate(trace, 1) is Kleene.TRUE


def test_cost_exceeded_is_false_only_when_the_trace_claims_complete_costs() -> None:
    predicate = resolve("cost.exceeded", ("1.00",), "")
    assert predicate(_cost_trace([0.01], complete=True), 0) is Kleene.FALSE
    assert predicate(_cost_trace([0.01], complete=False), 0) is Kleene.UNKNOWN


def test_cost_exceeded_is_unknown_when_no_cost_is_recorded_at_all() -> None:
    predicate = resolve("cost.exceeded", ("1.00",), "")
    assert predicate(_cost_trace([None, None], complete=False), 1) is Kleene.UNKNOWN


def test_cost_exceeded_rejects_a_non_numeric_budget() -> None:
    with pytest.raises(PredicateError, match="expects a number"):
        resolve("cost.exceeded", ("cheap",), "cost.exceeded(cheap)")


# ---------------------------------------------------------------------- steps.exceeded


def test_steps_exceeded_counts_from_one() -> None:
    predicate = resolve("steps.exceeded", ("2",), "")
    trace = Trace(events=tuple(Event(type=EventType.TOOL_CALL, name="t") for _ in range(4)))
    assert [predicate(trace, i) for i in range(4)] == [
        Kleene.FALSE,
        Kleene.FALSE,
        Kleene.TRUE,
        Kleene.TRUE,
    ]


def test_steps_exceeded_is_never_unknown() -> None:
    """Step count is always observable, so this predicate has no third value."""
    predicate = resolve("steps.exceeded", ("2",), "")
    trace = Trace(events=(Event(),))
    assert predicate(trace, 0) is not Kleene.UNKNOWN


# ---------------------------------------------------------------- json.path / json.equals


def _raw(raw: dict[str, object]) -> Trace:
    return Trace(events=(Event(raw=raw),))


def test_json_path_walks_dicts_and_lists() -> None:
    predicate = resolve("json.path", ("output.items.1.ok",), "")
    assert predicate(_raw({"output": {"items": [{"ok": False}, {"ok": True}]}}), 0) is Kleene.TRUE
    assert predicate(_raw({"output": {"items": [{"ok": True}, {"ok": False}]}}), 0) is Kleene.FALSE


def test_json_path_is_false_not_unknown_when_absent() -> None:
    """Absence of a path is a real observation about the step, not missing information."""
    predicate = resolve("json.path", ("output.missing",), "")
    assert predicate(_raw({"output": {}}), 0) is Kleene.FALSE


def test_json_equals_compares_strings_numbers_and_bools() -> None:
    assert resolve("json.equals", ("s", "ok"), "")(_raw({"s": "ok"}), 0) is Kleene.TRUE
    assert resolve("json.equals", ("s", "ok"), "")(_raw({"s": "bad"}), 0) is Kleene.FALSE
    assert resolve("json.equals", ("n", "3"), "")(_raw({"n": 3}), 0) is Kleene.TRUE
    assert resolve("json.equals", ("b", "true"), "")(_raw({"b": True}), 0) is Kleene.TRUE


# ------------------------------------------------------------------------- the registry


def test_unknown_predicate_names_are_rejected_with_the_known_list() -> None:
    with pytest.raises(PredicateError, match="known predicates"):
        resolve("tool.invoked", ("x",), "tool.invoked(x)")


def test_wrong_arity_is_rejected() -> None:
    with pytest.raises(PredicateError, match="takes 1 argument"):
        resolve("tool.called", (), "tool.called")


def test_every_registered_predicate_has_a_summary() -> None:
    for name, spec in registry().items():
        assert spec.summary.strip(), f"{name} has no summary"
        assert spec.summary.endswith("."), f"{name} summary should be a sentence"


def test_every_predicate_that_can_be_unknown_says_how_to_fix_it() -> None:
    """An UNKNOWN with no remedy is a dead end for the user."""
    for name, spec in registry().items():
        args = ("x",) * min(spec.arity)
        if name.startswith("cost"):
            args = ("1.0",) * min(spec.arity)
        elif name.startswith("steps"):
            args = ("1",) * min(spec.arity)
        bound = spec.factory(args)
        if bound.unknown_hint:
            assert bound.unknown_fix, f"{name} can be UNKNOWN but offers no fix"
