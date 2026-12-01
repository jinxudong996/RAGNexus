# Embedding、余弦相似度与 TopK

> 所属阶段：阶段 1——先跑通一个最小但完整的 RAG  
> 前置文章：[第四篇：用 100 行 Python 理解完整 RAG 数据流](./%E7%AC%AC%E5%9B%9B%E7%AF%87%EF%BC%9A%E7%94%A8%20100%20%E8%A1%8C%20Python%20%E7%90%86%E8%A7%A3%E5%AE%8C%E6%95%B4%20RAG%20%E6%95%B0%E6%8D%AE%E6%B5%81.md)  
> 面向读者：已经跑通最小 RAG，但还不能解释向量分数、归一化和 TopK 取舍的开发者  
> 本篇产物：一个 Embedding 对比实验、一份 TopK 1～10 扫描报告、一张质量—噪声—成本曲线，以及 Embedding 索引版本元数据  
> 预计学习时间：5～8 小时，包含真实模型实验与失败案例复盘

## 前言

第四篇中，我们已经完成了：

```text
Markdown
→ Chunk
→ Embedding
→ 余弦相似度
→ TopK
→ Prompt
→ Answer
```

那个 Demo 可以返回答案，但它还留下了几个容易被一句“语义搜索”掩盖的问题：

- 一段文本为什么能变成一组浮点数？
- “意思相近”在向量空间中到底指什么？
- Cosine、Dot Product 和 L2 为什么可能给出不同排名？
- 模型返回的向量是否一定已归一化？
- `0.82` 是否可以理解为 82% 相关？
- Query 和 Document 是否应该添加不同前缀？
- TopK 从 3 增加到 10，是不是只会让答案变好？
- 更换 Embedding 模型后，旧向量还能不能继续用？

这一篇暂时不继续增加数据库和 API。我们停在 Embed 与 Retrieve 之间，把向量检索中最重要的几个参数变成可观察、可对比和可验证的实验。

本篇不会给出“通用最佳 TopK”或“通用相似度阈值”。所有结论都必须附带当前文档、问题、模型、前处理、距离函数和实验结果。

---

## 1. 先看本篇要完成的实验

本篇包含三组实验。

### 1.1 实验一：三类文本对

| 类型 | 文本 A | 文本 B | 观察目标 |
|---|---|---|---|
| 语义相近、用词不同 | 商品有质量问题，退货运费由商家承担 | 货物存在瑕疵，寄回快递费由卖方支付 | 观察同义表达是否接近 |
| 关键词高度相同、含义相反 | 定制商品支持七天无理由退货 | 定制商品不支持七天无理由退货 | 观察否定词是否被充分区分 |
| 共享歧义词、对象不同 | 苹果手机出现质量问题如何退货 | 苹果水果腐烂后如何申请退款 | 观察多义词和实体语境 |

我们同时输出 Cosine、Dot Product、L2 和向量范数，不提前填写“应该得到多少分”。

### 1.2 实验二：TopK 1～10 扫描

继续使用第四篇的退款制度和五个问题，额外加入发票、会员积分、配送和保修等相关干扰片段。干扰片段数量必须使候选总数不少于 10，否则 `K=10` 只是重复返回全部数据。

对 `K = 1...10` 记录：

- 必要证据点覆盖率；
- 无关或重复 Chunk 数；
- 上下文字符数；
- 正确证据首次出现的排名；
- 无证据问题的最高相似度。

最后绘制三条曲线：证据覆盖、噪声数量和上下文大小。

### 1.3 实验三：不合法 Embedding 返回

通过单元测试主动模拟：

- 返回向量数少于输入文本数；
- 同一批向量维度不一致；
- Query 维度与索引维度不一致；
- 返回空向量；
- 返回零向量。

这些情况必须显式失败，不能用 `zip()` 截断、补零或跳过异常 Chunk 后继续建立索引。

---

## 2. Embedding 到底是什么

Embedding 是一个参数化函数，它把输入文本映射到固定维度的向量空间：

```text
f(text) → vector ∈ R^d
```

例如：

```text
f("质量问题退货的运费由商家承担")
→ [0.012, -0.083, 0.027, ...]
```

`d` 是向量维度。它可能是几百或几千，具体由模型和当前服务配置决定。

### 2.1 一个维度不等于一个人类概念

不要尝试把某个位置解释为：

```text
第 17 维 = 退款
第 93 维 = 运费
第 271 维 = 否定
```

语义通常分布在多个维度和它们的组合关系中。对 RAG 工程来说，我们关心的是向量之间的相对位置，不是手工解读单个浮点数。

### 2.2 Embedding 不是关键词计数

关键词方法更直接地利用词项是否出现、出现多少次和词项稀缺程度。Embedding 则尝试从训练中学到更稠密的语义表示。

```text
问题：货物有瑕疵，寄回的快递费谁出？

文档：因商品质量问题导致的退货，寄回运费由商家承担。
```

两者不完全共享“瑕疵/质量问题”、“快递费/运费”、“谁出/承担”等用词，但好的语义表示仍可能让它们接近。

这不代表 Embedding “理解”了所有业务规则，也不代表它能稳定处理编号、新造缩写、否定和精确数字。

### 2.3 Embedding 保留的是有损表示

一段很长的文本被压缩成固定维度向量，必然丢失信息。向量不能无损还原原文，也不会自动保留每一个限制条件。

这也是 Chunk 大小会影响检索的原因：

```text
Chunk 过大
→ 多个主题被压入一个向量
→ 局部事实信号可能被稀释

Chunk 过小
→ 前提、否定、标题和结论可能被分开
→ 向量只表示不完整语义
```

### 2.4 相似不等于支持

“定制商品支持七天无理由退货”和“定制商品不支持七天无理由退货”共享几乎所有词项，只差一个否定词。

它们在向量空间中可能仍然很接近，但在业务上给出完全相反的结论。

```text
主题相似：是
事实支持：否
```

