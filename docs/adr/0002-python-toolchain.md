# ADR-0002：Python 工程工具链选型

- 状态：Proposed（待实验验证和最终验收）
- 日期：2026-12-03

## 背景

EmbedPilot 需要可复现的 Python 开发环境、依赖管理、项目构建、自动化测试与调试能力，覆盖本地开发、CI 及部署。

## 决策

- 当前开发解释器为 Python 3.13.1，正式版本以依赖兼容性验证为准。
- 使用 uv 管理依赖和项目根目录的 .venv。pyproject.toml 声明项目元数据与依赖，uv.lock 锁定所解析的依赖。
- 采用 setuptools、src layout 和可编辑安装。使用 pytest 测试，使用 VS Code 和 debugpy 调试。Ruff 留待后续引入。

## 备选方案与影响

备选方案为 pip + venv + requirements.txt、Poetry、其他构建后端和 unittest。所选方案统一了安装和测试流程，降低环境配置差异。仍需验证 Python 3.13 的第三方依赖兼容性并维护锁文件。当前 VS Code 配置面向 Windows，锁定依赖无法统一各操作系统的构建环境。

## 验收标准

- 核对开发环境解释器路径及版本。VS Code 应使用项目虚拟环境。
- uv lock --check 和 uv sync --locked 成功，EmbedPilot 可正常导入。
- pytest 通过并归档结果。
- Git 跟踪 uv.lock，并检查虚拟环境、密钥和无授权资料均未入库。
- 在 LLM、RAG 和 Agent 的依赖兼容性验证完成后复核解释器版本。完成验证后再更新为 Accepted。
