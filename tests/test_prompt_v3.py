"""Prompt v3: the selected policy's facts go into the prompt, and a claim about property the policy does not insure
(a car on a home policy, a home on a motor policy) is answered "Likely not covered" with a Definitions quote.

A scripted model stands in for the LLM, so these prove the wiring and the scoring, not what a real LLM answers.
The real check is:  python -m evals.run_evals v3 1 --with-scope
"""

import json
import sys

from langchain_core.messages import AIMessage

from api import rag
from api.agent import build_agent, policy_facts, run_turn
from api.main import cited
from api.prompts import PROMPTS
from evals import run_evals
from evals.checks import score_case
from evals.golden_dataset import CASES, SCOPE_CASES
from tests.test_agent_and_api import ScriptedModel, call

DISCLAIMER = "General information only, not financial or legal advice. Final decision by the insurer."
S = {c["id"]: c for c in SCOPE_CASES}

CAR_ON_P5 = f"""Outcome: Likely not covered
Why: P5 is a home building and contents policy. It insures your home building and the household items inside it, \
and a car is neither.
Clause cited: P5, Definitions - "Building: the home building listed on the policy schedule, including its fixed \
structures and fixtures."
Excess: Not applicable (likely no cover)
Next steps:
- Check whether your motor insurance covers the car
- Contact your insurer about the car
{DISCLAIMER}"""

seen_prompts = []


class RecordingModel(ScriptedModel):
    """Keeps the system prompt of every LLM call, so the test can see what the agent was told."""

    def _generate(self, messages, *args, **kwargs):
        seen_prompts.append(next((m.content for m in messages if m.type == "system"), ""))
        return super()._generate(messages, *args, **kwargs)


def test_v1_and_v2_have_no_policy_slot_and_v3_does():
    assert "{policy}" not in PROMPTS["v1"] and "{policy}" not in PROMPTS["v2"]
    assert "{policy}" in PROMPTS["v3"] and "Definitions" in PROMPTS["v3"]


def test_policy_scope_reads_definitions_from_the_index(index):
    scope = rag.policy_scope("P5")
    assert scope["type"] == "Home" and scope["policy_name"] == "Home Building + Contents Combined"
    assert ("Building: the home building listed on the policy schedule, including its fixed structures and fixtures."
            in scope["definitions"])
    assert rag.policy_scope("P1")["definitions"][0] == "Car: the vehicle listed on the policy schedule."
    facts = policy_facts("P5")
    assert facts.startswith("Policy: P5 Home Building + Contents Combined\nType: Home\nIt insures: Building: Fire and")
    assert "- Contents: household items inside the building that are not part of the building itself." in facts


def test_v3_tells_the_agent_which_policy_and_answers_car_on_home_policy(index):
    seen_prompts.clear()
    agent = build_agent("v3", model=RecordingModel(messages=iter([AIMessage(content=CAR_ON_P5)])))
    turn = run_turn(agent, "P5", S["S01"]["message"], thread_id="v3-car")
    assert "Policy: P5 Home Building + Contents Combined" in seen_prompts[0]
    assert "- Building: the home building listed on the policy schedule" in seen_prompts[0]
    assert "{policy}" not in seen_prompts[0] and "{today}" not in seen_prompts[0]
    assert turn.tools == [] and turn.outcome == "Likely not covered"
    passed, checks = score_case(S["S01"], turn.reply, turn.tools, turn.tool_results, rag.load_catalog(),
                                scope=rag.policy_scope("P5"))
    assert passed, checks


def test_v3_prompt_follows_the_policy_of_each_call(index):
    seen_prompts.clear()
    model = RecordingModel(messages=iter([AIMessage(content="a"), AIMessage(content="b")]))
    agent = build_agent("v3", model=model)
    run_turn(agent, "P1", "hi", thread_id="v3-p1")
    run_turn(agent, "P3", "hi", thread_id="v3-p3")
    assert "Policy: P1 " in seen_prompts[0] and "Type: Car (motor)" in seen_prompts[0]
    assert "Policy: P3 " in seen_prompts[1] and "Type: Home" in seen_prompts[1]


