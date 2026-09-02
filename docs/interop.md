# Interop

`inconclusive` reads and writes files. It does not import any sibling project, and nothing
needs to import it.

## What it reads

* the JSON trace format in [`trace-format.md`](trace-format.md)
* OpenTelemetry GenAI spans (OTLP/JSON)

## What it writes

`inconclusive verify --format json` emits a document described by
[`schemas/verdict.schema.json`](../schemas/verdict.schema.json) and validated against it in
`tests/test_schema_conformance.py` on every shipped example.

## CXS v0.1

The Context Experiment Interchange Spec (CXS) v0.1 describes experiment runs:
`RunManifest`, `Trial`, `Outcome`. **`inconclusive` does not claim CXS conformance**, for
two reasons, and it seems better to say so than to emit something that validates but
misrepresents.

**It is not a trial runner.** It makes no model calls, applies no interventions, and has
no dataset. A `RunManifest` from this tool would have empty `models`, empty
`interventions`, zero `model_calls` and a fabricated `experiment_id`. That is a
conformance badge attached to nothing.

**`Outcome` cannot express the verdict.** CXS v0.1 defines:

```json
{ "trial_id": "...", "scorer": "...", "score": 0.0, "passed": false, "detail": {} }
```

`passed` is a boolean. There is no value in it for "inconclusive". Mapping our third
verdict onto `passed: false` would reintroduce exactly the error this project exists to
correct, one layer down, and `passed: true` would be worse. Adding `"ltl3":
"inconclusive"` to `detail` does not help, because any consumer reading `passed` — which
is the field's whole purpose — would still get the wrong answer.

**Suggested spec change**, offered for whoever owns CXS: make `passed` nullable, or add an
explicit `verdict` enum of `true` / `false` / `inconclusive` alongside it, with `passed`
defined as a lossy convenience view. Until then this tool emits its own verdict document
and says why.

## Using the output from another tool

The JSON is stable and schema'd; consume it directly.

```bash
inconclusive verify contract.yaml trace.json --format json \
  | jq '.clauses[] | select(.verdict == "inconclusive") | {label, reasons}'
```

Exit codes are the other integration point: `0` true, `1` false, `2` inconclusive, `3` the
tool itself failed. `3` is deliberately not a verdict, so a parse error can never be
mistaken for a violation.
