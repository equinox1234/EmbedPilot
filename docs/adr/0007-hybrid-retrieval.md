\# ADR-0007：高级检索与混合检索技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot 面向软件研发及 Coding Agent 场景，需要同时处理自然语言语义、源码符号、函数名称、错误码、协议字段及技术术语。



单一向量检索可能无法稳定召回精确关键词，单一关键词检索则难以处理同义表达和跨语言语义查询。



系统需要支持多路召回、排名融合、候选重排序及检索质量评估。



\## Alternatives



1\. 仅使用 Dense Retrieval。

2\. 仅使用 BM25 Sparse Retrieval。

3\. 基于归一化分数的加权融合。

4\. 基于 Reciprocal Rank Fusion 的混合检索。

5\. 混合检索结合 Cross-Encoder Rerank。



\## Decision



\- V0.1 保留 FAISS 精确向量检索基线。

\- V0.2 引入 BM25 + Dense Retrieval 混合检索。

\- 自主实现 BM25 PoC，用于算法学习和正确性验证。

\- 初始 BM25 参数为 k1=1.2、b=0.75。

\- 保留函数名、错误码和源码标识符等领域词项。

\- 使用统一 Chunk ID 进行多路召回结果关联。

\- 初期采用 RRF 作为排名融合候选默认策略。

\- RRF rank\_constant 初始设置为 60。

\- 支持配置各路召回深度及最终 Top-K。

\- 保留各路原始评分、原始排名和融合分数。

\- 通过独立 Reranker 接口支持后续 Cross-Encoder。

\- 是否启用 Rerank 由实际质量、延迟及成本评测决定。

\- 保留纯 Dense、纯 BM25 作为消融实验基线。

\- 暂不引入 Elasticsearch 等独立检索服务。



\## Consequences



\### Advantages



\- 同时支持语义检索及关键词检索。

\- 改善专业术语与源码符号的候选召回能力。

\- RRF 不要求不同检索器具有相同评分尺度。

\- 支持独立检索器替换及消融实验。

\- 保持初期模块化单体部署方式。



\### Disadvantages



\- 多路检索增加计算和维护成本。

\- RRF 无法直接利用原始分数的置信差异。

\- BM25 对分词及预处理策略敏感。

\- Rerank 可能增加推理延迟。

\- 候选召回不足时，重排序无法补回缺失文档。



\## Observability



记录以下检索执行信息：



\- trace\_id、span\_id。

\- retrieval\_strategy。

\- candidate\_count。

\- retrieval\_latency\_ms。

\- 各路排名与评分。

\- fusion\_score。

\- rerank\_score（启用时）。

\- 最终返回的 Chunk ID。



所有日志遵守敏感数据保护及脱敏规则。



\## Validation



\- 完成 BM25 独立实现及边界测试。

\- 完成 RRF 独立实现及正确性测试。

\- 完成 BM25、Dense、Hybrid 三组对照实验。

\- 记录 Recall@1、Recall@3、MRR 和查询延迟。

\- 分析精确关键词及语义查询的失败原因。

\- 记录分词策略、模型版本和检索参数。

\- 在正式 V0.2 实现阶段验证 Cross-Encoder Rerank 收益。



不得将小规模 PoC 结果描述为正式系统性能。



\## Related Requirements



\- FR-RAG-009

\- FR-RAG-010

\- FR-EVL-002

\- FR-OBS-004

\- NFR-006

\- NFR-010



\## References



\- https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion

\- https://www.sbert.net/examples/sentence\_transformer/applications/retrieve\_rerank/README.html

\- ADR-0004：文档解析与切片

\- ADR-0005：Embedding 模型选型

- [ADR-0006：向量检索与存储选型](0006-vector-store.md)

