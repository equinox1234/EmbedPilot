\# ADR-0003：LLM 接入层技术选型



\## Status



Proposed（待技术验证）



\## Date



2026-12-03



\## Context



EmbedPilot 需要统一大语言模型访问接口，降低 Agent Core、RAG Engine 和 Coding Engine 对具体模型供应商的依赖。



系统需要支持模型替换、请求控制、异常分类、Token 统计、可观测性及独立单元测试。



\## Alternatives



1\. 业务模块直接调用模型供应商 SDK。

2\. 统一使用 LangChain 模型接口。

3\. 使用 LiteLLM 提供统一模型接入。

4\. 自定义 LLM Provider 接口，通过 Adapter 封装模型供应商 SDK。



\## Decision



初期采用方案四。



\- 使用 Python Protocol 定义 LLM Provider 接口。

\- 使用统一的请求、响应及 Token 统计数据结构。

\- 使用 Adapter 封装模型供应商 SDK。

\- 使用环境变量管理敏感配置。

\- 使用统一异常类型隔离供应商异常。

\- 使用 Fake Provider 和 Mock 支持离线测试。

\- V0.1 优先支持同步、非流式文本生成。

\- 为后续异步调用、Streaming、Tool Calling 和多模型路由保留扩展能力。

\- 将模型调用信息接入 Observability 模块。



\## Consequences



\### 优点



\- 降低业务模块与第三方 SDK 的耦合。

\- 支持模型供应商替换。

\- 支持独立测试。

\- 请求控制和异常处理更加明确。

\- 有利于理解模型 API 底层运行机制。



\### 缺点



\- 需要自行维护统一接口及适配逻辑。

\- 不同供应商的高级能力可能无法完全统一。

\- 后续需要处理 SDK 升级和接口兼容性。

\- 需要避免重复实现成熟框架已有的非核心能力。



\## Validation



\- 完成原生 SDK 调用实验。

\- 验证 Python 3.13 依赖兼容性。

\- 验证模型响应及 Token 使用信息。

\- 验证 API Key 安全管理。

\- 完成 LLM Provider 接口设计评审。

\- 明确异常分类及测试验收标准。



正式业务代码及单元测试在后续详细设计和实现阶段完成。



\## Related Requirements



\- FR-INF-001

\- FR-INF-002

\- FR-OBS-006

\- FR-AGT-006

\- NFR-007

\- NFR-009



\## References



\- https://github.com/openai/openai-python

\- https://docs.python.org/3.13/library/typing.html



\## Revision History



| Version | Date | Changes |

|---|---|---|

| V1.0 | 2026-12-03 | 初始 LLM 接入层技术决策 |

