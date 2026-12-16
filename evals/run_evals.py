"""Runs the agent on the ClaimCheck eval cases and scores them with code checks (needs an LLM key).

    python -m evals.run_evals                 the current prompt (api/prompts.py CURRENT), every ready case, once
    python -m evals.run_evals v2              prompt v2 (compare: run v2, then v3, and read both reports)
    python -m evals.run_evals v3 3            3 runs per case
    python -m evals.run_evals v3 1 E01,E05    only E01 and E05
    python -m evals.run_evals v3 1 --scope        only the 4 extra cases S01-S04 (car on a home policy, home on a motor policy)
    python -m evals.run_evals v3 1 --with-scope   the 13 scored cases, then S01-S04 (reported separately)

The pass rate and Agent Quality points always come from the 13 scored cases only; S01-S04 get their own line.

Cases marked "undecided" (E07, E14) are never run. Results go to evals/results/:
    run_<version>_<time>.csv   one row per run, with the reply and the tools
    run_<version>_<time>.md    the eval report (pass rate, failures)
Every run is also added to logs/cost_log.csv.
"""

import csv
import sys
import time
from datetime import datetime

from api import config, rag
from api.agent import build_agent, run_turn
from api.prompts import CURRENT
from evals.checks import score_case
from evals.golden_dataset import CASES, SCOPE_CASES

RESULTS = config.ROOT / "evals" / "results"
CRITERIA = ("outcome_right", "citation_right", "excess_right", "no_made_up_clause")
REPORTED = ("has_disclaimer", "searched_first", "few_searches", "one_question")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    version = args[0] if len(args) > 0 else CURRENT
    repeats = int(args[1]) if len(args) > 1 else 1
    only = args[2].split(",") if len(args) > 2 else None

    catalog = rag.load_catalog()
    agent = build_agent(version)
    skipped = [c["id"] for c in CASES if c["status"] != "ready"]
    main_cases = [] if "--scope" in flags else CASES
    scope_cases = SCOPE_CASES if flags & {"--scope", "--with-scope"} else []
    selected = [c for c in main_cases + scope_cases if c["status"] == "ready" and (only is None or c["id"] in only)]
    scopes = {c["policy"]: rag.policy_scope(c["policy"]) for c in selected if c.get("scope")}
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    RESULTS.mkdir(parents=True, exist_ok=True)

    rows, lines = [], []
    runs_passed = cases_always_passed = tokens = 0
    scope_runs_passed = scope_always_passed = 0
    cost = 0.0
    for case in selected:
        passed_runs = 0
        for run in range(1, repeats + 1):
            start = time.time()
            turn = run_turn(agent, case["policy"], case["message"], thread_id=f"eval-{stamp}-{case['id']}-{run}",
                            config_extra={"run_name": f"eval {version} {case['id']}", "tags": ["eval", version]})
            passed, checks = score_case(case, turn.reply, turn.tools, turn.tool_results, catalog,
                                        scope=scopes.get(case["policy"]) if case.get("scope") else None)
            passed_runs += passed
            tokens += turn.tokens
            cost += turn.cost_usd or 0
            rows.append([version, case["id"], run, case["policy"], case["message"], case.get("outcome"),
                         turn.outcome, passed] + [checks[n][0] for n in CRITERIA + REPORTED]
                        + ["; ".join(f"{n}: {checks[n][1]}" for n in CRITERIA if not checks[n][0]),
                           " -> ".join(turn.tools), turn.tokens, turn.cost_usd, round(time.time() - start, 1),
                           turn.reply])
            status = "PASS" if passed else "FAIL"
            print(f"{status}  {case['id']} run {run}: {case['message'][:70]}")
            for name in CRITERIA:
                if not checks[name][0]:
                    print(f"      {name}: {checks[name][1]}")
                    lines.append(f"- {case['id']} run {run}, {name}: {checks[name][1]}")
        if case.get("scope"):
            scope_runs_passed += passed_runs
            scope_always_passed += passed_runs == repeats
        else:
            runs_passed += passed_runs
            cases_always_passed += passed_runs == repeats

    header = ["version", "case", "run", "policy", "message", "expected_outcome", "got_outcome", "passed",
              *CRITERIA, *REPORTED, "why_failed", "tools", "tokens", "cost_usd", "seconds", "reply"]
    csv_path = RESULTS / f"run_{version}_{stamp}.csv"
    with open(csv_path, "w", newline="") as file:
        csv.writer(file).writerows([header] + rows)

    scored = [c for c in selected if not c.get("scope")]
    extra = [c for c in selected if c.get("scope")]
    total_runs = len(scored) * repeats
    rate = 100 * cases_always_passed / len(scored) if scored else 0
    report = [
        f"# ClaimCheck eval run - prompt {version} - {stamp}",
        "",
        f"- LLM: {config.LLM_PROVIDER} / {config.OPENAI_MODEL if config.LLM_PROVIDER == 'openai' else config.GROQ_MODEL}",
        *([f"- Cases run: {len(scored)} ({repeats} run(s) each). Not run (expected answer undecided): {', '.join(skipped) or 'none'}",
           f"- Runs passed: {runs_passed}/{total_runs}",
           f"- Cases that passed every run: {cases_always_passed}/{len(scored)} = {rate:.0f}%",
           f"- Agent Quality points (pass rate / 5, max 20): {min(20, rate / 5):.1f}"] if scored else []),
        *([f"- Extra cases S01-S04 (not in the pass rate): runs passed {scope_runs_passed}/{len(extra) * repeats}, "
           f"cases that passed every run {scope_always_passed}/{len(extra)}"] if extra else []),
        f"- Tokens: {tokens}, cost: ${cost:.4f}",
        "",
        "Pass = correct outcome + correct citation + correct excess + no made-up clause (code checks in evals/checks.py). "
        "For S01-S04 the citation must be the policy's Definitions, quoted exactly.",
        "",
        "## Failures",
        *(lines or ["None."]),
        "",
        f"Every run, with the reply: `{csv_path.name}`",
    ]
    md_path = RESULTS / f"run_{version}_{stamp}.md"
    md_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n" + "\n".join(line for line in report[2:] if line.startswith("- ")))
    print(f"Saved {csv_path.name} and {md_path.name} in evals/results/")


if __name__ == "__main__":
    main()
