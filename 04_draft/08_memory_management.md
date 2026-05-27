# Ch.8 Memory Management 记忆管理

## 定义

Memory Management 是一组让 agent 突破单次 LLM context window 限制、跨轮次保留并按需检索信息的策略。它把"什么应该留在窗口里"、"什么应该外置"、"外置的怎么取回来"这三个问题拆开来回答。学术界常把它对应到人类记忆的三层结构：sensory memory（嵌入向量）/ short-term working memory（in-context）/ long-term memory（外部 vector store） [L1]。但 2024-2025 年的生产实践，关注点已经从"装多少"转向"装什么"——A2 把它直接命名为 *context engineering*，并把 context 重新定义为 finite resource [A2]。

记忆不是越多越好。把所有过去对话堆进窗口，性能不是线性下降而是断崖：transformer 的 n² attention pairs 在长序列上把信号摊薄到几乎听不见——这就是 *context rot* [A2]。所以 Memory Management 的真正命题是：**在每一轮 inference 之前，决定哪些 token 值得占用 attention budget**。

## 动机

agent 需要 memory 的场景至少有三类：

1. **跨轮次保留任务状态**：用户在第 3 轮说"用上面那个 query 再跑一次"，agent 必须能引用第 1 轮的产物。
2. **跨 session 保留用户偏好**：一个 personal assistant 不该每次重新问"你想用哪个时区"。
3. **跨任务积累领域知识**：客服 agent 解决过的工单、Voyager 学会的 Minecraft 技能、Generative Agents 形成的人际关系——这些都是要在未来任务里复用的资产。

没有显式记忆设计的 agent 会在两个极端之间摇摆：要么把 history 全塞进窗口（撞 context rot、撞窗口上限、撞账单），要么完全无状态（每次重新解释自己是谁、用户要什么）。Memory Management 提供中间路径。

A2 把动机说得最直接：

> Context, therefore, must be treated as a finite resource with diminishing marginal returns. [A2]

> Like humans, who have limited working memory capacity, LLMs have an "attention budget" that they draw on when parsing large volumes of context. [A2]

attention budget 是一个比 token budget 更精确的概念——它强调的是即便没撞窗口上限，每多一个 token 也在稀释模型对真正相关 token 的注意力。

## 结构

把 Memory Management 拆成两层 + 一个 retrieval 函数。

### Short-term: in-context window

短期记忆就是当前 prompt 里塞着的所有 token——system prompt、tool definitions、message history、retrieved chunks。它的约束是窗口大小（200k / 1M），但真正的瓶颈是 attention budget。三种 in-context 压缩策略 [A2]：

**Compaction（窗口接近上限时摘要重启）。** Claude Code 的做法：把整段 message history 喂给模型，让它生成一段摘要，保留架构决策、未解决 bug、关键实现细节，丢掉冗余的 tool 输出，然后用 *summary + 最近 5 个访问过的文件* 重启窗口 [A2]。tuning 的窍门是**先最大化 recall（不要漏关键信息），再调 precision（再删多余）**。compaction 的艺术在于取舍：

> The art of compaction lies in the selection of what to keep versus what to discard, as overly aggressive compaction can result in the loss of subtle but critical context whose importance only becomes apparent later. [A2]

**Structured note-taking（NOTES.md 模式）。** agent 主动把状态写到窗口外的文件里（NOTES.md、TODO.md、memory tool），需要时再 cat 回来。Claude Plays Pokémon 是经典案例：agent 在数千步操作里维护类似"for the last 1,234 steps I've been training my Pokémon in Route 1, Pikachu has gained 8 levels toward the target of 10"的精确记账 [A2]。重启窗口后读回 NOTES，就能继续上次的多小时训练序列。

**Tool result clearing（最轻量的 compaction）。** 一个 tool 调用过、结果用过之后，原始 result 留在 history 里基本是死重——把它从 history 里抹掉，只留"这个 tool 调过、用了什么参数"的元信息。Claude Developer Platform 已经把这做成了 first-class feature [A2]。

### Long-term: external store

外部存储是 vector DB + ANN（approximate nearest neighbor）的标准栈。L1 列出的算法谱系：LSH、ANNOY、HNSW、FAISS、ScaNN——主流生产选 HNSW 或 FAISS，云上选 Pinecone/Weaviate/Milvus/pgvector。

按内容类型至少要分三类 store，不要混到一个 collection 里：

