"""Contract YAML -> clauses -> formula trees.

The temporal shape of a contract lives in its *keys*, not in an expression language, so
the file is readable without knowing LTL. Each key becomes one or more clauses, and each
clause is verified independently so the report can show which one is unsettled.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .ltl3 import ast
from .ltl3.ast import Formula
from .ltl3.parser import ContractSyntaxError, parse_expression

SUPPORTED_VERSIONS = frozenset({"0.1", "0.1.0"})

TOP_LEVEL_KEYS = frozenset(
    {
        "version",
        "name",
        "description",
        "always",
        "never",
        "eventually",
        "before",
        "after",
        "until",
        "budget",
    }
)

BUDGET_KEYS = frozenset({"steps", "dollars"})


class ContractError(ValueError):
    """A contract file is malformed. The message names the offending key."""


@dataclass(frozen=True)
class Clause:
    """One independently-verified obligation."""

    kind: str
    label: str
    formula: Formula
    source: str


@dataclass(frozen=True)
class Contract:
    name: str
    version: str
    clauses: tuple[Clause, ...]
    description: str | None = None
    path: str | None = None


def load_contract(path: str | Path) -> Contract:
    """Read and validate a contract YAML file."""
    file_path = Path(path)
    try:
        raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ContractError(f"{file_path}: not valid YAML: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ContractError(f"{file_path}: not valid UTF-8: {exc}") from exc
    contract = parse_contract(raw, source=str(file_path))
    return Contract(
        name=contract.name,
        version=contract.version,
        clauses=contract.clauses,
        description=contract.description,
        path=str(file_path),
    )


def parse_contract(raw: Any, source: str = "<contract>") -> Contract:
    if not isinstance(raw, dict):
        raise ContractError(f"{source}: contract must be a mapping, got {type(raw).__name__}")

    unknown = sorted(set(raw) - TOP_LEVEL_KEYS)
    if unknown:
        allowed = ", ".join(sorted(TOP_LEVEL_KEYS))
        raise ContractError(f"{source}: unknown key(s) {unknown}. allowed keys: {allowed}")

    version = str(raw.get("version", "")).strip()
    if version not in SUPPORTED_VERSIONS:
        raise ContractError(
            f"{source}: version must be one of {sorted(SUPPORTED_VERSIONS)}, got {version!r}"
        )

    name = raw.get("name")
    if name is not None and not isinstance(name, str):
        raise ContractError(f"{source}: name must be a string")

    description = raw.get("description")
    if description is not None and not isinstance(description, str):
        raise ContractError(f"{source}: description must be a string")

    clauses: list[Clause] = []
    clauses.extend(_simple_clauses(raw.get("always"), "always", source))
    clauses.extend(_simple_clauses(raw.get("never"), "never", source))
    clauses.extend(_simple_clauses(raw.get("eventually"), "eventually", source))
    clauses.extend(_ordering_clauses(raw.get("before"), "before", source))
    clauses.extend(_ordering_clauses(raw.get("after"), "after", source))
    clauses.extend(_until_clauses(raw.get("until"), source))
    clauses.extend(_budget_clauses(raw.get("budget"), source))

    if not clauses:
        raise ContractError(f"{source}: contract has no clauses; nothing to verify")

    return Contract(
        name=name or "unnamed",
        version=version,
        clauses=tuple(clauses),
        description=description,
    )


# ------------------------------------------------------------------ clause builders


def _simple_clauses(node: Any, kind: str, source: str) -> list[Clause]:
    if node is None:
        return []
    out: list[Clause] = []
    for item in _as_list(node, kind, source):
        formula = _expr(item, f"{source}: {kind}")
        text = _describe(item)
        if kind == "always":
            out.append(Clause(kind, f"always {text}", ast.Always(formula), text))
        elif kind == "never":
            out.append(Clause(kind, f"never {text}", ast.never(formula), text))
        else:
            out.append(Clause(kind, f"eventually {text}", ast.Eventually(formula), text))
    return out


def _ordering_clauses(node: Any, kind: str, source: str) -> list[Clause]:
    if node is None:
        return []
    if not isinstance(node, dict):
        raise ContractError(
            f"{source}: '{kind}' must be a mapping of trigger -> {{require: [...]}}"
        )
    out: list[Clause] = []
    for trigger_text, body in node.items():
        if not isinstance(trigger_text, str):
            raise ContractError(f"{source}: '{kind}' trigger keys must be strings")
        if not isinstance(body, dict) or "require" not in body:
            raise ContractError(
                f"{source}: '{kind}: {trigger_text}' must be a mapping containing 'require'"
            )
        extra = sorted(set(body) - {"require"})
        if extra:
            raise ContractError(f"{source}: '{kind}: {trigger_text}' has unknown key(s) {extra}")
        trigger = _expr(trigger_text, f"{source}: {kind} trigger")
        for requirement in _as_list(body["require"], f"{kind}.require", source):
            required = _expr(requirement, f"{source}: {kind}.require")
            req_text = _describe(requirement)
            formula = (
                ast.before(trigger, required) if kind == "before" else ast.after(trigger, required)
            )
            label = (
                f"before {trigger_text} require {req_text}"
                if kind == "before"
                else f"after {trigger_text} require {req_text}"
            )
            out.append(Clause(kind, label, formula, f"{trigger_text} -> {req_text}"))
    return out


def _until_clauses(node: Any, source: str) -> list[Clause]:
    if node is None:
        return []
    out: list[Clause] = []
    for item in _as_list(node, "until", source):
        if not isinstance(item, dict) or set(item) != {"hold", "until"}:
            raise ContractError(
                f"{source}: each 'until' entry must be a mapping with exactly "
                f"'hold' and 'until', got {item!r}"
            )
        hold = _expr(item["hold"], f"{source}: until.hold")
        goal = _expr(item["until"], f"{source}: until.until")
        label = f"{_describe(item['hold'])} until {_describe(item['until'])}"
        out.append(Clause("until", label, ast.Until(hold, goal), label))
    return out


def _budget_clauses(node: Any, source: str) -> list[Clause]:
    if node is None:
        return []
    if not isinstance(node, dict):
        raise ContractError(f"{source}: 'budget' must be a mapping")
    unknown = sorted(set(node) - BUDGET_KEYS)
    if unknown:
        raise ContractError(
            f"{source}: unknown budget key(s) {unknown}. allowed: {sorted(BUDGET_KEYS)}"
        )
    out: list[Clause] = []
    if "steps" in node:
        limit = _positive_number(node["steps"], "budget.steps", source)
        expr = f"steps.exceeded({_fmt(limit)})"
        out.append(
            Clause(
                "budget",
                f"budget steps <= {_fmt(limit)}",
                ast.never(parse_expression(expr)),
                expr,
            )
        )
    if "dollars" in node:
        limit = _positive_number(node["dollars"], "budget.dollars", source)
        expr = f"cost.exceeded({_fmt(limit)})"
        out.append(
            Clause(
                "budget",
                f"budget dollars <= {_fmt(limit)}",
                ast.never(parse_expression(expr)),
                expr,
            )
        )
    return out


# ------------------------------------------------------------------------ helpers


def _as_list(node: Any, key: str, source: str) -> Sequence[Any]:
    if isinstance(node, (str, dict)):
        return [node]
    if isinstance(node, list):
        if not node:
            raise ContractError(f"{source}: '{key}' is empty")
        return node
    raise ContractError(f"{source}: '{key}' must be a string, mapping, or list")


def _expr(node: Any, where: str) -> Formula:
    """Parse either an expression string or the structured ``{not:|and:|or:}`` form."""
    if isinstance(node, str):
        try:
            return parse_expression(node)
        except ContractSyntaxError as exc:
            raise ContractError(f"{where}: {exc}") from exc
    if isinstance(node, dict):
        if len(node) != 1:
            raise ContractError(
                f"{where}: a structured expression must have exactly one key "
                f"(not/and/or), got {sorted(node)}"
            )
        ((op, value),) = node.items()
        if op == "not":
            return ast.Not(_expr(value, where))
        if op in {"and", "or"}:
            operands = tuple(_expr(v, where) for v in _as_list(value, op, where))
            return ast.And(operands) if op == "and" else ast.Or(operands)
        raise ContractError(f"{where}: unknown expression operator {op!r}; use not/and/or")
    raise ContractError(f"{where}: expected a string or mapping, got {type(node).__name__}")


def _describe(node: Any) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, dict) and len(node) == 1:
        ((op, value),) = node.items()
        if op == "not":
            return f"not {_describe(value)}"
        if op in {"and", "or"}:
            items: Iterable[Any] = value if isinstance(value, list) else [value]
            return "(" + f" {op} ".join(_describe(v) for v in items) + ")"
    return str(node)  # pragma: no cover - _expr rejects anything else first


def _positive_number(value: Any, key: str, source: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{source}: '{key}' must be a number, got {value!r}")
    if value < 0:
        raise ContractError(f"{source}: '{key}' must not be negative, got {value!r}")
    return float(value)


def _fmt(value: float) -> str:
    return str(int(value)) if value.is_integer() else str(value)
