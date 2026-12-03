\# ADR-0008：Code RAG 与源码结构化解析技术选型



\## Status



Proposed（待实验验证）



\## Context



EmbedPilot 面向 Coding Agent 场景，需要理解源码结构、函数定义、代码符号及调用关系，为代码检索、Bug 定位、上下文扩展和补丁生成提供基础能力。



普通固定长度文本切片可能破坏函数边界、语法结构和源码关联信息。



系统第一阶段重点支持 Modbus RTU 的 C 语言源码，后续扩展 Bluetooth Host/L2CAP 及其他编程语言。



\## Alternatives



1\. 固定长度源码切片。

2\. 基于正则表达式的源码结构提取。

3\. 基于 Tree-sitter 的语法树解析。

4\. 基于 Clang AST 的 C/C++ 语义分析。



\## Decision



\- V0.2 优先采用 Tree-sitter 作为源码语法解析组件。

\- 初期使用 tree-sitter-c 支持 C 语言。

\- 通过统一 CodeParser 接口隔离语言解析器。

\- 优先采用函数级结构化代码切片。

\- 保留文件路径、语言、符号名称、符号类型、源码行号及字节偏移。

\- 使用稳定 Chunk ID 关联源码、Embedding、BM25 索引及关系数据。

\- 提取函数定义和基础调用表达式关系。

\- 区分语法级调用名称与已经完成符号解析的调用目标。

\- 超长函数在后续实现阶段采用二级切片，并保留父函数关系。

\- 保留固定长度切片作为消融实验基线。

\- 后续根据实际需求评估 Clang AST、Compilation Database 和更深入的静态分析。

\- 不在初期引入独立图数据库。



\## Consequences



\### Advantages



\- 更好地保留源码结构及函数边界。

\- 支持函数名称、错误码及技术术语的混合检索。

\- 支持结构化上下文扩展。

\- 支持多语言解析器扩展。

\- 为 Bug 定位和代码修改提供精确源码位置。



\### Disadvantages



\- Tree-sitter 的语法解析不能替代完整的类型与符号分析。

\- 宏、条件编译和函数指针可能导致调用关系不完整。

\- 超长函数仍需要进一步切片。

\- 不同语言的语法结构需要分别适配。

\- 源码变化后需要维护索引及关系数据的一致性。



\## Security



\- 仅解析公开、授权或自行编写的源码。

\- 禁止将企业内部源码及敏感资料上传至云端。

\- 限制源码文件大小和解析资源消耗。

\- 记录解析失败，禁止伪造源码位置或符号关系。

\- 源码读取与代码执行采用独立的权限控制机制。

\- 记录第三方源码来源、版本及许可证。



\## Validation



\- 验证 Tree-sitter 与 Python 3.13 环境的兼容性。

\- 完成 C 函数级切片 PoC。

\- 验证函数名称及源码边界提取。

\- 验证 UTF-8 字节偏移处理。

\- 验证函数声明、定义及错误源码处理。

\- 验证基础函数调用表达式提取。

\- 完成固定窗口与函数级切片对照实验。

\- 记录测试结果、性能数据及已知限制。



正式 Code RAG 模块将在 V0.2 详细设计及实现阶段完成。



\## References



\- https://tree-sitter.github.io/tree-sitter/

\- https://github.com/tree-sitter/py-tree-sitter

\- https://github.com/tree-sitter/tree-sitter-c

\- https://clang.llvm.org/docs/LibTooling.html

\- ADR-0004：文档解析与切片

\- ADR-0007：高级检索与混合检索技术选型

