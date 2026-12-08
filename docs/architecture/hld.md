# EmbedPilot 高层设计

V0.1 采用本地、同步 CLI。需求依据为 [SRS](../requirements/srs.md)，实现与失败契约见 [LLD](../design/v0.1-lld.md)。

```mermaid
flowchart LR
    CLI["CLI ask / eval"] --> Ingest["语料读取、解析、切片"]
    Ingest --> Embed["离线 Embedding"]
    Embed --> Index["FAISS 进程内索引"]
    CLI --> Query["查询与 Top-K"]
    Query --> Embed
    Query --> Index
    Query --> Ask["ask：离线生成、引用校验"]
    Query --> Eval["eval：逐查询 Recall@K"]
    CLI --> Trace["JSON Trace"]
    Ingest --> PDF["PDF 解析子进程"]
```

- 摄取读取经过检查的语料字节，解析阶段保留文档相对路径和 PDF 物理页码。一次命令使用一份内存索引。
- 查询和文档向量共享可识别的模型配置。两者归一化后由 FAISS 执行精确内积检索，应用按分数和稳定的片段 ID 排序。
- 生成仅接收有限的片段和问题。应用从实际传入的证据集合还原引用，评测直接复用检索流程。
- 语料仅来自操作者显式指定的稳定本地目录。PDF 工作进程有内存、时间、页数和输入大小限制。诊断日志只接收允许字段。当前配置不向外部服务传输资料。
