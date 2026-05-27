
> [← 返回总索引](README.md)

## 本部分目录

- [Ch.8 Memory Management 记忆管理](#ch8-memory-management-记忆管理)
- [Ch.9 Learning and Adaptation 学习与自适应](#ch9-learning-and-adaptation-学习与自适应)
- [Ch.10 Model Context Protocol (MCP) 模型上下文协议](#ch10-model-context-protocol-mcp-模型上下文协议)
- [Ch.11 Goal Setting and Monitoring 目标设定与监控](#ch11-goal-setting-and-monitoring-目标设定与监控)
- [Ch.14 Knowledge Retrieval (RAG) 知识检索](#ch14-knowledge-retrieval-rag-知识检索)

---

# Part III — 状态与知识层（State & Knowledge）

---

# Ch.8 Memory Management 记忆管理

## 定义

Memory Management 是一组让 agent 突破单次 LLM context window 限制、跨轮次保留并按需检索信息的策略。它把"什么应该留在窗口里"、"什么应该外置"、"外置的怎么取回来"这三个问题拆开来回答。学术界常把它对应到人类记忆的三层结构：sensory memory（嵌入向量）/ short-term working memory（in-context）/ long-term memory（外部 vector store） [L1]。但 2024-2025 年的生产实践，关注点已经从"装多少"转向"装什么"——A2 把它直接命名为 *context engineering*，并把 context 重新定义为 finite resource [A2]。

记忆不是越多越好。把所有过去对话堆进窗口，性能不是线性下降而是断崖：transformer 的 n² attention pairs 在长序列上把信号摊薄到几乎听不见——这就是 *context rot* [A2]。所以 Memory Management 真正要解决的问题是：**在每一轮 inference 之前，决定哪些 token 值得占用 attention budget**。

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

---

# Ch.9 Learning and Adaptation 学习与自适应

## 定义

Learning and Adaptation 指 agent 在部署后通过经验改进自身的机制。需要立刻区分三层 [L1, R10, A5]：

1. **Within-task adaptation**：当前任务内部的迭代修正。Reflection loop（Ch.4）就是这一层——agent 看 critic 反馈，下一轮 prompt 自动改写。
2. **Across-task in-context adaptation**：完成一个任务后，把"学到的东西"持久化下来，未来其他任务通过 retrieval 复用。Voyager 的 skill library [R10]、Anthropic Skills [A5] 是这一层的代表。模型权重不变，靠 context 注入实现专精化。
3. **Weight updates**：真的去训。Toolformer 的 self-supervised 工具数据生成 [L1, R5]、Chain of Hindsight (CoH) 的 ranked-outputs fine-tune [L1]、Algorithm Distillation (AD) 的 cross-episode RL trajectory distill [L1] 都属于这一层。

2023-2025 主流路线明显是**第二层**——*specialization-by-context, not by weights*。原因很直白：fine-tune 一次就要重跑 eval、防 catastrophic forgetting、付训练账单、走 model release 流程；而 in-context skill library 只要 vector DB 加 read/write 权限，今天部署明天就能复用。能力主要由基座模型给，agent 把这个能力组织成可检索的 procedural memory。

> Skills are temporally extended, interpretable, compositional. [R10]

这句话是 Voyager 论文对 skill 的定义，也是这一层 adaptation 想要的所有性质：跨时间步、人能读懂、可以拼装。

## 动机

为什么不直接 fine-tune？三个反对理由：

1. **成本与延迟。** 一次 fine-tune 几小时到几天，eval 套件再跑一遍，最快也要半天循环。而新增一条 skill 是一次 vector insert，秒级。
2. **Catastrophic forgetting。** 在新数据上 fine-tune，旧能力可能退化——这是经典问题，目前没干净的解法。in-context 增量没这个问题：你加一条 skill，其他 skill 一字不变。
3. **可解释性。** Fine-tune 后模型行为为什么变？打开权重看不出来。skill library 你随时可以 `cat` 出来读，看每一条到底教了什么、覆盖什么场景。

那为什么 in-context 也不够？因为 context window 有限——你不可能把"会做的全部事情"一次塞进窗口。所以 across-task in-context adaptation 真正要解决的问题是：**把会做的事情用结构化方式存到窗口外，按需检索回来**。Voyager 用 vector DB 索引 JS 函数，Anthropic Skills 用文件系统 + progressive disclosure，本质都是回答同一个问题。

> Multi-episodic contexts of 2-4 episodes are necessary to learn a near-optimal in-context RL algorithm. The emergence of in-context RL requires long enough context. [L1]

这是 AD 论文的关键发现：足够长的多 episode context 就能让 in-context RL 浮现——又一个证据，说明"靠 context 而非靠权重"在 2023 之后越来越成立。

## 结构

### 三层 adaptation 全景

```
┌──────────────────────────────────────────────────────────────────┐
│ Layer 1: Within-task                                             │
│ - Reflection loop (Pattern 4)                                    │
│ - Self-critique → next-iter prompt                               │
│ - Lifetime: single task                                          │
└──────────────────────────────────────────────────────────────────┘
                              ▲
                              │
┌──────────────────────────────────────────────────────────────────┐
│ Layer 2: Across-task in-context  ← MAINSTREAM 2023-2025           │
│ - Voyager skill library: vectorDB[Skill(desc, code, embedding)]  │
│ - Anthropic Skills: filesystem + SKILL.md + progressive disclosure│
│ - Reflexion episodic memory: failed-trial lessons                │
│ - Lifetime: across tasks, single agent install                   │
└──────────────────────────────────────────────────────────────────┘
                              ▲
                              │
┌──────────────────────────────────────────────────────────────────┐
│ Layer 3: Weight updates                                          │
│ - Toolformer: self-supervised tool API insertion → fine-tune     │
│ - Chain of Hindsight: ranked outputs → fine-tune on top-ranked   │
│ - Algorithm Distillation: cross-episode trajectories → policy    │
│ - Lifetime: baked into model checkpoint                          │
└──────────────────────────────────────────────────────────────────┘
```

### Voyager 的 skill library：layer-2 的范本

R10 的架构有三个耦合组件 [R10]：

1. **Automatic curriculum**：GPT-4 看着 agent 的 state（inventory、biome、time、health、hunger、prior tasks done/failed），自动提出"下一个不要太难也不要太简单"的任务。bottom-up novelty search。
2. **Skill library**：vector DB，key 是 skill description 的 embedding，value 是可执行 JS function。新任务来了，先 retrieve top-k 相关 skill 当 in-context example 喂给 codegen。
3. **Iterative prompting**：codegen 写 JS → Mineflayer 执行 → 收集 env feedback、execution error、self-verification critique → 喂回 codegen 重写。最多 4 轮，成功就把新 skill 入库，失败就丢回 curriculum 的 failed_tasks 列表。

关键细节：skill 之间会**组合**。`craftIronPickaxe` 调 `mineIronOre`，`mineIronOre` 调 `craftStonePickaxe`——新 skill 是用旧 skill 写的，能力以代码组合的方式复利增长，几乎不会 forget。

### Anthropic Skills：layer-2 的工程化标准

A5 把 Voyager 的核心想法搬到了通用 agent 上 [A5]。一个 Skill 就是一个目录：

```
my-skill/
├── SKILL.md                        # required: YAML frontmatter + body
├── reference.md                    # optional, lazy-loaded
├── forms.md                        # optional, lazy-loaded
└── scripts/
    └── extract_form_fields.py      # optional, executed not read
```

`SKILL.md` 的 frontmatter 是 routing signal：

```markdown
---
name: pdf
description: Use when the user needs to manipulate PDFs — extract form fields,
  fill out forms, edit text, merge or split documents. Not for read-only PDF
  question-answering, which Claude can already do.
---

# PDF skill

Core workflow:
1. To inspect a PDF's structure, run `python scripts/extract_form_fields.py <path>`.
2. To fill a form, see forms.md.
3. For other PDF manipulations, see reference.md.
```

**Progressive disclosure 三层**——这是 A5 的核心设计 [A5]：

```
LEVEL 1 (always in system prompt, ~100 tokens per skill):
  metadata only — { name, description }
       │  model decides "this skill applies"
       ▼
LEVEL 2 (Bash: `cat my-skill/SKILL.md`):
  full SKILL.md body — core instructions, table of contents
       │  model encounters "see forms.md"
       ▼
LEVEL 3 (Bash: `cat my-skill/forms.md`):
  domain-specific deep dive, loaded only for this scenario
       │  bundled scripts run as tools, output piped through
       ▼
LEVEL 4 (executable code):
  python script processes 200-page PDF without loading content into context
```

> Agents with a filesystem and code execution tools don't need to read the entirety of a skill into their context window when working on a particular task. This means that the amount of context that can be bundled into a skill is effectively unbounded. [A5]

这是关键洞察：因为 agent 有 filesystem + code execution，skill 的体积**不受 context window 限制**——一个 skill 可以挂几百个 reference 文档、几十个 Python 脚本，agent 只在确实需要时才读。

A5 同时强调 Skills 是 MCP 的**互补**而非替代 [A5]：MCP 暴露 tools（capabilities），Skills 教 workflows（how to use those tools）。两者配合，再叠上 A4 的 code execution（Ch.10），就是 Anthropic 2025 stack 的核心三角。

## 示例

### Voyager 风格 skill library 的最小实现

```python
from dataclasses import dataclass
from typing import Callable

@dataclass
class Skill:
    description: str           # "Craft a stone pickaxe given 3 cobble..."
    code: str                  # Executable JS function
    embedding: list[float]     # = embed(description)

class SkillLibrary:
    def __init__(self, embed: Callable[[str], list[float]]):
        self.skills: list[Skill] = []
        self.embed = embed

    def add(self, description: str, code: str):
        self.skills.append(Skill(description, code, self.embed(description)))

    def search(self, query: str, k: int = 5) -> list[Skill]:
        q = self.embed(query)
        return sorted(self.skills, key=lambda s: -cosine(q, s.embedding))[:k]

def attempt_task(
    task: str,
    state: dict,
    library: SkillLibrary,
    llm,
    sandbox,
    self_verify,
    max_attempts: int = 4,
):
    # 1. GPT-3.5 自问自答出 "approach hint"，concat 上 state 作为检索 query
    hint = llm(f"How would you approach: {task}\nGiven state: {state}")
    retrieved = library.search(hint + format(state), k=5)

    code, env_fb, exec_err, critique = None, None, None, None
    for attempt in range(max_attempts):
        code = llm(
            CODE_GEN_PROMPT,
            task=task,
            state=state,
            retrieved_skills=retrieved,   # in-context skill examples
            prev_code=code,
            env_fb=env_fb,
            exec_err=exec_err,
            critique=critique,
        )
        env_fb, exec_err = sandbox.run(code)
        success, critique = self_verify(task, new_state=sandbox.read_state())
        if success:
            desc = llm(f"Describe this skill in one sentence: {code}")
            library.add(desc, code)
            return code
    return None    # caller logs to failed_tasks; curriculum picks next task
```

代码生成 prompt 的关键指令（R10 论文里强调过两次）：

> Your function will be reused for building more complex functions. Therefore, you should make it generic and reusable. [R10]

这条指令把 skill 推向"原语"而不是"一次性脚本"——这是组合性的 prompt 级 enabler。

### Skill 检索的两阶段查询

R10 的检索 query 是个有意思的设计——不是直接用 task 文本检索，而是两阶段 [R10]：

```python
def voyager_retrieve(task, state, library, llm):
    # Stage 1: GPT-3.5 produces a "general approach suggestion"
    hint = llm(f"""You will be given a task. Describe in 1-2 sentences a
                   general approach to solve it. Do not write code.
                   Task: {task}""")
    # Stage 2: concat hint + state, embed, search
    query = hint + "\n" + format_state(state)
    return library.search(query, k=5)
```

直接用 raw task 检索的命中率低——task "Craft a stone pickaxe" 跟 skill description "Mine stone with a wooden pickaxe" 余弦相似度不高，但 hint "first mine stone, then craft pickaxe at workbench" 跟二者都更近。这种 hypothetical document expansion 的思路在通用 RAG 里也好用（HyDE）。

### Skill library 的 ablation 数据

R10 的关键数字一定要给出来 [R10]：

| 指标 | Voyager vs 基线 |
|---|---|
| 160 iter 内独特物品数 | **63** vs 基线，**3.3×** |
| 木镐解锁迭代数 | **6 ± 2** vs AutoGPT 92，**15.3×** 加速 |
| 石镐解锁 | **11 ± 2** vs 94，**8.5×** |
| 铁镐解锁 | **21 ± 7** vs 135，**6.4×** |
| 钻石镐 | **102 (1/3)** — 唯一达成的方法 |
| 地图遍历距离 | **2.3×** baselines |

ablation 同样关键 [R10]：去掉 automatic curriculum → 物品数 **−93%**；去掉 skill library → 后期 plateau，能力不再复利；去掉 self-verification → **−73%**（这是最关键的反馈通道）；用 GPT-3.5 替 GPT-4 → 物品数 **5.7×** 减少。

这告诉你两件事：第一，skill library 本身就贡献了显著的样本效率提升；第二，整个 layer-2 路线对底座模型的代码能力非常敏感——基座弱，这套不 work。

## 框架对比

D Pattern 9 的结论很简短：**四个框架都没有 first-class learning primitive** [D Pattern 9]。

| Framework | 现状 | 替代做法 |
|---|---|---|
| **LangGraph** | 无 | feedback 存 long-term store，离线 fine-tune / prompt-tune，redeploy |
| **AutoGen** | 无 | 持久化 conversation trace，外部走 fine-tune pipeline |
| **CrewAI** | 无 | 把 telemetry 交给外部训练，记忆跨 run 复用 |
| **Google ADK** | 无 | 抓 session trace，用 Vertex AI eval 做离线提升 |

四家最接近"运行时学习"的能力，都只是 within-task 的 iterative refinement loop（LangGraph evaluator-optimizer / AutoGen reflection / ADK `LoopAgent`）——它们学的是"这一次任务怎么改写"，不是"以后遇到同类任务怎么直接做"。

**Anthropic Skills 是目前最接近 first-class adaptation primitive 的成品标准。** 2025-12-18 起 Skills 成为开放标准（agentskills.io），Claude.ai / Claude Code / Claude Agent SDK / Developer Platform 全线支持 [A5]。其他框架想吃这套范式，要么自己实现一遍 Voyager-style 检索循环，要么等 Skills 标准被各家适配。

> Anthropic plans to let agents create, edit, and evaluate Skills on their own — closing the loop with R10 Voyager's self-generated skill library. [A5]

这是路线图：当 agent 能自己写 skill，layer-2 就和 Voyager 完全闭合。

## 坑

**默认 fine-tune 而不是先试 in-context。** 成本+遗忘风险+合规审批。生产里先把任务跑到 layer-2（in-context skill library + RAG）能解决多少；解决不了的部分再考虑 fine-tune。SOP 反过来基本都翻车。

**Skill description 写得不准。** A5 反复强调：

> The name and description are the entire routing signal. Monitor real trajectories; watch for over- or under-triggering. [A5]

库再大，检索不到等于没有。一个常见反模式："PDF skill"—— description 只写功能（"manipulate PDFs"），没写**不该用**的场景（"not for question-answering"）。结果 read-only Q&A 也被路由到 PDF skill，多绕一圈失败。fix：description 必须含 *Use when* + *Don't use when* 两段，写法和 agent skill 自己一样。

**Skill library 无版本。** 旧 skill 引用了已变 API，半年后跑挂。fix：skill 加 frontmatter 里加 `version`、`api_dependencies` 字段；老的标 deprecated 不删，留 sunset 期。

**Catastrophic forgetting 没监控（layer 3）。** 真去 fine-tune 了，新数据上效果好，老任务上偷偷退化。fix：每次 fine-tune 后跑全 regression suite，不只是新场景。

**Self-verification 比 task 本身还难。** Voyager 的 ablation：去掉 self-verification 直接 −73% [R10]。但反过来——如果 verification 本身需要 LLM judge，judge 又是同一个模型，会出现 self-evaluation blindness（同一个模型既出题又判题，错也判对）。fix：verification 尽量走 environment ground-truth（执行返回的 state diff），LLM judge 只做最后兜底。

**Skill 写得太具体，不能组合。** Voyager 的设计要求每个 skill 是"原语"——`craftStonePickaxe(bot)` 而不是 `craftStonePickaxeFromWoodInForestBiome(bot)`。后者只能用一次。fix：codegen prompt 必须要求 generic + reusable。

**忘了 progressive disclosure，把 skill 一次性全装载。** A5 的核心价值就是"按需读"。如果你把 100 个 SKILL.md 都 cat 进 system prompt，那 Skills 跟一个大 instruction 没区别——既贵又触发 context rot。fix：严格守住 level-1（只装 metadata）。

## 何时不该用

- **任务分布稳定 + 基座模型够强。** 客服 agent 处理 5 类工单，基座模型 zero-shot 就够——加 skill library 是 over-engineering，徒增检索失败模式。
- **高合规领域，每次 adaptation 都要走审批。** 医疗、金融，新加一条 skill 等于改产品行为，要走合规、要做 eval、要发版——这种场景下 in-context 的"快速迭代"优势消失，不如老老实实 fine-tune + 完整 release cycle。
- **任务空间太窄，没有"未来类似任务"可言。** 一次性数据迁移脚本，写完就丢——没必要把它做成 skill。
- **基座模型代码能力差。** R10 的数据：GPT-3.5 替 GPT-4 后能力差 5.7×。layer-2 路线对基座 codegen 敏感；如果你只能用一个二三流模型，这套机制 ROI 很低，不如直接堆 prompt example。

## 与其他模式关系

- **Reflection (Ch.4)** 是 Voyager self-verification 的本质——self-critique 是 within-task adaptation 的标准实现。layer-1 与 layer-2 在 Voyager 里通过 critic LLM 串起来。
- **Memory Management (Ch.8)** 的 procedural memory 子类就是 skill library。Skills 是 memory 的一种特殊存储——存可执行代码而非文本观察。
- **Tool Use (Ch.5)** 是 Skills 的 enabler——没有 Bash + filesystem + code execution，skill 没法被 progressive disclosure，也没法运行 bundled script。
- **MCP (Ch.10)** 与 Skills 互补：MCP 提供 *what tools exist*，Skills 提供 *how to use them for a specific workflow* [A5]。
- **Code Execution (Ch.10 的 A4 子主题)** 让 skill 里的 Python 脚本能跑——A4 + A5 是 Anthropic 2025 stack 的核心耦合。
- **Planning (Ch.6)** 在 Voyager 里以 *automatic curriculum* 形式出现——bottom-up 提出下一个任务，是 plan 的一种自动化变体。
- **Multi-Agent (Ch.7)** 与 Skills 是正交关系：一个 multi-agent 系统里，每个 agent 可以装不同的 skill set 实现 specialization。

总结一句：2025 年 *learning* 在 agent 工程里的主流意义不是"训权重"，而是"按结构化方式持久化经验，按需检索复用"。Voyager 给了科研范式，Anthropic Skills 给了工程标准，剩下的是你的产品如何把"做成功一次的事"沉淀成"以后能复用的 skill"。

---

# Ch.10 Model Context Protocol (MCP) 模型上下文协议

## 定义

Model Context Protocol (MCP) 是一个开放的 client-server 协议标准，定义 LLM agent 如何统一地与外部工具、数据源、可重用提示词模板交互 [A1, A3, A4]。它由 Anthropic 在 2024 年 11 月提出，2025 年成为事实标准：社区已经构建了数千个 MCP server，全主流编程语言都有 SDK [A4]。

**坦白一句**：MCP 是 Anthropic 主导的协议。OpenAI、Google、Mistral 等竞品在 2024-2025 年陆续表态采纳或部分兼容，但生态最浓密、文档最厚的还是 Anthropic 自家。所以这一章不可避免地"Anthropic 味道"重——这是事实，不是偏见，读者自行折算。

MCP server 暴露三种 resource [A3, A4]：

- **Resources**：可读数据（数据库行、文件、知识库片段）
- **Tools**：可调用动作（搜索、写入、执行）
- **Prompts**：交互式提示词模板（半结构化的对话脚手架）

agent 端是 MCP client，按需 discover server、加载 schema、发起调用。一次集成、跨厂商复用——这是 MCP 的承诺：

> [MCP] provides a universal protocol—developers implement MCP once in their agent and it unlocks an entire ecosystem of integrations. [A4]

## 动机

不用 MCP 的时候你怎么接工具？每个 agent × 每个 SaaS = 一对自定义集成。10 个 agent × 50 个 SaaS = 500 个适配器，每个都要单独维护 schema、错误处理、auth。这是 LangChain 早期 toolkit 爆炸的根因。

MCP 的第一层动机就是消除 N×M 集成：让 server 端写一次（"Notion MCP server"），所有支持 MCP 的 agent 都能用。

但 2025 年浮出来第二层动机，更深刻——*tool sprawl 本身就是问题*。一个 agent 装了几十个 MCP server，每个 server 暴露几十个 tool，一启动就把成千上万个 tool schema 塞进 system prompt。结果：

> 150,000 tokens → 2,000 tokens — Code execution mode dramatically improves agent efficiency. [A4]

这是 A4 给出的数据：Google Drive → Salesforce 工作流，naïve tool-calling 用 **150,000 token**，code execution with MCP 只用 **2,000 token**，削减 **98.7%** [A4]。Cloudflare 独立报告了同方向的数据，他们取名 "Code Mode"。

> The Model Context Protocol can empower LLM agents with potentially hundreds of tools — but how do we make those tools maximally effective? [A3]

A3 把这个问题命名为 *tool engineering*：MCP 不只是接口，还是一个需要工程化考虑的"context state 组件"。A2 也把 MCP server 列入"engineers must manage"的 context 状态 [A2]。

## 结构

### MCP 协议层结构

```
┌──────────────────────────────────────────────────────────────┐
│                       MCP Client (agent)                     │
│  - discovers servers                                         │
│  - lists tools / resources / prompts                         │
│  - dispatches calls, receives results                        │
└────────────────┬─────────────────────────────────────────────┘
                 │  JSON-RPC over stdio / SSE / HTTP
                 ▼
┌──────────────────────────────────────────────────────────────┐
│                        MCP Server                            │
│                                                              │
│   Resources          Tools              Prompts              │
│   ┌─────────┐       ┌──────────┐       ┌─────────────────┐   │
│   │ readable│       │ callable │       │ interactive     │   │
│   │  data   │       │ actions  │       │ templates       │   │
│   └─────────┘       └──────────┘       └─────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

每种 resource 都有 metadata（name, description, schema），可以带 **annotations** 标明它是 open-world / destructive / authenticated（A3 推荐的最佳实践 [A3]）。

### 传统 tool calling vs Code execution with MCP

这是 A4 的核心范式转移。先看传统模式 [A4]：

```
BEFORE: direct MCP tool calling
─────────────────────────────────
[ all N tool defs in system prompt ]   ← bloats context window
       │
       ▼
LLM ──tool call──► MCP server
      ◄──result──── (full transcript)    ← every intermediate flows through LLM
LLM ──tool call──► MCP server
      ◄──result──── (model rewrites transcript into next call args)
```

两个 token-eater 在这里同时出现：(1) **N 个 tool 的 schema 全装载**，agent 启动就吃几万 token；(2) **每个 tool 的 result 完整经过 LLM**，50k token 的会议纪要要"穿过模型"两次（读一次、写到下一个 call args 时再生成一次）。

A4 的方案：把 MCP server 暴露为 TypeScript 模块的文件系统，让 agent **写代码**调用 [A4]：

```
AFTER: code execution with MCP as TS modules
─────────────────────────────────────────────
                  ./servers/
                  ├── google-drive/
                  │   ├── getDocument.ts
                  │   └── index.ts
                  └── salesforce/
                      ├── updateRecord.ts
                      └── index.ts

[ system prompt + search_tools OR directory listing ]
       │
       ▼
LLM ──writes TS──► sandbox
                    ├ imports only needed modules
                    ├ runs MCP tools internally
                    └ aggregates / filters / logs
                       │
       ◄── only logged output returns to LLM ──
```

agent `ls ./servers/` 看有哪些 server，需要某个 tool 再 `cat` 对应的 `.ts` 读 schema，然后写一段 TS 把数据拉过来、在 sandbox 内处理、只 `console.log` 最终结果。中间那 50k token 的 transcript **从未进入 model context**。

### Code mode 五大收益

A4 明确列出五条 [A4]，每条都要讲：

**1. Progressive disclosure of tools。** Tool 以文件形式存在，agent 用 `ls` 和 `cat` 按需读 schema。可选搭配一个 `search_tools` 工具，带 detail-level 参数（仅 name / name+description / 完整 schema），agent 自己决定要多详细 [A4]。1000 个工具不再是 1000 × full-schema 的硬开销。

**2. Context-efficient tool results。** 在 sandbox 里 filter/transform 后再返回 LLM：

```typescript
const allRows = await gdrive.getSheet({ sheetId: 'abc123' });
const pendingOrders = allRows.filter(row => row["Status"] === 'pending');
console.log(`Found ${pendingOrders.length} pending orders`);
console.log(pendingOrders.slice(0, 5));   // 5 rows to model, not 10,000
```

`allRows` 可能是 10,000 行；只有 `pendingOrders.slice(0, 5)` 进 context。

**3. More powerful control flow。** Loop、条件、retry 都在 sandbox 里跑，不消耗 LLM 轮次：

```typescript
let found = false;
while (!found) {
  const msgs = await slack.getChannelHistory({ channel: 'C123456' });
  found = msgs.some(m => m.text.includes('deployment complete'));
  if (!found) await new Promise(r => setTimeout(r, 5000));
}
```

传统模式下这个 while 要 LLM 每轮做一次 yes/no 判断，每次都吃 model latency。code mode 下整个 loop 在 sandbox 内执行，time-to-first-token 也更快。

**4. Privacy-preserving operations。** 中间结果默认留在 sandbox。敏感数据可以由 MCP client 在进入 LLM 前 tokenize（`{ email: '[EMAIL_1]', phone: '[PHONE_1]' }`），出去时再 untokenize——PII 从 Google Sheet 流到 Salesforce 全程未进 model context [A4]。

**5. State persistence + Skills。** agent 可以写中间文件（`./workspace/leads.csv`）下次继续；写好的 snippet 可以提升为 `./skills/save-sheet-as-csv.ts` 加一个 `SKILL.md` 就变成 reusable Agent Skill [A4, A5]——这就和 Ch.9 的 Skills 标准 dovetail 上了。

## 示例

### Code mode 的一段 TS

来自 A4 的范例 [A4]：

```typescript
// Each MCP tool is a file the agent can read on demand:
// ./servers/google-drive/getDocument.ts
import { callMCPTool } from "../../../client.js";

interface GetDocumentInput   { documentId: string; }
interface GetDocumentResponse { content: string; }

export async function getDocument(input: GetDocumentInput): Promise<GetDocumentResponse> {
  return callMCPTool<GetDocumentResponse>('google_drive__get_document', input);
}
```

```typescript
// The agent writes:
import * as gdrive from './servers/google-drive';
import * as salesforce from './servers/salesforce';

const doc = await gdrive.getDocument({ documentId: 'abc123' });
const summary = doc.content.slice(0, 5000);    // sandbox 内处理

await salesforce.updateRecord({
  objectType: 'SalesMeeting',
  recordId: '00Q5f000001abcXYZ',
  data: { Notes: summary }
});
```

注意：`doc.content` 可能是 50,000 token 的完整 transcript，但 LLM 看到的只有 `summary`（5,000 字符截断版本）的 prompt 上下文——而 `summary` 本身在 sandbox 里生成、直接喂给下一个 MCP call，**整个变量从未离开 sandbox**。

### 一个最小的 MCP client + code mode loop

```python
# 1. MCP client 暴露 server 目录
class MCPCodeModeClient:
    def __init__(self, servers_dir: str = "./servers"):
        self.servers_dir = servers_dir
        self.sandbox = TypeScriptSandbox()

    def list_servers(self) -> list[str]:
        return os.listdir(self.servers_dir)

    def read_tool_schema(self, server: str, tool: str) -> str:
        return open(f"{self.servers_dir}/{server}/{tool}.ts").read()

    def run_code(self, code: str) -> str:
        return self.sandbox.execute(code, timeout_s=30, mem_mb=512)

# 2. Agent loop
SYSTEM_PROMPT = """
You have a sandbox. Available MCP servers live under ./servers/.
- Use `ls ./servers/` to see what's available.
- Use `cat ./servers/<name>/<tool>.ts` to read a specific tool's schema.
- To act, emit TypeScript inside ```ts ... ``` blocks. Code runs in sandbox.
- Only console.log output returns to you.
"""

def code_mode_agent(task: str, client: MCPCodeModeClient, llm, max_turns: int = 10):
    history = [{"role": "system", "content": SYSTEM_PROMPT},
               {"role": "user",   "content": task}]
    for _ in range(max_turns):
        reply = llm(history)
        history.append({"role": "assistant", "content": reply})
        if "```ts" in reply:
            code = extract_ts_block(reply)
            output = client.run_code(code)
            history.append({"role": "tool", "content": output})
        else:
            return reply    # final answer
    return "max_turns reached"
```

### MCP server 的 tool annotation（A3 风格）

A3 建议每个 tool 暴露 annotations 让 client 端能做权限分级 [A3]：

```typescript
export const tools = [
  {
    name: "list_documents",
    description: "List documents in a Google Drive folder.",
    inputSchema: { folderId: "string" },
    annotations: {
      readOnly: true,
      openWorld: false,            // 已知数据源
    },
  },
  {
    name: "delete_record",
    description: "Permanently delete a Salesforce record.",
    inputSchema: { recordId: "string" },
    annotations: {
      readOnly: false,
      destructive: true,           // ← client 应触发 HITL 确认
      requiresAuth: ["sf:write"],
    },
  },
];
```

client 端的 guardrail 层看到 `destructive: true` 就插入 human-in-the-loop confirm step（Ch.13）。这是把 MCP 协议级别 metadata 和上层 safety pattern 结合起来的正确做法。

## 框架对比

D Pattern 10 的结论：**四个框架都没把 MCP 当 pattern 级原语**，都是"把 MCP server 包装成本框架的 tool 抽象"[D Pattern 10]。

| Framework | MCP 支持现状 | 包装方式 |
|---|---|---|
| **LangGraph** | LangChain 生态的 MCP adapter | MCP tool 转成 `@tool` 对象，`llm.bind_tools(...)` 绑定 |
| **AutoGen** | `autogen_ext.tools.mcp` | MCP server 包装为 `Tool`，传给 agent 的 `tools=[...]` |
| **CrewAI** | 社区/官方 MCP 集成 | MCP tool 作为标准 `BaseTool` 子类挂在 agent 上 |
| **Google ADK** | `MCPToolset` 内置 | 连接 MCP server，通过 `tools=[...]` 暴露给 `LlmAgent` |

四家的共同点：MCP 出现在 *tool loading* 层，不影响上层 multi-agent / planning / reflection 结构。这从工程角度很合理——MCP 是基础设施，不该改变协作模式。但也意味着 *code execution with MCP* 这种范式转移目前还没有 first-class framework 支持，需要自己搭 sandbox。

唯一例外：Anthropic 自家的 Claude Agent SDK 已经把 Skills + code execution + MCP 当成 stack 一体化对外，等于把 A4 + A5 + 本章三件事打包。如果你的部署目标就是 Claude，stack 已经在那里；如果是多模型部署，需要自己拼。

## 坑

**把 MCP 当万能胶 → 包装了一堆糟糕 API 本身。** A3 反复强调 "garbage in, garbage out" [A3]：MCP server 不是 1-to-1 wrap 现有 REST API，应该围绕 agent workflow 重新设计。一个常见反模式：把 Salesforce 50 个端点全转成 50 个 MCP tool，每个都是"调一次 SF API"。agent 拿到这些 atomic tool 根本不会用——它需要的是 `lookupCustomerByEmail` + `attachNoteToOpportunity` 这种 *workflow-shaped* tool。MCP server 设计要做 agent-shaped consolidation。

**没设计 namespace，两个 server 同名 tool 互相覆盖。** A3 明确警告：MCP 多 server 场景必须有 namespace 策略 [A3]。生产推荐 `<server>__<tool>` 这种 prefix（A4 范例里就是 `google_drive__get_document`）。client 端发现 collision 要拒绝注册，不能静默覆盖。

**没分等级 disclosure，agent 一启动就把 100 个 tool schema 塞 context。** 这就是 A4 想解决的问题。fix：要么用 code mode + filesystem 让 agent 按需 `cat` 工具；要么实现 `search_tools` meta-tool；要么按 task 类型预筛 toolset。

**Code execution mode 没 sandbox → 安全洞。** A4 把这条列在 limitations 第一位 [A4]：

> Requires a secure sandbox (resource limits, monitoring) — operational overhead and security considerations that direct tool calls avoid. [A4]

agent 写的 TS 是 LLM 生成的 untrusted code。生产环境最低线：独立 process / container、CPU/memory/wallclock 限制、文件系统只读 + 写入白名单目录、网络出站白名单（只允许 MCP server 域名）、syscall 限制。Deno/Workerd/Firecracker 都是常见选择。

**Code mode 静默失败。** A4 也明确：

> Code is non-deterministic from the model side; bugs in generated code can fail silently inside the sandbox. [A4]

sandbox 抛了异常，stdout 里没有期望的 console.log，model 以为"调了但没结果"。fix：sandbox 必须把 stderr / 退出码 / unhandled rejection 一起返回，让 model 看得见。

**把所有 tools 都暴露给 agent。** 实际 agent 只需要一小部分。生产里按 agent role 切 toolset：客服 agent 只挂 CRM + 工单 MCP server，研发 agent 才挂 GitHub + Sentry。这是 *least-privilege for agents* 的最直接体现。

**MCP server 返回错误信息糟糕。** A3 强调"prompt-engineer your error responses" [A3]：错误要写成对 agent 有指导意义的句子，不是 stack trace。`{"error": "ENOTFOUND"}` 不如 `{"error": "Folder ID not found. Try listing parent folders with list_documents(folderId='root') first."}`——后者直接告诉 agent 下一步该干嘛。

## 何时不该用

- **单 agent 单产品场景。** 自家 agent 调自家 API，根本不需要"vendor-agnostic"。直接 SDK 调用，省掉 MCP 这层 indirection 和 protocol overhead。
- **高度受控环境，不允许 sandbox 代码执行。** Code mode 的最大收益依赖 sandbox；如果合规禁止任意代码执行，code mode 就用不了。这种环境下退回 direct tool calling，但要做严格的 tool consolidation。
- **极少量 tool（< 10）。** 全装载进 system prompt 也就几百 token，progressive disclosure 的收益没法 amortize 协议复杂度。
- **超低延迟场景。** MCP 走 JSON-RPC 增加一层 RTT；sub-100ms 实时交互场景里这个开销不可忽略。

## 与其他模式关系

- **Tool Use (Ch.5)** 是 MCP 的上层抽象——MCP 是 *standardized tool interface*，Tool Use 是 *agent 如何选择和调用 tool* 的模式。MCP 不取代 Tool Use，它替换 tool 的 *实现层*。
- **A2A (Ch.15)** 是 agent-to-agent 协议（Google 主推），MCP 是 agent-to-tool 协议（Anthropic 主推）。两者目标不同、不互斥。理论上一个 agent 可以同时是 A2A peer 和 MCP client。
- **Skills (Ch.9)** 与 MCP 互补 [A5]：MCP 提供 *what tools exist*，Skills 提供 *how to compose them into a workflow*。code mode 把两者粘起来——agent 写 TS 调 MCP tool，按 SKILL.md 的步骤组合。
- **Memory (Ch.8)** 的 sub-agent isolation 思路在 code mode 下天然成立：sandbox 内的中间变量本身就是"isolated context"，永远不污染 lead agent 的 attention budget。
- **RAG (Ch.14)** 在 MCP 下变成 *retrieval as MCP server*——你的 vector DB 可以暴露为一个 MCP server 的 search tool，agent 写代码 query 它。这把 RAG 也纳入 MCP 生态。
- **Guardrails (Ch.18)** 必须配合：MCP 让 agent 拿到太多能力时，需要在 client 端按 tool annotation（`destructive`、`requiresAuth`）插入审批层。HITL (Ch.13) 是常见 escalation 路径。
- **Resource-Aware Optimization (Ch.16)** 与 code mode 高度相关：A4 的 98.7% token reduction 本身就是 resource optimization 的代表案例。

MCP 是 2024-2025 agent 基础设施层最大的标准化事件。它的真正价值不只是"agent 能接更多工具"，而是把 *tool ecosystem* 当成 first-class context state 来管理——这才是 A2 context engineering thesis 的延伸。code mode 是这条路线在 2025 末走出来的一个具体战术：把 tool 从 prompt 移到 filesystem，把 result 从 prompt 移到 sandbox。它能不能成主流，未来 12-18 个月会有答案。

---

# Ch.11 Goal Setting and Monitoring 目标设定与监控

## 定义

Goal Setting and Monitoring 把"goal"从隐藏在 prompt 里的隐式概念，提升为机器可读、可验证、可监控的 first-class 对象。它包含三件事：

1. **Goal 表示**：把要做的事情写成结构化 spec（不只是自然语言）
2. **Progress monitoring**：执行过程中持续比对状态 vs 目标
3. **Exit / replan triggers**：什么时候判定完成、失败、escalate、replan

agent loop 的本质是 *while-not-done*，所以每个 agent 都有 goal——区别只是这个 goal 是 prompt 里一句模糊的"help the user"，还是一个带 success criteria、max steps、escalation rule 的 GoalSpec。前者你永远不知道何时该停，后者每一步都能回答"我离 done 还有多远"。

OpenAI O1 给出的 exit condition 类型谱系是这一章的工程支点 [O1]：

> Common exit conditions include tool calls, a certain structured output, errors, or reaching a maximum number of turns. [O1]

四种：final-output tool 被调用 / 一定 turn 内 no tool call（agent 自认完成）/ 不可恢复 error / max turns。每一种都是 *while* 循环退出条件——goal monitoring 的具体实现就是把这些 condition 编程进 loop。

## 动机

为什么不能让 prompt 隐式承载 goal？三类失败模式：

**1. Goal 漂移。** prompt 写"help the user research X"，agent 第 5 步开始 research Y——LLM 自由解释什么算"help"，没人能事后说它错了。

**2. 永不退出。** 没 max_steps，没 success criteria，agent 反复打磨"为了更好"。L1 引用 AutoGPT 的 system prompt 这条非常关键 [L1]：

> Every command has a cost, so be smart and efficient. Aim to complete tasks in the least number of steps. [L1, AutoGPT prompt]

每个 command 都有成本——token 成本、latency 成本、错误传播成本。没有显式 goal 监控，agent 没有"完成度"概念，也就没有"够了"的判据。

**3. 静默偏离环境真实状态。** agent 自报"完成了"实际没完成。A1 强调的反制是 ground truth：

> During execution, it's crucial for the agents to gain 'ground truth' from the environment at each step. [A1]

每一步都要从环境取真实信号（tool 返回、API 响应、文件 diff），不能让 agent 自我陈述代替观察。

## 结构

### Goal 表示三层

按结构化程度从弱到强：

**Layer 1: NL goal in prompt（最常见、最弱）**

```
"You are a research assistant. Help the user write a report on X."
```

完成判据 = LLM 自己觉得。能用，但不可监控。

**Layer 2: Structured goal spec**

```python
@dataclass
class GoalSpec:
    objective: str
    success_criteria: list[Callable[[State], bool]]   # 函数返回 bool
    max_steps: int
    priority: int
    time_budget_s: float
    escalate_on: list[str]   # e.g., ["error_threshold", "low_confidence", "high_stakes_action"]
```

success_criteria 是可执行函数，不是文字描述——这是关键。"report 完成"不能是"LLM 觉得 report 完了"，而是"`exists('report.md') and word_count('report.md') >= 800 and contains_section('report.md', 'Conclusion')`"。

**Layer 3: Verifiable specification（PRD-as-goal）**

MetaGPT (R8) 在多 agent 协作里把这层做到极致：goal 不是一句话，而是一份完整的 PRD（Product Requirements Document），里面有 user stories、success metrics、acceptance criteria、test plan [R8]。后续每个 agent（architect / engineer / tester）都拿着这份 PRD 工作，最终 deliverable 必须满足 PRD 里写明的可测条款。这是把 software engineering SOP 直接搬进 agent 协作的产物。

verifiable spec 的强度排序：可执行测试 > checklist > 自然语言 success criteria > "你看着办"。

### Monitoring loop

```
┌─────────────────────────────────────────────────────────────┐
│                       AGENT LOOP                            │
│                                                             │
│   ┌────────┐    ┌────────┐    ┌────────────┐    ┌──────┐    │
│   │ decide │──► │ execute│──► │ observe    │──► │update│    │
│   │ action │    │ action │    │ environment│    │state │    │
│   └────────┘    └────────┘    └─────┬──────┘    └──┬───┘    │
│        ▲                            │              │        │
│        │                            ▼              ▼        │
│        │                     ┌─────────────────────────┐    │
│        │                     │      MONITORING         │    │
│        │                     │  - check success_       │    │
│        │                     │    criteria(state)      │    │
│        │                     │  - check drift / stall  │    │
│        │                     │  - check escalation     │    │
│        │                     │  - check max_steps      │    │
│        │                     │  - check time_budget    │    │
│        │                     └────────┬────────────────┘    │
│        │                              │                     │
│        │      ┌──────────────┬────────┴───────┬─────────┐   │
│        │      ▼              ▼                ▼         ▼   │
│        │   continue      escalate         replan      exit  │
│        └──────┘          (Ch.13)          (Ch.6)             │
└─────────────────────────────────────────────────────────────┘
```

每个 tick 都问四个问题：success criteria 满足了吗？需要 escalate 吗？步骤够了应该 replan 吗？预算用完了吗？

### Exit conditions 谱系

O1 列出的四种 [O1]，每种对应不同的 loop 结束语义：

| Exit type | 触发条件 | 典型用途 |
|---|---|---|
| **Final-output tool** | agent 调用 `submit_answer()` / `done()` / `finalize_report()` | 任务明确有"交付"动作 |
| **No tool call** | 一定轮次内 agent 不再调 tool | 开放式任务，agent 自己觉得做完 |
| **Error** | 不可恢复 error / 超出 retry budget | 失败 fallback |
| **Max turns** | step ≥ max_steps | 兜底硬 cap |

四种应当**同时存在**（OR 组合），不是 either-or。生产里少了任何一种都有翻车样本——只有 final-output tool 没 max_turns，模型抽风时永远不调 final-output → 永不退出；只有 max_turns 没 success criteria，到了 max_turns 但模型其实已经做完两步，浪费 N-2 步算力。

## 示例

### 一个 GoalSpec + monitoring 的最小实现

```python
from dataclasses import dataclass, field
from typing import Callable, Literal
import time

@dataclass
class GoalSpec:
    objective: str
    success_criteria: list[Callable[[dict], bool]]
    max_steps: int = 20
    priority: int = 0
    time_budget_s: float = 600.0
    escalate_on: list[str] = field(default_factory=lambda: ["high_stakes_action"])

Outcome = Literal["success", "escalated", "max_steps", "timeout", "fatal_error"]

def goal_driven_agent(goal: GoalSpec, initial_state: dict,
                      decide, execute) -> tuple[Outcome, dict]:
    state = dict(initial_state)
    state["_step"] = 0
    state["_start_ts"] = time.time()

    for step in range(goal.max_steps):
        state["_step"] = step

        # 1. progress check FIRST (避免无谓再调一次)
        if all(c(state) for c in goal.success_criteria):
            return "success", state

        # 2. budget check
        if time.time() - state["_start_ts"] > goal.time_budget_s:
            return "timeout", state

        # 3. decide next action
        try:
            action = decide(state, goal)
        except Exception as e:
            state["_last_error"] = str(e)
            return "fatal_error", state

        # 4. escalation gate BEFORE execute (高风险动作先 HITL)
        if should_escalate(action, state, goal):
            return "escalated", state

        # 5. execute + observe + update
        observation = execute(action)
        state.update(observation)

    return "max_steps", state    # max steps reached without success


def should_escalate(action, state, goal: GoalSpec) -> bool:
    if "high_stakes_action" in goal.escalate_on:
        if action.get("destructive") or action.get("amount", 0) > 1000:
            return True
    if "low_confidence" in goal.escalate_on:
        if action.get("confidence", 1.0) < 0.5:
            return True
    if "error_threshold" in goal.escalate_on:
        if state.get("_consecutive_errors", 0) >= 3:
            return True
    return False
```

注意几个生产级细节：
- **success check 在 decide 之前**：避免上一轮其实已经完成了，再多调一次 LLM。
- **escalate 在 execute 之前**：高风险动作（删数据、转账）先停下问人，不是做完了再来反悔。
- **outcome 是结构化枚举**：调用方按 outcome 决定 replan / retry / 报警 / 升级。

### success_criteria 写成可执行函数

```python
def make_report_writing_goal(topic: str, out_path: str) -> GoalSpec:
    return GoalSpec(
        objective=f"Write a publishable report on {topic}",
        success_criteria=[
            lambda s: os.path.exists(out_path),
            lambda s: word_count(out_path) >= 800,
            lambda s: has_section(out_path, "Conclusion"),
            lambda s: count_citations(out_path) >= 3,
            lambda s: not has_lorem_ipsum(out_path),
        ],
        max_steps=30,
        time_budget_s=900,
        escalate_on=["error_threshold"],
    )
```

每个 lambda 都是机器可验证的判据。LLM 不参与"是否完成"的最终判断——只参与"下一步做什么"。这是 *separation of concerns*：generation 用 LLM，verification 用代码。

如果某个 criterion 实在没法用代码判断（"文章逻辑通顺"），退而求其次用一个 LLM judge，但**必须用与生成 agent 不同的模型 / 不同的 prompt**，避免 self-evaluation blindness（同一个模型既出题又判题，往往倾向"判通过"）。

### MetaGPT 风格的 PRD-as-goal

```python
# 简化版 PRD goal 结构，参考 R8 MetaGPT
@dataclass
class PRDGoal:
    project_name: str
    user_stories: list[str]                     # "As a user, I want to..."
    success_metrics: list[tuple[str, str]]      # (metric_name, target)
    acceptance_tests: list[Callable[[Repo], bool]]
    out_of_scope: list[str]                     # 显式排除的需求
    deadline_iso: str
```

R8 的关键洞察：goal 越正式（PRD 级），下游 agent 越能并行无歧义工作 [R8]。NL goal 让每个 agent 各自解释一遍，发散风险高；PRD 让歧义在 spec 阶段就消解。

代价是上游 spec 编写成本——所以 PRD-as-goal 只适合多 agent、跨 session、跨人协作的场景。单 agent 一次性任务用 PRD 是 over-engineering。

## 框架对比

D Pattern 11 [D Pattern 11]：

| Framework | Goal 表达 | Completion 检查 |
|---|---|---|
| **LangGraph** | 无 first-class，goal 进 `State` TypedDict 某字段 | 用户写 reducer 节点验证 |
| **AutoGen** | 无 first-class，goal 是首条 published Message 内容 | orchestrator 自己判断 |
| **CrewAI** | **`Agent.goal` + `Task.description` + `Task.expected_output`** | hierarchical mode 的 manager 验证 |
| **Google ADK** | 无 first-class，goal 进 `LlmAgent.instruction` | `LoopAgent.exit_condition` 是最接近 built-in 的 |

**CrewAI 是唯一在 agent / task 类型上有显式 goal 字段的框架** [D Pattern 11]：

```python
Agent(role="Senior Researcher", goal="Find and summarize X")
Task(description="...", expected_output="A 200-word summary with at least 3 citations.")
```

`expected_output` 是 completion criteria 的 NL 表达。hierarchical mode 下 manager agent 会拿 `expected_output` 去核对子任务交付。这比把 goal 埋在 instruction 字符串里清晰一个数量级，但仍然是 NL judge——真正的 verifiable spec 还得自己往 task 上挂 guardrail callable。

**ADK 的 `LoopAgent.exit_condition` 是最接近 built-in goal-satisfaction loop 的** [D Pattern 11]：

```python
loop = LoopAgent(
    name="RefinementLoop",
    sub_agents=[generator, critic, refiner],
    max_iterations=3,
    exit_condition="PASS",   # critic 输出 "PASS" 时退出
)
```

`exit_condition` 字符串匹配 critic 的输出，命中就退出。简单，但表达力有限——无法表达"满足 3 个条件中的 2 个就 OK"这种复合判据。

LangGraph 和 AutoGen 完全把 goal monitoring 交给用户——自己在 reducer / orchestrator 里写。灵活但每次都要重发明。

## 坑

**Goal 太 vague（"help the user"）→ 永远不知道完成没。** Layer-1 goal 的典型病。fix：哪怕只写一句 NL goal，也强制带 *exit condition example*——"完成的标志是：用户回复 'thanks, that's all' 或 agent submit 了 final_answer"。

**没 max_steps cap → agent 跑死循环。** Reflexion 的失败检测器之一就是"hallucination = consecutive identical actions"[L1]——agent 反复做同一件事，环境也反复回同一个 observation。一定要硬 cap，并且把 max_steps 命中当成 *learning signal*（这次任务设计可能有问题），不是单纯"agent 蠢"。

**Success criteria 用 LLM judge → judge 自己说谎。** 同模型 self-evaluation blindness 已经被 Reflexion / Reflection 章节反复警告。fix：(a) 用不同模型当 judge；(b) 优先用代码判据；(c) 必须 LLM judge 时，让 judge 同时输出"通过理由"和"未通过理由"，pass 时检查"未通过理由"是否非空。

**多个 goal 冲突，没有优先级解决机制。** 用户同时给"快速完成" + "高质量"——这两个常常打架。fix：goal 上挂 priority 字段，冲突时按 priority 取舍；多 goal 场景请配合 Pattern 20 Prioritization。

**Done 信号设计糟糕。** agent 自报 done 但实际只完成了 60%。A1 的 ground truth 原则就是为这条服务 [A1]：每步取环境真实信号比对 success_criteria，不要听 agent 自己怎么说。

**Escalation 阈值定太松。** 每次都问人，HITL 体验崩盘。定太严，高风险动作偷偷执行了，事后补救。fix：(a) 在测试环境用真实流量校准；(b) 给 escalation 一个明确的 risk tier（low / medium / high），不同 tier 走不同 reviewer / SLA。

**Goal 变了不通知 agent。** 长任务跑了一半，PM 改需求。agent 还在按旧 goal 推进。fix：goal 也应该可热更新，agent loop 每 N 轮 reload 一次 GoalSpec。这要 agent 框架支持，绝大多数还不行——这是个未解决的工程问题。

**Time budget 监控只在结尾。** agent 跑到 max_steps 才发现已经超时 5 分钟。fix：time check 必须在每一轮开头，跟 step counter 平级。

## 何时不该用

- **单轮简单任务。** "把这句话翻译成英文"——goal 就是 prompt 本身，没有"进展"概念，GoalSpec 是噪音。
- **离线批处理任务。** 跑完一批数据，无 progress 概念，结果好坏离线评估。这种用 evaluation pipeline (Ch.19) 不用 monitoring loop。
- **纯响应式 chat。** 用户消息 → 模型回 → 完事。没有持续 goal 状态需要监控。
- **goal 本身就在变。** 探索性研究 agent（Ch.21 Exploration），目标就是"看到有意思的就追"，强行写 success_criteria 反而限死发挥。这种用 budget cap（max_steps + time_budget）取代 success criteria。

## 与其他模式关系

- **Planning (Ch.6)** 把 goal 分解成子 task。Planning 是产生 *如何实现* 的方案，Goal Setting 是定义 *什么算实现*。两者天然耦合：plan 的每个 step 都应该映射到 goal 的一部分 success_criteria。
- **Exception Handling (Ch.12)** 处理 goal 进展失败：error 阈值 / consecutive failure / stalled progress 都是 exit condition 的触发器。
- **Human-in-the-Loop (Ch.13)** 是 escalation 路径。GoalSpec 的 `escalate_on` 决定何时 HITL；HITL 决定如何 HITL。
- **Evaluation and Monitoring (Ch.19)** 是离线 goal 验证；本章的 monitoring 是在线（runtime）。eval pipeline 让你回答"我的 GoalSpec 设计本身是否合理"，monitoring 让你回答"这一次执行是否走在 goal 上"。
- **Prioritization (Ch.20)** 是多 goal 冲突解决机制。一个 agent 同时背 5 个 goal，priority 字段 + dispatcher 决定先做哪个。
- **Reflection (Ch.4)** 在 self-critique 时天然检查 goal：critic 的判据通常就是 success_criteria 的子集。
- **Memory (Ch.8)** 持久化 goal 状态：长任务跨 session continue 时，goal + 当前 progress 必须 serialize 进 long-term memory。

把 goal 显式化，是把 agent 从"全能助手"变成"可监控、可问责工程组件"的关键一步。这一步做不到，所有上层 reliability pattern（Exception / HITL / Guardrails / Eval）都站不稳——因为你不知道 *什么算正常*，也就没法定义 *什么算异常*。

---

# Ch.14 Knowledge Retrieval (RAG) 知识检索

## 定义

Retrieval-Augmented Generation (RAG) 在运行时从外部知识源取出相关材料，注入 LLM 上下文，让回答 grounded 在可引用的事实而非仅靠模型权重 [A1, A2, L1, O1, P1]。RAG 包含两个时态：

- **Classical RAG**：预先把整个语料库 chunk + embed 入 vector DB，query 时按 cosine 取 top-k，注入 prompt。一次性 indexing，可控、可缓存、可冷启动。
- **Agentic / just-in-time RAG**：agent 拿到的是 *轻量级 identifier*（file path、stored query、URL），按需用工具（grep / glob / read / web_search）拉取片段。无预 indexing，按 attention 走到哪儿读到哪儿 [A2]。

2025 年这一章必须讲的是 *轨迹*：classical RAG 仍在生产广泛使用，但 A2 明确提出了向 just-in-time 的范式漂移，并把它绑到 *context as finite resource* 的总论上 [A2]。两种范式不是替代关系，是 hybrid——A2 自己也明说 [A2]：

> In certain settings, the most effective agents might employ a hybrid strategy, retrieving some data up front for speed, and pursuing further autonomous exploration at its discretion. [A2]

## 动机

LLM 权重里装得下世界知识快照（截止日期止），装不下：

- **私有 / 内部数据**：你公司的 Notion、Salesforce、内部 wiki
- **实时数据**：今天的新闻、当前股价、刚部署的 commit
- **大规模长尾**：单条 SKU 描述、单个用户的历史订单
- **可追溯的引用**：法律 / 医疗 / 金融场景必须能指回原文

把这些塞进 fine-tune 不可行（成本、刷新频率、可追溯性都不行），所以必须做 retrieval。

但 *只做 classical RAG* 有两个隐藏代价，A2 把它说得最清楚 [A2]：

1. **Pre-computed embedding 是 stale 的。** 文档变了，embedding 没重算，retrieval 命中的还是旧版本。
2. **Top-k 是固定预算。** 不论 query 是简单事实查找还是复杂多跳推理，都拿 5-10 个 chunk——简单的浪费 budget，复杂的不够用。

> Rather than pre-processing all relevant data up front, agents built with the "just in time" approach maintain lightweight identifiers (file paths, stored queries, web links, etc.) and use these references to dynamically load data into context at runtime using tools. [A2]

> This approach mirrors human cognition: we generally don't memorize entire corpuses of information, but rather introduce external organization and indexing systems like file systems, inboxes, and bookmarks to retrieve relevant information on demand. [A2]

人类不背整本字典，靠的是 *知道去哪查*。agent 给定 grep + glob + read，文件名和目录结构本身就成了高密度的 metadata 信号——`tests/test_utils.py` 跟 `src/core_logic/test_utils.py` 用途完全不同，光看路径就能推。

## 结构

### Classical RAG pipeline

```
┌────────────┐  chunk   ┌──────────┐  embed   ┌────────────┐
│ documents  │ ───────► │ chunks   │ ───────► │ vector DB  │
└────────────┘          └──────────┘          └─────┬──────┘
                                                    │ top-k
                              query                 │
                          ┌──────────┐  embed       ▼
                          │  query   │ ─────────► search
                          └─────┬────┘             │
                                │                  ▼
                                │           ┌────────────┐
                                │           │ candidates │
                                │           └─────┬──────┘
                                │                 │ rerank
                                │                 ▼
                                │           ┌────────────┐
                                ▼           │  top-N     │
                          ┌──────────────────────────────┐
                          │     LLM(query + context)     │
                          └──────────────────────────────┘
```

Classical 的工程模块：

1. **Chunking**：按 token / sentence / semantic boundary 切。最常见 512-1024 token 滑窗，10-20% overlap。激进切法（按句号）容易跨语义边界；保守切法（按章节）chunk 太大降低 precision。
2. **Embedding**：text-embedding-3-large / Cohere embed-v3 / bge / e5 等。多语言任务必须用多语言模型，否则跨语言 retrieval 几乎崩。
3. **Vector store + ANN**：MIPS (Maximum Inner Product Search) 走 ANN 算法——LSH / ANNOY / HNSW / FAISS / ScaNN [L1]。生产主流 HNSW（精度好）或 IVF-PQ（量化省内存）。
4. **Re-ranking**：top-k 拿出来后用 cross-encoder（如 Cohere Rerank、bge-reranker）重打分，截到 top-N。漏掉这一步是新手最常见的精度泄漏点。
5. **Inject + generate**：把 top-N chunk 塞进 prompt，让 LLM 生成 + cite。

### Agentic RAG（just-in-time）

```
┌──────────────────────────────────────────────────────────┐
│                       Agent Loop                         │
│                                                          │
│   query / task                                           │
│        │                                                 │
│        ▼                                                 │
│   ┌──────────────────────────────────────┐               │
│   │   decide: which tool, which args?    │               │
│   └────┬─────────────────────────────────┘               │
│        │                                                 │
│        ├─► glob("**/*.py")          ──► file list        │
│        ├─► grep("pattern", dir)     ──► matches          │
│        ├─► head/tail(file, n)       ──► snippet          │
│        ├─► read(file, start, end)   ──► byte range       │
│        ├─► web_search(q)            ──► URLs             │
│        ├─► fetch(url)               ──► page             │
│        └─► sql(query)               ──► rows             │
│                                                          │
│   each result updates context; agent decides next step   │
└──────────────────────────────────────────────────────────┘
```

agent 拿到的不是 embeddings，是**工具**。它从一个 file system / web / DB 出发，按需展开。Claude Code 是这套范式的范例 [A2]：

> Anthropic's agentic coding solution Claude Code uses this approach to perform complex data analysis over large databases. The model can write targeted queries, store results, and leverage Bash commands like head and tail to analyze large volumes of data without ever loading the full data objects into context. [A2]

关键洞察：**文件名、路径、时间戳本身就是 metadata 信号**。Folder hierarchy / naming convention / file size 让 agent 不读内容也能形成关于"这里大概是什么"的假设。

### Hybrid（A2 推荐）

A2 给的实际建议是混合策略 [A2]：

```
┌──────────────────────────────────────────────────────┐
│  pre-loaded (always in context):                     │
│  - CLAUDE.md / AGENTS.md / project-level invariants  │
│  - structured schemas (DB schema, API spec)          │
└──────────────────────────────────────────────────────┘
                       +
┌──────────────────────────────────────────────────────┐
│  on-demand (agent decides):                          │
│  - glob/grep over filesystem                         │
│  - web_search + fetch                                │
│  - vector_search (classical RAG as one of many tools)│
└──────────────────────────────────────────────────────┘
```

> Claude Code is an agent that employs this hybrid model: CLAUDE.md files are naively dropped into context up front, while primitives like glob and grep allow it to navigate its environment and retrieve files just-in-time, effectively bypassing the issues of stale indexing and complex syntax trees. [A2]

CLAUDE.md 是 *上下文锚*——任何 session 都先看一眼项目的总体约定；具体代码细节按需 grep 拉。这种 hybrid 在 *legal / finance* 这种内容更新慢的领域也适用：preload 不变的 policy / schema，dynamic 拉 case 文件。

## 示例

### Classical RAG vs Agentic RAG 对比

```python
# ============== Classical RAG ==============
def classical_rag(query: str, k: int = 5) -> str:
    q_emb = embed(query)
    candidates = vector_db.search(q_emb, top_k=20)          # 1. ANN search
    reranked   = rerank(query, candidates)[:k]              # 2. cross-encoder re-rank
    context = "\n\n".join(
        f"[{c.source}#{c.chunk_id}] {c.text}" for c in reranked
    )                                                       # 3. inject with citations
    return llm(f"""Use only the provided context to answer.
Always cite sources as [source#chunk_id].

Context:
{context}

Question: {query}""")


# ============== Agentic RAG ==============
TOOLS = {
    "glob":        glob_tool,        # glob(pattern, root) -> list[path]
    "grep":        grep_tool,        # grep(pattern, path) -> list[(path, line, snippet)]
    "head":        head_tool,        # head(path, n)        -> str
    "tail":        tail_tool,        # tail(path, n)        -> str
    "read":        read_tool,        # read(path, start, end) -> str
    "web_search":  web_search_tool,
    "fetch":       fetch_tool,
    "vector_search": vector_search_tool,    # classical RAG AS ONE TOOL
}

def agentic_rag(task: str) -> str:
    return agent_loop(
        task=task,
        tools=TOOLS,
        system_prompt="""You answer using the project's filesystem and web.
Prefer glob+grep over loading large files. Cite specific file:line for every claim.""",
        max_steps=15,
    )
```

差别一句话：classical RAG 把 *what to retrieve* 在 indexing time 决定，agentic RAG 在 runtime 让 agent 决定。

### 一个生产级 chunking 函数（避免跨句切断）

```python
def chunk_by_paragraphs(text: str, target_tokens: int = 512,
                        overlap_tokens: int = 64) -> list[str]:
    """Chunk text honoring paragraph boundaries; merge small paragraphs to fill."""
    paragraphs = text.split("\n\n")
    chunks, buffer, buffer_tokens = [], [], 0
    for p in paragraphs:
        p_tokens = count_tokens(p)
        if buffer_tokens + p_tokens > target_tokens and buffer:
            chunks.append("\n\n".join(buffer))
            # overlap: keep tail
            tail = []
            tail_tokens = 0
            for prev in reversed(buffer):
                tail.insert(0, prev)
                tail_tokens += count_tokens(prev)
                if tail_tokens >= overlap_tokens:
                    break
            buffer = tail
            buffer_tokens = tail_tokens
        buffer.append(p)
        buffer_tokens += p_tokens
    if buffer:
        chunks.append("\n\n".join(buffer))
    return chunks
```

实战注意：(1) 段落不是万能边界，长文档要二级分（先按 H2/H3 标题，再按段落）；(2) 代码 / 表格 / list 不要按段落切，按结构单元（function、row、list-item）切；(3) overlap 不是免费午餐，它放大存储和检索冗余——大库慎用大 overlap。

### 一个 RAG 加引用、防幻觉的 prompt 模板

```python
RAG_SYSTEM = """
You are answering a question using ONLY the provided context.

Rules:
1. If the context does not contain enough information, say "I don't know based on the provided context." — do not invent facts.
2. Every factual claim MUST end with a citation in [source#chunk_id] form.
3. Quote directly when the exact wording matters (e.g., legal definitions).
4. Distinguish between what the documents say and your inference: prefix inference with "Inferred:".

Context follows below.
"""

def rag_with_citations(query, contexts):
    formatted = "\n\n---\n\n".join(
        f"[{c.source}#{c.chunk_id}]\n{c.text}" for c in contexts
    )
    return llm([
        {"role": "system", "content": RAG_SYSTEM},
        {"role": "user", "content": f"Context:\n{formatted}\n\nQuestion: {query}"},
    ])
```

引用是 RAG 的"安全带"：没引用 = 没法 audit = 幻觉混进去没人发现。生产 RAG 必须强制引用。

## 框架对比

D Pattern 14 的结论一致：**四家都把 RAG 当 tool / knowledge_source 挂在 agent 上，没 pattern 级原语** [D Pattern 14]。

| Framework | RAG 抽象 | 关键特性 |
|---|---|---|
| **LangGraph** | retriever tool / 专用 retrieval node | 走 LangChain 生态；自定义检索逻辑成本最低 |
| **AutoGen** | retriever agent / function tool | 配合 `autogen-ext` 接 vector store |
| **CrewAI** | `knowledge_sources` + 内置 RAG tool 库 | 内置 `PDFSearchTool`、`WebsiteSearchTool` 等几十个，开箱最丰富 |
| **Google ADK** | `VertexAiSearchTool` + 自定义 tool | 与 Vertex AI Search 整合最深 |

CrewAI 的内置 RAG tool 库最丰富（PDF、网页、CSV、docx、JSON 等几十种 source 都有专用 tool），适合 "我不想搭 vector DB 就要个能跑的 RAG"。LangGraph + LangChain 生态最深、灵活度最高，但样板代码也最多。ADK 走 managed search 路线，吃 Vertex AI 的生态红利。AutoGen 留给用户最多自由，意味着用户也要写最多代码。

四家都不把 *agentic RAG with grep/glob* 当成内置原语——这是 A2 提出的新范式，框架适配需要时间。今天想要 agentic RAG，最直接的做法是把 grep / glob / read / fetch 这些 tool 自己写一遍挂到 agent 上。Claude Code 是引用最频繁的现成实现参考。

## 坑

**Chunking 跨语义边界。** 句子被切两半，retrieval 命中率掉。fix：尊重段落 / 章节 / 代码单元边界；不要无脑滑窗。

**没 re-ranking。** top-k 是高余弦但低相关——cosine 衡量的是语义相似，不是 *回答度*。fix：cross-encoder 再排一遍。这步给 retrieval 精度通常涨 10-20%，不可省。

**没 source citation → 幻觉混进答案没人察觉。** RAG 最大的反价值。fix：强制 prompt 要求 `[source#chunk_id]`，下游 UI 把 citation 渲染成可点击链接。审计样本时优先看 *无引用的句子*。

**用一个 embedding 模型搜全公司数据，跨域效果差。** 法律文档 + 客服对话 + 代码 commit 同一个 collection——cosine 把它们都映射到一个空间，cross-domain query 检索质量差。fix：domain-specific embedding（CodeBERT / LegalBERT），或者分 collection。

**Embedding stale。** 文档改了，索引没更新。fix：write-through pipeline（写文档时同步重 embed），或者 nightly 全量重建小库 / 增量更新大库；监控 *文档时间戳 > embedding 时间戳* 的差距。

**Just-in-time 模式没限速，agent 自由探索可能跑到敏感目录。** glob / read 可能撞到 `.env`、`secrets/` 这种敏感路径。fix：path allowlist / denylist 写在 tool 实现里，不要靠 prompt 约束。

**Just-in-time 模式没 cache，反复 grep 同一个大库。** 探索性 agent 在 1 个 task 内 grep 同一个 pattern 三次——浪费 token 也浪费 latency。fix：在 tool 层加 LRU cache（同 query + 同 path → 同 result），或者让 agent 显式 "我之前 grep 过 X" 在 NOTES.md 里。

**Query 与 retrieval 用不同 phrasing。** 用户问"how do I cancel"，文档里写"to terminate your subscription"。embedding 模型不够强时余弦不够。fix：query rewriting（让 LLM 先把 query 改成多个 paraphrase 再分别 retrieve）、HyDE（让 LLM 先生成一段 hypothetical answer，用它的 embedding 做 retrieval）、混合 BM25 + dense（lexical 兜底语义模型漏掉的字面匹配）。

**Top-k 固定。** 简单 query 拿 10 个浪费；复杂 query 拿 10 个不够。fix：让 agent 决定 k（小 → 大动态扩张），或者用 confidence-based stopping（拿到第 i 个之后 marginal 信息量低于阈值就停）。

## 何时不该用

- **知识完全在 model parameters 里。** 基础数学、常识、广泛已知的事实——retrieval 引入噪音 + 延迟，不引入价值。
- **Retrieval 比直接回答还贵。** 一次 LLM call 5ms，加一次 retrieval 200ms——简单事实问答性能折半，边际收益不明。先用 model-only 跑 baseline，再决定要不要加 RAG。
- **强结构化查询。** "用户上个月订单总额"——这是 SQL，不是 RAG。把数据库 query 当 retrieval 是工程退化。
- **超低延迟交互。** ASR / TTS 链路里加 RAG 把端到端拖到秒级。退而求其次：pre-fetch + cache 常见 retrieval 结果。
- **小规模知识库。** 几百条 FAQ，直接全塞进 system prompt 比 RAG 简单可靠。当语料 < 30k token 又稳定时，long-context 直接吃了就好。

## 与其他模式关系

- **Memory Management (Ch.8)** 与 RAG 同源——都是 retrieval-augmented context。差别在 source：memory 检索 agent 自己产生过的（observation, reflection, plan），RAG 检索外部静态知识（文档、网页、数据库）。底层 vector store + ANN + retrieval scoring 都共用。R9 的 recency + importance + relevance 三因子公式对 memory 适用，对 RAG 一般退化为只用 relevance（文档没有 last_accessed 概念）。
- **Tool Use (Ch.5)** 是 agentic RAG 的实现机制。grep / glob / read / web_search / fetch / sql 全是 tool。Tool 设计质量直接决定 agentic RAG 上限。
- **MCP (Ch.10)** 让 RAG 变成 *retrieval as MCP server*：你的 vector DB 暴露为一个 MCP server 的 search tool，agent 在 code mode 下写 TS 调用、在 sandbox 内 filter，最终结果才回到 prompt。这把 RAG 完全纳入 A4 的 token-saving 框架。
- **Reflection (Ch.4)** 可以包住 RAG：critic 检查"答案里的引用是否真的支持论点"——这是 anti-hallucination 的最佳实践。
- **Planning (Ch.6)** 在 multi-hop QA 里把复杂 query 分解成子 query，每个子 query 单独 RAG，最后聚合。这是 *query decomposition + RAG* 模式，P1 把它列为 parallelization 的典型 use case。
- **Guardrails (Ch.18)** 必须配合：防止 agent 探到敏感数据（个人 PII、商业机密），防止 RAG injection（恶意文档里塞 prompt injection payload）。最近研究表明 RAG 是 prompt injection 的高发面，因为检索内容直接进 prompt，可信度往往未经审查。
- **Resource-Aware Optimization (Ch.16)** 与 RAG 是 token-cost 大头。Code mode + agentic RAG 是 A4 + A2 的合流，2025 末最 active 的 token reduction 路线。
- **Evaluation (Ch.19)** 的 RAG eval 自成体系：retrieval 评 recall@k / precision@k / nDCG，generation 评 faithfulness / answer relevance / context utilization。RAGAS、TruLens 等专门工具就是为这套指标做的。

RAG 在 2023 是"接个 vector DB 就行"，在 2025 已经变成了一整套权衡：classical 与 agentic 之间不是替代，是按场景配比。Anthropic 的 thesis 是 *let intelligent models act intelligently*——把决策权下放给 agent，前提是给 agent 配好工具。这条路对工程能力的要求比"调通一个 RAG demo"高一个台阶，但回报是不再被 stale embedding 和固定 top-k 卡死。

---


