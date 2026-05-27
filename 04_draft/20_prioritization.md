# Ch.20 优先级

## 20.1 定义

Prioritization 是一组**"先做什么、留下什么、丢弃什么"**的决策机制。它在 agent 系统里出现在两个完全不同的层级：

1. **Inter-task prioritization** — 多请求 / 多 goal 之间排序：先处理 urgent ticket 还是先处理高价值 ticket？
2. **Intra-context prioritization** — context window 内哪些 token 留下、哪些丢：compaction 时保留架构决策还是 raw tool output？

把这两层放在一章是因为它们解决的是同一个问题 — **在资源有限时，什么先**。第一层是经典调度理论（OS / 数据库领域成熟），第二层是 LLM agent 引入的新问题。Anthropic A2 [A2] 给的核心 framing 同时覆盖两层：

> "Find the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome." [A2]

AutoGPT 的 system prompt 里有一句早期 prioritization 智慧 [L1]：

> "Every command has a cost, so be smart and efficient. Aim to complete tasks in the least number of steps." [L1, AutoGPT prompt]

值得注意：**4 大框架（LangGraph / AutoGen / CrewAI / Google ADK）都没有 Prioritization 的 first-class primitive** [D Pattern 20]。这是 4 个框架共同的留白，需要应用层自己实现。Prioritization 是个"软模式" — 必要、普遍、但没有标准 API。

## 20.2 动机

什么时候需要显式 prioritization？三类典型场景：

**1. 资源有限的并发请求**：客服 agent 同时收到 1000 张 ticket，背后只有 50 个并发 LLM slot — 排序决定哪些等几秒、哪些等几分钟。

**2. 长会话的 context 管理**：一个 4 小时的 codebase migration agent run，message history 已经超过 50k token，必须丢一些。丢哪些是 intra-context prioritization 的问题。

**3. Multi-goal agent**：goal A 是 "今天前完成订单 X"，goal B 是 "monitor 全店库存"。两个 goal 抢同一个 agent 的 cycles，需要权衡。

不需要显式 prioritization 的反例：

- 单请求单 goal 的 chatbot — 用户问一句答一句，没有排序问题。
- 离线 batch — 所有任务都要跑完，顺序不影响结果。
- Stateless workflow — 每次重头开始，无 intra-context 累积。

如果你的场景在这三个反例里，跳过本章。

## 20.3 结构：两个层级

### 20.3.1 Inter-task prioritization

经典调度问题在 LLM agent 场景的应用。

**Priority metadata** — 每个 task 至少带这五个字段：

| 字段 | 含义 | 取值 |
|---|---|---|
| `urgency` | 时间紧迫度 | 1-10 |
| `value` | 业务价值 | 1-10 |
| `risk` | 失败代价 | 1-10 |
| `deadline` | 截止时间 | timestamp |
| `estimated_tokens` | 预估 token 消耗 | int |

**Scheduling 策略**：

- **FIFO**：到达即处理。最公平，最浪费 — 高价值 task 被低价值 task 卡。
- **SJF (Shortest Job First)**：先跑短的。吞吐量最高，但长 task 容易饿死。
- **Weighted round-robin**：按 priority 给 quota。平衡吞吐与公平。
- **Preemptive priority queue**：高优 task 抢断低优。需要 agent loop 支持中断。

**Starvation prevention**：

- **Aging**：等待时间 → priority 提升。每等 1 分钟 priority +0.1。
- **Quota floor**：每个 priority 等级保底 N 个 slot。
- **Deadline-aware**：deadline 临近时强制提升。

### 20.3.2 Intra-context prioritization

A2 [A2] 引入的新视角：context window 是受限资源，每个 token 都要 justify 自己的存在。

**三个具体场景**：

**(a) Memory retrieval scoring** — 检索时哪条记忆该被召回。L1 给的 Generative Agents [R9] 公式是经典 multi-factor：

```
score = recency × w_r + importance × w_i + relevance × w_l
```

cross-ref Ch.8 Memory Management 与 Ch.14 RAG。

**(b) Compaction rubric** — 长会话压缩时哪些保留、哪些丢。A2 [A2] 在 Claude Code 的实现里给的优先级：

> "The model preserves architectural decisions, unresolved bugs, and implementation details while discarding redundant tool outputs or messages." [A2]

翻译成 rubric：
- **必留**：architectural decisions、unresolved bugs、最近 5 个 file edit、user 显式 confirm 的内容、当前 todo list
- **可丢**：旧的 tool output、verbose error stack、重复的 system reminder、已 close 的 sub-task transcripts
- **优先丢的**：oldest stale tool outputs（A2 称为 "the safest lightest touch form of compaction"）

**(c) Tool result clearing** — 最轻量的 compaction 形态。已经被 model 消化过的 tool result 没必要保留原文 — 给一个 placeholder `[tool result cleared, see summary]` 就够了。

## 20.4 示例：两个层级的实现

