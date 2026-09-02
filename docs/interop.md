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

The Context Experiment Interchange Spec (CXS) describes experiment runs: `RunManifest`,
`Trial`, `Outcome`. **`inconclusive` does not claim CXS conformance**, and it seems better
to say so than to emit something that validates but misrepresents.

**It is not a trial runner.** It makes no model calls, applies no interventions, and has
no dataset. A `RunManifest` from this tool would have empty `models`, empty
`interventions`, zero `model_calls` and a fabricated `experiment_id`. That is a
conformance badge attached to nothing. This reason is not going away, and it is the only
one that remains.

### The `Outcome.passed` gap, and how it was resolved

Building v0.1 surfaced a real defect in CXS v0.1, which is recorded here because the
reasoning is reusable. `Outcome` was defined as:

```json
{ "trial_id": "...", "scorer": "...", "score": 0.0, "passed": false, "detail": {} }
```

`passed` is a boolean, so it had no value for "inconclusive". Mapping the third verdict
onto `passed: false` would have reintroduced exactly the error this project exists to
correct, one layer down, and `passed: true` would have been worse. Putting
`"ltl3": "inconclusive"` in `detail` would not have helped either, because any consumer
reading `passed` — the field's whole purpose — would still get the wrong answer. So this
tool declined to emit a lossy `Outcome` and said why.

**CXS v0.1.1 fixed it.** `Outcome` now carries an optional additive `verdict` enum of
`"true"` / `"false"` / `"inconclusive"` / `"error"`. A producer that can emit
`inconclusive` or `error` must emit `verdict` and must *omit* `passed` for those values
rather than guessing, so a reader that understands only `passed` skips the record instead
of silently misreading it. Aggregators must count `inconclusive` separately and never fold
it into a pass rate.

That is the right shape, and it removes the second obstacle. The first one stands: a tool
that runs no trials should not be emitting `Trial`-keyed `Outcome` records regardless of
how expressive they are. If `inconclusive` ever grows a mode that genuinely executes
something, emitting CXS `Outcome` with `verdict` is the way to do it.

## Using the output from another tool

The JSON is stable and schema'd; consume it directly.

```bash
inconclusive verify contract.yaml trace.json --format json \
  | jq '.clauses[] | select(.verdict == "inconclusive") | {label, reasons}'
```

Exit codes are the other integration point: `0` true, `1` false, `2` inconclusive, `3` the
tool itself failed. `3` is deliberately not a verdict, so a parse error can never be
mistaken for a violation.
