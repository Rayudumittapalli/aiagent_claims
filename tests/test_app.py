"""The Streamlit page renders, starts with no policy chosen, and shows the policy card once one is chosen."""

from streamlit.testing.v1 import AppTest

from api import config


def test_app_renders(index):
    app = AppTest.from_file(str(config.ROOT / "app.py"), default_timeout=30).run()
    assert not app.exception
    box = app.sidebar.selectbox[0]
    assert box.value is None                                      # design: no default policy
    assert box.options[0].startswith("P1 Motor Comprehensive")
    assert len(app.chat_input) == 0                               # no chat until a policy is chosen

    app = box.select("P1").run()
    assert not app.exception
    assert len(app.chat_input) == 1
    assert any("$650" in m.value for m in app.sidebar.markdown)


FNOL = {"status": "DRAFT - not submitted", "policy": "P1 Motor Comprehensive — Standard", "incident_date": "12 Dec 2026",
        "description": "Car hit while parked", "damage": "Rear bumper cracked", "outcome": "Likely covered",
        "clause": "P1, Cover, Clause 4.2 Accidental Damage", "excess": "$650 (Clause 6.1)",
        "documents_needed": ["Photos of the damage"], "contact_name": "",
        "declaration": "I have reviewed this draft. I understand this is a draft, not a submitted claim."}


def test_fnol_draft_needs_the_review_box_before_download(index):
    app = AppTest.from_file(str(config.ROOT / "app.py"), default_timeout=30)
    app.session_state["fnol-P1"] = FNOL
    app.run()
    app = app.sidebar.selectbox[0].select("P1").run()
    assert not app.exception
    assert len(app.get("download_button")) == 0                  # nothing to download before the box is ticked
    app = app.checkbox[0].check().run()
    assert len(app.get("download_button")) == 1
    assert not any(b.label.lower().startswith("submit") for b in app.button)


def test_chat_without_a_key_shows_why(index, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(config, "LLM_PROVIDER", "openai")
    app = AppTest.from_file(str(config.ROOT / "app.py"), default_timeout=30).run()
    app = app.sidebar.selectbox[0].select("P1").run()
    app = app.chat_input[0].set_value("My car was hit").run()
    assert any("OPENAI_API_KEY" in e.value for e in app.error)
