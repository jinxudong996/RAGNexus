# ContextForge 教学博客体系：从最小 RAG 到可信 Agentic Research 中台

> 面向已有常规 RAG 理论知识、具备基础 FastAPI 与 Docker 使用经验、但缺少完整 RAG/Agent 项目实践的前端开发者。

## 1. 教程最终目标

这套教程不是让学习者照抄一个现成仓库，而是通过连续、可验收的工程增量，从零完善 ContextForge，最终交付一个与目标架构图能力一致的完整作品。

完成全部课程后，项目应具备以下能力：

- 知识库、文档、多租户和 API Key 管理；
- Markdown、TXT、PDF、DOCX 接入与结构化切块；
- PostgreSQL、pgvector、Elasticsearch、Redis、Celery；
- 向量召回、BM25、Hybrid、两阶段 RRF、多知识库联合检索；
- Query Rewrite、同义词扩展、LLM Rerank 和检索策略档位；
- 带引用的流式 RAG 回答；
- Langfuse Trace、用户反馈、Golden Set、RAGAS 和消融评测；
- 文档关系图、上下文恢复和可信证据编排；
- 有预算、有终止条件、最多一轮补证的 Agentic Research；
- 全链路降级、性能测试、安全加固和 Docker Compose 部署；
- React 管理端、检索调试台和 Research 过程可视化。

最终作品的数字指标必须来自固定数据集上的真实实验。不得先写“准确率 95%”“引用召回率 100%”再反向寻找结果。

## 2. 课程设计原则

### 2.1 螺旋式学习

先用少量代码获得完整结果，再反复升级同一条链路：

```mermaid
flowchart LR
    A[最小 RAG] --> B[工程化 API]
    B --> C[知识接入平台]
    C --> D[混合检索引擎]
    D --> E[语义优化]
    E --> F[多租户中台]
    F --> G[评测闭环]
    G --> H[可信证据 RAG]
    H --> I[Agentic Research]
    I --> J[生产级交付]
```

### 2.2 每个阶段都有成品

每一阶段结束时，都必须得到一个可以独立演示的版本，而不是只完成若干互不连通的模块。

### 2.3 知识与代码同步推进

每篇博客都应同时回答四个问题：

1. 原理是什么？
2. 为什么项目需要它？
3. 如何实现和测试？
4. 还有哪些替代方案与取舍？

### 2.4 先建立基线，再谈优化

任何“优化”必须包含：

- 固定输入数据；
- 优化前基线；
- 单变量实验；
- 指标与失败案例；
- 成本、延迟和质量的权衡。

## 3. 建议学习节奏

- 总计：54 篇核心博客；
- 建议周期：24～30 周；
- 每周：2 篇博客或 1 篇博客加 1 次项目实践；
- 每周投入：8～12 小时；
- 每个阶段结束后预留 2～3 天复盘，不立即进入下一阶段。

### 3.1 为什么需要 24～30 周

这个目标不是一个“上传文档后调用向量数据库”的普通 RAG Demo，而是一个小型 RAG/Agent 中台。它同时包含四类工作：

1. **RAG 算法链路**：解析、切块、Embedding、召回、融合、重排、生成和引用；
2. **平台工程**：异步任务、多租户、权限、限流、配额、迁移和运维；
3. **质量工程**：日志、Trace、Golden Set、RAGAS、消融实验和故障测试；
4. **Agent 能力**：工具调用、状态机、问题分解、并行研究、证据校验和补证。

24～30 周按以下前提估算：

- 每周只有 8～12 小时业余时间；
- 不只是编码，还要理解原理、写测试、记录指标、写博客和复盘；
- 每个阶段都要求可演示、可回归，而不是“代码跑过一次”；
- 学习者此前没有完整做过 RAG 和 Agent 项目。

如果是全职开发且暂时不写博客，时间可以明显缩短。课程提供三条完成路线：

| 路线 | 范围 | 建议周期（业余） | 最终成果 |
|---|---|---:|---|
| A. 核心 RAG 路线 | 阶段 0～5 | 10～14 周 | 完成图 06 的主要检索技术链路 |
| B. RAG 中台路线 | 阶段 0～7 | 16～20 周 | 多租户、可观测、可评测的完整 RAG 中台 |
| C. 两张图完全体 | 阶段 0～10 | 24～30 周 | 可信证据编排、Agentic Research 和生产交付 |

### 3.2 多租户不等于普通多用户

多用户通常解决“同一个产品中，不同账号能做什么”，核心是用户、角色和 RBAC。多租户解决“同一套服务同时为多个组织或客户提供服务，但它们的数据、配置、额度和账单彼此隔离”。

```text
平台
├── 租户 A（公司 A）
│   ├── 用户、API Key
│   ├── 知识库和文档
│   ├── 套餐、额度、日志
│   └── 独立检索配置
└── 租户 B（公司 B）
    ├── 用户、API Key
    ├── 知识库和文档
    ├── 套餐、额度、日志
    └── 独立检索配置
```

本教程中的多租户先实现最小中台模型：`Tenant + API Key + tenant_id 数据隔离 + 套餐/配额`。它暂时不等于完整用户中心，也不要求一开始实现注册、登录、部门、角色和菜单权限。后续如果要把项目做成 SaaS，再扩展 `User + Membership + Role + Permission`。

之所以保留多租户，是因为它能把普通个人 RAG 项目升级为“平台型项目”，并自然引出数据隔离、资源治理和安全测试；但它会被安排在检索主链路完成之后，不阻碍前期获得成就感。

学习时必须保留每个阶段的 Git 标签，例如：

```text
milestone-01-minimal-rag
milestone-02-rag-api
milestone-03-ingestion-platform
milestone-04-hybrid-retrieval
milestone-05-semantic-optimization
milestone-06-multi-tenant-platform
milestone-07-evaluation-loop
milestone-08-trusted-evidence-rag
milestone-09-agentic-research
milestone-10-production-release
```

---

# 阶段 0：建立学习和工程基线

## 阶段目标

理解最终架构、掌握阅读项目的方法，并把当前仓库整理成一个可信赖的起点。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 01 | 《ContextForge 最终架构：普通 RAG、证据 RAG 与 Agent 中台》 | 在线检索、离线索引、评测、Agent 四条链路 | 最终能力矩阵和系统上下文图 |
| 02 | 《前端开发者够用的 Python 异步与类型系统》 | async/await、事件循环、类型注解、dataclass、Protocol、上下文管理器 | 一组异步调用与端口适配练习 |
| 03 | 《为教学项目建立可信基线》 | Ruff、Pyright、Pytest、前后端构建、测试分层 | 修复阻塞启动的问题，记录初始测试报告 |

## 阶段验收

- 后端可以完成语法检查和单元测试；
- 前端可以完成 TypeScript 构建；
- 数据库 migration 只有一个合法 head；
- 输出一份“当前能力—目标能力—缺口”表；
- 能解释 domain、application、adapter 的职责边界。

## 阶段成果

一个可以持续开发的干净基线，而不是带着未知故障继续堆功能。

---

# 阶段 1：先跑通一个最小但完整的 RAG

## 阶段目标

在最短时间内形成第一次正反馈：上传一篇 Markdown，提出问题，看到流式答案和引用来源。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 04 | 《用 100 行 Python 理解完整 RAG 数据流》 | Load、Chunk、Embed、Retrieve、Generate | 单文件最小 RAG Demo |
| 05 | 《Embedding、余弦相似度与 TopK》 | 向量语义、归一化、相似度、TopK | 对若干问题执行手工相似度实验 |
| 06 | 《用 pgvector 保存和检索第一个知识库》 | vector 类型、余弦距离、HNSW 初识 | PostgreSQL 中完成向量写入与搜索 |
| 07 | 《从检索结果构建 Prompt 和引用》 | Context Window、Token 预算、Prompt Injection 基础、引用格式 | 返回带 chunk_id 的答案 |
| 08 | 《FastAPI SSE：让 RAG 答案流式返回》 | StreamingResponse、SSE 事件、取消连接 | `/v1/rag:answer` 流式接口和简易页面 |

## 阶段验收

- 能上传一篇固定 Markdown；
- 能展示切块结果和向量维度；
- 能返回 TopK 检索结果；
- 能流式输出带引用的答案；
- 引用可以回到原始 chunk；
- 能解释检索失败与生成失败是两个不同阶段。

## 阶段成果

第一个真正可演示的 RAG，而不是孤立的向量搜索代码。

---

# 阶段 2：把 Demo 升级为可维护的 RAG API

## 阶段目标

把单文件 Demo 拆成结构清晰、可测试、可迁移的 FastAPI 工程。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 09 | 《六边形架构在 RAG 项目中的实际落地》 | Entity、Use Case、Port、Adapter、DI | 重构最小 RAG，业务层不依赖具体基础设施 |
| 10 | 《FastAPI 的依赖注入、生命周期与连接池》 | lifespan、Depends、资源初始化与释放 | 正确管理 DB、HTTP 客户端和模型连接 |
| 11 | 《设计 RAG 的统一响应、错误码和日志》 | 领域错误、HTTP 映射、request_id、结构化日志 | 统一成功与失败响应 |
| 12 | 《asyncpg Repository 与真实数据库测试》 | Repository、事务、JSONB、测试数据库 | KB、Document、Chunk Repository |
| 13 | 《Alembic、Docker 与可重复环境》 | migration 链、upgrade/downgrade、Compose、健康检查 | 从空数据库一键启动 API |

## 阶段验收

- 可以创建知识库；
- 可以上传文本并完成索引；
- 可以通过统一 API 检索并生成答案；
- migration 可以从空数据库升级和回滚；
- 单元测试不连接数据库，集成测试使用真实数据库；
- Docker Compose 能启动最小后端环境。

## 阶段成果

一个具备工程边界、测试体系和部署基础的 RAG API。

---

# 阶段 3：完整知识接入、结构化切块与异步索引

## 阶段目标

把“只能处理一篇 Markdown”的 Demo 升级为真正的文档知识库平台。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 14 | 《安全的多格式文件上传与文档状态机》 | 文件哈希、大小限制、类型校验、PROCESSING/SUCCESS/FAILED | 文档上传和状态查询 API |
| 15 | 《Parser Registry：统一接入 Markdown、TXT、DOCX 和 PDF》 | 解析器端口、二进制存储、插件注册、扫描件识别 | 四种格式解析器与契约测试 |
| 16 | 《从固定窗口到 Markdown AST 结构化切块》 | 标题树、section/list/code/table、heading_path | 结构化 Markdown Chunker |
| 17 | 《表格、代码块和章节关系如何保留语义》 | table_part、表头继承、parent/previous/next、显式引用 | 完整 chunk metadata |
| 18 | 《Celery + Redis：把索引移出 HTTP 请求》 | broker、Worker、Beat、重试、幂等、超时任务 | 异步索引和超时监控 |
| 19 | 《文档重建、双写一致性与失败补偿》 | reindex、PG/ES 双写、Outbox 思想、补偿删除 | 单文档与整库 reindex |

## 阶段验收

- 四种格式都能完成上传、解析和索引；
- 上传接口快速返回 PROCESSING；
- Worker 正确更新 SUCCESS 或 FAILED；
- Markdown chunk 包含 heading_path 和 chunk_type；
- 大表格切分后每段保留表头；
- 相同任务重复执行不会生成重复 chunk；
- 索引失败后可以安全重建。

## 阶段成果

一个具备异步处理能力的多格式知识接入平台。

---

# 阶段 4：混合检索、多知识库与两阶段 RRF

## 阶段目标

从单路向量检索升级为可观察、可降级的混合检索引擎。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 20 | 《BM25 到底解决了向量检索的什么问题》 | TF、IDF、长度归一化、精确词匹配 | 向量与 BM25 失败案例对照实验 |
| 21 | 《Elasticsearch + IK 中文 BM25 索引》 | analyzer、IK、mapping、字段权重、filter | 中文关键词索引与检索适配器 |
| 22 | 《并行召回与单路失败降级》 | asyncio.gather、超时隔离、部分成功 | Vector 与 BM25 并行执行 |
| 23 | 《RRF：为什么排名融合比直接相加分数稳定》 | 排名融合、RRF_K、去重、候选池 | 库内 Vector + BM25 RRF |
| 24 | 《多知识库联合检索与跨库公平融合》 | per-KB 并行、两阶段 RRF、跨库去重 | 多 KB 联合检索和调试台 |

## 阶段验收

- 支持 vector、bm25、hybrid 三种模式；
- 可以同时查询多个知识库；
- 响应展示 vector_score、bm25_score 和 fused rank；
- 关闭 ES 后仍能返回向量结果；
- 单个知识库异常不影响其他知识库；
- 单元测试覆盖 RRF 排名、去重和空列表。

## 阶段成果

一个可解释的 Hybrid 多知识库检索引擎。

---

# 阶段 5：Query Rewrite、词表扩展与 LLM Rerank

## 阶段目标

完成目标架构图中的检索语义优化，并通过实验判断每种优化何时有效。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 25 | 《Query Rewrite：什么时候改写，什么时候保持原问题》 | 指代、口语、省略、意图保持、结构化输出 | 可降级 Query Rewrite Provider |
| 26 | 《知识库词表与同义词扩展》 | terms/expand、领域术语、查询扩展、噪声控制 | 手工词表和自动术语提取 |
| 27 | 《LLM Rerank：候选池、TopN 与防御式解析》 | CandidateK、TopN、排序 Prompt、异常回退 | LLM Rerank Provider |
| 28 | 《Speed、Balanced、Quality 三档检索策略》 | 质量、延迟、成本、套餐能力 | 三档 Profile 与 Custom 模式 |
| 29 | 《语义缓存与完整降级策略》 | TTL、相似查询缓存、Rewrite/Rerank 失败旁路 | 缓存、降级字段和故障测试 |

## 阶段验收

- Rewrite 失败时自动使用原始问题；
- 同义词扩展可以在响应中观察；
- Rerank 失败时保持 RRF 排序；
- 三档策略最终统一输出 Top5；
- 可以比较各档位的质量、P95 延迟和模型调用数；
- 不把改写后的 Query 无条件用于 BM25。

## 阶段成果

完成目标架构图中的 Query Rewrite、词表扩展、Hybrid、RRF 和 LLM Rerank。

---

# 阶段 6：多租户、权限、套餐与服务化

## 阶段目标

把检索引擎升级成可以服务多个客户的 RAG 中台。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 30 | 《API Key 多租户鉴权与密钥安全》 | Key 哈希、前缀、过期、吊销、Secret 管理 | Tenant 与 API Key 管理脚本/API |
| 31 | 《租户隔离必须深入到 Repository》 | 水平越权、资源归属、组合查询、负面测试 | KB、Document、Log 全链路隔离 |
| 32 | 《Free、Standard、Pro 套餐设计》 | Feature Flag、Profile 权限、多库上限、配置展开 | 套餐预设与前端能力置灰 |
| 33 | 《Redis 限流与数据库配额》 | QPS、日配额、TTL、并发索引、竞态与锁 | 检索和资源配额体系 |

## 阶段验收

- 不同租户无法访问彼此的 KB、文档、日志和反馈；
- API Key 原文不会写入数据库；
- 三种套餐能限制 Profile、多库数、文档数和 QPS；
- 前端根据服务端返回能力决定是否置灰；
- 鉴权关闭只允许在本地开发模式使用。

## 阶段成果

一个具备权限、套餐和资源治理能力的多租户 RAG 中台。

---

# 阶段 7：Langfuse、用户反馈与可回归评测

## 阶段目标

让所有优化都可以被观察、量化、比较和回归。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 34 | 《设计一条完整的 RAG Trace》 | trace_id、log_id、Span、各阶段输入输出与耗时 | Query/Retrieve/RRF/Rerank/Generate Trace |
| 35 | 《接入 Langfuse，但不能让它阻塞业务》 | 旁路、flush、故障隔离、内容脱敏 | Langfuse 自托管和降级客户端 |
| 36 | 《用户反馈如何进入质量闭环》 | 评分、备注、日志归属校验、低分案例导出 | 反馈 API 和前端评分组件 |
| 37 | 《Golden Set 版本管理与 RAGAS》 | 数据集版本、ground truth、precision、recall | 版本化数据集与离线评测脚本 |
| 38 | 《单变量消融实验与统一质量报告》 | Baseline、A/B、P50/P95、Token、成本、模型调用数 | 自动生成前后对比报告 |

## 阶段验收

- 一次请求可以从 API 追踪到日志、Langfuse 和反馈；
- Langfuse 停止时检索和回答仍然成功；
- Golden Set 有明确版本和来源；
- 报告同时包含 Precision、Recall、P95、成本和调用数；
- 可以分别证明 Rewrite、Synonym、BM25、RRF、Rerank 的增益或副作用；
- `eval/reports` 中保存可复核的真实报告。

## 阶段成果

完成“日志观测—用户反馈—Golden Set—RAGAS—优化回归”的闭环。

---

# 阶段 8：文档关系图与可信证据 RAG

## 阶段目标

把普通 TopK RAG 升级为能够恢复上下文、验证证据并提供可靠引用的系统。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 39 | 《从结构化 Chunk 构建轻量文档关系图》 | parent/child、previous/next、显式引用、关系存储选择 | PostgreSQL 关系表或关系 metadata |
| 40 | 《关系候选注入与上下文恢复》 | 邻接扩展、标题恢复、定义恢复、预算控制 | Relation Augmentation Pipeline |
| 41 | 《把复杂问题拆成必要证据点》 | 原子问题、必要/辅助证据、依赖关系、覆盖矩阵 | Evidence Plan 数据模型 |
| 42 | 《候选证据校验、冲突检测与上下文压缩》 | 支持/反驳/未知、规则校验、LLM 校验、压缩失败回退 | Evidence Validator 与 Compressor |
| 43 | 《生成可回溯引用并评测引用质量》 | claim-citation 映射、unsupported claim、citation recall | 带 chunk 引用答案和证据评测报告 |

## 阶段验收

- 每个结构化 chunk 可找到父章节和相邻 chunk；
- 关系恢复失败不影响原始检索结果；
- 复杂问题会被拆成多个必要证据点；
- 每个结论都有一个或多个合法 chunk 引用；
- 证据不足时系统明确拒答或标记不确定；
- 报告包含 evidence coverage、citation recall 和 unsupported claim rate。

## 阶段成果

一个能够回答“为什么相信这个答案”的可信证据 RAG。

---

# 阶段 9：从工具调用到受控 Agentic Research

## 阶段目标

先掌握小型 Agent，再逐步实现多要点、多跳、可补证的 Research Agent，避免一开始构建难以调试的“大 Agent”。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 44 | 《Workflow、Tool Calling 与 Agent 到底有什么区别》 | Function Calling、ReAct、确定性流程、Agent 适用边界 | 单工具知识库 Agent |
| 45 | 《用状态机实现一个可调试的多工具 Agent》 | State、Node、Transition、错误状态、终止条件 | Search/Inspect/Answer 三工具 Agent |
| 46 | 《多要点与多跳问题的查询分解》 | Sub-question DAG、依赖顺序、并行任务 | Research Plan 和子问题执行器 |
| 47 | 《共享证据池、并行检索与全局去重》 | TaskGroup、证据合并、跨任务去重、覆盖状态 | Parallel Research Executor |
| 48 | 《最多一轮补证：预算、门禁与合法证据》 | 补证触发条件、模型次数、Token、时间预算、拒答 | 受控补证状态机 |
| 49 | 《Research SSE 与前端过程可视化》 | planning/retrieving/validating/answering 事件、取消任务 | Research API、时间线、证据卡片和引用跳转 |

## 阶段验收

- Agent 使用显式状态机，不依赖无限 while 循环；
- 多个独立子问题可以并行检索；
- 有依赖关系的子问题按顺序执行；
- 最多只允许一轮补证；
- 所有任务有模型次数、Token 和时间预算；
- 没有合法证据时不得生成确定性结论；
- 用户可以在前端观察并中止 Research 过程；
- 固定复杂问题集上输出成功率、证据覆盖率和成本。

## 阶段成果

一个受控、可观察、可中止、可引用的 Agentic Research 中台。

---

# 阶段 10：鲁棒性、性能、安全与最终交付

## 阶段目标

把“功能可以演示”提升为“环境可复现、故障可降级、结果可验证”的完整作品。

| 编号 | 博客标题 | 核心知识 | 实战交付 |
|---|---|---|---|
| 50 | 《为 RAG 建立逐层降级矩阵》 | Rewrite/Rerank/Langfuse/ES/Embedding/单 KB 故障策略 | 降级状态和错误响应规范 |
| 51 | 《混沌测试：主动关闭模型、ES、Redis 和 Worker》 | 故障注入、部分成功、恢复验证 | 自动化 Robustness Suite |
| 52 | 《RAG 性能与成本优化》 | 批量 Embedding、连接池、并发上限、缓存、P95、Token 成本 | 压测报告与容量规划 |
| 53 | 《RAG 安全加固》 | Prompt Injection、文件安全、越权、Secret、日志脱敏、引用欺骗 | 安全测试清单和修复报告 |
| 54 | 《最终发布：Docker Compose、运维文档与项目答辩》 | 健康检查、migration job、备份、reindex、演示脚本、ADR | 一键部署包和最终项目报告 |

## 最终降级矩阵

| 故障 | 预期行为 |
|---|---|
| Query Rewrite 失败 | 使用原始 Query |
| 同义词加载失败 | 跳过扩展 |
| LLM Rerank 失败 | 保留 RRF 排序 |
| Langfuse 失败 | 跳过 Trace，不阻断请求 |
| Elasticsearch 失败 | Hybrid 退化为纯向量 |
| Embedding 失败 | Hybrid 尝试退化为纯 BM25 |
| 单个知识库失败 | 返回其他知识库结果并标记 partial success |
| 关系恢复失败 | 保留原始 TopK |
| 证据压缩失败 | 使用经过长度限制的原文 |
| Agent 补证失败 | 基于现有合法证据回答或拒答 |

## 最终验收

- 从全新环境可以一条命令启动全部服务；
- migration 自动执行且只有一个 head；
- 所有服务拥有 health/readiness 检查；
- 后端、前端、Worker 和评测脚本均有明确启动命令；
- 核心单元、集成和 E2E 测试全部通过；
- Chaos 测试验证所有降级路径；
- 提供至少一份完整 RAGAS/性能/引用质量报告；
- 提供系统架构图、时序图、数据库 ER 图和部署图；
- 提供五分钟普通 RAG Demo 和十分钟 Agentic Research Demo；
- 项目能力与目标架构图逐项对应，不存在只写在文档中的“幽灵功能”。

## 阶段成果

一个能够部署、演示、评测、答辩并用于求职面试的完整 ContextForge。

---

# 4. 每篇博客的固定写作模板

为了避免教程退化为代码抄写，每篇博客统一使用以下结构。

## 4.1 开篇

1. 本篇解决的问题；
2. 完成后的可见效果；
3. 前置知识和依赖里程碑；
4. 预计学习时间。

## 4.2 原理

1. 最小理论模型；
2. 一张流程图或时序图；
3. 关键参数及其影响；
4. 至少一个反例；
5. 常见替代方案和选型理由。

## 4.3 实现

1. 先写验收测试或接口契约；
2. 完成领域模型和端口；
3. 完成用例编排；
4. 完成适配器；
5. 接入 FastAPI/Worker/前端；
6. 保持每一步都能运行。

## 4.4 验证

1. 单元测试；
2. 集成测试；
3. E2E 或手工演示；
4. 失败场景；
5. 性能或质量指标；
6. 验收命令和预期输出。

## 4.5 复盘

1. 本篇的技术决策；
2. 已知限制；
3. 如果数据量扩大十倍会怎样；
4. 面试中如何讲解；
5. 下一篇依赖。

---

# 5. 每个阶段必须保存的学习资产

每个里程碑不能只保留代码，还应保存：

- README 使用说明；
- 当前架构图；
- 关键时序图；
- ADR 技术决策记录；
- 自动化测试报告；
- 性能或质量数据；
- 一个真实故障案例；
- 一段可重复演示脚本；
- 五到十道阶段面试题；
- 一篇阶段复盘博客。

推荐的 ADR 主题包括：

- 为什么选择 pgvector 而不是独立向量数据库；
- 为什么中文 BM25 需要 IK；
- 为什么使用两阶段 RRF；
- 为什么 Rewrite 后的 Query 不一定用于 BM25；
- 为什么 Langfuse 必须旁路；
- 为什么 Research Agent 限制为最多一轮补证；
- 为什么证据不足时必须拒答。

---

# 6. 最终面试能力检查表

完成项目后，应能够脱离代码回答以下问题。

## 6.1 基础 RAG

- Chunk 太大或太小分别会发生什么？
- Embedding 维度和模型更换会影响哪些数据？
- HNSW 的构建和查询参数如何影响召回率？
- 如何构造带引用的 Prompt？
- 如何降低上下文中的噪声？

## 6.2 检索优化

- 向量检索与 BM25 各自擅长什么？
- 为什么不直接把两路分数相加？
- RRF_K 如何影响排序？
- Rewrite、Synonym 和 Rerank 各自解决哪一层问题？
- CandidateK、TopK、Rerank TopN 如何选择？

## 6.3 工程架构

- 上传为什么采用 Celery，而不是 FastAPI BackgroundTasks？
- PostgreSQL 与 ES 双写失败如何恢复？
- 多租户隔离为什么不能只做在 Router？
- 模型或 ES 故障时如何降级？
- 如何定位一次检索延迟突然上升？

## 6.4 评测

- Precision 和 Recall 冲突时如何选择？
- 如何设计 Golden Set？
- 如何避免评测数据泄漏？
- 如何证明某个优化真的有效？
- RAGAS 的指标有哪些局限？

## 6.5 Agent

- Workflow 与 Agent 的边界是什么？
- 如何避免 Agent 无限循环？
- 如何控制 Agent 的成本和延迟？
- 多跳研究如何管理子问题依赖？
- 如何保证最终回答只使用合法证据？

完成这些问题不代表可以覆盖所有算法研究岗位，但足以支撑 RAG 工程师、AI 应用工程师、Agent 应用工程师和 Python AI 后端工程师的主要项目面试。

---

# 7. 最终作品交付清单

## 7.1 代码

- FastAPI 后端；
- Celery Worker 和 Beat；
- React 管理端；
- 数据库 migration；
- RAGAS 和压测脚本；
- 完整测试套件；
- Docker Compose。

## 7.2 文档

- 项目 README；
- 架构说明；
- API 文档；
- 数据库设计；
- 部署和运维手册；
- 故障排查手册；
- 安全说明；
- 评测报告；
- 技术决策记录。

## 7.3 演示

- 创建租户与 API Key；
- 创建知识库；
- 上传多格式文档；
- 观察异步索引；
- 比较 Vector/BM25/Hybrid；
- 展示 Rewrite、Synonym、RRF、Rerank；
- 提交用户反馈；
- 查看 Langfuse Trace；
- 运行 RAGAS 报告；
- 展示带引用证据回答；
- 运行一次多要点 Agentic Research；
- 关闭 ES 或模型并展示降级结果。

当以上清单全部通过时，项目才可以被定义为“与目标架构图能力一致的完整作品”。

---

# 8. 逐篇博客详细大纲与阶段融合实战

本章是前面 54 篇路线图的可执行版本。前面的表格用于快速浏览，本章用于真正编写教程。所有实战均在同一个 ContextForge 仓库中持续演进；除教学用的最小实验外，不新建彼此割裂的项目。

## 阶段 0 详细设计：建立学习和工程基线

### 第 01 篇：ContextForge 最终架构——普通 RAG、证据 RAG 与 Agent 中台

**学习目标**

- 能从一次用户问题出发，画出索引链、检索链、生成链和评测链；
- 区分普通 RAG、可信证据 RAG、Workflow 和 Agentic Research；
- 明确两张目标图中每一项能力的代码归属和验收方式。

**具体大纲**

1. 从用户问题到最终答案：端到端时序；
2. 离线索引链：接入、解析、切块、Embedding、双写；
3. 在线链：Rewrite、Vector/BM25、RRF、Rerank、Generate；
4. 平台链：租户、鉴权、配额、日志和管理端；
5. 质量链：反馈、Golden Set、RAGAS 和回归；
6. Agent 链：Plan、Tool、Evidence、Supplement、Answer；
7. 当前仓库与目标架构的差距分类：缺失、残缺、错误、未验证。

**实战任务**

- 使用 Mermaid 绘制系统上下文图和四条主链路；
- 为目标能力建立 `capability-matrix.md`，记录状态、入口、测试和证据；
- 为最终 Demo 定义三类固定问题：单点、多要点、多跳。

**本篇完成定义**

- 任一功能都能落到明确模块和验收证据；
- 不使用“支持 Agent”“支持评测”等无法验证的宽泛表述。

### 第 02 篇：前端开发者够用的 Python 异步与类型系统

**学习目标**

- 理解 Python 异步与 JavaScript Promise 的相同点和差异；
- 能阅读项目中的 Protocol、dataclass、类型联合和异步上下文管理器。

**具体大纲**

1. 协程、Task、事件循环与阻塞调用；
2. `asyncio.gather`、`TaskGroup`、超时和取消；
3. dataclass 与 Pydantic Model 的职责区别；
4. Protocol 与 TypeScript interface 的类比；
5. `async with`、连接池和资源释放；
6. 异常传播、降级返回与 fire-and-forget 的风险；
7. 类型收窄和静态检查中的常见错误。

**实战任务**

- 编写 Vector/BM25 两路并行的纯内存小实验；
- 模拟一路成功、一路超时和两路失败；
- 为 Embedder、Retriever、Reranker 定义最小 Protocol。

**本篇完成定义**

- 能解释为什么异步函数中调用同步重活会阻塞；
- 所有后台 Task 都有引用、异常处理和退出策略。

### 第 03 篇：为教学项目建立可信基线

**学习目标**

- 学会先建立事实基线，再进行功能开发；
- 掌握语法、Lint、类型、单元、集成、E2E 和构建检查的边界。

**具体大纲**

1. 读取 README、配置、Compose、migration 和测试目录；
2. 建立后端检查命令：compile、Ruff、Pyright、Pytest；
3. 建立前端检查命令：TypeScript、Vitest、Vite build；
4. 区分代码失败、环境失败和外部依赖失败；
5. 修复 migration 多 head、上传参数、reindex 空实现等阻塞问题；
6. 定义 CI 的最小门禁和暂时跳过规则；
7. 保存首次基线报告，不伪装预存失败。

**实战任务**

- 新建 `scripts/verify-local` 或等价跨平台脚本；
- 输出机器可读的测试结果；
- 为每个已知缺口创建问题记录和对应测试。

**本篇完成定义**

- 前后端构建通过；
- Alembic 只有一个 head；
- 所有预存失败都有原因、归属和后续处理计划。

### 阶段 0 融合实战：ContextForge 工程救援

**实战场景**

你接手了一个文档声称“全部完成”、但无法稳定构建的项目。需要在不新增业务功能的前提下，把它恢复成可信开发基线。

**任务流程**

1. 运行并记录原始后端、前端、migration 和 Compose 检查；
2. 将失败分成代码、配置、环境和外部依赖四类；
3. 修复会阻断后续课程的确定性缺陷；
4. 为修复补充最小回归测试；
5. 建立统一验证脚本和 CI；
6. 更新能力矩阵，禁止用设计文档代替运行证据。

**细化验收**

- 功能：应用可以加载，前端可以构建，数据库可以从空状态迁移；
- 质量：Lint、类型和单元测试有明确基线；
- 文档：输出缺口报告、架构图和环境说明；
- 演示：在新终端中用一条命令复现检查结果；
- 面试：能讲清一次“文档与实现漂移”的排查过程。

**阶段成果**

`milestone-00-engineering-baseline`：后续所有功能都建立在可重复验证的基线上。

## 阶段 1 详细设计：最小但完整的 RAG

### 第 04 篇：用 100 行 Python 理解完整 RAG 数据流

**学习目标**

- 第一次亲手完成 Load、Chunk、Embed、Retrieve、Generate；
- 先理解数据如何流动，再进入复杂工程架构。

