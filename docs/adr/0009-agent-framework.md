\# ADR-0009：Agent Framework 与执行编排技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot 需要支持多轮任务决策、工具调用、状态管理、异常处理、执行预算、人工审批及后续任务恢复能力。



系统需要在 LLM 自主决策与确定性程序控制之间建立明确边界，确保 Agent 的执行过程可测试、可观察及可终止。



\## Alternatives



1\. 完全自主实现 Agent Runtime。

2\. 使用 LangGraph StateGraph 进行执行编排。

3\. 使用 LangChain 高层 Agent 接口。

4\. 使用其他 Agent Framework。



\## Decision



\- 先自主实现最小 Agent Loop，作为执行机制学习和正确性对照基线。

\- V0.3 优先采用 LangGraph StateGraph 作为正式 Agent 编排候选方案。

\- 使用明确的 Agent State 表达执行状态。

\- 使用独立节点实现模型决策与工具执行。

\- 使用条件路由控制循环及终止。

\- 通过 Model Provider 和 Tool Registry 隔离底层依赖。

\- 通过确定性 Fake Model 支持离线单元测试。

\- 使用统一异常分类和执行预算控制模型及工具调用。

\- 框架执行步数限制不得替代业务预算。

\- 后续支持任务持久化、Checkpoint、Interrupt 和人工审批。

\- 记录 Trace ID、Span、状态变化、工具调用及执行结果。

\- V1.0 引入隔离环境中的 Coding Agent 执行闭环。

\- V3.0 根据实际评测收益决定是否引入 Multi-Agent。



\## Security



\- LLM 生成的工具请求必须经过运行时校验。

\- 工具只能从明确注册的允许列表中选择。

\- 参数校验、权限检查和执行预算由程序强制执行。

\- 初期仅支持只读工具。

\- 禁止模型直接执行未经授权的 Shell 命令。

\- 禁止模型自行扩大权限。

\- 工具输出作为不可信数据处理，不得改变安全策略。

\- 日志不得包含密钥及未授权源码。



\## Consequences



\### Advantages



\- 降低 Agent 业务逻辑与框架的耦合。

\- 支持执行状态及控制流测试。

\- 支持复杂任务分支与循环。

\- 支持后续人工审批及任务恢复。

\- 保留手写 Runtime 作为正确性和学习基线。



\### Disadvantages



\- 引入 LangGraph 会增加框架学习和维护成本。

\- 需要明确 State Schema、Reducer 及节点更新契约。

\- Checkpoint 和任务恢复需要考虑工具副作用及幂等性。

\- 框架无法替代业务层权限与预算控制。

\- 复杂图结构可能增加调试难度。



\## Validation



\- 完成自主 Agent Loop PoC。

\- 完成 Fake Model 多轮工具调用实验。

\- 验证异常处理和有限执行预算。

\- 验证重复调用 ID 拒绝机制。

\- 完成 LangGraph StateGraph 对照实验。

\- 验证两种实现的正常执行结果及异常终止行为。

\- 完成 Agent Runtime 单元测试。

\- 记录实验结果及已知限制。



正式 Agent Runtime 在 V0.3 详细设计及实现阶段完成。



\## References



\- https://docs.langchain.com/oss/python/langgraph/graph-api

\- https://docs.langchain.com/oss/python/langgraph/pregel

\- https://developers.openai.com/api/docs/guides/function-calling

\- ADR-0001：总体架构模式

- [ADR-0003：LLM Provider](0003-llm-provider.md)

\- ADR-0007：Hybrid Retrieval

\- ADR-0008：Code RAG

