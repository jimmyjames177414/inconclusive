---
name: Semantics question or disagreement
about: You think the finite-trace reading, an operator encoding, or a verdict is wrong
title: "semantics: "
labels: semantics
---

Disagreement here is welcome and expected. The finite-trace reading is a documented choice,
not the only defensible one, and `docs/semantics.md` says so.

## Which decision

- [ ] The `completed` / `truncated` reading split
- [ ] An operator encoding (`before` as weak-until, `after` as `G(¬T ∨ F R)`, ...)
- [ ] Monitorability handling
- [ ] Kleene propagation of `unknown` predicates
- [ ] Something else

## The derivation you believe is correct

Please give it from the definition, so the discussion is about semantics rather than about
output.

## What the tool currently does

```
paste `inconclusive verify ... --explain` output, or the failing case
```

## Would this change a row in `tests/test_ltl3.py`?

If so, name the row. That file is the specification; changing behaviour means changing a
hand-derived case, and the derivation in its `why` field has to change with it.
