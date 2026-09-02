# Trace format

Two inputs are supported: a small documented JSON format (primary), and OpenTelemetry
GenAI spans (OTLP/JSON). The format is auto-detected; `--trace-format json|otel` forces it.

JSON Schema: [`schemas/trace.schema.json`](../schemas/trace.schema.json). The shipped
examples are validated against it in `tests/test_schema_conformance.py`.

## The JSON format

```json
{
  "trace_version": "0.1",
  "trace_id": "pr-success",
  "termination": "completed",
  "termination_reason": null,
  "cost_complete": true,
  "events": [
    {
      "type": "tool_call",
      "name": "run_tests",
      "status": "ok",
      "cost_usd": 0.011,
      "output": { "passed": 41, "failed": 0 }
    }
  ]
}
```

### Trace fields

| field | meaning |
|---|---|
| `trace_version` | `"0.1"`. Omitted means 0.1 |
| `trace_id` | free-form identifier, shown in the report |
| `termination` | `completed` / `truncated` / `unknown`. **The field that matters** |
| `termination_reason` | free text, quoted back in `--explain` |
| `cost_complete` | `true` asserts every step's cost is recorded |
| `events` | the steps, in order |

`termination` decides whether an unmet `eventually` is *false* or *inconclusive*, so it is
worth getting right. Omitting it means `unknown`, which is treated as truncated. See
[`semantics.md`](semantics.md).

### Event fields

Structural keys are read into typed fields. **Every other key is payload**, and payload is
what text-scanning predicates such as `secrets.exposed` look at.

| field | type | used by |
|---|---|---|
| `type` | `tool_call` / `message` / `file_write` / `http_request` / `other` | every predicate |
| `name` | string | `tool.called`, `tool.failed` |
| `status` | `ok` / `error` / `unknown` | `tool.failed` |
| `path` | string | `file.written` |
| `host` | string | `http.request` |
| `cost_usd` | number | `cost.exceeded` |
| `redacted` | bool | `secrets.exposed` returns `unknown` for the step |
| `step` | integer | ignored; ordering is array order |
| *anything else* | any JSON | payload — scanned by `secrets.exposed`, addressable by `json.path` |

Absent is meaningfully different from empty. A predicate that needs a field the event does
not carry returns `unknown` rather than guessing — that is the whole point of the third
value, and [`predicates.md`](predicates.md) has the per-predicate condition.

`json.path` and `json.equals` address the **raw** event object, including the structural
keys, with a dotted path: `output.items.0.ok`. Integer components index into arrays. This
is a documented subset, not JSONPath; full JSONPath is under "Not built yet".

## OpenTelemetry GenAI spans

Standard OTLP/JSON: `resourceSpans` → `scopeSpans` → `spans`. Spans are ordered by
`startTimeUnixNano`.

| span shape | becomes |
|---|---|
| `gen_ai.operation.name == "execute_tool"` | `tool_call`, name from `gen_ai.tool.name` (falls back to the span name after the operation prefix) |
| any other `gen_ai.operation.name` | `message`, name from `gen_ai.request.model` |
| `http.request.method` present | `http_request`, host from `server.address` |
| anything else | `other` |
| `status.code` `STATUS_CODE_ERROR` / `STATUS_CODE_OK` | `status` `error` / `ok`, else `unknown` |
| `gen_ai.usage.cost` | `cost_usd` |

All span attributes become the step payload, so `secrets.exposed` reaches
`gen_ai.output.messages` and friends. `AnyValue` wrappers — `stringValue`, `intValue`,
`doubleValue`, `boolValue`, `arrayValue`, `kvlistValue` — are unwrapped to plain values.

### Two things the loader will not do

**It does not derive cost from token counts.** That needs a price table we would have to
invent and keep current. Without `gen_ai.usage.cost`, cost predicates report `unknown`.

**It does not guess termination.** OTLP has no notion of "the agent finished" versus "the
agent was killed", so a plain span export loads as `termination: unknown` — and unknown is
treated as truncated. If your exporter knows better, say so with these namespaced
attributes, which every other OTel consumer will ignore:

| attribute | value |
|---|---|
| `inconclusive.termination` | `completed` / `truncated` / `unknown` |
| `inconclusive.termination_reason` | free text |
| `inconclusive.cost_complete` | bool |
| `inconclusive.redacted` | bool, per span |

A worked example is [`examples/traces/otel-genai-spans.json`](../examples/traces/otel-genai-spans.json).

## Writing a loader for something else

Loaders live in `src/inconclusive/trace/` and produce a `Trace` of `Event`s. There is
nothing else to implement — the evaluator and every predicate work off that structure. A
LangGraph or MCP loader is a good first issue; the only judgement call is how your source
signals termination, and the honest default when it cannot is `unknown`.
