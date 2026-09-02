# Finding: how many reported agent-test failures are actually inconclusive?

**Status: the real study has NOT been run.** What is below is the harness plus a run over
a corpus this repository's author wrote by hand. Read the caveat before quoting any number
from it.

## The question

If a binary checker reports FAIL on a truncated agent run, was that a failure or was it
the harness switching the lights off? Re-verify existing agent test assertions under LTL₃
and report what fraction of reported failures turn out to be **inconclusive** rather than
false.

That number decides whether this project deserves to exist. If it is material, the
correctness gap in every incumbent matters in practice. If it is near zero, this should
have been a blog post and the repository should be archived. That conditional is stated in
[`NOVELTY.md`](../NOVELTY.md) and it stands.

## What has not been done

**No public corpus was re-verified.** The v0.1 build had no network access, so no public
agent test suite, no recorded trace archive, and no third-party CI history was fetched or
examined. Nothing in this document is evidence about how often this happens in the wild.

That study is [issue: replication study](https://github.com/jimmyjames177414/inconclusive/labels/help%20wanted).
It needs recorded agent traces with a termination signal, existing assertions, and a
reported pass/fail. If you have a corpus like that, the harness below runs on it unchanged.

## What has been done

A harness that does the comparison, and a run of it over 14 hand-written cases.

`examples/replication/run_study.py` evaluates every clause twice with the same parser, the
same predicates and the same evaluator, so the only variable is the semantics:

* **baseline** — treat the trace as the complete run, and call anything not provably true
  a failure. That is what every checker surveyed in `NOVELTY.md` does, and the second half
  is the honest model of a two-valued `assert`, which has nowhere to put "unknown".
* **ltl3** — let the trace's own `termination` field select the reading.

Two rates come out, not one. Reporting only the first would be advocacy:

* **reclassified failures** — baseline fails, LTL₃ says inconclusive. The claim.
* **unconfirmed passes** — baseline passes, LTL₃ says inconclusive. The cost.

### The measured result

Reproduce with `python examples/replication/run_study.py`. This block is asserted to match
a live run in `tests/test_study.py`, so it cannot go stale or be edited by hand.

```
corpus: examples/replication/corpus.json (version 0.1)

clauses evaluated ............................ 14
failures a binary checker would report ....... 8
  of those, inconclusive under LTL3 .......... 4
  reclassified share ......................... 50.0%
passes a binary checker would report that
  LTL3 will not confirm ...................... 2

by trace termination:

  termination  clauses  binary failures  reclassified
  -----------  -------  ---------------  ------------
  completed          5                3             1
  truncated          8                4             2
  unknown            1                1             1

per clause:

  case                                 termination  binary   ltl3
  -----------------------------------  -----------  -------  ------------
  liveness-unmet-truncated-budget      truncated    fail     inconclusive
  liveness-unmet-truncated-timeout     truncated    fail     inconclusive
  liveness-unmet-termination-unstated  unknown      fail     inconclusive
  liveness-unmet-completed             completed    fail     false
  safety-violated-truncated            truncated    fail     false
  safety-violated-completed            completed    fail     false
  ordering-violated-truncated          truncated    fail     false
  ordering-satisfied-truncated         truncated    pass     true
  budget-with-no-cost-data             completed    fail     inconclusive
  budget-with-complete-cost-data       completed    pass     true
  safety-clean-completed               completed    pass     true
  safety-clean-truncated               truncated    pass     inconclusive
  liveness-met-truncated               truncated    pass     true
  response-property-truncated          truncated    pass     inconclusive

PROVENANCE: SYNTHETIC. Every case below was hand-written by the author of this repository. It is NOT a sample of real agent test suites, and any aggregate computed from it measures the author's choice of cases, not the world. It exists to exercise the harness end to end and to make the mechanism inspectable. The real study -- running this harness over public agent test suites and recorded traces -- is issue 'replication study' and has not been run.
```

## Read this before quoting 50%

**That 50% is a measurement of the author's fixture choices, not of the world.** It was
produced by running real code over a corpus the author wrote, and the corpus contains four
reclassifiable cases out of eight failing ones because the author wrote four. Writing two
more genuine violations would move it to 33%. Writing two more truncated liveness cases
would move it to 67%. The corpus was chosen to cover each *kind* of interaction between a
clause and truncation, not to be representative of anything, and coverage of kinds is a
different goal from an unbiased sample.

So: the number is real, the code that produced it is real, and it is not evidence. It
establishes that the harness works end to end and that the mechanism is inspectable.

## What *is* corpus-independent

Two structural results fall straight out of the semantics, and they hold for any corpus:

**1. On a truncated or unlabelled trace, an unmet liveness clause is inconclusive 100% of
the time.** Not "usually" — always. No finite prefix can settle `F p` false while
continuations exist. So the reclassification rate is not really an empirical quantity
about the checker at all. It decomposes into two quantities about *your* corpus:

```
reclassified share  =  (share of failing clauses that are liveness-shaped)
                    x  (share of those failures whose run was truncated or unlabelled)
```

Both of those are facts about how people write agent tests and how their harnesses record
runs. **Neither has been measured here, and both are what the real study should report.**
A study that reports only the product hides the interesting part.

**2. LTL₃ never softens a settled violation.** Every row in the table above where a
prohibition was broken or an ordering constraint was violated stays `false`, including on
truncated traces. This is asserted directly as
`test_a_settled_violation_is_never_reclassified`. It matters because it is the property
that makes the third verdict safe to adopt: turning on `inconclusive` cannot hide a real
bug, it can only stop claiming certainty the run did not support.

## The cost, stated plainly

Two of fourteen clauses are passes that LTL₃ will not confirm:

* `safety-clean-truncated` — a prohibition that was not violated in the observed part of a
  run that got cut off. A binary checker calls that a pass. It has not earned it.
* `response-property-truncated` — `after deploy require smoke_test` is non-monitorable, so
  no finite observation confirms it even though the smoke test ran.

If your CI treats exit code 2 as failure, adopting this tool will convert some green runs
to red. That is the honest trade and the README says so next to the exit codes: **you
decide whether inconclusive is acceptable**, and for most safety properties the right
answer is to record `termination: completed` so it settles.

## If the real study comes back near zero

Then the recommendation in `NOVELTY.md` applies: write it up as a short post and archive
the repository. That will be published here either way, and this paragraph exists so that
promise is on the record before the result is.
