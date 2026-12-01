# 前端开发者够用的 Python 异步与类型系统

> 所属阶段：阶段 0——建立学习和工程基线  
> 前置文章：[第一篇：ContextForge 最终架构——普通 RAG、证据 RAG 与 Agent 中台](./第一篇：ContextForge%20最终架构——普通%20RAG、证据%20RAG%20与%20Agent%20中台.md)  
> 面向读者：熟悉 JavaScript/TypeScript、Promise 和前端工程，但 Python 项目经验有限的开发者  
> 本篇产物：一个纯内存双路检索实验，以及 Embedder、Retriever、Reranker 三个最小 Protocol

## 前言

ContextForge 后端包含大量异步代码：

- FastAPI 使用异步 Router；
- asyncpg 使用异步数据库连接；
- Vector 和 BM25 需要并行召回；
- 多知识库检索需要并行执行；
- LLM、Embedding、Rerank 都是耗时不稳定的网络调用；
- SSE 需要持续、异步地向前端发送事件；
- Redis、Elasticsearch、Langfuse 和 Celery 共同参与一次请求。

如果不理解 Python 异步，很容易写出“函数前面都有 `async`，系统却还是很慢”的代码；如果不理解 Python 类型系统，则很难读懂项目中的 `Protocol`、`dataclass`、`T | None`、Pydantic Schema 和依赖注入。

好消息是：作为前端开发者，我们不需要先掌握 Python 的所有语法。JavaScript Promise、TypeScript interface、结构化类型和资源清理经验都可以迁移过来。

本篇只学习 ContextForge 真正会用到的部分：

1. 协程、Task、事件循环和阻塞；
2. `gather`、`TaskGroup`、超时和取消；
3. `dataclass`、Pydantic 和 `Protocol`；
4. `async with` 与资源生命周期；
5. 异常传播、降级结果和后台任务；
6. 类型收窄与常见静态检查问题；
7. 用以上知识实现 Vector/BM25 双路并行检索。

---

## 1. 先建立 JavaScript 与 Python 的概念映射

### 1.1 相似之处

两种语言的异步模型都强调：

- 单个线程可以管理大量 I/O 等待；
- 通过 `await` 暂停当前执行单元；
- 等待网络、数据库或定时器时，把执行机会交给其他任务；
- 使用并发组合多个互不依赖的 I/O；
- 使用 `try/finally` 保证资源释放。

JavaScript：

```javascript
async function retrieve(query) {
  const vectorHits = await vectorSearch(query)
  return vectorHits
}
```

Python：

```python
async def retrieve(query: str) -> list[str]:
    vector_hits = await vector_search(query)
    return vector_hits
```

### 1.2 最容易踩坑的差异：调用时是否立即执行

JavaScript 调用 `async function` 后，会立即开始执行函数体，直到遇到第一个真正挂起的 `await`，并返回 Promise。

Python 调用 `async def` 时，只创建一个协程对象，函数体此时还没有执行：

```python
async def load_data() -> str:
    print("开始执行")
    await asyncio.sleep(1)
    return "done"


coroutine = load_data()
# 到这里还没有打印“开始执行”
```

协程只有在以下情况之一发生时才会运行：

- 被 `await`；
- 通过 `asyncio.create_task()` 调度为 Task；
- 被 `asyncio.gather()`、`TaskGroup` 等工具调度；
- 作为顶层协程交给 `asyncio.run()`。

下面的代码也不会让两个请求同时开始：

```python
vector_coro = vector_search(query)
bm25_coro = bm25_search(query)

vector_hits = await vector_coro
bm25_hits = await bm25_coro
```

前两行只是创建协程对象；第一个协程执行完，第二个才被等待。要并发推进，必须显式调度。

### 1.3 核心概念对照

| JavaScript/TypeScript | Python | 说明 |
|---|---|---|
| Promise | Coroutine/Future | 都表示尚未完成的结果，但创建协程不代表开始执行 |
| `async function` | `async def` | 定义异步函数 |
| `Promise.all` | `asyncio.gather` / `TaskGroup` | 并发等待多个任务 |
| `AbortController` | Task cancellation | 取消正在执行的异步任务 |
| `setTimeout` | `asyncio.sleep` | 非阻塞等待 |
| `interface` | `Protocol` | 描述对象必须具备的结构 |
| DTO Schema | Pydantic Model | 运行时解析和验证外部数据 |
| 领域对象 | `dataclass` | 表达内部结构化数据 |
| `try/finally` | `try/finally` / `async with` | 保证资源释放 |

---

## 2. 协程、Task 和事件循环

### 2.1 Coroutine：一份异步工作

调用异步函数会得到 coroutine object：

```python
import asyncio


async def fetch_document(doc_id: str) -> str:
    await asyncio.sleep(0.1)
    return f"document:{doc_id}"


async def main() -> None:
    coroutine = fetch_document("doc_001")
    result = await coroutine
    print(result)


asyncio.run(main())
```

`asyncio.run()` 创建事件循环、运行顶层协程并在结束时清理资源。它适合命令行入口。FastAPI 已经运行自己的事件循环，不能在 Router 中再次调用 `asyncio.run()`。

### 2.2 Task：已交给事件循环调度的协程

