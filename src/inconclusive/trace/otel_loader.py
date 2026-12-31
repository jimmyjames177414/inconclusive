"""OpenTelemetry GenAI span loader.

Reads OTLP/JSON (``resourceSpans -> scopeSpans -> spans``) and maps spans onto trace
steps using the OpenTelemetry GenAI semantic conventions. Spans are ordered by
``startTimeUnixNano``.

Mapping
-------

============================================  ===================================
``gen_ai.operation.name == "execute_tool"``   ``tool_call``, name ``gen_ai.tool.name``
``gen_ai.operation.name`` any other value     ``message``
``http.request.method`` present               ``http_request``, host ``server.address``
otherwise                                     ``other``
``status.code`` ERROR / OK                    ``status`` error / ok, else unknown
``gen_ai.usage.cost``                         ``cost_usd``
============================================  ===================================

Two things this loader deliberately does **not** do:

* It does not derive cost from token counts. That would require a price table we would
  have to invent and keep current, and an invented cost in a budget clause is worse than
  no cost at all. Without ``gen_ai.usage.cost``, cost predicates report ``unknown``.
* It does not guess termination. OTLP has no notion of "the agent finished vs was cut
  off", so a span export loads as ``termination: unknown`` -- and unknown is treated as
  truncated. Exporters that know better can say so with the extension attributes below.

Extension attributes (namespaced, ignored by every other OTel consumer)::

    inconclusive.termination        "completed" | "truncated" | "unknown"
    inconclusive.termination_reason free text
    inconclusive.cost_complete      bool -- every step's cost is recorded
    inconclusive.redacted           bool -- this span's payload was scrubbed
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .events import Event, EventType, Status, Termination, Trace
from .json_loader import TraceError

TOOL_OPERATION = "execute_tool"

_ERROR_CODES = {2, "STATUS_CODE_ERROR", "ERROR"}
_OK_CODES = {1, "STATUS_CODE_OK", "OK"}


def load_otel_trace(path: str | Path) -> Trace:
    file_path = Path(path)
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TraceError(f"{file_path}: not valid JSON: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise TraceError(f"{file_path}: not valid UTF-8: {exc}") from exc
    return parse_otel_trace(raw, source=str(file_path))


def parse_otel_trace(raw: Any, source: str = "<otel>") -> Trace:
    if not isinstance(raw, dict):
        raise TraceError(f"{source}: OTLP payload must be a JSON object")
    resource_spans = raw.get("resourceSpans")
    if not isinstance(resource_spans, list):
        raise TraceError(f"{source}: expected 'resourceSpans' to be a list")

    spans: list[dict[str, Any]] = []
    for resource in resource_spans:
        if not isinstance(resource, dict):
            continue
        for scope in _list(resource.get("scopeSpans")):
            if not isinstance(scope, dict):
                continue
            for span in _list(scope.get("spans")):
                if isinstance(span, dict):
                    spans.append(span)

    spans.sort(key=_start_time)

    termination = Termination.UNKNOWN
    reason: str | None = None
    cost_complete = False
    events: list[Event] = []

    for span in spans:
        attrs = _attributes(span)
        declared = attrs.get("inconclusive.termination")
        if isinstance(declared, str):
            try:
                termination = Termination(declared.strip().lower())
            except ValueError as exc:
                allowed = ", ".join(t.value for t in Termination)
                raise TraceError(
                    f"{source}: inconclusive.termination must be one of {allowed}, got {declared!r}"
                ) from exc
        declared_reason = attrs.get("inconclusive.termination_reason")
        if isinstance(declared_reason, str):
            reason = declared_reason
        if attrs.get("inconclusive.cost_complete") is True:
            cost_complete = True
        events.append(_event(span, attrs))

    trace_id = _first_trace_id(spans)
    return Trace(
        events=tuple(events),
        termination=termination,
        termination_reason=reason,
        trace_id=trace_id,
        source=source,
        cost_complete=cost_complete,
    )


def _event(span: dict[str, Any], attrs: dict[str, Any]) -> Event:
    operation = attrs.get("gen_ai.operation.name")
    name: str | None = None
    if operation == TOOL_OPERATION:
        event_type = EventType.TOOL_CALL
        tool_name = attrs.get("gen_ai.tool.name")
        name = str(tool_name) if tool_name is not None else _name_after_prefix(span, TOOL_OPERATION)
    elif operation is not None:
        event_type = EventType.MESSAGE
        model = attrs.get("gen_ai.request.model")
        name = str(model) if model is not None else str(operation)
    elif "http.request.method" in attrs:
        event_type = EventType.HTTP_REQUEST
        name = str(attrs["http.request.method"])
    else:
        event_type = EventType.OTHER

    host: str | None = None
    if event_type is EventType.HTTP_REQUEST:
        server = attrs.get("server.address")
        host = str(server) if server is not None else None

    cost_value = attrs.get("gen_ai.usage.cost")
    cost = float(cost_value) if isinstance(cost_value, (int, float)) else None

    return Event(
        type=event_type,
        name=name,
        status=_status(span),
        path=None,
        host=host,
        cost_usd=cost,
        redacted=attrs.get("inconclusive.redacted") is True,
        payload=dict(attrs),
        raw=dict(span),
    )


def _status(span: dict[str, Any]) -> Status:
    status = span.get("status")
    if not isinstance(status, dict):
        return Status.UNKNOWN
    code = status.get("code")
    if code in _ERROR_CODES:
        return Status.ERROR
    if code in _OK_CODES:
        return Status.OK
    return Status.UNKNOWN


def _attributes(span: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for attribute in _list(span.get("attributes")):
        if not isinstance(attribute, dict):
            continue
        key = attribute.get("key")
        if not isinstance(key, str):
            continue
        out[key] = _any_value(attribute.get("value"))
    return out


def _any_value(value: Any) -> Any:
    """Unwrap an OTLP AnyValue into a plain Python value."""
    if not isinstance(value, dict):
        return value
    if "stringValue" in value:
        return value["stringValue"]
    if "boolValue" in value:
        return bool(value["boolValue"])
    if "intValue" in value:
        try:
            return int(value["intValue"])
        except (TypeError, ValueError):  # pragma: no cover - malformed export
            return value["intValue"]
    if "doubleValue" in value:
        return value["doubleValue"]
    if "arrayValue" in value:
        inner = value["arrayValue"]
        values = inner.get("values") if isinstance(inner, dict) else None
        return [_any_value(v) for v in _list(values)]
    if "kvlistValue" in value:
        inner = value["kvlistValue"]
        pairs = inner.get("values") if isinstance(inner, dict) else None
        out: dict[str, Any] = {}
        for pair in _list(pairs):
            if isinstance(pair, dict) and isinstance(pair.get("key"), str):
                out[pair["key"]] = _any_value(pair.get("value"))
        return out
    return value


def _name_after_prefix(span: dict[str, Any], prefix: str) -> str | None:
    name = span.get("name")
    if not isinstance(name, str):
        return None
    if name.startswith(prefix + " "):
        return name[len(prefix) + 1 :]
    return name


def _first_trace_id(spans: list[dict[str, Any]]) -> str | None:
    for span in spans:
        trace_id = span.get("traceId")
        if isinstance(trace_id, str) and trace_id:
            return trace_id
    return None


def _start_time(span: dict[str, Any]) -> int:
    value = span.get("startTimeUnixNano")
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []
