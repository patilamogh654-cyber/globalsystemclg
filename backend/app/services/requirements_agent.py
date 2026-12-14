from difflib import SequenceMatcher
import json
from typing import Any, TypedDict
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy.orm import Session

# Rule: All configuration must come from app.config.settings; never read os.environ directly.
from app.config import settings
from app.services.agent_tools import get_requirements

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
MAX_REVISION_LOOPS = 2


class RequirementsAgentState(TypedDict):
    """State passed through the Requirements Agent LangGraph StateGraph."""

    project_id: int
    prompt: str
    employee_id: int
    role: str
    title: str
    description: str
    duplicate_flag: bool
    similar_titles: list[str]
    critique_notes: str
    needs_revision: bool
    loops: int
    proposed_data: dict[str, Any]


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


def _titles_are_similar(candidate: str, existing: str) -> bool:
    """Return True if candidate title is similar to an existing title."""
    a = candidate.strip().lower()
    b = existing.strip().lower()
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    if SequenceMatcher(None, a, b).ratio() >= 0.65:
        return True
    words_a = {w for w in a.split() if len(w) > 2}
    words_b = {w for w in b.split() if len(w) > 2}
    if words_a and words_b:
        overlap = len(words_a & words_b) / min(len(words_a), len(words_b))
        if overlap >= 0.6:
            return True
    return False


def build_requirements_agent_graph(db: Session, llm: Any | None = None):
    """Build and compile the Requirements Agent StateGraph with interrupt()."""
    model = llm if llm is not None else build_default_llm()

    def draft_node(state: RequirementsAgentState) -> dict[str, Any]:
        system_prompt = (
            "You convert plain English into a structured software requirement. "
            'Respond ONLY with JSON: {"title": "...", "description": "..."}.'
        )
        response = model.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=state["prompt"]),
            ]
        )
        parsed = _extract_json(str(response.content))
        return {
            "title": str(parsed.get("title", "")).strip(),
            "description": str(parsed.get("description", "")).strip(),
            "loops": 0,
        }

    def check_duplicates_node(state: RequirementsAgentState) -> dict[str, Any]:
        existing = get_requirements(
            db,
            state["project_id"],
            employee_id=state["employee_id"],
            role=state["role"],
        )
        similar = [
            req["title"]
            for req in existing
            if _titles_are_similar(state["title"], req["title"])
        ]
        return {
            "duplicate_flag": len(similar) > 0,
            "similar_titles": similar,
        }

    def critique_node(state: RequirementsAgentState) -> dict[str, Any]:
        if state.get("loops", 0) >= MAX_REVISION_LOOPS:
            return {"needs_revision": False}

        system_prompt = (
            "Critique this requirement draft for clarity and completeness. "
            'Respond ONLY with JSON: {"needs_revision": true/false, "critique_notes": "..."}.'
        )
        response = model.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(
                    content=json.dumps(
                        {
                            "title": state["title"],
                            "description": state["description"],
                            "duplicate_flag": state["duplicate_flag"],
                            "similar_titles": state["similar_titles"],
                        }
                    )
                ),
            ]
        )
        parsed = _extract_json(str(response.content))
        return {
            "needs_revision": bool(parsed.get("needs_revision", False)),
            "critique_notes": str(parsed.get("critique_notes", "")),
        }

    def route_after_critique(state: RequirementsAgentState) -> str:
        if state.get("needs_revision") and state.get("loops", 0) < MAX_REVISION_LOOPS:
            return "revise"
        return "propose_approval"

    def revise_node(state: RequirementsAgentState) -> dict[str, Any]:
        system_prompt = (
            "Revise the requirement draft based on critique_notes. "
            'Respond ONLY with JSON: {"title": "...", "description": "..."}.'
        )
        response = model.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(
                    content=json.dumps(
                        {
                            "title": state["title"],
                            "description": state["description"],
                            "critique_notes": state["critique_notes"],
                        }
                    )
                ),
            ]
        )
        parsed = _extract_json(str(response.content))
        return {
            "title": str(parsed.get("title", state["title"])).strip(),
            "description": str(parsed.get("description", state["description"])).strip(),
            "loops": state.get("loops", 0) + 1,
        }

    def propose_approval_node(state: RequirementsAgentState) -> dict[str, Any]:
        proposal = {
            "project_id": state["project_id"],
            "title": state["title"],
            "description": state["description"],
            "duplicate_flag": state["duplicate_flag"],
            "similar_titles": state["similar_titles"],
            "proposed_by": state["employee_id"],
            "loops": state.get("loops", 0),
        }
        # Pause execution for human approval instead of writing Requirement directly.
        interrupt(proposal)
        return {"proposed_data": proposal}

    graph = StateGraph(RequirementsAgentState)
    graph.add_node("draft", draft_node)
    graph.add_node("check_duplicates", check_duplicates_node)
    graph.add_node("critique", critique_node)
    graph.add_node("revise", revise_node)
    graph.add_node("propose_approval", propose_approval_node)

    graph.add_edge(START, "draft")
    graph.add_edge("draft", "check_duplicates")
    graph.add_edge("check_duplicates", "critique")
    graph.add_conditional_edges(
        "critique",
        route_after_critique,
        {"revise": "revise", "propose_approval": "propose_approval"},
    )
    graph.add_edge("revise", "check_duplicates")
    graph.add_edge("propose_approval", END)

    return graph.compile(checkpointer=MemorySaver())


def run_requirements_propose(
    db: Session,
    project_id: int,
    prompt: str,
    *,
    employee_id: int,
    role: str,
    llm: Any | None = None,
) -> dict[str, Any]:
    """Run the Requirements Agent up to interrupt() and return proposed_data."""
    compiled = build_requirements_agent_graph(db, llm=llm)
    result = compiled.invoke(
        {
            "project_id": project_id,
            "prompt": prompt,
            "employee_id": employee_id,
            "role": role,
            "title": "",
            "description": "",
            "duplicate_flag": False,
            "similar_titles": [],
            "critique_notes": "",
            "needs_revision": False,
            "loops": 0,
            "proposed_data": {},
        },
        config={"configurable": {"thread_id": str(uuid4())}},
    )
    interrupts = result.get("__interrupt__", [])
    if not interrupts:
        raise RuntimeError("Requirements agent did not pause at interrupt().")
    return dict(interrupts[0].value)
