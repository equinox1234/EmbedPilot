\# ADR-0005：Embedding 模型技术选型



\## Status



Proposed（待实验验证）



\## Date



2026-12-03



\## Context



EmbedPilot RAG Engine 需要将用户查询和文档 Chunk 转换为向量，并通过相似度计算实现语义检索。



系统需要支持中英文技术资料、模型替换、批量向量化、成本控制、检索评测及向量索引版本管理。



\## Alternatives



1\. 云端 Embedding API。

2\. 本地 BGE 等开源 Embedding 模型。

3\. 自行训练或微调 Embedding 模型。



\## Decision



\- V0.1 优先使用云端 Embedding API。

\- 通过 EmbeddingProvider Protocol 隔离具体供应商。

\- 分别提供 embed\_query 和 embed\_documents 接口。

\- 模型名称、服务地址及向量维度采用配置管理。

\- 优先支持批量文档向量化。

\- 使用自主实现的余弦相似度作为基础算法验证和精确检索基线。

\- 向量归一化策略根据模型及索引要求明确配置。

\- 保留模型版本、维度、归一化状态、Chunk ID 等索引元数据。

\- 后续引入本地 BGE 模型进行中英文检索对照实验。

\- 不在初期版本自行训练 Embedding 模型。



\## Consequences



\### Advantages



\- 降低本地计算资源和环境配置要求。

\- 加快基础 RAG 闭环实现。

\- 支持不同模型供应商替换。

\- 支持离线单元测试及真实 API 集成测试。

\- 为向量数据库选型提供统一接口。



\### Disadvantages



\- 云端服务存在网络延迟和调用成本。

\- 需要处理限流、超时和服务异常。

\- 不同模型的向量空间通常不兼容。

\- 模型变化可能需要重新向量化及构建索引。

\- 通用 Embedding 模型不一定适合所有专业协议和源码检索场景。



\## Security



\- 禁止将公司内部源码、密钥及未授权资料发送至云端 API。

\- API Key 通过环境变量管理。

\- 日志不得包含认证密钥。

\- 记录模型标识、调用耗时及可获取的 Token 使用情况。



\## Validation



\- 完成真实 Embedding API 调用。

\- 验证输出向量维度及批量输入输出对应关系。

\- 完成内积、模长、归一化及余弦相似度实现。

\- 完成零向量、维度不一致等边界测试。

\- 完成 Modbus RTU 小规模语义检索实验。

\- 记录 Recall@1、Recall@3、MRR 及实验配置。

\- 验证模型与索引元数据一致性。



正式 Embedding Adapter 在后续详细设计及实现阶段完成。



\## Related Requirements



\- FR-RAG-003

\- FR-RAG-004

\- FR-INF-002

\- FR-EVL-001

\- NFR-007

\- NFR-010



\## References



\- https://developers.openai.com/api/docs/guides/embeddings

\- https://huggingface.co/BAAI/bge-small-zh-v1.5

\- https://sbert.net/docs/sentence\_transformer/usage/semantic\_textual\_similarity.html

- [ADR-0003：LLM 接入层技术选型](0003-llm-provider.md)

\- ADR-0004：文档解析与切片技术选型



\## Revision History



| Version | Date | Changes |

|---|---|---|

| V1.0 | 2026-12-03 | 初始 Embedding 模型技术决策 |

