# NOVELTY.md — inconclusive

*(Proposed as "AgentContracts". Renamed and heavily reshaped by this novelty gate, completed
2026-09-02, before any code was written. This is the thinnest project in its batch and this document
says so.)*

---

## 1. Problem

An agent test reports FAIL on `eventually: pull_request.created`. But the run was cut off at the
tool-call budget. Did the property actually fail, or did the trace simply end before it could hold?

Every agent trace checker surveyed returns **binary pass/fail**. On a finite trace, that is formally
wrong — and it quietly converts "we don't know" into "your agent is broken."

## 2. Closest existing projects

**"Agent Contracts" exists three separate ways**, which is why this project is not called that:

| # | What | Verified |
|---|---|---|
| 1 | [relari-ai/agent-contracts](https://github.com/relari-ai/agent-contracts) | **21★, Apache-2.0, last push 2025-03-11.** Preconditions / **Pathconditions** / Postconditions, specs in JSON *or YAML*, offline verification against recorded **OTel** traces *and* live runtime certification, CLI `cli verify run <run-id> specs.json`. Requirements are natural-language strings graded by a stepwise **LLM monitor**, not formal predicates. Dormant — roadmap items all dated Q1/Q2 2025 |
| 2 | [arXiv:2601.08815](https://arxiv.org/abs/2601.08815) *Agent Contracts: A Formal Framework for Resource-Bounded Autonomous AI Systems* (Ye & Tan) | **Oral, COINE 2026 @ AAMAS 2026.** Tuple `C=(I,O,S,R,T,Φ,Ψ)`. Implementation at `flyersworder/agent-contracts` (6★, **pushed 2026-09-02**), PyPI **`ai-agent-contracts` 0.5.0**. Subject is multi-agent *budget delegation and conservation laws*, not single-run trace verification |
| 3 | [agentcontract/spec](https://github.com/agentcontract/spec) | 3★, pushed 2026-04-19. `.contract.yaml` with `must:` / `must_not:` / `can:` / `limits: {max_tokens, max_latency_ms, max_cost_usd}` — the original brief's YAML with two keywords renamed |

**And the decisive incumbent:**

**promptfoo** — 24,765★, MIT, pushed today, acquired by OpenAI March 2026 and confirmed staying open
source. It ships `trajectory:tool-sequence` with `mode: exact` (ordering), `trajectory:step-count`
`max:` (tool-call budget), `cost` (dollar budget), `trajectory:goal-success` (goal), and a `not-`
prefix that inverts **any** assertion (never-invariants). It reads OpenTelemetry spans and runs in CI
via `promptfoo-action`. **Every construct in the original proposal maps onto something promptfoo
already ships — except `eventually`.**

**Invariant Labs** — [invariantlabs-ai/invariant](https://github.com/invariantlabs-ai/invariant),
453★, Apache-2.0, **last push 2026-01-12**. A Python-inspired trace matcher with `->` ("occurs, then
later") and `~>` (immediate succession), `is tool:name({args})` with regex, and `count(min=,max=)`.
Real gap: it is **prohibition-only** — every rule head is `raise`. No `must`, no `eventually`, no
`always`, no `until`.

Also: **LangChain `agentevals`** (trajectory matching), DeepEval, Braintrust, Opik, Giskard.

## 3. Closest academic work

- **Runtime verification** as a field; **MonPoly** has monitored first-order metric temporal logic
  over logs for over a decade. LTL/MTL/past-time LTL, monitor synthesis, TLA+, Alloy.
- **Bauer, Leucker & Schallhart, TOSEM 2011** — proved the finite-trace case requires a
  **three-valued** semantics (LTL₃): `EVENTUALLY p` on a run that has ended is **`inconclusive`**,
  not `false`. This paper is the entire basis of the reshaped project.
- **ContractBench** — [arXiv:2605.17281](https://arxiv.org/pdf/2605.17281).
- **Survey**: *Toward Safe LLM Agents: Specification, Verification, and Enforcement* —
  [arXiv:2608.14590](https://arxiv.org/abs/2608.14590), 38 studies 2022–2026.
- **[arXiv:2602.22302](https://arxiv.org/abs/2602.22302)** — preconditions + invariants + governance
  + recovery with runtime enforcement, marked **patent pending**. Noted so we stay clear of it.

## 4. Exact overlap

Almost everything:

- The name — three times.
- Ordering constraints over agent traces — promptfoo, Invariant.
- Tool-call and dollar budgets — promptfoo, agentcontract/spec, Ye & Tan.
- Goal/outcome assertions — promptfoo, relari.
- Never-invariants — promptfoo's `not-` prefix, Invariant's `raise`.
- Offline verification against recorded OTel traces — relari, promptfoo.
- Temporal logic over traces — runtime verification, decades old. **This is RV with new vocabulary,
  and the README must say that sentence almost verbatim.**

Beyond the brief's scope but worth knowing: M12 (Microsoft's VC fund) published the
"promises → contracts" thesis on 2026-07-30 with a named funded cohort. **This category is not early.**

## 5. Exact differentiation

Three things, and they are narrow:

1. **A finite-trace-correct three-valued verdict.** Nobody surveyed ships `inconclusive`. Everyone
   returns binary pass/fail, which means every "FAIL" on a truncated run is potentially a lie.
   Bauer/Leucker/Schallhart proved the correct semantics in 2011; no agent-trace checker implements
   it. This is the project, and it is also a **provable correctness bug in the incumbents** — the
   same shape of contribution as fixing the flakiness multiplier in a delta debugger.
2. **A published predicate vocabulary binding OTel GenAI spans to propositions** like
   `secrets.exposed` or `production.modified`. promptfoo resolves tool *names* only. This is the most
   defensible gap and, candidly, the most boring.
3. **Composition over shared trace state** — `must` / `never` / `before` / `eventually` composing,
   rather than sitting in a flat assertion list.

## 6. Why a developer would choose ours

- Your CI keeps failing agent tests that did not actually fail; you want the third verdict.
- You want to write `never: secrets.exposed` and have it mean something across trace formats, not
  match a tool name.
- You want the checker to tell you *why* a verdict is inconclusive and what would settle it.

## 7. What is actually novel

Three-valued LTL₃ semantics applied to agent traces, plus a named predicate vocabulary over OTel
GenAI spans. One correctness contribution, one vocabulary contribution.

## 8. What is NOT novel

Temporal properties over traces. Ordering constraints. Budgets. Invariants. Goal assertions. Offline
trace verification. YAML contract specs. The name. Runtime verification generally.

## 9. Claims we must not make

| Forbidden | Why false | Source |
|---|---|---|
| "First contracts for AI agents" | relari-ai (2025-02), Ye & Tan (COINE 2026), agentcontract/spec | see §2 |
| "First to check ordering over agent traces" | promptfoo `trajectory:tool-sequence`; Invariant `->` / `~>` | promptfoo docs; invariantlabs-ai/invariant |
| "First to enforce budgets on agent runs" | promptfoo `trajectory:step-count`, `cost`; agentcontract/spec `limits` | ibid |
| "Temporal logic over execution traces is new" | Runtime verification; MonPoly, 10+ years | RV literature |
| "We invented three-valued monitoring" | Bauer/Leucker/Schallhart, TOSEM 2011 | ibid |
| "This category is early / underserved" | M12 funded cohort, 2026-07-30; 38-study survey | m12.vc ; arXiv:2608.14590 |

Banned: "first ever", "the standard for agent testing", "formal guarantees".

## 10. Recommendation

**RENAME AND RESHAPE HARD, then GO LAST — and this is the weakest project in its batch.**

- **Renamed** to `inconclusive` — free on PyPI and npm with no meaningful GitHub collision — because
  "agent contracts" is taken three times, including by an actively-developed PyPI package
  (`ai-agent-contracts` 0.5.0, pushed the same day this gate ran).
- **Abandoned** the generic contract-language pitch. promptfoo ships nearly all of it, is MIT, is
  pushed daily, and is now OpenAI-backed. Competing there is a losing move and the README says so.
- **Kept** only the three-valued finite-trace verdict and the OTel GenAI predicate vocabulary.

**Recommended release position: last, and only if the three-valued result proves interesting.** The
honest test is a real experiment: take existing public agent test suites, re-verify them under LTL₃,
and report **what fraction of reported failures are actually inconclusive.** If that number is
material, the project has a reason to exist and a genuinely quotable public finding. If it is
near-zero, this should be written up as a short blog post and archived rather than maintained.

That conditional is a deliberate design decision, not hedging: it is the cheapest honest way to find
out whether a narrow correctness contribution matters in practice.
