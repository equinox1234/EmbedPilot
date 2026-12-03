\# ADR-0004：文档解析与切片技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot 的 RAG Engine 需要将技术规范、研发资料和其他文档转换为可检索、可追溯的知识片段。



系统需要支持不同文档格式、可配置的切片策略、来源保留以及后续 Code RAG 扩展。



\## Alternatives



文档解析：



\- Python 原生文本解析。

\- pypdf。

\- PyMuPDF。

\- Unstructured。



文本切片：



\- Fixed-size Chunking。

\- Sliding Window Chunking。

\- Recursive Chunking。

\- Structure-aware Chunking。

\- Semantic Chunking。



\## Decision



\### 文档解析



\- TXT 和 Markdown 优先使用 Python 原生能力读取。

\- 文本型 PDF 优先使用 pypdf。

\- 通过统一 Parser 接口隔离具体解析实现。

\- 保留文档来源、版本、页面或章节信息。

\- 扫描件 OCR 和复杂表格解析暂不纳入 V0.1 核心范围。



\### 文本切片



\- 自主实现 Sliding Window Chunking，作为基础算法及评测基线。

\- 将 Recursive Character Chunking 作为 V0.1 默认策略候选。

\- 支持配置 Chunk Size 和 Chunk Overlap。

\- 保留 Chunk ID、来源和原始文本偏移等元数据。

\- 偏移量基于明确记录的解析文本版本，不直接等同于 PDF 文件字节位置。

\- 使用统一 Splitter 接口支持不同切片策略。

\- V0.2 引入面向技术文档结构及源码 AST 的切片方式。

\- 根据实际检索评测结果调整默认策略。



\## Consequences



优点：



\- 降低初期文档入库复杂度。

\- 保留来源信息，为引用溯源提供基础。

\- 支持不同切片策略的对照实验。

\- 便于新增文档类型和源码解析能力。



缺点：



\- 固定窗口可能破坏语义边界。

\- Overlap 可能增加索引冗余及 Embedding 成本。

\- 简单 PDF 解析可能丢失复杂布局信息。

\- 字符长度不等于 Token 长度。

\- 递归切片不保证完整保留所有技术语义。



\## Validation



\- 验证纯文本读取能力。

\- 验证合法文本型 PDF 的基础解析能力。

\- 完成手写 Sliding Window 实验。

\- 验证非法参数、空文本和边界情况。

\- 验证原始文本偏移及来源信息。

\- 完成与 Recursive Splitter 的对照实验。

\- 记录实验配置、结果及已知限制。

\- 核查第三方组件及测试数据的许可证。



检索准确率与端到端回答质量将在 Retriever 和 Evaluation 模块建立后验证。



\## Related Requirements



\- FR-RAG-001

\- FR-RAG-002

\- FR-RAG-005

\- NFR-002

\- NFR-010



\## References



\- https://pypdf.readthedocs.io/

\- https://docs.langchain.com/oss/python/integrations/splitters/recursive\_text\_splitter

\- ADR-0001：总体架构模式选型

\- EP-DOC-002：软件需求规格说明书

