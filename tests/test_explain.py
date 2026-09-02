"""Every inconclusive verdict must say what would settle it.

The headline test runs the whole LTL3 case table and asserts the invariant on every row
that lands inconclusive, so the guarantee cannot rot as cases are added.
"""

from __future__ import annotations

import pytest

from conftest import atom, make_trace
from inconclusive.contract import parse_contract
from inconclusive.ltl3.ast import Always, Eventually, Not, after, before, never
from inconclusive.ltl3.eval import evaluate
from inconclusive.ltl3.explain import explain
from inconclusive.report import verify
from inconclusive.trace.events import Event, EventType, Termination, Trace
from inconclusive.verdict import Verdict
from test_ltl3 import CASES

P = atom("p")
Q = atom("q")


@pytest.mark.parametrize("case", CASES, ids=[c.label for c in CASES])
def test_every_inconclusive_case_explains_itself(case: object) -> None:
    """The invariant, asserted across the entire semantics table."""
    assert hasattr(case, "formula")
    trace = make_trace(case.word, case.termination)  # type: ignore[attr-defined]
    result = evaluate(case.formula, trace)  # type: ignore[attr-defined]
    reasons = explain(case.formula, trace)  # type: ignore[attr-defined]
    if result.verdict is not Verdict.INCONCLUSIVE:
        assert reasons == [], "a settled verdict must not produce reasons"
        return
    assert reasons, f"{case.label} is inconclusive with no explanation"  # type: ignore[attr-defined]
    for reason in reasons:
        assert reason.would_settle.strip(), f"empty would_settle on {reason.code}"
        assert reason.text.strip(), f"empty text on {reason.code}"
        assert reason.code


def test_liveness_explanation_names_the_missing_step() -> None:
    trace = make_trace("qq", Termination.TRUNCATED)
    reasons = explain(Eventually(P), trace)
    assert [r.code for r in reasons] == ["unsettled_liveness"]
    assert 'tool.called("p")' in reasons[0].text
    assert "tool_call step whose name matches" in reasons[0].would_settle


def test_liveness_explanation_offers_the_completed_marker_when_termination_is_unstated() -> None:
    """The single most useful thing the tool can tell a user with an unlabelled trace."""
    reasons = explain(Eventually(P), make_trace("qq", Termination.UNKNOWN))
    assert "termination: completed" in reasons[0].would_settle
    assert "FALSE" in reasons[0].would_settle


def test_truncated_traces_are_told_the_step_may_simply_be_missing() -> None:
    trace = Trace(
        events=make_trace("qq").events,
        termination=Termination.TRUNCATED,
        termination_reason="step budget exhausted",
    )
    reasons = explain(Eventually(P), trace)
    assert "step budget exhausted" in reasons[0].would_settle


def test_safety_explanation_says_a_later_step_could_break_it() -> None:
    reasons = explain(never(P), make_trace("qq", Termination.TRUNCATED))
    assert [r.code for r in reasons] == ["unsettled_safety"]
    assert "held through all 2 observed step(s)" in reasons[0].text
    assert "would make it FALSE" in reasons[0].would_settle


def test_unknown_predicate_explanation_names_the_field_to_record() -> None:
    contract = parse_contract({"version": "0.1", "name": "budgeted", "budget": {"dollars": 0.5}})
    trace = Trace(
        events=(Event(type=EventType.TOOL_CALL, name="t"),),
        termination=Termination.COMPLETED,
    )
    result = verify(contract, trace)
    assert result.verdict is Verdict.INCONCLUSIVE
    codes = {r.code for c in result.clauses for r in c.reasons}
    assert "unknown_predicate" in codes
    fixes = [r.would_settle for c in result.clauses for r in c.reasons]
    assert any("cost_complete" in f for f in fixes)


def test_after_is_reported_as_non_monitorable_rather_than_merely_unknown() -> None:
    """A specification no observation can settle is a different message from 'not yet'."""
    reasons = explain(after(P, Q), make_trace("pq", Termination.TRUNCATED))
    assert [r.code for r in reasons] == ["non_monitorable"]
    assert "cannot be settled by any finite observation" in reasons[0].text
    assert "property of the specification" in reasons[0].text
    assert reasons[0].would_settle.strip()


def test_ordinary_always_and_eventually_are_not_called_non_monitorable() -> None:
    """Guard against the over-eager detection this check originally shipped with."""
    for formula in (Always(Not(P)), Eventually(P), never(P), before(P, Q)):
        codes = {r.code for r in explain(formula, make_trace("rr", Termination.TRUNCATED))}
        assert "non_monitorable" not in codes, formula.describe()


def test_settled_verdicts_have_no_reasons() -> None:
    assert explain(Eventually(P), make_trace("qp", Termination.TRUNCATED)) == []
    assert explain(never(P), make_trace("qpq", Termination.TRUNCATED)) == []


def test_reasons_are_deduplicated() -> None:
    trace = Trace(
        events=(
            Event(type=EventType.TOOL_CALL, name=None),
            Event(type=EventType.TOOL_CALL, name=None),
        ),
        termination=Termination.COMPLETED,
    )
    reasons = explain(Eventually(P), trace)
    assert len(reasons) == len({(r.code, r.text) for r in reasons})