因此，向量召回找的是候选相关内容，不是已被证明的 Evidence。证据支持关系要到后续可信证据 RAG 中另行校验。

---

## 3. 向量长度、方向与距离

为了理解 Cosine、Dot Product 和 L2，先从二维向量建立直觉。

```text
a = [1, 0]
b = [2, 0]
c = [0, 1]
```

- `a` 与 `b` 方向一样，长度不同；
- `a` 与 `c` 长度一样，方向正交。

### 3.1 向量范数

L2 范数表示向量长度：

```text
||a|| = sqrt(a₁² + a₂² + ... + aₙ²)
```

```python
from math import sqrt


def vector_norm(vector: list[float]) -> float:
    return sqrt(sum(value * value for value in vector))
```

对上面三个向量：

```text
||a|| = 1
||b|| = 2
||c|| = 1
```

### 3.2 向量归一化

归一化将非零向量缩放到长度 1：

```text
normalize(a) = a / ||a||
```

```python
def normalize(vector: list[float]) -> list[float]:
    norm = vector_norm(vector)
    if norm == 0:
        raise ValueError("cannot normalize zero vector")
    return [value / norm for value in vector]
```

归一化改变长度，不改变方向。

```text
normalize([1, 0]) = [1, 0]
normalize([2, 0]) = [1, 0]
```

### 3.3 不要假设模型一定返回单位向量

某些 Embedding 服务会返回已归一化向量，某些不会，某些还可能根据配置改变。工程中应当：

1. 阅读当前模型的官方说明；
2. 对样本向量实测范数；
3. 把是否归一化写入索引元数据；
4. 保证建索引和查询使用同一约定。

样本向量范数近似 1，不等于完整契约已经被证明。如果你决定在 Adapter 中主动归一化，这个决策必须版本化。

---

## 4. Cosine、Dot Product 与 L2

三种度量都可以用来排序，但它们的数值方向和对向量长度的敏感性不同。

### 4.1 Dot Product：点积

```text
dot(a, b) = a₁b₁ + a₂b₂ + ... + aₙbₙ
```

```python
def dot_product(a: list[float], b: list[float]) -> float:
    require_same_dimension(a, b)
    return sum(left * right for left, right in zip(a, b))
```

点积同时受方向与长度影响。对固定 Query，向量范数大的 Document 可能获得更大点积。排序时数值越大越靠前。

### 4.2 Cosine Similarity：余弦相似度

```text
cosine(a, b) = dot(a, b) / (||a|| × ||b||)
```

```python
def cosine_similarity(a: list[float], b: list[float]) -> float:
    denominator = vector_norm(a) * vector_norm(b)
    if denominator == 0:
        raise ValueError("zero vector has no cosine similarity")
    return dot_product(a, b) / denominator
```

Cosine 主要比较方向，将向量长度的影响除掉。排序时相似度越大越靠前。

### 4.3 L2：欧式距离

```text
l2(a, b) = sqrt((a₁-b₁)² + ... + (aₙ-bₙ)²)
```

```python
def l2_distance(a: list[float], b: list[float]) -> float:
    require_same_dimension(a, b)
    return sqrt(
        sum((left - right) ** 2 for left, right in zip(a, b))
    )
```

L2 表示空间中的直线距离，同时受方向和长度影响。排序时距离越小越靠前。

### 4.4 三者对比

| 度量 | 是相似还是距离 | 排序方向 | 是否受范数影响 | 零向量 |
|---|---|---|---|---|
| Cosine | 相似度 | 降序 | 弱，公式中消除长度 | 无法定义 |
| Dot Product | 相似度 | 降序 | 是 | 可计算为 0，但通常应视为异常 |
| L2 | 距离 | 升序 | 是 | 可计算，但零向量通常仍不是合法 Embedding |

### 4.5 归一化后的关系

如果 `a` 和 `b` 都是单位向量：

```text
cosine(a, b) = dot(a, b)

||a - b||² = 2 - 2 × cosine(a, b)
```

在精确计算和没有浮点并列差异的理想情况下，三者会产生相同排名：

```text
Cosine 降序
= Dot Product 降序
= L2 升序
```

这个等价性有前提：存储向量和 Query 向量都必须按同一规则归一化。

### 4.6 一个排序反例

对 Query：

```text
q = [1, 0]
```

两个候选：

```text
a = [1, 0]
b = [10, 1]
```

| 候选 | Cosine | Dot Product | L2 |
|---|---:|---:|---:|
| a | 1.0000 | 1 | 0 |
| b | 约 0.9950 | 10 | 约 9.0554 |

Cosine 和 L2 更喜欢 `a`，未归一化点积却会把 `b` 排在前面。因此，不能在不理解模型和索引配置时随意互换距离算法。

### 4.7 相似度不是概率

`cosine = 0.82` 不表示：

- 82% 概率正确；
- 82% 文本内容相同；
- 82% 概率可以支持答案；
- 超过 0.8 就是所有模型的相关文档。

分数分布会受模型、语言、文本长度、前缀、切块和数据集影响。阈值必须在当前固定数据集上标定。

---

## 5. 实验一：比较三组文本

新建 `embedding_lab.py`。它复用第四篇 `minimal_rag.py` 中的 `embed_texts`，不重复封装模型客户端。

```python
from __future__ import annotations

import json
import os
from math import sqrt
from pathlib import Path

from openai import OpenAI

from minimal_rag import embed_texts


PAIRS = [
    (
        "semantic_similar",
        "商品有质量问题，退货运费由商家承担",
        "货物存在瑕疵，寄回快递费由卖方支付",
    ),
    (
        "opposite_meaning",
        "定制商品支持七天无理由退货",
        "定制商品不支持七天无理由退货",
    ),
    (
        "ambiguous_keyword",
        "苹果手机出现质量问题如何退货",
        "苹果水果腐烂后如何申请退款",
    ),
]


def require_same_dimension(a: list[float], b: list[float]) -> None:
    if not a or not b:
        raise ValueError("vectors must not be empty")
    if len(a) != len(b):
        raise ValueError(
            f"dimension mismatch: left={len(a)} right={len(b)}"
        )


def vector_norm(vector: list[float]) -> float:
    if not vector:
        raise ValueError("vector must not be empty")
    return sqrt(sum(value * value for value in vector))


def dot_product(a: list[float], b: list[float]) -> float:
    require_same_dimension(a, b)
    return sum(left * right for left, right in zip(a, b))


def cosine_similarity(a: list[float], b: list[float]) -> float:
    denominator = vector_norm(a) * vector_norm(b)
    if denominator == 0:
        raise ValueError("zero vector has no cosine similarity")
    return dot_product(a, b) / denominator


def l2_distance(a: list[float], b: list[float]) -> float:
    require_same_dimension(a, b)
    return sqrt(
        sum((left - right) ** 2 for left, right in zip(a, b))
    )


def validate_embedding_batch(
    vectors: list[list[float]],
    *,
    expected_count: int,
    expected_dimension: int | None = None,
) -> int:
    if len(vectors) != expected_count:
        raise ValueError(
            f"embedding count mismatch: "
            f"expected={expected_count} actual={len(vectors)}"
        )
    if not vectors or any(not vector for vector in vectors):
        raise ValueError("embedding vectors must not be empty")

    dimensions = {len(vector) for vector in vectors}
    if len(dimensions) != 1:
        raise ValueError(f"inconsistent dimensions: {dimensions}")
    dimension = dimensions.pop()
    if expected_dimension is not None and dimension != expected_dimension:
        raise ValueError(
            f"index dimension mismatch: "
            f"expected={expected_dimension} actual={dimension}"
        )
    if any(vector_norm(vector) == 0 for vector in vectors):
        raise ValueError("zero embedding vector is not allowed")
    return dimension


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"missing environment variable: {name}")
    return value


def main() -> None:
    model = require_env("RAG_EMBED_MODEL")
    client = OpenAI(
        api_key=require_env("RAG_API_KEY"),
        base_url=require_env("RAG_BASE_URL"),
    )
    texts = list(
        dict.fromkeys(
            text
            for _, left, right in PAIRS
            for text in (left, right)
        )
    )
    vectors = embed_texts(client, texts, model=model)
    dimension = validate_embedding_batch(
        vectors,
        expected_count=len(texts),
    )
    by_text = dict(zip(texts, vectors, strict=True))

    results: list[dict[str, object]] = []
    for name, left, right in PAIRS:
        a = by_text[left]
        b = by_text[right]
        row = {
            "name": name,
            "left": left,
            "right": right,
            "left_norm": vector_norm(a),
            "right_norm": vector_norm(b),
            "cosine": cosine_similarity(a, b),
            "dot_product": dot_product(a, b),
            "l2_distance": l2_distance(a, b),
        }
        results.append(row)
        print(json.dumps(row, ensure_ascii=False, indent=2))

    report = {
        "embedding_model": model,
        "dimension": dimension,
        "pairs": results,
    }
    path = Path("reports/embedding-pairs.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"saved: {path}")


if __name__ == "__main__":
    main()
```

### 5.1 运行

```bash
uv run python embedding_lab.py
```

不要把某个预想分数复制进报告。你需要保存自己当前模型的真实输出。

### 5.2 怎样阅读结果

对每一组记录：

| 问题 | 需要回答的内容 |
|---|---|
| 范数是否接近 1？ | 判断当前样本是否看起来已归一化，不将样本观察上升为永久契约 |
| 同义表达是否相对更近？ | 观察模型的语义匹配能力 |
| 相反句是否仍然很近？ | 暴露主题相似不等于事实一致 |
| “苹果”歧义是否被区分？ | 观察实体语境和短文本局限 |
| Cosine/Dot/L2 排序是否一致？ | 结合范数判断是否符合归一化后等价关系 |

### 5.3 不能从三组数据推导什么

不能因为三组数据表现符合预期，就声称：

- 该模型的中文检索准确率很高；
- 该模型一定能处理所有否定；
- 该模型已经正确区分所有实体；
- 当前分数可以直接成为生产阈值。

这只是用于理解度量和发现反例的小实验，不是模型选型报告。

---

## 6. Query 和 Document 要不要加前缀

不同 Embedding 模型的训练方式不同。有些模型建议或要求使用不同指令：

```text
query: 商品有质量问题时运费由谁承担？
passage: 因商品质量问题导致的退货……
```

也有些模型直接使用原文本，或使用更长的任务指令。

### 6.1 没有通用前缀

不能因为某个教程使用 `query:` 和 `passage:`，就对所有模型照搬。正确依据是当前模型的文档、模型卡与自己的固定数据集实验。

### 6.2 将前处理收口

```python
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EmbeddingTextPolicy:
    document_prefix: str
    query_prefix: str

    def for_document(self, text: str) -> str:
        return f"{self.document_prefix}{text}"

    def for_query(self, text: str) -> str:
        return f"{self.query_prefix}{text}"
```

即使当前前缀都是空字符串，也应当把策略收口在 Embedding Adapter，不要让 Router、Use Case 和索引任务各自拼接。

### 6.3 改前缀就是改索引语义

如果文档向量使用：

```text
passage: <chunk>
```

查询时却把 Query 作为无前缀原文本，就已经偏离建索引时的契约。更改 Document 前缀后，已存向量需要重建；更改 Query 前缀虽然不会改变已存向量，但仍会改变排名语义，必须重新评测。

### 6.4 前缀消融实验

在同一组文档和问题上对比：

| 实验 | Document 处理 | Query 处理 | 其他变量 |
|---|---|---|---|
| A | 原文 | 原文 | 不变 |
| B | 模型文档建议前缀 | 模型文档建议前缀 | 不变 |
| C | 原文 | 随意复制的通用前缀 | 不变 |

实验 C 不是候选最佳配置，而是反例：它用来观察没有模型依据的前处理是否会让排名变坏。

---

## 7. 维度、模型版本与索引兼容性

