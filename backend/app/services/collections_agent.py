import json
from typing import Any, Callable, TypedDict
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy.orm import Session

# Rule: All configuration must come from app.config.settings; never read os.environ directly.
from app.config import settings
from app.services.agent_tools import get_overdue_invoices

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

# Strictly read-only tool registry for the Collections Agent (zero write-capable tools).
TOOL_REGISTRY: dict[str, Callable[..., Any]] = {
    "get_overdue_invoices": get_overdue_invoices,
}


class CollectionsAgentState(TypedDict):
    """State passed through the Collections Agent LangGraph StateGraph."""

    employee_id: int
    role: str
    overdue_invoices: list[dict[str, Any]]
    analyses: list[dict[str, Any]]
    proposals: list[dict[str, Any]]


def build_default_llm() -> ChatGoogleGenerativeAI:
    """Create the Gemini LLM client configured from app.config.settings."""
    return ChatGoogleGenerativeAI(
        model=DEFAULT_GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0,
    )


def build_collections_agent_graph(db: Session, llm: Any | None = None):
    """Build and compile the Collections Agent StateGraph with interrupt()."""
    model = llm if llm is not None else build_default_llm()

    def find_overdue_node(state: CollectionsAgentState) -> dict[str, Any]:
        tool_fn = TOOL_REGISTRY["get_overdue_invoices"]
        invoices = tool_fn(
            db,
            employee_id=state["employee_id"],
            role=state["role"],
        )
        return {"overdue_invoices": invoices}

    def analyze_node(state: CollectionsAgentState) -> dict[str, Any]:
        analyses: list[dict[str, Any]] = []
        for inv in state.get("overdue_invoices", []):
            response = model.invoke(
                [
                    SystemMessage(
                        content="Analyze this overdue invoice concisely (1-2 sentences)."
                    ),
                    HumanMessage(content=json.dumps(inv)),
                ]
            )
            analyses.append({"invoice": inv, "analysis": str(response.content).strip()})
        return {"analyses": analyses}

    def draft_reminder_node(state: CollectionsAgentState) -> dict[str, Any]:
        proposals: list[dict[str, Any]] = []
        for item in state.get("analyses", []):
            inv = item["invoice"]
            response = model.invoke(
                [
                    SystemMessage(
                        content="Draft a polite, text-only payment reminder for this overdue invoice."
                    ),
                    HumanMessage(content=json.dumps(item)),
                ]
            )
            proposals.append(
                {
                    "invoice_id": inv["id"],
                    "client_id": inv["client_id"],
                    "subscription_id": inv["subscription_id"],
                    "period_start": inv["period_start"],
                    "period_end": inv["period_end"],
                    "total_amount": inv["total_amount"],
                    "analysis": item["analysis"],
                    "reminder_text": str(response.content).strip(),
                }
            )
        return {"proposals": proposals}

    def propose_approval_node(state: CollectionsAgentState) -> dict[str, Any]:
        # Pause execution for Finance/Admin approval; never send or write directly.
        interrupt(state.get("proposals", []))
        return {}

    graph = StateGraph(CollectionsAgentState)
    graph.add_node("find_overdue", find_overdue_node)
    graph.add_node("analyze", analyze_node)
    graph.add_node("draft_reminder", draft_reminder_node)
    graph.add_node("propose_approval", propose_approval_node)

    graph.add_edge(START, "find_overdue")
    graph.add_edge("find_overdue", "analyze")
    graph.add_edge("analyze", "draft_reminder")
    graph.add_edge("draft_reminder", "propose_approval")
    graph.add_edge("propose_approval", END)

    return graph.compile(checkpointer=MemorySaver())


def run_collections_review(
    db: Session,
    *,
    employee_id: int,
    role: str,
    llm: Any | None = None,
) -> list[dict[str, Any]]:
    """Run Collections Agent up to interrupt() and return per-invoice proposals."""
    compiled = build_collections_agent_graph(db, llm=llm)
    result = compiled.invoke(
        {
            "employee_id": employee_id,
            "role": role,
            "overdue_invoices": [],
            "analyses": [],
            "proposals": [],
        },
        config={"configurable": {"thread_id": str(uuid4())}},
    )
    interrupts = result.get("__interrupt__", [])
    if not interrupts:
        raise RuntimeError("Collections agent did not pause at interrupt().")
    return list(interrupts[0].value)