- **Episodic memory**：发生过的具体事件（对话片段、任务 trajectory）。Reflexion 的 *episodic verbal memory* 是典型——把上次失败的 reflection 文本存起来，下次重试前作为 hint 注入 [L1]。
- **Semantic memory**：抽象后的事实和知识（用户偏好、领域 schema、产品文档）。Generative Agents 的 reflection 输出（"Klaus is dedicated to his research"）就属于这一类。
- **Procedural memory**：会做的技能（可执行代码、工作流模板）。Voyager 的 skill library 是教科书例子（参见 Ch.9）。

混到一个 store 的代价：检索"用户上次提到他的过敏"时，semantic 类的产品 FAQ 抢走了 top-k，episodic 类的对话片段被挤掉。

### Retrieval：recency + importance + relevance

如何从 long-term store 里取回相关记忆？Generative Agents (R9) 给出了至今仍是基线的三因子公式 [R9]：

```
score(m, q) = α_rec · 0.995^Δhours
            + α_imp · importance/10           # importance: 1-10 from LLM call
            + α_rel · cos(embed(m), embed(q))
            with α_rec = α_imp = α_rel = 1
            and each component min-max scaled to [0,1] across candidates
```

三个分量分别捕捉：**recency**（指数衰减，每过 1 小时乘 0.995，约 138 小时半衰）/ **importance**（一次 LLM call 给 1-10 评分，刷牙=1，分手=10）/ **relevance**（query embedding 与 memory embedding 的余弦）。三项 min-max normalize 后等权相加，取 top-k 直到塞满 budget。

importance 评分的 prompt 在 paper 里是硬编码的，值得抄下来：

> On the scale of 1 to 10, where 1 is purely mundane (e.g., brushing teeth, making bed) and 10 is extremely poignant (e.g., a break up, college acceptance), rate the likely poignancy of the following piece of memory. [R9]

"buying groceries"得 2，"asking your crush out"得 8。

R9 还引入了 **reflection**：当最近一批 observation 的 importance 之和超过 **150** 时（每天约触发 2-3 次），agent 主动调一次 LLM 问"基于这 100 条最近记忆，可以提炼出哪 3 个 high-level 问题？"——然后再让 LLM 回答每个问题、把答案当成新 memory 写回 stream（标记为 reflection 类型，带上引用的 source memory ID）。reflection 本身可以被再次 reflect，形成 tree of progressively abstract thoughts [R9]。

## 示例

### 一个最小可用的 memory stream

直接抄 R9 的核心数据结构 + retrieve 函数 [R9]：

```python
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Callable

@dataclass
class MemoryRecord:
    text: str
    created_at: datetime
    last_accessed_at: datetime
    importance: int                        # 1-10 from LLM call
    embedding: list[float]
    kind: Literal["observation", "reflection", "plan"]
    citations: list[int] = field(default_factory=list)  # for reflections

def hours_since(t: datetime, now: datetime) -> float:
    return (now - t).total_seconds() / 3600.0

def cosine(a: list[float], b: list[float]) -> float:
    import math
    dot = sum(x*y for x, y in zip(a, b))
    na = math.sqrt(sum(x*x for x in a))
    nb = math.sqrt(sum(y*y for y in b))
    return dot / (na * nb + 1e-9)

def min_max(xs: list[float]) -> list[float]:
    lo, hi = min(xs), max(xs)
    if hi - lo < 1e-9:
        return [0.5] * len(xs)
    return [(x - lo) / (hi - lo) for x in xs]

def retrieve(
    query: str,
    memory_stream: list[MemoryRecord],
    embed: Callable[[str], list[float]],
    k: int = 10,
    now: datetime | None = None,
) -> list[MemoryRecord]:
    now = now or datetime.now()
    q_emb = embed(query)
    rec, imp, rel = [], [], []
    for m in memory_stream:
        rec.append(0.995 ** hours_since(m.last_accessed_at, now))
        imp.append(m.importance / 10.0)
        rel.append(cosine(q_emb, m.embedding))
    rec_n, imp_n, rel_n = min_max(rec), min_max(imp), min_max(rel)
    scored = [
        (rec_n[i] + imp_n[i] + rel_n[i], memory_stream[i])
        for i in range(len(memory_stream))
    ]
    scored.sort(key=lambda x: -x[0])
    chosen = [m for _, m in scored[:k]]
    for m in chosen:
        m.last_accessed_at = now
    return chosen
```

