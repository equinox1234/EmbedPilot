\# ADR-0012：Observability 与链路追踪技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot Coding Agent 涉及文档检索、源码解析、模型调用、上下文构建、工具执行、权限校验以及后续隔离编译测试。



系统需要提供完整的执行追踪、结构化日志、性能指标、Token 统计和失败归因能力，以支持研发调试、性能优化、质量评测及任务审计。



\## Alternatives



1\. 使用普通文本日志记录执行过程。

2\. 完全自主实现可观测性系统。

3\. 直接依赖第三方 LLM 观测平台。

4\. 建立统一观测接口，结合 OpenTelemetry 及成熟观测平台。



\## Decision



采用方案四。



\- 从 V0.1 开始建立 Trace ID、Span 及结构化日志能力。

\- 使用自研最小 Tracer 作为技术学习与正确性验证基线。

\- 采用标准化 Trace ID、Span ID 及 Parent Span ID 表示调用关系。

\- 使用 ContextVar 管理 Python 执行上下文。

\- 使用单调时钟计算操作耗时。

\- 使用 UTC 时间戳记录执行时间。

\- 通过统一观测接口隔离业务模块与具体观测平台。

\- 使用 OpenTelemetry 作为正式标准化观测方案。

\- V1.0 根据实际需求评估 LangSmith 与 Langfuse，选择主要观测平台。

\- 记录模型调用次数、Token Usage、检索耗时、工具调用及任务状态。

\- 通过模型、检索、上下文、工具及测试等阶段进行失败归因。

\- 区分普通诊断日志与强制安全审计。

\- 不因普通观测组件异常掩盖原始业务异常。

\- 后续根据系统规模扩展指标采集、告警和分布式上下文传播。



\## Security



\- 默认禁止记录 API Key、认证信息及企业内部资料。

\- 默认不记录完整 Prompt、源码和敏感工具参数。

\- 对观测属性采用允许列表及必要的脱敏策略。

\- 外部观测平台仅接收经过授权的数据。

\- Trace ID 不包含用户身份、密钥或业务敏感信息。

\- 审计记录应具备明确的访问控制及保留策略。

\- 强制安全审计无法完成时，高风险操作应拒绝或暂停。



\## Metrics



\- Agent 任务数量、成功率及失败率。

\- Agent 端到端任务耗时。

\- LLM 请求次数及延迟。

\- 输入、输出及可获取的缓存 Token。

\- 检索与上下文构建耗时。

\- 工具调用次数、失败及权限拒绝数量。

\- Sandbox 编译测试耗时。

\- P50、P95、P99 延迟。

\- 任务成本及失败类型分布。



未知 Token 数量和成本应明确标记为未知，不得填充虚构数值。



\## Consequences



\### Advantages



\- 支持完整 Agent 执行过程分析。

\- 支持跨模块日志关联。

\- 支持性能瓶颈定位及失败归因。

\- 支持后续评测、消融实验和持续优化。

\- 降低对单一观测平台的依赖。



\### Disadvantages



\- 增加观测数据采集与存储开销。

\- 高并发场景需要额外考虑采样及异步导出。

\- 观测数据可能包含敏感信息，需要严格治理。

\- 不同平台及语义约定可能存在兼容性差异。



\## Validation



\- 完成自研 Tracer 和 Span PoC。

\- 验证父子 Span、生命周期及 ID 唯一性。

\- 验证上下文恢复和异步任务隔离。

\- 验证异常记录及异常传播。

\- 验证 JSON 结构化日志及敏感信息保护。

\- 完成基础 Metrics 统计。

\- 完成十八项自动化测试。

\- 完成 OpenTelemetry 本地导出对照实验。

\- 记录实际测试结果及实现限制。



本次 PoC 不代表分布式追踪、生产级审计持久化和外部观测平台已经完成。



\## References



\- https://opentelemetry.io/docs/concepts/signals/

\- https://opentelemetry.io/docs/concepts/context-propagation/

\- https://opentelemetry.io/docs/languages/python/instrumentation/

\- https://docs.python.org/3.13/library/contextvars.html

\- https://langfuse.com/docs/observability/get-started

\- https://www.langchain.com/langsmith/observability

\- ADR-0009：Agent Framework

\- ADR-0010：Context Engineering

\- ADR-0011：Agent Harness