```python
async def main() -> None:
    task = asyncio.create_task(fetch_document("doc_001"))
    result = await task
    print(result)
```

Task 有明确生命周期：

- pending：等待执行或等待 I/O；
- done：成功结束；
- cancelled：被取消；
- failed：以异常结束。

可以通过 `done()`、`cancelled()`、`exception()`、`result()` 观察状态。调用 `result()` 或 `exception()` 前必须确保 Task 已完成。

### 2.3 事件循环不是自动多线程

事件循环通常运行在一个线程中。多个协程能够并发，是因为某个协程等待 I/O 时主动让出执行权。

```text
Task A：发出数据库请求 ───────────── 等待 ──────── 处理结果
Task B：                 发出 ES 请求 ─── 等待 ── 处理结果
Task C：                              写日志
```

### 2.4 并发不等于并行

- 并发：多个任务在同一段时间内交替推进；
- 并行：多个任务同一时刻使用不同 CPU 核心执行。

数据库、Redis、Elasticsearch 和模型调用主要是 I/O 密集任务，适合 asyncio。

PDF 解析和大量纯 Python 计算可能是 CPU 密集任务，不应长时间占用事件循环。可以考虑 Celery Worker、进程池、独立解析服务，或对确实会释放 GIL 的库评估后使用线程池。

---

## 3. 异步函数里为什么仍然会阻塞

在 `async def` 中写同步阻塞代码，不会自动变成非阻塞。

### 3.1 错误示例

```python
import asyncio
import time


async def bad_task(name: str) -> None:
    print(f"{name} start")
    time.sleep(2)
    print(f"{name} end")


async def main() -> None:
    await asyncio.gather(
        bad_task("A"),
        bad_task("B"),
    )


asyncio.run(main())
```

总耗时接近 4 秒。`time.sleep` 占住事件循环线程，Task B 得不到执行机会。

### 3.2 正确示例

```python
async def good_task(name: str) -> None:
    print(f"{name} start")
    await asyncio.sleep(2)
    print(f"{name} end")
```

两个任务总耗时接近 2 秒。

### 3.3 同步 I/O 的过渡方案

```python
from pathlib import Path


def parse_pdf_sync(path: Path) -> bytes:
    return path.read_bytes()


async def parse_pdf(path: Path) -> bytes:
    return await asyncio.to_thread(parse_pdf_sync, path)
```

`to_thread` 不是万能答案：

- 它仍然占用线程；
- 对不释放 GIL 的纯 Python 计算，不能真正多核并行；
- 取消等待不一定能中断底层同步函数；
- 大量长任务应交给 Worker。

ContextForge 中常见的阻塞来源包括同步 HTTP SDK、同步数据库驱动、大 PDF 解析、`time.sleep` 和重 CPU 文本处理。

> 异步链路中的每一个外部 I/O，都要确认它是否真的提供异步接口。

---

## 4. 顺序执行与并发执行

假设 Vector 检索需要 300ms，BM25 需要 200ms。

顺序等待：

```python
vector_hits = await vector_search(query)
bm25_hits = await bm25_search(query)
```

总耗时约为 500ms。

并发等待：

```python
vector_hits, bm25_hits = await asyncio.gather(
    vector_search(query),
    bm25_search(query),
)
```

总耗时约为 300ms。前提是两条链路互不依赖；若 BM25 输入依赖 Vector 输出，就不能强行并发。

不要创建任务后忘记管理：

```python
asyncio.create_task(vector_search(query))
return {"message": "started"}
```

这个 Task 没有引用、没人读取异常，应用关闭时也没有收尾策略。业务流程内的任务应直接 `await`；需要持久化的后台任务应交给 Celery。

---

## 5. `asyncio.gather`：并发收集结果

### 5.1 基本使用

```python
vector_hits, bm25_hits = await asyncio.gather(
    vector_search(query),
    bm25_search(query),
)
```

返回值顺序与输入顺序一致，与完成先后无关。

### 5.2 默认异常语义

某个 awaitable 抛出异常时，`gather` 默认把异常传播给等待者。但第一个异常传播后，其他子任务不会因此自动全部取消，它们可能仍在运行。

### 5.3 `return_exceptions=True` 的风险

```python
results = await asyncio.gather(
    vector_search(query),
    bm25_search(query),
    return_exceptions=True,
)
```

返回类型混合正常结果和异常：

```python
list[list[SearchHit] | BaseException]
```

如果调用者忘记检查，就可能把异常当作业务结果。它适合明确收集所有失败的场景，例如应用关闭时等待一批已取消任务；业务代码更适合让每条分支把异常转换为有类型结果。

### 5.4 不要用空列表掩盖故障

```python
# 不推荐
try:
    return await retriever.retrieve(query)
except Exception:
    return []
```

它无法区分“正常无命中”和“检索失败”。应返回：

```python
@dataclass(frozen=True, slots=True)
class BranchOutcome:
    name: str
    hits: list[SearchHit]
    degraded: bool
    error: str | None
    elapsed_ms: float
```

---

## 6. `TaskGroup`：结构化并发

Python 3.11 提供 `asyncio.TaskGroup`：

