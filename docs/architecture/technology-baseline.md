\# EmbedPilot Technology Baseline



\## 1. Status



Proposed — Pending Technical Design Review



\## 2. Purpose



本文档汇总 EP-003 技术预研阶段的技术选型及架构决策，作为 EmbedPilot 后续详细设计、实现、测试和版本交付的技术基线。



\## 3. Architecture Principles



\- Modular Monolith First

\- Domain Interface and Dependency Inversion

\- Dependency Injection

\- Security by Design

\- Evaluation-driven Development

\- Observability from Day One

\- Incremental Delivery

\- Evidence-based Architecture Evolution



\## 4. Technology Stack



| Category | Technology |

|---|---|

| Programming Language | Python 3.13.1 |

| Dependency Management | uv, pyproject.toml, uv.lock |

| Testing | pytest |

| Version Control | Git, GitHub |

| LLM Integration | Native SDK, Provider Protocol |

| Document Parsing | Python native parser, pypdf |

| Chunking | Recursive splitting candidate |

| Embedding | Cloud API, Embedding Provider |

| Vector Retrieval | FAISS IndexFlatIP |

| Sparse Retrieval | BM25 |

| Hybrid Retrieval | Dense + BM25 + RRF |

| Reranking | Cross-Encoder candidate |

| Code Parsing | Tree-sitter |

| Agent Orchestration | LangGraph |

| Context Engineering | Token Budget, Priority, Trimming |

| Agent Harness | Registry, Policy, Approval, Executor |

| External Tools | MCP |

| Domain Extensions | Skills |

| Observability | Structured Logging, OpenTelemetry |

| Evaluation | Custom Evaluator, Public Benchmarks |

| Backend | FastAPI, Pydantic, Uvicorn |

| Persistence | SQLite, SQLAlchemy |

| Task Scheduling | Worker, Lease, Heartbeat, Fencing Token |

| Deployment | Docker, Docker Compose |

| CI | GitHub Actions |



具体依赖版本以冻结后的 uv.lock 和经验证的运行环境为准。



\## 5. Future Candidates



\- Clang AST

\- Advanced Reranker

\- PostgreSQL

\- Redis

\- Qdrant

\- LangSmith or Langfuse

\- Distributed Worker

\- Multi-Agent



候选技术不属于 V0.1 强制实施范围，应依据需求、性能及评测结果决定是否引入。



\## 6. Release Strategy



V0.1：基础文档 RAG。



V0.2：Advanced RAG 与 Code RAG。



V0.3：Agent Runtime 与 Context Engineering。



V1.0：Coding Agent 软件缺陷修复闭环。



V2.0：单机工程化及 Bluetooth 领域扩展。



V3.0：按需引入分布式架构及 Multi-Agent。



\## 7. Security Principles



\- Least Privilege

\- Default Deny

\- Trusted Tool Registry

\- Independent Policy Enforcement

\- Human Approval

\- Bounded Execution

\- Sandbox Isolation

\- Idempotency and Recovery

\- Sensitive Data Protection

\- Auditability



\## 8. Benchmark Strategy



\- EmbedPilot Domain Benchmark

\- SWE-bench original

\- Multi-SWE-bench C/C++ subset

\- CoIR

\- BFCL

\- Ablation Study

\- Regression Evaluation



未实际运行的 Benchmark 不得宣称已有评测成绩。



\## 9. Baseline Evidence



\- Baseline Commit: Pending

\- Python Version: Pending verification

\- Dependency Lock: Pending verification

\- Test Report: Pending verification

\- CI Report: Pending verification

\- Code Review: Pending

\- Security Review: Pending

\- Evaluation Report: Pending

\- Technical Review: Pending



\## 10. Change Management



后续技术变更必须说明变更原因、影响范围、替代方案及验证结果。



涉及核心架构或关键技术选择的变更应通过 ADR 记录。



\## 11. Approval



技术基线只有在 EP-003 Task 16 综合评审通过后，才能将 Status 修改为 Accepted，并绑定正式基线 Commit Hash。