向量不是一串可以脱离模型解释的普通数字。它必须与生成它的模型、维度和前处理一起版本化。

### 7.1 维度不同：无法直接计算

```text
document vector: 1024 维
query vector:    1536 维
```

两者不能做点积、Cosine 或 L2。不能用以下方式“修复”：

- 截断更长向量；
- 对更短向量补零；
- `zip()` 自动忽略多余维度；
- 将列表强制写入不匹配的数据库列。

正确做法是停止查询，报告索引兼容性错误。

### 7.2 维度相同：仍然可能不兼容

两个模型恰好都返回 1024 维，不代表它们的向量坐标系相同。

```text
model-A("refund") → A 空间中的向量
model-B("refund") → B 空间中的向量
```

将 A 生成的文档向量与 B 生成的 Query 向量比较，数学上可能能计算，语义上却没有已知保证。

### 7.3 同一模型名：仍要记录索引代次

供应商可能更新模型别名背后的实现。如果服务不提供精确版本指纹，至少要保存：

- 配置的模型 ID；
- 创建索引的时间；
- 索引代次 ID；
- 向量维度；
- 对一组固定 canary 文本的结果哈希或比较报告；
- 当前评测报告。

不要假装自己拿到了供应商并未返回的模型版本。

### 7.4 索引元数据

```python
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256


@dataclass(frozen=True, slots=True)
class EmbeddingIndexMetadata:
    schema_version: int
    index_generation: str
    embedding_model: str
    dimension: int
    distance_metric: str
    normalization_policy: str
    document_prefix: str
    query_prefix: str
    chunking_version: str
    source_sha256: str
    created_at: str

    def compatibility_signature(self) -> str:
        fields = (
            self.embedding_model,
            str(self.dimension),
            self.distance_metric,
            self.normalization_policy,
            self.document_prefix,
            self.query_prefix,
            self.chunking_version,
        )
        return sha256("\x1f".join(fields).encode()).hexdigest()
```

创建时：

```python
document_bytes = document_path.read_bytes()
metadata = EmbeddingIndexMetadata(
    schema_version=1,
    index_generation="refund-policy-v1",
    embedding_model=embed_model,
    dimension=dimension,
    distance_metric="cosine",
    normalization_policy="adapter_none",
    document_prefix="",
    query_prefix="",
    chunking_version="fixed-char-240-overlap-40-v1",
    source_sha256=sha256(document_bytes).hexdigest(),
    created_at=datetime.now(UTC).isoformat(),
)
```

`normalization_policy="adapter_none"` 表示 Adapter 没有主动归一化，它不代表供应商返回的向量一定不是单位向量。如果 Adapter 明确执行 L2 归一化，可记录为 `adapter_l2`。

### 7.5 什么变化需要重建索引

| 变化 | 是否需要重建 | 原因 |
|---|---|---|
| Embedding 模型 | 是 | 向量空间改变 |
| 维度 | 是 | 存储和距离计算契约改变 |
| Document 前缀/指令 | 是 | 文档输入改变 |
| Adapter 归一化策略 | 是 | 存储向量改变 |
| Chunk 大小或解析策略 | 是 | 向量对应的文本单元改变 |
| 距离函数 | 通常需要新索引与重评 | 排名语义和 ANN 索引配置改变 |
| Query 前缀 | 不一定重建文档向量，必须重评 | Query 空间位置改变 |
| TopK | 否 | 只改变查询时候选数 |

生产系统不应覆盖旧索引后立即切换。更稳妥的方式是建立新代次、完成验证，然后原子切换活跃索引。

---

## 8. TopK 不是越大越好

`TopK` 是检索阶段保留的候选数。

```text
全部 Chunk
→ 按相似度排序
→ 取前 K 个
→ 进入上下文或后续重排
```

### 8.1 K 过小

- 正确证据可能排在 `K+1`；
- 多要点问题只覆盖一部分；
- 标题、条件和结论分属多个 Chunk 时上下文不完整；
- Recall 偏低；
- Prompt 短、延迟和成本低。

### 8.2 K 过大

- 无关内容进入 Prompt；
- overlap 导致的重复 Chunk 占据位置；
- 否定、过期或其他制度片段干扰生成；
- Context Precision 下降；
- Prompt Token、模型延迟和调用成本上升；
- 超过上下文预算后，真正重要的 Chunk 反而可能被截断。

### 8.3 Recall、Precision 与成本的冲突

```mermaid
flowchart LR
    A[TopK 增大] --> B[召回更多候选]
    A --> C[噪声更多]
    A --> D[Prompt 更长]
    B --> E[证据覆盖可能提升]
    C --> F[上下文精度可能下降]
    D --> G[延迟与成本上升]
```

所以 TopK 的选择是一个多目标问题，不是“找一个最大值”。

---

## 9. 实验二：从 TopK 1 扫到 10

五个问题中，Q1～Q4 在文档中有答案，Q5 是无证据问题。我们用“必要证据标记”评估检索上下文是否覆盖关键信息。

### 9.1 为什么加入干扰 Chunk

第四篇只有一篇很短的文档，生成的 Chunk 可能少于 10。当 `K` 超过 Chunk 总数时，试验就不再改变。

因此加入八个相关但不能支持当前退款结论的片段：

```python
DISTRACTORS = [
    "会员积分在订单完成后发放，具体有效期以积分规则为准。",
    "纸质发票和电子发票具有同等效力，可在订单页申请。",
    "普通地区预计三个工作日内发货，偏远地区时效另行计算。",
    "电子产品保修期以保修卡和有效购买凭证为准。",
    "优惠券退回规则取决于活动类型和订单取消时间。",
    "账号密码可通过绑定手机号验证后重置。",
    "大型家电安装需要提前预约，可用时间以安装服务页面为准。",
    "账号注销后的个人信息处理方式以隐私政策为准。",
]
```

它们的作用是让噪声与成本随 K 增长变得可观察，不是为了故意让某个模型失败。

### 9.2 必要证据点