**具体大纲**

1. 准备一篇小型 Markdown 和五个固定问题；
2. 使用固定窗口完成最简单切块；
3. 调用 Embedding 并保存内存向量；
4. 计算相似度并选出 TopK；
5. 将问题和上下文拼成生成 Prompt；
6. 输出答案、来源和耗时；
7. 观察错误切块导致的错误答案。

**实战任务**

- 编写单文件 `minimal_rag.py`；
- 输出每个阶段的中间数据，而不只输出答案；
- 保存五个问题的第一次结果，作为最早基线。

**本篇完成定义**

- 不使用框架隐藏 RAG 核心流程；
- 能手工指出答案引用了哪个 chunk。

### 第 05 篇：Embedding、余弦相似度与 TopK

**学习目标**

- 理解 Embedding 不等于关键词匹配；
- 能解释维度、距离、归一化和 TopK 的工程含义。

**具体大纲**

1. 文本向量的直觉与局限；
2. Cosine、Dot Product、L2 的差异；
3. Query 和 Document 是否应使用相同前缀；
4. 维度、模型版本和索引兼容性；
5. TopK 增大对 Recall、噪声和成本的影响；
6. Batch、并发、超时和重试；
7. 中英文、缩写和专有名词失败案例。

**实战任务**

- 比较三组相似/相反/关键词相同但语义不同的文本；
- 绘制 TopK 从 1 到 10 的命中变化；
- 为 Embedding 返回维度错误编写失败测试。

**本篇完成定义**

- 能根据实验解释为什么某次语义召回失败；
- 模型和维度写入索引版本元数据。

### 第 06 篇：用 pgvector 保存和检索第一个知识库

**学习目标**

- 把内存向量迁移到可持久化的 PostgreSQL；
- 理解精确搜索与 HNSW 近似搜索的区别。

**具体大纲**

1. pgvector 扩展和 vector 列；
2. KnowledgeBase、Document、Chunk 最小表设计；
3. asyncpg 注册 vector codec；
4. Cosine 运算符和排序方向；
5. HNSW 的 `m`、`ef_construction`、`ef_search`；
6. KB 过滤与向量索引的配合；
7. Explain Analyze 和小数据误区。

**实战任务**

- 将最小 Demo 的 chunk 写入 PostgreSQL；
- 实现 `search_by_vector`；
- 对比无索引与 HNSW 查询计划。

**本篇完成定义**

- 重启程序后仍可检索；
- 查询只返回指定知识库的数据。

### 第 07 篇：从检索结果构建 Prompt 和引用

**学习目标**

- 掌握检索与生成之间最关键的上下文构建；
- 让答案中的引用具备可回溯性。

**具体大纲**

1. System、Question、Context 三段式 Prompt；
2. 给 chunk 分配稳定引用编号；
3. Token 预算与截断顺序；
4. 指示模型仅依据上下文回答；
5. 无证据时拒答；
6. Prompt Injection 的第一层隔离；
7. 答案引用与实际 chunk 的后端校验。

**实战任务**

- 实现 Context Builder；
- 要求模型输出 `[C1]` 形式引用；
- 删除不存在的引用并标记 unsupported answer。

**本篇完成定义**

- 每个引用都能跳转到真实 chunk；
- 无检索结果时不会编造答案。

### 第 08 篇：FastAPI SSE——让 RAG 答案流式返回

**学习目标**

- 把同步生成升级成浏览器可消费的流式协议；
- 正确处理断连、错误和结束事件。

**具体大纲**

1. 普通 HTTP、SSE 和 WebSocket 的选择；
2. SSE 的 event、data、id 和心跳；
3. FastAPI StreamingResponse；
4. 上游模型流到下游浏览器的背压；
5. 客户端取消与服务端 Task 取消；
6. 流中错误的表达方式；
7. React 端逐 token 渲染和引用收尾。

**实战任务**

- 实现 `/v1/rag:answer`；
- 定义 `retrieval`、`token`、`citations`、`error`、`done` 事件；
- 编写断开连接和上游超时测试。

**本篇完成定义**

- 首 token 可观察；
- 断开浏览器后服务端不会继续无意义生成。

### 阶段 1 融合实战：Ask Your Docs v0

**用户故事**

用户放入一篇 Markdown，输入问题，页面逐字显示答案，最后列出引用片段。

**必须完成的链路**

```text
Markdown → Chunk → Embed → pgvector → TopK → Context → LLM → SSE → Citation
```

**实战任务**

1. 提供一个固定示例文档和五个问题；
2. 展示文档切块预览；
3. 展示 TopK 分数；
4. 流式输出答案；
5. 点击引用定位原文；
6. 展示总耗时和首 token 延迟。

**细化验收**

- 功能：五个固定问题都能返回答案或合理拒答；
- 数据：重启服务后向量仍存在；
- 引用：所有引用均能回溯，虚假引用为零；
- 测试：覆盖空问题、空知识库、模型超时和断连；
- 文档：记录最小架构、已知限制和第一次质量基线；
- 演示：三分钟内从启动服务演示到引用跳转。

**阶段成果**

`milestone-01-minimal-rag`：一个虽小但端到端完整的 RAG，后续所有阶段都升级它。

## 阶段 2 详细设计：可维护的 RAG API

### 第 09 篇：六边形架构在 RAG 项目中的实际落地

**学习目标**

- 把最小 Demo 拆成可替换、可测试的模块；
- 避免为了“架构漂亮”制造无意义抽象。

**具体大纲**

1. Domain Model 与 Pydantic Schema 的区别；
2. Use Case 只编排业务，不知道 HTTP；
3. Port 描述需要的能力；
4. Adapter 对接 pgvector、模型和文件系统；
5. Composition Root 统一装配；
6. Mock 应该替换端口而不是内部实现；
7. 何时不需要新建一层。

**实战任务**

- 重构最小 RAG 为 Upload、Retrieve、Answer 三个用例；
- 为 Embedder、VectorStore、LLM 定义端口；
- 用内存 Adapter 运行单元测试。

**本篇完成定义**

- Domain/Application 不导入 FastAPI、asyncpg 或具体 SDK；
- 更换模型 Provider 不改业务用例。

### 第 10 篇：FastAPI 的依赖注入、生命周期与连接池

**学习目标**

- 正确管理长生命周期资源；
- 避免每次请求重新创建连接池和 HTTP Client。

**具体大纲**

1. Application Factory 和 lifespan；
2. 数据库池、Redis、ES、HTTP Client 的生命周期；
3. FastAPI Depends 适合做什么；
4. Composition Root 与全局单例的区别；
5. 启动失败时的逆序资源清理；
6. Worker 与 API 为什么需要不同装配；
7. readiness 与 liveness。

**实战任务**

- 创建统一 `build_app()`；
- 在 lifespan 中装配和释放依赖；
- 用 Fake Adapter 测试启动失败清理顺序。

**本篇完成定义**

- 连续请求复用连接池；
- 启动中途失败也不会泄漏资源。

### 第 11 篇：设计 RAG 的统一响应、错误码和日志

**学习目标**

- 让前端、日志和调用者稳定识别错误；
- 区分参数、资源、权限、上游和系统错误。

**具体大纲**

1. HTTP Status 与业务错误码；
2. AppError 到 HTTP 的统一映射；
3. Pydantic 校验错误的标准化；
4. request_id、tenant_id、trace_id、log_id；
5. 技术日志与业务事件；
6. 模型输入输出的截断和脱敏；
7. 前端错误展示和可重试提示。

**实战任务**

- 建立错误码枚举和全局 Handler；
- 增加 Logging Middleware；
- 为 400/401/403/404/409/422/429/502/503 编写契约测试。

**本篇完成定义**

- 相同错误在所有路由返回一致结构；
- 日志可通过 request_id 串联一次请求。

### 第 12 篇：asyncpg Repository 与真实数据库测试

**学习目标**

- 掌握应用模型和 SQL 行之间的映射；
- 使用真实数据库发现 Mock 无法发现的问题。

**具体大纲**

1. Repository 接口和事务边界；
2. asyncpg Record、JSONB 字符串与类型转换；
3. tenant_id 等新字段如何避免漏查；
4. 唯一约束和并发冲突；
5. 测试事务、清理和独立数据库；
6. Repository 单元测试与集成测试的取舍；
7. SQL 查询日志和超时。

**实战任务**

- 实现 KB、Document、Chunk Repository；
- 编写真实 CRUD 和租户字段断言；
- 增加 JSONB、重复文档和级联删除测试。

**本篇完成定义**

- 所有 SELECT 显式覆盖构造领域对象所需字段；
- 集成测试能在空测试数据库重复运行。

### 第 13 篇：Alembic、Docker 与可重复环境

**学习目标**

- 让其他人从空机器复现项目；
- 理解 schema 快照与 migration 历史的关系。

**具体大纲**

1. revision、down_revision、head 和 branch；
2. schema.sql 与 Alembic 的单一事实来源；
3. migration upgrade/downgrade 测试；
4. 多阶段 Dockerfile 和依赖锁；
5. Compose depends_on 与健康检查；
6. init/migrate job 与应用启动顺序；
7. `.env.example` 和 Secret 边界。

**实战任务**

- 修复 migration 链并生成全新数据库；
- 创建 db/migrate/app 最小 Compose；
- 在 CI 中验证 `upgrade head`。

**本篇完成定义**

- 删除数据卷后仍能一键启动；
- migration history 无重复 revision 和多 head。

### 阶段 2 融合实战：ContextForge API v1

**用户故事**

第三方系统通过 API 创建知识库、上传文本、检索并获得流式回答；系统具有一致错误结构和可追踪日志。

**实战任务**

1. 将阶段 1 的能力迁入六边形架构；
2. 实现 KB、Document、Retrieve、Answer API；
3. 使用 migration 创建数据库；
4. 提供 OpenAPI 和 curl 示例；
5. 构建最小 React 页面；
6. 用 Docker Compose 从空环境启动。

**细化验收**

- 架构：核心业务不依赖具体框架和 SDK；
- API：成功和错误响应符合契约；
- 数据库：upgrade/downgrade/upgrade 通过；
- 测试：用例单元测试和 Repository 集成测试分离；
- 部署：新环境执行文档命令即可启动；
- 复盘：能够说明为什么选择 asyncpg 和六边形架构。

**阶段成果**

`milestone-02-rag-api`：最小 RAG 被升级为可维护、可部署、可被其他系统调用的 API 产品。

## 阶段 3 详细设计：知识接入、结构化切块与异步索引

### 第 14 篇：安全的多格式文件上传与文档状态机

**学习目标**

- 把文件接收、持久化和索引拆成明确阶段；
- 用状态机表达文档的真实生命周期。

**具体大纲**

