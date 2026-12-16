"""Retrieval eval: does search_policy find the expected clause in its top 5? No LLM, no key, no tokens.

    python -m evals.retrieval_eval        -> prints a table and writes evals/results/retrieval_eval.md

For every ready eval case with an expected clause (E07 and E14 are not run until the team decides them),
it searches the case's policy with the customer's message and reports the rank of the expected clause.
"""

from api import config, rag
from evals.golden_dataset import CASES


def main():
    rows, hits, reciprocal = [], 0, 0.0
    cases = [c for c in CASES if c["clauses"] and c["status"] == "ready"]   # E07, E14 not run until decided
    for case in cases:
        result = rag.search_policy(case["policy"], case["message"], threshold=float("-inf"))
        found = [c["clause_id"] for c in result["chunks"]]
        expected = case["clauses"][0]
        rank = found.index(expected) + 1 if expected in found else None
        hits += rank is not None
        reciprocal += 1 / rank if rank else 0
        flag = "below threshold" if result["best_score"] < config.NOT_STATED_THRESHOLD else ""
        rows.append(f"| {case['id']} | {case['policy']} | {expected} | {rank or 'not in top 5'} | "
                    f"{', '.join(str(c) for c in found)} | {result['best_score']} {flag} |")

    report = [
        "# Retrieval eval (search_policy only, no LLM)",
        "",
        f"Models: {config.DENSE_MODEL} + {config.SPARSE_MODEL}, RRF, rerank {config.RERANK_MODEL}, top {config.TOP_K}. "
        f"'Not stated' threshold: {config.NOT_STATED_THRESHOLD}.",
        "",
        f"Expected clause in top {config.TOP_K}: {hits}/{len(cases)}. Mean reciprocal rank: {reciprocal / len(cases):.2f}.",
        "",
        "| Case | Policy | Expected clause | Rank | Top 5 clauses (None = Limits/Definitions) | Best score |",
        "|---|---|---|---|---|---|",
        *rows,
    ]
    path = config.ROOT / "evals" / "results" / "retrieval_eval.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
