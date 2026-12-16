"""The 4 tools of ClaimCheck (spec: Squad brief Section 25).

    search_policy    reads  the selected policy's clauses   (rag.py: hybrid search + rerank, top 5)
    get_excess       reads  the excess for the event          (policy_catalog.json, read from each file's own Excess clause)
    check_documents  reads  what a claim of this kind needs   (fixed demo list below)
    draft_fnol       makes  a structured FNOL DRAFT           (never submits anything)

runtime.context["policy_id"] is the policy the user chose in the app. The LLM cannot change it,
so every search and every excess is always for the selected policy only.
The LLM reads each tool's docstring to decide when to use it.
"""

import json
import re
from typing import Literal

from langchain.tools import tool, ToolRuntime
from pydantic import BaseModel

from api import config, rag

EventType = Literal[
    "accidental_damage", "theft", "hail_storm", "windscreen", "third_party_property",
    "fire_storm", "burst_pipe", "flood", "wear_and_tear", "other",
]
Outcome = Literal["Likely covered", "Likely not covered", "Needs human review"]

# Demo list of documents per event type (design: photos, police report for theft only, repair quote, parking receipt).
# It is a checklist for the FNOL draft, not policy wording.
DOCUMENTS = {
    "accidental_damage": ["Photos of the damage", "Repair quote", "Other party's details, if another vehicle was involved",
                          "Parking receipt, if it happened in a car park"],
    "theft": ["Police report number", "Proof of ownership or purchase receipts", "Photos of any forced entry"],
    "hail_storm": ["Photos of the damage", "Repair quote", "Date and place of the storm"],
    "windscreen": ["Photos of the windscreen", "Repair or replacement quote"],
    "third_party_property": ["Photos of the damage", "The other party's name and contact details", "Their repair quote"],
    "fire_storm": ["Photos of the damage", "Repair or replacement quotes", "Fire brigade report, for a fire"],
    "burst_pipe": ["Photos of the damage", "Plumber's report on the burst pipe", "Repair or replacement quotes"],
    "flood": ["Photos of the damage", "Date and time the water came in", "Repair or replacement quotes"],
    "wear_and_tear": ["Photos of the item", "Service or maintenance records"],
    "other": ["Photos of the damage or loss", "Repair or replacement quotes"],
}


def _policy(runtime):
    return runtime.context["policy_id"]


def excess_for(policy_id: str, event_type: str) -> dict:
    """Plain lookup in the catalog that ingest read from the policy file (header + Excess clause)."""
    entry = rag.load_catalog()[policy_id]
    amounts = entry["excess_aud"]
    if "standard" in amounts:
        text = f"${amounts['standard']:,}"
    else:   # P5: one excess for building, one for contents
        text = " / ".join(f"${value:,} {part}" for part, value in amounts.items())
    return {
        "policy_id": policy_id,
        "event_type": event_type,
        "excess_aud": amounts,
        "excess_text": text,
        "clause": entry["excess_clause"],
        "applies_only_if_covered": True,
    }


def documents_for(event_type: str) -> list:
    return DOCUMENTS.get(event_type, DOCUMENTS["other"])


# ---------- tools that read

@tool
def search_policy(question: str, runtime: ToolRuntime) -> str:
    """Search the customer's selected policy for the clauses that apply to their incident.
    Call it for every claim question, once you know what happened. Returns the top 5 clauses
    (text, section, clause number, score), or not_stated=true if the policy does not cover the topic at all."""
    return json.dumps(rag.search_policy(_policy(runtime), question), ensure_ascii=False)


@tool
def get_excess(event_type: EventType, runtime: ToolRuntime) -> str:
    """Get the excess (AUD) and the excess clause number for the selected policy.
    Call it after search_policy, before answering, once the event type is known."""
    return json.dumps(excess_for(_policy(runtime), event_type), ensure_ascii=False)


@tool
def check_documents(event_type: EventType) -> str:
    """List the documents a claim of this event type needs. Call it when the customer asks what they need."""
    return json.dumps({"event_type": event_type, "documents_needed": documents_for(event_type)}, ensure_ascii=False)


# ---------- tool that makes a draft (structured output)

class FNOLDraft(BaseModel):
    status: str
    policy: str
    incident_date: str
    description: str
    damage: str
    outcome: Outcome
    clause: str
    excess: str
    documents_needed: list[str]
    contact_name: str
    declaration: str


@tool
def draft_fnol(incident_date: str, description: str, damage: str, outcome: Outcome, clause: str,
               event_type: EventType, runtime: ToolRuntime) -> str:
    """Make a First Notice of Loss (FNOL) DRAFT for the customer to review. It does not submit a claim.
    Call it only after you have given an outcome, and only when the customer asks for a claim draft.
    clause = the main clause number you cited, for example "4.2", or "Definitions" if you cited the Definitions."""
    policy_id = _policy(runtime)
    entry = rag.load_catalog()[policy_id]
    found = re.search(r"\d+\.\d+", clause or "")
    clause_id = found.group(0) if found else ""
    known = {c["clause_id"]: c for c in entry["clauses"]}
    if not clause_id and "definition" in (clause or "").lower():
        # the item is not the kind of property this policy insures (prompt v3): Definitions has no clause number
        if outcome != "Likely not covered":
            return json.dumps({"error": "Cite Definitions only with the outcome Likely not covered."})
        cited = f"{policy_id}, Definitions"
    elif clause_id in known:
        cited = f"{policy_id}, {known[clause_id]['section']}, Clause {clause_id} {known[clause_id]['title']}"
    else:
        return json.dumps({"error": f"Clause '{clause}' is not in {policy_id}. Cite a clause returned by search_policy."})

    excess = excess_for(policy_id, event_type)
    if outcome == "Likely covered":
        excess_text = f"{excess['excess_text']} (Clause {excess['clause']})"
    elif outcome == "Likely not covered":
        excess_text = "Not applicable (likely no cover)"
    else:
        excess_text = f"To be confirmed by the insurer; {excess['excess_text']} if covered (Clause {excess['clause']})"

    draft = FNOLDraft(
        status="DRAFT - not submitted",
        policy=f"{policy_id} {entry['policy_name']}",
        incident_date=incident_date.strip() or "Not given",
        description=description.strip(),
        damage=damage.strip(),
        outcome=outcome,
        clause=cited,
        excess=excess_text,
        documents_needed=documents_for(event_type),
        contact_name="",
        declaration="I have reviewed this draft. I understand this is a draft, not a submitted claim.",
    )
    return draft.model_dump_json()


TOOLS = [search_policy, get_excess, check_documents, draft_fnol]
