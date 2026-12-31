"""Trace ingestion: the canonical JSON format and an OTel GenAI span loader."""

from __future__ import annotations

import json
from pathlib import Path

from .events import Event, EventType, Status, Termination, Trace
from .json_loader import TraceError, load_json_trace, parse_json_trace
from .otel_loader import load_otel_trace, parse_otel_trace

__all__ = [
    "Event",
    "EventType",
    "Status",
    "Termination",
    "Trace",
    "TraceError",
    "detect_format",
    "load_json_trace",
    "load_otel_trace",
    "load_trace",
    "parse_json_trace",
    "parse_otel_trace",
]


def detect_format(path: str | Path) -> str:
    """Return ``"otel"`` or ``"json"`` by looking at the file's top-level keys."""
    file_path = Path(path)
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TraceError(f"{file_path}: not valid JSON: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise TraceError(f"{file_path}: not valid UTF-8: {exc}") from exc
    if isinstance(raw, dict) and "resourceSpans" in raw:
        return "otel"
    return "json"


def load_trace(path: str | Path, trace_format: str = "auto") -> Trace:
    """Load a trace, detecting the format when ``trace_format`` is ``"auto"``."""
    resolved = detect_format(path) if trace_format == "auto" else trace_format
    if resolved == "otel":
        return load_otel_trace(path)
    if resolved == "json":
        return load_json_trace(path)
    raise TraceError(f"unknown trace format {trace_format!r}; use auto, json, or otel")
