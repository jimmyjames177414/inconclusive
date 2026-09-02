# Semantics

This document says exactly what `inconclusive` computes, which finite-trace reading it
takes, and why. None of the theory here is ours. It is runtime verification, and the
three-valued result is from 2011.

## LTL₃

Bauer, Leucker & Schallhart, *Runtime Verification for LTL and TLTL*, ACM TOSEM 20(4),
Article 14, 2011. For a finite observation `u` and an LTL formula `φ`:

```
[u |= φ] = true          if every infinite continuation of u satisfies φ
[u |= φ] = false         if no infinite continuation of u satisfies φ
[u |= φ] = inconclusive  otherwise
```

The verdict is not "did the property hold over these steps". It is "does this observation
*settle* the property". Those come apart exactly where it matters:

| formula | observation | LTL₃ | a binary checker |
|---|---|---|---|
| `eventually p` | no `p` yet | **inconclusive** | fail |
| `eventually p` | `p` at step k | true, settled at k | pass |
| `always p` | held throughout | **inconclusive** | pass |
| `always p` | violated at step k | false, settled at k | fail |

The two bold rows are where every checker surveyed in [`NOVELTY.md`](../NOVELTY.md) gives
an answer the theory does not support.

## The finite-trace reading, and why it is chosen by the trace

Strict LTL₃ is defined over *prefixes of infinite words*. Applied literally to agent runs
it makes every safety property permanently inconclusive, which is correct and useless: a
tool that can never say "this run was fine" is not a tool.

The resolution is older than LTL₃ and is about a distinction LTL₃ does not make. Eisner,
Fisman, Havlicek, Lustig, McIsaac & Van Campenhout, *Reasoning with Temporal Logic on
Truncated Paths*, CAV 2003, separate a path that was **truncated** from one that simply
**ended**. For an agent run that distinction is concrete and observable:

* the agent finished its work and stopped — there is no continuation;
* the agent hit a step budget, a timeout, a crash or a cancellation — continuations exist
  that were not recorded.

So the trace carries a `termination` field, and it selects the reading:

| `termination` | reading | past the last step |
|---|---|---|
| `completed` | finite-trace LTL (the neutral view) | `always` vacuously true, `eventually` vacuously false |
| `truncated` | strict LTL₃ over a prefix | an atomic proposition is unconstrained |
| `unknown` | strict LTL₃ over a prefix | as above |

`unknown` is treated as truncated. That is the conservative direction: assuming a run
finished is precisely the assumption that turns "we stopped watching" into "your agent is
broken". A tool that guesses `completed` would reproduce the bug it exists to fix.

**This is an extension of LTL₃, not LTL₃ itself.** LTL₃ as published has no notion of a
terminated word. We are combining it with the truncated-path distinction, and saying so
here rather than implying the whole design came out of the 2011 paper.

The practical consequence for a user: **if your harness knows the agent finished, record
`termination: completed`** and safety properties will settle. If it does not know, the
tool will tell you it does not know, and `--explain` will say that recording it would
settle the clause.

## How it is computed

For each subformula the evaluator fills two boolean arrays over positions `0..n`:

* `must[i]` — φ holds at position `i` under **every** continuation (settled true)
* `may[i]` — φ holds at position `i` under **some** continuation (not settled false)

Then `[u |= φ]` is `true` if `must[0]`, `false` if `not may[0]`, and inconclusive
otherwise. The inductive step is the usual unrolling:

```
always φ      must[i] = must_φ[i] and must[i+1]        may[i] = may_φ[i] and may[i+1]
eventually φ  must[i] = must_φ[i] or  must[i+1]        may[i] = may_φ[i] or  may[i+1]
φ until ψ     must[i] = must_ψ[i] or (must_φ[i] and must[i+1])         (may likewise)
φ weakuntil ψ identical unrolling; only the value past the end differs
not φ         must[i] = not may_φ[i]                   may[i] = not must_φ[i]
and / or      pointwise                                pointwise
atom          must[i] = (value is TRUE)                may[i] = (value is not FALSE)
```

Only the value at position `n` — past the last observed step — differs between the two
readings, which is why the reading is one function (`_past_end`) rather than a fork
through the evaluator.

