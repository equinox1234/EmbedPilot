"""Offline single-agent planning, tool feedback and task memory."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
import json
import re

from embedpilot.agent_tools import ToolRegistry
from embedpilot.config import Budget
from embedpilot.errors import RagError
from embedpilot.tracing import Tracer


_CODE = re.compile(r"源码|源代码|函数|代码|波特率|\b(?:function|source code|baud|retry)\b", re.I)
_LOG = re.compile(r"日志|报错|\b(?:log|logs|error log)\b", re.I)
_WRITE = re.compile(r"修复|修改|改写|删除|编译|执行代码|\b(?:fix|patch|rewrite|delete|compile|edit)\b", re.I)
_DOCUMENT = re.compile(r"资料|文档|\b(?:document|documentation|manual)\b", re.I)
_FOLLOW_UP = re.compile(r"它|刚才|上一个|哪里|\b(?:it|that|previous|again)\b", re.I)
_CONTEXT_LIMIT = 4096


class Stage(StrEnum):
    PLANNING = "planning"
    TOOLS = "tools"
    ANSWERING = "answering"
    DONE = "done"


_TRANSITIONS = {
    Stage.PLANNING: {Stage.TOOLS, Stage.ANSWERING},
    Stage.TOOLS: {Stage.ANSWERING},
    Stage.ANSWERING: {Stage.DONE},
    Stage.DONE: set(),
}


@dataclass(frozen=True)
class PlannedCall:
    tool: str
    arguments: dict


@dataclass
class TaskMemory:
    task: str = ""
    question: str = ""
    turns: int = 0
    summary: dict[str, int] = field(default_factory=dict)

    def remember(self, task: str, question: str, status: str) -> None:
        self.task, self.question = task, question
        self.turns += 1
        self.summary[status] = self.summary.get(status, 0) + 1


@dataclass
class AgentState:
    stage: Stage = Stage.PLANNING
    transitions: list[str] = field(default_factory=lambda: [Stage.PLANNING.value])

    def advance(self, stage: Stage) -> None:
        if stage not in _TRANSITIONS[self.stage]:
            raise RagError("invalid_agent_transition", 1)
        self.stage = stage
        self.transitions.append(stage.value)


def _bytes(value) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _context(question: str, memory: TaskMemory, evidence: list[dict], tool_calls: list[str]) -> dict:
    context = {"question": question, "history": memory.summary.copy(), "used_tools": tool_calls, "evidence": []}
    for item in evidence:
        if _bytes({**context, "evidence": [*context["evidence"], item]}) <= _CONTEXT_LIMIT:
            context["evidence"].append(item)
    return context


class OfflinePlanner:
    name = "offline-rule-planner-v1"

    def plan(self, question: str, memory: TaskMemory) -> tuple[str, tuple[PlannedCall, ...]]:
        if _WRITE.search(question):
            return "repair", ()
        code, logs = bool(_CODE.search(question)), bool(_LOG.search(question))
        document = bool(_DOCUMENT.search(question))
        if document and not logs:
            return "qa", (PlannedCall("document-ask", {"query": question}),)
        effective = question
        if not code and not logs and memory.task in {"source", "logs", "diagnostic"} and _FOLLOW_UP.search(question):
            # Route short follow-ups using the last task question without retaining full history.
            code = memory.task in {"source", "diagnostic"}
            logs = memory.task in {"logs", "diagnostic"}
            combined = f"{memory.question} {question}"
            if len(combined.encode()) <= 1024:
                effective = combined
        steps = []
        if code:
            steps.append(PlannedCall("code-search", {"query": effective}))
        if logs:
            steps.append(PlannedCall("log-inspect", {"query": effective}))
        task = "diagnostic" if code and logs else "source" if code else "logs" if logs else "qa"
        return task, tuple(steps)

    def answer(self, task: str, context: dict) -> tuple[str, str]:
        if task == "repair":
            return "read_only", "当前 Agent 可以查源码和日志。请提供要定位的函数或日志。"
        if task == "qa" and not context["used_tools"]:
            return "clarification", "请告诉我你想查哪个 C 函数或哪份故障日志。"
        evidence = context["evidence"]
        if not evidence:
            return "insufficient_evidence", "在指定资料里没有找到可引用的源码或日志。"
        summaries = []
        for item in evidence:
            if item["kind"] == "document":
                summaries.append(f'{item["answer"]}（{item["path"]}）')
            elif item["kind"] == "code":
                summaries.append(f'找到 {item["name"]}，位于 {item["path"]} 第 {item["start_line"]}–{item["end_line"]} 行。')
            else:
                summaries.append(f'{item["path"]} 第 {item["line"]} 行记录了 {item["level"]}。')
        return "answered", "\n".join(summaries)


@dataclass
class AgentExecution:
    question: str
    tools: ToolRegistry
    budget: Budget
    tracer: Tracer
    memory: TaskMemory
    planner: OfflinePlanner
    state: AgentState = field(default_factory=AgentState)
    task: str = ""
    steps: tuple[PlannedCall, ...] = ()
    tool_calls: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)

    def plan(self) -> bool:
        route = {"model": self.planner.name, "cost": None, "token_estimate": _bytes(self.question)}
        with self.tracer.span("agent_route", agent=route):
            self.task, self.steps = self.planner.plan(self.question, self.memory)
            route["task"] = self.task
        return bool(self.steps)

    def execute_tools(self) -> None:
        self.state.advance(Stage.TOOLS)
        if len(self.steps) > 2:
            raise RagError("agent_tool_budget", 4)
        for step in self.steps:
            with self.tracer.span("agent_tool_call", agent={"tool": step.tool}):
                self.evidence.extend(
                    self.tools.execute(step.tool, step.arguments, self.budget, self.tracer)
                )
            self.tool_calls.append(step.tool)

    def finalize(self) -> dict:
        self.state.advance(Stage.ANSWERING)
        context = _context(self.question, self.memory, self.evidence, self.tool_calls)
        estimate = _bytes(context)
        details = {"model": self.planner.name, "token_estimate": estimate, "cost": None}
        with self.tracer.span("agent_answer", agent=details):
            status, answer = self.planner.answer(self.task, context)
        self.state.advance(Stage.DONE)
        # Keep the prior original task question across short follow-ups.
        follow_up = bool(_FOLLOW_UP.search(self.question)) and not (
            _CODE.search(self.question) or _LOG.search(self.question)
        )
        remembered = self.memory.question if follow_up and self.task == self.memory.task else self.question
        self.memory.remember(self.task, remembered, status)
        return {
            "status": status, "answer": answer, "task": self.task, "state": self.state.stage.value,
            "transitions": self.state.transitions, "tool_calls": self.tool_calls,
            "plan": [asdict(step) for step in self.steps], "citations": context["evidence"],
            "context_bytes": estimate, "turn": self.memory.turns, "trace_id": self.tracer.trace_id,
        }


def run_agent(
    question: str, tools: ToolRegistry, budget: Budget, tracer: Tracer,
    memory: TaskMemory | None = None, planner: OfflinePlanner | None = None,
    *, runtime: str = "handwritten",
) -> dict:
    execution = AgentExecution(
        question, tools, budget, tracer,
        memory if memory is not None else TaskMemory(),
        planner if planner is not None else OfflinePlanner(),
    )
    if runtime == "handwritten":
        if execution.plan():
            execution.execute_tools()
        return execution.finalize()
    if runtime == "langgraph":
        try:
            from embedpilot.agent_graph import run_graph
        except ModuleNotFoundError as error:
            if error.name not in {"langgraph", "langsmith"}:
                raise
            raise RagError("agent_graph_extra_required", 2) from None
        return run_graph(execution)
    raise RagError("invalid_agent_runtime", 2)
