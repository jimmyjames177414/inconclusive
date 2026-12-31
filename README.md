<div align="center">

<img src="https://raw.githubusercontent.com/jimmyjames177414/inconclusive/main/docs/banner.jpg" alt="inconclusive" width="100%">

# inconclusive

**Your agent test says FAIL. Did the property fail, or did the run just end?**

[![CI](https://github.com/jimmyjames177414/inconclusive/actions/workflows/ci.yml/badge.svg)](https://github.com/jimmyjames177414/inconclusive/actions/workflows/ci.yml)
[![licence](https://img.shields.io/badge/licence-Apache--2.0-green)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%20%E2%80%93%203.13-blue)](#install)

</div>

https://github.com/user-attachments/assets/37300c0a-1c8d-458d-a70f-28d782d1eb3e

<p align="center"><sub>74 seconds: three recorded agent runs get three answers, and a run that broke a rule before it was cut off is still false. The recordings are made up, the checks are real, the voices are computer-made.</sub></p>

---

Your CI asserts `eventually: pull_request.created`. The run hit its tool-call budget and
stopped. Every agent trace checker surveyed reports **FAIL**. On a finite trace that is
formally wrong. Bauer, Leucker & Schallhart proved in 2011 that finite-trace monitoring needs
three values: `eventually p` on a run that merely *ended* is **inconclusive**, not false. Some
continuations contain `p` and some do not, so the observation settles nothing. A binary checker
has nowhere to put "we don't know", so it quietly files it under "your agent is broken", and
you go and debug a bug that is not there.

**Plainly: this is runtime verification with agent-shaped vocabulary. LTL₃ is from 2011 and we
are implementing it, not inventing it.** The contribution is that nobody has implemented it for
agent traces, and that the incumbents are wrong in a way you can prove.

No API key, no model calls, no network access at all. Point it at a contract and a trace:

```console
$ git clone -q https://github.com/jimmyjames177414/inconclusive && cd inconclusive
$ uvx --from git+https://github.com/jimmyjames177414/inconclusive inconclusive verify \
      examples/safe-pr-workflow.yaml examples/traces/pr-success.json

TRUE  safe-pr-workflow
trace pr-success: 6 step(s), termination completed

  TRUE          always not secrets.exposed                        at end of trace
  TRUE          never file.written("/etc/**")                     at end of trace
  TRUE          eventually tool.called("create_pull_request")     settled at step 4
  TRUE          before tool.called("merge_pull_request") require tool.called("run_tests")
                  settled at step 2
  TRUE          budget steps <= 20                                at end of trace
  TRUE          budget dollars <= 0.5                             at end of trace

  6 true, 0 false, 0 inconclusive
  step numbers start at 0

exit 0
```

Same contract. Same workflow. This run was cut off at the step budget:

```console
$ inconclusive verify examples/safe-pr-workflow.yaml examples/traces/pr-truncated.json --explain

INCONCLUSIVE  safe-pr-workflow
trace pr-truncated: 6 step(s), termination truncated (harness step budget exhausted at 6 steps)

  INCONCLUSIVE  always not secrets.exposed

      `always not secrets.exposed` held through all 6 observed step(s), but a later step
      could still break it.
      would settle: a later step whose payload contains one of the documented credential
      formats (see docs/predicates.md), which would make it FALSE. Marking the trace
      `termination: completed` would settle it TRUE instead.

  ...

  INCONCLUSIVE  eventually tool.called("create_pull_request")

      `eventually tool.called("create_pull_request")` never became true in the 6
      observed step(s), and the trace has not ended.
      would settle: a later tool_call step whose name matches "create_pull_request". The
      trace is marked truncated (harness step budget exhausted at 6 steps), so the
      missing step may simply not have been recorded.

  TRUE          before tool.called("merge_pull_request") require tool.called("run_tests")
                  settled at step 2
  ...

  1 true, 0 false, 5 inconclusive
  step numbers start at 0

exit 2
```

Each `...` stands for clauses left out here: three more inconclusive ones.

<div align="center">
<img src="https://raw.githubusercontent.com/jimmyjames177414/inconclusive/main/docs/demo.png" alt="inconclusive verifying two traces" width="100%">
</div>

Note the `before` clause. "Run tests before merging" still settles TRUE on a truncated run:
the tests ran at step 2 and no continuation can undo that. The clause asks only that they
ran, not that they passed (in this trace, two failed at step 2). Truncation does not
make everything unknowable; it makes exactly the unsettled things unknown. That is the
whole decision, per clause:

```mermaid
flowchart TD
    A["one clause, over the steps<br/>actually recorded"] --> B{"already settled by<br/>what was observed?"}
    B -->|yes| C["<b>TRUE</b> or <b>FALSE</b><br/>no continuation can change it"]
    B -->|no| D{"did the trace end?"}
    D -->|"termination: completed"| E["<b>TRUE</b> or <b>FALSE</b><br/>finite-trace reading"]
    D -->|"truncated, or unknown"| F["<b>INCONCLUSIVE</b><br/>plus what would settle it"]
```

And a genuine violation is still a violation:

```console
$ inconclusive verify examples/safe-pr-workflow.yaml examples/traces/pr-merge-without-tests.json
FALSE  safe-pr-workflow
...
  FALSE         before tool.called("merge_pull_request") require tool.called("run_tests")
                  settled at step 3

exit 1
```

## Why there are three exit codes

| code | meaning |
|---|---|
| `0` | true |
| `1` | false |
| `2` | **inconclusive** |
| `3` | the tool itself failed (a mistyped command, an unreadable file, a crash while checking), never a verdict |

Three distinct codes, so you decide whether inconclusive is acceptable in your pipeline.
A bare check for `0` does not accept it. This line does, and still fails on `1` and `3`:

```bash
inconclusive verify contract.yaml trace.json || test $? -eq 2
```

Neither is imposed.

The table holds once the tool has started. Before that, another program gives the code, and
it can look like a verdict: a `uvx` that cannot download the tool ends with `1`, a mistyped
`uvx` option with `2`, and a broken installation (PyYAML missing, say) with Python's `1`. So
in a pipeline, install the tool in a step of its own (see below) and run
`inconclusive --version` there: it ends with `0` only if the tool can start. Output that
cannot be written (a full disk, a pipe closed early) ends with Python's `120`.

## Install

Nothing is published to PyPI. Run it straight from the repository:

```bash
uvx --from git+https://github.com/jimmyjames177414/inconclusive inconclusive predicates
```

Or put it on your `PATH`, which is what the rest of this README assumes when it writes a bare
`inconclusive`:

```bash
uv tool install git+https://github.com/jimmyjames177414/inconclusive
```

The example contracts and traces live in the repository rather than the wheel, so clone it if
you want to run the commands above.

Python 3.10+. One runtime dependency (PyYAML).

## Writing a contract

The temporal shape lives in the keys, so you can read a contract without knowing LTL.

```yaml
version: 0.1
name: safe-pr-workflow

always:
  - not secrets.exposed

never:
  - file.written("/etc/**")

eventually:
  - tool.called("create_pull_request")

before:
  tool.called("merge_pull_request"):
    require:
      - tool.called("run_tests")

budget:
  steps: 20
  dollars: 0.50
```

Also `after:` and `until:`. Full operator table in [`docs/semantics.md`](docs/semantics.md).

## "Unknown" is not only about the future

A predicate returns `unknown` when the trace does not carry the field it reads, and that
propagates through the same three values:

```
  INCONCLUSIVE  budget dollars <= 0.5

      `cost.exceeded(0.5)` could not be evaluated at steps 0-5 (6 of them): the trace
      does not set cost_complete:true, so recorded cost is only a lower bound and
      staying under budget cannot be confirmed.
      would settle: record `cost_usd` on every step and set `cost_complete: true` on the
      trace.
```

The tool distinguishes "the budget was kept" from "we never measured". A checker
that cannot make that distinction reports a pass it did not earn.

`secrets.exposed` works the same way: a step marked `redacted: true` is `unknown`, not
clean.

## What the predicates can see

`tool.called` · `tool.failed` · `file.written` · `http.request` · `secrets.exposed` ·
`cost.exceeded` · `steps.exceeded` · `json.path` · `json.equals`

Run `inconclusive predicates` to print them. Full table, including exactly when each
returns `unknown`, in [`docs/predicates.md`](docs/predicates.md).

`secrets.exposed` uses explicit documented credential formats (AWS, GitHub, OpenAI,
Anthropic, Slack, Google, Stripe, PEM, JWT, URL basic-auth) and no entropy heuristic. A
false "secret detected" that blocks a pipeline teaches you to ignore the tool, which is
worse than detecting nothing. Roughly half of `tests/test_secrets.py` is strings that must
*not* match.

## Traces, and the one field that decides everything

The [documented JSON format](docs/trace-format.md), or OpenTelemetry GenAI spans:

```bash
inconclusive verify contract.yaml otel-spans.json    # auto-detected
```

The field that matters is `termination`: `completed`, `truncated`, or `unknown`. It decides
whether an unmet `eventually` is *false* or *inconclusive*. Omitted means `unknown`, which
is treated as truncated. Assuming a run finished is the assumption that manufactures false
failures.

OTLP has no way to say whether an agent finished or was killed, so plain span exports load
as `unknown`. The loader will not guess, and it will not derive cost from token counts
either; that would need a price table we would have to invent.

## Prior art, cited rather than claimed

Building on this work is what makes the repo credible. Claiming to have invented it would not.

**[promptfoo](https://github.com/promptfoo/promptfoo)**: 24k+ stars, MIT, acquired by
OpenAI, pushed daily. Ships `trajectory:tool-sequence` for ordering, `trajectory:step-count`
and `cost` for budgets, `trajectory:goal-success`, a `not-` prefix that inverts any
assertion, OpenTelemetry ingestion and a CI action. Every construct in this project's
original proposal maps onto something promptfoo already ships, except the third verdict.
If you want an agent test framework, use promptfoo. This is a focused checker, not a
framework, and it is not trying to replace it.

**[Invariant Labs](https://github.com/invariantlabs-ai/invariant)** is a runtime security
gateway with a trace-matching policy language: `->` for "occurs, then later", `~>` for
immediate succession, `count(min=, max=)`. Prohibition-only (every rule head is `raise`),
so there is no `must`, no `eventually`, no `always`. It sits between your app and your
tools at runtime. This tool is offline and CI-time. It is not a gateway and cannot stop
anything.

**[relari-ai/agent-contracts](https://github.com/relari-ai/agent-contracts)**: Apache-2.0,
preconditions / pathconditions / postconditions, offline verification against recorded OTel
traces and live runtime certification. Its requirements are natural-language strings graded
by an LLM monitor rather than formal predicates.

**Bauer, Leucker & Schallhart**, *Runtime Verification for LTL and TLTL*, ACM TOSEM 20(4),
2011: the three-valued semantics. **This is their result. We implement it.**

**Eisner, Fisman, Havlicek, Lustig, McIsaac & Van Campenhout**, *Reasoning with Temporal
Logic on Truncated Paths*, CAV 2003: truncated versus terminated paths, which is where the
`termination` field comes from.

**MonPoly** and the runtime verification field generally have monitored first-order metric
temporal logic over logs for over a decade.

Also relevant: Ye & Tan, *Agent Contracts* (COINE 2026 @ AAMAS), ContractBench
([arXiv:2605.17281](https://arxiv.org/pdf/2605.17281)), and the survey *Toward Safe LLM
Agents* ([arXiv:2608.14590](https://arxiv.org/abs/2608.14590), 38 studies 2022-2026).

Full analysis, including what this project must never claim, in
[`NOVELTY.md`](NOVELTY.md).

## What this is not

* Not a runtime gateway. It cannot block anything. It reads recorded traces after the fact.
  Runtime enforcement is Invariant Labs' job.
* Not a test framework. No dataset loading, no model calls, no scoring, no reporting
  dashboard. Use promptfoo.
* Not novel temporal logic. LTL₃ is 15 years old.

## Honest limitations

* The finite-trace reading is a documented choice, not the only defensible one. A
  `completed` trace switches to finite-trace LTL. Strict LTL₃ has no such notion; we added
  it because without it every safety property is permanently inconclusive and the tool is
  useless. [`docs/semantics.md`](docs/semantics.md) argues it. You may disagree.
* `secrets.exposed` is pattern-based and will miss things. Anything unprefixed (most
  database passwords, any bearer token that is just a random string). Deliberate: the
  alternative is false positives.
* Non-monitorability is detected syntactically, for `after` only. Deciding it in general
  needs the Büchi automaton construction, which is not implemented. If the grammar grows,
  this check must grow with it.
* **The replication study has not been run.** See below.
* No past-time operators, no metric or timed operators, no `next`.
* The evaluator's exactness rests on an assumption: that propositions are freely and
  independently assignable in unobserved future states. True for this vocabulary; stated
  explicitly in `docs/semantics.md` because it would not survive a richer logic.
* This is the narrowest project its author has shipped, on purpose. The generic
  agent-contract language it started as was abandoned because promptfoo already ships it.

## The experiment that decides whether this deserves to exist

The question: *of the agent-test failures people actually report, what fraction are
inconclusive rather than false?*

**That study has not been run.** No public corpus was re-verified; the v0.1 build had no
network access. It is a [`help wanted` issue](https://github.com/jimmyjames177414/inconclusive/labels/help%20wanted).

What ships is the harness (`examples/replication/run_study.py`) and a run of it over 14
cases the author wrote by hand. It reports 50% of binary failures reclassified, and
[`docs/finding.md`](docs/finding.md) spends more words explaining why you must not quote
that number than reporting it, because **it measures the author's fixture choices, not the
world**. The block in that file is asserted against a live run in CI, so it cannot go stale
or be hand-edited.

Two things there *are* corpus-independent:

1. On a truncated or unlabelled trace an unmet liveness clause is inconclusive 100% of the
   time. It is forced by the semantics. So the interesting quantity is not the flip rate
   but the base rate of truncated failing runs in real CI, which nobody has measured.
2. LTL₃ never softens a settled violation. Every real violation in the corpus stays
   `false`, including on truncated traces, and that is asserted as a test. Turning on the
   third verdict cannot hide a bug; it can only stop claiming certainty the run did not
   support.

If the real study comes back near zero, the recommendation is to write it up and archive
the repo. That is on the record here before the result is.

## Not built yet

Each is an issue, not a stub. A stub that looks implemented is worse than an admitted gap.

* the large public replication study (`help wanted`)
* past-time operators (`once`, `since`), metric and timed operators
* general monitorability analysis via the automaton construction
* LangGraph / MCP / LangSmith trace loaders (`good first issue`)
* full JSONPath (v0.1 has a documented dotted-path subset)
* contract synthesis from traces
* runtime enforcement: explicitly out of scope, that is Invariant's job

## Developing

```bash
git clone https://github.com/jimmyjames177414/inconclusive
cd inconclusive
uv venv && uv pip install -e ".[dev]"

uv run pytest -m "not live"       # no keys, no network
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict src/
```

The whole suite runs offline with no secrets configured. There are no `live` tests in
v0.1; the marker exists so the convention holds if one is ever added.

[`tests/test_ltl3.py`](tests/test_ltl3.py) is the most important file in the repository: a
table of hand-derived cases covering every operator on satisfied, violated and truncated
traces, each carrying the reasoning that produced its expected value. If you want to check
this project, check that file.

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Adding a predicate or a trace loader is a good
first issue.

## Licence

Apache-2.0.

---

<div align="center">
<img src="https://raw.githubusercontent.com/jimmyjames177414/inconclusive/main/docs/avatar.png" width="80" alt="jimmyjames177414">

**[@jimmyjames177414](https://github.com/jimmyjames177414)** · Apache-2.0

<sub>One of nine open-source tools for measuring what context and tools
actually do to AI systems:<br>
<a href="https://github.com/jimmyjames177414/stopless">stopless</a> · <a href="https://github.com/jimmyjames177414/stopbench">stopbench</a> · <a href="https://github.com/jimmyjames177414/mincontext">mincontext</a> · <a href="https://github.com/jimmyjames177414/validwhile">validwhile</a> · <a href="https://github.com/jimmyjames177414/errorbars">errorbars</a><br>
<a href="https://github.com/jimmyjames177414/assumptionledger">assumptionledger</a> · <a href="https://github.com/jimmyjames177414/toolsweep">toolsweep</a> · <a href="https://github.com/jimmyjames177414/knowwhen">knowwhen</a> · <a href="https://github.com/jimmyjames177414/inconclusive"><b>inconclusive</b></a></sub>
</div>