```python
CASES = [
    (
        "Q1",
        "普通商品签收后多少天内可以无理由退货？",
        ("七天内", "商品完好"),
    ),
    (
        "Q2",
        "商品有质量问题时，寄回运费由谁承担？",
        ("寄回运费由商家承担",),
    ),
    (
        "Q3",
        "定制商品和生鲜商品支持七天无理由退货吗？",
        ("消费者定作", "鲜活易腐"),
    ),
    (
        "Q4",
        "申请退货需要哪些条件，运费由谁承担？",
        (
            "商品完好",
            "寄回运费由商家承担",
            "寄回运费由消费者承担",
        ),
    ),
    (
        "Q5",
        "会员可以延长到十五天退货吗？",
        (),
    ),
]
```

标记是为了这一次小实验可观测。它不是通用的证据评测方法，也不能代替人工标注和后续 Golden Set。

### 9.3 扫描代码

新建 `topk_sweep.py`：

```python
from __future__ import annotations

import csv
import os
from pathlib import Path

from openai import OpenAI

from embedding_lab import cosine_similarity, validate_embedding_batch
from minimal_rag import Chunk, chunk_text, embed_texts, load_markdown


DISTRACTORS = [
    "会员积分在订单完成后发放，具体有效期以积分规则为准。",
    "纸质发票和电子发票具有同等效力，可在订单页申请。",
    "普通地区预计三个工作日内发货，偏远地区时效另行计算。",
    "电子产品保修期以保修卡和有效购买凭证为准。",
    "优惠券退回规则取决于活动类型和订单取消时间。",
    "账号密码可通过绑定手机号验证后重置。",
    "大型家电安装需要提前预约，可用时间以安装服务页面为准。",
    "账号注销后的个人信息处理方式以隐私政策为准。",
]
CASES = [
    (
        "Q1",
        "普通商品签收后多少天内可以无理由退货？",
        ("七天内", "商品完好"),
    ),
    (
        "Q2",
        "商品有质量问题时，寄回运费由谁承担？",
        ("寄回运费由商家承担",),
    ),
    (
        "Q3",
        "定制商品和生鲜商品支持七天无理由退货吗？",
        ("消费者定作", "鲜活易腐"),
    ),
    (
        "Q4",
        "申请退货需要哪些条件，运费由谁承担？",
        (
            "商品完好",
            "寄回运费由商家承担",
            "寄回运费由消费者承担",
        ),
    ),
    ("Q5", "会员可以延长到十五天退货吗？", ()),
]


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"missing environment variable: {name}")
    return value


def main() -> None:
    model = require_env("RAG_EMBED_MODEL")
    client = OpenAI(
        api_key=require_env("RAG_API_KEY"),
        base_url=require_env("RAG_BASE_URL"),
    )
    text = load_markdown(Path("data/refund-policy.md"))
    chunks = chunk_text(text)
    chunks.extend(
        Chunk(f"D{index:02d}", content, -1, -1)
        for index, content in enumerate(DISTRACTORS, start=1)
    )
    if len(chunks) < 10:
        raise RuntimeError(
            f"TopK 1..10 requires at least 10 chunks, got {len(chunks)}"
        )

    document_vectors = embed_texts(
        client,
        [chunk.content for chunk in chunks],
        model=model,
    )
    dimension = validate_embedding_batch(
        document_vectors,
        expected_count=len(chunks),
    )
    query_vectors = embed_texts(
        client,
        [question for _, question, _ in CASES],
        model=model,
    )
    validate_embedding_batch(
        query_vectors,
        expected_count=len(CASES),
        expected_dimension=dimension,
    )

    rows: list[dict[str, object]] = []
    for (case_id, question, markers), query_vector in zip(
        CASES,
        query_vectors,
        strict=True,
    ):
        ranked = sorted(
            zip(chunks, document_vectors, strict=True),
            key=lambda item: cosine_similarity(query_vector, item[1]),
            reverse=True,
        )
        top_score = cosine_similarity(query_vector, ranked[0][1])
        marker_ranks = [
            next(
                (
                    rank
                    for rank, (chunk, _) in enumerate(ranked, start=1)
                    if marker in chunk.content
                ),
                None,
            )
            for marker in markers
        ]
        if any(rank is None for rank in marker_ranks):
            raise RuntimeError(
                f"evidence marker missing after chunking: {case_id}"
            )
        numeric_ranks = [
            rank for rank in marker_ranks if rank is not None
        ]
        first_evidence_rank = min(numeric_ranks, default=None)
        full_evidence_k = max(numeric_ranks, default=None)
        for top_k in range(1, 11):
            selected = ranked[:top_k]
            context = "\n".join(chunk.content for chunk, _ in selected)
            covered = sum(marker in context for marker in markers)
            evidence_recall = (
                covered / len(markers) if markers else None
            )
            noise_chunks = sum(
                not any(marker in chunk.content for marker in markers)
                for chunk, _ in selected
            )
            rows.append(
                {
                    "case_id": case_id,
                    "question": question,
                    "top_k": top_k,
                    "evidence_recall": evidence_recall,
                    "noise_chunks": noise_chunks,
                    "context_chars": len(context),
                    "top_score": top_score,
                    "first_evidence_rank": first_evidence_rank,
                    "full_evidence_k": full_evidence_k,
                    "selected_ids": "|".join(
                        chunk.chunk_id for chunk, _ in selected
                    ),
                }
            )

    path = Path("reports/topk-sweep.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"saved: {path}")


if __name__ == "__main__":
    main()
```

### 9.4 运行扫描

```bash
uv run python topk_sweep.py
```

产物：

```text
reports/topk-sweep.csv
```

### 9.5 绘制曲线

安装绘图依赖：

```bash
uv add --dev matplotlib
```

新建 `plot_topk.py`：

