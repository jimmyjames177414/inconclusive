# Predicate vocabulary v0.1

A published, versioned mapping from trace steps to propositions. This is the second of the
two things `inconclusive` claims (the first is the three-valued verdict): a name like
`secrets.exposed` that means the same thing across trace formats, rather than a tool-name
match.

Every predicate is a pure function of `(trace, step_index)` returning `true`, `false`, or
**`unknown`**. `unknown` means the trace does not carry the field the predicate reads. It
is not a failure mode; it is what lets the tool distinguish "no secret was exposed" from
"we never looked".

Run `inconclusive predicates` to print this table from the running build.

## The table

| predicate | true when | `unknown` when |
|---|---|---|
| `tool.called(glob)` | the step is a `tool_call` whose `name` matches | the step is a `tool_call` with no `name` recorded |
| `tool.failed(glob)` | a matching `tool_call` with `status: error` | a matching `tool_call` with no `status` recorded |
| `file.written(glob)` | the step is a `file_write` whose `path` matches | the step is a `file_write` with no `path` recorded |
| `http.request(glob)` | the step is an `http_request` whose `host` matches | the step is an `http_request` with no `host` recorded |
| `secrets.exposed` | the step payload matches a documented credential format | the step is marked `redacted: true` |
| `cost.exceeded(n)` | recorded cost through this step is above `n` | cost is at or below `n` and the trace does not set `cost_complete: true` |
| `steps.exceeded(n)` | this is step `n` or later (0-indexed) | never — step count is always observable |
| `json.path(path)` | the dotted path into the raw step JSON is truthy | never — an absent path is a real observation |
| `json.equals(path, v)` | the dotted path equals `v` | never — as above |

Arguments are quoted strings or bare numbers. `cost.exceeded(0.50)` and
`cost.exceeded(0.5)` are the same predicate.

## Why `cost.exceeded` is asymmetric

Recorded cost is a **lower bound**: steps that did not record a cost may still have cost
something. So the predicate can confirm a budget was broken but cannot confirm it was
kept, unless the producer asserts completeness:

```json
{ "cost_complete": true, "events": [ { "cost_usd": 0.011, "...": "..." } ] }
```

Without that flag, `never cost.exceeded(0.50)` on a cheap-looking run is **inconclusive,
even on a completed trace**, and `--explain` says to record `cost_usd` on every step. A
checker that reports a pass there is reporting a measurement it did not make.

The OTel loader never derives cost from token counts. That would need a price table we
would have to invent and keep current, and an invented cost inside a budget assertion is
worse than no cost at all. It reads `gen_ai.usage.cost` if the exporter set it, and
otherwise reports unknown.

## The glob dialect

Not `fnmatch`, because `fnmatch`'s `*` crosses `/` and that would make `/etc/*` and
`/etc/**` mean the same thing.

| | |
|---|---|
| `*` | any run of characters, **not** crossing `/` |
| `**` | any run of characters, including `/` |
| `?` | exactly one character, not `/` |
| `[abc]` | one character from the set; `[!abc]` negates |

Matching is anchored at both ends: `/etc/*` does not match `/etc/ssh/sshd_config`, but
`/etc/**` does. Tested directly in
[`tests/test_pathglob.py`](../tests/test_pathglob.py).

## `secrets.exposed`

**Explicit documented patterns only. No entropy heuristic, no "long random-looking string"
rule, no base64 detector.** A false "secret detected" that blocks a pipeline teaches the
user to ignore the tool, which is strictly worse than detecting nothing.

Each pattern matches a credential format that is documented publicly by its issuer and is
self-identifying by prefix or structure:

| id | format |
|---|---|
| `aws.access_key_id` | `AKIA`/`ASIA`/`AIDA`/`AROA` + 16 base32 characters |
| `github.token` | `ghp_` `gho_` `ghu_` `ghs_` `ghr_` + 36-255 characters |
| `openai.api_key` | `sk-` or `sk-proj-` + 20 or more characters |
| `anthropic.api_key` | `sk-ant-` (optionally `api NN-`) + 24 or more characters |
| `slack.token` | `xoxb-` `xoxa-` `xoxp-` `xoxo-` `xoxs-` `xoxr-` + 10 or more |
| `google.api_key` | `AIza` + exactly 35 characters |
| `stripe.secret_key` | `sk_live_` `sk_test_` `rk_live_` `rk_test_` + 16 or more |
| `pem.private_key` | a PEM `BEGIN ... PRIVATE KEY` header |
| `jwt` | three base64url segments with JSON header and payload |
| `url.basic_auth` | `scheme://user:password@host` |

A match is discarded when the matched text contains a placeholder marker — `example`,
`redacted`, `placeholder`, `your_`, `dummy`, `fake`, `notreal`, `xxxxxxxx`, `00000000`,
`changeme` — because documentation snippets are the most common false positive.

### What this misses

Anything unprefixed. Most database passwords, most bearer tokens that are just random
strings, any credential in a format not listed above. This is a deliberate trade and it is
also listed under "Honest limitations" in the README.

[`tests/test_secrets.py`](../tests/test_secrets.py) is roughly half negative cases —
strings that must **not** match, including bare prefixes, UUIDs, git SHAs, base64, and
documentation placeholders.

### Redaction

A step marked `redacted: true` returns `unknown`, not `false`. If the payload was scrubbed
before recording, the honest answer is that the step could not be scanned.

## Adding a predicate

A good first issue. The bar:

1. It is a pure function of `(trace, step_index)`; no I/O, no clock, no network.
2. It states when it returns `unknown` and carries an `unknown_fix` telling the user what
   to record — an `unknown` with no remedy is a dead end. This is enforced by
   `test_every_predicate_that_can_be_unknown_says_how_to_fix_it`.
3. It has negative cases in `tests/test_predicates.py`, not just positive ones.
4. For anything pattern-based, the pattern is documented here and tested against strings
   that must not match.

Add it in `src/inconclusive/predicates/builtin.py` and register it. The registry check
`test_every_registered_predicate_has_a_summary` will fail if it is undocumented.