def test_v2_prompt_is_unchanged_by_v3(index):
    seen_prompts.clear()
    agent = build_agent("v2", model=RecordingModel(messages=iter([AIMessage(content="a")])))
    run_turn(agent, "P5", "hi", thread_id="v2")
    assert "Policy: P5" not in seen_prompts[0] and seen_prompts[0].startswith("You are ClaimCheck")


def test_fnol_accepts_definitions_only_for_likely_not_covered(index):
    args = {"incident_date": "13 Dec 2026", "description": "Drove the car into a lake", "damage": "Car flooded",
            "clause": "Definitions", "event_type": "other"}
    model = ScriptedModel(messages=iter([
        call("draft_fnol", {**args, "outcome": "Likely not covered"}, 1), AIMessage(content="Draft ready."),
        call("draft_fnol", {**args, "outcome": "Likely covered"}, 2), AIMessage(content="No draft."),
    ]))
    agent = build_agent("v3", model=model)
    good = run_turn(agent, "P5", "draft it", thread_id="fnol-def")
    assert good.fnol["clause"] == "P5, Definitions" and good.fnol["excess"] == "Not applicable (likely no cover)"
    bad = run_turn(agent, "P5", "draft it as covered", thread_id="fnol-def")
    assert "error" in json.loads(bad.tool_results[0]) and bad.fnol is None


def test_scope_checks_fail_the_wrong_answers(index):
    scope, catalog = rag.policy_scope("P5"), rag.load_catalog()

    def score(reply):
        return score_case(S["S01"], reply, [], [], catalog, scope=scope)

    assert score(CAR_ON_P5)[0]
    made_up = CAR_ON_P5.replace("Building: the home building listed on the policy schedule, including its fixed "
                                "structures and fixtures.", "Vehicles parked at the home are not covered.")
    passed, checks = score(made_up)
    assert not passed and not checks["citation_right"][0]
    human_review = CAR_ON_P5.replace("Outcome: Likely not covered", "Outcome: Needs human review")
    assert not score(human_review)[1]["outcome_right"][0]
    with_excess = CAR_ON_P5.replace("Excess: Not applicable (likely no cover)", "Excess: $750 building / $500 contents")
    assert not score(with_excess)[1]["excess_right"][0]
    asks_first = "What caused the water to reach your car?"
    assert not score(asks_first)[0]
    other_policy = CAR_ON_P5.replace("P5, Definitions", "P1, Definitions")
    assert not score(other_policy)[0]


def test_scope_cases_are_extra_and_e01_to_e15_are_unchanged():
    assert [c["id"] for c in CASES] == [f"E{n:02d}" for n in range(1, 16)]
    assert [c["id"] for c in SCOPE_CASES] == ["S01", "S02", "S03", "S04"]
    assert {c["policy"] for c in SCOPE_CASES} == {"P1", "P3", "P5"}
    assert all(c["scope"] and c["outcome"] == "Likely not covered" for c in SCOPE_CASES)


def test_api_lists_definitions_as_cited():
    assert cited(CAR_ON_P5) == ["Definitions"]
    assert cited("Clause cited: P1, Cover, Clause 4.2 Accidental Damage") == ["4.2"]


def test_run_evals_scope_cases_are_reported_apart(index, monkeypatch, tmp_path):
    model = ScriptedModel(messages=iter([AIMessage(content=CAR_ON_P5)]))
    monkeypatch.setattr(run_evals, "RESULTS", tmp_path)
    monkeypatch.setattr(run_evals, "build_agent", lambda version: build_agent(version, model=model))
    monkeypatch.setattr(sys, "argv", ["run_evals", "v3", "1", "S01", "--scope"])
    run_evals.main()
    report = next(tmp_path.glob("run_v3_*.md")).read_text()
    assert "Extra cases S01-S04 (not in the pass rate): runs passed 1/1" in report
    assert "Agent Quality points" not in report