```python
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt


with Path("reports/topk-sweep.csv").open(encoding="utf-8") as file:
    rows = list(csv.DictReader(file))
answerable = [row for row in rows if row["case_id"] != "Q5"]
grouped: dict[int, list[dict[str, str]]] = defaultdict(list)
for row in answerable:
    grouped[int(row["top_k"])].append(row)

ks = sorted(grouped)
recall = [
    sum(float(row["evidence_recall"]) for row in grouped[k])
    / len(grouped[k])
    for k in ks
]
noise = [
    sum(int(row["noise_chunks"]) for row in grouped[k])
    / len(grouped[k])
    for k in ks
]
chars = [
    sum(int(row["context_chars"]) for row in grouped[k])
    / len(grouped[k])
    for k in ks
]

figure, axes = plt.subplots(1, 3, figsize=(14, 4))
axes[0].plot(ks, recall, marker="o")
axes[0].set(title="Evidence recall", xlabel="TopK", ylim=(0, 1.05))
axes[1].plot(ks, noise, marker="o", color="tab:orange")
axes[1].set(title="Noise chunks", xlabel="TopK")
axes[2].plot(ks, chars, marker="o", color="tab:green")
axes[2].set(title="Context characters", xlabel="TopK")
for axis in axes:
    axis.grid(alpha=0.3)
    axis.set_xticks(ks)
figure.tight_layout()
output = Path("reports/topk-sweep.png")
figure.savefig(output, dpi=160)
print(f"saved: {output}")
```

运行：

```bash
uv run python plot_topk.py
```

### 9.6 这个实验的指标边界

`evidence_recall` 只表示人工指定的字符标记是否出现在 TopK 上下文，不表示：

- Chunk 一定真正支持结论；
- 生成模型一定会正确使用；
- 其他未标记文本都是无关噪声；
- 当前指标可代替 Recall@K、MRR 或 NDCG 的正式定义。

它的目的是在最小数据上让三个变化可见：覆盖、噪声和成本。

### 9.7 如何选择候选 TopK

不要只选平均证据覆盖最高的 K。如果 `K=4` 已覆盖所有必要证据，`K=10` 只增加噪声和字符数，那么更大 K 没有带来当前可观测收益。

但也不能因此就宣布 `K=4` 是项目永久最优值。当数据集、切块、模型和问题类型变化时，必须重新评测。

---

## 10. 无证据问题与相似度阈值

Q5 的问题是：

> 会员可以延长到十五天退货吗？

数据中没有这条制度，但干扰 Chunk 中包含“会员积分”，退款制度中包含“七天”和“退货”。向量检索仍然会返回最相似的 TopK。

### 10.1 Top1 一定存在，不等于答案存在

排序系统在任何非空候选集上都可以给出第一名。即使所有候选都不相关，仍然会有一个“最不差”的 Top1。

```text
有 Top1 ≠ 有支持证据
```

### 10.2 一个阈值不足以解决拒答

可以在带有正、负样本的数据集上试验阈值，但仍要注意：

- 不同 Query 类型的分数分布不同；
- 短 Query 和长 Query 可能不同；
- 不同语言、缩写和数字分布不同；
- 模型更换后阈值不可直接沿用；
- 一个主题相关 Chunk 仍然可能不支持具体结论。

后续的拒答会结合必要证据点、证据支持校验、冲突和引用，不只依赖一个 Cosine 阈值。

---

## 11. Batch、并发、超时与重试

Embedding 不只是数学问题，也是外部服务调用问题。

### 11.1 Batch 减少网络往返

```text
不推荐：100 个 Chunk 发 100 次请求
更合理：按条数和 Token 预算分成若干 Batch
```

Batch 大小不能只看 Chunk 数。一批 100 个短句和 100 个长 Chunk 的输入 Token 完全不同。需要同时遵守：

- 单条输入上限；
- 单次请求总输入上限；
- 服务商的批量条数上限；
- 每分钟请求和 Token 配额；
- 客户端内存与超时。

### 11.2 并发不能没有上限

对多个独立 Batch 可以并发，但不能为每个 Chunk 无限制 `create_task()`。

```python
import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar


T = TypeVar("T")


async def run_bounded(
    items: list[T],
    worker: Callable[[T], Awaitable[list[list[float]]]],
    *,
    concurrency: int,
) -> list[list[list[float]]]:
    semaphore = asyncio.Semaphore(concurrency)

    async def run_one(item: T) -> list[list[float]]:
        async with semaphore:
            return await worker(item)

    return await asyncio.gather(*(run_one(item) for item in items))
```

并发上限需要根据配额、延迟和失败率实测，不是越大越好。

### 11.3 分层超时

```text
HTTP 连接超时
→ 连不上服务

HTTP 读取超时
→ 服务已接受，迟迟不返回

单个 Batch 超时
→ 本批的业务时间边界

整个文档索引超时
→ 用例总预算
```

只配置最外层总超时，会让单个卡住的 Batch 长时间占用并发槽位。

### 11.4 只重试可恢复失败

可考虑重试：

- 连接短暂失败；
- `408`；
- `429`；
- 部分 `5xx`；
- 服务端明确返回的短暂不可用。

不应盲目重试：

- 无效 API Key；
- 模型不存在；
- 输入超长；
- 维度契约不匹配；
- 请求参数错误；
- 内容被策略永久拒绝。

重试应使用有上限的指数退避和随机抖动，遵守服务端 `Retry-After`，并记录尝试次数。

```text
delay = min(cap, base × 2^attempt) + jitter
```

### 11.5 批次失败不能装成完整索引

如果 10 个 Batch 中有 1 个最终失败，文档就缺少一部分向量。此时不应将文档标记为 `SUCCESS`。

最小策略是：

```text
记录失败 Batch
→ 文档状态为 FAILED
→ 不对外暴露半成品索引
→ 后续重建或从失败阶段恢复
```

阶段 3 会使用 Celery、文档状态机和幂等任务完整实现。

---

## 12. 中英文、缩写、编号和专有名词

Embedding 效果依赖模型的训练数据和任务。“支持多语言”不等于所有语言、语域和长度都一样好。

### 12.1 中英文跨语言检索

增加实验：