### Inter-task：multi-objective queue

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class Task:
    id: str
    urgency: int         # 1-10
    value: int           # 1-10
    risk: int            # 1-10
    deadline: datetime
    estimated_tokens: int
    age_at_enqueue: datetime = None

    def __post_init__(self):
        if self.age_at_enqueue is None:
            self.age_at_enqueue = datetime.now()


def prioritize_queue(
    tasks: list[Task],
    current_token_budget: int,
    aging_rate: float = 0.1,   # priority bonus per minute waiting
) -> list[Task]:
    """Sort tasks by composite priority, drop ones over budget."""
    now = datetime.now()

    def score(t: Task) -> float:
        # 1. 截止压力：deadline 越近 score 越高
        hours_left = max(0.5, (t.deadline - now).total_seconds() / 3600)
        time_pressure = 1.0 / hours_left

        # 2. 预算适配：超预算 task 暂时不能跑
        budget_fit = 1.0 if t.estimated_tokens < current_token_budget else 0.0

        # 3. Aging：等的越久优先级越高，防饿死
        waited_minutes = (now - t.age_at_enqueue).total_seconds() / 60
        aging_bonus = aging_rate * waited_minutes

        # 4. 综合：业务价值 × 紧迫度 × 时间压力 + 老化补偿
        base = t.urgency * t.value * time_pressure
        return budget_fit * (base + aging_bonus)

    return sorted(tasks, key=score, reverse=True)


# 用法
queue = [
    Task(id="ticket-101", urgency=9, value=4, risk=3,
         deadline=datetime(2026, 5, 24, 17, 0),
         estimated_tokens=3000),
    Task(id="ticket-102", urgency=3, value=9, risk=2,
         deadline=datetime(2026, 5, 25, 12, 0),
         estimated_tokens=5000),
]
next_to_run = prioritize_queue(queue, current_token_budget=10000)[0]
```

### Intra-context：compaction priority

```python
@dataclass
class MemoryRecord:
    id: str
    content: str
    created_at: datetime
    importance: int       # 1-10, 由 LLM 评分
    record_type: str      # "tool_output" / "user_msg" / "decision" / "code_edit"
    last_accessed: datetime
    priority: float = 0.0   # 计算结果

# 类型权重：架构决策、用户消息绝对优先；旧 tool output 优先丢
TYPE_WEIGHT = {
    "decision":     1.0,
    "user_msg":     0.9,
    "code_edit":    0.8,
    "tool_output":  0.3,
    "system_msg":   0.5,
}

def recency_score(r: MemoryRecord) -> float:
    """Newer = higher score, exponential decay."""
    hours_since_access = (datetime.now() - r.last_accessed).total_seconds() / 3600
    return 0.5 ** (hours_since_access / 24)  # 24h half-life

def relevance_score(r: MemoryRecord, query: str) -> float:
    """Embedding cosine sim, 0-1."""
    return cosine(embed(r.content), embed(query))

def compaction_priority(
    memory_records: list[MemoryRecord],
    query: str,
) -> list[MemoryRecord]:
    """Return records sorted by keep-priority. Higher = keep. Lower = drop first."""
    for r in memory_records:
        r.priority = (
            0.30 * recency_score(r)
            + 0.30 * relevance_score(r, query)
            + 0.25 * (r.importance / 10)
            + 0.15 * TYPE_WEIGHT.get(r.record_type, 0.5)
        )
    return sorted(memory_records, key=lambda r: r.priority, reverse=True)


# 触发 compaction 时的用法
records = load_memory()
ranked = compaction_priority(records, query=current_user_message)

# 保留 priority 高的，直到 token budget 用完
kept, total = [], 0
for r in ranked:
    if total + token_count(r.content) > 30_000:
        break
    kept.append(r)
    total += token_count(r.content)

# 被丢弃的 tool_output 替换成 placeholder
dropped = [r for r in records if r not in kept]
for r in dropped:
    if r.record_type == "tool_output":
        r.content = f"[tool output cleared: {r.id}]"
```

设计要点：

1. **公式系数靠 eval 调** — 不要拍脑袋。准备 50 个标注好的"理想 compaction 结果"，按系数搜索找最优组合。
2. **importance 评分用 LLM 一次性算并缓存** — 不要每次 compaction 重算。
3. **强保留规则不进公式** — 架构决策、user confirm 等关键内容直接 force-keep，不参与 priority 排序。
4. **logging** — 每次 compaction 后 dump "kept vs dropped" 的 priority 分布，便于事后追查"丢错了重要内容"的 bug。

## 20.5 框架对比

| 框架 | 是否有 first-class primitive | Workaround |
|---|---|---|
| LangGraph | 否 | router 函数里写 priority 逻辑；planner node 重排子任务 |
| AutoGen | 否 | orchestrator agent 决定 dispatch 顺序；GroupChat manager 选 next speaker |
| CrewAI | 部分 | sequential 模式下 task list 顺序 = priority；hierarchical 下 manager 调度 |
| Google ADK | 否 | Coordinator 的 instruction 里写 priority 规则；SequentialAgent 顺序 = 静态 priority |

[D Pattern 20] 的关键观察：

- **4 家都没有 first-class primitive**。Prioritization 是个真实存在但没人正面解决的需求。
- **CrewAI 最接近**：sequential 模式下 task list 的顺序本身就是 priority，写起来最直观。但代价是 priority 必须在 design time 决定，无法运行时动态调整。
- **Coordinator/Dispatcher 模式**是跨框架的共同 workaround — LangGraph 的 router、AutoGen 的 group chat manager、ADK 的 Coordinator 都把 priority 藏在 prompt 里，让 LLM 自己排。这种方式灵活但不可控（你不知道 LLM 是按什么规则排的）。
- **CrewAI 的 hierarchical** 模式让 manager LLM 调度 worker，priority 由 manager 的 instruction 决定。

如果你需要**严格、可审计的 priority**，4 个框架都得自己写 priority queue，不要寄希望于让 LLM 来排。

## 20.6 坑

**1. Priority 全 5 分（没分辨力）。** 团队为图省事所有 task 标 priority=5，scheduler 退化成 FIFO。**规则：priority 必须有梯度**，至少 3 档（urgent / normal / low）。如果没人愿意标，那就没有 priority 这件事，老实跑 FIFO。

**2. 没 aging → 低优任务永远饿死。** 上面公式里的 aging bonus 不是装饰。生产 incident 常见：某个边缘场景的 ticket 优先级低，等了 3 天还没人处理，用户投诉。Aging 必须有。

**3. Multi-objective 用单 scalar 加权 → 调权重靠玄学。** `0.30 * urgency + 0.25 * value + ...` 这种公式系数从哪来？拍脑袋的。补救：(a) 用 eval 集反推系数；(b) 用 lexicographic ordering（urgency 主排，同 urgency 内按 value 排），避免不可解释的加权。

**4. 优先级和成本耦合 → 高优低价值任务挤掉低优高价值。** 单纯按 urgency 排会让 "5 分钟内回复" 的小问题挤掉 "明天上线" 的大需求。规则：urgency 与 value 应该是**独立维度**，公式里都要进入。

**5. Intra-context priority 没监控 → 不知道丢错了重要信息。** Compaction 一次丢 30k token，几小时后 agent 答错，根本不知道是因为丢了哪段。**必须**：每次 compaction 落盘 "kept_ids / dropped_ids + scores"，bug 复现时可查。

**6. Compaction 在 user-facing 长对话里太激进。** 用户发现"前几轮我说的事被忘了"会非常恼火。规则：user 显式说过的事（"记住我喜欢红色"）force-keep；旧的 tool_output 才是首选删除对象。

**7. Inter-task 与 intra-context 用同一个 priority 字段。** 两层完全不同。Inter-task 的 priority 是 "先做哪个 task"；intra-context 的 priority 是 "memory record 该不该留"。混用会让两层都失效。

**8. 让 LLM 来排 priority 但没给 priority 标准。** Prompt 写 "prioritize urgent tasks first" 然后让 LLM 排，结果 LLM 把所有 task 都觉得 urgent。要么给硬性规则（如 "deadline < 1h = urgent"），要么用 numeric scoring。

## 20.7 何时不该用

- **单请求单 goal**：上文动机部分已说，没有排序问题。
- **离线 batch 任务全跑完即可**：所有 task 都要做，顺序无所谓。
- **任务到达均匀且容量充足**：5 个 task / 小时，capacity 100 / 小时，没有任何拥塞，排序不影响 wall-clock。
- **Prototype 阶段**：先跑通主流程，priority 是 production-ready 后再加的。
- **强一致性场景**：需要严格按某个外部业务规则跑（如金融交易按到达时间），不能用 priority 重排。

## 20.8 与其他模式的关系

- **Pattern 16 Resource-Aware Optimization**：Prioritization 是 Resource 的执行手段 — 当资源不够，优先级决定谁吃。两个 pattern 紧密耦合。
- **Pattern 8 Memory Management**：intra-context prioritization 本质就是 Memory 的扩展。R9 Generative Agents 的 recency + importance + relevance 打分公式同时属于这两个 pattern。
- **Pattern 14 RAG**：检索 scoring（cross-ref Ch.8 / Ch.14 的 retrieval 公式）就是 Prioritization 的 RAG 实例。
- **Pattern 2 Routing**：当 routing 不仅按"类型"还按"重要性"分发时，router 就变成了 priority scheduler。
- **Pattern 11 Goal Setting and Monitoring**：multi-goal agent 必须有 priority 来权衡 goal 之间的资源分配。
- **Pattern 7 Multi-Agent Collaboration**：CrewAI hierarchical 的 manager 同时干 dispatch（routing）+ priority — 两个 pattern 在同一个 manager 里实现。

Prioritization 是被 4 个框架共同留白的"软模式"。它在每个生产 agent 系统里都隐式存在，但很少被显式设计。如果你看到 production agent 出现"高价值请求被边缘 task 拖死"或"context 丢错了关键决策"，那不是 bug — 是缺少 prioritization 设计。先承认它的存在，再用 20.4 的代码模板补上。
