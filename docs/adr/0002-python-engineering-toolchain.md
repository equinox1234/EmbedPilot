\# ADR-0002: Python 工程工具链选型



\## 状态

Proposed（待最终验收）



\## 日期

2026-12-03



\## 背景

EmbedPilot 需要可复现的 Python 开发环境、依赖管理、自动化测试与源码调试能力。



\## 决策

\- Python 3.13.1 作为当前开发解释器。

\- uv 作为项目依赖管理工具。

\- pyproject.toml 声明项目元数据与依赖。

\- uv.lock 记录解析后的项目依赖。

\- setuptools 作为构建后端。

\- 采用 src layout 和 editable install。

\- pytest 作为单元测试框架。

\- VS Code + debugpy 作为开发调试工具。



\## 备选方案

pip + venv、Poetry、其他构建后端、unittest。



\## 决策理由

减少环境配置差异，统一依赖声明与同步流程，支持规范的软件包安装及自动化测试。



\## 风险与限制

Python 3.13 的后续第三方依赖兼容性仍需验证。当前 VS Code 配置针对 Windows。项目依赖锁定不代表操作系统及构建环境完全一致。



\## 验收标准

\- uv lock --check 成功。

\- uv sync --locked 成功。

\- embedpilot 可正常导入。

\- pytest 全部通过。

\- VS Code 使用项目虚拟环境。

\- Git 不包含虚拟环境、密钥和无授权数据。



\## 后续事项

根据 LLM、RAG、Agent 依赖兼容性验证结果决定是否调整 Python 版本。

