
> [← 返回总索引](README.md)

## 本部分目录

- [Ch.15 Agent 间通信（A2A）](#ch15-agent-间通信a2a)
- [Ch.16 资源感知优化](#ch16-资源感知优化)
- [Ch.17 推理技术](#ch17-推理技术)
- [Ch.20 优先级](#ch20-优先级)
- [Ch.21 探索与发现](#ch21-探索与发现)

---

# Part V — 高级与运营（Advanced & Operational）

---

# Ch.15 Agent 间通信（A2A）

## 15.1 定义

A2A（Agent-to-Agent）是一组让多个 agent 互相交换消息、移交控制权、传递状态的协议与机制 [A_cross_vendor Pattern 15]。它与 Pattern 10 的 MCP 形成对偶：MCP 解决 agent ↔ tool 的接入；A2A 解决 agent ↔ agent 的协作。

需要先把概念边界划清。一个常见误解是把"任何一个 agent 调用另一个 agent"都叫 A2A，结果三种本质不同的实现方式被糊在一起：

1. **Direct call / Tool invocation** — 父 agent 把子 agent 当作一个函数调用，同步等返回值。
2. **Handoff / Transfer** — 一次性把控制权与会话状态移交出去，调用方不再继续。
3. **Pub-sub messaging** — agent 向 topic 发布事件，所有订阅者异步处理。

OpenAI 在 Agents SDK 文档中给的定义是这三类里最严格的："Handoffs are a one way transfer that allow an agent to delegate to another agent. In the Agents SDK, a handoff is a type of tool, or function." [O1] 注意这个定义里有两个关键词：**one way**（不返回）、**a type of tool**（接口形态就是 function call）。

另一条边界来自 Anthropic 的 sub-agent 架构 [A2]：子 agent 可能消耗几万 token 做深度探索，但只回传 1-2k token 的压缩摘要给主 agent。原文：

> "Each subagent might explore extensively, using tens of thousands of tokens or more, but returns only a condensed, distilled summary of its work (often 1,000-2,000 tokens)." [A2]

这条原则把 A2A 的"通信"从"传消息"重新定义成"传**有信息密度**的消息"，是 A2A 设计里最容易忽略也最值钱的部分。

## 15.2 动机

为什么需要 A2A？单 agent 工具循环已经能处理大多数任务，A2A 只在以下情况下值得引入：

- **任务可分解为高度异质的子任务**：例如研究 + 写报告 + 校对，不同 agent 用不同 system prompt、不同模型、不同工具集，比"一个全能 agent 全做"更稳。
- **需要 context 隔离**：A2 论文里反复强调的 context rot 问题，让一个 agent 长时间持有所有 context 会污染 attention budget。把深探索委派给短命的 sub-agent 是最干净的隔离机制。
- **需要并行**：多 agent 同时跑可以缩短 wall-clock 时间，前提是它们之间没有顺序依赖。
- **需要 reactive / event-driven 架构**：当 agent 是一个长期运行的服务，新事件触发新 agent 响应，pub-sub 是天然模型。
- **Generative Agents [L1, R9] 的极端情况**：25 个模拟人物在沙盒里互相说话，A2A 自然涌现出信息扩散、关系记忆、社交协调。L1 原文：

> "Inter-agent communication can trigger new natural language statements." [L1]

如果你的场景不在以上 5 条里，**不要用 A2A**。后面 15.7 节会再强调一次。

## 15.3 结构：三种通信模型

### 15.3.1 Direct call / Tool invocation

最简单的形态：父 agent 把子 agent 包成一个 tool，像调用函数一样调用它，同步拿返回值。Google ADK 的 `AgentTool`、LangGraph 的 subagent 调用都是这个范式。

```
父 agent
  ├─ tool_use: research_assistant(query="...")
  │    │
  │    ▼
  │  研究 agent（独立 context，跑 50 步）
  │    │
  │    └─ return 1.5k 字摘要
  │
  ├─ 把摘要塞进自己的 context
  └─ 继续推理 / 调下一个 tool
```

特点：

- 父 agent 始终掌控全局；子 agent 是它的"延伸"。
- 同步 — 父 agent 阻塞等子 agent 返回。
- 子 agent 的内部 reasoning 对父 agent 不可见，只有最终返回值进父 context。
- 这是 A2 sub-agent 架构的默认形态：探索成本由子 agent 承担，父 agent 只接收压缩结果。

### 15.3.2 Handoff / Transfer

控制权 + 会话状态一次性移交，原 agent 退出。OpenAI Agents SDK、ColtMercer 模板、Pydantic-AI 的 `handoff` 字段都是这个范式 [O1, P1]。

```
Triage Agent
  ├─ 收到用户请求 "我要退订"
  ├─ tool_use: handoff_to_billing(reason="cancellation")
  │
  └─► Billing Agent（接管整段对话）
        ├─ 看到原 conversation history
        ├─ 调用 Stripe API
        └─ 直接回复用户
```

特点：

- 一次只有一个 agent 在"前台"。
- 状态（conversation history、context variables）整段过户。
- 可选 handoff-back：Billing Agent 处理完再把控制权交回 Triage。
- 适合 user-facing 的多角色客服 / triage 场景。

### 15.3.3 Pub-sub messaging

所有 agent 都是订阅者，消息发到 topic 后被路由到匹配的 handler。AutoGen v0.4+ 是唯一把 pub-sub 当作**唯一**通信模型的框架 [D Pattern 15]。

```
            ┌──────────────┐
            │  Code Writer │
            └──────┬───────┘
                   │ publish(CodeReviewTask)
                   ▼
        ┌──────── topic: "code_review" ────────┐
        │                                       │
        ▼                                       ▼
┌──────────────┐                       ┌──────────────┐
│ Reviewer A   │                       │ Reviewer B   │
└──────┬───────┘                       └──────┬───────┘
       │ publish(CodeReviewResult)            │
       ▼                                       ▼
        ┌──────── topic: "code_writer" ─────────┐
        ▼
   Code Writer 收到结果
```

特点：

- 完全异步、解耦。发布者不知道谁订阅了。
- 可以一对多、多对一、多对多。
- 天然支持分布式部署 — AutoGen 把这一点列为核心卖点，runtime 可以跨进程、跨机器。
- Debug 困难 — 没有中心 graph 可视化整条调用链。

## 15.4 跨框架协议：Google A2A 协议

Google 在 2024-2025 年放出 A2A 协议草案，主张：

- **Agent Cards**：每个 agent 暴露一份 capability metadata（名字、技能、I/O schema、auth 要求、计费）。
- **Message schemas**：JSON 格式的标准化请求/响应。
- **Auth / provenance**：每条消息可被签名追溯，知道是哪个 agent 在哪个时间产生的。

**必须坦白：** 截至本书写作时（2026 年初），这个公开协议**尚未被本书覆盖的 4 大框架（LangGraph / AutoGen / CrewAI / Google ADK）原生实现** [D Pattern 15 cross-row check]。Google ADK 自己也只在 sub_agents 与 AgentTool 两个内部机制里做 A2A，没有把 Google A2A 协议绑死。

这意味着今天落地 A2A 仍然是框架内事务。跨框架协作要么靠 HTTP + JSON 自己粘，要么等协议先在某个生态里跑出引用实现。从 MCP 用了 9 个月才在 Anthropic / OpenAI / Google 三家普及的速度看，Google A2A 协议被广泛接入估计要到 2026 下半年。

## 15.5 示例：三种实现的 Python 代码

### Direct call（ADK AgentTool 风格）

```python
from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool

# 子 agent：负责研究
research_agent = LlmAgent(
    name="research_assistant",
    model="gemini-2.5-pro",
    instruction="You research a topic thoroughly. Return a 1-2k token summary.",
    tools=[google_search_tool, wikipedia_tool],
)

# 父 agent：把子 agent 当 tool 调用
report_agent = LlmAgent(
    name="report_writer",
    model="gemini-2.5-pro",
    instruction="Write a report. Use research_assistant for fact-finding.",
    tools=[AgentTool(research_agent)],   # 关键一行
)

# 调用方完全感知不到内部还有一个 LLM 在跑
result = report_agent.run("Write a 500-word brief on EU AI Act")
```

### Handoff（OpenAI Agents SDK 风格）

```python
from agents import Agent, handoff

# Specialist agents
billing_agent = Agent(
    name="billing",
    instructions="Handle subscription and refund questions.",
    tools=[stripe_lookup, stripe_refund],
)

tech_agent = Agent(
    name="tech",
    instructions="Diagnose technical issues using logs and traces.",
    tools=[log_search, trace_lookup],
)

# Triage agent: 用 handoff 把控制权转给 specialist
triage_agent = Agent(
    name="triage",
    instructions=(
        "Classify the user's question. "
        "If it's about billing or refunds, hand off to billing. "
        "If it's a technical bug, hand off to tech."
    ),
    handoffs=[
        handoff(billing_agent, on_handoff=lambda ctx: log("→ billing")),
        handoff(tech_agent,    on_handoff=lambda ctx: log("→ tech")),
    ],
)

# 调用 triage_agent，控制权可能落在任一 specialist
result = triage_agent.run("我上个月被扣了两次费")
# 实际跑完时，billing_agent 才是最后回应用户的人
```

### Pub-sub（AutoGen v0.4 风格）

```python
from autogen_core import RoutedAgent, message_handler, type_subscription
from autogen_core import DefaultTopicId, TopicId, MessageContext
from dataclasses import dataclass

# 消息类型
@dataclass
class CodeReviewTask:
    code: str
    session_id: str

@dataclass
class CodeReviewResult:
    approved: bool
    comments: str
    session_id: str

# Reviewer agent：订阅 "code_review" topic
@type_subscription(topic_type="code_review")
class ReviewerAgent(RoutedAgent):
    def __init__(self):
        super().__init__("code_reviewer")

    @message_handler
    async def on_review_task(self, msg: CodeReviewTask, ctx: MessageContext):
        approved, comments = self.review(msg.code)
        result = CodeReviewResult(approved, comments, msg.session_id)
        # 把结果发回给 writer
        await self.publish_message(
            result,
            topic_id=TopicId("code_writer", source=msg.session_id),
        )

    def review(self, code: str) -> tuple[bool, str]:
        # 真实场景里会调 LLM
        return ("def " in code and "return" in code, "...")

# Writer agent：订阅 "code_writer" topic
@type_subscription(topic_type="code_writer")
class WriterAgent(RoutedAgent):
    @message_handler
    async def on_result(self, msg: CodeReviewResult, ctx: MessageContext):
        if not msg.approved:
            # 修改代码后重新提交
            await self.publish_message(
                CodeReviewTask(code=self.fix(msg.comments), session_id=msg.session_id),
                topic_id=TopicId("code_review", source=msg.session_id),
            )
```

注意 pub-sub 版本里没有任何函数显式调用对方 — 全靠 topic 路由。这种解耦在分布式部署里是优势，在单机调试时是噩梦。

## 15.6 框架对比

| 框架 | A2A 主形态 | 关键原语 | 是否原生 pub-sub | 是否实现 Google A2A 协议 |
|---|---|---|---|---|
| LangGraph | Handoff (state-driven) | `add_conditional_edges` + state 变量 | 否 | 否 |
| AutoGen v0.4+ | Pub-sub messaging | `@type_subscription` + `publish_message` | **是（唯一）** | 否 |
| CrewAI | Task context passing | `Task(context=[previous_task])` | 否 | 否 |
| Google ADK | AgentTool + sub_agents | `AgentTool(child)` / `sub_agents=[...]` | 否 | 否 |

要点 [D Pattern 15]：

- **AutoGen 是唯一把 pub-sub 当 a2a 原生模型的框架**，其他三家把 A2A 视为 tool calling（LangGraph handoff、ADK `AgentTool`）或 task chaining（CrewAI）的特例。
- LangGraph 的 F2 把 Handoffs 列为四种 multi-agent pattern 之一，描述里强调"behavior changes dynamically based on state"。
- ADK 有两条复用路径：`sub_agents=[...]` 走 LLM-driven AutoFlow transfer；`AgentTool(child)` 走显式函数调用。前者像 handoff，后者像 direct call。
- CrewAI 的 hierarchical 模式下 manager 居中调度所有 A2A 流量；sequential 模式下 task 之间靠 `task.context` 串。

## 15.7 坑

**1. 用 free-form 自然语言在 agent 间通信。** 字面意思就是 agent A 给 agent B 发一段 markdown，B 自己解析。后果是解析失败、字段漂移、丢信息。MetaGPT 的 SOP 之所以好用，正是因为它强制了结构化消息（PRD / System Design / Code）[R8]。规则：**A2A 消息一律用 JSON / pydantic / 类似 schema**。

**2. 每次 handoff 把整段 conversation 全传。** Context 爆炸的经典路径。一次客服会话 20 轮，handoff 5 次，每次都全量传 — 第 6 次 handoff 时 context 已经塞不下了。修法：每次 handoff 前用 1-2k 摘要压缩，原始 transcript 落盘备查 [A2 sub-agent pattern]。

**3. 没有 provenance。** 出错时你不知道是哪个 agent 干的。AutoGen 默认日志里每条消息有 `INFO:autogen_core: Publishing message of type X to all subscribers: {...}` [F3]，这是最低标配。每条消息至少要带 `{sender, recipient, timestamp, session_id}`。

**4. Handoff 回环（A → B → A → B）无终止。** 两个 agent 互相觉得"这不该我管"，无限 ping-pong。修法：max-handoff-count（如 3 次），超过就升级到 human-in-the-loop 或 fallback agent。AutoGen 默认有 max-turn 限制；OpenAI Agents SDK 也建议加 max handoffs。

**5. 不同 agent 的 message 格式不统一。** Agent A 输出 `{"answer": "..."}`，agent B 期待 `{"result": "..."}` — glue code 越积越多，最后 50% 代码在做格式转换。修法：跨 agent message 用同一个 pydantic schema 定义，加 mypy / strict mode。

**6. Pub-sub 没人订阅就丢消息。** 发布者不知道有没有 consumer，AutoGen 默认行为是 silent drop。在生产里至少要有 dead-letter queue + 告警。

**7. 跨进程通信用同步阻塞。** AutoGen 的分布式 runtime 支持 RPC，但同步等远程返回时 latency 爆。规则：跨进程一律 async + timeout。

**8. Sub-agent 返回未压缩的全文。** 违反 A2 的 1-2k summary 原则。子 agent 跑了 5 万 token 的探索，回传也是 5 万 token — 父 context 直接炸。在子 agent 的 system prompt 里硬性写明输出长度上限。

## 15.8 何时不该用

- **单 agent 够用**：绝大多数任务用一个 ReAct loop + 5-10 个 tool 就解决，引入第二个 agent 只是增加 latency 与 bug 面。Anthropic A1 反复强调："Find the simplest solution possible, and only increasing complexity when needed."
- **任务无并发或委派需求**：纯线性流程用 prompt chaining (Pattern 1) 就行，A2A 是 overkill。
- **跨 agent 状态共享密集**：当两个 agent 需要频繁同步 30+ 字段的复杂状态，与其搞 A2A，不如让它们共享一个 LangGraph state 在同一个 graph 里跑。
- **强一致性要求**：A2A 默认是 eventual consistency（尤其 pub-sub），如果你的业务要求"操作 A 必须在 B 之前完成且立刻可见"，用 workflow（Pattern 1/2/3）而不是 agent。
- **prototype 阶段**：Anthropic 建议先用最强模型把单 agent 跑通，再决定要不要拆。

## 15.9 与其他模式的关系

- **Pattern 7 Multi-Agent Collaboration**：A2A 是它的具体通信层。Multi-Agent 是"为什么要多 agent"，A2A 是"它们怎么说话"。
- **Pattern 10 MCP**：A2A 与 MCP 是对偶 — 一个 agent ↔ agent，一个 agent ↔ tool。两者完全可以叠加：A2A 调用的 sub-agent 内部用 MCP 接外部服务。
- **Pattern 8 Memory Management**：每次 handoff 都涉及 state transfer，传什么、压缩多少，是 Memory 与 A2A 的交叉。A2 的 "sub-agent 返回 1-2k 摘要"是这两个 pattern 的共同实践。
- **Pattern 16 Resource-Aware Optimization**：A2A 引入的 agent 数 × 模型成本 × token 流量直接进 resource 账本。LangGraph F2 的 pattern-level cost 表格里，"Subagents: 4 calls; Handoffs: 3 calls" 就是 A2A 拓扑选型的成本信号。
- **Pattern 19 Evaluation**：多 agent 的 trace 比单 agent 复杂数倍 — A2A 落地必须配齐分布式 tracing，否则线上 bug 无法复现。
- **Pattern 18 Guardrails**：每个 handoff 边界是天然的 guardrail 插入点 — 例如 Triage → Billing 之间加 PII filter。

A2A 是高级模式的入口。当你的系统超过 3 个 agent，就会发现 Resource、Memory、Evaluation、Guardrails 都需要重新设计 — A2A 是这些挑战的放大器。

---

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

---

# Ch.17 推理技术

## 17.1 定义

Reasoning Techniques 是一类**让 LLM 把中间推理过程显式化**的 prompting 与结构化技术。它的核心论点不是"模型更聪明"，而是"显式的中间步骤让我们能 evaluate、verify、回滚、组合"。

Lilian Weng [L1] 给的描述抓住要点：

> "CoT transforms big tasks into multiple manageable tasks and shed lights into an interpretation of the model's thinking process." [L1]

Anthropic A3 在 evaluation agent 的语境下再次确认这一原则：

> "Instructing agents to output [reasoning + feedback blocks] before tool calls may increase LLMs' effective intelligence by triggering chain-of-thought (CoT) behaviors." [A3]

显式 reasoning 解锁两件事：(1) **inspection** — 你能读 trace 找出错在哪；(2) **search / refinement** — 中间状态可以被打分、剪枝、修改、重试。所有 advanced reasoning 技术（Self-Consistency、ToT、Self-Refine、ReAct）都建立在这两件事之上。

注意 Reasoning Techniques 不是 Planning（Pattern 6）的替代。Planning 关注"任务怎么分解为子任务"，Reasoning 关注"每一步怎么推理"。Plan-and-Solve [R3] 把两者粘在一起，但概念上仍然是两层。

## 17.2 动机

为什么要把 reasoning 显式化？三个理由：

**1. 准确率**：CoT 在 GSM8K 等 multi-hop 任务上比 direct answer 高 20-30pp。ToT 在 Game of 24 上达到 74% vs CoT 4% [R4] — 18× 提升。这些数字告诉我们 reasoning chain 是真有用，不是 placebo。

**2. 可调试**：当 agent 答错，没有 reasoning trace 你只看到"错误结果"。有 trace 你能定位是"事实错"还是"推理错"还是"工具调错" — 这是 production agent 必备的可观测性。

**3. 可组合**：reasoning 步骤暴露后，可以接 verifier、可以并行采样取多数票、可以走树搜索。CoT 是基石，其他模式都是它的扩展。

## 17.3 结构：reasoning 谱系

下面这张图把 5 篇核心论文 [L1, R1, R3, R4, R6] 与 A3 的实践统一在同一张图上：

```
                       ┌───────────────────┐
                       │  Direct answer    │   零思考，最快最便宜
                       └─────────┬─────────┘
                                 │ 加 "let's think step by step"
                                 ▼
                       ┌───────────────────┐
                       │  Chain of Thought │   CoT (Wei 2022)
                       │       (CoT)       │   多步骤可读 reasoning
                       └─────────┬─────────┘
                                 │
            ┌────────────────────┼────────────────────┬────────────────────┐
            │                    │                    │                    │
            ▼                    ▼                    ▼                    ▼
   ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
   │ Self-        │    │  ReAct       │    │ Tree of      │    │ Plan-and-    │
   │ Consistency  │    │              │    │ Thoughts     │    │ Solve (PS+)  │
   │ (Wang 2022)  │    │ (Yao 2022)   │    │ (Yao 2023)   │    │ (Wang 2023)  │
   │              │    │              │    │              │    │              │
   │ 多采样 + 投票 │    │ CoT ⊕ 行动   │    │ 树搜索 +     │    │ 零样本 plan  │
   │              │    │ 观察循环      │    │ 状态评估     │    │ + execute    │
   └──────┬───────┘    └──────┬───────┘    └──────┬───────┘    └──────────────┘
          │                    │                    │
          └────────────────────┼────────────────────┘
                               │                    │
                               ▼                    ▼
                      ┌───────────────────┐   ┌──────────────┐
                      │ ToT + CoT-SC      │   │ Self-Refine  │
                      │ (combine search   │   │ (Madaan 2023)│
                      │  with voting)     │   │              │
                      │                   │   │ 后置修订循环 │
                      │ HotpotQA 35.1 EM  │   └──────────────┘
                      │ (best combo) [R1] │
                      └───────────────────┘
```

每个分支的核心区分：

- **CoT**：单条 reasoning chain，左到右生成。基线。
- **Self-Consistency**：同一个 prompt 采样 N 次，取 majority vote。L1 在 [L1] 中称之为 voting over CoT samples。
- **ReAct** [R1]：Thought / Action / Observation 三段循环交错，每个 action 产生 observation 喂回推理。是当代 agent loop 的祖先。
- **ToT** [R4]：每步生成 k 个候选 thought，用 evaluator 打分，beam search 保留 top-b。
- **Plan-and-Solve** [R3]：零样本 trigger，第一段生成 plan，第二段执行 plan。
- **Self-Refine** [R6]：generator → feedback → refiner，同一 LLM 三角色循环，直到稳定。

## 17.4 核心论文数据点

把 reasoning 谱系上的关键数字摆在一起，看清各技术的实际表现：

**CoT 基线** [L1, Wei 2022]
- GSM8K：540B PaLM Zero-shot 17.9% → Zero-shot-CoT 56.4%，提升 38.5pp。

**Plan-and-Solve** [R3]
- GSM8K：**59.3% (PS+) vs 56.4% (Zero-shot-CoT)**，+2.9pp。
- SVAMP：75.7% (PS+) vs 69.9% (Zero-shot-CoT)，+5.8pp。
- 关键发现：在 100 个采样中，90 个真的生成了显式 plan — 说明 plan 能力是 latent 的，只需触发。

**Tree of Thoughts** [R4]
- **Game of 24：ToT (b=5) 74% vs CoT 4.0% vs IO 7.3% vs CoT-SC (k=100) 9.0%。约 18× 提升。**
- Game of 24：即使 b=1（greedy）也有 45%。
- 5×5 Mini Crosswords：ToT word-level 60% vs CoT 15.6%。
- 代价：a 74%-success ToT run 在 Game of 24 上每个 task 访问几十到 ~100 个 node — 比 CoT 多一两个数量级的 API call [R4]。

**ReAct** [R1]
- ALFWorld：ReAct 71% (best-of-6) vs Act-only 45%。
- WebShop：ReAct 40.0% vs IL+RL 28.7%。
- **HotpotQA：ReAct 27.4 vs CoT 29.4 EM；CoT-SC → ReAct 组合 35.1 EM**（个体最优）。
- 关键发现：ReAct 把 CoT 的 hallucination 比例从 56% 压到 0%，但换来 23% "non-informative search" 与 47% "reasoning loop" 的新失败模式。

**Self-Refine** [R6]
- 平均 7 任务 +20pp。
- GPT-4 Dialogue Response：25.4% → **74.6%** (+49.2pp)。
- GPT-4 Constrained Generation：15% → 45% (+30pp)。
- **GPT-4 Math (GSM8K)：+0.2pp** — self-evaluation 在数学上几乎失效。

最后一条数字（math +0.2pp）是 reasoning 技术最重要的反例：**当模型不能可靠判断自己对错时，refinement 是 no-op 或有害**。

## 17.5 何时选哪种 — 决策树

```
任务 ⟶
  ├─ 简单分类 / 单跳查询？
  │     └─ Direct answer 就够（不要折腾）
  │
  ├─ 多步算术 / 多跳事实推理？
  │     ├─ token 预算紧 → CoT
  │     └─ 高 ambiguity → CoT + Self-Consistency (k=5-40)
  │
  ├─ 需要外部信息 / 需要执行 action？
  │     └─ ReAct（Thought-Action-Observation）
  │
  ├─ 任务可分解为离散 thought 节点 + 有 evaluator？
  │     ├─ 组合优化 / 拼图 / 数学 → ToT (BFS, b=5)
  │     └─ 长 horizon 规划 → Plan-and-Solve（先 plan 再 execute）
  │
  ├─ 开放性生成 (code / writing) + 能 critique 自己？
  │     └─ Self-Refine（迭代 4 轮通常够）
  │
  └─ 多种都符合？
        └─ 用 ReAct + CoT-SC 组合（R1 给出的 HotpotQA 最优）
```

简短经验法则：

- **CoT 是默认值**。任何 multi-step 任务都先加 "think step by step"。
- **Self-Consistency 用在准确率敏感且预算允许**：5 次采样 + majority vote 通常吃下大部分 CoT 抖动。
- **ToT 仅用在小问题上**：node 数 × LLM 单价 = 总成本。Game of 24 一个 task ~100 个 LLM call，Sonnet 大概 $0.30 — 24 题 $7。
- **ReAct 用在需要 grounding 的任务**：需要查 Wikipedia、调 API、操作 environment。
- **Self-Refine 在 closed-form 答案上慎用**：数学、逻辑这类有客观正误的问题，self-eval 经常 rubber-stamp。

## 17.6 示例：ToT BFS 实现

```python
from dataclasses import dataclass

@dataclass
class State:
    """A path of thoughts so far."""
    thoughts: list[str]
    score: float = 0.0

def propose(state: State, k: int) -> list[str]:
    """Generate k candidate next thoughts from current state."""
    prompt = format_propose_prompt(state.thoughts, k)
    return llm.batch_generate(prompt, n=k)  # k 个独立 candidate

def evaluate(state: State) -> float:
    """Score a state via LLM judge (sure/maybe/impossible → 1.0/0.5/0.0)."""
    prompt = format_value_prompt(state.thoughts)
    # 投票：3 次采样，取平均
    votes = [llm.classify(prompt) for _ in range(3)]
    return sum(VALUE_MAP[v] for v in votes) / len(votes)

def tot_bfs(task: str, T: int = 3, b: int = 5, k: int = 5) -> State:
    """ToT BFS: T steps, beam width b, k candidates per step."""
    states = [State(thoughts=[task])]

    for step in range(T):
        # 1. Expand: 对每个保留的 state 生成 k 个 candidate
        candidates = [
            State(thoughts=s.thoughts + [t])
            for s in states
            for t in propose(s, k)
        ]

        # 2. Evaluate: 给每个 candidate 打分
        for c in candidates:
            c.score = evaluate(c)

        # 3. Prune: 保留 top-b
        states = sorted(candidates, key=lambda s: s.score, reverse=True)[:b]

        # 早停：所有保留状态都达到目标
        if any(s.score >= TERMINAL_THRESHOLD for s in states):
            break

    return max(states, key=lambda s: s.score)


# 用法
best = tot_bfs(
    task="Reach 24 using these numbers: 4 9 10 13",
    T=3,    # 最多 3 步推理
    b=5,    # beam width
    k=5,    # 每步 5 个 candidate
)
print("Best path:", best.thoughts)
print("Score:", best.score)
```

成本核算：每个 step 调 LLM 次数 = b × k （expand） + b × k × 3（evaluate vote）= 20 × k。T=3, k=5 时约 300 次 LLM call — 这就是 ToT 在 R4 论文里跑 Game of 24 单题 ~100 节点的来源。Sonnet 4 单价下，一个 task 约 $0.30；CoT 单 task 约 $0.003。**100× 成本换 18× 准确率提升**，只在准确率确实关键时才划算。

## 17.7 框架对比

| 框架 | Reasoning 原语 | 落地形态 |
|---|---|---|
| LangGraph | `create_react_agent` | Prebuilt ReAct agent；structured output 用 `with_structured_output(Schema)` 限制 reasoning 形状 |
| AutoGen | message scratchpad | reasoning state 作为消息 field：`{'code_writing_scratchpad': 'Thoughts: ...'}` |
| CrewAI | `Agent.role / goal / backstory` | 靠 prompt 工程触发；没有显式 ReAct/CoT 原语 |
| Google ADK | multi-agent 架构 | Generator / Critic / Refiner 三 agent 放进 `LoopAgent(max_iterations=3)`，把 reasoning 实现成结构 |

要点 [D Pattern 17]：

- **LangGraph 把 ReAct 当作 prebuilt** — `create_react_agent` 一行 API，最低门槛。
- **AutoGen 把 reasoning 放在 message schema** 里 — scratchpad 显式可见，所有 agent 都能看到对方在想什么。这种 transparency 在 multi-agent 协作中是优势。
- **CrewAI 不显式管 reasoning** — 你写 `backstory="You think step by step before acting"`，模型就 CoT 了。无原语，但写起来快。
- **ADK 把 reasoning 编译成多 agent 拓扑** — Generator-Critic-Refiner 实际就是 Self-Refine 的 multi-agent 化。LoopAgent 的 `max_iterations` 给硬性 cap。

四家都没有原生 ToT — 因为 ToT 需要的"thought evaluator + tree search"超出了 message graph 的标准抽象。要做 ToT 都得自己写循环（如 17.6 的示例代码）。

## 17.8 坑

**1. CoT 让模型 reason 了，但你信了它的 reasoning（hallucinated reasoning trap）。** 模型可能 produce 一段听起来合理的 reasoning chain，最终答案对，但 reasoning 是事后编的（post-hoc rationalization）。或更糟：reasoning 全错但答案侥幸对。规则：**reasoning trace 是辅助调试的，不是 ground truth**。永远要有独立的 verifier 检查最终结果。

**2. ToT 在小问题上滥用 → 100× cost 换不到收益。** ToT 对应"thought space 大 + 中间状态可 evaluate"的问题。简单算术、单跳查询用 ToT 就是 over-engineering。论文 [R4] 自己写："Most useful only on tasks with clear decomposable thought units and a checkable evaluator."

**3. Self-Refine 在数学 / 逻辑题上 +0.2pp（self-eval blindness）** [R6]。
ChatGPT 在 94% 的 math feedback 里说 "everything looks good"。模型对自己 reasoning 的盲点正是它的失败点 — refinement 修不动盲点。补救：接外部 verifier（执行 code、跑 test、查 calculator）。

**4. ReAct 长 trajectory 超出 context window** [R1]。复杂任务跑到 50+ 步时 Thought-Action-Observation 累积超过 32k token。ReAct 原文承认这是公开 limitation。补救：(a) 把 observation 摘要；(b) 用 Reflexion 风格把 trial 压成 1-2 句反思；(c) 切到 sub-agent 隔离 context。

**5. 选了高级 reasoning 但没装 verifier。** ToT 有了 evaluator 但没 ground-truth check，Self-Refine 有了 critic 但没 unit test — 都是在自欺欺人。规则：reasoning quality 永远需要外部 verifier 锚定，否则 advanced reasoning 反而比 CoT 更危险（因为它给你"我深思熟虑过了"的虚假信心）。

**6. Self-Consistency 的 k 设过小。** k=3 几乎只能解决最显眼的抖动；论文常用 k=20-40。但 k 越大成本线性涨。规则：先用 eval 找出 k 的拐点，多数任务 k=5-10 已经吃下 80% 收益。

**7. 把 CoT 当 silver bullet。** GSM8K 上 CoT 涨 30pp，但常识推理 (CSQA) 上 PS+ 仍输 Manual-CoT 6pp [R3]。每个任务都要自己 eval，不能假设 "CoT 一定有效"。

**8. ReAct 的 repetitive loop 失败模式。** 模型反复生成同一个 Thought-Action 对，永远走不出来。R1 原文 47% 的失败属于这类。补救：(a) detect repetition 后强制变换 prompt；(b) Reflexion 风格的 verbal critique 帮忙跳出 local minima。

## 17.9 何时不该用

- **简单分类 / 一次性查询**：直接答即可。CoT 也是有 token 成本的，简单 task 上是浪费。
- **Token 预算极紧的场景**：reasoning 是 token 黑洞，每多一步推理就多消耗 200-500 token。当你的 task 单价 < $0.001，CoT 都可能贵。
- **追求最低 latency 的 streaming UI**：先吐 token 再思考的体验，reasoning 强制延后首字 — 这种场景宁可用更强的模型 direct answer。
- **任务没有 ground-truth verifier**：上文坑 #5 的反例。advanced reasoning 在没有 verifier 的开放域生成上有诱骗作用。
- **模型本身已经 RL-tuned reasoning**（如 o1, DeepSeek-R1）：模型自带 reasoning，外面再套 CoT prompt 反而干扰。

## 17.10 与其他模式的关系

- **Pattern 4 Reflection**：Reasoning 是 Reflection 的基础 — critic 也要先 reason 才能 critique。Reflexion [R2] 是 Reflection + ReAct 的组合。
- **Pattern 6 Planning**：高度重叠。Plan-and-Solve 既是 reasoning 也是 planning。Plan 是把任务**分**解；reasoning 是**走**每一步。
- **Pattern 21 Exploration & Discovery**：ToT 同时是 Reasoning 与 Exploration 的实现 — tree search 本质是 reasoning-time exploration。
- **Pattern 19 Evaluation**：advanced reasoning 必须配 verifier，verifier 就是 evaluation。Reasoning quality 与 evaluation quality 互相依赖。
- **Pattern 5 Tool Use**：ReAct 是 Reasoning + Tool Use 的融合。当代 agent loop（Claude tool use、OpenAI Assistants）都是 ReAct 的工业化。
- **Pattern 16 Resource-Aware Optimization**：reasoning 是 token 大户，必须进资源核算。ToT 与 CoT 单步成本差 100×。
- **Pattern 8 Memory Management**：长 reasoning trace 是 context bloat 的主因之一 — 与 compaction、structured notes 共生。

学术界把 reasoning 单独立为一个研究方向，但工程上它从未孤立 — 它总是与 evaluation、tool use、planning、memory 拧成一股。本章的核心建议是：**先看你的 verifier 多强、context budget 多紧、任务可分解性多高，再决定走哪种 reasoning**。不要因为 ToT 论文好看就把它塞进客服 bot — 那只会让 bot 慢 100× 而准确率不动。

---

# Ch.20 优先级

## 20.1 定义

Prioritization 是一组**"先做什么、留下什么、丢弃什么"**的决策机制。它在 agent 系统里出现在两个完全不同的层级：

1. **Inter-task prioritization** — 多请求 / 多 goal 之间排序：先处理 urgent ticket 还是先处理高价值 ticket？
2. **Intra-context prioritization** — context window 内哪些 token 留下、哪些丢：compaction 时保留架构决策还是 raw tool output？

把这两层放在一章是因为它们解决的是同一个问题 — **在资源有限时，什么先**。第一层是经典调度理论（OS / 数据库领域成熟），第二层是 LLM agent 引入的新问题。Anthropic A2 [A2] 给的核心 framing 同时覆盖两层：

> "Find the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome." [A2]

AutoGPT 的 system prompt 里有一句早期 prioritization 智慧 [L1]：

> "Every command has a cost, so be smart and efficient. Aim to complete tasks in the least number of steps." [L1, AutoGPT prompt]

**4 大框架（LangGraph / AutoGen / CrewAI / Google ADK）都没有 Prioritization 的 first-class primitive** [D Pattern 20]。这是 4 个框架共同的留白，需要应用层自己实现。Prioritization 是个"软模式" — 必要、普遍、但没有标准 API。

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

---

# Ch.21 探索与发现

## 21.1 定义

Exploration and Discovery 是一组**让 agent 主动发现环境中未知结构**的机制 — 多分支推理、文件系统导航、开放式技能积累。它与 Pattern 17 Reasoning 共享 ToT 这条边，与 Pattern 8 Memory 共享 progressive disclosure 这条边，与 Pattern 9 Learning 共享 lifelong skill 这条边。但 Exploration 本身有独立的关注点：**explore-exploit tradeoff** 与 **risky exploration 的 sandboxing**。

Anthropic A2 [A2] 给的核心 framing：

> "Agents can assemble understanding layer by layer, maintaining only what's necessary in working memory and leveraging note-taking strategies for additional persistence." [A2]

NVIDIA Voyager 论文 [R10] 给的另一面，是 lifelong open-ended exploration：

> "My ultimate goal is to discover as many diverse things as possible... The next task should not be too hard since I may not have the necessary resources or have learned enough skills to complete it yet." [R10, curriculum prompt]

把这两条放一起，Exploration 的设计目标就清楚了：(1) 在有限资源内发现尽可能多的新结构；(2) 把发现的内容沉淀成可复用的资产；(3) 避免无止境探索。

## 21.2 动机

为什么 agent 需要主动 explore？三类场景：

**1. 任务空间不闭合**：codebase migration agent 事先不知道有哪些文件、哪些依赖、哪些 deprecated API。必须边做边发现。

**2. 环境状态不可预知**：Voyager 在 Minecraft 里探索新生物群系，每次游戏开局世界都不同。预先编码所有路径不可行。

**3. 需要持续发现新技能**：lifelong learning agent 的目的就是不断扩展能力 — 探索是核心机制而非边缘行为。

不需要 exploration 的反例：

- 任务空间明确闭合（FAQ 答疑 — 答案就在 KB 里）
- 高风险生产关键路径（一次失败成本不可接受）
- 性能优化期（已经知道流程，只是要跑快）

## 21.3 结构：三层 exploration

```
┌──────────────────────────────────────────────────────────┐
│  Layer 1: Reasoning-time exploration                     │
│  ─────────────────────────────────                       │
│  ToT 树搜索 / Self-Consistency 多采样                    │
│  范围：单次 inference 内                                  │
│  代价：100× LLM call                                     │
│  example: ToT b=5 在 Game of 24 上 74% vs CoT 4% [R4]   │
├──────────────────────────────────────────────────────────┤
│  Layer 2: Filesystem / environment exploration           │
│  ────────────────────────────────────                    │
│  ls / grep / cat 探索结构，文件名/路径/时间戳本身是元数据   │
│  范围：单次 session 内                                    │
│  代价：少量 tool round-trip                              │
│  example: A2 progressive disclosure [A2]                 │
├──────────────────────────────────────────────────────────┤
│  Layer 3: Lifelong skill exploration                     │
│  ────────────────────────────                            │
│  Auto-curriculum 提"略难但可达"任务 → 解出后 promote 为   │
│  skill → 复合使用                                         │
│  范围：跨 session、跨 environment                         │
│  代价：长时间 cumulative cost                            │
│  example: R10 Voyager 63 items in 160 iter, 3.3× 基线   │
└──────────────────────────────────────────────────────────┘
```

### 21.3.1 Layer 1 — Reasoning-time exploration

在单次 inference 内探索多条思路。

- **ToT** [R4]：tree search over thoughts，每步 expand k 个候选 + evaluator 打分 + 保留 top-b。详见 Ch.17。
- **Self-Consistency**：同一 prompt 采样 N 次，取 majority vote — 探索的是"模型分布"。
- **Multiple worker pools (Mixture of Agents)** [F3]：多个 worker 同时跑同一个 task，aggregator 综合。

特征：所有 exploration 都发生在一次用户请求内，结果作为最终答案返回。成本是 LLM call 量爆炸。

### 21.3.2 Layer 2 — Filesystem / environment exploration

A2 [A2] 的 progressive disclosure 思想：

> "Letting agents navigate and retrieve data autonomously also enables progressive disclosure — in other words, allows agents to incrementally discover relevant context through exploration. Each interaction yields context that informs the next decision: file sizes suggest complexity; naming conventions hint at purpose; timestamps can be a proxy for relevance." [A2]

Claude Code 是 layer 2 的典型实现：

- 用户问 "这个 bug 在哪"，Claude 不是把整个 codebase 塞进 context。
- 它先 `ls` 看目录结构 → `grep` 关键字段 → `cat` 几个关键文件 → 形成假设 → 继续 grep 验证。
- 每一步只把"相关 5%"加载进 context，attention budget 始终轻盈。

A5 Agent Skills [A5] 的三级懒加载是同一思想的扩展 — skill 的元数据预加载，详细内容按需 cat。

特征：环境（filesystem、API、数据库）就是 exploration 空间，metadata（文件名、路径、size、timestamp）就是导航信号。

### 21.3.3 Layer 3 — Lifelong skill exploration

R10 Voyager [R10] 是这一层的代表作。三个核心组件：

```
┌─────────────────────────────────────────────────────────────┐
│            AUTOMATIC CURRICULUM (GPT-4)                     │
│  inputs: state, inventory, biome, time, prior tasks         │
│  output: next task ("Craft 1 stone pickaxe")                │
└──────────────────┬──────────────────────────────────────────┘
                   │ task
                   ▼
┌──────────────────────────────────────────────────────────┐
│  ITERATIVE PROMPTING (GPT-4 + critic GPT-4)              │
│  generate code → execute in sandbox → env fb + err →     │
│  self-verification → success | critique → refine prompt  │
└─────────────┬────────────────────────────────────────────┘
              │ on success
              ▼
┌──────────────────────────────────────────────────────────┐
│  SKILL LIBRARY (vector DB)                               │
│  add: key = embed(description), value = JS function      │
│  retrieve: top-5 nearest skills inlined into next prompt │
└──────────────────────────────────────────────────────────┘
```

特征：跨 session 的能力积累，每个 skill 是 portable 的代码资产。

## 21.4 Voyager 的核心数据

把 [R10] 关键数字摆出来，量化"lifelong exploration"的实际效果：

- **63 unique items in 160 iterations，3.3× 基线**（vs AutoGPT / ReAct / Reflexion）[R10 Figure 7]。
- **Tech tree 解锁速度（vs AutoGPT）**：
  | Tool | AutoGPT | Voyager | 加速 |
  |---|---|---|---|
  | Wooden | 92 iter (3/3) | **6 ± 2 iter (3/3)** | 15.3× |
  | Stone | 94 iter (3/3) | **11 ± 2 iter (3/3)** | 8.5× |
  | Iron | 135 iter (3/3) | **21 ± 7 iter (3/3)** | 6.4× |
  | Diamond | N/A (0/3) | **102 iter (1/3)** | 唯一达成 |

- **Zero-shot 泛化到新世界**：4 个 novel task（Diamond Pickaxe、Golden Sword、Lava Bucket、Compass）— **Voyager 4/4，AutoGPT 0/4** [R10 Table 2]。
- **可迁移性**：**Voyager 的 skill library 灌给 AutoGPT 也能让 AutoGPT 解锁更多任务** — 证明这个 library 是 plug-and-play 资产，不是 Voyager 私有的 [R10 Section 3.3]。
- **Ablations**：
  - 去掉 automatic curriculum → item count **-93%**
  - 去掉 skill library → 后期完全无新进展（无 compounding）
  - 去掉 self-verification → item count **-73%**（最关键的反馈类型）
  - GPT-3.5 替换 GPT-4 → **5.7× 少 items**（强模型不可替代）

最后一条 ablation 也是 Voyager 的诚实坦白：lifelong exploration **强依赖强基础模型**。

最值钱的发现是**可迁移性**这一条。它的含义是：skill library 不是 model-specific 的隐藏知识，而是 codified 的、可被任何 agent 复用的代码资产。换言之，**exploration 的产物可以脱离生成它的 agent 单独传播**。这是 A5 Agent Skills 与 Voyager skill library 的共同终点。

## 21.5 Explore-exploit tradeoff

无止境 explore = 永远不收敛。永远 exploit = 永远不进步。Agent 系统必须显式处理这个 tradeoff。

**Information-gain heuristic** 决定何时 explore：

- 当前 task 的 expected reward < threshold → 优先 explore 新 skill 而非 exploit 老 skill
- 老 skill 失败率上升 → 触发新 skill 探索

**Sandbox risky exploration**：

- A4 [A4] 的 code execution with MCP 强调 sandbox 隔离 — exploration 阶段产生的 code 跑在 isolated environment 里，失败不污染生产。
- Voyager 在 Minecraft 沙盒里跑 — 失败就 reset，没有真实代价。
- 真实 production agent 跑 db migration 时，必须先在 dry-run / staging 跑过 exploration 阶段。

**Log trajectories for offline learning**：

- 探索的轨迹本身是宝贵的训练 / debug 数据。
- 即使本次任务失败，trajectory 也能告诉你"哪里探索得不够""哪里浪费了 token"。
- Voyager 的 skill library 本质就是 successful trajectory 的精炼版。

## 21.6 示例：auto curriculum + explore_then_exploit_loop

```python
from dataclasses import dataclass
from typing import Optional
import json

@dataclass
class Skill:
    description: str          # "Craft a stone pickaxe given 3 cobble..."
    code: str                 # 可执行代码
    embedding: list[float]    # = embed(description)

@dataclass
class Task:
    description: str          # "Craft 1 stone pickaxe"
    difficulty: str           # "easy" / "medium" / "hard"


def auto_curriculum(
    state: dict,
    completed_tasks: list[str],
    failed_tasks: list[str],
) -> Task:
    """Propose next task: slightly harder than current, not impossibly hard."""
    prompt = f"""
You are proposing the next task for an exploring agent.

Goal: discover as many diverse capabilities as possible.

Constraint: the next task should be slightly harder than what the agent
has just done, but not so hard that the agent doesn't have the necessary
resources or skills to complete it yet.

Current state: {json.dumps(state)}
Recently completed: {completed_tasks[-10:]}
Recently failed: {failed_tasks[-10:]}

Propose ONE next task. Respond as JSON:
{{"description": "...", "difficulty": "easy|medium|hard"}}
"""
    return Task(**llm.generate_json(prompt, schema=Task))


def explore_then_exploit_loop(
    env,
    max_iterations: int = 200,
    attempts_per_task: int = 4,
):
    """Voyager-style lifelong exploration."""
    skill_lib: VectorDB[Skill] = VectorDB()
    completed, failed = [], []

    for it in range(max_iterations):
        state = env.observe()
        task = auto_curriculum(state, completed, failed)

        # 探索阶段：尝试解决新任务，复用既有 skill
        retrieved = skill_lib.search(embed(task.description), k=5)

        success = False
        for attempt in range(attempts_per_task):
            code = llm.generate_code(
                task=task,
                state=state,
                retrieved_skills=retrieved,
                prev_attempt=(code if attempt > 0 else None),
                env_feedback=(last_fb if attempt > 0 else None),
                critique=(last_critique if attempt > 0 else None),
            )

            # 关键：在 sandbox 里跑，失败不影响真实 env
            last_fb, last_err = run_in_sandbox(code, env)
            success, last_critique = self_verify(task, env.observe())

            if success:
                # Exploit：把成功的代码沉淀为可复用 skill
                desc = llm.describe(code)
                skill_lib.add(Skill(desc, code, embed(desc)))
                completed.append(task.description)
                log_trajectory(task, code, status="success", attempts=attempt + 1)
                break
        else:
            failed.append(task.description)
            log_trajectory(task, code, status="failed", attempts=attempts_per_task)

        # 预算检查：定期评估是否该停止 explore
        if cumulative_cost() > BUDGET_LIMIT:
            print(f"Budget hit at iteration {it}")
            break

    return skill_lib
```

设计要点：

1. **curriculum 必须给 "slightly harder" 约束** — Voyager 原文反复强调，不约束会陷入"重复已知"或"挑战不可能"两个极端。
2. **retrieved skill 上限 k=5** — 太多会让 prompt 爆，太少 lose composition。
3. **attempts_per_task = 4** 是 Voyager 论文用的值，再多收益边际递减。
4. **sandbox 不是装饰** — Voyager 在 Mineflayer 里跑，失败可以 reset；真实 production 必须有等价隔离。
5. **log_trajectory 落盘** — 即使任务失败，trajectory 也能用于事后分析与 retraining。

## 21.7 框架对比

| 框架 | Exploration 原语 | 最接近的现成 pattern |
|---|---|---|
| LangGraph | 无 | parallelization 跑多 variant + aggregator |
| AutoGen | 无 | Mixture of Agents（多 layer worker pool 产出多样性） |
| CrewAI | 无 | 定义多个 role 不同的 agent 并 aggregate |
| Google ADK | 无 | `ParallelAgent` with diverse sub-agents instructions |

[D Pattern 21] 的关键观察：

- **4 家都没有 first-class primitive**。Exploration 是 4 个框架共同的留白。
- **AutoGen Mixture of Agents** 是最显式的 exploration 架构 — 多 worker pool 分层产出多样化输出，aggregator 综合。这种结构天然适合"多 variant 探索"。
- **ADK ParallelAgent** 用 diverse sibling 实现并行 exploration — 例如同时跑 security_scanner、style_checker、complexity_analyzer，并行产生 diverse 视角。
- **LangGraph 的 parallelization** + 自定义 aggregator 也能搭出 exploration，但要自己写循环与 evaluator。
- **CrewAI** 最 painful — 它的 sequential / hierarchical 模式本质都是确定性 flow，与 open-ended exploration 哲学冲突。

要做 layer 3 lifelong exploration（Voyager 式），4 个框架都要自己实现 curriculum loop + skill library + retrieval — 没有一家提供。

## 21.8 坑

**1. 无止境探索没预算 → 烧钱。** Voyager 一次 160 iteration run 用 GPT-4 大概是 $50-100 量级。production 跑这种 loop 没有预算闸会一夜烧光预算。规则：每 N iteration 强制 check budget，超阈值就停。

**2. 没 sandbox 就让 exploration 触碰生产环境。** Voyager 跑 Minecraft 当然不怕，但你跑生产数据库 migration agent 时如果"探索"模式直接修改 prod table，第一次失败就是 RCA 事故。规则：exploration 阶段一律 dry-run / staging / sandbox，确认无副作用后再 promote 到 production。

**3. "Explore everything" 等价于 "exploit nothing"，永远不收敛。** Voyager 之所以有效，是因为 explore 后立刻 promote 成 skill，然后在新 task 里 exploit。纯 explore 没有 skill consolidation，等于在原地打转。

**4. 没 log trajectories → 探索完了学不到东西。** 探索的 ROI 大部分在 trajectory 数据里 — 即使本次 task 失败，trajectory 告诉你"哪条路走不通"也是收益。不 log = 探索成本沉没。

**5. Skill library 增长无管理。** 跑 1000 iteration 后 library 里有 800 个 skill，其中 30% 是 duplicate、20% 是 outdated（API 升级后失效）、10% 是 noise。检索时召回一堆垃圾。规则：定期 dedup + 失败率高的 skill 标记 deprecated。

**6. Auto-curriculum 没"略难"约束 → 永远提简单任务。** LLM 默认有"安全偏好" — 会反复提"chop 1 wood" 这种已经会的任务。Voyager 的 prompt 显式要求 "slightly harder than what has been done"。这一句不能省。

**7. Self-verification 当 ground truth。** Voyager ablation 里 self-verification 是最关键的反馈类型，但论文也承认 self-verifier 有时 miss（如 spider string 信号）。规则：能用 env-level ground truth（unit test、env state diff）就不要全靠 self-verify。

**8. Layer 1 exploration（ToT）和 Layer 3（skill library）混淆。** 两者完全不同 — ToT 在单 inference 内 explore，下次 inference 又从零开始；skill library 是跨 inference 的资产积累。架构上要清楚分开。

## 21.9 何时不该用

- **任务空间明确闭合**：FAQ 答疑、固定流程 workflow 不需要 exploration。
- **不能承担实验失败成本**：生产关键路径，每次失败有真金白银损失，不要让 agent 探索。
- **没有 sandbox 隔离能力**：在真实环境上跑 exploration 是高风险。
- **基础模型不够强**：Voyager ablation 显示 GPT-3.5 vs GPT-4 是 5.7× 差距 — 弱模型的 exploration 大概率出垃圾 skill。
- **预算极紧**：layer 1 ToT 一次 100× LLM call、layer 3 Voyager 一次 run 几十美元 — 没有预算就不要启动。
- **deterministic 需求**：合规、审计场景必须 reproducible，exploration 的本质是 stochastic，与 reproducibility 冲突。

## 21.10 与其他模式的关系

- **Pattern 17 Reasoning Techniques**：ToT 同属 reasoning 与 exploration — layer 1 的实现。
- **Pattern 8 Memory Management + Pattern 14 RAG**：A2 progressive disclosure 是 Memory 的实现路径，也是 layer 2 的形态。Skill library 的 vector retrieval 是 RAG 的特例。
- **Pattern 9 Learning and Adaptation**：Voyager 是 Learning 的最经典实例 — lifelong exploration 产生 skill 就是 learning。
- **Pattern 5 Tool Use**：Voyager skill 本质是动态生成的 tool。A5 Agent Skills 把这个思想标准化。
- **Pattern 19 Evaluation**：exploration trajectories 是 evaluation 数据的源头 — 没有 trajectory log，就没有数据训 verifier。
- **Pattern 16 Resource-Aware Optimization**：exploration 是 token 黑洞，必须进资源核算。Voyager 一次 run $50-100 是入门门槛。
- **Pattern 18 Guardrails**：exploration 接触 risky action 时必须配 guardrails — sandbox + dry-run + action approval。
- **Pattern 21 ↔ Pattern 10 MCP**：A4 code execution with MCP 既是 resource optimization 也是 exploration enabler — sandbox 让 agent 敢于尝试。

Exploration 是 advanced agent 的最高级形态。它在 4 大框架都是留白，意味着今天落地全靠应用层自己拼。最好的入门路径是：先看懂 Voyager 这一篇 [R10]，理解三个组件（curriculum / skill library / iterative prompting）的内在逻辑，再决定要不要在自己的系统里复刻。多数应用其实只需要 layer 2（progressive disclosure），不需要 layer 3（lifelong skill）— 不要被 Voyager 的酷炫吸引而 over-engineer。

---


