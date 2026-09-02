# Security Policy

## Scope

`inconclusive` is an offline command line tool. It makes no network requests, opens no
sockets, and calls no model. It reads two files you point it at and writes a report.

The realistic risk surface is therefore small but not empty:

* **It reads traces that may contain credentials.** That is the point of
  `secrets.exposed`. It never writes payload contents to its output — reports name the
  predicate and the step index, never the matched string — but the trace file itself is
  sensitive and should be treated as such.
* **`secrets.exposed` will miss things.** It matches explicit documented credential
  formats only. Do not treat a `true` verdict on `never secrets.exposed` as proof that a
  trace is safe to publish. See `docs/predicates.md` for exactly what is covered.
* **Contract and trace files are parsed, not executed.** YAML is loaded with
  `yaml.safe_load`. There is no plugin loading, no `eval`, and no code path that imports
  anything named in an input file.

## Reporting a vulnerability

Open a [security advisory](https://github.com/jimmyjames177414/inconclusive/security/advisories/new)
on the repository. Please do not open a public issue for anything exploitable.

Expect an acknowledgement within a week. This is a small project maintained in spare time;
there is no paid support and no SLA, and saying so is more useful than promising one.

## Supported versions

The latest released version only. v0.1 is alpha.