1. multipart 与 JSON 文本接入；
2. 文件名、扩展名、MIME 和魔数校验；
3. 大小、空文件、路径穿越和压缩炸弹风险；
4. SHA-256、租户内去重与全局去重取舍；
5. RECEIVED、PROCESSING、SUCCESS、FAILED 状态；
6. 合法状态转换和并发更新；
7. 原文件、解析文本和索引数据的存储边界。

**实战任务**

- 实现 multipart 和文本上传；
- 为原文件生成安全存储路径；
- 建立文档状态转换函数和错误信息字段。

**本篇完成定义**

- 非法文件在进入解析器前被拒绝；
- 任何文档都能查询当前状态和最近失败原因。

### 第 15 篇：Parser Registry——统一接入 Markdown、TXT、DOCX 和 PDF

**学习目标**

- 使用统一契约屏蔽不同文件格式；
- 正确处理二进制文件和解析器可选依赖。

**具体大纲**

1. `ParsedDocument`、Section 和 ParserPort；
2. Markdown/TXT 编码检测；
3. Mammoth 解析 DOCX 标题、表格和警告；
4. PyMuPDF 按页提取 PDF；
5. 扫描件识别与 OCR 扩展点；
6. Registry 注册、查找和未知格式；
7. Parser 契约测试与真实样本库。

**实战任务**

- 实现四种 Parser；
- 保存二进制原文件并由 Worker 读取；
- 建立包含正常、损坏、空白、扫描件的测试样本。

**本篇完成定义**

- 四种格式输出同一种 ParsedDocument；
- PDF/DOCX 不会被错误地按 UTF-8 解码。

### 第 16 篇：从固定窗口到 Markdown AST 结构化切块

**学习目标**

- 理解语义边界比固定字符数更重要；
- 构建保留标题层级的 Markdown Chunker。

**具体大纲**

1. 固定窗口的断句、跨节和标题丢失问题；
2. Markdown AST 与块级元素；
3. heading stack 和 breadcrumb；
4. section、paragraph、list、code、table 类型；
5. 超长 section 的二次切分；
6. overlap 只在何时有意义；
7. 空块、分隔线和重复标题处理。

**实战任务**

- 实现 `chunk_markdown()`；
- 输出 heading_path、chunk_type、heading_level；
- 用 Snapshot 测试多层标题和无标题文档。

**本篇完成定义**

- Chunk 不跨越无关章节；
- 标题路径可从任意 chunk 回溯。

### 第 17 篇：表格、代码块和章节关系如何保留语义

**学习目标**

- 解决普通文本切块对特殊内容的破坏；
- 为后续文档关系图准备元数据。

**具体大纲**

1. 表格按字符切分为何失去列语义；
2. 大表分组、表头继承和 table_part；
3. 代码块语言、完整函数和超长代码策略；
4. 列表项与父列表上下文；
5. parent、previous、next 关系；
6. “参见第 X 节”等显式引用抽取；
7. source offsets 和原文定位。

**实战任务**

- 实现 Table/Code/List 后处理；
- 为 chunk 写入关系边和字符偏移；
- 构建结构化切块诊断页面或脚本。

**本篇完成定义**

- 表格分块后仍可理解每列含义；
- chunk 能定位原文并找到相邻关系。

### 第 18 篇：Celery + Redis——把索引移出 HTTP 请求

**学习目标**

- 理解可靠异步任务与简单后台协程的区别；
- 构建可重试、幂等和可监控的索引 Worker。

**具体大纲**

1. 为什么不用 FastAPI BackgroundTasks 做重索引；
2. Broker、Worker、Result Backend 和 Beat；
3. task_id、acks_late、prefetch 和并发；
4. 自动重试与不可重试错误；
5. 幂等键、状态抢占和重复投递；
6. 超时 PROCESSING 文档监控；
7. Worker 的连接池与事件循环资源清理。

**实战任务**

- 上传后投递 `index_document`；
- 实现最多重试次数和指数退避；
- 用 Beat 标记长时间未完成的文档。

**本篇完成定义**

- 上传快速返回；
- 重复投递不会重复写 chunk；
- Worker 重启后未确认任务可恢复。

### 第 19 篇：文档重建、双写一致性与失败补偿

**学习目标**

- 正确处理 PostgreSQL 和 Elasticsearch 不具备分布式事务的问题；
- 建立可恢复的 reindex 流程。

**具体大纲**

1. PG 成功/ES 失败和 ES 成功/PG 失败四种结果；
2. 为什么不能假装两边原子提交；
3. Outbox、补偿事务和可重放事件；
4. 索引版本与新旧索引切换；
5. SUCCESS、FAILED 文档的 reindex 语义；
6. 单文档、整库和批量迁移；
7. reindex 期间的可检索性选择。

**实战任务**

- 实现单文档与整库 reindex；
- 注入双写一边失败并执行补偿；
- 输出 success/failed/skipped 统计。

**本篇完成定义**

- 任一写入失败都有可执行恢复路径；
- reindex 不会永久留下孤儿索引。

### 阶段 3 融合实战：知识接入平台 v2

**用户故事**

管理员批量上传不同格式资料，立即看到任务进入处理状态；Worker 完成解析和索引后，页面展示结构化 chunk 诊断，失败文档可以重试。

**融合任务**

1. 接通 Upload API、文件存储、Document Repository 和 Celery；
2. Worker 根据扩展名选择 Parser；
3. Markdown 使用结构化切块，其余格式使用合理结构；
4. 完成 pgvector/ES 双写和补偿；
5. 前端轮询状态并提供失败重试；
6. 增加 chunk 诊断页和 reindex 工具。

**细化验收**

- 文件：四种格式各有至少两个真实样本；
- 状态：正常、失败、重试和超时状态均可演示；
- 结构：heading_path、chunk_type、table_part 正确；
- 幂等：同一任务重复执行不产生重复数据；
- 一致性：注入 PG/ES 单边失败后可自动或手工恢复；
- 测试：Parser 契约、Chunk Snapshot、Worker 集成测试通过；
- 运维：提供单文档和整库 reindex 命令。

**阶段成果**

`milestone-03-ingestion-platform`：完成目标架构中的知识接入、文档解析、结构化切块、索引构建和 Celery 异步任务。

## 阶段 4 详细设计：混合检索、多知识库与两阶段 RRF

### 第 20 篇：BM25 到底解决了向量检索的什么问题

**学习目标**

- 理解关键词检索与语义检索的互补关系；
- 能使用失败案例决定是否需要 Hybrid。

**具体大纲**

1. TF、IDF、文档长度归一化直觉；
2. 专有名词、编号、错误码和人名检索；
3. 向量擅长语义改写，BM25 擅长词面命中；
4. 中文分词对 BM25 的影响；
5. TopK、Recall 和噪声；
6. 两路结果不可直接比较分数；
7. 建立 Vector/BM25 对照问题集。

**实战任务**

- 设计十个向量优势和十个 BM25 优势问题；
- 输出两路命中差异；
- 定义 Hybrid 第一版验收数据集。

**本篇完成定义**

- 能用数据说明为什么项目需要 BM25，而非只说“混合更好”。

### 第 21 篇：Elasticsearch + IK 中文 BM25 索引

**学习目标**

- 构建真正适用于中文的关键词索引；
- 理解 mapping 创建后为何不能随意修改 analyzer。

**具体大纲**

1. Index、Document、Mapping 和 Analyzer；
2. standard 与 IK Smart/Max Word；
3. text、keyword 和 metadata；
4. heading 权重和 multi_match；
5. kb_id/doc_id filter；
6. bulk upsert、refresh 和别名；
7. analyzer 变更与重建索引。

**实战任务**

- 构建带 IK 的 ES 镜像；
- 创建中文 mapping；
- 实现 KeywordSearchPort 和 bulk upsert。

**本篇完成定义**

- `_analyze` 能展示预期中文分词；
- 中文专有名词测试显著优于 standard analyzer。

### 第 22 篇：并行召回与单路失败降级

**学习目标**

- 减少两路串行延迟；
- 正确表达正常空结果和异常降级。

**具体大纲**

1. 串行与并行召回的延迟模型；
2. `gather(return_exceptions=True)` 的类型处理；
3. 每路独立超时；
4. 正常零命中不等于服务失败；
5. vector_failed、bm25_failed 和 degraded_reason；
6. 两路都失败的错误语义；
7. 结构化检索阶段日志。

**实战任务**

- 实现每 KB 两路并行召回；
- 为慢查询设置独立 timeout；
- 编写正常空、单路异常、双路异常测试。

**本篇完成定义**

- 单路失败仍返回另一结果；
- 响应准确区分 empty、degraded 和 failed。

### 第 23 篇：RRF——为什么排名融合比直接相加分数稳定

**学习目标**

- 掌握不同分数空间的安全融合方式；
- 能解释 RRF_K 对头部和尾部的影响。

**具体大纲**

1. Cosine 与 BM25 分数不可直接加权；
2. Rank-Based Fusion；
3. `1/(k+rank)` 手算示例；
4. 同一 chunk 在两路命中的累加；
5. doc_id/chunk_id 去重键；
6. RRF_K 参数实验；
7. 保留原始分数用于调试。

**实战任务**

- 编写纯函数 `rrf_fuse`；
- 用表格手算结果并与程序对照；
- 覆盖空列表、重复项和稳定排序。

**本篇完成定义**

- RRF 为无外部依赖、可穷举测试的领域函数；
- 调试响应保留两路原始分数。

### 第 24 篇：多知识库联合检索与跨库公平融合

**学习目标**

- 防止大知识库在全局 TopK 中天然占优；
- 实现库内融合再跨库融合的两阶段策略。

**具体大纲**

1. 全部 KB 一次向量查询的偏置；
2. per-KB CandidateK；
3. 库内 Vector/BM25 RRF；
4. 跨库 RRF 和全局去重；
5. 同一文档跨 KB 的身份问题；
6. 并发上限和部分 KB 失败；
7. kb_name 和来源展示。

**实战任务**

- 实现 `_retrieve_per_kb`；
- 实现 `cross_kb_rrf_fuse`；
- 前端支持多库选择和来源 Badge。

**本篇完成定义**

- 小知识库的高相关结果不会被大库完全淹没；
- 单库和多库使用同一响应模型。

### 阶段 4 融合实战：Hybrid Retrieval Lab

**用户故事**

用户在检索调试台选择多个知识库，切换 Vector/BM25/Hybrid，查看各路候选、融合排名、来源和降级状态。

**融合任务**

1. 为阶段 3 的所有 chunk 双写 ES；
2. 实现三种检索模式和多 KB；
3. 构建两阶段 RRF；
4. 调试台展示每阶段候选和耗时；
5. 使用固定问题集对比三种模式；
6. 主动关闭 ES 验证降级。

**细化验收**

- 检索：Vector/BM25/Hybrid 结果可独立观察；
- 融合：手算 RRF 案例与代码完全一致；
- 多库：至少三个 KB 并行且来源正确；
- 鲁棒：ES 或单 KB 失败仍返回可用结果；
- 性能：Hybrid P95 不接近两路耗时之和；
- 评测：保存三种模式的第一份对比报告。

