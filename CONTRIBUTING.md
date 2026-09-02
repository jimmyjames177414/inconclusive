# Contributing

Everything runs offline. No API key, no network, no model. If a change to this project
requires either, it is probably the wrong change.

```bash
uv venv && uv pip install -e ".[dev]"

uv run pytest -m "not live"
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict src/
python examples/replication/run_study.py
```

## The one rule that matters

**The evaluator is a pure function of `(formula, trace)`.** No I/O, no clock, no network,
no global state. That is what makes LTL₃ correctness testable, and the test suite is the
product here. A change that puts a side effect inside `src/inconclusive/ltl3/` will be
declined regardless of what it enables.

## Good first issues

**Add a predicate.** `src/inconclusive/predicates/builtin.py`. The bar:

1. Pure function of `(trace, step_index)`.
2. It states when it returns `unknown` and carries an `unknown_fix` telling the user what
   to record. An `unknown` with no remedy is a dead end, and a test enforces this.
3. Negative cases in `tests/test_predicates.py`, not just positive ones.
4. Anything pattern-based is documented in `docs/predicates.md` and tested against strings
   that must **not** match.

**Add a trace loader.** `src/inconclusive/trace/`. Produce a `Trace` of `Event`s; that is
the whole interface. The one judgement call is how your source signals termination, and
when it cannot, the honest answer is `unknown`.

**Add LTL₃ test cases.** `tests/test_ltl3.py`. Every row carries a `why` field with the
hand derivation, and a test asserts that field is substantial — a row nobody reasoned about
is a row nobody checked. Derive the expected value from the semantics *before* running the
code. If the code disagrees with a correct derivation, the code is wrong.

## Help wanted

* **The replication study.** `docs/finding.md` explains what it needs: recorded agent
  traces with a termination signal, existing assertions, and a reported pass/fail. The
  harness runs on any corpus in the shipped format unchanged. **Report what you find,
  including if it is unflattering.**
* Past-time operators (`once`, `since`) and metric/timed operators.
* General monitorability analysis. v0.1 recognises the one non-monitorable shape its
  grammar can produce, syntactically. Doing it properly means the Büchi construction.

## Evidence, not assertion

If you claim a behaviour, add the test that shows it. If you fix a bug, add the case that
was wrong before. No number goes into a document unless a command in that document
reproduces it — `tests/test_study.py` enforces this for `docs/finding.md` by asserting the
reported output matches a live run.

## What will be declined

* Anything requiring an API key to run the test suite.
* Entropy or "looks random" heuristics in `secrets.exposed`. Explicit documented formats
  only; see the reasoning in `docs/predicates.md`.
* Runtime enforcement or an interception gateway. Out of scope, and Invariant Labs already
  does it.
* Claims from the forbidden list in `NOVELTY.md` §9 appearing anywhere in the repo.
* Broadening back into a general agent-test framework. promptfoo exists, is MIT, and is
  pushed daily.

## Style

`ruff` for lint and format, `mypy --strict` on `src/`. Full annotations, no bare `Any` in
signatures where a real type fits. Comments explain *why*; the code already says what.
