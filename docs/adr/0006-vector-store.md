\# ADR-0006：向量检索与存储技术选型



\## Status



Proposed（待实验验证）



\## Date



2026-12-03



\## Context



EmbedPilot RAG Engine 需要支持文档 Chunk 的向量存储、相似度计算、Top-K 检索、来源映射及后续索引持久化和扩展。



系统初期采用模块化单体架构，需要控制本地内存、部署复杂度和第三方服务依赖。



\## Alternatives



1\. Python 原生精确检索。

2\. NumPy 向量化精确检索。

3\. FAISS Flat、IVF 和 HNSW 索引。

4\. Qdrant、Milvus 等独立向量数据库。

5\. PostgreSQL + pgvector。



\## Decision



\- V0.1 优先采用 FAISS IndexFlatIP 作为向量索引候选默认实现。

\- 保留 Python 原生余弦相似度算法作为基础正确性参考。V0.1 的精确检索行为见 [ADR-0016](0016-document-retrieval-baseline.md)。

\- 保留 NumPy 精确检索实现作为对照基线。

\- 默认采用 float32 向量存储。

\- 文档向量与查询向量均进行 L2 归一化，通过内积实现余弦相似度检索。

\- 通过 VectorStore Protocol 隔离底层索引实现。

\- 使用稳定 Chunk ID 关联向量、原始文本及来源元数据。

\- 保留 Embedding 模型、维度、归一化状态及索引版本信息。

\- V0.2 完善索引持久化、版本校验及混合检索。

\- 根据实际性能瓶颈评估 HNSW、IVF 和向量压缩方案。

\- V2.0 根据元数据过滤、更新、并发及服务化需求评估 Qdrant。

\- 暂不引入 Milvus 等部署复杂度较高的组件。



\## Consequences



\### Advantages



\- 降低初期部署及资源成本。

\- 支持精确检索与正确性验证。

\- 支持离线实验，无需重复调用 Embedding API。

\- 支持不同索引策略的性能和召回率对比。

\- 通过抽象接口降低 RAG Engine 与底层索引实现的耦合。



\### Disadvantages



\- Flat Index 查询成本随向量数量和维度增加。

\- FAISS 不提供完整的数据库数据管理能力。

\- 需要自行管理 Chunk 元数据及索引一致性。

\- 索引迁移及模型变化可能需要重新构建向量索引。

\- ANN 索引可能牺牲召回率并增加参数调优成本。



\## Security



\- 仅允许加载可信来源的索引文件。

\- 禁止索引未授权的企业资料及敏感数据。

\- 检查向量数值、维度及模型版本一致性。

\- 限制入库规模、查询数量及资源消耗。



\## Validation



\- 完成 NumPy Retriever 独立实现。

\- 完成边界测试及原始输入保护测试。

\- 验证 FAISS CPU 与当前 Python 环境的兼容性。

\- 验证归一化、相似度和 Top-K 检索正确性。

\- 对比 Python、NumPy、FAISS 精确检索结果。

\- 记录索引构建耗时、P50/P95 查询延迟及向量规模。

\- 明确向量与 Chunk 元数据的映射方案。

\- 后续 ANN 实验通过精确检索结果计算 ANN Recall@K。



### 双平台离线最小实验

Windows x64 和 Ubuntu 26.04 LTS（WSL2）均使用 Python 3.13.1、faiss-cpu 1.11.0 和 NumPy 2.2.6。对 float32 文档向量和查询向量做 L2 归一化后，用 IndexFlatIP 分别验证两种入库顺序。

| 平台 | 查询分数 | 改变入库顺序后的观察 | 应用同分规则后的结果 |
|---|---|---|---|
| [Windows x64](../reviews/evidence/faiss-windows-smoke.txt) | A=0.60，B=0.60，C=0.00 | 原始结果分别为 A、B、C 和 B、A、C | 两次 Top-1 均为 A |
| [Ubuntu x64（WSL2）](../reviews/evidence/faiss-ubuntu-smoke.txt) | A=0.60，B=0.60，C=0.00 | 原始结果分别为 A、B、C 和 B、A、C | 两次 Top-1 均为 A |

本次确认独立实验可在两个环境中运行，且分数和同分规则符合预期。正式 Vector Store 集成、项目锁定依赖验证和 CI 仍待完成。

正式 Vector Store 模块将在详细设计及编码阶段完成。



\## Related Requirements



\- FR-RAG-004

\- FR-RAG-006

\- FR-RAG-013

\- FR-EVL-001

\- NFR-006

\- NFR-010



\## References



\- https://github.com/facebookresearch/faiss/wiki/Faiss-indexes

\- https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances

\- https://numpy.org/doc/stable/

\- https://qdrant.tech/documentation/

\- ADR-0005：Embedding 模型技术选型



\## Revision History



| Version | Date | Changes |

|---|---|---|

| V1.0 | 2026-12-03 | 初始向量检索与存储技术决策 |

