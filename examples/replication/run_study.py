"""Re-verify binary assertions under LTL3 and report what changes.

The study question from the project plan: *what fraction of reported agent-test failures
are actually inconclusive?*

Method
------

For every clause in the corpus this compares two verdicts computed with the same parser,
the same predicates and the same evaluator, so the only variable is the semantics:

**baseline** -- the trace is treated as the complete run, which is what every checker
surveyed in ``NOVELTY.md`` does, and anything not provably true is a failure. That last
step is the honest model of a two-valued ``assert``: it has nowhere else to put "unknown".

**ltl3** -- the trace's own ``termination`` field selects the reading, so a run that was
cut off is treated as a prefix rather than as the whole story.

Two rates are reported, not one. Reporting only the first would be advocacy:

* **reclassified failures** -- baseline says fail, LTL3 says inconclusive. The claim.
* **unconfirmed passes** -- baseline says pass, LTL3 says inconclusive. The cost.

Usage::

    python examples/replication/run_study.py [--corpus PATH] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:  # allow running without installing
    sys.path.insert(0, str(REPO_ROOT / "src"))

from inconclusive.contract import parse_contract  # noqa: E402
from inconclusive.ltl3.eval import evaluate, evaluate_closed  # noqa: E402
from inconclusive.trace.json_loader import parse_json_trace  # noqa: E402
from inconclusive.verdict import Verdict  # noqa: E402

DEFAULT_CORPUS = Path(__file__).resolve().parent / "corpus.json"


@dataclass(frozen=True)
class Row:
    case_id: str
    clause: str
    termination: str
    baseline: str
    ltl3: str

    @property
    def classification(self) -> str:
        if self.baseline == "fail" and self.ltl3 == "inconclusive":
            return "reclassified_failure"
        if self.baseline == "pass" and self.ltl3 == "inconclusive":
            return "unconfirmed_pass"
        return "agreed"


def binary_baseline(verdict: Verdict) -> str:
    """A two-valued checker's answer: anything not provably true is a failure."""
    return "pass" if verdict is Verdict.TRUE else "fail"


def run(corpus_path: Path) -> dict[str, Any]:
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    rows: list[Row] = []

    for case in corpus["cases"]:
        contract = parse_contract(case["contract"], source=case["id"])
        trace = parse_json_trace(case["trace"], source=case["id"])
        for clause in contract.clauses:
            rows.append(
                Row(
                    case_id=case["id"],
                    clause=clause.label,
                    termination=trace.termination.value,
                    baseline=binary_baseline(evaluate_closed(clause.formula, trace)),
                    ltl3=evaluate(clause.formula, trace).verdict.value,
                )
            )

    baseline_failures = [r for r in rows if r.baseline == "fail"]
    reclassified = [r for r in rows if r.classification == "reclassified_failure"]
    unconfirmed = [r for r in rows if r.classification == "unconfirmed_pass"]

    by_termination: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = by_termination.setdefault(
            row.termination, {"clauses": 0, "baseline_failures": 0, "reclassified": 0}
        )
        bucket["clauses"] += 1
        if row.baseline == "fail":
            bucket["baseline_failures"] += 1
        if row.classification == "reclassified_failure":
            bucket["reclassified"] += 1

    try:
        # Keep the rendered output machine-independent: docs/finding.md embeds it verbatim
        # and CI asserts the two match.
        corpus_label = corpus_path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        corpus_label = str(corpus_path)

    return {
        "corpus": corpus_label,
        "corpus_version": corpus.get("corpus_version"),
        "provenance": corpus.get("provenance"),
        "totals": {
            "clauses": len(rows),
            "baseline_failures": len(baseline_failures),
            "reclassified_failures": len(reclassified),
            "unconfirmed_passes": len(unconfirmed),
        },
        "rates": {
            "reclassified_share_of_baseline_failures": (
                round(len(reclassified) / len(baseline_failures), 4) if baseline_failures else None
            ),
            "unconfirmed_share_of_all_clauses": round(len(unconfirmed) / len(rows), 4)
            if rows
            else None,
        },
        "by_termination": by_termination,
        "rows": [
            {
                "case_id": r.case_id,
                "clause": r.clause,
                "termination": r.termination,
                "baseline": r.baseline,
                "ltl3": r.ltl3,
                "classification": r.classification,
            }
            for r in rows
        ],
    }


def render(result: dict[str, Any]) -> str:
    totals = result["totals"]
    rates = result["rates"]
    lines: list[str] = []
    lines.append(f"corpus: {result['corpus']} (version {result['corpus_version']})")
    lines.append("")
    lines.append(f"clauses evaluated ............................ {totals['clauses']}")
    lines.append(f"failures a binary checker would report ....... {totals['baseline_failures']}")
    reclassified = totals["reclassified_failures"]
    lines.append(f"  of those, inconclusive under LTL3 .......... {reclassified}")
    share = rates["reclassified_share_of_baseline_failures"]
    lines.append(
        f"  reclassified share ......................... {share:.1%}"
        if share is not None
        else "  reclassified share ......................... n/a"
    )
    lines.append("passes a binary checker would report that")
    lines.append(f"  LTL3 will not confirm ...................... {totals['unconfirmed_passes']}")
    lines.append("")
    lines.append("by trace termination:")
    lines.append("")
    lines.append("  termination  clauses  binary failures  reclassified")
    lines.append("  -----------  -------  ---------------  ------------")
    for name in sorted(result["by_termination"]):
        bucket = result["by_termination"][name]
        lines.append(
            f"  {name:<11}  {bucket['clauses']:>7}  {bucket['baseline_failures']:>15}  "
            f"{bucket['reclassified']:>12}"
        )
    lines.append("")
    lines.append("per clause:")
    lines.append("")
    width = max(len(r["case_id"]) for r in result["rows"])
    lines.append(f"  {'case':<{width}}  {'termination':<11}  {'binary':<7}  ltl3")
    lines.append(f"  {'-' * width}  {'-' * 11}  {'-' * 7}  {'-' * 12}")
    for row in result["rows"]:
        lines.append(
            f"  {row['case_id']:<{width}}  {row['termination']:<11}  "
            f"{row['baseline']:<7}  {row['ltl3']}"
        )
    lines.append("")
    lines.append("PROVENANCE: " + str(result["provenance"]))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--json", action="store_true", help="emit the raw result as JSON")
    args = parser.parse_args(argv)

    result = run(args.corpus)
    print(json.dumps(result, indent=2) if args.json else render(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
