"""Predicate expression parsing."""

from __future__ import annotations

import re

import pytest

from inconclusive.ltl3.ast import And, Atom, Not, Or
from inconclusive.ltl3.parser import ContractSyntaxError, parse_expression


def test_bare_predicate() -> None:
    formula = parse_expression("secrets.exposed")
    assert isinstance(formula, Atom)
    assert formula.key == "secrets.exposed"


def test_predicate_with_a_quoted_argument() -> None:
    formula = parse_expression('tool.called("run_tests")')
    assert isinstance(formula, Atom)
    assert formula.key == 'tool.called("run_tests")'


def test_single_quotes_are_accepted() -> None:
    assert parse_expression("tool.called('run_tests')") == parse_expression(
        'tool.called("run_tests")'
    )


def test_numeric_arguments_render_unquoted() -> None:
    formula = parse_expression("cost.exceeded(0.50)")
    assert isinstance(formula, Atom)
    assert formula.key == "cost.exceeded(0.5)"


def test_not_binds_tighter_than_and() -> None:
    formula = parse_expression('not secrets.exposed and tool.called("x")')
    assert isinstance(formula, And)
    assert isinstance(formula.operands[0], Not)


def test_and_binds_tighter_than_or() -> None:
    formula = parse_expression('tool.called("a") and tool.called("b") or tool.called("c")')
    assert isinstance(formula, Or)
    assert isinstance(formula.operands[0], And)


def test_parentheses_override_precedence() -> None:
    formula = parse_expression('tool.called("a") and (tool.called("b") or tool.called("c"))')
    assert isinstance(formula, And)
    assert isinstance(formula.operands[1], Or)


def test_double_negation_parses() -> None:
    formula = parse_expression("not not secrets.exposed")
    assert isinstance(formula, Not)
    assert isinstance(formula.operand, Not)


def test_equal_expressions_compare_equal() -> None:
    """Atom equality keys off the canonical text, which is what makes memoisation safe."""
    assert parse_expression('tool.called("x")') == parse_expression("tool.called('x')")


@pytest.mark.parametrize(
    ("expression", "message"),
    [
        ("", "empty predicate expression"),
        ("and", "expected a predicate name"),
        ('tool.called("x"', re.escape("missing ')'")),
        ('tool.called("x") and', "unexpected end of expression"),
        ('(tool.called("x")', re.escape("missing ')'")),
        ('tool.called("x") tool.called("y")', "unexpected"),
        ("tool.called(@)", "unexpected character"),
        ('tool.called("x",)', "expected an argument"),
        ("tool.called()", "takes 1 argument"),
        ("secrets.exposed(1)", "takes 0 argument"),
        ("nope.predicate", "unknown predicate"),
    ],
)
def test_malformed_expressions_are_rejected_with_a_useful_message(
    expression: str, message: str
) -> None:
    with pytest.raises(ContractSyntaxError, match=message):
        parse_expression(expression)


def test_two_argument_predicate_parses() -> None:
    formula = parse_expression('json.equals("output.status", "ok")')
    assert isinstance(formula, Atom)
    assert formula.predicate.args == ("output.status", "ok")