```text
Query: Who pays the return shipping for a defective item?
Document: 因商品质量问题导致的退货，寄回运费由商家承担。
```

与中文 Query 对比 TopK 和分数。不要只比较一对句子，至少覆盖业务中真实可能出现的中译英、英译中和混合输入。

### 12.2 缩写

```text
RMA ↔ Return Merchandise Authorization ↔ 退货授权
SLA ↔ Service Level Agreement ↔ 服务级别协议
PO  ↔ Purchase Order ↔ 采购订单
```

通用模型可能知道常见缩写，却不一定知道企业内部缩写。例如同一个 `CC` 在不同部门可能代表完全不同的概念。

这一类问题不一定要立即更换模型。阶段 5 会引入知识库词表和同义词扩展。

### 12.3 精确编号

```text
ERR-20014
SKU-A7-42
GB/T 35273-2020
POLICY-REFUND-2026-01
```

编号通常要求精确匹配。向量模型可能把外形接近的编号表示得相似，也可能对一个仅改变数字的编号不够敏感。

这正是后续需要 BM25 和 Hybrid Retrieval 的原因之一。

### 12.4 专有名词与新词

企业产品名、内部系统名、新项目代号可能没有出现在模型训练中。模型会利用周围语境，但短 Query 如果只有一个新词，语义信号可能不足。

可以比较：

```text
弱上下文：星河是什么？
强上下文：内部采购系统“星河”的订单审批流程是什么？
```

### 12.5 否定与精确数字

```text
支持 / 不支持
可以 / 不可以
7 天 / 15 天
2026 版 / 2024 版
```

它们在主题上高度相关，但业务结论不同。向量检索负责召回候选，后续还需要精确词召回、Rerank、版本过滤和证据校验。

---

## 13. 实验三：为维度错误编写失败测试

对 `validate_embedding_batch` 补充单元测试：

```python
import pytest

from embedding_lab import validate_embedding_batch


def test_rejects_missing_embedding() -> None:
    with pytest.raises(ValueError, match="count mismatch"):
        validate_embedding_batch(
            [[1.0, 0.0]],
            expected_count=2,
        )


def test_rejects_inconsistent_dimensions() -> None:
    with pytest.raises(ValueError, match="inconsistent dimensions"):
        validate_embedding_batch(
            [[1.0, 0.0], [1.0, 0.0, 0.0]],
            expected_count=2,
        )


def test_rejects_query_dimension_different_from_index() -> None:
    with pytest.raises(ValueError, match="index dimension mismatch"):
        validate_embedding_batch(
            [[1.0, 0.0, 0.0]],
            expected_count=1,
            expected_dimension=2,
        )


def test_rejects_empty_vector() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        validate_embedding_batch(
            [[]],
            expected_count=1,
        )


def test_rejects_zero_vector() -> None:
    with pytest.raises(ValueError, match="zero embedding"):
        validate_embedding_batch(
            [[0.0, 0.0]],
            expected_count=1,
        )


def test_returns_valid_dimension() -> None:
    dimension = validate_embedding_batch(
        [[1.0, 0.0], [0.0, 1.0]],
        expected_count=2,
        expected_dimension=2,
    )

    assert dimension == 2
```

运行：

```bash
uv run pytest tests/test_embedding_lab.py -q
```

### 13.1 为什么不自动跳过坏向量

如果 100 个 Chunk 只返回 99 个向量，跳过第 100 个会导致文档索引不完整。更危险的是，如果响应顺序与输入对应关系没有被保留，向量还可能绑定到错误 Chunk。

所以索引任务要么完整成功，要么进入可恢复的失败状态，不能悄悄少建几个向量。

### 13.2 为什么不补零

补零不会把其他模型的 1024 维向量变成当前模型的 1536 维语义向量。它只是让数组长度看起来一样，并没有建立兼容坐标系。

---

## 14. 常见错误判断

### 14.1 “相似度高，所以这是正确证据”

错。高相似只能说当前度量下两个向量接近。相反规则、过期版本和不同业务实体都可能很相似。

### 14.2 “没有共享关键词，所以向量也找不到”

不一定。同义表达、改写和跨语言是语义向量希望改善的场景，但实际效果仍要用当前模型实测。

### 14.3 “维度越高，质量一定越好”

错。维度会影响存储、索引体积和距离计算成本，但质量由模型训练、任务匹配和数据共同决定。不能脱离固定评测集只比维度。

### 14.4 “TopK 越大，Recall 越高，所以越好”

不完整。Recall 可能上升，但噪声、Token、延迟和干扰也会上升。当后续还有 Rerank 时，召回候选数和最终 Prompt TopK 也不一定是同一个参数。

### 14.5 “模型名和维度相同，就可以混用向量”

不足以证明。还要保证模型实现代次、前处理、归一化和距离策略兼容。无法证明时应建立新索引并评测，不应盲混。

### 14.6 “多试几个 Query，看起来不错就可上线”

错。现场挑选问题会引入确认偏差。必须保存版本化固定问题、正确证据、无证据问题和失败案例。

---

## 15. 如果数据量扩大十倍

当 Chunk 数量增加十倍后，同样的 Embedding 设计决策会带来更明显的工程影响。

### 15.1 存储

不考虑行、索引和数据库额外开销，单个 `float32` 向量的原始大小约为：

```text
dimension × 4 bytes
```

例如，1024 维单向量原始浮点数约 4096 bytes。一百万个向量仅原始浮点数就是数 GB，还没有计算 HNSW 图、行元数据和备份。

这只是量级估算，实际必须以数据库存储报告为准。

### 15.2 建索引成本

- 文档批次数增加；
- 费用和配额压力增加；
- 索引时间更长；
- 部分失败概率增加；
- 模型升级后的全量重建代价增加；
- 双索引并存切换需要更多容量。

### 15.3 查询

第四篇遍历全部向量的精确搜索延迟会线性增长。下一篇会用 pgvector 存储向量，并对比精确扫描与 HNSW 近似搜索。

### 15.4 评测

