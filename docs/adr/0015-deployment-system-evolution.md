\# ADR-0015：Deployment 与 System Evolution 技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot 需要具备可复现的运行环境、持久化任务调度、受控代码执行、故障恢复、自动化测试及后续系统扩展能力。



系统初期采用模块化单体架构，应避免过早引入复杂的分布式基础设施。



\## Alternatives



1\. Python 本地进程及手动部署。

2\. Docker 容器化部署。

3\. Docker Compose 多组件部署。

4\. 独立消息队列及分布式 Worker。

5\. Kubernetes 容器编排及微服务架构。



\## Decision



\- 保留本地 Python 环境作为开发和源码调试方式。

\- 采用 Docker 作为标准化应用部署候选方案。

\- Windows 开发环境优先使用 Docker Desktop 与 WSL 2。

\- 通过 pyproject.toml 和 uv.lock 管理项目依赖。

\- 容器内重新创建 Linux Python 环境。

\- 使用 Docker Compose 管理单机应用及后续配套服务。

\- 使用 Named Volume 保存需要跨容器保留的业务数据。

\- 区分应用部署容器与 Coding Agent Sandbox。

\- 长时间 Agent 任务与 HTTP 请求生命周期解耦。

\- 初期采用 SQLite Task Store 验证持久化任务调度。

\- 使用原子条件更新实现任务领取。

\- 通过 Worker ID、Lease、Heartbeat 和 Fencing Token 管理执行权。

\- 根据副作用状态及幂等性决定是否允许任务重放。

\- 使用有限尝试次数和执行预算防止无限恢复。

\- 不确定副作用进入独立恢复核查流程。

\- 使用 GitHub Actions 建立跨平台持续集成。

\- V1.0 验证受控隔离编译与测试。

\- V2.0 按实际需求引入 PostgreSQL、Redis、Qdrant 和独立 Worker。

\- V3.0 根据实际评测收益决定是否引入分布式架构和 Multi-Agent。

\- 当前不引入 Kubernetes。



\## Security



\- 默认不向公网暴露本地 PoC 服务。

\- 禁止将 API Key、敏感数据及本地虚拟环境打包进镜像。

\- 优先使用非 root 容器用户。

\- 限制 CPU、内存、进程、网络及文件系统访问。

\- 禁止 Agent 直接访问 Docker Socket。

\- 禁止未授权的特权容器。

\- 对第三方镜像、依赖及 CI Action 进行版本和来源管理。

\- 真实 Sandbox 必须独立完成安全验证。

\- 不允许过期 Worker 无条件提交任务结果。



\## Observability



记录 Worker ID、Task ID、Trace ID、Fencing Token、任务领取时间、排队耗时、租约过期事件、恢复次数、执行耗时及失败类型。



\## Consequences



\### Advantages



\- 降低开发及部署环境差异。

\- 支持本地持久化任务调度。

\- 支持 Worker 故障检测及受控恢复。

\- 为隔离执行及自动化交付建立基础。

\- 降低初期系统维护复杂度。

\- 支持按实际业务需求进行架构演进。



\### Disadvantages



\- Docker 和 WSL 2 增加本地资源消耗。

\- 容器化构建需要处理跨平台依赖兼容性。

\- 持久化任务调度需要解决并发、幂等性及恢复问题。

\- SQLite 并发写入能力存在限制。

\- 容器隔离不能自动保证任意不可信代码的安全执行。

\- 分布式架构会增加一致性、网络通信和运维成本。



\## Validation



\- 完成 Docker Desktop 环境验证。

\- 完成 EmbedPilot API 镜像构建。

\- 验证容器化 HTTP 服务及端口映射。

\- 完成 Docker Compose 部署实验。

\- 验证 Named Volume 数据持久化。

\- 完成 Task Scheduler 和 Worker PoC。

\- 验证 Lease、Heartbeat 和 Fencing Token。

\- 验证并发任务领取及故障恢复。

\- 完成十八项任务调度测试。

\- 完成 GitHub Actions 持续集成。

\- 明确 Sandbox 安全边界及系统演进路线。



本次 PoC 不代表生产级 Sandbox、分布式 Exactly-once 执行或完整 Coding Agent 部署已经实现。



\## References



\- https://docs.docker.com/

\- https://docs.docker.com/engine/security/

\- https://docs.docker.com/compose/

\- https://docs.astral.sh/uv/guides/integration/docker/

\- https://docs.astral.sh/uv/guides/integration/github/

\- ADR-0001：总体架构模式

\- ADR-0011：Agent Harness

\- ADR-0012：Observability

\- ADR-0014：Backend \& Persistence

