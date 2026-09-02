---
name: New predicate
about: Propose an addition to the predicate vocabulary
title: "predicate: "
labels: good first issue, predicate
---

## The proposition

What should `your.predicate(args)` mean, in one sentence?

## Which trace fields it reads

## When it returns `unknown`

This is the part that matters. A predicate that never returns `unknown` needs to justify
that; one that can needs to say exactly when, and what the user should record to make it
knowable. See `docs/predicates.md`.

- returns `unknown` when:
- to fix that, a producer should record:

## Negative cases

Inputs that must **not** match. For anything pattern-based this is required, not optional
— a false positive that blocks a pipeline is worse than no detection.

## Checklist

- [ ] Pure function of `(trace, step_index)`; no I/O, no clock, no network
- [ ] Documented in `docs/predicates.md`
- [ ] Positive and negative cases in `tests/test_predicates.py`
