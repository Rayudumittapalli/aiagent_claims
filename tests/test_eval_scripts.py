"""The eval scripts run end to end (stand-in models and a scripted LLM; output goes to a temp folder,
so nothing here is ever saved as a ClaimCheck result)."""

import sys

from api import config
from evals import calibrate_threshold, retrieval_eval, run_evals
from tests.test_agent_and_api import E01_ANSWER, ScriptedModel, call
from api.agent import build_agent
from langchain_core.messages import AIMessage


def test_retrieval_eval_and_calibration_run(index, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    retrieval_eval.main()
    report = (tmp_path / "evals" / "results" / "retrieval_eval.md").read_text()
    assert "| E01 | P1 | 4.2 |" in report and "E07" not in report and "E14" not in report
    calibrate_threshold.main()
    assert "Lowest in-scope score" in capsys.readouterr().out


def test_run_evals_skips_undecided_and_writes_a_report(index, monkeypatch, tmp_path):
    model = ScriptedModel(messages=iter([
        call("search_policy", {"question": "car hit in car park"}, 1),
        call("get_excess", {"event_type": "accidental_damage"}, 2),
        AIMessage(content=E01_ANSWER),
    ]))
    monkeypatch.setattr(run_evals, "RESULTS", tmp_path)
    monkeypatch.setattr(run_evals, "build_agent", lambda version: build_agent(version, model=model))
    monkeypatch.setattr(sys, "argv", ["run_evals", "v2", "1", "E01,E07,E14"])
    run_evals.main()
    report = next(tmp_path.glob("run_v2_*.md")).read_text()
    assert "Cases run: 1" in report and "E07, E14" in report and "Cases that passed every run: 1/1" in report
