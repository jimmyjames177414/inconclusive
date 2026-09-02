"""inconclusive -- three-valued (LTL3) verification of agent traces.

Public surface::

    from inconclusive import load_contract, load_trace, verify, Verdict

    result = verify(load_contract("contract.yaml"), load_trace("trace.json"))
    result.verdict      # Verdict.TRUE / FALSE / INCONCLUSIVE
    result.exit_code    # 0 / 1 / 2
"""

from __future__ import annotations

from ._version import __version__
from .contract import Clause, Contract, ContractError, load_contract, parse_contract
from .ltl3.eval import Evaluation, evaluate
from .ltl3.explain import Reason, explain
from .report import ClauseResult, Result, render_text, to_dict, verify
from .trace import Event, EventType, Status, Termination, Trace, TraceError, load_trace
from .verdict import EXIT_TOOL_ERROR, Kleene, Verdict

__all__ = [
    "EXIT_TOOL_ERROR",
    "Clause",
    "ClauseResult",
    "Contract",
    "ContractError",
    "Evaluation",
    "Event",
    "EventType",
    "Kleene",
    "Reason",
    "Result",
    "Status",
    "Termination",
    "Trace",
    "TraceError",
    "Verdict",
    "__version__",
    "evaluate",
    "explain",
    "load_contract",
    "load_trace",
    "parse_contract",
    "render_text",
    "to_dict",
    "verify",
]
