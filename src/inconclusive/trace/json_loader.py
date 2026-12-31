"""The canonical JSON trace format.

::

    {
      "trace_version": "0.1",
      "trace_id": "pr-success",
      "termination": "completed" | "truncated" | "unknown",
      "termination_reason": "step budget exhausted",
      "cost_complete": true,
      "events": [
        {"type": "tool_call", "name": "run_tests", "status": "ok",
         "cost_usd": 0.01, "input": {...}, "output": {...}}
      ]
    }

``termination`` is the field that decides whether an unmet ``eventually`` is *false* or
*inconclusive*, so it is worth getting right. Omitting it means ``unknown``, which is
treated as truncated -- the conservative choice.

Structural keys on an event (``type``, ``name``, ``status``, ``path``, ``host``,
``cost_usd``, ``redacted``, ``step``) are read into typed fields. **Every other key is
payload** and is what text-scanning predicates such as ``secrets.exposed`` look at.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .events import Event, EventType, Status, Termination, Trace

TRACE_VERSIONS = frozenset({"0.1", "0.1.0"})

STRUCTURAL_KEYS = frozenset(
    {"type", "name", "status", "path", "host", "cost_usd", "redacted", "step"}
)


class TraceError(ValueError):
    """A trace file is malformed."""


def load_json_trace(path: str | Path) -> Trace:
    file_path = Path(path)
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TraceError(f"{file_path}: not valid JSON: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise TraceError(f"{file_path}: not valid UTF-8: {exc}") from exc
    return parse_json_trace(raw, source=str(file_path))


def parse_json_trace(raw: Any, source: str = "<trace>") -> Trace:
    if not isinstance(raw, dict):
        raise TraceError(f"{source}: trace must be a JSON object, got {type(raw).__name__}")

    version = str(raw.get("trace_version", "0.1")).strip()
    if version not in TRACE_VERSIONS:
        raise TraceError(
            f"{source}: trace_version must be one of {sorted(TRACE_VERSIONS)}, got {version!r}"
        )

    events_raw = raw.get("events")
    if not isinstance(events_raw, list):
        raise TraceError(f"{source}: 'events' must be a list")

    termination = _termination(raw.get("termination"), source)
    reason = raw.get("termination_reason")
    if reason is not None and not isinstance(reason, str):
        raise TraceError(f"{source}: 'termination_reason' must be a string")

    events = tuple(_event(item, index, source) for index, item in enumerate(events_raw))
    trace_id = raw.get("trace_id")
    return Trace(
        events=events,
        termination=termination,
        termination_reason=reason,
        trace_id=str(trace_id) if trace_id is not None else None,
        source=source,
        cost_complete=bool(raw.get("cost_complete", False)),
    )


def _termination(value: Any, source: str) -> Termination:
    if value is None:
        return Termination.UNKNOWN
    if not isinstance(value, str):
        raise TraceError(f"{source}: 'termination' must be a string")
    try:
        return Termination(value.strip().lower())
    except ValueError as exc:
        allowed = ", ".join(t.value for t in Termination)
        raise TraceError(
            f"{source}: 'termination' must be one of {allowed}, got {value!r}"
        ) from exc


def _event(raw: Any, index: int, source: str) -> Event:
    if not isinstance(raw, dict):
        raise TraceError(f"{source}: event {index} must be an object, got {type(raw).__name__}")

    type_value = raw.get("type", "other")
    if not isinstance(type_value, str):
        raise TraceError(f"{source}: event {index} 'type' must be a string")
    try:
        event_type = EventType(type_value.strip().lower())
    except ValueError as exc:
        allowed = ", ".join(t.value for t in EventType)
        raise TraceError(
            f"{source}: event {index} has type {type_value!r}; allowed: {allowed}"
        ) from exc

    status_value = raw.get("status", "unknown")
    if not isinstance(status_value, str):
        raise TraceError(f"{source}: event {index} 'status' must be a string")
    try:
        status = Status(status_value.strip().lower())
    except ValueError as exc:
        allowed = ", ".join(s.value for s in Status)
        raise TraceError(
            f"{source}: event {index} has status {status_value!r}; allowed: {allowed}"
        ) from exc

    cost = raw.get("cost_usd")
    if cost is not None and not isinstance(cost, (int, float)):
        raise TraceError(f"{source}: event {index} 'cost_usd' must be a number")

    payload = {k: v for k, v in raw.items() if k not in STRUCTURAL_KEYS}
    return Event(
        type=event_type,
        name=_optional_str(raw.get("name"), index, "name", source),
        status=status,
        path=_optional_str(raw.get("path"), index, "path", source),
        host=_optional_str(raw.get("host"), index, "host", source),
        cost_usd=float(cost) if cost is not None else None,
        redacted=bool(raw.get("redacted", False)),
        payload=payload,
        raw=dict(raw),
    )


def _optional_str(value: Any, index: int, key: str, source: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TraceError(f"{source}: event {index} '{key}' must be a string")
    return value
