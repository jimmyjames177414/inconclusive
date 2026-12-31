# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- A mistyped command (a missing file name, an unknown option) ends with exit code `3`. It
  ended with `2`, the code for inconclusive, so a pipeline that accepts inconclusive
  passed without checking anything.
- A crash while checking, and a contract or trace that is not valid UTF-8, end with exit
  code `3`. They ended with `1`, the code for false. A tool that cannot start still ends
  with Python's `1`; the README says how to rule that out in a pipeline.
- The README's line for accepting inconclusive was `test $? -le 2`, which also accepted
  false. It is now `|| test $? -eq 2`.
- A report that names a step says that step numbers start at 0. "3 step(s)" and "settled at
  step 2" is the last step, and nothing said so.

### Changed

- README image sources are absolute `raw.githubusercontent.com` URLs. PyPI does not
  resolve relative paths against the repository, so relative `src` attributes render on
  GitHub but break on the project page. Markdown links to documentation stay relative.
- `docs/interop.md` updated: CXS v0.1.1 added an additive `verdict` enum of
  `true` / `false` / `inconclusive` / `error` to `Outcome`, resolving the gap this project
  reported. Conformance is still not claimed (`inconclusive` runs no trials), but the
  reason is now one rather than two.

## [0.1.0] - 2026-09-02

First release. Alpha.

### Added

- Three-valued LTL₃ evaluator over finite traces, returning `true`, `false`, or
  `inconclusive`, implementing Bauer, Leucker & Schallhart (TOSEM 2011). Pure function of
  `(formula, trace)`: no I/O, no clock, no network. Operators: `always`, `never`,
  `eventually`, `before`, `after`, `until`, `and`, `or`, `not`.
- Two documented finite-trace readings, selected by the trace's own `termination`
  field: strict LTL₃ over a prefix for `truncated` / `unknown`, finite-trace LTL for
  `completed`. Extends LTL₃ with the truncated/terminated distinction of Eisner et al.
  (CAV 2003); the reasoning is in `docs/semantics.md`.
- Published predicate vocabulary v0.1: `tool.called`, `tool.failed`, `file.written`,
  `http.request`, `secrets.exposed`, `cost.exceeded`, `steps.exceeded`, `json.path`,
  `json.equals`. Predicates are three-valued, so a field the trace does not carry produces
  `unknown` rather than a guess.
- `secrets.exposed` with explicit documented credential formats (AWS, GitHub, OpenAI,
  Anthropic, Slack, Google, Stripe, PEM, JWT, URL basic-auth) and a placeholder filter. No
  entropy heuristic, by design.
- `--explain`: every inconclusive verdict produces at least one non-empty statement of
  what would settle it, including the non-monitorable case for `after`.
- Exit codes 0 / 1 / 2 for true / false / inconclusive, plus `3` for tool errors so a
  crash can never be read as a violation.
- Trace ingestion: documented JSON format plus an OpenTelemetry GenAI span loader
  (OTLP/JSON) with namespaced extension attributes for termination and cost completeness.
- Contract YAML with the temporal shape in the keys, a small predicate expression
  parser, and validation that names the offending key.
- Offline demo: three synthetic traces over one contract producing all three exit
  codes. No API key, no model call.
- Replication harness (`examples/replication/`) and `docs/finding.md`. The public study
  has **not** been run; the document says so and explains why the number it does report
  must not be quoted as evidence.
- Vendored JSON Schemas for the trace, contract, and verdict formats, validated against
  real CLI output in CI.
- `docs/interop.md`, recording that CXS v0.1's binary `Outcome.passed` cannot express the
  third verdict, and why no lossy mapping is emitted.

[Unreleased]: https://github.com/jimmyjames177414/inconclusive/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/jimmyjames177414/inconclusive/releases/tag/v0.1.0
