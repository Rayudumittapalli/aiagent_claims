"""The ClaimCheck agent = LLM + 4 tools + prompt + memory + a limit on the loop (TrendyTech's pattern).

    build_agent()   makes the agent once
    run_turn()      sends one user message for one policy and returns the reply, the steps, tokens and cost
                    (the Streamlit app, the FastAPI /chat and the evals all use it)
"""

import csv
import json
import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import TypedDict

from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware, dynamic_prompt
from langgraph.checkpoint.memory import InMemorySaver

from api import config, rag
from api.prompts import PROMPTS, CURRENT
from api.tools import TOOLS

warnings.filterwarnings("ignore", message="Pydantic serializer warnings")   # hides a harmless warning


class Context(TypedDict):
    policy_id: str          # the policy the user chose in the app; the tools read it, the LLM cannot change it


class MissingKeyError(RuntimeError):
    pass


def make_llm():
    """The LLM, chosen in .env with LLM_PROVIDER (openai or groq)."""
    if config.LLM_PROVIDER == "openai":
        if not os.getenv("OPENAI_API_KEY"):
            raise MissingKeyError("OPENAI_API_KEY is not set. Copy .env.example to .env and add your key.")
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=config.OPENAI_MODEL, max_retries=8)
    if config.LLM_PROVIDER == "groq":
        if not os.getenv("GROQ_API_KEY"):
            raise MissingKeyError("GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")
        from langchain_groq import ChatGroq
        return ChatGroq(model=config.GROQ_MODEL, max_retries=8)
    raise ValueError(f"LLM_PROVIDER must be 'openai' or 'groq', not '{config.LLM_PROVIDER}'")


def model_name():
    return config.OPENAI_MODEL if config.LLM_PROVIDER == "openai" else config.GROQ_MODEL


def policy_facts(policy_id):
    """The selected policy's facts for prompts that have {policy} (v3): name, type, what it insures, Definitions."""
    scope = rag.policy_scope(policy_id)
    definitions = scope["definitions"] or ["(Definitions not found in the index: run python -m api.ingest)"]
    return "\n".join([
        f"Policy: {scope['policy_id']} {scope['policy_name']}",
        f"Type: {scope['type']}",
        f"It insures: {'; '.join(scope['cover_summary'])}",
        "Definitions (quote these exactly):",
        *(f"- {line}" for line in definitions),
    ])


def build_agent(version=CURRENT, model=None):
    """model=None uses the LLM from .env. Tests pass their own scripted model."""
    today = date.today().strftime("%d %B %Y")
    template = PROMPTS[version]
    middleware = [ToolCallLimitMiddleware(run_limit=10)]     # at most 10 tool calls per message
    system_prompt = None
    if "{policy}" in template:
        # v3: the prompt is filled in before every LLM call with the policy the user chose in the app
        @dynamic_prompt
        def with_selected_policy(request):
            return template.format(today=today, policy=policy_facts(request.runtime.context["policy_id"]))
        middleware.insert(0, with_selected_policy)
    else:
        system_prompt = template.format(today=today)
    return create_agent(
        model=model or make_llm(),
        tools=TOOLS,
        system_prompt=system_prompt,
        context_schema=Context,
        checkpointer=InMemorySaver(),                        # remembers the conversation (one thread per policy chat)
        middleware=middleware,
    )


# ======================================== one turn

@dataclass
class Turn:
    reply: str = ""
    steps: list = field(default_factory=list)          # (label, text) to show in the UI
    tools: list = field(default_factory=list)          # tool names, in order
    tool_results: list = field(default_factory=list)   # what each tool returned (text)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    fnol: dict | None = None                           # the FNOL draft, if draft_fnol ran this turn

    @property
    def tokens(self):
        return self.input_tokens + self.output_tokens

    @property
    def outcome(self):
        return parse_outcome(self.reply)


def text_of(message):
    """Message text, also when a provider returns a list of content blocks."""
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text")


def parse_outcome(reply):
    """The outcome on the 'Outcome:' line, or None. 'Likely not covered' is checked before 'Likely covered'."""
    line = re.search(r"Outcome:\s*\**\s*([^\n]+)", reply or "")
    if not line:
        return None
    for outcome in ("Likely not covered", "Needs human review", "Likely covered"):
        if outcome.lower() in line.group(1).lower():
            return outcome
    return None


def cost_of(input_tokens, output_tokens, model):
    prices = config.PRICES_PER_MILLION.get(model)
    if not prices:
        return None
    return round(input_tokens / 1e6 * prices[0] + output_tokens / 1e6 * prices[1], 6)


def log_cost(turn, policy_id, thread_id, model):
    config.COST_LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not config.COST_LOG.exists()
    with open(config.COST_LOG, "a", newline="") as file:
        writer = csv.writer(file)
        if new:
            writer.writerow(["time_utc", "provider", "model", "policy_id", "thread_id",
                             "input_tokens", "output_tokens", "total_tokens", "cost_usd", "tools"])
        writer.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), config.LLM_PROVIDER, model, policy_id,
                         thread_id, turn.input_tokens, turn.output_tokens, turn.tokens,
                         "unknown" if turn.cost_usd is None else turn.cost_usd, " -> ".join(turn.tools)])


def run_turn(agent, policy_id, message, thread_id, on_step=None, config_extra=None, log=True):
    """Sends one message. on_step(label, text) is called live for each step (the Streamlit app shows them)."""
    turn = Turn()
    run_config = {"configurable": {"thread_id": thread_id}}
    run_config.update(config_extra or {})

    def add_step(label, text):
        turn.steps.append((label, text))
        if on_step:
            on_step(label, text)

    # stream: get each step the moment it happens, not only the final answer
    for update in agent.stream({"messages": [("user", message)]}, run_config,
                               context={"policy_id": policy_id}, stream_mode="updates"):
        for node in update.values():
            for msg in (node or {}).get("messages", []):
                if msg.type == "ai":
                    usage = getattr(msg, "usage_metadata", None) or {}
                    turn.input_tokens += usage.get("input_tokens", 0)
                    turn.output_tokens += usage.get("output_tokens", 0)
                    thinking = msg.additional_kwargs.get("reasoning_content")
                    if thinking:
                        add_step("💭 thinks", thinking)
                    for call in msg.tool_calls:
                        turn.tools.append(call["name"])
                        add_step("🔧 tool", f"{call['name']}({json.dumps(call['args'], ensure_ascii=False)})")
                    if text_of(msg):
                        turn.reply = text_of(msg)          # the last thing the LLM says is the answer
                elif msg.type == "tool":
                    result = text_of(msg)
                    turn.tool_results.append(result)
                    add_step("📦 result", result)
                    if msg.name == "draft_fnol":
                        try:
                            draft = json.loads(result)
                            if "error" not in draft:
                                turn.fnol = draft
                        except json.JSONDecodeError:
                            pass

    model = model_name()
    turn.cost_usd = cost_of(turn.input_tokens, turn.output_tokens, model)
    if log:
        log_cost(turn, policy_id, thread_id, model)
    return turn
