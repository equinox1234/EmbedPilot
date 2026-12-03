\# ADR-0011：Agent Harness 与安全执行机制技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot Coding Agent 需要访问技术文档和源码，调用研发工具，生成补丁，并在后续版本中执行隔离编译及测试。



LLM 生成的工具请求可能存在错误参数、重复调用、权限越界、上下文污染及不受控制的执行行为。



系统需要建立独立于模型决策的安全执行机制。



\## Alternatives



1\. Agent Runtime 直接执行工具。

2\. 依赖第三方 Agent Framework 默认工具执行机制。

3\. 建立独立 Agent Harness，统一管理工具、安全策略和执行生命周期。



\## Decision



采用方案三。



\- 使用统一 Tool Registry 管理内部工具。

\- 使用 ToolSpec 描述工具能力、参数约束及副作用类型。

\- 使用独立 Policy Engine 管理工具授权。

\- 遵循 SRS 中 READ\_ONLY、AUTO\_FIX、REVIEW 三种执行模式。

\- 默认拒绝未知工具及超出授权范围的操作。

\- 所有工具请求必须进行参数及资源范围校验。

\- 模型不得自行修改执行权限。

\- 通过 Approval Manager 支持人工审批。

\- 审批绑定任务、工具、参数、资源版本及有效期。

\- 使用 Execution Manager 管理工具预算、异常和执行生命周期。

\- 使用任务标识及工具调用标识管理重复执行。

\- 禁止对结果不确定的副作用操作进行无条件重试。

\- 初期使用内部工具注册机制。

\- 后续通过 MCP Adapter 接入外部工具。

\- 通过 Skills 扩展领域知识及任务流程。

\- MCP 工具与 Skills 脚本均受统一安全策略约束。

\- V1.0 引入真实隔离编译测试环境，优先评估 Docker。

\- 真实文件修改、命令执行和补丁发布必须遵循独立授权边界。

\- 使用统一审计记录支持故障分析和任务追溯。



\## Security



\- 最小权限与默认拒绝。

\- 禁止读取及上传密钥、公司资料和无授权数据。

\- 禁止未经授权的任意 Shell 执行。

\- 限制文件系统访问范围。

\- 禁止模型自行提升权限。

\- 将 RAG 文档、源码注释和工具输出作为不可信数据。

\- 对敏感操作执行人工审批。

\- 审批后、实际执行前重新检查权限及资源状态。

\- 对隔离执行环境限制 CPU、内存、磁盘、进程和网络资源。

\- 不向隔离环境暴露宿主机敏感配置。



\## Consequences



\### Advantages



\- 降低 Agent Runtime 与工具执行实现之间的耦合。

\- 强化执行安全与可控性。

\- 支持独立权限测试。

\- 支持内部工具、MCP 和 Skills 的统一管理。

\- 为人工审批和任务恢复提供基础。

\- 支持工具执行审计及异常追踪。



\### Disadvantages



\- 增加工具注册及策略管理成本。

\- 审批和执行校验可能增加延迟。

\- 持久化及并发环境下的幂等控制需要额外设计。

\- Sandbox 需要独立资源和运维管理。

\- 无法仅依赖 Prompt 或模型输出保证执行安全。



\## Observability



记录以下审计信息：



\- trace\_id

\- task\_id

\- call\_id

\- tool\_name

\- execution\_mode

\- policy\_decision

\- denial\_reason

\- approval\_id

\- execution\_status

\- duration\_ms

\- retry\_count

\- error\_type



默认不记录密钥和完整敏感参数。



\## Validation



\- 完成 Tool Registry、Policy Engine 和 Tool Executor PoC。

\- 验证三种执行权限模式。

\- 验证参数、审批和执行预算控制。

\- 验证重复调用及异常处理。

\- 使用 Mock 验证被拒绝的工具未实际执行。

\- 验证审批内容冲突及审批过期。

\- 验证上下文中的不可信指令无法提升权限。

\- 完成十八项安全执行测试。

\- 记录实际测试结果及已知限制。



本次 PoC 仅使用模拟工具，不代表真实 Sandbox、跨进程恢复或生产安全能力已经完成。



\## References



\- https://modelcontextprotocol.io/

\- https://agentskills.io/specification

\- https://docs.langchain.com/oss/python/langgraph/interrupts

\- https://docs.docker.com/engine/security/

\- ADR-0001：总体架构模式

\- ADR-0009：Agent Framework

\- ADR-0010：Context Engineering

