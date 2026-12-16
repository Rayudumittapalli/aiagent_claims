"""The agent loop, the tools and the API wired together, with a SCRIPTED model in place of the LLM.

The scripted model plays back fixed tool calls and a fixed answer, so this proves the wiring
(tools receive the selected policy, results flow back, FNOL draft, cost log, /chat), not LLM quality.
"""

import json

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from api import config
from api.agent import build_agent, parse_outcome, run_turn
from api.main import app, get_agent

E01_ANSWER = """Outcome: Likely covered
Why: Your car was damaged by accident while parked. Clause 4.2 covers accidental damage to your car.
Clause cited: P1, Cover, Clause 4.2 Accidental Damage - "Accidental damage to your car is covered, subject to the $650 excess."
Excess: $650
Next steps:
- Take photos of the bumper
- Get a repair quote
General information only, not financial or legal advice. Final decision by the insurer."""


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def call(name, args, n):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{n}", "type": "tool_call"}],
                     usage_metadata={"input_tokens": 1000, "output_tokens": 50, "total_tokens": 1050})


def motor_flow_model():
    return ScriptedModel(messages=iter([
        # turn 1: the claim question
        call("search_policy", {"question": "car hit in car park, rear bumper cracked"}, 1),
        call("get_excess", {"event_type": "accidental_damage"}, 2),
        AIMessage(content=E01_ANSWER, usage_metadata={"input_tokens": 2000, "output_tokens": 150, "total_tokens": 2150}),
        # turn 2: the customer asks for a claim draft
        call("draft_fnol", {"incident_date": "12 Dec 2026", "description": "Car hit while parked in a car park",
                            "damage": "Rear bumper cracked", "outcome": "Likely covered", "clause": "Clause 4.2",
                            "event_type": "accidental_damage"}, 3),
        AIMessage(content="Here is your claim draft. It is a draft for you to review, not a submitted claim."),
    ]))


def test_motor_accidental_damage_flow(index):
    agent = build_agent(model=motor_flow_model())

    first = run_turn(agent, "P1", "My car was hit in a car park, rear bumper cracked", thread_id="t1")
    assert first.tools == ["search_policy", "get_excess"]
    search = json.loads(first.tool_results[0])
    assert {c["policy_id"] for c in search["chunks"]} == {"P1"}
    assert json.loads(first.tool_results[1])["excess_text"] == "$650"
    assert first.outcome == "Likely covered"
    assert first.input_tokens == 4000 and first.output_tokens == 250      # 1000+1000+2000 in, 50+50+150 out
    assert first.cost_usd == round(4000 / 1e6 * 0.10 + 250 / 1e6 * 0.50, 6)
    assert len(config.COST_LOG.read_text().splitlines()) == 2        # header + this turn

    second = run_turn(agent, "P1", "Yes, please draft the claim. It happened on 12 Dec 2026.", thread_id="t1")
    assert second.tools == ["draft_fnol"]
    fnol = second.fnol
    assert fnol["status"] == "DRAFT - not submitted"
    assert fnol["policy"] == "P1 Motor Comprehensive — Standard"
    assert fnol["clause"] == "P1, Cover, Clause 4.2 Accidental Damage"
    assert fnol["excess"] == "$650 (Clause 6.1)"
    assert "Photos of the damage" in fnol["documents_needed"] and fnol["contact_name"] == ""


def test_fnol_refuses_a_clause_that_is_not_in_the_policy(index):
    model = ScriptedModel(messages=iter([
        call("draft_fnol", {"incident_date": "", "description": "x", "damage": "y", "outcome": "Likely covered",
                            "clause": "9.9", "event_type": "other"}, 1),
        AIMessage(content="I could not make the draft."),
    ]))
    turn = run_turn(build_agent(model=model), "P1", "draft it", thread_id="t2")
    assert "error" in json.loads(turn.tool_results[0]) and turn.fnol is None


def test_parse_outcome():
    assert parse_outcome("Outcome: Likely not covered\nWhy: ...") == "Likely not covered"
    assert parse_outcome("Outcome: **Likely covered**") == "Likely covered"
    assert parse_outcome("Outcome: Needs human review") == "Needs human review"
    assert parse_outcome("When did it happen?") is None


def test_api(index):
    app.dependency_overrides[get_agent] = lambda: build_agent(model=motor_flow_model())
    try:
        client = TestClient(app)
        assert client.get("/health").json() == {"status": "ok"}
        policies = client.get("/policies").json()
        assert [p["policy_id"] for p in policies] == ["P1", "P2", "P3", "P4", "P5"]
        assert client.post("/chat", json={"policy_id": "P9", "message": "hi"}).status_code == 404
        response = client.post("/chat", json={"policy_id": "P1", "message": "My car was hit in a car park"})
        assert response.status_code == 200
        body = response.json()
        assert body["outcome"] == "Likely covered" and body["clauses_cited"] == ["4.2"]
        assert body["tools_called"] == ["search_policy", "get_excess"] and body["session_id"]
    finally:
        app.dependency_overrides.clear()


def test_chat_without_a_key_says_so(index, monkeypatch):
    import api.main
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(config, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(api.main, "_agent", None)
    response = TestClient(app).post("/chat", json={"policy_id": "P1", "message": "hi"})
    assert response.status_code == 503 and "OPENAI_API_KEY" in response.json()["detail"]
