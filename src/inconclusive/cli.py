"""Command line interface.

Exit codes are the point of this tool, so they are spelled out here and tested in
``tests/test_exit_codes.py``::

    0  true          every clause is settled true
    1  false         at least one clause is settled false
    2  inconclusive  nothing is false, but at least one clause is unsettled
    3  tool error    mistyped command, bad contract, unreadable trace, crash -- never a verdict

CI decides for itself whether 2 is acceptable. ``inconclusive verify ... || test $? -eq 2``
accepts it, and still fails on 1 and 3; a bare check for 0 does not accept it. Neither is
imposed.

Python itself ends with 1 if this module cannot be imported, and with 120 if the output
cannot be written.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from collections.abc import Sequence
from typing import NoReturn, TextIO

from ._version import __version__
from .contract import ContractError, load_contract
from .predicates.registry import registry
from .report import render_text, to_dict, verify
from .trace import TraceError, load_trace
from .verdict import EXIT_TOOL_ERROR

PROG = "inconclusive"


class _Parser(argparse.ArgumentParser):
    """argparse leaves with 2 on wrong usage, which here would read as "inconclusive"."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_TOOL_ERROR, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog=PROG,
        description=(
            "Verify a contract against a recorded agent trace using three-valued LTL3 "
            "semantics: true, false, or inconclusive."
        ),
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    verify_cmd = sub.add_parser("verify", help="verify a contract against a trace")
    verify_cmd.add_argument("contract", help="path to a contract YAML file")
    verify_cmd.add_argument("trace", help="path to a trace file")
    verify_cmd.add_argument(
        "--explain",
        action="store_true",
        help="for every inconclusive clause, say what would settle it",
    )
    verify_cmd.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
        help="output format (default: text)",
    )
    verify_cmd.add_argument(
        "--trace-format",
        choices=("auto", "json", "otel"),
        default="auto",
        help="trace file format (default: auto-detect)",
    )

    sub.add_parser("predicates", help="list the predicate vocabulary")
    return parser


def main(argv: Sequence[str] | None = None, stdout: TextIO | None = None) -> int:
    out = stdout if stdout is not None else sys.stdout
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "predicates":
            return _predicates(out)
        return _verify(args, out)
    except Exception:
        # Python leaves with 1 after an uncaught exception, which here would read as "false".
        traceback.print_exc()
        return EXIT_TOOL_ERROR


def _verify(args: argparse.Namespace, out: TextIO) -> int:
    try:
        contract = load_contract(args.contract)
        trace = load_trace(args.trace, args.trace_format)
    except (ContractError, TraceError) as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return EXIT_TOOL_ERROR
    except OSError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return EXIT_TOOL_ERROR

    result = verify(contract, trace)
    if args.output_format == "json":
        print(json.dumps(to_dict(result), indent=2), file=out)
    else:
        print(render_text(result, show_explain=args.explain), file=out)
    return result.exit_code


def _predicates(out: TextIO) -> int:
    table = registry()
    for name in sorted(table):
        spec = table[name]
        arity = "/".join(str(a) for a in sorted(spec.arity))
        print(f"{name}  (arity {arity})", file=out)
        print(f"    {spec.summary}", file=out)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
