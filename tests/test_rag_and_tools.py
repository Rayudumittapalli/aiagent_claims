"""Search is always inside the selected policy; tools read the catalog (stand-in models, see conftest)."""

import json

import pytest

from api import rag, tools


@pytest.mark.parametrize("policy_id", ["P1", "P2", "P3", "P4", "P5"])
def test_search_never_leaves_the_selected_policy(index, policy_id):
    result = rag.search_policy(policy_id, "water damage theft fire storm car damaged", threshold=float("-inf"))
    assert result["chunks"], "expected some chunks"
    assert len(result["chunks"]) <= 5
    assert {c["policy_id"] for c in result["chunks"]} == {policy_id}


def test_search_returns_clause_metadata(index):
    result = rag.search_policy("P1", "accidental damage to your car")
    top = result["chunks"][0]
    assert set(top) == {"policy_id", "policy_name", "section", "clause_id", "clause_title", "type", "text", "score"}
    assert top["clause_id"] == "4.2"


def test_weak_match_says_not_stated(index):
    result = rag.search_policy("P2", "zzz qqq", threshold=1.0)
    assert result["not_stated"] is True and result["chunks"] == [] and result["message"] == "Not stated in this policy."


def test_parent_section(index):
    text = rag.get_parent_section("P1", "Exclusions")
    assert "Clause 5.1" in text and "Clause 5.4" in text and "Eval" not in text


def test_excess_lookup(index):
    assert tools.excess_for("P1", "accidental_damage")["excess_text"] == "$650"
    p5 = tools.excess_for("P5", "burst_pipe")
    assert p5["excess_text"] == "$750 building / $500 contents" and p5["clause"] == "6.1"


def test_documents():
    assert "Police report number" in tools.documents_for("theft")
    assert "Police report number" not in tools.documents_for("accidental_damage")
    assert tools.documents_for("something new") == tools.DOCUMENTS["other"]


def test_tool_schemas_hide_the_policy_from_the_llm():
    for tool in tools.TOOLS:
        assert "policy_id" not in tool.tool_call_schema.model_json_schema()["properties"]
        assert "runtime" not in tool.tool_call_schema.model_json_schema()["properties"]
    assert json.loads(tools.check_documents.invoke({"event_type": "windscreen"}))["documents_needed"]