```python
async def retrieve_both(query: str) -> tuple[list[str], list[str]]:
    async with asyncio.TaskGroup() as group:
        vector_task = group.create_task(vector_search(query))
        bm25_task = group.create_task(bm25_search(query))

    return vector_task.result(), bm25_task.result()
```

`TaskGroup` 的价值是：

- 所有子任务都属于明确作用域；
- 离开 `async with` 前等待子任务结束；
- 一个任务失败时取消其他未完成任务；
- 多个异常通过 `ExceptionGroup` 汇总；
- 不容易产生失去管理的孤儿 Task。

### 6.1 如何选择

| 需求 | 更合适的方式 |
|---|---|
| 多个任务全部必须成功 | `TaskGroup` |
| 简单并发收集，按输入顺序返回 | `gather` |
| 任一失败就取消同组任务 | `TaskGroup` |
| 每条分支允许独立失败 | 分支内部捕获，再并发收集 |
| 关闭时收集一批取消结果 | `gather(..., return_exceptions=True)` |

Vector/BM25 允许单路失败，不能直接依赖 fail-fast。应让每个分支把技术异常转换为 `BranchOutcome`，再收集分支结果。

### 6.2 `ExceptionGroup`

```python
try:
    async with asyncio.TaskGroup() as group:
        group.create_task(task_a())
        group.create_task(task_b())
except* TimeoutError as group:
    for error in group.exceptions:
        print("timeout:", error)
```

`except*` 处理异常组中的某类异常。业务代码不应过度使用复杂异常组，优先让边界清晰的小函数处理自己能够解释的错误。

---

## 7. 超时和取消

### 7.1 外部依赖必须有时间边界

```python
async def retrieve_with_timeout(query: str) -> list[str]:
    async with asyncio.timeout(0.8):
        return await vector_search(query)
```

Python 3.11 的 `asyncio.timeout` 适合限制一段异步代码；`asyncio.wait_for` 适合包装单个 awaitable：

```python
result = await asyncio.wait_for(
    vector_search(query),
    timeout=0.8,
)
```

建议分层设置超时：

- HTTP Client 设置连接和读取超时；
- Adapter 设置单次搜索或模型调用超时；
- Use Case 设置业务步骤总预算；
- Agent 设置完整 Research 的时间和步骤预算。

### 7.2 取消是一种停止协议

客户端断开、应用关闭或上层超时时，Task 会收到取消。

```python
async def stream_answer() -> None:
    try:
        while True:
            await send_next_token()
    except asyncio.CancelledError:
        raise
    finally:
        await release_resources()
```

不要吞掉 `CancelledError`，否则请求断开后模型仍可能生成，应用关闭也可能被拖住。现代 Python 中它继承自 `BaseException`，普通 `except Exception` 不会捕获它。

取消可能发生在任何 `await`，所以资源清理必须放在 `finally` 或异步上下文管理器中。

### 7.3 谨慎使用 `asyncio.shield`

`shield` 可以让内部 Task 不随外部等待者取消，但请求结束后任务可能继续运行。只有很短且明确允许继续的旁路操作才考虑使用；文档索引和长模型任务应交给可靠队列。

---

## 8. `async with`：管理异步资源生命周期

前端开发中，我们很少直接管理数据库连接；后端中的连接池、事务、流式响应和模型客户端都有明确生命周期。

同步资源：

```python
with open("document.md", encoding="utf-8") as file:
    content = file.read()
```

异步资源：

```python
async with pool.acquire() as connection:
    rows = await connection.fetch("SELECT id FROM documents")
```

`async with` 对应异步进入和退出：

```python
await manager.__aenter__()
await manager.__aexit__(...)
```

### 8.1 连接与事务

```python
async with pool.acquire() as connection:
    async with connection.transaction():
        await connection.execute(
            "UPDATE documents SET status = $1 WHERE id = $2",
            "indexing",
            doc_id,
        )
```

无论成功、异常还是取消，连接和事务都会按协议释放或回滚。

### 8.2 使用 `asynccontextmanager` 封装生命周期

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class ModelClient:
    async def close(self) -> None:
        ...


@asynccontextmanager
async def create_model_client() -> AsyncIterator[ModelClient]:
    client = ModelClient()
    try:
        yield client
    finally:
        await client.close()
```

这种结构会出现在 FastAPI lifespan、测试 fixture 和依赖注入中。

### 8.3 三种资源生命周期

| 生命周期 | 示例 | 管理方式 |
|---|---|---|
| 应用级 | 连接池、共享 HTTP Client | FastAPI lifespan |
| 请求级 | 租户上下文、事务 | 依赖注入或 `async with` |
| 操作级 | 模型流、临时文件 | 用例内部 `try/finally` |

把应用级 Client 在每个请求中反复创建，会增加连接和握手开销；把请求事务做成全局对象，则会产生并发与隔离问题。

---

## 9. Python 类型注解不是运行时验证

```python
def add(a: int, b: int) -> int:
    return a + b
```

Python 运行时通常不会阻止：

```python
add("1", "2")  # 可能返回 "12"
```

类型注解主要服务于：

- Pyright、Mypy 等静态检查器；
- IDE 补全与重构；
- 代码阅读；
- 部分框架元数据。

外部输入仍需要运行时验证，这正是 Pydantic 的职责。

### 9.1 避免 `Any` 污染

`Any` 等于告诉检查器“不要检查这里”。如果它从基础设施层进入业务层，后续属性访问都会失去检查价值。

```python
# 边界模糊
def load_config() -> dict[str, Any]:
    ...
