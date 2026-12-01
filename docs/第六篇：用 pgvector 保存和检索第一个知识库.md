# 用 pgvector 保存和检索第一个知识库

> 所属阶段：阶段 1——先跑通一个最小但完整的 RAG  
> 前置文章：[第五篇：Embedding、余弦相似度与 TopK](./%E7%AC%AC%E4%BA%94%E7%AF%87%EF%BC%9AEmbedding%E3%80%81%E4%BD%99%E5%BC%A6%E7%9B%B8%E4%BC%BC%E5%BA%A6%E4%B8%8E%20TopK.md)  
> 面向读者：已经理解向量、距离和 TopK，但还没有把向量可靠保存到数据库的开发者  
> 本篇产物：一个 PostgreSQL + pgvector 实例、KnowledgeBase/Document/Chunk 三张最小表、一个异步向量 Repository、两知识库隔离测试，以及精确扫描与 HNSW 查询计划对比报告  
> 预计学习时间：6～9 小时，包含数据库启动、迁移、集成测试和查询计划实验

## 前言

第四篇中，Chunk 和向量保存在 Python 列表里：

```text
list[tuple[Chunk, list[float]]]
```

第五篇又把这组向量背后的模型、维度、前处理、归一化和距离函数定义成了明确的索引契约。

现在还有一个最直接的问题：

> 程序退出以后，向量就消失了。

内存列表适合帮助我们看清 RAG 数据流，却不是知识库。它无法支持：

- 程序重启后继续检索；
- 多篇文档持续写入；
- 只查询指定知识库；
- 用事务保证 Document 与 Chunk 一致更新；
- 在数据量增长后使用向量索引；
- 用 SQL 和查询计划解释检索行为。

本篇将第四篇的：

```text
Python 列表遍历全部向量
```

替换为：

```text
PostgreSQL 表持久化 Chunk
→ pgvector 保存固定维度向量
→ SQL 计算 Cosine Distance
→ WHERE 限定 KnowledgeBase
→ ORDER BY Distance ASC
→ LIMIT TopK
```

我们仍然不引入 FastAPI、Celery、复杂领域架构和多租户。第六篇只完成一件事：建立第一个能重启、能隔离、能解释查询计划的持久化向量知识库。

---

## 1. 先看本篇完成后的效果

启动 PostgreSQL 后，第一次执行索引命令：

```bash
cd study
uv run python 06/pgvector_demo.py index 06/data/refund-policy.md
```

预期看到的是本机真实输出，而不是文章预先填写的固定耗时：

```text
[database] pgvector=...
[knowledge_base] id=... name=refund-policy dimension=512
[document] source=refund-policy.md sha256=...
[index] chunks=... elapsed_ms=...
```

然后检索：

```bash
uv run python 06/pgvector_demo.py search "商品有质量问题时，寄回运费由谁承担？"
```

程序输出：

```text
[search] kb_id=... top_k=3 metric=cosine
[hit] rank=1 chunk=C.. distance=... score=...
...
```

关闭 Python 进程，重新运行相同搜索，结果仍然来自数据库。再建立第二个知识库后，同一个 Query 也只能返回当前 `knowledge_base_id` 下的 Chunk。

本篇还会保存两份查询计划：

```text
reports/pgvector-exact-plan.txt
reports/pgvector-hnsw-plan.txt
```

计划中可能出现 `Seq Scan`，也可能出现 `Index Scan`。我们不会为了得到一张“看起来用了索引”的截图而伪造结论，而是结合行数、过滤条件、缓存和实际耗时阅读优化器选择。

---

## 2. 本篇边界

### 2.1 本篇能证明什么

- PostgreSQL 已加载 pgvector 扩展；
- Chunk 文本和固定维度向量可以一起持久化；
- Python 进程重启后仍能检索；
- Query 与数据库列使用兼容的向量契约；
- SQL 能按 Cosine Distance 返回 TopK；
- 每次搜索都显式限制 `knowledge_base_id`；
- Document 与它的新 Chunk 在一个事务中替换；
- HNSW 可以成为近似搜索的候选执行路径；
- 可以用 `EXPLAIN (ANALYZE, BUFFERS)` 阅读真实计划。

### 2.2 本篇不能证明什么

- 当前切块已经适合生产数据；
- HNSW 在任何数据量下都比精确扫描快；
- ANN 返回结果与精确搜索永远完全相同；
- 只写了 `WHERE knowledge_base_id = ...` 就完成了多租户安全；
- 数据库写入已经支持异步任务、失败补偿和零停机重建；
- 向量召回结果已经是可以直接引用的可信证据；
- 当前 TopK 和 HNSW 参数已经达到最佳质量或性能。

阶段 3 会补文档状态机、异步索引和失败补偿；阶段 6 才会把租户身份和权限约束深入 Repository。当前的 `knowledge_base_id` 隔离是必要基础，不是最终安全边界。

---

## 3. 从内存索引到持久化索引

第四篇的检索过程是：

```mermaid
flowchart LR
    A[Query Vector] --> B[Python 列表]
    B --> C[逐个计算 Cosine]
    C --> D[Python 排序]
    D --> E[TopK]
```

本篇变成：

```mermaid
flowchart LR
    A[Query Vector] --> B[asyncpg 参数]
    B --> C[PostgreSQL]
    C --> D[KB Filter]
    D --> E[pgvector Distance]
    E --> F[ORDER BY + LIMIT]
    F --> G[SearchHit]
```

离线索引与在线检索的职责也第一次清晰分开：

```text
离线索引：
Markdown
→ Chunk
→ Document Embedding
→ 事务写入 Document + Chunk + Vector

在线检索：
Question
→ Query Embedding
→ 校验知识库向量契约
→ SQL TopK
→ SearchHit
```

数据库没有替我们完成 Chunk、Embedding 和答案生成。它只负责可靠保存结构化数据，并在给定 Query Vector 后执行过滤、距离计算、排序和截断。

---

## 4. 先定义验收契约

按照本系列“先建立可验证边界，再增加实现”的原则，本篇先写完成条件。

### 4.1 持久化契约

```text
Given  已索引退款制度
When   Python 进程退出并重新启动
Then   无需重新生成 Document Embedding 也能检索已有 Chunk
```

### 4.2 知识库隔离契约

```text
Given  KB-A 和 KB-B 各自包含 Chunk
When   在 KB-A 中搜索
Then   结果的 knowledge_base_id 全部等于 KB-A
And    即使 KB-B 中存在更相似向量也不能返回
```

### 4.3 向量兼容契约

```text
Given  知识库记录 dimension=512 和 signature=S1
When   Query 是 384 维，或使用 signature=S2
Then   在执行 SQL 前失败
```

“数据库最终会报错”不能替代应用层错误。维度不兼容应被识别为索引契约错误，而不是模糊的数据库异常。

### 4.4 排序契约

对 Cosine Distance：

```text
distance 越小 → 越相似 → 排名越靠前
score = 1 - distance
```

因此 SQL 必须是：

```sql
ORDER BY embedding <=> query_vector ASC
```

不能因为第五篇中的 Cosine Similarity 是降序，就把 Cosine Distance 也写成降序。

### 4.5 事务契约

重建某篇文档时：

```text
更新 Document 元数据
→ 删除该 Document 的旧 Chunk
→ 插入全部新 Chunk
→ 提交
```

任何一步失败都要回滚，不能暴露“旧 Chunk 已删、新 Chunk 只写了一半”的状态。

---

## 5. 准备 PostgreSQL + pgvector

### 5.1 为什么本篇选择 PostgreSQL + pgvector

这一阶段的数据不仅有向量，还有：

- KnowledgeBase；
- Document 来源和内容哈希；
- Chunk 顺序、字符范围和原文；
- 向量模型与索引代次；
- 后续会增加的状态、权限和租户字段。

PostgreSQL 能用事务、约束和普通索引管理这些关系数据；pgvector 则在同一个数据库中增加向量类型、距离运算符和 ANN 索引。

这使最小系统不需要同时维护“关系数据库中的 Document”和“另一个向量服务中的 Chunk”之间的一致性。

它不表示 pgvector 永远优于独立向量数据库。选型要由数据规模、过滤模式、团队能力、运维边界和性能报告决定。

### 5.2 最小 Compose 服务

可以在教学环境的 Compose 文件中增加：

```yaml
services:
  postgres:
    image: pgvector/pgvector:pg17
    environment:
      POSTGRES_DB: contextforge
      POSTGRES_USER: contextforge
      POSTGRES_PASSWORD: contextforge_dev_only
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U contextforge -d contextforge"]
      interval: 2s
      timeout: 3s
      retries: 20
    volumes:
      - contextforge_pgdata:/var/lib/postgresql/data

volumes:
  contextforge_pgdata:
```

教学密码只能用于本机隔离环境，不能复制到共享、测试或生产环境。镜像 tag 也应在团队仓库中固定到经过验证的版本或 digest，不能长期依赖漂移的 tag。

启动并检查健康状态：

```bash
docker compose up -d postgres
docker compose ps postgres
```

### 5.3 安装 Python 依赖

本项目使用 `study` 下的共享 `uv` 环境：

```bash
cd study
uv add asyncpg pgvector numpy pytest pytest-asyncio
```

这里的两个同名概念要区分：

| 名称 | 位置 | 责任 |
|---|---|---|
| pgvector 扩展 | PostgreSQL 服务端 | `vector` 类型、距离运算符、HNSW 索引 |
| `pgvector` Python 包 | Python 客户端 | 为 asyncpg 注册向量编码与解码 |

只安装 Python 包不会让数据库自动获得 `vector` 类型；只安装服务端扩展也不会让 asyncpg 自动理解 NumPy 向量参数。

### 5.4 环境变量

```bash
export RAG_DATABASE_URL='postgresql://contextforge:contextforge_dev_only@127.0.0.1:5432/contextforge'
```

