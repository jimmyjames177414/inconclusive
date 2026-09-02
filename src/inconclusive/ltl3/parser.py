"""Parser for the predicate expression language used inside contract clauses.

The grammar is small on purpose -- boolean combination of vocabulary predicates, nothing
temporal. Temporal structure comes from the *clause keys* in the YAML (``always``,
``eventually``, ``before`` ...), so a reader can see the temporal shape of a contract
without parsing anything::

    expr      := or_expr
    or_expr   := and_expr ("or" and_expr)*
    and_expr  := unary ("and" unary)*
    unary     := "not" unary | primary
    primary   := "(" expr ")" | predicate
    predicate := NAME [ "(" arg ("," arg)* ")" ]
    arg       := '"...\"' | "'...'" | bareword-or-number
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..predicates.registry import PredicateError, resolve
from .ast import And, Atom, Formula, Not, Or

_TOKEN_RE = re.compile(
    r"""
    \s*(?:
        (?P<lparen>\()
      | (?P<rparen>\))
      | (?P<comma>,)
      | (?P<string>"[^"]*"|'[^']*')
      | (?P<name>[A-Za-z_][A-Za-z0-9_.\-]*)
      | (?P<number>-?\d+(?:\.\d+)?)
      | (?P<other>\S)
    )
    """,
    re.VERBOSE,
)

_KEYWORDS = {"and", "or", "not"}


class ContractSyntaxError(ValueError):
    """Raised for a malformed predicate expression, with the offending text."""


@dataclass(frozen=True)
class _Token:
    kind: str
    value: str
    pos: int


def _tokenize(text: str) -> list[_Token]:
    tokens: list[_Token] = []
    pos = 0
    while pos < len(text):
        match = _TOKEN_RE.match(text, pos)
        if match is None or match.end() == pos:
            break
        pos = match.end()
        kind = match.lastgroup or "other"
        value = match.group(kind)
        if kind == "other":
            raise ContractSyntaxError(
                f"unexpected character {value!r} at position {match.start(kind)} in {text!r}"
            )
        tokens.append(_Token(kind, value, match.start(kind)))
    return tokens


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.tokens = _tokenize(text)
        self.i = 0

    def peek(self) -> _Token | None:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self) -> _Token:
        token = self.peek()
        if token is None:
            raise ContractSyntaxError(f"unexpected end of expression in {self.text!r}")
        self.i += 1
        return token

    def _at_keyword(self, keyword: str) -> bool:
        token = self.peek()
        return token is not None and token.kind == "name" and token.value == keyword

    def parse(self) -> Formula:
        if not self.tokens:
            raise ContractSyntaxError("empty predicate expression")
        formula = self.parse_or()
        remaining = self.peek()
        if remaining is not None:
            raise ContractSyntaxError(
                f"unexpected {remaining.value!r} at position {remaining.pos} in {self.text!r}"
            )
        return formula

    def parse_or(self) -> Formula:
        parts = [self.parse_and()]
        while self._at_keyword("or"):
            self.take()
            parts.append(self.parse_and())
        return parts[0] if len(parts) == 1 else Or(tuple(parts))

    def parse_and(self) -> Formula:
        parts = [self.parse_unary()]
        while self._at_keyword("and"):
            self.take()
            parts.append(self.parse_unary())
        return parts[0] if len(parts) == 1 else And(tuple(parts))

    def parse_unary(self) -> Formula:
        if self._at_keyword("not"):
            self.take()
            return Not(self.parse_unary())
        return self.parse_primary()

    def parse_primary(self) -> Formula:
        token = self.take()
        if token.kind == "lparen":
            inner = self.parse_or()
            closing = self.peek()
            if closing is None or closing.kind != "rparen":
                raise ContractSyntaxError(f"missing ')' in {self.text!r}")
            self.take()
            return inner
        if token.kind != "name" or token.value in _KEYWORDS:
            raise ContractSyntaxError(
                f"expected a predicate name at position {token.pos} in {self.text!r}, "
                f"got {token.value!r}"
            )
        return self._predicate(token)

    def _predicate(self, name_token: _Token) -> Atom:
        name = name_token.value
        args: tuple[str, ...] = ()
        nxt = self.peek()
        if nxt is not None and nxt.kind == "lparen":
            self.take()
            args = tuple(self._arglist())
        key = _canonical(name, args)
        try:
            bound = resolve(name, args, key)
        except PredicateError as exc:
            raise ContractSyntaxError(str(exc)) from exc
        return Atom(key=bound.key, predicate=bound)

    def _arglist(self) -> list[str]:
        args: list[str] = []
        nxt = self.peek()
        if nxt is not None and nxt.kind == "rparen":
            self.take()
            return args
        while True:
            token = self.take()
            if token.kind == "string":
                args.append(token.value[1:-1])
            elif token.kind in {"name", "number"}:
                args.append(token.value)
            else:
                raise ContractSyntaxError(
                    f"expected an argument at position {token.pos} in {self.text!r}, "
                    f"got {token.value!r}"
                )
            following = self.peek()
            if following is None:
                raise ContractSyntaxError(f"missing ')' in {self.text!r}")
            if following.kind == "comma":
                self.take()
                continue
            if following.kind == "rparen":
                self.take()
                return args
            raise ContractSyntaxError(
                f"expected ',' or ')' at position {following.pos} in {self.text!r}"
            )


def _canonical(name: str, args: tuple[str, ...]) -> str:
    if not args:
        return name
    return f"{name}({', '.join(args)})"


def parse_expression(text: str) -> Formula:
    """Parse one predicate expression into a formula tree."""
    return _Parser(text).parse()
