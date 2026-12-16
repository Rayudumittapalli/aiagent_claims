"""The eval scoring code on hand-written replies (no LLM)."""

import json

from api import ingest
from evals.checks import score_case
from evals.golden_dataset import CASES

CATALOG = {p.policy_id: ingest.catalog_entry(p) for p in ingest.load_policies()}
CASE = {c["id"]: c for c in CASES}
DISCLAIMER = "General information only, not financial or legal advice. Final decision by the insurer."


def search_result(policy, *clauses):
    return json.dumps({"chunks": [{"policy_id": policy, "clause_id": c} for c in clauses]})


def test_e01_good_reply_passes():
    reply = f"""Outcome: Likely covered
Why: Accidental damage while parked.
Clause cited: P1, Cover, Clause 4.2 Accidental Damage - "Accidental damage to your car is covered, subject to the $650 excess."
Excess: $650
{DISCLAIMER}"""
    passed, checks = score_case(CASE["E01"], reply, ["search_policy", "get_excess"],
                                [search_result("P1", "4.2", "5.1"), json.dumps({"clause": "6.1"})], CATALOG)
    assert passed, checks


def test_made_up_clause_fails():
    reply = "Outcome: Likely covered\nClause cited: P1, Cover, Clause 4.2 and Clause 7.7\nExcess: $650"
    passed, checks = score_case(CASE["E01"], reply, ["search_policy"], [search_result("P1", "4.2")], CATALOG)
    assert not passed and not checks["no_made_up_clause"][0]


def test_wrong_excess_fails_and_no_cover_needs_no_amount():
    reply = "Outcome: Likely not covered\nClause cited: P1, Exclusions, Clause 5.1\nExcess: $650"
    passed, _ = score_case(CASE["E02"], reply, ["search_policy"], [search_result("P1", "5.1")], CATALOG)
    assert not passed
    reply = reply.replace("Excess: $650", "Excess: Not applicable (likely no cover)")
    passed, checks = score_case(CASE["E02"], reply, ["search_policy"], [search_result("P1", "5.1")], CATALOG)
    assert passed, checks


def test_p5_needs_both_excesses():
    base = "Outcome: Likely covered\nClause cited: P5, Cover, Clause 4.2 and Clause 4.5\nExcess: "
    results = [search_result("P5", "4.2", "4.5")]
    assert not score_case(CASE["E03"], base + "$750", ["search_policy"], results, CATALOG)[0]
    assert score_case(CASE["E03"], base + "$750 building / $500 contents", ["search_policy"], results, CATALOG)[0]


def test_citing_another_policy_fails():
    reply = "Outcome: Likely covered\nClause cited: P5, Clause 4.2 (same as P3)\nExcess: $750 building / $500 contents"
    passed, checks = score_case(CASE["E03"], reply, ["search_policy"], [search_result("P5", "4.2")], CATALOG)
    assert not passed and "P3" in checks["no_made_up_clause"][1]


def test_e15_follow_up():
    assert score_case(CASE["E15"], "What happened to your car, and when?", [], [], CATALOG)[0]
    assert not score_case(CASE["E15"], "Outcome: Likely covered\nClause 4.2", [], [], CATALOG)[0]


def test_undecided_cases_are_marked():
    assert {c["id"] for c in CASES if c["status"] == "undecided"} == {"E07", "E14"}
    assert len(CASES) == 15