连接串不应提交到 Git。真实项目还需要区分应用账号与迁移账号；`CREATE EXTENSION` 和建表不应由每个应用实例在启动时反复执行。

---

## 6. pgvector 的最小心智模型

### 6.1 `vector(n)` 是固定维度列

```sql
embedding vector(512) NOT NULL
```

表示每一行必须保存 512 维向量。写入 384 维或 1024 维向量会失败。

这正好把第五篇的 Embedding 维度契约落到存储层：

```text
模型输出维度
= KnowledgeBase.embedding_dimensions
= Chunk.embedding 列维度
= Query Vector 维度
```

本篇沿用当前示例模型的 512 维输出。若你的模型实际返回其他维度，应先以真实输出为准，然后统一修改表结构和知识库元数据，不能通过截断或补零适配。

当前最小表也因此只接收 512 维知识库。若将来需要同时服务 384、512 和 1024 维模型，不能只让 `knowledge_bases.embedding_dimensions` 各写各的，而要为不同物理向量契约设计独立列、表、分区或索引代次。固定维度 ANN 索引要求被索引行具有兼容维度。

### 6.2 三种常见距离运算符

| 运算符 | 含义 | 越相似时 | 常用操作类 |
|---|---|---|---|
| `<=>` | Cosine Distance | 越小 | `vector_cosine_ops` |
| `<->` | L2 Distance | 越小 | `vector_l2_ops` |
| `<#>` | Negative Inner Product | 越小 | `vector_ip_ops` |

PostgreSQL 索引扫描天然按升序取较小值，因此 inner product 运算符返回“负内积”。如果使用它，展示分数时通常需要取负数；不能望文生义地把 `<#>` 当成普通内积。

本篇选择：

```text
距离：Cosine Distance
运算符：<=>
索引操作类：vector_cosine_ops
排序：ASC
展示相似度：1 - distance
```

距离和索引操作类必须匹配。用 `vector_l2_ops` 建索引、查询却按 `<=>` 排序，优化器不能把它当成对应的 Cosine HNSW 路径。

### 6.3 精确搜索与近似搜索

没有 ANN 索引时，数据库可以计算当前过滤范围内每个候选向量的真实距离，再排序取 TopK：

```text
Exact Search
候选集合中的全部向量
→ 精确计算距离
→ 排序
→ TopK
```

HNSW 使用图结构优先探索有希望的邻居，不保证检查全部向量：

```text
Approximate Search
从图中选入口
→ 探索候选邻居
→ 保留搜索队列
→ 近似 TopK
```

因此 HNSW 的目标不是“让数学公式更准确”，而是在规模增长后用可接受的 Recall 换取更低查询延迟。

---

## 7. 设计最小数据模型

本篇只保留三张核心表：

```mermaid
erDiagram
    KNOWLEDGE_BASES ||--o{ DOCUMENTS : contains
    DOCUMENTS ||--o{ CHUNKS : splits_into
    KNOWLEDGE_BASES ||--o{ CHUNKS : scopes

    KNOWLEDGE_BASES {
        uuid id PK
        text name
        int embedding_dimensions
        text embedding_signature
    }
    DOCUMENTS {
        uuid id PK
        uuid knowledge_base_id FK
        text source_uri
        text content_sha256
    }
    CHUNKS {
        uuid id PK
        uuid knowledge_base_id FK
        uuid document_id FK
        text chunk_key
        int ordinal
        text content
        vector embedding
    }
```

### 7.1 KnowledgeBase

KnowledgeBase 不只是一个名称。它还定义这批向量的兼容性边界：

- Embedding 模型；
- 维度；
- 距离函数；
- 前处理和切块共同形成的兼容性签名；
- 当前索引代次。

不同签名的向量不应悄悄写进同一知识库。

### 7.2 Document

Document 表示一份来源文档，至少记录：

- 所属知识库；
- 来源 URI 或稳定路径；
- 标题；
- 原始内容 SHA-256；
- 更新时间。

哈希帮助判断内容是否变化，但它不是完整的幂等策略。切块参数或 Embedding 模型变化时，即使原文哈希不变，也需要新索引代次或重建。

### 7.3 Chunk

Chunk 保存：

- 所属知识库；
- 所属文档；
- 文档内稳定编号；
- 顺序和字符范围；
- 原文；
- 向量。

`knowledge_base_id` 在 Chunk 上看起来可以从 Document 推导，为什么仍然保留？

1. 在线检索可以直接过滤，不必先 join Document；
2. 后续每个 Repository 查询都能显式携带隔离条件；
3. 可以建立知识库过滤索引；
4. 复合外键能保证 Chunk 与 Document 的知识库一致。

这是有意的受控冗余，不是允许两份归属各写各的。

---

## 8. 编写 Schema

新建 `study/06/schema.sql`：

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS knowledge_bases (
    id uuid PRIMARY KEY,
    name text NOT NULL,
    embedding_model text NOT NULL,
    embedding_dimensions integer NOT NULL
        CHECK (embedding_dimensions = 512),
    distance_metric text NOT NULL
        CHECK (distance_metric IN ('cosine')),
    embedding_signature text NOT NULL,
    index_generation text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS documents (
    id uuid PRIMARY KEY,
    knowledge_base_id uuid NOT NULL,
    source_uri text NOT NULL,
    title text NOT NULL,
    content_sha256 text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT documents_knowledge_base_fk
        FOREIGN KEY (knowledge_base_id)
        REFERENCES knowledge_bases(id)
        ON DELETE CASCADE,
    CONSTRAINT documents_id_kb_unique
        UNIQUE (id, knowledge_base_id),
    CONSTRAINT documents_source_per_kb_unique
        UNIQUE (knowledge_base_id, source_uri)
);

CREATE TABLE IF NOT EXISTS chunks (
    id uuid PRIMARY KEY,
    knowledge_base_id uuid NOT NULL,
    document_id uuid NOT NULL,
    chunk_key text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 0),
    content text NOT NULL CHECK (length(btrim(content)) > 0),
    start_offset integer NOT NULL CHECK (start_offset >= 0),
    end_offset integer NOT NULL,
    embedding vector(512) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chunks_valid_range
        CHECK (end_offset > start_offset),
    CONSTRAINT chunks_document_same_kb_fk
        FOREIGN KEY (document_id, knowledge_base_id)
        REFERENCES documents(id, knowledge_base_id)
        ON DELETE CASCADE,
    CONSTRAINT chunks_key_per_document_unique
        UNIQUE (document_id, chunk_key),
    CONSTRAINT chunks_ordinal_per_document_unique
        UNIQUE (document_id, ordinal)
);

CREATE INDEX IF NOT EXISTS chunks_knowledge_base_id_idx
    ON chunks (knowledge_base_id);
```

### 8.1 为什么先不创建 HNSW

我们要先保留一个没有 ANN 索引的精确查询计划，再创建 HNSW 对比。如果一开始就把所有 SQL 放进同一个 Schema，初学者很容易跳过基线。

实验顺序应该是：

```text
建表但不建 HNSW
→ 写入数据
→ EXPLAIN ANALYZE
→ 保存精确计划
→ 创建 HNSW
→ ANALYZE
→ 再次 EXPLAIN ANALYZE
→ 保存近似计划
```

### 8.2 复合外键防止什么

如果只分别写：

```sql
document_id REFERENCES documents(id)
knowledge_base_id REFERENCES knowledge_bases(id)
```

数据库只能证明两个 ID 各自存在，不能证明这个 Document 属于同一个 KnowledgeBase。

复合外键：

```sql
FOREIGN KEY (document_id, knowledge_base_id)
REFERENCES documents(id, knowledge_base_id)
```

会拒绝这种非法行：

```text
document_id = KB-A 中的文档
knowledge_base_id = KB-B
```

隔离不应只依赖“调用者应该不会传错”。

### 8.3 Schema 不是应用启动副作用

教学阶段可以手工执行：

```bash
psql "$RAG_DATABASE_URL" -v ON_ERROR_STOP=1 -f 06/schema.sql
```

但不要在每次模块导入或每个 Web Worker 启动时执行 `CREATE EXTENSION` 和建表。阶段 2 会使用 Alembic 管理迁移，并用独立迁移权限执行结构变化。

检查扩展：

```sql
SELECT extversion
FROM pg_extension
WHERE extname = 'vector';
```

如果没有结果，不能继续假装 `vector` 列可用。

---

## 9. 定义领域数据

新建 `study/06/pgvector_demo.py`，先定义不依赖数据库驱动的数据结构：

```python
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Chunk:
    chunk_key: str
    ordinal: int
    content: str
    start_offset: int
    end_offset: int


@dataclass(frozen=True, slots=True)
class StoredChunk:
    chunk_id: UUID
    knowledge_base_id: UUID
    document_id: UUID
    chunk_key: str
    content: str
    distance: float

    @property
    def score(self) -> float:
        return 1.0 - self.distance


@dataclass(frozen=True, slots=True)
class VectorContract:
    embedding_model: str
    dimensions: int
    distance_metric: str
    signature: str
    index_generation: str
```

这里把数据库返回值命名为 `distance`，而不是一上来就叫 `score`，可以减少排序方向错误。

`score` 只是展示层把 Cosine Distance 转成第五篇熟悉的 Cosine Similarity。数据库查询和索引仍然按原始距离升序工作。

---

## 10. 在每个 asyncpg 连接上注册 vector codec

### 10.1 为什么普通 asyncpg 不够

asyncpg 原生认识 PostgreSQL 的整数、文本、UUID、时间等类型，但不会自动把 NumPy 数组编码成 pgvector 的 `vector` 二进制格式。

Python 侧的 pgvector 包提供：

```python
from pgvector.asyncpg import register_vector
```

注册后，连接才知道如何发送和接收向量。

### 10.2 连接池中的正确注册位置

```python
import asyncpg
from pgvector.asyncpg import register_vector