写入侧的对应代码：

```python
def add_observation(stream, text, embed, llm_importance):
    now = datetime.now()
    stream.append(MemoryRecord(
        text=text,
        created_at=now,
        last_accessed_at=now,
        importance=llm_importance(text),    # 1-10 LLM call
        embedding=embed(text),
        kind="observation",
    ))

def maybe_reflect(stream, llm, embed, threshold=150):
    recent = [m for m in stream[-100:] if m.kind == "observation"]
    if sum(m.importance for m in recent) < threshold:
        return
    questions = llm(f"Given the {len(recent)} most recent records, "
                    f"what are 3 most salient high-level questions...")
    for q in questions:
        cited = retrieve(q, stream, embed, k=15)
        insight = llm(f"From {format(cited)}, infer 5 high-level insights "
                      f"(format: insight (because of 1, 5, 3))")
        for line in insight.splitlines():
            text, cite_ids = parse_insight(line)
            stream.append(MemoryRecord(
                text=text,
                created_at=datetime.now(),
                last_accessed_at=datetime.now(),
                importance=llm_importance(text),
                embedding=embed(text),
                kind="reflection",
                citations=cite_ids,
            ))
```

这套代码跑得起 25 个 NPC 模拟整两天的 Smallville——TrueSkill 评分 μ=29.89，比无 reflection 的 ablation 高了 8.16 个标准差 [R9]。它也是几乎所有生产 memory framework 的祖宗。

### Compaction 提示词骨架（A2 风格）

```python
COMPACT_PROMPT = """
You are about to be reset. Summarize the conversation so far into a compact form
that preserves:
- Architectural / design decisions made
- Unresolved bugs and their reproduction steps
- Implementation details (function names, key data structures) likely needed next
- User constraints stated earlier (deadlines, must-have features, do-not-touch areas)

Discard:
- Verbatim tool outputs that have already been summarized
- Redundant clarifications
- Polite chit-chat

Output a single markdown document <= 3000 tokens.
"""

def compact_if_needed(history, threshold=0.8 * MAX_CTX):
    if token_count(history) < threshold:
        return history
    summary = llm(COMPACT_PROMPT + format(history))
    recent_files = last_n_accessed_files(history, n=5)
    return [{"role": "system", "content": summary}] + recent_files
```

调 prompt 时按 A2 的方法：先在复杂的 agent trace 上 maximize recall（确保每条关键信息都被摘到），再迭代提升 precision（删冗余）[A2]。

## 框架对比

四个框架对 Memory Management 的态度差异很大 [D Pattern 8]：

| Framework | 短期记忆 | 长期记忆 | 关键限制 |
|---|---|---|---|
| **LangGraph** | `StateGraph` 的 typed state，按 thread 隔离 | checkpointer 持久化 state；Store API 做 long-term | state schema 强类型，跨 thread 共享要走 Store |
| **AutoGen** | 每个 `UserTask` 自带 `context: List[LLMMessage]` | 无 built-in long-term primitive | message 之间显式追加 context，没有 shared store |
| **CrewAI** | crew-level memory（`Crew(memory=True)`） | short-term / long-term / entity / contextual 四层 | 抽象最丰富但黑盒程度也最高 |
| **Google ADK** | `session.state` 共享 whiteboard | 通过 output_key 写入、下游 `{key}` 插值读取 | 字符串 key，没 schema，容易撞名 |

LangGraph 的强类型 state + checkpointer 最接近"数据库式"的记忆管理，可观测、可重放；AutoGen 把记忆传递做成 message 协议的一部分，最 actor-model 化，但跨 agent 共享要自己搭 store；CrewAI 的多层 memory 抽象上手快，但你不容易精确控制哪条信息进了哪一层；ADK 的 `session.state` 像一块小白板，简单到几乎不算 abstraction，胜在直观但靠用户约定 key 命名。

没有一家把 R9 的 recency/importance/relevance 三因子检索内置——这层都需要用户自己实现，或者接 LangMem、Mem0、Letta（前 MemGPT）这类专门的 memory 中间件。

## 坑

**塞太满，撞 context rot。** A2 的核心警告：n² attention pairs 在长 context 上把信号摊薄，模型表面"读到了"，实际回忆精度断崖 [A2]。需要时拿出 needle-in-a-haystack benchmark 自己跑一遍，看你用的模型在你的实际 context 长度上还剩多少 recall。

