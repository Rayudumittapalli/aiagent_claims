"""ClaimCheck chat UI: TrendyTech's simple Agent UI, adapted.   Run:  streamlit run app.py
(run `python -m api.ingest` once first)

    Sidebar   1. choose a policy (none chosen at the start), its summary card, "Start a new claim", cost
    Main      2. chat about the claim, with the agent's steps folded above each answer
              3. the FNOL draft, once the agent makes one: review box, then copy or download. No submit button.
"""

from uuid import uuid4

import streamlit as st

from api import config, rag
from api.agent import MissingKeyError, build_agent, run_turn

st.set_page_config(page_title="ClaimCheck", page_icon="🛡️")


# Streamlit reruns this whole file on every click, so build the agent only once
@st.cache_resource
def get_agent():
    return build_agent()


try:
    catalog = rag.load_catalog()
except FileNotFoundError as error:
    st.error(str(error))
    st.stop()

session_id = st.session_state.setdefault("session_id", str(uuid4()))     # a new browser tab gets a fresh memory
totals = st.session_state.setdefault("totals", {"tokens": 0, "cost": 0.0, "cost_known": True})


# ---------- sidebar: Screen 1, choose a policy

with st.sidebar:
    st.subheader("1. Choose a policy")
    policy_id = st.selectbox("Policy", list(catalog), index=None, placeholder="Choose a policy",
                             format_func=lambda p: f"{p} {catalog[p]['policy_name']}")
    if policy_id:
        policy = catalog[policy_id]
        st.markdown(f"**Type:** {policy['type']}  \n**Excess:** {policy['standard_excess']}")
        st.markdown("**Covers:** " + ", ".join(policy["cover_summary"]))

    if st.button("Start a new claim"):
        for key in list(st.session_state):
            del st.session_state[key]
        st.rerun()

    cost = f"${totals['cost']:.5f}" if totals["cost_known"] else "unknown for this model"
    st.caption(f"This session: {totals['tokens']:,} tokens, cost {cost} ({config.LLM_PROVIDER})")


# ---------- Screen 2: ask about a claim

st.title("🛡️ ClaimCheck")
st.caption(f"Synthetic demo policies. {config.DISCLAIMER}")

if not policy_id:
    st.info("Choose a policy in the sidebar to ask about a claim.")
    st.stop()

history = st.session_state.setdefault(f"history-{policy_id}", [])   # each policy has its own chat


# Shows one step: its label and its text
def show_step(label, text):
    st.markdown(f"**{label}**")
    st.code(text, language=None, wrap_lines=True)


# Shows one message from the history, with its steps folded above it
def show(turn):
    with st.chat_message(turn["role"]):
        if turn.get("steps"):
            with st.expander(f"Agent steps ({len(turn['steps'])})"):
                for label, text in turn["steps"]:
                    show_step(label, text)
        st.markdown(turn["content"])


for turn in history:
    show(turn)

text = st.chat_input("Describe what happened")
if text:
    try:
        agent = get_agent()
    except MissingKeyError as error:
        st.error(str(error))
        st.stop()

    history.append({"role": "user", "content": text})
    show(history[-1])

    with st.chat_message("assistant"):
        with st.status("ClaimCheck is working...", expanded=True) as status:
            result = run_turn(agent, policy_id, text, thread_id=f"{policy_id}-{session_id}", on_step=show_step)
            status.update(label=f"Agent steps ({len(result.steps)})", state="complete", expanded=False)
        st.markdown(result.reply)

    history.append({"role": "assistant", "content": result.reply, "steps": result.steps})
    totals["tokens"] += result.tokens
    if result.cost_usd is None:
        totals["cost_known"] = False
    else:
        totals["cost"] += result.cost_usd
    if result.fnol:
        st.session_state[f"fnol-{policy_id}"] = result.fnol
    st.rerun()


# ---------- Screen 3: the FNOL draft (only after the agent made one)

fnol = st.session_state.get(f"fnol-{policy_id}")
if fnol:
    st.divider()
    st.subheader("3. Claim draft (FNOL)")
    st.caption(fnol["status"])
    contact = st.text_input("Contact name (you fill this in)", key=f"contact-{policy_id}")
    fields = [("Policy", fnol["policy"]), ("Incident date", fnol["incident_date"]),
              ("Incident description", fnol["description"]), ("Damage / loss", fnol["damage"]),
              ("Outcome", fnol["outcome"]), ("Clause cited", fnol["clause"]), ("Excess", fnol["excess"]),
              ("Documents needed", "; ".join(fnol["documents_needed"])), ("Contact name", contact or "(blank)")]
    for name, value in fields:
        st.markdown(f"**{name}:** {value}")

    draft_text = "ClaimCheck FNOL DRAFT - not a submitted claim\n\n" + "\n".join(f"{n}: {v}" for n, v in fields)
    draft_text += f"\n\n{config.DISCLAIMER}\n"
    reviewed = st.checkbox(fnol["declaration"], key=f"reviewed-{policy_id}")
    if reviewed:
        st.code(draft_text, language=None)                     # has a copy button
        st.download_button("Download draft (.txt)", draft_text, file_name=f"claimcheck-{policy_id}-fnol-draft.txt")
    else:
        st.caption("Tick the box above to copy or download the draft.")