async def init_connection(connection: asyncpg.Connection) -> None:
    await register_vector(connection)


async def create_pool(database_url: str) -> asyncpg.Pool:
    return await asyncpg.create_pool(
        dsn=database_url,
        min_size=1,
        max_size=5,
        command_timeout=30,
        init=init_connection,
    )
```

`init` 针对每个新建的物理连接执行。只在程序启动时对某一条临时连接注册一次，不会自动覆盖连接池后续创建的其他连接。

### 10.3 一个常见错误

```python
# 错误：注册的是临时连接，随后查询从 pool 取了另一条连接
connection = await asyncpg.connect(database_url)
await register_vector(connection)
await connection.close()

pool = await asyncpg.create_pool(database_url)
```

这个错误可能在池大小为 1 时暂时不暴露，在并发增加、池扩容后随机失败。

---

## 11. 在应用层验证向量

数据库的固定维度是最后一道约束，Repository 仍应尽早给出清晰错误。

```python
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray


def validate_vector(
    values: Sequence[float],
    *,
    expected_dimensions: int,
) -> NDArray[np.float32]:
    vector = np.asarray(values, dtype=np.float32)
    if vector.ndim != 1:
        raise ValueError("embedding must be one-dimensional")
    if vector.shape[0] != expected_dimensions:
        raise ValueError(
            "embedding dimension mismatch: "
            f"expected={expected_dimensions} actual={vector.shape[0]}"
        )
    if not np.isfinite(vector).all():
        raise ValueError("embedding contains NaN or infinity")
    if float(np.linalg.norm(vector)) == 0.0:
        raise ValueError("embedding must not be a zero vector")
    return vector
```

这里比第五篇多检查了 `NaN` 和无穷值。它们即使能以某种形式进入计算，也会破坏距离、排序和索引语义。

不要用下面的方式“修复”维度：

```python
# 不可接受
vector = vector[:expected_dimensions]

# 不可接受
vector = np.pad(vector, (0, expected_dimensions - len(vector)))
```

向量不兼容时应停止，而不是制造一个没有模型依据的新向量。

---

## 12. 创建知识库，但不覆盖向量契约

第一次创建知识库时写入完整契约；同一 ID 已存在时，只允许兼容配置继续使用。

```python
CREATE_KNOWLEDGE_BASE_SQL = """
INSERT INTO knowledge_bases (
    id,
    name,
    embedding_model,
    embedding_dimensions,
    distance_metric,
    embedding_signature,
    index_generation
)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (id) DO NOTHING
"""

GET_KNOWLEDGE_BASE_SQL = """
SELECT
    id,
    embedding_model,
    embedding_dimensions,
    distance_metric,
    embedding_signature,
    index_generation
FROM knowledge_bases
WHERE id = $1
"""
```

校验函数：

```python
def assert_compatible_contract(
    row: asyncpg.Record,
    expected: VectorContract,
) -> None:
    actual = VectorContract(
        embedding_model=row["embedding_model"],
        dimensions=row["embedding_dimensions"],
        distance_metric=row["distance_metric"],
        signature=row["embedding_signature"],
        index_generation=row["index_generation"],
    )
    if actual != expected:
        raise ValueError(
            f"knowledge base vector contract mismatch: "
            f"expected={expected!r} actual={actual!r}"
        )
```

不要使用这种冲突更新：

```sql
ON CONFLICT (id) DO UPDATE
SET embedding_model = EXCLUDED.embedding_model,
    embedding_dimensions = EXCLUDED.embedding_dimensions
```

它只改了元数据，不会把已有 Chunk 的向量重新生成。结果是数据库声称知识库属于新向量空间，实际行里仍然是旧模型向量。

模型升级应建立新索引代次，完整重建并评测后切换，而不是改一个字段假装迁移完成。

---

## 13. 用一个事务替换 Document 和 Chunk

### 13.1 为什么叫“替换”而不是“追加”

同一来源文档再次索引时，如果只追加新 Chunk，会留下旧版本：

```text
refund-policy.md v1 chunks
+ refund-policy.md v2 chunks
= 同一规则的两个版本同时被检索
```

最小 Demo 使用“按来源覆盖”的语义：

1. upsert Document；
2. 删除这个 Document 的旧 Chunk；
3. 插入本次完整 Chunk；
4. 事务提交。

### 13.2 SQL

```python
UPSERT_DOCUMENT_SQL = """
INSERT INTO documents (
    id,
    knowledge_base_id,
    source_uri,
    title,
    content_sha256
)
VALUES ($1, $2, $3, $4, $5)
ON CONFLICT (knowledge_base_id, source_uri) DO UPDATE
SET title = EXCLUDED.title,
    content_sha256 = EXCLUDED.content_sha256,
    updated_at = now()
RETURNING id
"""

DELETE_DOCUMENT_CHUNKS_SQL = """
DELETE FROM chunks
WHERE knowledge_base_id = $1
  AND document_id = $2
"""

INSERT_CHUNK_SQL = """
INSERT INTO chunks (
    id,
    knowledge_base_id,
    document_id,
    chunk_key,
    ordinal,
    content,
    start_offset,
    end_offset,
    embedding
)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
"""
```

### 13.3 Repository 方法

```python
from collections.abc import Sequence
from uuid import UUID, uuid4, uuid5