```

应该尽早把无类型数据转换为明确结构：

```python
class RetrieveConfig(BaseModel):
    top_k: int
    timeout_ms: int
```

---

## 10. `dataclass` 与 Pydantic Model

两者都能声明结构化数据，但职责不同。

### 10.1 `dataclass`：内部领域数据

```python
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk_id: str
    content: str
    score: float
    metadata: dict[str, str] = field(default_factory=dict)
```

适合领域实体、检索结果、证据和用例内部结果。

- `frozen=True` 减少创建后的意外修改；
- `slots=True` 限制动态属性，并减少大量对象的部分内存开销；
- `default_factory=dict` 为每个实例创建独立字典。

不要写共享的可变默认值：

```python
# 错误
metadata: dict[str, str] = {}
```

### 10.2 Pydantic：系统边界

```python
from pydantic import BaseModel, Field


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    kb_ids: list[str] = Field(min_length=1)
    top_k: int = Field(default=10, ge=1, le=100)
```

Pydantic 适合 HTTP Schema、配置、环境变量和外部模型返回。它会进行运行时解析和验证。

`Field(description="评分 1 到 5")` 只生成描述，不会自动约束数字；真正限制要写 `ge=1, le=5`。

### 10.3 选择原则

| 场景 | 推荐 |
|---|---|
| HTTP 请求和响应 | Pydantic |
| 环境配置 | Pydantic Settings |
| LLM JSON 输出 | Pydantic |
| 领域实体 | dataclass |
| 内部检索结果 | dataclass |
| 只描述字典形状 | TypedDict，谨慎使用 |

典型边界：

```text
HTTP JSON
→ Pydantic Request
→ Application Use Case
→ dataclass Domain Model
→ Pydantic Response
→ HTTP JSON
```

---

## 11. `Protocol` 与 TypeScript `interface`

### 11.1 为什么需要端口

检索用例如果直接依赖 Elasticsearch SDK，就很难脱离 Elasticsearch 测试，也很难替换实现。

业务层真正需要的是“任何能够完成检索的对象”。

### 11.2 三个最小 Protocol

```python
from typing import Protocol, Sequence


class Embedder(Protocol):
    async def embed(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]:
        ...


class Retriever(Protocol):
    @property
    def name(self) -> str:
        ...

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int,
    ) -> list[SearchHit]:
        ...


class Reranker(Protocol):
    async def rerank(
        self,
        query: str,
        hits: Sequence[SearchHit],
        *,
        top_n: int,
    ) -> list[SearchHit]:
        ...
```

业务层不知道实现来自 DashScope、OpenAI、pgvector、Elasticsearch 还是内存 Fake。

### 11.3 结构化类型

实现类无需显式继承 Protocol：

```python
class InMemoryRetriever:
    @property
    def name(self) -> str:
        return "memory"

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int,
    ) -> list[SearchHit]:
        return []


retriever: Retriever = InMemoryRetriever()
```

只要结构兼容，静态检查器就接受，这与 TypeScript interface 很相似。

区别在于：

- TypeScript interface 编译后消失；
- Python Protocol 也主要用于静态检查；
- Python 默认不执行完整类型检查，必须运行 Pyright/Mypy；
- `@runtime_checkable` 只能检查有限的成员存在性，不能替代数据验证；
- Protocol 应小而聚焦，不应成为包含几十个方法的“大接口”。

```text
Use Case → Retriever Protocol ← PgVectorRetriever
                             ← ElasticsearchRetriever
                             ← FakeRetriever
```

---

## 12. 可空类型、联合类型与类型收窄

### 12.1 `T | None`

```python
def find_document(doc_id: str) -> Document | None:
    ...
```

使用前必须收窄：

```python
document = find_document(doc_id)
if document is None:
    raise DocumentNotFound(doc_id)

print(document.title)
```

不要用 truthy 判断代替 `is None`，因为空字符串、0 和空列表也可能是合法值。

### 12.2 `isinstance` 收窄联合类型

```python
import json


def normalize_settings(
    raw: str | dict[str, object],
) -> dict[str, object]:
    if isinstance(raw, str):
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("settings 必须是对象")
        return value

    return raw
```

在 asyncpg JSONB 场景中，基础设施返回的内容可能是字符串。应该在边界完成标准化，不要让联合类型扩散到所有业务函数。

### 12.3 穷尽处理状态

```python
from typing import Literal, assert_never

DocumentStatus = Literal[
    "pending",
    "indexing",
    "success",
    "failed",
]


def status_label(status: DocumentStatus) -> str:
    match status:
        case "pending":
            return "等待处理"
        case "indexing":
            return "索引中"
        case "success":
            return "成功"
        case "failed":
            return "失败"
        case _:
            assert_never(status)
