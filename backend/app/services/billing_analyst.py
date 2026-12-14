import json
from typing import Any, Callable, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

# Rule: All configuration must come from app.config.settings; never read os.environ directly.
from app.config import settings
from app.services.agent_tools import (
    compare_months,
    get_invoices,
    get_usage_by_month,
)

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
MAX_LOOPS = 5

# Strictly read-only tool registry for the Billing Analyst agent.
TOOL_REGISTRY: dict[str, Callable[..., Any]] = {
    "get_usage_by_month": get_usage_by_month,
    "get_invoices": get_invoices,
    "compare_months": compare_months,
}


class BillingAnalystState(TypedDict):
    """State passed through the Billing Analyst LangGraph StateGraph."""

    question: str
    employee_id: int
    role: str
    plan_steps: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    loops: int
    enough_data: bool
    answer: str


def build_default_llm() -> ChatGoogleGenerativeAI:
    """Create the Gemini LLM client configured from app.config.settings."""
    return ChatGoogleGenerativeAI(
        model=DEFAULT_GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0,
    )


def _extract_json(text: str) -> dict[str, Any]:
    """Parse JSON from an LLM response, stripping optional markdown fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(
            line for line in lines if not line.strip().startswith("```")
        ).strip()
    return json.loads(cleaned)


def build_billing_analyst_graph(db: Session, llm: Any | None = None):
    """Build and compile the Billing Analyst StateGraph."""
    model = llm if llm is not None else build_default_llm()

    def plan_node(state: BillingAnalystState) -> dict[str, Any]:
        system_prompt = (
            "You are a read-only Billing Analyst planner. Available tools: "
            "get_usage_by_month(client_id, month), get_invoices(client_id), "
            "compare_months(client_id, month_a, month_b). "
            'Respond ONLY with JSON: {"tool_calls": [{"tool": "...", "args": {...}}]}.'
        )
        response = model.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=state["question"]),
            ]
        )
        parsed = _extract_json(str(response.content))
        return {
            "plan_steps": parsed.get("tool_calls", []),
            "tool_results": [],
            "loops": 0,
            "enough_data": False,
        }

    def call_tools_node(state: BillingAnalystState) -> dict[str, Any]:
        results = list(state.get("tool_results", []))
        for step in state.get("plan_steps", []):
            tool_name = step.get("tool")
            args = dict(step.get("args", {}))
            # Never trust employee_id/role from model output; always use server state.
            args.pop("employee_id", None)
            args.pop("role", None)

            tool_fn = TOOL_REGISTRY.get(str(tool_name))
            if tool_fn is None:
                results.append(
                    {"tool": tool_name, "error": f"Unknown tool: {tool_name}"}
                )
                continue

            try:
                output = tool_fn(
                    db,
                    **args,
                    employee_id=state["employee_id"],
                    role=state["role"],
                )
                results.append({"tool": tool_name, "args": args, "output": output})
            except Exception as exc:
                results.append({"tool": tool_name, "args": args, "error": str(exc)})

        return {
            "tool_results": results,
            "loops": state.get("loops", 0) + 1,
        }

    def reflect_node(state: BillingAnalystState) -> dict[str, Any]:
        if state.get("loops", 0) >= MAX_LOOPS:
            return {"enough_data": True}

        system_prompt = (
            "Decide if the gathered tool_results are enough to answer the question. "
            'Respond ONLY with JSON: {"enough_data": true/false, "next_tool_calls": [...]}.'
        )
        response = model.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(
                    content=json.dumps(
                        {
                            "question": state["question"],
                            "tool_results": state.get("tool_results", []),
                        }
                    )
                ),
            ]
        )
        parsed = _extract_json(str(response.content))
        enough = bool(parsed.get("enough_data", True))
        next_calls = parsed.get("next_tool_calls", state.get("plan_steps", []))
        return {
            "enough_data": enough,
            "plan_steps": next_calls if not enough else state.get("plan_steps", []),
        }

    def route_after_reflect(state: BillingAnalystState) -> str:
        if state.get("enough_data") or state.get("loops", 0) >= MAX_LOOPS:
            return "answer"
        return "call_tools"

    def answer_node(state: BillingAnalystState) -> dict[str, Any]:
        system_prompt = (
            "You are a concise Billing Analyst. Answer the user's question using ONLY "
            "the provided tool_results."
        )
        response = model.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(
                    content=json.dumps(
                        {
                            "question": state["question"],
                            "tool_results": state.get("tool_results", []),
                        }
                    )
                ),
            ]
        )
        return {"answer": str(response.content)}

    graph = StateGraph(BillingAnalystState)
    graph.add_node("plan", plan_node)
    graph.add_node("call_tools", call_tools_node)
    graph.add_node("reflect", reflect_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "plan")
    graph.add_edge("plan", "call_tools")
    graph.add_edge("call_tools", "reflect")
    graph.add_conditional_edges(
        "reflect",
        route_after_reflect,
        {"call_tools": "call_tools", "answer": "answer"},
    )
    graph.add_edge("answer", END)
    return graph.compile()


def run_billing_analyst(
    db: Session,
    question: str,
    *,
    employee_id: int,
    role: str,
    llm: Any | None = None,
) -> dict[str, Any]:
    """Execute the Billing Analyst graph with server-supplied identity."""
    compiled = build_billing_analyst_graph(db, llm=llm)
    final_state = compiled.invoke(
        {
            "question": question,
            "employee_id": employee_id,
            "role": role,
            "plan_steps": [],
            "tool_results": [],
            "loops": 0,
            "enough_data": False,
            "answer": "",
        }
    )
    tools_called = [
        str(entry["tool"])
        for entry in final_state.get("tool_results", [])
        if "tool" in entry
    ]
    return {
        "answer": final_state["answer"],
        "loops": final_state["loops"],
        "tools_called": tools_called,
        "tool_results": final_state.get("tool_results", []),
    }