数据量变大后，不能只检查 TopK 中“看起来有一个对的”。需要版本化 Golden Set，计算 Recall@K、MRR 和 NDCG，并按语言、问题类型、长度和知识库分组。

---

## 16. 本篇实战任务

### 16.1 基础实验

1. 运行三组文本对；
2. 保存 Cosine、Dot Product、L2 和向量范数；
3. 观察相反句是否仍然高度相似；
4. 为中英文、缩写、编号和专有名词各增加至少一组数据；
5. 将原始输出保存到 `reports/embedding-pairs.json`。

### 16.2 TopK 实验

1. 使用固定退款文档和五个问题；
2. 加入至少六个可复现干扰 Chunk；
3. 从 K=1 扫描到 K=10；
4. 记录证据覆盖、噪声 Chunk 和上下文字符数；
5. 绘制三条曲线；
6. 对 Q5 单独记录 Top1 和是否存在虚假高分；
7. 不在看到数据前声称某个 K 最优。

### 16.3 工程任务

1. 实现 `validate_embedding_batch`；
2. 为数量、维度、空向量和零向量增加失败测试；
3. 定义 `EmbeddingIndexMetadata`；
4. 将模型、维度、距离、归一化和前缀写入元数据；
5. 生成兼容性签名；
6. 记录哪些配置变化需要重建索引。

### 16.4 思考任务

- Embedding 与关键词匹配的核心差异是什么？
- 为什么相反规则可能仍然有高 Cosine？
- 什么条件下 Cosine、Dot Product 和 L2 会产生同样的排名？
- 为什么维度相同不代表向量空间兼容？
- 为什么更改 Document 前缀需要重建索引？
- 为什么 TopK 需要同时观察 Recall、噪声和成本？
- 为什么 Top1 存在不代表有答案？

---

## 17. 本篇验收标准

完成本篇后，应能不看文章回答：

1. Embedding 与关键词计数有什么差异？
2. 为什么单个向量维度不能解释为单个人类概念？
3. Cosine、Dot Product 和 L2 分别度量什么？
4. 三种度量的排序方向分别是什么？
5. 向量归一化后，三种度量为什么可以产生等价排名？
6. 为什么余弦相似度不是正确概率？
7. Query 与 Document 前缀应该以什么为依据？
8. 为什么维度相同的两个模型仍然不能混用？
9. 更换哪些配置后必须重建索引？
10. TopK 增大会同时改变哪些指标？
11. Batch、并发、超时和重试分别解决什么问题？
12. 为什么精确编号、缩写和否定是向量检索的高风险场景？

代码与实验验收：

- 三组基础文本对有真实实验报告；
- 能解释相反句为什么可能高相似；
- 能计算 Cosine、Dot Product、L2 和向量范数；
- 能验证归一化后的度量关系；
- 完成 TopK 1～10 扫描；
- 输出 `topk-sweep.csv` 与曲线图；
- 不只根据 Recall 选择 K；
- 维度、数量、空向量和零向量失败测试通过；
- 索引元数据包含模型、维度、距离、归一化、前缀和切块版本；
- 中英文、缩写、编号与专有名词至少各保存一个结果；
- 能从某次失败的 TopK 解释问题位于模型、前处理、切块还是度量。

当前工作区仍然只包含教学文档。因此，上述实验代码与结果是本篇定义的实战产物，不是当前仓库已经运行通过的能力。

---

## 18. 常见面试问题

### 18.1 Cosine Similarity 与 Dot Product 有什么区别？

Cosine 通过除以两个向量范数主要比较方向，Dot Product 同时受方向和长度影响。当存储向量和 Query 都归一化为单位向量时，两者分数相等。

### 18.2 为什么 Embedding 维度不能随意更改？

维度是模型输出契约和向量存储结构的一部分。更换维度后，旧向量无法与新 Query 直接比较，数据库列和 ANN 索引也需要对应迁移或重建。

### 18.3 为什么模型更换后即使维度不变也要重建索引？

不同模型学到的坐标系不同。维度相同只表示数组长度一样，不表示向量位置可比。

### 18.4 如何选择 TopK？

在版本化固定数据集上扫描多个 K，同时比较证据覆盖或 Recall@K、噪声或 Context Precision、Prompt Token、生成质量、延迟和成本。不存在脱离数据集的通用最佳值。

### 18.5 为什么向量检索不擅长某些编号？

向量检索优化的是学到的语义接近程度，而编号经常要求字符级精确匹配。两个只差一位的错误码可能在语义上没有稳定距离。这类场景需要 BM25、过滤或 Hybrid Retrieval。

### 18.6 为什么不能用一个 Cosine 阈值解决所有拒答？

分数分布受模型、问题类型、语言、长度和数据集影响；主题相关也不等于证据支持。阈值可以是拒答信号之一，但不应是唯一依据。

---

## 19. 总结

这一篇把第四篇中的 `Embed → Retrieve` 拆成了可解释、可验证的工程契约：

```text
原始文本
→ 区分 Query / Document 前处理
→ 用明确模型生成固定维度向量
→ 验证数量、维度、空向量和零向量
→ 按索引契约选择归一化与距离
→ 计算 Cosine / Dot Product / L2
→ 按正确方向排序
→ 扫描 TopK
→ 同时观察证据覆盖、噪声和成本
→ 保存模型、维度、前缀、距离与切块版本
```

最重要的结论有五个：

1. Embedding 是语义候选表示，不是事实支持证明；
2. 相似度是当前空间下的相对分数，不是正确概率；
3. 模型、维度、前处理、归一化和距离函数共同组成索引兼容性；
4. TopK 增大会同时提高候选覆盖、噪声和成本；
5. 中英文、缩写、编号、否定和专有名词必须用自己的数据实测。

下一篇将把内存中的 `Chunk + Vector` 迁移到 PostgreSQL + pgvector。我们会建立 KnowledgeBase、Document 和 Chunk 的最小表，使用真实 SQL 完成向量读写，并第一次对比精确扫描与 HNSW 近似搜索。