**Compaction 太激进，丢了关键决策上下文。** A2 原话：

> overly aggressive compaction can result in the loss of subtle but critical context whose importance only becomes apparent later. [A2]

典型症状：摘要里没保留"用户上周说他们的 PostgreSQL 是 14 不是 15"，下次 agent 又给出 15 的语法。fix：在 compaction prompt 里枚举必须保留的类别（constraints、decisions、known bugs），不要让模型自己判断"重要性"。

**用一个 vector store 装一切，没区分 conversation history / domain knowledge / user preferences。** 检索时不同类型互相挤压。fix：分 collection、分 namespace，retrieval 时按需 query 多个。

**Importance score 全打 5 分（没分辨力）→ 退化为纯 recency。** R9 的公式假设 importance 跨记忆有显著方差；如果你的 LLM 评分集中在 4-6 区间，三因子里只剩两因子在做事。fix：检查 importance 分布；如果方差小，要么调 prompt 拉开尺度（给模型更明确的 anchor 例子），要么直接砍掉这一项。

**没有 forgetting 策略 → 长期记忆无限膨胀。** R9 没显式处理 forgetting，靠 recency 衰减让旧记忆"自然"在排序上沉底，但 store 本身不缩。生产里要么定期归档（>180 天不访问就移出 hot store），要么主动 reflection 后删除被引用的原始 observation，要么按 importance 阈值剪枝。

**Reflection 触发阈值拍脑袋。** R9 用 150 是基于 GPT-3.5 + 1-10 importance 分布的经验值。换模型、换评分尺度，这个阈值必须重新校准。生产里建议看实际触发频率（R9 是每 agent 每天 2-3 次），用频率反推阈值，比直接抄数字稳。

**Sub-agent 返回的 summary 太短，丢了 lead agent 决策需要的信号。** A2 的多 agent 架构里，subagent 用几万 token 探索后只返回 1-2k token summary [A2]——summary 模板设计糟糕的话，lead agent 拿到的就是一段没有 file path、没有具体数字的"概述"。fix：summary 模板要强制带回 evidence (file:line、原文片段、关键数字)。

## 何时不该用

- **单次任务无后续。** 一个 PDF 摘要 endpoint，调一次就返回——根本没有"下一轮"，long-term memory 是纯成本。
- **记忆内容是结构化数据。** 用户的订单历史、账户余额、库存数量——这些进数据库直接 SQL 查更可靠、更便宜、更可审计。不要用 vector store 检索"用户上个月买了什么"，用 `SELECT`。
- **合规要求"无记忆"。** 某些金融、医疗场景下，跨 session 保留用户信息触发合规问题。直接强制无状态。
- **基座模型自己记得住。** 真正的 short context 任务（< 10k token），现代模型 perfect recall，加 retrieval 层只是引入失败模式。

## 与其他模式关系

- **RAG (Ch.14)** 是 Memory Management 的近亲：同样是 retrieval-augmented context。差别在 source——memory 检索的是 agent 自己产生过的内容，RAG 检索的是外部静态知识。底层基础设施（vector DB + ANN + retrieval scoring）是共用的。
- **Reflection (Ch.4)** 的输出可以写入 long-term memory，这就是 *Reflexion* 模式 [L1]：失败一次，reflection 出来的 lesson 进 episodic memory，下次重试前注入。Memory 是 Reflection 的持久化层。
- **Learning and Adaptation (Ch.9)** 的 Voyager skill library 是 procedural memory 的特例——存的是可执行代码，不是文本观察。
- **Resource-Aware Optimization (Ch.16)** 的核心机制就是 context curation——决定哪些 token 进 attention budget。Memory Management 是它的实现层。
- **Prioritization (Ch.20)** 决定多个待保留记忆冲突时谁留下——importance score 是 prioritization 的一个具体实现。
- **Multi-Agent Collaboration (Ch.7)** 的 sub-agent isolation 是 A2 的第三大 memory 策略——把 detailed context 隔离在 subagent 窗口里，只把 condensed summary 返回 lead agent [A2]。这是 Memory Management 与 Multi-Agent 的天然耦合。

记忆管理本质是一个 attention budget 分配问题。框架可以帮你存、帮你取，但"留什么、丢什么、什么时候 compact、什么时候 reflect"这些决策是产品级判断——没人能替你做。R9 给了公式，A2 给了三大策略，剩下的是测、调、再测。