```

将来新增状态却忘记处理时，静态检查器会提示最后的分支不再不可达。

### 12.4 `assert` 不是外部验证

`assert` 适合表达内部不变量，并可能在优化模式下被移除。HTTP 参数应由 Pydantic 验证，业务规则应抛出明确业务异常。

---

## 13. 异常传播与降级边界

捕获异常的前提是当前层知道如何处理它。

| 层级 | 典型职责 |
|---|---|
| Adapter | 把 SDK 异常转换为内部技术异常 |
| Application | 决定重试、降级、部分成功或整体失败 |
| HTTP Router | 把业务异常映射为状态码和统一响应 |
| Middleware | 记录未处理异常和请求信息 |

不要在最底层写 `except Exception: return []`，它会剥夺上层做正确决策的机会。

技术异常包括模型超时、ES 断连和 JSON 解析失败；业务异常包括知识库不存在、租户无权访问和套餐不支持某项功能。技术堆栈不能原样暴露给用户，业务异常则应有稳定错误码。

允许单路降级不等于忽略失败。结果仍应记录失败分支、错误类型、耗时、部分成功状态和最终使用的结果。

---

## 14. Fire-and-forget 为什么危险

有些旁路工作不应阻塞主请求，例如发送 Langfuse Trace。但“不等待结果”不等于“不管理生命周期”。

### 14.1 一个相对安全的任务管理器

```python
import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

logger = logging.getLogger(__name__)
_background_tasks: set[asyncio.Task[None]] = set()


def _report_task_result(
    task: asyncio.Task[None],
) -> None:
    try:
        task.result()
    except asyncio.CancelledError:
        pass
    except Exception:
        logger.exception("background task failed")


def spawn_background(
    coroutine: Coroutine[Any, Any, None],
) -> asyncio.Task[None]:
    task = asyncio.create_task(coroutine)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    task.add_done_callback(_report_task_result)
    return task


async def shutdown_background_tasks() -> None:
    tasks = list(_background_tasks)
    for task in tasks:
        task.cancel()

    await asyncio.gather(
        *tasks,
        return_exceptions=True,
    )
```

它使用集合持有 Task 强引用、完成后移除、主动读取异常，并在关闭时取消和等待任务。

### 14.2 不能用于关键任务

进程崩溃后，Task 不会恢复。文档索引、计费扣减、必须送达的审计日志和长模型任务不能使用这种方式，应交给 Celery 或消息队列。

---

## 15. 综合实战设计：Vector/BM25 双路检索

实验要完成以下场景：

1. Vector 和 BM25 都成功；
2. Vector 超时，BM25 正常返回；
3. BM25 异常，Vector 正常返回；
4. 两路全部失败，整体抛出明确异常；
5. 正常无命中与检索失败能够区分；
6. 最终结果通过简化 RRF 融合。

实验使用：

- Protocol 隔离检索实现；
- dataclass 表达命中和分支状态；
- `gather` 并发执行；
- `asyncio.timeout` 限制单路耗时；
- `CancelledError` 保持向上传播；
- 明确的 `RetrievalUnavailable` 表达两路失败。

---

## 16. 综合实战代码

新建 `async_type_lab.py`。代码只使用 Python 标准库，要求 Python 3.11 或更高版本。

```python
from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from time import perf_counter
from typing import Protocol, Sequence


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk_id: str
    content: str
    score: float
    source: str


@dataclass(frozen=True, slots=True)
class BranchOutcome:
    name: str
    hits: list[SearchHit]
    degraded: bool
    error: str | None
    elapsed_ms: float


@dataclass(frozen=True, slots=True)
class HybridResult:
    hits: list[SearchHit]
    branches: tuple[BranchOutcome, ...]

    @property
    def partial_success(self) -> bool:
        has_success = any(
            not item.degraded
            for item in self.branches
        )
        has_failure = any(
            item.degraded
            for item in self.branches
        )
        return has_success and has_failure


class Embedder(Protocol):
    async def embed(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]:
        ...


class Retriever(Protocol):
    @property
    def name(self) -> str:
        ...

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int,
    ) -> list[SearchHit]:
        ...


class Reranker(Protocol):
    async def rerank(
        self,
        query: str,
        hits: Sequence[SearchHit],
        *,
        top_n: int,
    ) -> list[SearchHit]:
        ...


@dataclass(slots=True)
class FakeRetriever:
    retriever_name: str
    documents: list[tuple[str, str]]
    delay_s: float = 0.05
    should_fail: bool = False

    @property
    def name(self) -> str:
        return self.retriever_name

    async def retrieve(
        self,
        query: str,
        *,
        top_k: int,
    ) -> list[SearchHit]:
        await asyncio.sleep(self.delay_s)

        if self.should_fail:
            raise RuntimeError(
                f"{self.name} unavailable"
            )

        query_chars = {
            char
            for char in query
            if (
                not char.isspace()
                and char not in "，。？！、"
            )
        }

        hits: list[SearchHit] = []
        for chunk_id, content in self.documents:
            matched = sum(
                char in content
                for char in query_chars
            )
            if matched == 0:
                continue

            hits.append(
                SearchHit(
                    chunk_id=chunk_id,
                    content=content,
                    score=float(matched),
                    source=self.name,
                )
            )

        hits.sort(
            key=lambda item: item.score,
            reverse=True,
        )
        return hits[:top_k]


class RetrievalUnavailable(RuntimeError):
    def __init__(
        self,
        branches: Sequence[BranchOutcome],
    ) -> None:
        detail = "; ".join(
            f"{item.name}={item.error}"
            for item in branches
        )
        super().__init__(
            f"all retrieval branches failed: {detail}"
        )
        self.branches = tuple(branches)


