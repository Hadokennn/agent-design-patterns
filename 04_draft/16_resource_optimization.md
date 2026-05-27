# Ch.16 资源感知优化

## 16.1 定义

Resource-Aware Optimization 是把 agent 当作一个**在四个维度受限的系统**来设计：context tokens、latency、dollar cost、attention budget。任何 agent design 决策（多少个 tool、多少个 sub-agent、要不要 ReAct、用 Haiku 还是 Sonnet）都必须经过这四个维度的成本核算。

Anthropic 在 *Effective context engineering for AI agents* [A2] 把这一观点拔到了思想高度：

> "Context, therefore, must be treated as a finite resource with diminishing marginal returns." [A2]

> "Like humans, who have limited working memory capacity, LLMs have an 'attention budget' that they draw on when parsing large volumes of context. Every new token introduced depletes this budget by some amount." [A2]

这两句是本章的主轴。"attention budget" 这个 framing 把 token 从"价格"重新定义成"注意力"，因为 transformer 的 n² pairwise attention 让 context 越大、模型实际 recall 能力越差 — 也就是 [A2] 所说的 **context rot**。

设计目标是 A2 在同一篇里给出的："Find the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome." [A2] 这是本章所有技术手段的最高指导原则。

## 16.2 动机

不做资源优化的 agent 在原型阶段没事，一上 production 立刻撞墙：

- **成本**：一个 ReAct agent 每个 task 调 20 次 LLM，每次 8k input + 2k output，跑 Sonnet 约 $0.16/task。一天 1 万次就是 $1,600/天。换成 Haiku 直降到 $0.04/天 — 但准确率掉 10pp，得算账。
- **延迟**：用户面对面用 agent，第一个 token 超过 3 秒就开始抱怨。20 次 LLM call 的 ReAct 在原始接口下大概 30 秒，必须 stream / 并行 / 减步。
- **Context 撞墙**：A4 的真实例子 — Google Drive 50k 字 transcript 全量进模型再写到 Salesforce，单次 task 用了 15 万 token，模型还做错了一半字段 [A4]。
- **Attention rot**：context 越塞越多，模型 recall 反而下降，结果是"我装了 50 个 tool 但模型只会用第一个"。

P1（Pydantic-AI 的指南）说得很直接：

> "Agentic systems often trade increased latency and computational cost for potentially better performance… Be sure the benefits outweigh these costs." [P1]

资源优化不是"上线后再说"，而是 day-1 design。

## 16.3 结构：资源四维度与优化手段

### 四维度

```
┌────────────────────────────────────────────────────────┐
│                     Agent run                          │
│                                                        │
│   tokens          latency       dollar      attention  │
│   (context)       (TTFT,        cost        budget     │
│                    total)                   (recall)   │
│                                                        │
│   ↑ all four must be budgeted at design time           │
└────────────────────────────────────────────────────────┘
```

| 维度 | 计量 | 主要影响因子 | 监控点 |
|---|---|---|---|
| Token | input + output tokens / call | tool 数量、tool 返回长度、system prompt 长度 | per-call token histogram |
| Latency | time-to-first-token, total wall-clock | 模型大小、agent loop 步数、tool latency | TTFT p50/p95 |
| Dollar | $ = tokens × model price | 模型选型、cache hit ratio | $/task, $/user/day |
| Attention budget | 实际可被模型 recall 的 token 子集 | context 总长、信息密度 | needle-in-haystack eval |

