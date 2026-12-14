"""Shared state passed between steps."""
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Intent:
    mode: str = "find_and_outreach"      # find_and_outreach | find_only | explain
    product: str = "personal_loan"
    city: str | None = None
    top_n: int = 5
    language: str | None = None          # None = use each customer's preferred language
    customer_ids: list[str] = field(default_factory=list)
    source: str = "rules"                # rules | llm


@dataclass
class Step:
    name: str
    tool: str
    inputs: dict[str, Any]               # literals, or "$key" to pull from state.data
    output_key: str
    critical: bool = True                # stop the run if this fails
    why: str = ""


@dataclass
class AgentState:
    request: str
    intent: Intent = field(default_factory=Intent)
    plan: list[Step] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    trace: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