async def run_branch(
    retriever: Retriever,
    query: str,
    *,
    top_k: int,
    timeout_s: float,
) -> BranchOutcome:
    started = perf_counter()

    try:
        async with asyncio.timeout(timeout_s):
            hits = await retriever.retrieve(
                query,
                top_k=top_k,
            )

        return BranchOutcome(
            name=retriever.name,
            hits=hits,
            degraded=False,
            error=None,
            elapsed_ms=(
                perf_counter() - started
            ) * 1000,
        )
    except TimeoutError:
        return BranchOutcome(
            name=retriever.name,
            hits=[],
            degraded=True,
            error=(
                f"timeout after {timeout_s:.2f}s"
            ),
            elapsed_ms=(
                perf_counter() - started
            ) * 1000,
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        return BranchOutcome(
            name=retriever.name,
            hits=[],
            degraded=True,
            error=(
                f"{type(exc).__name__}: {exc}"
            ),
            elapsed_ms=(
                perf_counter() - started
            ) * 1000,
        )


def rrf_fuse(
    ranked_lists: Sequence[
        Sequence[SearchHit]
    ],
    *,
    k: int = 60,
    top_n: int = 5,
) -> list[SearchHit]:
    scores: dict[str, float] = {}
    selected: dict[str, SearchHit] = {}

    for hits in ranked_lists:
        for rank, hit in enumerate(
            hits,
            start=1,
        ):
            scores[hit.chunk_id] = (
                scores.get(hit.chunk_id, 0.0)
                + 1.0 / (k + rank)
            )
            selected.setdefault(
                hit.chunk_id,
                hit,
            )

    ordered_ids = sorted(
        scores,
        key=scores.__getitem__,
        reverse=True,
    )

    return [
        replace(
            selected[chunk_id],
            score=scores[chunk_id],
        )
        for chunk_id in ordered_ids[:top_n]
    ]


async def hybrid_retrieve(
    query: str,
    *,
    vector: Retriever,
    bm25: Retriever,
    top_k: int = 5,
    timeout_s: float = 0.2,
) -> HybridResult:
    vector_outcome, bm25_outcome = (
        await asyncio.gather(
            run_branch(
                vector,
                query,
                top_k=top_k,
                timeout_s=timeout_s,
            ),
            run_branch(
                bm25,
                query,
                top_k=top_k,
                timeout_s=timeout_s,
            ),
        )
    )

    branches = (
        vector_outcome,
        bm25_outcome,
    )
    successful = [
        item
        for item in branches
        if not item.degraded
    ]

    if not successful:
        raise RetrievalUnavailable(branches)

    hits = rrf_fuse(
        [
            item.hits
            for item in successful
        ],
        top_n=top_k,
    )

    return HybridResult(
        hits=hits,
        branches=branches,
    )


DOCUMENTS = [
    (
        "chunk_001",
        "普通商品签收后七天内支持无理由退货。",
    ),
    (
        "chunk_002",
        "定制商品不支持七天无理由退货。",
    ),
    (
        "chunk_003",
        "因质量问题退货时，运费由商家承担。",
    ),
]


def build_retriever(
    name: str,
    *,
    delay_s: float = 0.05,
    should_fail: bool = False,
) -> FakeRetriever:
    return FakeRetriever(
        retriever_name=name,
        documents=DOCUMENTS,
        delay_s=delay_s,
        should_fail=should_fail,
    )


def print_result(
    title: str,
    result: HybridResult,
) -> None:
    print(f"\n=== {title} ===")
    print(
        "partial_success:",
        result.partial_success,
    )

    for branch in result.branches:
        print(
            branch.name,
            {
                "degraded": branch.degraded,
                "error": branch.error,
                "hits": len(branch.hits),
                "elapsed_ms": round(
                    branch.elapsed_ms,
                    2,
                ),
            },
        )

    for hit in result.hits:
        print(
            hit.chunk_id,
            round(hit.score, 6),
            hit.content,
        )


async def demo() -> None:
    query = "哪些商品不支持七天无理由退货？"

    normal = await hybrid_retrieve(
        query,
        vector=build_retriever("vector"),
        bm25=build_retriever("bm25"),
    )
    print_result("两路成功", normal)

    vector_timeout = await hybrid_retrieve(
        query,
        vector=build_retriever(
            "vector",
            delay_s=0.5,
        ),
        bm25=build_retriever("bm25"),
        timeout_s=0.1,
    )
    print_result(
        "Vector 超时，BM25 可用",
        vector_timeout,
    )

    bm25_failed = await hybrid_retrieve(
        query,
        vector=build_retriever("vector"),
        bm25=build_retriever(
            "bm25",
            should_fail=True,
        ),
    )
    print_result(
        "BM25 失败，Vector 可用",
        bm25_failed,
    )

    try:
        await hybrid_retrieve(
            query,
            vector=build_retriever(
                "vector",
                should_fail=True,
            ),
            bm25=build_retriever(
                "bm25",
                should_fail=True,
            ),
        )
    except RetrievalUnavailable as exc:
        print("\n=== 两路失败 ===")
        print(exc)


if __name__ == "__main__":
    asyncio.run(demo())
```

### 16.1 运行实验

```bash
python async_type_lab.py
```

应该观察到：

- 两路成功时，结果通过 RRF 融合；
- Vector 超时后，返回 BM25 结果且 `partial_success=True`；
- BM25 异常后，返回 Vector 结果；
- 两路失败时抛出 `RetrievalUnavailable`；
- 每条分支都有耗时、错误和降级状态。

### 16.2 正常空结果与故障

两种状态含义完全不同：

```text
正常无命中：
degraded=False, hits=[]

检索失败：
degraded=True, hits=[], error="..."
```

前者说明检索正常完成但没有匹配；后者说明预期检索没有完成，不能伪装成正常无结果。

### 16.3 为什么重新抛出取消

技术异常可以转换为降级结果，但取消表示整个操作应停止。如果把取消转换成普通降级，客户端断开后检索和模型生成仍可能继续运行。

### 16.4 为什么 Protocol 要小

实验中的三个端口只声明必要行为：

- Embedder：文本转向量；
- Retriever：问题转 SearchHit；
- Reranker：候选重新排序。

用例可以替换 Fake、真实 SDK 或测试 Stub，而不需要知道实现细节。

---

## 17. 为实验补充自动化测试

安装 pytest 和 pytest-asyncio 后，可以编写：

```python
import pytest


@pytest.mark.asyncio
async def test_one_branch_timeout_returns_partial_success() -> None:
    result = await hybrid_retrieve(
        "七天无理由退货",
        vector=build_retriever(
            "vector",
            delay_s=0.5,
        ),
        bm25=build_retriever("bm25"),
        timeout_s=0.05,
    )

    assert result.partial_success is True
    assert result.hits

    vector = next(
        item
        for item in result.branches
        if item.name == "vector"
    )
    assert vector.degraded is True
    assert vector.error is not None
    assert "timeout" in vector.error


@pytest.mark.asyncio
async def test_both_fail_raises_explicit_error() -> None:
    with pytest.raises(RetrievalUnavailable):
        await hybrid_retrieve(
            "退款规则",
            vector=build_retriever(
                "vector",
                should_fail=True,
            ),
            bm25=build_retriever(
                "bm25",
                should_fail=True,
            ),
        )


@pytest.mark.asyncio
async def test_normal_empty_is_not_degraded() -> None:
    result = await hybrid_retrieve(
        "XYZ123",
        vector=build_retriever("vector"),
        bm25=build_retriever("bm25"),
    )

    assert result.hits == []
    assert result.partial_success is False
    assert all(
        not branch.degraded
        for branch in result.branches
    )
```

第三个测试尤其重要：它防止系统把“正常无匹配”错误标记成基础设施降级。

---

## 18. 静态类型检查中的常见错误

### 18.1 参数顺序

有默认值的参数不能放在必填参数前面：

```python
# SyntaxError
def __init__(
    self,
    chunker: Chunker | None = None,
    store: VectorStore,
) -> None:
    ...
```

应该先写必填参数：

```python
def __init__(
    self,
    store: VectorStore,
    chunker: Chunker | None = None,
) -> None:
    ...
```

### 18.2 容器类型要写元素类型

```python
# 信息不足
hits: list = []

# 明确
hits: list[SearchHit] = []
```

### 18.3 可空值不能直接当实体

```python
document = await repository.get(doc_id)
if document is None:
    raise DocumentNotFound(doc_id)

print(document.title)
```

### 18.4 `dict[str, object]` 也需要收窄

`object` 比 `Any` 安全，因为使用前必须检查。如果字段固定，应尽早解析成 dataclass、TypedDict 或 Pydantic Model。

### 18.5 Protocol 实现必须兼容

参数名、关键字参数和返回类型需要兼容。若 Protocol 声明 `*, top_k: int`，实现也应支持关键字传递 `top_k`。

### 18.6 `cast` 不会转换数据

```python
from typing import cast

value = cast(dict[str, object], raw)
```

`cast` 只让类型检查器相信开发者，运行时不做验证或转换。外部数据应该真正解析，而不是靠 `cast` 消除警告。

---

## 19. 这些知识在 ContextForge 中的位置

| 知识点 | 项目位置 |
|---|---|
| Coroutine/Task | FastAPI、模型调用、SSE |
| `gather` | Vector/BM25、多知识库并行检索 |
| `TaskGroup` | 必须整体成功的并行步骤 |
| Timeout | Embedding、ES、Rerank、LLM |
| Cancellation | 客户端断开、服务关闭、Agent 终止 |
| `async with` | 连接、事务、Client 生命周期 |
| dataclass | SearchHit、Evidence、RetrieveResult |
| Pydantic | HTTP Schema、配置、LLM 结构化输出 |
| Protocol | Repository、Embedder、Retriever、Reranker |
| 类型收窄 | JSONB、可空查询结果、联合类型 |
| 后台 Task | Langfuse 等允许旁路失败的短任务 |
| Celery | 文档索引等必须可靠执行的长任务 |

后续看到这样的结构时，应该能解释它的设计意图：

```text
RetrieveUseCase
├── 依赖 Retriever Protocol，而不是具体 SDK
├── 并行执行 Vector 和 BM25
├── 每条分支拥有独立超时
├── 单路失败转换为明确降级结果
├── 两路失败抛出业务可识别异常
└── 取消始终向上传播
```

---

## 20. 本篇实战任务

### 20.1 基础任务

1. 运行 `async_type_lab.py`；
2. 记录顺序执行和并发执行的耗时；
3. 模拟 Vector 超时；
4. 模拟 BM25 异常；
5. 模拟两路同时失败；
6. 验证正常空结果不会被标记为降级。

### 20.2 类型任务

1. 定义 Embedder、Retriever、Reranker Protocol；
2. 使用 dataclass 定义 SearchHit、BranchOutcome、HybridResult；
3. 为公开函数补齐参数和返回类型；
4. 不在核心结构中使用裸 `dict`、裸 `list` 和无边界 `Any`；
5. 使用 Pyright 或 Mypy 检查代码。

### 20.3 进阶任务

1. 为 FakeRetriever 增加随机延迟；
2. 为每条分支配置不同超时；
3. 增加 PassthroughReranker；
4. 为整体检索增加总预算；
5. 改用 TaskGroup，但保留单路降级语义；
6. 取消任务后验证 `finally` 一定执行；
7. 输出 JSON 格式的诊断信息。

### 20.4 思考任务

- 为什么 Vector 和 BM25 适合并发？
- 为什么 Rewrite 与检索通常不能并发？
- 为什么文档索引不适合 fire-and-forget？
- 为什么返回空数组会掩盖检索故障？
- 为什么取消不应该转成普通降级？
- 为什么 Protocol 不应包含具体 SDK 类型？

---

## 21. 本篇验收标准

完成本篇后，应能不看文章回答：

1. Python coroutine 与 JavaScript Promise 的关键差异是什么？
2. 调用 `async def` 后，代码为什么可能还没有执行？
3. Task 与 coroutine 有什么区别？
4. `async def` 中的 `time.sleep` 为什么阻塞服务？
5. `gather` 与 `TaskGroup` 的失败语义有什么差别？
6. 单路可降级检索为什么不能简单使用 fail-fast？
7. 超时与取消是什么关系？
8. 为什么必须重新抛出 `CancelledError`？
9. dataclass 与 Pydantic 分别放在哪一层？
10. Protocol 与 TypeScript interface 有什么异同？
11. 为什么 `Any` 会降低整条调用链的类型价值？
12. 什么任务可以用进程内 Task，什么任务必须用 Celery？

代码验收：

- Vector/BM25 确实并发执行；
- 一路超时仍能返回另一路结果；
- 两路失败产生明确错误；
- 正常空结果与故障可以区分；
- 所有 Task 都被等待、保存或纳入结构化作用域；
- 后台 Task 有强引用、异常处理和关闭策略；
- 资源清理使用 `async with` 或 `try/finally`；
- 三个端口都有最小 Protocol；
- 核心函数通过静态类型检查。

---

## 22. 常见面试问题

### 22.1 Python asyncio 是多线程吗？

不是。事件循环通常在单线程中协作调度协程。I/O 等待时协程让出执行权，从而提高 I/O 密集任务吞吐量。CPU 密集任务需要进程、Worker 或可释放 GIL 的实现。

### 22.2 `gather` 中一个任务失败，其他任务会自动取消吗？

默认不会因为第一个异常传播而自动取消其他任务。需要结构化 fail-fast 时使用 TaskGroup；业务允许单路失败时，在分支内部转换成明确结果。

### 22.3 为什么异步代码仍需要连接池？

异步不会消除数据库连接成本和服务端连接上限。连接池用于复用连接、控制并发并管理生命周期。

### 22.4 Protocol 与抽象基类有什么区别？

Protocol 使用结构化类型，对象不必显式继承；抽象基类强调名义继承，并能在运行时阻止未实现抽象方法的类实例化。

### 22.5 为什么 Pydantic 不替代所有 dataclass？

Pydantic 擅长边界解析和验证，但会把框架能力带入领域层。内部可信数据使用 dataclass 更轻量，也能保持业务与 HTTP、配置框架解耦。

### 22.6 什么是结构化并发？

子任务生命周期被限制在明确作用域内，父任务退出前处理所有子任务的完成、异常或取消。TaskGroup 是 Python 的结构化并发工具。

---

## 23. 总结

这一篇没有实现真正的向量数据库或 Elasticsearch，但已经建立 ContextForge 后续代码最重要的执行模型：

```text
用 Protocol 隔离具体实现
→ 用 dataclass 表达内部结果
→ 用 asyncio 并发等待独立 I/O
→ 用 timeout 限制外部依赖
→ 用明确结果表达单路降级
→ 用取消传播停止整条调用链
→ 用 async with/finally 管理资源
→ 用静态类型检查提前发现接口错误
```

可靠的异步系统，不是到处添加 `async`，而是每一个 Task 都有归属，每一次等待都有时间边界，每一种失败都有清楚语义，每一项资源都有释放路径。

下一篇将进入阶段 0 的工程基线：检查项目结构、构建、类型、测试、数据库迁移和 Docker 环境，区分代码失败、环境失败与外部依赖失败，为后续功能开发建立可信起点。
