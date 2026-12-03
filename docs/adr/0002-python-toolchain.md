\# ADR-0002: Python 工程体系选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot 需要统一 Python 运行环境、依赖管理、项目构建及自动化测试机制，保证本地开发、CI 和部署环境能够复现。



\## Alternatives



\- pip + venv + requirements.txt

\- Poetry

\- uv + pyproject.toml + uv.lock



\## Decision



\- Python：3.13.1，后续根据兼容性验证调整。

\- 依赖管理：uv。

\- 项目配置：pyproject.toml。

\- 依赖锁定：uv.lock。

\- 源码结构：src layout。

\- 构建后端：setuptools。

\- 单元测试：pytest。

\- 代码检查：后续引入 Ruff。

\- 虚拟环境：项目根目录下的 .venv。



\## Consequences



优点：



\- 统一依赖声明及环境管理。

\- 提高开发环境可复现性。

\- 支持项目可编辑安装及独立模块测试。

\- 降低依赖版本冲突和解释器不一致的风险。



代价：



\- 需要学习 uv 项目管理机制。

\- 需要验证 Python 3.13 的第三方库兼容性。

\- 需要维护锁文件并定期更新依赖。



\## Validation



\- 验证 Python 解释器路径。

\- 验证依赖安装和锁文件生成。

\- 验证 EmbedPilot 包能够正常导入。

\- 验证 pytest 单元测试能够正常执行。

\- 验证 VS Code 使用相同的虚拟环境。

\- 验证 Git 忽略虚拟环境并跟踪依赖锁文件。



全部验证完成后，将决策状态更新为 Accepted。

