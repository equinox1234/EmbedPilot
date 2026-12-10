"""Optional LangGraph runner for parity tests with the handwritten runtime."""

from functools import lru_cache
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from embedpilot.agent import AgentExecution


class GraphState(TypedDict, total=False):
    needs_tools: bool
    result: dict


def plan_node(state: GraphState, runtime: Runtime[AgentExecution]) -> GraphState:
    return {"needs_tools": runtime.context.plan()}


def tool_node(state: GraphState, runtime: Runtime[AgentExecution]) -> GraphState:
    runtime.context.execute_tools()
    return {}


def answer_node(state: GraphState, runtime: Runtime[AgentExecution]) -> GraphState:
    return {"result": runtime.context.finalize()}


def after_plan(state: GraphState) -> str:
    return "tools" if state["needs_tools"] else "answer"


@lru_cache(maxsize=1)
def _graph():
    graph = StateGraph(GraphState, context_schema=AgentExecution)
    graph.add_node("plan", plan_node)
    graph.add_node("tools", tool_node)
    graph.add_node("answer", answer_node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", after_plan, {"tools": "tools", "answer": "answer"})
    graph.add_edge("tools", "answer")
    graph.add_edge("answer", END)
    return graph.compile()


def run_graph(execution: AgentExecution) -> dict:
    with tracing_context(enabled=False):
        return _graph().invoke(
            {"needs_tools": False}, {"recursion_limit": 8}, context=execution
        )["result"]