第四维 attention budget 没有标准 metric，但能通过 needle-in-haystack 测试间接量化：在 30k context 末尾埋一个事实，问模型，看 recall 率。Anthropic 的 [context rot 研究](https://research.trychroma.com/context-rot) 给出的曲线显示，几乎所有当代模型在 50k+ token 时 recall 开始明显衰减。

### 优化手段

**1. Tiered model routing**（Haiku for easy, Sonnet for hard）[A1, O1]

```python
def cost_aware_router(task, cheap_threshold=0.7):
    classifier_score = lightweight_classifier(task)  # Haiku-3 一次调用
    model = "haiku" if classifier_score > cheap_threshold else "sonnet"
    return llm(task, model=model)
```

实际见效区间：约 60-80% 任务能下沉到 Haiku，整体成本降 3-5×，准确率掉 < 2pp。前提是分类器自身得便宜，否则路由成本吃掉收益。

**2. Tool response truncation / pagination / filtering** [A3]

Claude Code 给的 reference：**所有 tool response cap 在 25k tokens**。这不是上限，是默认值 — 任何超过 25k 的内容必须显式选择展开。

**3. response_format enum**（concise vs detailed vs ids_only）[A3]

A3 给的 Slack tool 例子里，concise 格式比 detailed 节省了 **3x token**。设计上把 verbosity 提到 tool 参数层而不是写死在 tool 实现里。

**4. Compaction / structured notes / sub-agent isolation** [A2]

cross-ref Pattern 8 Memory Management。三个手段对应不同场景：
- Compaction：长对话整理总结后开新 context
- Structured notes：写 NOTES.md 落盘
- Sub-agent：把深探索委派出去，只回压缩摘要

**5. Caching repeated calls**

Anthropic prompt caching：第一次写入 1.25× 价格，重复读 0.1× 价格。对 system prompt 长 + 多用户场景命中率可达 80%。OpenAI prompt caching 与之类似。

**6. Code execution for control flow** [A4]

把多次 tool call 替换成 sandbox 里跑的 TypeScript。A4 的核心数字：

> Google Drive → Salesforce example: **150,000 tokens → 2,000 tokens, ~98.7% reduction**. [A4]

机制是把每个 MCP tool 暴露成一个 `.ts` 模块，agent 写一段代码 import 需要的 tool、在 sandbox 里串起来、只 log 必要结果。50k 字 transcript 在 sandbox 内部从 Drive 拉出来直接塞进 Salesforce，模型 context 里只看到 "done" 两个字。

**7. Progressive disclosure of skills / tools** [A5]

A5 Agent Skills 的三级懒加载：
- L1: 系统启动只塞 skill 的 name + description（每个 ~100 token）
- L2: 命中后 cat SKILL.md（~1-2k token）
- L3: SKILL.md 里指向的子文件按需读

这把"有 50 个 skill 安装"的潜在成本从 50 × 2k = 100k token 压到 50 × 100 = 5k token，节省 95%。

**A1 实用建议（值得逐字记）：**

> "Build prototype with strongest model first, swap in smaller models where accuracy permits." [O1, paraphrasing A1]

先用最强模型把 baseline 跑通，再用 eval 验证哪些步骤能下沉到 Haiku。倒过来做永远在调 prompt 救准确率。

## 16.4 示例：TokenAwareTool + cost_aware_router

```python
from typing import Literal

class TokenAwareTool:
    """A tool that returns different verbosity based on caller intent."""
    def __init__(self, max_response_tokens: int = 5000):
        self.max = max_response_tokens

    def run(
        self,
        args: dict,
        response_format: Literal["concise", "detailed", "ids_only"] = "concise",
    ) -> str | list:
        full = self._expensive_call(args)

        if response_format == "concise":
            # 一个 1-2k summary，足够让 LLM 决定下一步
            return summarize(full, max_tokens=self.max // 4)

        elif response_format == "detailed":
            # 截断到上限，保留尽可能多原文
            return truncate(full, max_tokens=self.max)

        elif response_format == "ids_only":
            # 只回 ID 列表，模型可以二次精确拉取
            return [item.id for item in full]

        raise ValueError(f"Unknown response_format: {response_format}")

    def _expensive_call(self, args):
        ...  # 真实业务调用，比如查 50k 行 spreadsheet


def cost_aware_router(task: str, cheap_threshold: float = 0.7) -> str:
    """Route easy tasks to cheap model, hard tasks to expensive model."""
    # Step 1: 用最便宜的模型做分类（也可以本地小模型）
    classifier_score = lightweight_classifier(task)

    # Step 2: 按分数选模型
    if classifier_score > cheap_threshold:
        model = "claude-haiku-4"
    else:
        model = "claude-sonnet-4"

    # Step 3: 真正干活
    return llm(task, model=model)


# 用法
search_tool = TokenAwareTool(max_response_tokens=8000)

# Agent 第一次调用：拿摘要决定要不要细看
overview = search_tool.run({"query": "all pending refunds"}, response_format="concise")

# Agent 觉得需要细看某几条：精确拉取
detail = search_tool.run({"ids": [123, 456]}, response_format="detailed")
```

设计要点：

1. `response_format` 必须是 enum，不能是 free-form string — 让 LLM 在 schema 里清楚地选择。
2. tool 的 docstring 必须告诉模型每个 format 的成本与适用场景（"use ids_only for surveying; use detailed only when you've narrowed to <5 items"）。
3. router 的 classifier 越便宜越好，否则它自己就是成本黑洞。

## 16.5 框架对比

| 框架 | 量化手段 | 模型选择粒度 | 步数封顶 |
|---|---|---|---|
| LangGraph | F2 文档里 pattern-level cost 表（Subagents 4 calls / Handoffs 3 calls 等）| 每个 node 自定 LLM | recursion_limit + 自定义检查节点 |
| AutoGen | 无原生 cost 监控；靠日志统计 | `OpenAIChatCompletionClient(model="gpt-4o-mini")` per agent | max_messages / 自定义终止条件 |
| CrewAI | 无原生 cost 监控；callbacks 抓数据 | `manager_llm` 独立于 worker LLM | `max_iter` per Agent / `max_rpm` |
| Google ADK | 无原生 cost 监控 | LlmAgent.model 字段 | `LoopAgent(max_iterations=3)` |

要点 [D Pattern 16]：

- **LangGraph 是唯一在文档里量化 pattern-level cost 的框架** — F2 的 Performance comparison 表格直接告诉你 Subagents 模式 4 次 LLM call、Handoffs 3 次、Skills 3 次、Router 3 次（one-shot）。这种"design guidance as table"对选型极有价值。
- **CrewAI 的 `manager_llm` 设计**：hierarchical 模式下让 manager 用 GPT-4o，worker 用 GPT-4o-mini，是最便宜的"角色分级"。
- **ADK 的 `max_iterations`**：LoopAgent 的硬性 cap，避免 refinement loop 跑飞。
- **AutoGen 没原生 cost 原语**，但 `OpenAIChatCompletionClient` 让 per-agent 模型选择极其简单，F3 示例几乎都用 `gpt-4o-mini`。

四家都**没有自动 cost-aware routing** — 要做就得自己写。

## 16.6 坑

**1. 全部用最强模型。** 原型期不是错，上 production 就是钱包流血。Anthropic 的常见 anti-pattern："我们用 Sonnet 跑所有 step，因为'反正分类也要好的模型'" — 实际 classifier 任务 Haiku 准确率不输 Sonnet，差 10x 成本。

**2. Tool 默认返回全部内容（"我让 user 自己选 page"）→ 第一次调用就爆 context。** A3 反复强调 truncation default。Claude Code 给的 25k cap 是经验值；新做 tool 时如果不知道选多少，就从 5k 起。

**3. 没监控 token 消费分布 → 不知道哪里在烧钱。** 一个 agent 跑 30 步，可能 80% token 花在某一步的某个 tool 上。没有 per-tool / per-step token 直方图就无从优化。LangSmith / OpenTelemetry / 自建 telemetry 任选一个，但必须有。

**4. Compaction 太晚（已经触发模型 quality 下降）。** A2 给的实践：当 context 接近窗口的 50-70% 时就该考虑压缩，等到 95% 才动手时模型已经在 attention rot 区间。Claude Code 自动 compaction 也是早触发。

**5. 缓存策略不对（缓存命中率低）。** Prompt caching 要求 cache 前缀**完全相同**。如果 system prompt 里塞了 `current_time = ...`，第二次调用 cache 直接 miss。规则：cache 前缀只放静态内容；动态内容放最后。

**6. 多 agent 拓扑没算总成本。** Sub-agent 模式比 single-agent 多消耗 2-4× token（探索成本 + 摘要成本），但只在长任务里值得。短任务（< 10 步）用 sub-agent 反而是亏。

**7. 长 tool description 撑爆 system prompt。** 装 30 个 tool 每个 description 500 token = 15k 系统提示。在 attention budget 上极不经济。MCP A4 提出的解法是 progressive disclosure：tool 当文件，按需 cat。

**8. Latency 与 cost 二选一时优化错方向。** 同步串行调 3 个 tool 比并行调便宜（共用 cache），但延迟高 3 倍。用户面对面场景应该并行，batch 场景应该串行。先想清楚再优化。

## 16.7 何时不该用

- **演示原型阶段**：先 work 再优化，Anthropic / OpenAI 反复强调。在 PoC 期纠结成本，往往是在解决根本不存在的问题。
- **任务对成本不敏感**：例如内部研究 agent 一天跑 10 次，每次 $1，全年不到 $4k — 与其优化，不如让它跑得更准。
- **优化收益 < 工程成本**：每月 $200 的 agent 不值得花一周做 tier routing。
- **学习阶段**：teamA 第一次做 agent，先把 baseline 跑通学经验，再加资源约束 — 一开始就上 token budgeting 容易因为优化太早而设计偏。

## 16.8 与其他模式的关系

- **Pattern 8 Memory Management**：Memory 是 Resource Optimization 的子集 — context curation 本质是 token-level resource management。
- **Pattern 5 Tool Use**：tool 的 response 设计直接决定 token 经济学。Pattern 5 讲怎么用 tool，Pattern 16 讲怎么让 tool 不爆 context。
- **Pattern 20 Prioritization**：当资源有限，"留谁丢谁"就是 Prioritization。intra-context curation 是 Prioritization 与 Resource 的交集。
- **Pattern 2 Routing**：tiered model routing 是 Routing 的成本优化变体。
- **Pattern 10 MCP**：A4 code execution 把 MCP 调用从 N 次 LLM round-trip 压缩到 1 次代码生成，是 MCP 与 Resource 的交叉点。
- **Pattern 15 A2A**：每个 sub-agent 都是一次额外的 token + latency + dollar 开销。A2A 拓扑选型应该过 LangGraph F2 那张 cost 表。
- **Pattern 11 Goal Setting**：goal 的细粒度越大，agent 越能聚焦少调 tool，间接省 token。

把 Resource 当 first-class concern 设计，是 production 与 PoC 的分水岭。Anthropic A2 的整篇文章可以浓缩成一句话："**Treat context as a precious, finite resource.**" 这句话也是本章的核心要求。
