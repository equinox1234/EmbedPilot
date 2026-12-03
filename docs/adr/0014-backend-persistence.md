\# ADR-0014：Backend 与 Persistence 技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot 需要提供 Agent 任务创建、状态查询、任务管理、人工审批、执行结果保存及后续任务恢复能力。



系统初期采用模块化单体架构，需要降低后端开发复杂度，同时支持后续数据库迁移、异步执行和服务化演进。



\## Alternatives



\### Backend Framework



1\. Flask。

2\. Django。

3\. FastAPI。



\### Persistence



1\. 内存及普通文件存储。

2\. SQLite + 原生 SQL。

3\. SQLite + SQLAlchemy。

4\. PostgreSQL + SQLAlchemy。

5\. Redis 作为辅助存储。



\## Decision



\- 采用 FastAPI 作为 HTTP API 框架。

\- 使用 Uvicorn 作为初期 ASGI Server。

\- 使用 Pydantic 进行 API 请求及响应模型验证。

\- 采用 API Layer、Application Service、Domain Model、Repository 和 Infrastructure 分层设计。

\- 通过 TaskRepository Protocol 隔离业务逻辑与数据库实现。

\- 初期采用 SQLite 作为关系型业务数据库。

\- 使用 SQLAlchemy 2.x 管理 ORM、Session 和事务。

\- 初期优先使用同步数据库访问模式。

\- 通过事务保证关联业务数据的一致性。

\- 使用状态转换规则及 Version 字段控制并发更新。

\- 禁止跨并发任务无保护地共享 Session。

\- 区分业务任务持久化与 Agent Checkpoint。

\- 通过 Task ID、Thread ID 和 Trace ID 建立执行关联。

\- 长时间 Agent 任务与 HTTP 请求生命周期解耦。

\- 后续使用 Alembic 管理正式数据库 Schema Migration。

\- V2.0 根据业务规模及并发需求评估 PostgreSQL。

\- Redis 根据缓存、协调及任务调度需求按需引入。

\- 暂不引入独立微服务架构。



\## Security



\- PoC 服务仅监听本机地址。

\- 正式服务实施身份认证及任务级授权。

\- 不允许客户端自行提升 Agent 执行权限。

\- API 输入及分页参数必须进行验证。

\- 数据库操作使用参数化查询。

\- 禁止将数据库密码和 API Key 写入源码。

\- 数据库文件及敏感执行数据不得误提交至 GitHub。

\- 不使用普通业务事务替代外部副作用恢复机制。

\- 不在未授权情况下暴露真实 Coding Agent 执行接口。



\## Consequences



\### Advantages



\- 降低初期 Web 后端和数据库部署成本。

\- 支持自动 API 文档及参数验证。

\- 支持任务数据持久化。

\- 支持独立 Repository 测试。

\- 降低业务逻辑与数据库的耦合。

\- 为异步任务执行、审批和任务恢复提供基础。

\- 支持后续 PostgreSQL 迁移。



\### Disadvantages



\- SQLite 并发写入能力存在限制。

\- ORM 增加了一层抽象及学习成本。

\- 任务与 Checkpoint 一致性需要额外设计。

\- 同步 I/O 并发能力受线程资源及底层服务限制。

\- 正式服务仍需实现身份认证、限流及任务隔离。

\- SQLite 向 PostgreSQL 迁移需要进行兼容性测试。



\## Observability



记录以下后端及数据库指标：



\- HTTP Request Count。

\- HTTP Request Duration。

\- HTTP Error Count。

\- Database Query Duration。

\- Database Transaction Failure Count。

\- Optimistic Lock Conflict Count。

\- Agent Active Task Count。

\- Task Status Distribution。



通过 task\_id 和 trace\_id 关联业务任务及执行链路。



\## Validation



\- 完成 FastAPI 最小 HTTP 服务实验。

\- 验证 Pydantic 请求数据校验。

\- 完成同步与异步并发对照实验。

\- 完成 SQLite 和 SQLAlchemy 环境验证。

\- 完成 TaskRepository 独立实现。

\- 验证事务提交及异常回滚。

\- 验证任务数据持久化。

\- 验证 Version 并发控制。

\- 完成 API 与 Repository 集成。

\- 完成二十项后端及持久化测试。

\- 记录实际运行结果及已知限制。



本次 PoC 不代表生产后端、任务队列、分布式执行或完整任务恢复能力已经实现。



\## References



\- https://fastapi.tiangolo.com/

\- https://asgi.readthedocs.io/

\- https://docs.sqlalchemy.org/en/20/

\- https://www.sqlite.org/

\- https://docs.python.org/3.13/library/asyncio.html

\- ADR-0001：总体架构模式

\- ADR-0009：Agent Framework

\- ADR-0011：Agent Harness

\- ADR-0012：Observability

\- ADR-0013：Evaluation \& Benchmark

