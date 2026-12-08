\# ADR-0010：Context Engineering 与上下文管理技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot Coding Agent 在执行多轮检索、代码分析、工具调用及编译测试时，会产生不断增长的上下文信息。



系统需要在模型上下文窗口、Token 成本和任务执行质量之间建立平衡，同时保证关键证据保留、任务可恢复及敏感信息安全。



\## Alternatives



1\. 将全部历史状态直接传递给模型。

2\. 固定长度或固定轮数消息裁剪。

3\. 基于 Token Budget 和 Priority 的动态上下文构建。

4\. 基于摘要压缩和外部存储的上下文管理。

5\. 结合长期记忆的动态上下文管理。



\## Decision



\- 建立独立 Context Manager，隔离 Agent Runtime 与上下文组装逻辑。

\- 通过 TokenCounter 接口支持不同模型的 Token 统计策略。

\- 根据模型能力配置 Context Window、Output Reserve 和 Safety Margin。

\- V0.3 优先实现基于 Token Budget 和 Priority 的 Context Builder。

\- 优先保护必要系统指令、用户任务和必要工具协议。

\- 使用结构化 ContextItem 保存来源、类型及优先级。

\- 支持去重、筛选、整项裁剪及确定性组装。

\- 不修改原始 Agent State。

\- 必要内容无法满足预算时，明确失败，不静默截断。

\- 保留关键源码、错误日志和测试结果的原始引用。

\- 后续引入摘要压缩、Working Memory 和外部存储。

\- 按实际任务需求引入跨任务 Long-term Memory。

\- 分阶段实施 Embedding、Retrieval、Tool Result 及 Prompt Cache 优化。

\- 通过独立消融实验评估上下文策略带来的实际收益。



\## Security



\- 区分受控指令与不可信外部内容。

\- 禁止 RAG Evidence、Tool Output 和 Memory 自行改变权限。

\- 保留源码及工具结果的来源和版本信息。

\- 禁止将公司内部资料、API Key 或未授权数据发送到云端。

\- 缓存与记忆必须具备明确的隔离范围及失效策略。

\- Context Manager 不替代 Agent Harness 的权限控制。

\- 保证工具请求和工具响应的协议完整性。



\## Consequences



\### Advantages



\- 控制 Agent 上下文增长。

\- 减少无关信息及重复内容。

\- 支持长任务与多轮工具调用。

\- 提高上下文构建的可测试性和可观察性。

\- 为后续记忆、压缩和缓存功能提供统一接口。



\### Disadvantages



\- Token 估算可能与服务端实际统计存在差异。

\- 优先级策略可能裁剪有价值的证据。

\- 摘要压缩可能损失关键细节。

\- 需要维护来源、状态及记忆的一致性。

\- 上下文管理策略本身需要持续评估。



\## Observability



记录 trace\_id、span\_id、model\_id、context\_window、estimated\_input\_tokens、actual\_input\_tokens（可获得时）、reserved\_output\_tokens、selected\_count、dropped\_count、dropped\_reason、cached\_tokens（可获得时）、context\_build\_latency\_ms。



默认不记录完整敏感上下文。



\## Validation



\- 完成 Tokenizer 实验。

\- 完成 Context Builder 独立实现。

\- 验证 Token Budget 和必要内容保护。

\- 验证上下文去重及边界处理。

\- 验证输入状态不被修改。

\- 完成十五项上下文测试。

\- 完成上下文策略对照实验。

\- 记录 Token 消耗、关键证据保留率及失败案例。

\- 明确安全边界与模型 Token 估算限制。



正式 Context Manager 在 V0.3 详细设计与实现阶段完成。



\## References



\- https://github.com/openai/tiktoken

\- https://docs.langchain.com/oss/python/langgraph/add-memory

\- https://developers.openai.com/api/docs/guides/prompt-caching

- [ADR-0003：LLM Provider](0003-llm-provider.md)

\- ADR-0007：Hybrid Retrieval

\- ADR-0008：Code RAG

\- ADR-0009：Agent Framework