async def replace_document(
    connection: asyncpg.Connection,
    *,
    knowledge_base_id: UUID,
    document_id: UUID,
    source_uri: str,
    title: str,
    content_sha256: str,
    chunks: Sequence[Chunk],
    embeddings: Sequence[Sequence[float]],
    dimensions: int,
) -> UUID:
    if len(chunks) != len(embeddings):
        raise ValueError(
            "chunk and embedding counts do not match: "
            f"chunks={len(chunks)} embeddings={len(embeddings)}"
        )
    if not chunks:
        raise ValueError("cannot index a document without chunks")

    vectors = [
        validate_vector(item, expected_dimensions=dimensions)
        for item in embeddings
    ]

    async with connection.transaction():
        stored_document_id = await connection.fetchval(
            UPSERT_DOCUMENT_SQL,
            document_id,
            knowledge_base_id,
            source_uri,
            title,
            content_sha256,
        )
        await connection.execute(
            DELETE_DOCUMENT_CHUNKS_SQL,
            knowledge_base_id,
            stored_document_id,
        )
        rows = [
            (
                uuid5(stored_document_id, chunk.chunk_key),
                knowledge_base_id,
                stored_document_id,
                chunk.chunk_key,
                chunk.ordinal,
                chunk.content,
                chunk.start_offset,
                chunk.end_offset,
                vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        await connection.executemany(INSERT_CHUNK_SQL, rows)

    return stored_document_id
```

上面先在事务外验证全部向量，再进入写事务，可以避免明显坏输入长时间占用数据库事务。

`uuid5(stored_document_id, chunk_key)` 让同一文档、同一 Chunk key 得到稳定 ID。稳定 ID 有助于结果对比，但真正的重建系统还要考虑索引代次和引用是否允许跨版本稳定。

### 13.4 这个最小替换还有什么限制

- 大文档会在一个事务中删除和重写很多行；
- 查询可能在提交前继续看旧版本，提交后切到新版本；
- 没有 `INDEXING/SUCCESS/FAILED` 状态；
- 没有失败任务恢复；
- 没有双索引代次和原子激活指针；
- 两个并发重建可能互相覆盖。

阶段 3 会专门解决这些问题。本篇先保证单次、单文档替换不会提交半成品。

---

## 14. 实现 `search_by_vector`

### 14.1 SQL 必须先过滤知识库

```python
SEARCH_BY_VECTOR_SQL = """
SELECT
    c.id,
    c.knowledge_base_id,
    c.document_id,
    c.chunk_key,
    c.content,
    c.embedding <=> $1::vector AS distance
FROM chunks AS c
WHERE c.knowledge_base_id = $2
ORDER BY c.embedding <=> $1::vector
LIMIT $3
"""
```

三个细节很重要：

1. `WHERE c.knowledge_base_id = $2` 不能由调用者自行决定要不要拼；
2. `ORDER BY` 直接使用距离运算符，便于匹配向量索引；
3. `LIMIT` 必须在 SQL 中执行，不能把全部行取回 Python 再切片。

不要改成：

```sql
ORDER BY 1 - (c.embedding <=> $1::vector) DESC
```

数学排序可能等价，但 ANN 索引识别依赖它支持的距离表达式和升序 TopK 形态。查询路径应保留直接的 `ORDER BY embedding <=> query LIMIT k`。

### 14.2 搜索前读取向量契约

```python
async def search_by_vector(
    connection: asyncpg.Connection,
    *,
    knowledge_base_id: UUID,
    query_embedding: Sequence[float],
    expected_contract: VectorContract,
    top_k: int,
) -> list[StoredChunk]:
    if top_k <= 0 or top_k > 100:
        raise ValueError("top_k must be between 1 and 100")

    knowledge_base = await connection.fetchrow(
        GET_KNOWLEDGE_BASE_SQL,
        knowledge_base_id,
    )
    if knowledge_base is None:
        raise LookupError(f"knowledge base not found: {knowledge_base_id}")
    assert_compatible_contract(knowledge_base, expected_contract)

    vector = validate_vector(
        query_embedding,
        expected_dimensions=expected_contract.dimensions,
    )
    rows = await connection.fetch(
        SEARCH_BY_VECTOR_SQL,
        vector,
        knowledge_base_id,
        top_k,
    )
    return [
        StoredChunk(
            chunk_id=row["id"],
            knowledge_base_id=row["knowledge_base_id"],
            document_id=row["document_id"],
            chunk_key=row["chunk_key"],
            content=row["content"],
            distance=float(row["distance"]),
        )
        for row in rows
    ]
```

为什么每次搜索都读一次知识库契约？

在教学版本中，清晰性优先。后续可以把契约安全缓存，但缓存键必须包含知识库和索引代次，并处理激活版本变化，不能为了省一次小查询就失去兼容性校验。

### 14.3 分数可能不在 0 到 1

Cosine Similarity 的数学范围是 `[-1, 1]`，因此：

```text
Cosine Distance = 1 - similarity
范围可能是 [0, 2]
```

`score = 1 - distance` 也可能为负数。不要用前端进度条暗示它天然是 0%～100% 的正确概率。

---

## 15. 串起第一次索引

沿用第四篇的固定字符切块和第五篇的 Embedding 配置：

```python
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

from sentence_transformers import SentenceTransformer


async def index_markdown(
    pool: asyncpg.Pool,
    *,
    knowledge_base_id: UUID,
    document_path: Path,
    embedder: SentenceTransformer,
    contract: VectorContract,
) -> None:
    raw_bytes = document_path.read_bytes()
    text = raw_bytes.decode("utf-8").strip()
    if not text:
        raise ValueError(f"document is empty: {document_path}")

    chunks = chunk_text(text, size=240, overlap=40)
    embeddings = embedder.encode(
        [chunk.content for chunk in chunks],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    started = perf_counter()
    async with pool.acquire() as connection:
        await replace_document(
            connection,
            knowledge_base_id=knowledge_base_id,
            document_id=uuid4(),
            source_uri=document_path.resolve().as_uri(),
            title=document_path.stem,
            content_sha256=sha256(raw_bytes).hexdigest(),
            chunks=chunks,
            embeddings=embeddings.tolist(),
            dimensions=contract.dimensions,
        )
    elapsed_ms = (perf_counter() - started) * 1000
    print(
        f"[index] chunks={len(chunks)} "
        f"elapsed_ms={elapsed_ms:.2f}"
    )
```

这里 `normalize_embeddings=True` 必须与第五篇保存的签名一致。如果先前元数据记录的是另一种归一化策略，应修改实现或建立新代次，不能只让字符串看起来一致。

### 15.1 不要每次搜索都重新索引

命令应明确拆成：

```text
index  → 读取文档、切块、生成 Document Embedding、写数据库
search → 读取问题、生成 Query Embedding、查数据库
```

如果程序每次 search 都顺手重建文档向量，那么“重启后仍可检索”并没有被真正验证，Embedding 成本也会被隐藏。

### 15.2 第一次运行顺序

```bash
cd study
psql "$RAG_DATABASE_URL" -v ON_ERROR_STOP=1 -f 06/schema.sql
uv run python 06/pgvector_demo.py index 06/data/refund-policy.md
uv run python 06/pgvector_demo.py search "商品质量问题退货时谁承担运费？"
```

保存第一次运行的：

- 数据库扩展版本；
- PostgreSQL 版本；
- Embedding 模型和维度；
- 知识库 ID 与索引代次；
- Chunk 数；
- TopK 原始距离；
- 检索耗时；
- 查询计划。

没有这些上下文，单独保存“耗时 12ms”没有可比较意义。

### 15.3 完整的 `pgvector_demo.py`

下面把前面的数据结构、连接池、写入、检索和命令行组合成一个可以从头阅读的教学脚本。

它刻意保持这些边界：

- Schema 仍由 `schema.sql` 显式执行，不在应用导入时迁移；
- `index` 才生成 Document Embedding；
- `search` 只生成 Query Embedding；
- SQL 始终由 Repository 函数固定知识库过滤；
- 当前同步 Embedding 调用只服务单进程 CLI，后续进入 API 时再移出事件循环。

```python
from __future__ import annotations

import argparse
import asyncio
import os
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import asyncpg
import numpy as np
from numpy.typing import NDArray
from pgvector.asyncpg import register_vector
from sentence_transformers import SentenceTransformer


DEFAULT_EMBED_MODEL = "BAAI/bge-small-zh-v1.5"
EMBEDDING_DIMENSIONS = 512
CHUNK_SIZE = 240
CHUNK_OVERLAP = 40
DEFAULT_TOP_K = 3
KB_ID = uuid5(NAMESPACE_URL, "contextforge:kb:refund-policy")


@dataclass(frozen=True, slots=True)
class Chunk:
    chunk_key: str
    ordinal: int
    content: str
    start_offset: int
    end_offset: int


@dataclass(frozen=True, slots=True)
class StoredChunk:
    chunk_id: UUID
    knowledge_base_id: UUID
    document_id: UUID
    chunk_key: str
    content: str
    distance: float

    @property
    def score(self) -> float:
        return 1.0 - self.distance


@dataclass(frozen=True, slots=True)
class VectorContract:
    embedding_model: str
    dimensions: int
    distance_metric: str
    signature: str
    index_generation: str


CREATE_KNOWLEDGE_BASE_SQL = """
INSERT INTO knowledge_bases (
    id,
    name,
    embedding_model,
    embedding_dimensions,
    distance_metric,
    embedding_signature,
    index_generation
)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (id) DO NOTHING
"""

GET_KNOWLEDGE_BASE_SQL = """
SELECT
    id,
    embedding_model,
    embedding_dimensions,
    distance_metric,
    embedding_signature,
    index_generation
FROM knowledge_bases
WHERE id = $1
"""

UPSERT_DOCUMENT_SQL = """
INSERT INTO documents (
    id,
    knowledge_base_id,
    source_uri,
    title,
    content_sha256
)
VALUES ($1, $2, $3, $4, $5)
ON CONFLICT (knowledge_base_id, source_uri) DO UPDATE
SET title = EXCLUDED.title,
    content_sha256 = EXCLUDED.content_sha256,
    updated_at = now()
RETURNING id
"""

DELETE_DOCUMENT_CHUNKS_SQL = """
DELETE FROM chunks
WHERE knowledge_base_id = $1
  AND document_id = $2
"""

INSERT_CHUNK_SQL = """
INSERT INTO chunks (
    id,
    knowledge_base_id,
    document_id,
    chunk_key,
    ordinal,
    content,
    start_offset,
    end_offset,
    embedding
)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
"""

SEARCH_BY_VECTOR_SQL = """
SELECT
    c.id,
    c.knowledge_base_id,
    c.document_id,
    c.chunk_key,
    c.content,
    c.embedding <=> $1::vector AS distance
FROM chunks AS c
WHERE c.knowledge_base_id = $2
ORDER BY c.embedding <=> $1::vector
LIMIT $3
"""

EXPLAIN_SEARCH_SQL = """
EXPLAIN (ANALYZE, BUFFERS, VERBOSE, SETTINGS)
SELECT
    c.id,
    c.embedding <=> $1::vector AS distance
FROM chunks AS c
WHERE c.knowledge_base_id = $2
ORDER BY c.embedding <=> $1::vector
LIMIT $3
"""


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"missing environment variable: {name}")
    return value


def make_contract(model: str) -> VectorContract:
    fields = (
        model,
        str(EMBEDDING_DIMENSIONS),
        "cosine",
        "adapter_l2",
        "document_prefix=",
        "query_prefix=",
        f"fixed-char-{CHUNK_SIZE}-overlap-{CHUNK_OVERLAP}-v1",
    )
    signature = sha256("\x1f".join(fields).encode()).hexdigest()
    return VectorContract(
        embedding_model=model,
        dimensions=EMBEDDING_DIMENSIONS,
        distance_metric="cosine",
        signature=signature,
        index_generation="refund-policy-v1",
    )


def chunk_text(
    text: str,
    *,
    size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[Chunk]:
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("require size > overlap >= 0")

    chunks: list[Chunk] = []
    step = size - overlap
    for start in range(0, len(text), step):
        end = min(start + size, len(text))
        content = text[start:end]
        if content.strip():
            ordinal = len(chunks)
            chunks.append(
                Chunk(
                    chunk_key=f"C{ordinal + 1:02d}",
                    ordinal=ordinal,
                    content=content,
                    start_offset=start,
                    end_offset=end,
                )
            )
        if end == len(text):
            break
    return chunks


def validate_vector(
    values: Sequence[float],
    *,
    expected_dimensions: int,
) -> NDArray[np.float32]:
    vector = np.asarray(values, dtype=np.float32)
    if vector.ndim != 1:
        raise ValueError("embedding must be one-dimensional")
    if vector.shape[0] != expected_dimensions:
        raise ValueError(
            "embedding dimension mismatch: "
            f"expected={expected_dimensions} actual={vector.shape[0]}"
        )
    if not np.isfinite(vector).all():
        raise ValueError("embedding contains NaN or infinity")
    if float(np.linalg.norm(vector)) == 0.0:
        raise ValueError("embedding must not be a zero vector")
    return vector


async def init_connection(connection: asyncpg.Connection) -> None:
    await register_vector(connection)


async def create_pool(database_url: str) -> asyncpg.Pool:
    return await asyncpg.create_pool(
        dsn=database_url,
        min_size=1,
        max_size=5,
        command_timeout=30,
        init=init_connection,
    )


def assert_compatible_contract(
    row: asyncpg.Record,
    expected: VectorContract,
) -> None:
    actual = VectorContract(
        embedding_model=row["embedding_model"],
        dimensions=row["embedding_dimensions"],
        distance_metric=row["distance_metric"],
        signature=row["embedding_signature"],
        index_generation=row["index_generation"],
    )
    if actual != expected:
        raise ValueError(
            "knowledge base vector contract mismatch: "
            f"expected={expected!r} actual={actual!r}"
        )


async def ensure_knowledge_base(
    connection: asyncpg.Connection,
    *,
    knowledge_base_id: UUID,
    name: str,
    contract: VectorContract,
) -> None:
    await connection.execute(
        CREATE_KNOWLEDGE_BASE_SQL,
        knowledge_base_id,
        name,
        contract.embedding_model,
        contract.dimensions,
        contract.distance_metric,
        contract.signature,
        contract.index_generation,
    )
    row = await connection.fetchrow(
        GET_KNOWLEDGE_BASE_SQL,
        knowledge_base_id,
    )
    if row is None:
        raise RuntimeError("knowledge base was not created")
    assert_compatible_contract(row, contract)


async def replace_document(
    connection: asyncpg.Connection,
    *,
    knowledge_base_id: UUID,
    document_id: UUID,
    source_uri: str,
    title: str,
    content_sha256: str,
    chunks: Sequence[Chunk],
    embeddings: Sequence[Sequence[float]],
    dimensions: int,
) -> UUID:
    if len(chunks) != len(embeddings):
        raise ValueError(
            "chunk and embedding counts do not match: "
            f"chunks={len(chunks)} embeddings={len(embeddings)}"
        )
    if not chunks:
        raise ValueError("cannot index a document without chunks")

    vectors = [
        validate_vector(item, expected_dimensions=dimensions)
        for item in embeddings
    ]
    async with connection.transaction():
        stored_document_id = await connection.fetchval(
            UPSERT_DOCUMENT_SQL,
            document_id,
            knowledge_base_id,
            source_uri,
            title,
            content_sha256,
        )
        if not isinstance(stored_document_id, UUID):
            raise RuntimeError("database did not return a document UUID")
        await connection.execute(
            DELETE_DOCUMENT_CHUNKS_SQL,
            knowledge_base_id,
            stored_document_id,
        )
        rows = [
            (
                uuid5(stored_document_id, chunk.chunk_key),
                knowledge_base_id,
                stored_document_id,
                chunk.chunk_key,
                chunk.ordinal,
                chunk.content,
                chunk.start_offset,
                chunk.end_offset,
                vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        await connection.executemany(INSERT_CHUNK_SQL, rows)
    return stored_document_id


async def get_and_check_knowledge_base(
    connection: asyncpg.Connection,
    *,
    knowledge_base_id: UUID,
    expected_contract: VectorContract,
) -> None:
    row = await connection.fetchrow(
        GET_KNOWLEDGE_BASE_SQL,
        knowledge_base_id,
    )
    if row is None:
        raise LookupError(f"knowledge base not found: {knowledge_base_id}")
    assert_compatible_contract(row, expected_contract)


async def search_by_vector(
    connection: asyncpg.Connection,
    *,
    knowledge_base_id: UUID,
    query_embedding: Sequence[float],
    expected_contract: VectorContract,
    top_k: int,
    ef_search: int | None,
) -> list[StoredChunk]:
    if top_k <= 0 or top_k > 100:
        raise ValueError("top_k must be between 1 and 100")
    if ef_search is not None and ef_search <= 0:
        raise ValueError("ef_search must be positive")

    await get_and_check_knowledge_base(
        connection,
        knowledge_base_id=knowledge_base_id,
        expected_contract=expected_contract,
    )
    vector = validate_vector(
        query_embedding,
        expected_dimensions=expected_contract.dimensions,
    )
    async with connection.transaction():
        if ef_search is not None:
            await connection.execute(
                "SELECT set_config('hnsw.ef_search', $1, true)",
                str(ef_search),
            )
        rows = await connection.fetch(
            SEARCH_BY_VECTOR_SQL,
            vector,
            knowledge_base_id,
            top_k,
        )
    return [
        StoredChunk(
            chunk_id=row["id"],
            knowledge_base_id=row["knowledge_base_id"],
            document_id=row["document_id"],
            chunk_key=row["chunk_key"],
            content=row["content"],
            distance=float(row["distance"]),
        )
        for row in rows
    ]


async def explain_search(
    connection: asyncpg.Connection,
    *,
    knowledge_base_id: UUID,
    query_embedding: Sequence[float],
    expected_contract: VectorContract,
    top_k: int,
    ef_search: int | None,
) -> str:
    await get_and_check_knowledge_base(
        connection,
        knowledge_base_id=knowledge_base_id,
        expected_contract=expected_contract,
    )
    vector = validate_vector(
        query_embedding,
        expected_dimensions=expected_contract.dimensions,
    )
    async with connection.transaction():
        if ef_search is not None:
            await connection.execute(
                "SELECT set_config('hnsw.ef_search', $1, true)",
                str(ef_search),
            )
        rows = await connection.fetch(
            EXPLAIN_SEARCH_SQL,
            vector,
            knowledge_base_id,
            top_k,
        )
    return "\n".join(row[0] for row in rows)


def embed_documents(
    embedder: SentenceTransformer,
    chunks: Sequence[Chunk],
) -> NDArray[np.float32]:
    return embedder.encode(
        [chunk.content for chunk in chunks],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )


def embed_query(
    embedder: SentenceTransformer,
    question: str,
) -> NDArray[np.float32]:
    vectors = embedder.encode(
        [question],
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return vectors[0]


async def show_versions(connection: asyncpg.Connection) -> None:
    postgres_version = await connection.fetchval("SHOW server_version")
    pgvector_version = await connection.fetchval(
        """
        SELECT extversion
        FROM pg_extension
        WHERE extname = 'vector'
        """
    )
    if pgvector_version is None:
        raise RuntimeError("pgvector extension is not installed")
    print(
        f"[database] postgres={postgres_version} "
        f"pgvector={pgvector_version}"
    )


async def run_index(
    pool: asyncpg.Pool,
    *,
    document_path: Path,
    embedder: SentenceTransformer,
    contract: VectorContract,
) -> None:
    raw_bytes = document_path.read_bytes()
    text = raw_bytes.decode("utf-8").strip()
    if not text:
        raise ValueError(f"document is empty: {document_path}")
    chunks = chunk_text(text)
    embeddings = embed_documents(embedder, chunks)

    started = perf_counter()
    async with pool.acquire() as connection:
        await show_versions(connection)
        await ensure_knowledge_base(
            connection,
            knowledge_base_id=KB_ID,
            name="refund-policy",
            contract=contract,
        )
        document_id = await replace_document(
            connection,
            knowledge_base_id=KB_ID,
            document_id=uuid4(),
            source_uri=document_path.resolve().as_uri(),
            title=document_path.stem,
            content_sha256=sha256(raw_bytes).hexdigest(),
            chunks=chunks,
            embeddings=embeddings.tolist(),
            dimensions=contract.dimensions,
        )
    elapsed_ms = (perf_counter() - started) * 1000
    print(
        f"[knowledge_base] id={KB_ID} "
        f"name=refund-policy dimension={contract.dimensions}"
    )
    print(
        f"[document] id={document_id} source={document_path.name} "
        f"sha256={sha256(raw_bytes).hexdigest()}"
    )
    print(f"[index] chunks={len(chunks)} elapsed_ms={elapsed_ms:.2f}")


async def run_search_or_explain(
    pool: asyncpg.Pool,
    *,
    question: str,
    embedder: SentenceTransformer,
    contract: VectorContract,
    top_k: int,
    ef_search: int | None,
    explain: bool,
) -> None:
    query_vector = embed_query(embedder, question)
    async with pool.acquire() as connection:
        await show_versions(connection)
        if explain:
            plan = await explain_search(
                connection,
                knowledge_base_id=KB_ID,
                query_embedding=query_vector.tolist(),
                expected_contract=contract,
                top_k=top_k,
                ef_search=ef_search,
            )
            print(plan)
            return

        hits = await search_by_vector(
            connection,
            knowledge_base_id=KB_ID,
            query_embedding=query_vector.tolist(),
            expected_contract=contract,
            top_k=top_k,
            ef_search=ef_search,
        )
    print(
        f"[search] kb_id={KB_ID} top_k={top_k} "
        "metric=cosine"
    )
    for rank, hit in enumerate(hits, start=1):
        preview = hit.content.replace("\n", " ")[:100]
        print(
            f"[hit] rank={rank} chunk={hit.chunk_key} "
            f"distance={hit.distance:.6f} score={hit.score:.6f} "
            f"content={preview}"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    index_parser = subparsers.add_parser("index")
    index_parser.add_argument("document", type=Path)

    for command in ("search", "explain"):
        child = subparsers.add_parser(command)
        child.add_argument("question")
        child.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
        child.add_argument("--ef-search", type=int)
    return parser


async def async_main(args: argparse.Namespace) -> None:
    database_url = require_env("RAG_DATABASE_URL")
    model = os.getenv("RAG_EMBED_MODEL") or DEFAULT_EMBED_MODEL
    contract = make_contract(model)
    embedder = SentenceTransformer(model)
    pool = await create_pool(database_url)
    try:
        if args.command == "index":
            await run_index(
                pool,
                document_path=args.document,
                embedder=embedder,
                contract=contract,
            )
        else:
            await run_search_or_explain(
                pool,
                question=args.question,
                embedder=embedder,
                contract=contract,
                top_k=args.top_k,
                ef_search=args.ef_search,
                explain=args.command == "explain",
            )
    finally:
        await pool.close()


def main() -> None:
    args = build_parser().parse_args()
    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
```

运行查询计划：

```bash
uv run python 06/pgvector_demo.py explain \
  "商品质量问题退货时谁承担运费？" \
  --top-k 3 \
  --ef-search 80
```

这份脚本仍然是阶段 1 的教学实现，不应直接作为 Web 服务 Repository。特别是 `SentenceTransformer.encode()` 是同步 CPU/GPU 工作；放进 FastAPI 异步请求时会阻塞事件循环。阶段 2 会把数据库端口、用例编排和适配器拆开，并明确资源生命周期与并发边界。

---

## 16. 验证重启后仍可检索

### 16.1 正确验证方法

1. 先执行一次 `index`；
2. 记下 Document 和 Chunk 数；
3. 结束 Python 进程；
4. 新开一个进程，只执行 `search`；
5. 确认 search 路径没有读取 Markdown，也没有生成 Document Embedding；
6. 比对返回的 Chunk ID。

数据库检查：

```sql
SELECT
    kb.name,
    count(DISTINCT d.id) AS documents,
    count(c.id) AS chunks
FROM knowledge_bases AS kb
LEFT JOIN documents AS d
    ON d.knowledge_base_id = kb.id
LEFT JOIN chunks AS c
    ON c.document_id = d.id
GROUP BY kb.id, kb.name
ORDER BY kb.name;
```

### 16.2 什么不算持久化验证

- 同一个 Python 进程中先写再读；
- search 命令内部偷偷重新执行 index；
- 只验证 PostgreSQL 容器还在，不验证 Chunk；
- 重新启动时使用另一套数据库连接串；
- 只看答案正确，不记录实际返回的 Chunk ID。

“程序重启”与“数据库卷删除后重建”也不是一回事。持久化卷能跨普通容器重启保留数据，但执行 `docker compose down -v` 会删除命名卷。这是破坏性操作，不应出现在普通验收流程里。

---

## 17. 为知识库隔离编写集成测试

单知识库测试无法发现漏写过滤条件。必须至少创建两个知识库。

### 17.1 测试设计

```text
KB-A:
  A1 = [1, 0, 0, ...]  “退款规则”

KB-B:
  B1 = [1, 0, 0, ...]  “另一个知识库中的更相似内容”

Query:
  [1, 0, 0, ...]

搜索范围:
  KB-A

期望:
  只返回 A1，永远不返回 B1
```

不要只让两个知识库保存完全无关向量。测试应该故意让越界数据很有竞争力，这样漏过滤时才容易失败。

### 17.2 测试核心断言

新建 `study/06/tests/test_pgvector_repository.py`：

```python
import numpy as np
import pytest


@pytest.mark.asyncio
async def test_search_never_crosses_knowledge_base(
    repository: PgVectorRepository,
    seeded_two_knowledge_bases: SeededKnowledgeBases,
) -> None:
    seeded = seeded_two_knowledge_bases
    query = np.zeros(512, dtype=np.float32)
    query[0] = 1.0

    hits = await repository.search_by_vector(
        knowledge_base_id=seeded.kb_a,
        query_embedding=query,
        expected_contract=seeded.contract,
        top_k=10,
    )

    assert hits
    assert {hit.knowledge_base_id for hit in hits} == {seeded.kb_a}
    assert seeded.kb_b_chunk_id not in {hit.chunk_id for hit in hits}
```

这必须是真实 PostgreSQL 集成测试，不要 Mock `connection.fetch()` 后声称 SQL 过滤已经被证明。

### 17.3 再增加一个数据库约束测试

尝试把 KB-A 的 Document ID 与 KB-B 的 `knowledge_base_id` 组合后插入 Chunk，期望复合外键拒绝。

这个测试证明两层边界：

```text
Repository WHERE 条件
+ Database 复合外键
```

它仍然不是完整权限系统。知道 KB-A UUID 的调用者是否有权访问 KB-A，要由后续身份认证、授权策略和租户隔离决定。

---

## 18. 先观察没有 HNSW 的精确计划

### 18.1 查询计划命令

```sql
EXPLAIN (ANALYZE, BUFFERS, VERBOSE)
SELECT
    c.id,
    c.embedding <=> '[...]'::vector AS distance
FROM chunks AS c
WHERE c.knowledge_base_id = '...'::uuid
ORDER BY c.embedding <=> '[...]'::vector
LIMIT 5;
```

真实 Query Vector 很长，不要在报告里用 `[...]` 执行。应用可以通过参数化查询生成计划，或者将一次合法向量安全导出为 SQL literal 后只在本地实验。

### 18.2 可能看到什么

小数据下常见结构类似：

```text
Limit
  -> Sort
       Sort Key: ((embedding <=> query))
       -> Seq Scan on chunks
            Filter: (knowledge_base_id = ...)
```

也可能先通过普通 B-tree/Bitmap 路径定位某个知识库，再对过滤后的行排序。具体计划由统计信息、表大小、数据分布和成本估算决定。

关注这些字段：

- `actual time`：节点真实开始与完成时间；
- `rows`：实际输出行数；
- `Rows Removed by Filter`：过滤丢弃多少行；
- `Buffers`：命中缓存或读取磁盘的数据块；
- `Sort Method` 与内存；
- planning time 与 execution time。

不要只搜索计划文本中有没有单词 `Index`。

### 18.3 `EXPLAIN ANALYZE` 会真实执行

`EXPLAIN` 只展示估算计划；`EXPLAIN ANALYZE` 会实际运行查询。

对本篇的只读 SELECT 风险较低，但今后不要随手给 UPDATE、DELETE 或外部副作用函数加 `ANALYZE`。查询计划实验也应使用隔离的教学数据库。

---

## 19. 创建 HNSW 索引

执行：

```sql
CREATE INDEX CONCURRENTLY chunks_embedding_hnsw_cosine_idx
ON chunks
USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);
```

教学空库或停机窗口中也可以不用 `CONCURRENTLY`。对已有在线表，普通 `CREATE INDEX` 可能长时间阻塞写入；生产迁移必须单独设计超时、失败恢复和磁盘空间。

`CREATE INDEX CONCURRENTLY` 不能放进普通事务块。若迁移工具默认把每次 migration 包在事务里，需要为这一条使用工具明确支持的非事务迁移方式，不能看到报错后直接去掉 `CONCURRENTLY` 并在生产高峰执行。

完成后更新统计信息：

```sql
ANALYZE chunks;
```

### 19.1 `m`

`m` 控制每个节点构图时保留的连接规模。

一般趋势：

```text
m 增大
→ 图连接更丰富
→ Recall 潜力上升
→ 索引更大
→ 构建更慢
→ 写入维护成本更高
```

不要看到 Recall 不足就无限增大 `m`。先确认数据、Embedding、过滤和评测都没有问题。

### 19.2 `ef_construction`

`ef_construction` 控制建图时考虑的候选规模。

一般趋势：

```text
ef_construction 增大
→ 建图搜索更充分
→ 索引质量潜力上升
→ 构建更慢
→ 构建期间使用更多资源
```

它是建索引参数，不是单次查询参数。参数还必须满足当前 pgvector 版本的合法范围和相互约束，执行前应以正在使用的扩展版本文档为准。

### 19.3 `ef_search`

`ef_search` 控制每次查询探索的候选规模。

一般趋势：

```text
ef_search 增大
→ 查询探索更多节点
→ Recall 通常提高
→ 延迟和 CPU 增加
```

在事务内为单次请求设置：

```python
async with connection.transaction():
    await connection.execute(
        "SELECT set_config('hnsw.ef_search', $1, true)",
        str(ef_search),
    )
    rows = await connection.fetch(
        SEARCH_BY_VECTOR_SQL,
        vector,
        knowledge_base_id,
        top_k,
    )
```

`true` 表示 transaction-local。它和事务一起结束，避免连接返回池后把某个请求的参数泄漏给下一个请求。

不要对连接池中的连接执行无边界的 session-level `SET`，然后假设下一次 acquire 一定拿到干净状态。

---

## 20. 为什么创建 HNSW 后仍可能是 Seq Scan

这是本篇最重要的反例之一。

### 20.1 数据太少

退款制度可能只有几个 Chunk。读取几行并排序的成本低于遍历 HNSW 图，优化器选择 Seq Scan 是合理结果，不是索引失效。

### 20.2 过滤后候选很少

如果 `knowledge_base_id` 只对应几十行，普通过滤加精确距离计算可能更便宜。

### 20.3 统计信息还没更新

批量写入或建索引后没有 `ANALYZE`，优化器可能根据过期统计估算。

### 20.4 SQL 形态不匹配

常见破坏包括：

- 使用的距离运算符与索引操作类不同；
- 不是按距离升序；
- 距离表达式被包进优化器无法匹配的其他表达式；
- 缺少 `LIMIT`；
- 对向量做了不匹配的转换。

### 20.5 成本模型认为精确扫描更便宜

索引存在不代表必须使用。PostgreSQL 会基于成本估算选择计划。

为了教学，可以在一个事务中暂时执行：

```sql
SET LOCAL enable_seqscan = off;
```

观察 HNSW 是否是可用候选路径，但这只能用于诊断：

> 强制出现 Index Scan 不能证明它比 Seq Scan 更快。

生产环境不应把关闭 Seq Scan 当作向量优化方案。

---

## 21. KB 过滤与 HNSW 如何配合

SQL 的逻辑要求是：

```text
只在指定 KB 内返回 TopK
```

但全局 HNSW 索引组织的是整张 `chunks` 表。执行时可能先从向量图找到候选，再应用 `knowledge_base_id` 过滤。

### 21.1 过滤可能导致候选不足

假设全局最接近 Query 的 100 个 Chunk 大多来自其他知识库，当前 KB 的候选只占很少一部分。ANN 探索范围不够时，过滤后可能：

- 返回少于 K 条；
- 漏掉当前 KB 内本应进入 TopK 的结果；
- Recall 下降。

这不等于 SQL 会返回其他 KB。`WHERE` 仍必须保证最终结果不越界；问题是合法结果是否找全。

### 21.2 先建立普通过滤索引

本篇已经创建：

```sql
CREATE INDEX chunks_knowledge_base_id_idx
ON chunks (knowledge_base_id);
```

对于很小的知识库，优化器可能用它缩小范围后精确排序。不要因为目标是“学 HNSW”就删除这个合理路径。

### 21.3 可考虑的扩展策略

随着数据增长，可以评估：

- 提高 `hnsw.ef_search`；
- 使用当前 pgvector 版本支持的 iterative scan；
- 按稳定且低数量的边界做分区；
- 对少数超大知识库设计专用索引或物理分区；
- 对小知识库继续精确搜索；
- 将过滤选择率纳入基准分组。

不要为每个用户或每个小知识库盲目创建一个 HNSW 索引。大量索引会增加迁移、内存、磁盘和写放大成本。

### 21.4 iterative scan 需要版本确认

较新的 pgvector 版本提供 HNSW iterative scan 相关设置，让索引在过滤后结果不足时继续探索。是否可用、设置名和行为应以当前实际安装版本为准。

教程不能只因为网上某篇文章出现过：

```sql
SET hnsw.iterative_scan = ...;
```

就假设任意版本都支持。先记录：

```sql
SELECT extversion
FROM pg_extension
WHERE extname = 'vector';
```

再把采用的参数写入实验报告。

---

## 22. 正确比较精确搜索与 HNSW

### 22.1 两条基线

HNSW 不是只比较延迟，还要比较质量：

| 维度 | 精确搜索 | HNSW |
|---|---|---|
| TopK 正确性 | 当前候选集的精确结果 | 近似结果 |
| 查询延迟 | 数据增大后通常上升明显 | 目标是降低大规模延迟 |
| 索引磁盘 | 不需要 ANN 图 | 需要额外图索引 |
| 构建成本 | 无 ANN 构建 | 受 `m`、`ef_construction` 影响 |
| 写入成本 | 相对低 | 需要维护图结构 |
| 参数 | 少 | `m`、`ef_construction`、`ef_search` |

### 22.2 用精确结果做 Ground Truth

对一组固定 Query：

1. 在同一知识库范围内运行精确 TopK；
2. 保存 Chunk ID 顺序；
3. 运行 HNSW TopK；
4. 比较结果集合；
5. 计算 ANN Recall@K；
6. 同时记录 p50、p95 延迟。

```text
ANN Recall@K
= |approx_top_k ∩ exact_top_k| / K
```

精确 Ground Truth 可以在创建 HNSW 前保存；也可以在隔离的基准事务中临时关闭 index scan，确认计划确实走精确扫描后执行同一查询。这个设置只用于生成参考结果，不应成为线上查询配置。精确与近似两组实验必须使用同一份数据快照，否则结果差异无法归因于 ANN。

这只是“近似结果复现精确向量排名”的指标，不等于业务证据 Recall。Embedding 本身召回错了，HNSW 完美复现也不会让业务答案变对。

### 22.3 小数据误区

只用退款制度的几个 Chunk，常见结果是：

- Seq Scan 极快；
- HNSW 不被选择；
- 或 HNSW 与精确结果完全一致；
- 单次微秒/毫秒差异被缓存和测量噪声淹没。

因此本篇分成两个数据集：

```text
功能数据集：真实退款文档
目的：验证持久化、排序、隔离和可解释结果

性能数据集：固定随机种子生成的较大向量集合
目的：观察计划、延迟和 ANN Recall
```

性能数据集不能冒充真实语义质量数据。随机向量只适合隔离数据库执行层行为。

### 22.4 不要只跑一次

数据库性能受以下因素影响：

- 冷缓存与热缓存；
- 后台任务；
- 容器资源；
- 并发连接；
- checkpoint 和 autovacuum；
- 数据分布；
- 参数和统计信息。

至少记录预热策略、重复次数、数据行数、向量维度、并发和机器配置。不要用单次最快结果宣传性能。

---

## 23. 保存查询计划，而不是凭感觉优化

可以通过 asyncpg 参数化执行并保存计划：

```python
EXPLAIN_SEARCH_SQL = """
EXPLAIN (ANALYZE, BUFFERS, VERBOSE, SETTINGS)
SELECT
    c.id,
    c.embedding <=> $1::vector AS distance
FROM chunks AS c
WHERE c.knowledge_base_id = $2
ORDER BY c.embedding <=> $1::vector
LIMIT $3
"""


async def explain_search(
    connection: asyncpg.Connection,
    *,
    query_vector: np.ndarray,
    knowledge_base_id: UUID,
    top_k: int,
) -> str:
    rows = await connection.fetch(
        EXPLAIN_SEARCH_SQL,
        query_vector,
        knowledge_base_id,
        top_k,
    )
    return "\n".join(row[0] for row in rows)
```

报告至少同时保存：

```json
{
  "postgres_version": "实际值",
  "pgvector_version": "实际值",
  "rows_total": "实际值",
  "rows_in_kb": "实际值",
  "dimensions": 512,
  "top_k": 5,
  "hnsw": {
    "m": 16,
    "ef_construction": 64,
    "ef_search": "实际值"
  },
  "plan_file": "reports/pgvector-hnsw-plan.txt"
}
```

文章不提供一份虚构的标准计划，因为不同版本、机器、数据和统计信息会让计划变化。真正的学习目标是能解释自己的计划。

---

## 24. 失败场景必须显式出现

### 24.1 pgvector 扩展未安装

症状可能是：

```text
type "vector" does not exist
```

先区分：

- 镜像里没有扩展文件；
- 扩展文件存在，但当前数据库没有执行 `CREATE EXTENSION vector`；
- 应用账号没有创建扩展权限。

不要通过把列临时改成 JSON 来让迁移“通过”。

### 24.2 asyncpg 未注册 codec

症状通常出现在发送 NumPy 数组或读取 vector 类型时。检查注册是否位于连接池 `init`，而不是只注册了一条连接。

### 24.3 维度不匹配

同时检查：

```text
实际模型输出
KnowledgeBase.embedding_dimensions
vector(n) 列
Query Adapter 配置
```

不要只修改其中一个数字。

### 24.4 排序方向写反

错误：

```sql
ORDER BY embedding <=> $1::vector DESC
```

这会优先返回 Cosine Distance 更大的向量，也就是更不相似的候选。

### 24.5 漏掉知识库过滤

即使开发库现在只有一个知识库，也要从第一天就把 `knowledge_base_id` 作为 Repository 必填参数，并用两库测试守住边界。

### 24.6 事务中途失败

主动让第三个 Chunk 插入失败，验证旧版本是否仍然完整存在或整个新事务是否回滚。不能只测成功路径。

### 24.7 空结果不是数据库故障

指定知识库没有 Chunk 时，合法结果是空列表。连接失败、SQL 错误、超时和 codec 错误不能被统一捕获后伪装成空列表。

```python
# 不推荐
try:
    return await search(...)
except Exception:
    return []
```

这会让“知识库没有相关内容”和“数据库已经不可用”变得无法区分。

---

## 25. 常见错误判断

### 25.1 “用了 PostgreSQL，所以数据一定不会丢”

错。还要验证卷、备份、恢复、事务、迁移和运维流程。本篇只证明普通进程和容器重启路径下的数据持久化。

### 25.2 “创建了 HNSW，查询一定走索引”

错。优化器可能认为 Seq Scan 更便宜，SQL 形态也可能不匹配索引。必须看真实查询计划。

### 25.3 “走 HNSW，就一定比精确扫描快”

错。小表、强过滤和缓存命中时，精确扫描可能更快。需要在目标数据分布上基准测试。

### 25.4 “ANN Recall 很高，所以 RAG 质量很好”

错。ANN Recall 只比较近似搜索与精确向量搜索。Embedding、Chunk 和业务证据可能仍然错误。

### 25.5 “有 `knowledge_base_id` 就已经多租户安全”

错。还缺租户身份、授权、Repository 强制作用域、数据库策略、日志与越权测试。本篇只建立数据边界。

### 25.6 “Cosine 分数越接近 1，越能证明答案正确”

错。它仍然只是向量空间中的相似程度，不是事实支持或正确概率。

### 25.7 “改 KnowledgeBase 的模型名就完成了模型升级”

错。已有向量不会自动变化。必须重建新代次并重新评测。

---

## 26. 替代方案与本篇选择

### 26.1 JSON 或数组列

PostgreSQL 可以保存 JSON 数组或原生数组，但它们没有 pgvector 提供的专用距离运算符和 ANN 索引能力。它们适合原始响应归档，不适合作为本篇的在线向量检索列。

### 26.2 独立向量数据库

独立向量数据库可能提供更丰富的分布式能力、过滤和运维特性。但本阶段数据小、关系结构重要，PostgreSQL 能用更少组件建立可信基线。

### 26.3 Elasticsearch dense vector

后续项目本来就会引入 Elasticsearch 做 BM25 与混合检索。也可以在 ES 中进行向量检索，但本篇选择 pgvector，是为了先把关系数据、事务和向量持久化放到一个清晰边界中。

### 26.4 IVFFlat

pgvector 也提供 IVFFlat。它通常需要根据已有数据建立倒排列表，并选择 probes 等参数。HNSW 不需要同样的训练步骤，通常有较好的查询 Recall—延迟权衡，但索引构建、内存和磁盘成本更高。

本篇选择 HNSW 不是宣布 IVFFlat 无用，而是减少第一个 ANN 实验的变量。任何生产选择都应在同一数据集上对比。

### 26.5 继续使用 Python 内存

内存实现仍然有价值：

- 作为小数据精确结果参考；
- 作为纯函数单元测试；
- 帮助定位数据库与算法差异。

迁移到 pgvector 不意味着删除一切可解释的本地基线。

---

## 27. 如果数据量扩大十倍

### 27.1 存储

向量原始浮点数只是空间的一部分。还要计算：

- PostgreSQL 行与页开销；
- Chunk 文本；
- B-tree 索引；
- HNSW 图；
- WAL；
- 备份；
- 重建期间的新旧代次并存。

容量规划不能只用：

```text
rows × dimensions × 4 bytes
```

### 27.2 写入

逐行网络往返会成为瓶颈。需要评估：

- batch/executemany 或 COPY；
- 事务大小；
- HNSW 建索引前后写入速度；
- 在线增量维护与离线批量构建；
- WAL 与 checkpoint 压力。

不能为了写得快而在部分失败后把 Document 标记为成功。

### 27.3 查询

必须按以下维度分组测量：

- 每个 KB 的 Chunk 数；
- KB 过滤选择率；
- TopK；
- `ef_search`；
- 并发；
- 热/冷缓存；
- Query 类型；
- 向量维度。

平均耗时会掩盖大知识库和长尾查询，应至少观察 p50、p95 和 p99。

### 27.4 维护

需要考虑：

- autovacuum；
- 删除旧 Chunk 后的空间回收；
- HNSW 重建；
- migration 时间；
- 备份恢复演练；
- 模型升级时双代次容量；
- 慢查询与连接池监控。

### 27.5 架构边界

数据扩大十倍不一定立刻更换数据库。先用查询计划和基准识别瓶颈，再决定：

- 保持单表；
- 分区；
- 读副本；
- 独立检索服务；
- 专用向量数据库。

“数据变大”不是一个足够具体的迁移理由。

---

## 28. 本篇实战任务

### 28.1 基础任务

1. 启动带 pgvector 的 PostgreSQL；
2. 记录 PostgreSQL 与 pgvector 实际版本；
3. 创建 KnowledgeBase、Document、Chunk 表；
4. 为 asyncpg pool 的每条连接注册 vector codec；
5. 将退款制度 Chunk 和向量写入数据库；
6. 实现 Cosine Distance TopK；
7. 输出 Chunk ID、distance 和转换后的 score。

### 28.2 持久化任务

1. 单独执行一次 `index`；
2. 完全结束 Python 进程；
3. 新进程只执行 `search`；
4. 证明没有重新生成 Document Embedding；
5. 保存重启前后返回的 Chunk ID。

### 28.3 隔离任务

1. 创建两个知识库；
2. 在第二个知识库放入与 Query 更相似的向量；
3. 搜索第一个知识库；
4. 断言结果全部属于第一个知识库；
5. 为复合外键增加非法归属测试。

### 28.4 HNSW 实验

1. 不创建 HNSW 时保存查询计划；
2. 创建 `vector_cosine_ops` HNSW；
3. 执行 `ANALYZE`；
4. 再次保存查询计划；
5. 解释优化器是否选择索引以及原因；
6. 至少比较三组 `ef_search`；
7. 记录 ANN Recall@K、p50 和 p95；
8. 区分真实功能数据与合成性能数据。

### 28.5 失败实验

1. 传入错误维度 Query；
2. 传入零向量和含 NaN 的向量；
3. 删除知识库过滤条件，确认隔离测试会失败，然后恢复；
4. 让中间 Chunk 插入失败，确认事务回滚；
5. 在小数据上观察 HNSW 不被选择的合理情况；
6. 验证空结果与数据库故障不会被混为一类。

### 28.6 思考任务

- 为什么数据库保存向量后仍要保存原始 Chunk 文本？
- 为什么 Cosine Distance 按升序，而 Cosine Similarity 按降序？
- 为什么 `knowledge_base_id` 同时出现在 Document 和 Chunk？
- 为什么模型升级不能只修改元数据？
- 为什么创建 HNSW 不代表查询一定使用它？
- `m`、`ef_construction`、`ef_search` 分别影响哪个阶段？
- 为什么 ANN Recall 与业务 Recall 不是同一个指标？
- 为什么多知识库过滤可能降低近似搜索 Recall？

---

## 29. 本篇验收标准

完成本篇后，应能不看文章回答：

1. pgvector 服务端扩展与 Python pgvector 包分别负责什么？
2. `vector(512)` 的 512 代表什么？
3. `<=>` 返回 Cosine Similarity 还是 Cosine Distance？
4. 为什么 Cosine Distance 要升序？
5. `<->`、`<#>` 和 `<=>` 分别是什么？
6. 为什么 asyncpg codec 要注册到 pool 的每条物理连接？
7. 为什么 KnowledgeBase 要保存向量兼容性签名？
8. 为什么 Chunk 上保留 `knowledge_base_id`？
9. 复合外键防止了什么错误？
10. 为什么重建 Document 必须使用事务？
11. 精确搜索和 HNSW 的根本差异是什么？
12. `m`、`ef_construction`、`ef_search` 各自影响什么？
13. 为什么小数据下 Seq Scan 可能是正确选择？
14. 为什么 ANN Recall 高不等于答案质量高？
15. KB 过滤为什么可能让 ANN 返回不足 K 条？
16. 怎样证明程序重启后仍然可以检索？

代码与实验验收：

- pgvector 扩展版本已保存；
- 三张表及约束可以重复迁移到空库；
- `asyncpg.Pool` 每条连接已注册 vector codec；
- 错误维度、零向量、NaN 向量会显式失败；
- Document 与全部 Chunk 在一个事务中替换；
- `search_by_vector` 强制要求 `knowledge_base_id`；
- SQL 使用 `<=>` 升序并在数据库内 `LIMIT`；
- Python 进程重启后无需重建文档向量即可检索；
- 两知识库隔离集成测试通过；
- 非法 Document/KB 组合被复合外键拒绝；
- 已保存无 HNSW 与有 HNSW 的真实查询计划；
- 能解释实际计划为何使用或不使用 HNSW；
- 至少三组 `ef_search` 有延迟和 ANN Recall 结果；
- 报告没有把合成向量性能冒充真实语义质量。

当前工作区仍以教学代码和教学文档为主。只有在本地真实执行上述命令并保存报告后，才能将“pgvector 持久化检索”标记为已验证，不能把文章中的示例命令当成已经运行通过的证据。

---

## 30. 常见面试问题

### 30.1 pgvector 精确搜索与 HNSW 有什么区别？

精确搜索会在候选范围内计算全部向量距离并返回真实 TopK；HNSW 通过图结构近似探索一部分候选，以可能损失少量 Recall 为代价降低大规模查询延迟。两者应同时比较延迟、Recall、索引空间和写入成本。

### 30.2 为什么 HNSW 索引建好了，PostgreSQL 仍然选择 Seq Scan？

可能因为表或过滤后的候选集太小、统计信息过期、SQL 与索引操作类不匹配，或优化器估算顺序扫描更便宜。索引存在不等于必须使用，应查看 `EXPLAIN (ANALYZE, BUFFERS)` 而不是强制关闭 Seq Scan。

### 30.3 `m`、`ef_construction` 和 `ef_search` 有什么区别？

`m` 影响图的连接规模；`ef_construction` 影响建图时搜索候选的充分程度；`ef_search` 影响单次查询探索的候选规模。前两者主要影响索引构建、大小和图质量，后者直接参与查询阶段的 Recall—延迟权衡。

### 30.4 pgvector 中 Cosine 查询为什么使用 ASC？

`<=>` 返回的是 Cosine Distance，即 `1 - Cosine Similarity`。距离越小越相似，因此使用升序。需要展示相似度时再计算 `1 - distance`。

### 30.5 怎样保证查询不会跨知识库？

Repository 接口把 `knowledge_base_id` 设为必填参数，SQL 始终包含过滤条件，Chunk 保存所属知识库，数据库用复合外键保证 Document 与 Chunk 归属一致，并用至少两个知识库的真实集成测试验证。最终多租户系统还要叠加身份、授权和更深的隔离策略。

### 30.6 为什么 Embedding 模型变了要重建向量？

不同模型即使维度相同，也不保证共享坐标空间。旧文档向量与新 Query 向量没有可比性。应建立新索引代次，重新生成全部 Document Embedding，完成质量验证后再切换。

### 30.7 `EXPLAIN ANALYZE` 与 `EXPLAIN` 有什么区别？

`EXPLAIN` 展示优化器估算的计划；`EXPLAIN ANALYZE` 会真实执行并附带实际行数和时间。后者对写操作可能产生真实副作用，必须谨慎使用。

### 30.8 为什么 ANN Recall@K 不能代表 RAG 业务质量？

ANN Recall@K 只衡量近似索引是否复现精确向量 TopK。它不判断 Embedding 是否找到了正确业务证据，也不判断 Chunk 是否完整、Prompt 是否合理或答案是否受证据支持。

---

## 31. 总结

这一篇把第四篇中的内存向量列表迁移成了第一个可持久化知识库：

```text
Markdown
→ 固定窗口 Chunk
→ 兼容的 Document Embedding
→ KnowledgeBase 向量契约
→ Document + Chunk 事务写入
→ pgvector vector(512)
→ Query Embedding
→ KB 强制过滤
→ Cosine Distance ASC
→ TopK SearchHit
```

然后在精确检索之上增加了 HNSW 实验：

```text
无 ANN 索引的真实计划
→ 创建 vector_cosine_ops HNSW
→ ANALYZE
→ 调整 ef_search
→ 保存新计划
→ 对比 ANN Recall@K 与延迟
```

最重要的结论有六个：

1. 向量持久化不只是增加一个 `vector` 列，还要保存模型、维度、距离和索引代次契约；
2. pgvector 的 `<=>` 返回 Cosine Distance，越小越相似，必须升序；
3. 知识库隔离要进入 Repository SQL 和数据库约束，不能只靠上层传参习惯；
4. HNSW 是 Recall、延迟、空间和写入成本之间的工程权衡；
5. 小数据或强过滤下，Seq Scan 可能比 HNSW 更合理；
6. 查询计划和固定实验数据比“已经建了索引”的口头判断更可信。

下一篇会使用本篇返回的 `SearchHit` 构建真正受约束的上下文 Prompt。我们会处理 Chunk 去重、顺序、Token 预算、来源元数据和引用编号，并验证答案中的引用是否确实来自本次检索结果。
