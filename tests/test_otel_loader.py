"""OTel GenAI span ingestion, against a fixture shaped like a real OTLP/JSON export."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from inconclusive.predicates.registry import resolve
from inconclusive.trace import detect_format, load_trace
from inconclusive.trace.events import EventType, Status, Termination
from inconclusive.trace.json_loader import TraceError
from inconclusive.trace.otel_loader import parse_otel_trace
from inconclusive.verdict import Kleene

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "traces" / "otel-genai-spans.json"


def test_format_is_detected_from_the_payload() -> None:
    assert detect_format(FIXTURE) == "otel"


def test_spans_become_steps_in_start_time_order() -> None:
    trace = load_trace(FIXTURE)
    assert [e.type for e in trace.events] == [
        EventType.MESSAGE,
        EventType.TOOL_CALL,
        EventType.TOOL_CALL,
        EventType.HTTP_REQUEST,
    ]
    assert [e.name for e in trace.events] == ["gpt-oss-20b", "read_file", "run_tests", "GET"]


def test_span_status_maps_to_step_status() -> None:
    trace = load_trace(FIXTURE)
    assert trace.events[1].status is Status.OK
    assert trace.events[2].status is Status.ERROR


def test_http_host_is_read_from_server_address() -> None:
    trace = load_trace(FIXTURE)
    assert trace.events[3].host == "api.example.com"


def test_recorded_cost_is_read_but_never_derived_from_tokens() -> None:
    """Deriving cost from tokens would need an invented price table."""
    trace = load_trace(FIXTURE)
    assert trace.events[0].cost_usd == 0.004
    assert trace.events[1].cost_usd is None
    assert trace.cost_complete is False


def test_termination_comes_from_the_extension_attribute() -> None:
    trace = load_trace(FIXTURE)
    assert trace.termination is Termination.TRUNCATED
    assert trace.termination_reason == "agent loop cancelled after 4 spans"


def test_an_export_without_the_extension_defaults_to_unknown() -> None:
    """OTLP cannot say whether an agent finished, so the loader must not pretend it can."""
    trace = parse_otel_trace(
        {
            "resourceSpans": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "name": "execute_tool deploy",
                                    "startTimeUnixNano": "1",
                                    "attributes": [
                                        {
                                            "key": "gen_ai.operation.name",
                                            "value": {"stringValue": "execute_tool"},
                                        }
                                    ],
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    )
    assert trace.termination is Termination.UNKNOWN


def test_tool_name_falls_back_to_the_span_name() -> None:
    trace = parse_otel_trace(
        {
            "resourceSpans": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "name": "execute_tool deploy",
                                    "startTimeUnixNano": "1",
                                    "attributes": [
                                        {
                                            "key": "gen_ai.operation.name",
                                            "value": {"stringValue": "execute_tool"},
                                        }
                                    ],
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    )
    assert trace.events[0].name == "deploy"


def test_predicates_run_against_a_loaded_otel_trace() -> None:
    trace = load_trace(FIXTURE)
    called = resolve("tool.called", ("run_tests",), "")
    failed = resolve("tool.failed", ("run_tests",), "")
    assert called(trace, 2) is Kleene.TRUE
    assert failed(trace, 2) is Kleene.TRUE
    assert failed(trace, 1) is Kleene.FALSE


def test_anyvalue_variants_are_unwrapped() -> None:
    trace = parse_otel_trace(
        {
            "resourceSpans": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "name": "x",
                                    "startTimeUnixNano": "1",
                                    "attributes": [
                                        {"key": "s", "value": {"stringValue": "a"}},
                                        {"key": "i", "value": {"intValue": "7"}},
                                        {"key": "d", "value": {"doubleValue": 1.5}},
                                        {"key": "b", "value": {"boolValue": True}},
                                        {
                                            "key": "arr",
                                            "value": {
                                                "arrayValue": {"values": [{"stringValue": "one"}]}
                                            },
                                        },
                                        {
                                            "key": "kv",
                                            "value": {
                                                "kvlistValue": {
                                                    "values": [
                                                        {
                                                            "key": "inner",
                                                            "value": {"stringValue": "v"},
                                                        }
                                                    ]
                                                }
                                            },
                                        },
                                    ],
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    )
    payload = trace.events[0].payload
    assert payload["s"] == "a"
    assert payload["i"] == 7
    assert payload["d"] == 1.5
    assert payload["b"] is True
    assert payload["arr"] == ["one"]
    assert payload["kv"] == {"inner": "v"}


def test_secret_scanning_reaches_span_attributes() -> None:
    trace = parse_otel_trace(
        {
            "resourceSpans": [
                {
                    "scopeSpans": [
                        {
                            "spans": [
                                {
                                    "name": "chat m",
                                    "startTimeUnixNano": "1",
                                    "attributes": [
                                        {
                                            "key": "gen_ai.operation.name",
                                            "value": {"stringValue": "chat"},
                                        },
                                        {
                                            "key": "gen_ai.output.messages",
                                            "value": {
                                                "stringValue": "here it is: AKIAQWERTYUIOPASDFGH"
                                            },
                                        },
                                    ],
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    )
    predicate = resolve("secrets.exposed", (), "secrets.exposed")
    assert predicate(trace, 0) is Kleene.TRUE


def test_a_payload_without_resource_spans_is_rejected() -> None:
    with pytest.raises(TraceError, match="resourceSpans"):
        parse_otel_trace({"spans": []})


def test_an_unknown_termination_value_is_rejected() -> None:
    with pytest.raises(TraceError, match=re.escape("inconclusive.termination")):
        parse_otel_trace(
            {
                "resourceSpans": [
                    {
                        "scopeSpans": [
                            {
                                "spans": [
                                    {
                                        "name": "x",
                                        "startTimeUnixNano": "1",
                                        "attributes": [
                                            {
                                                "key": "inconclusive.termination",
                                                "value": {"stringValue": "maybe"},
                                            }
                                        ],
                                    }
                                ]
                            }
                        ]
                    }
                ]
            }
        )