**阶段成果**

`milestone-04-hybrid-retrieval`：完成向量、BM25、Hybrid、RRF 和多知识库联合检索。

## 阶段 5 详细设计：语义优化与 LLM Rerank

### 第 25 篇：Query Rewrite——什么时候改写，什么时候保持原问题

**学习目标**

- 把 Query Rewrite 当成可判断、可回退的优化，而不是必经 LLM；
- 避免改写改变用户意图。

**具体大纲**

1. 口语、省略、指代和歧义；
2. 清晰实体查询为什么不应改写；
3. KB name、description、rewrite_hint；
4. 一次调用完成判断和改写；
5. JSON Schema 与多层防御解析；
6. 超时、内容异常和意图漂移；
7. raw/effective/search query 三段模型。

**实战任务**

- 实现 RewritePort；
- 准备应改写/不应改写/危险改写数据集；
- 响应展示改写原因和耗时。

**本篇完成定义**

- 改写失败永远回退原问题；
- 原问题全程保留用于日志和反馈。

### 第 26 篇：知识库词表与同义词扩展

**学习目标**

- 提升领域缩写和内部术语的召回；
- 控制同义词扩展带来的 Query 噪声。

**具体大纲**

1. 同义词、别名、缩写和上位词区别；
2. `terms + expand` 数据模型；
3. 精确匹配、大小写和最长词优先；
4. 多 KB 词表合并与去重；
5. 文档索引完成后自动抽取术语；
6. 人工审核与词表版本；
7. 扩展数量上限和噪声测试。

**实战任务**

- 实现 SynonymExpander；
- 增加词表维护脚本/API；
- Worker 成功后触发术语草稿生成。

**本篇完成定义**

- 生产和消费双方使用同一数据结构；
- 自动生成内容未经策略允许不会直接污染正式词表。

### 第 27 篇：LLM Rerank——候选池、TopN 与防御式解析

**学习目标**

- 使用 LLM 判断 Query 与 Chunk 的真实相关性；
- 控制候选数量、上下文长度和调用成本。

**具体大纲**

1. Recall 阶段与 Precision 阶段；
2. CandidateK、max_candidates 和 TopN；
3. chunk_id、score、reason 的结构化输出；
4. 截断 Chunk 但保留标题；
5. 缺失、重复、越界 ID 的清洗；
6. LLM 失败回退 RRF；
7. Rerank Cache 和内容版本失效。

**实战任务**

- 实现 LLMRerankProvider；
- 构造噪声候选验证重排；
- 记录重排前后位置变化和调用成本。

**本篇完成定义**

- Rerank 不能创造候选池外的 chunk；
- 任意解析失败不会丢失原始结果。

### 第 28 篇：Speed、Balanced、Quality 三档检索策略

**学习目标**

- 把复杂参数封装成用户可理解的质量档位；
- 明确 Profile 与自定义模式的边界。

**具体大纲**

1. Speed：向量、少候选、无 LLM；
2. Balanced：Hybrid + RRF；
3. Quality：Rewrite + Hybrid + Rerank；
4. 三档统一最终 Top5；
5. 请求参数与服务端预设优先级；
6. Custom 参数校验；
7. 前端档位说明和延迟预期。

**实战任务**

- 建立 Profile Preset；
- 返回 effective policy；
- 调试台展示每档实际启用组件。

**本篇完成定义**

- 用户不能通过多余参数绕过 Profile 策略；
- 同档策略在 API 和前端含义一致。

### 第 29 篇：语义缓存与完整降级策略

**学习目标**

- 对相似 Query 复用昂贵的 LLM 结果；
- 明确缓存正确性和失效条件。

**具体大纲**

1. Exact Cache 与 Semantic Cache；
2. Query Embedding 相似阈值；
3. 按 KB/租户隔离缓存；
4. TTL、LRU 和最大条目；
5. 文档/词表/Prompt 版本失效；
6. Cache Hit 的观测；
7. Rewrite、Rerank、Embedding 分层降级。

**实战任务**

- 实现 Rewrite/Rerank Semantic Cache；
- 上传或更新 KB 后清理缓存；
- 编写跨租户不可命中测试。

**本篇完成定义**

- 缓存不会跨租户泄漏；
- 命中缓存不会改变输出契约。

### 阶段 5 融合实战：Semantic Retrieval Profiles

**用户故事**

用户用同一个问题切换速度、均衡和质量档位，观察 Query 变化、同义词、融合候选、Rerank 结果、耗时和成本。

**融合任务**

1. 串联 Rewrite → Synonym → Hybrid → RRF → Rerank；
2. 保留 raw/effective/search Query；
3. 加入缓存和版本失效；
4. 前端展示阶段详情；
5. 对固定集执行三档评测；
6. 注入 LLM 失败验证回退。

**细化验收**

- 功能：三档策略与设计一致且统一 Top5；
- 质量：至少给出各档 Precision/Recall 初始数据；
- 性能：给出 P50/P95 和模型调用数；
- 缓存：同义 Query 可命中，跨租户不可命中；
- 鲁棒：Rewrite/Rerank 失败不阻断检索；
- 解释：前端能显示最终 Query 为什么变化。

**阶段成果**

`milestone-05-semantic-optimization`：至此完成图 06 中主要 RAG 检索技术优化，形成可单独交付的核心 RAG 路线。

## 阶段 6 详细设计：多租户、权限、套餐与服务化

### 第 30 篇：API Key 多租户鉴权与密钥安全

**学习目标**

- 理解租户、用户、API Key 三种身份概念；
- 实现适合服务间调用的最小多租户鉴权。

**具体大纲**

1. Tenant 与 User 的区别；
2. API Key 的生成、前缀和只展示一次；
3. 数据库只保存 SHA-256 哈希；
4. active、revoked、expires_at；
5. Bearer Token 解析与 TenantContext；
6. Key 轮换和审计；
7. 本地免鉴权模式的安全边界。

**实战任务**

- 实现 Tenant/API Key 表和 Repository；
- 编写创建、吊销和轮换脚本；
- 实现 `/v1/auth/me`。

**本篇完成定义**

- API Key 原文不进入数据库和日志；
- 无效、过期和吊销 Key 返回明确错误。

### 第 31 篇：租户隔离必须深入到 Repository

**学习目标**

- 防止仅靠 Router 校验造成水平越权；
- 让租户约束成为数据访问的默认条件。

**具体大纲**

1. IDOR 水平越权；
2. `get(id)` 与 `get(id, tenant_id)`；
3. KB、Document、Chunk、Log、Feedback 隔离；
4. 创建和更新时的 tenant_id；
5. 联合检索的批量归属校验；
6. 404 与 403 的信息泄漏取舍；
7. 恶意租户 E2E 测试。

**实战任务**

- 重构所有 Repository 查询；
- 建立租户 A/B 数据夹具；
- 对读取、修改、删除、反馈分别做越权测试。

**本篇完成定义**

- 删除 Router 的重复校验后，Repository 仍不会泄漏跨租户数据；
- 日志查询同样受租户约束。

### 第 32 篇：Free、Standard、Pro 套餐设计

**学习目标**

- 将功能权限和资源上限集中建模；
- 避免套餐判断散落在业务代码。

**具体大纲**

1. Feature 与 Limit 的区别；
2. allowed_profiles、hybrid、rewrite、rerank；
3. max_kb、max_docs、max_kb_per_retrieve；
4. Plan Resolver 和服务端 Preset；
5. 套餐升级立即生效；
6. 未知套餐的安全默认值；
7. 前端只展示服务端返回能力。

**实战任务**

- 实现 PlanPreset/PlanContext；
- 为路由增加能力门禁；
- 前端按能力置灰并展示原因。

**本篇完成定义**

- 请求参数不能绕过套餐天花板；
- 所有套餐规则有表驱动测试。

### 第 33 篇：Redis 限流与数据库配额

**学习目标**

- 区分流量控制和资源容量控制；
- 正确处理并发请求下的原子性。

**具体大纲**

1. QPS、日配额和资源配额；
2. Redis INCR + EXPIRE 的原子问题；
3. Lua/事务实现可靠计数；
4. 成功后计数还是请求前计数；
5. 数据库 KB/文档/PROCESSING 配额；
6. 并发上传竞态与锁；
7. Redis 故障时 fail-open/fail-closed。

**实战任务**

- 实现 QPS 和日配额；
- 实现 KB、文档和并发索引配额；
- 编写并发压测验证上限。

**本篇完成定义**

- 并发下计数不会明显超卖；
- 429 响应说明具体限制和重试建议。

### 阶段 6 融合实战：Multi-tenant RAG SaaS

**用户故事**

两个组织共享同一套 ContextForge 服务，但拥有独立知识库、配置、日志、套餐和用量；任何一方都无法看到另一方数据。

**融合任务**

1. 创建 tenant_free、tenant_standard、tenant_pro；
2. 为每个租户生成 API Key；
3. 上传相同文件名但不同内容；
4. 验证所有资源和检索隔离；
5. 展示不同套餐的功能门禁；
6. 触发 QPS、日配额和文档配额。

**细化验收**

- 隔离：跨租户读写删、检索和反馈全部失败；
- 安全：数据库和日志中没有 API Key 原文；
- 套餐：三档功能和上限与预设一致；
- 并发：压测下配额行为可预测；
- 前端：显示当前租户、套餐、用量和禁用原因；
- 运维：支持创建租户、轮换 Key、修改套餐。

**阶段成果**

`milestone-06-multi-tenant-platform`：项目从单用户工具升级为具备客户隔离和资源治理的 RAG 中台。

## 阶段 7 详细设计：Langfuse、反馈与可回归评测

### 第 34 篇：设计一条完整的 RAG Trace

**学习目标**

- 让一次请求的输入、变换、候选、耗时和结果全部可追踪；
- 区分本地业务日志和分布式 Trace。

**具体大纲**

1. request_id、log_id、trace_id 的职责；
2. Trace 与 Span 树；
3. QueryProcessing、Vector、BM25、RRF、Rerank、Generate Span；
4. 记录摘要而不是泄漏全文；
5. latency、candidate count、token、cost；
6. trace_id 全链路显式传递；
7. 日志保留周期和清理。

**实战任务**

- 定义 Trace Schema；
- 扩展 retrieve_logs；
- 在 API 响应中返回 log_id/trace_id。

**本篇完成定义**

- 任一低分反馈可定位到各阶段输入输出；
- 敏感内容遵循日志开关和截断规则。

### 第 35 篇：接入 Langfuse，但不能让它阻塞业务

**学习目标**

- 建立外部可观测旁路；
- 保证 Langfuse 异常不影响主链路。

**具体大纲**

1. Langfuse Project、Trace、Span、Generation、Score；
2. 自托管 Compose 和密钥；
3. ObservabilityPort 与 SDK 隔离；
4. 同步写、异步写和 flush；
5. SDK 异常、超时和队列满；
6. PII/Secret 脱敏；
7. disabled 模式的 Noop 实现。

**实战任务**

- 部署 Langfuse；
- 写入完整 Trace 和模型 Generation；
- 停止 Langfuse 验证主请求仍成功。

**本篇完成定义**

- 可在 UI 看到一次完整检索；
- Langfuse 不可用时只有观测丢失，没有业务失败。

### 第 36 篇：用户反馈如何进入质量闭环

**学习目标**

- 将用户评分与真实检索请求安全关联；
- 让低分案例进入后续评测数据集。

**具体大纲**

1. score、comment 和可选标签；
2. 为什么不能仅凭 trace_id 接受反馈；
3. tenant_id + log_id + trace_id 三重归属；
4. 评分边界与重复提交；
5. Langfuse Score 和本地留底；
6. 前端反馈状态；
7. 低分案例导出和人工审核。

**实战任务**

- 实现 Feedback API；
- 接入五星和备注 UI；
- 导出低分问题、检索上下文和来源。

**本篇完成定义**

- 伪造其他租户 log_id 无法提交；
- 新检索不会错误复用上一次反馈状态。

### 第 37 篇：Golden Set 版本管理与 RAGAS

**学习目标**

- 建立可重复的离线质量基准；
- 理解 RAGAS 指标能说明什么、不能说明什么。

**具体大纲**

1. question、ground_truth、expected sources；
2. 数据来源、审核者和版本；
3. train/dev/test 分离；
4. context precision/recall；
5. LLM Judge 的不稳定性；
6. 空答案和失败请求处理；
7. 数据集变更与报告可比性。

**实战任务**

- 创建 v1 Golden Set；
- 实现批量调用 Retrieve/Answer；
- 输出逐 Case 和汇总 RAGAS 结果。

**本篇完成定义**

- 同一配置可重复运行；
- 报告记录数据集、代码和配置版本。

### 第 38 篇：单变量消融实验与统一质量报告

**学习目标**

- 用实验而不是感觉判断优化价值；
- 同时观察质量、延迟和成本。

**具体大纲**

1. Baseline 和单变量原则；
2. Vector → +Rewrite → +Synonym → +BM25 → +RRF → +Rerank；
3. Precision、Recall 和分布；
4. P50/P95、模型调用数、Token、成本；
5. 显著性与小数据集误导；
6. 退化 Case 和错误分类；
7. 报告自动生成和历史对比。

**实战任务**

- 实现配置矩阵运行器；
- 输出 Markdown/JSON 报告；
- 为性能或质量回退设置阈值。

**本篇完成定义**

- 每项优化都有独立增益数据；
- 无收益或负收益也如实记录。

### 阶段 7 融合实战：Retrieval Quality Lab

**用户故事**

一次线上低分反馈可以被追踪、导出、加入 Golden Set、重跑多个配置，并生成可比较报告。

**融合任务**

1. 提交一条真实检索和反馈；
2. 从 Langfuse 与本地日志复盘；
3. 导出为待审核 Case；
4. 人工补全 ground truth 和 expected sources；
5. 执行六组消融配置；
6. 生成质量、延迟和成本报告。

**细化验收**

- 追踪：API、DB、Langfuse 和反馈 ID 可关联；
- 旁路：关闭 Langfuse 主业务继续成功；
- 数据：Golden Set 版本、来源和审核信息完整；
- 报告：Precision、Recall、P95、Token、调用数齐全；
- 回归：低于阈值时 CI 能发出失败或警告；
- 真实性：`eval/reports` 保存真实运行结果而非手写数字。

**阶段成果**

`milestone-07-evaluation-loop`：完成可观测、可反馈、可评测、可回归的完整 RAG 中台路线。

## 阶段 8 详细设计：文档关系图与可信证据 RAG

### 第 39 篇：从结构化 Chunk 构建轻量文档关系图

**学习目标**

- 利用已有结构元数据恢复被切块拆散的上下文；
- 在引入图数据库前判断 PostgreSQL 是否已足够。

**具体大纲**

1. Chunk 独立检索丢失的章节语义；
2. parent/child、previous/next、same_section；
3. 显式引用和定义关系；
4. Edge 的 source、target、type、weight；
5. JSONB、关系表和图数据库比较；
6. 索引阶段生成关系；
7. reindex 时关系边的版本和清理。

**实战任务**

- 设计 ChunkRelation；
- 从 heading_path 和顺序生成关系；
- 提供邻居查询 API 和关系可视化样例。

**本篇完成定义**

- 任一结构化 chunk 能查到父章节和相邻内容；
- 关系不会跨租户或错误跨文档。

### 第 40 篇：关系候选注入与上下文恢复

**学习目标**

- 在不重新搜索全库的前提下补齐必要上下文；
- 防止关系扩展导致上下文无限膨胀。

**具体大纲**

1. 主召回候选与关系候选分层；
2. 标题、定义、步骤前后文恢复；
3. 一跳和多跳扩展风险；
4. 每种关系的权重和配额；
5. 去重、顺序和原文拼接；
6. 关系候选二次评分；
7. 恢复失败回退原始 TopK。

**实战任务**

- 实现 RelationExpander；
- 为不同关系设置独立预算；
- 对步骤类和定义类问题做前后对照。

**本篇完成定义**

- 扩展候选数量有硬上限；
- 原始主命中不会被关系候选静默替换。

### 第 41 篇：把复杂问题拆成必要证据点

**学习目标**

- 从“给问题找几个 chunk”升级为“为每个结论寻找必要证据”；
- 建立可检查的 Evidence Plan。

**具体大纲**

1. 单点、多要点和多跳问题；
2. Atomic Claim 与 Sub-question；
3. 必要证据、辅助证据和可选背景；
4. EvidencePoint 的状态机；
5. 子问题间依赖；
6. 过度拆分和遗漏要点；
7. 结构化 Plan 输出校验。

**实战任务**

- 定义 EvidencePlan/EvidencePoint；
- 准备十个复杂问题及人工要点；
- 评测分解覆盖率和冗余率。

**本篇完成定义**

- 每个要点都能独立检索和判定完整性；
- 分解失败时可回退普通检索。

### 第 42 篇：候选证据校验、冲突检测与上下文压缩

**学习目标**

- 区分“相关内容”和“真正支持结论的证据”；
- 在保留引用能力的前提下压缩上下文。

**具体大纲**

1. relevant、support、refute、unknown；
2. 规则校验与 LLM Judge 的组合；
3. 核心和辅助证据；
4. 冲突证据并存；
5. Evidence Confidence 与来源质量；
6. Extractive Compression 和原文偏移；
7. 校验/压缩失败不影响原始检索。

**实战任务**

- 实现 EvidenceValidator；
- 构造支持、反驳、无关三类样本；
- 实现带 source offsets 的压缩结果。

**本篇完成定义**

- 压缩文本可以定位回原文；
- 冲突证据不会被模型静默合并成确定结论。

### 第 43 篇：生成可回溯引用并评测引用质量

**学习目标**

- 让最终答案的每个关键 Claim 都有合法证据；
- 建立证据 RAG 的专用评测指标。

**具体大纲**

1. Claim、Evidence、Citation 三者关系；
2. 句级或要点级引用；
3. 后端验证引用 ID；
4. Unsupported Claim 检测；
5. Evidence Coverage；
6. Citation Precision/Recall；
7. 引用正确但答案错误的边界情况。

**实战任务**

- 实现 Citation Assembler 和 Validator；
- 前端点击引用打开原文位置；
- 扩展 Golden Set 的 expected evidence。

**本篇完成定义**

- 不存在的引用无法进入最终响应；
- 指标能区分“有引用”和“引用真的支持结论”。

### 阶段 8 融合实战：Trusted Evidence QA

**用户故事**

用户提出一个包含多个条件的问题。系统展示拆解要点、每个要点的核心/辅助证据、完整性状态、冲突信息和最终带引用回答。

**融合任务**

1. 从阶段 3 的 chunk 元数据生成关系图；
2. 主召回后执行受预算约束的关系恢复；
3. 将复杂问题拆成 Evidence Points；
4. 对每点独立检索、校验和压缩；
5. 根据完整性门禁生成答案或拒答；
6. 前端展示证据矩阵和引用跳转。

**细化验收**

- 关系：章节、顺序和显式引用可查询；
- 分解：固定复杂问题集的要点覆盖率达到预设阈值；
- 证据：support/refute/unknown 区分正确；
- 引用：所有 ID 合法并可定位原文；
- 拒答：缺少必要证据时不输出确定结论；
- 评测：输出 Coverage、Citation Recall 和 Unsupported Claim Rate；
- 降级：关系或证据组件失败时仍返回普通 RAG 结果。

**阶段成果**

`milestone-08-trusted-evidence-rag`：普通 TopK RAG 升级为能够解释、验证和引用的可信证据系统。

## 阶段 9 详细设计：从工具调用到受控 Agentic Research

### 第 44 篇：Workflow、Tool Calling 与 Agent 到底有什么区别

**学习目标**

- 避免把所有 LLM 调用都称为 Agent；
- 完成第一个边界清晰的工具调用 Agent。

**具体大纲**

1. 确定性 Workflow 与自主决策；
2. Function/Tool Calling 协议；
3. Tool Schema 和参数校验；
4. ReAct 的 Thought/Action/Observation 思想；
5. 工具异常如何返回模型；
6. 工具权限和租户上下文；
7. 哪些场景根本不需要 Agent。

**实战任务**

- 封装 `search_kb` 工具；
- 让 Agent 判断是否需要搜索；
- 限制最多一次工具调用并记录 Trace。

**本篇完成定义**

- 工具不能由模型传入 tenant_id 越权；
- 普通问题和需要检索的问题行为可预测。

### 第 45 篇：用状态机实现一个可调试的多工具 Agent

**学习目标**

- 将 Agent 从隐式循环升级为显式状态和转移；
- 为失败、取消和完成建立确定终点。

**具体大纲**

1. AgentState 包含哪些数据；
2. Plan、Search、Inspect、Answer、Finish Node；
3. 条件边和最大步数；
4. Tool Observation 写回状态；
5. Retry 与不可重试错误；
6. Checkpoint 和恢复；
7. 状态机单元测试。

**实战任务**

- 实现 search/inspect/answer 三工具状态机；
- 输出每一步状态快照；
- 验证最大步数和取消。

**本篇完成定义**

- 不存在无限 while 循环；
- 每条路径最终进入 completed、failed 或 cancelled。

### 第 46 篇：多要点与多跳问题的查询分解

**学习目标**

- 为 Research Agent 建立可执行计划；
- 区分可并行和有依赖的子问题。

**具体大纲**

1. 多要点、多约束和多跳；
2. SubQuestion、Dependency 和 ExpectedEvidence；
3. DAG 校验和环检测；
4. 并行组与串行组；
5. 查询分解的粒度；
6. Plan 修正与人工可读性；
7. 计划失败回退证据 RAG。

**实战任务**

- 定义 ResearchPlan Schema；
- 对固定复杂问题生成 DAG；
- 和人工 Plan 比较覆盖率。

**本篇完成定义**

- 计划无环、规模受限；
- 每个子问题都有预期证据类型。

### 第 47 篇：共享证据池、并行检索与全局去重

**学习目标**

- 并行执行独立研究任务；
- 避免不同子问题重复消耗检索和模型预算。

**具体大纲**

1. TaskGroup 和结构化并发；
2. 每子问题独立超时；
3. Shared Evidence Pool；
4. doc/chunk/claim 三级去重；
5. 同一证据支持多个要点；
6. 部分子任务失败；
7. 全局并发和速率限制。

**实战任务**

- 实现 ResearchExecutor；
- 并行运行无依赖子问题；
- 聚合覆盖矩阵和失败状态。

**本篇完成定义**

- 单子任务失败不取消所有独立任务；
- 同一证据不会重复进入模型上下文。

### 第 48 篇：最多一轮补证——预算、门禁与合法证据

**学习目标**

- 允许 Agent 弥补证据缺口，同时保持可控；
- 防止自主研究演变成无限搜索。

**具体大纲**

1. missing、weak、conflict 三类补证原因；
2. 补证 Query 如何基于缺口生成；
3. 最多一轮的状态门禁；
4. 模型次数、Token、检索次数、时间预算；
5. BudgetExceeded；
6. 合法证据判定；
7. 证据仍不足时的拒答模板。

**实战任务**

- 实现 Coverage Inspector；
- 实现一次 Supplement Node；
- 为预算耗尽和补证失败编写测试。

**本篇完成定义**

- 补证路径不可能进入第二轮；
- 每次 Research 响应包含预算使用明细。

### 第 49 篇：Research SSE 与前端过程可视化

**学习目标**

- 让长时间 Research 过程对用户透明；
- 正确处理事件重放、取消和最终结果。

**具体大纲**

1. Research Job 与同步请求的区别；
2. planned、searching、evidence_found、validating、supplementing、answering；
3. 事件 ID、顺序和持久化；
4. SSE 重连与 Last-Event-ID；
5. 用户取消和后端 Task 取消；
6. React 时间线和证据卡片；
7. 结束后的 Trace、成本和引用摘要。

**实战任务**

- 实现 Research Job API；
- 构建 SSE Event 模型；
- 完成前端时间线、中止和引用跳转。

**本篇完成定义**

- 页面刷新后可恢复已持久化事件；
- Cancelled Job 不继续调用模型。

### 阶段 9 融合实战：Controlled Agentic Research

**用户故事**

用户提交一个多要点、多跳问题，系统展示研究计划，并行收集证据，对缺口最多补证一次，最终只基于合法证据生成带引用答案。

**融合任务**

1. 将阶段 8 的 Evidence Pipeline 封装为 Agent 工具；
2. 构建显式 Research 状态机；
3. 生成并验证子问题 DAG；
4. 并行执行无依赖任务；
5. 评估覆盖率并最多补证一次；
6. 通过 SSE 展示全过程并允许取消。

**细化验收**

- 控制：最大步骤、调用数、Token、时间和补证轮次均有硬上限；
- 并发：独立子问题并行，有依赖问题按序；
- 证据：答案只引用已验证证据；
- 失败：局部失败可部分回答，关键证据不足则拒答；
- 观测：每个 Node、Tool 和模型调用进入 Langfuse；
- 前端：计划、进度、证据、预算、答案均可观察；
- 评测：复杂问题集输出成功率、覆盖率、引用质量、P95 和成本。

**阶段成果**

`milestone-09-agentic-research`：完成目标图中的 Agent 中台服务、可信证据编排和受控 Agentic Research。

## 阶段 10 详细设计：鲁棒性、性能、安全与最终交付

### 第 50 篇：为 RAG 建立逐层降级矩阵

**学习目标**

- 将零散 try/except 升级为明确的服务质量策略；
- 区分可降级、部分成功和必须失败。

**具体大纲**

1. Dependency Criticality；
2. Rewrite、Synonym、Rerank、Langfuse 旁路；
3. ES 与 Vector 单路降级；
4. Embedding 失败转 BM25 的前提；
5. 多 KB 部分成功；
6. Evidence/Agent 降级到普通 RAG；
7. degraded、failed、empty 响应语义。

**实战任务**

- 建立故障—行为矩阵；
- 将降级策略写成自动测试；
- 前端展示降级而非统一报“网络错误”。

**本篇完成定义**

- 每个外部依赖故障都有预期行为；
- 正常空结果不会误报故障。

### 第 51 篇：混沌测试——主动关闭模型、ES、Redis 和 Worker

**学习目标**

- 用可重复故障注入验证降级承诺；
- 检查恢复后的数据一致性。

**具体大纲**

1. Chaos Test 与普通异常 Mock；
2. 服务停止、超时、错误响应和网络抖动；
3. 关闭 ES、Redis、Embedding、LLM、Worker、Langfuse；
4. 并发故障组合；
5. 恢复后的积压任务；
6. 数据一致性检查；
7. 自动输出 Robustness Report。

**实战任务**

- 实现一键故障注入脚本；
- 为每种依赖断开并恢复；
- 记录响应、日志、状态和恢复时间。

**本篇完成定义**

- 报告证明降级矩阵真实成立；
- 恢复后不存在永久 PROCESSING 或孤儿数据。

### 第 52 篇：RAG 性能与成本优化

**学习目标**

- 使用数据定位瓶颈；
- 在吞吐、延迟、质量和成本间做工程取舍。

**具体大纲**

1. 索引链与查询链性能模型；
2. Batch Embedding 和并发上限；
3. DB/ES/HTTP 连接池；
4. CandidateK、Rerank 数量和 Token；
5. Cache Hit Rate；
6. P50/P95/P99 和吞吐；
7. 容量规划与成本估算。

**实战任务**

- 使用 Locust/k6 或等价工具压测；
- 添加阶段级耗时指标；
- 对最大瓶颈做一次可量化优化。

**本篇完成定义**

- 报告包含优化前后数据；
- 不以牺牲显著质量换取未说明的速度。

### 第 53 篇：RAG 安全加固

**学习目标**

- 覆盖传统 Web 安全和 LLM 特有风险；
- 建立从上传到回答的安全边界。

**具体大纲**

1. 文件类型伪造、路径穿越和恶意文档；
2. API Key、Secret 和日志脱敏；
3. 多租户越权；
4. Prompt Injection 与文档指令隔离；
5. 引用欺骗和来源可信度；
6. 模型输出内容安全；
7. 依赖漏洞、镜像和最小权限。

**实战任务**

- 编写攻击样本和安全测试；
- 增加上传沙箱/限制；
- 对依赖和镜像执行扫描。

**本篇完成定义**

- 高风险发现有修复或明确接受说明；
- 恶意文档不能覆盖系统指令或越权读取。

### 第 54 篇：最终发布——Docker Compose、运维文档与项目答辩

**学习目标**

- 把项目交付给一个不了解内部实现的人；
- 用架构、指标和故障案例证明作品质量。

**具体大纲**

1. app、worker、beat、db、ES+IK、Redis、Langfuse；
2. migrate job 和启动顺序；
3. liveness、readiness 和依赖健康；
4. 配置、Secret、数据卷和备份；
5. reindex、日志清理和故障排查；
6. Demo 数据和演示脚本；
7. 架构答辩、ADR、指标和已知限制。

**实战任务**

- 从空环境执行一键部署；
- 制作五分钟 RAG 和十分钟 Research Demo；
- 整理最终 README、运维手册和项目报告。

**本篇完成定义**

- 第三方仅按 README 可以启动和复现演示；
- 两张目标图的每个能力都有代码、测试和运行证据。

### 阶段 10 融合实战：Production Release Candidate

**实战场景**

把前九个阶段持续演进的同一个 ContextForge 发布为候选版本，并接受功能、质量、故障、安全、部署和答辩六类验收。

**融合任务**

1. 冻结 API 和数据库版本；
2. 运行全量单元、集成、E2E、评测、压测和安全检查；
3. 执行故障注入并保存报告；
4. 从空数据卷部署并导入 Demo 数据；
5. 演示普通 RAG、可信证据 RAG 和 Agentic Research；
6. 完成目标能力矩阵最终签字。

**细化验收**

- 功能：两张图中的所有功能都能从 UI 或 API 实际触发；
- 架构：代码边界与文档一致，无幽灵模块；
- 数据：migration、备份、恢复、reindex 可执行；
- 质量：真实 Golden Set 报告可复现；
- 性能：明确测试环境、并发量、P95 和容量边界；
- 鲁棒：降级矩阵通过混沌测试；
- 安全：租户隔离、Secret、上传和 Prompt Injection 通过检查；
- 部署：新机器按 README 一次成功；
- 答辩：能解释关键取舍、失败经历和优化数据。

**阶段成果**

`milestone-10-production-release`：一个可部署、可演示、可评测、可解释、可用于面试答辩的完整 RAG 与 Agent 中台。

---

# 9. 阶段实战如何逐步合并成最终中台

每个阶段不是独立练习，而是在同一套 API、数据模型和前端上增加能力：

| 里程碑 | 新增能力 | 保留并升级的既有能力 |
|---|---|---|
| M0 工程基线 | 构建、测试、迁移、能力矩阵 | 修复原始项目 |
| M1 最小 RAG | 向量检索、流式回答、引用 | 使用 M0 质量门禁 |
| M2 RAG API | 六边形架构、Repository、Docker | 重构 M1，不重写功能 |
| M3 知识接入 | 多格式、结构化切块、Celery | M2 API 接入异步索引 |
| M4 Hybrid | BM25、RRF、多库 | 复用 M3 产生的 chunk |
| M5 语义优化 | Rewrite、Synonym、Rerank、Profile | 包装 M4 检索管线 |
| M6 多租户 | 鉴权、隔离、套餐、配额 | 给 M1～M5 所有资源加租户边界 |
| M7 质量闭环 | Trace、反馈、Golden Set、RAGAS | 观察并评测全部既有阶段 |
| M8 可信证据 | 关系恢复、证据校验、引用评测 | 使用 M5 检索和 M7 评测 |
| M9 Research Agent | 状态机、并行研究、一轮补证 | 将 M8 证据能力封装为工具 |
| M10 发布 | 降级、压测、安全、部署 | 对 M0～M9 做生产级收口 |

最终项目不是十一个项目拼接，而是同一个系统的十一次可运行升级。每个里程碑都必须能够独立打标签、启动和演示，因此学习过程中始终有可见成果。
