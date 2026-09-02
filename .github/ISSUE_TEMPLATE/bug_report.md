---
name: Bug report
about: A verdict, explanation, or exit code that looks wrong
title: ""
labels: bug
---

## What you expected

If this is about a verdict, please give the derivation you expected under LTL₃ — see
`docs/semantics.md`. "The verdict is wrong" is hard to act on; "`eventually p` on a
completed trace with no `p` should be false, not inconclusive" is a bug report.

## What happened

```
paste the output of `inconclusive verify ... --explain`
```

## Contract

```yaml
paste the smallest contract that reproduces it
```

## Trace

```json
paste the smallest trace that reproduces it, with any credential-shaped strings replaced
```

## Environment

- `inconclusive --version`:
- Python:
- OS:
