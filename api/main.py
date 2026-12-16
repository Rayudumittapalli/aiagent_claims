"""ClaimCheck API.   Run:  uvicorn api.main:app --reload   (run `python -m api.ingest` once first)

    GET  /health     is the API up
    GET  /policies   the 5 policies (for the policy dropdown)
    POST /chat       one message about a claim, for one policy -> reply, outcome, clauses, excess, FNOL draft, cost
"""

import re
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from api import rag
from api.agent import MissingKeyError, build_agent, run_turn

app = FastAPI(title="ClaimCheck", version="0.1.0")
_agent = None


def get_agent():
    """Builds the agent on the first /chat call, so /health and /policies work without an LLM key."""
    global _agent
    if _agent is None:
        try:
            _agent = build_agent()
        except MissingKeyError as error:
            raise HTTPException(status_code=503, detail=str(error))
    return _agent


class ChatRequest(BaseModel):
    policy_id: str = Field(examples=["P1"])
    message: str = Field(min_length=1, examples=["My car was hit in a car park, rear bumper cracked"])
    session_id: str | None = Field(default=None, description="Send back the session_id you got, to continue a chat")


class ChatResponse(BaseModel):
    session_id: str
    policy_id: str
    reply: str
    outcome: str | None
    clauses_cited: list[str]
    tools_called: list[str]
    fnol_draft: dict | None
    input_tokens: int
    output_tokens: int
    cost_usd: float | None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/policies")
def policies():
    try:
        catalog = rag.load_catalog()
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error))
    return [{key: p[key] for key in ("policy_id", "policy_name", "type", "standard_excess", "cover_summary")}
            for p in catalog.values()]


def cited(reply):
    """Clause numbers in the reply, plus "Definitions" when the reply cites the Definitions (prompt v3)."""
    found = sorted(set(re.findall(r"[Cc]lause\s+(\d+\.\d+)", reply)))
    if re.search(r"Clause cited:[^\n]*\bDefinitions\b", reply):
        found.append("Definitions")
    return found


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, agent=Depends(get_agent)):
    try:
        catalog = rag.load_catalog()
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error))
    if request.policy_id not in catalog:
        raise HTTPException(status_code=404, detail=f"Unknown policy '{request.policy_id}'. Choose one of {sorted(catalog)}.")

    session_id = request.session_id or str(uuid4())
    # one memory per session AND policy: switching policy starts a fresh conversation
    turn = run_turn(agent, request.policy_id, request.message, thread_id=f"{request.policy_id}-{session_id}")
    return ChatResponse(
        session_id=session_id,
        policy_id=request.policy_id,
        reply=turn.reply,
        outcome=turn.outcome,
        clauses_cited=cited(turn.reply),
        tools_called=turn.tools,
        fnol_draft=turn.fnol,
        input_tokens=turn.input_tokens,
        output_tokens=turn.output_tokens,
        cost_usd=turn.cost_usd,
    )