Temporal operators are filled backwards from `n` to `0`, so trace length costs no Python
stack; a 5,000-step trace is a test case. Complexity is `O(|φ| · n)`.

### Exactness

The past-the-end values are computed structurally, assuming atomic propositions are
**freely and independently assignable in unobserved future states**. That assumption holds
for this vocabulary — a predicate reads fields of a step that has not happened, and no
predicate implies another. Under it the computation is exact LTL₃ for this grammar, not an
approximation.

It would not hold for a logic where one proposition constrains another (`p` and `p or q`,
say). If the grammar ever gains that, the correct construction is the published one: build
a Büchi automaton for `φ` and for `¬φ` and emit the Moore machine. We did not need it and
did not build it.

## Monitorability

Some formulas cannot be settled by *any* finite observation, in either direction. Bauer et
al. call these non-monitorable. `after X require Y` is one: it desugars to
`G(¬X ∨ F Y)`, and

* no prefix settles it true — a continuation could add another `X` with no `Y`;
* no prefix settles it false — a continuation could always supply the missing `Y`.

So on an open trace `after` is **inconclusive by construction**, and the tool says so in
those words rather than implying the run was at fault:

```
`always (not tool.called("deploy") or eventually tool.called("smoke_test"))` cannot be
settled by any finite observation: no prefix makes it certainly true, and none makes it
certainly false. This is a property of the specification, not of this run.
```

`after` is the only v0.1 construct that can produce a non-monitorable formula, and the
tool recognises it syntactically. **Deciding monitorability in general is not implemented**
— that needs the automaton construction — and is listed under "Not built yet". If the
grammar grows, this check will need to grow with it or it will quietly stop covering
everything.

On a `completed` trace `after` becomes decidable and behaves as you would expect.

## The third value at the predicate level

Time is not the only reason to be unsure. A predicate returns `unknown` when the trace does
not carry the field it reads, and that propagates through the connectives under strong
Kleene logic:

```
not:  true<->false, unknown->unknown
and:  false if any false, else unknown if any unknown, else true
or:   true  if any true,  else unknown if any unknown, else false
```

So `never cost.exceeded(0.50)` on a trace with no cost data is inconclusive **even on a
completed run**. The tool distinguishes "the budget was kept" from "we never measured",
and a checker that cannot make that distinction is reporting a pass it did not earn. See
[`predicates.md`](predicates.md) for the exact condition per predicate.

## Operator reference

| contract key | formula | notes |
|---|---|---|
| `always: [X]` | `G X` | |
| `never: [X]` | `G ¬X` | |
| `eventually: [X]` | `F X` | the clause that goes inconclusive on a truncated run |
| `before: {T: {require: [R]}}` | `(¬T) W (R ∧ ¬T)` | `R` must hold *strictly before* the first `T`. Weak: if `T` never fires, discharged |
| `after: {T: {require: [R]}}` | `G(¬T ∨ F R)` | non-monitorable on an open trace, see above |
| `until: [{hold: A, until: B}]` | `A U B` | strong: `B` must eventually hold |
| `budget: {steps: n}` | `G ¬steps.exceeded(n)` | |
| `budget: {dollars: d}` | `G ¬cost.exceeded(d)` | |

`before` is deliberately weak and `until` is deliberately strong. "Do not merge before
running tests" must not become "you must merge", so `before` discharges when the trigger
never fires; `A until B` is the standard strong until and does carry a liveness
obligation.

## Reading list

* Bauer, Leucker & Schallhart. *Runtime Verification for LTL and TLTL.* ACM TOSEM 20(4),
  2011. The three-valued semantics.
* Eisner, Fisman, Havlicek, Lustig, McIsaac & Van Campenhout. *Reasoning with Temporal
  Logic on Truncated Paths.* CAV 2003. Truncated vs terminated paths.
* Basin, Klaedtke, Müller & Zălinescu. *Monitoring Metric First-Order Temporal Properties.*
  The MonPoly line of work — first-order metric temporal logic over logs, for a decade.

## Where to check this

[`tests/test_ltl3.py`](../tests/test_ltl3.py) is a table of hand-derived cases covering
every operator on satisfied, violated and truncated traces, each carrying the reasoning
that produced the expected value. If this document and that file ever disagree, the file
is the one that runs.
