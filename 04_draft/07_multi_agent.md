# Ch.7 Multi-Agent Collaboration 多 Agent 协作

> "More agents can provide intuitive separation of concepts, but can introduce additional complexity and overhead, so often a single agent with tools is sufficient." — OpenAI [A/O1]

> "Maximize a single agent's capabilities first." — OpenAI [A/O1]

## 7.1 定义

**Multi-Agent Collaboration** 是指多个具备不同角色、不同 prompt、不同 tool 集（甚至不同模型）的 agent 协作完成一个共享目标。协调机制分两大拓扑：

1. **Manager pattern**（中心化）：一个 orchestrator 把任务委派给 specialist agents，回收结果，最后 synthesize。Specialists 互相不直接通信。
2. **Decentralized pattern**（去中心化 / swarm）：agents 互为 peer，通过 handoff（一次性转移控制 + state）或 pub-sub 互相调用。无中心 orchestrator。

这两种拓扑在 7.3 节展开。

**别名映射：**

- **Multi-agent / Multi-AI**（学术界、CrewAI）
- **Agent Teams**（Anthropic 部分文档）
- **Sub-agents**（Anthropic [A/A2]，特指 manager pattern 里的 worker）
- **Handoffs**（OpenAI [A/O1]、Schmid [A/P1]，特指 decentralized pattern 里的转移）
- **Agents-as-tools**（OpenAI 把 manager pattern 的 specialists 当 tool 调用的语法）
- **Swarm**（早期 OpenAI Swarm 项目，与 decentralized pattern 同义）

## 7.2 动机：但首先，**不要过早上多 agent**

本章在所有"动机"章节里最反直觉。读者期望听到"多 agent 比单 agent 强"——这是错的。

**O1 [A/O1] 的明确警告：**

> "Maximize a single agent's capabilities first."

> "Don't jump to multi-agent prematurely."

A1 [A/A1] 干脆**没有把 Multi-Agent 列为独立的命名 pattern**——sub-agents 只在 coding 和 research 例子里出现。这是非常不寻常的：21 个模式的 spine 里少了一个最被 hype 的。Anthropic 的判断显然是"它不够基础，且容易被误用"。

A2 [A/A2] 倒是支持 sub-agent，但角度不同——把 sub-agent 当作**context-isolation 策略**，不是 decomposition 策略：

> "The detailed search context remains isolated within sub-agents, while the lead agent focuses on synthesizing and analyzing the results." [A/A2]

> "Each subagent might explore extensively, using tens of thousands of tokens or more, but returns only a condensed, distilled summary of its work (often 1,000-2,000 tokens)." [A/A2]

注意 A2 用 sub-agent 不是因为"任务太复杂单 agent 做不了"，而是因为"想让 lead agent 的 context 保持干净"。这两个动机的差异巨大——前者经常错，后者经常对。

**何时 single agent 已经够用（不应该上多 agent 的信号）：**

- Prompt 还能写在 200 行内
- Tool 数量在 15 个以内（或更多但功能高度差异化）
- 没有明显的并发可分解性
- 任务流程是 mostly sequential

**何时考虑上多 agent（O1 给的 splitting signals）：**

- 单 agent prompt 已经几百行 / 塞了多个互斥分支
- Tools > 15 且**功能重叠**让选错率升高（注意 O1 强调 "similarity matters more than count"——有些 agent 挂 15+ 个 distinct tools 也没事）
- Sub-task 有强独立性，能并发
- 需要不同模型或不同 prompt 处理不同子领域

这一节的论点压缩成一句话：**Multi-Agent 是绝大多数任务的 over-engineering，但对某些任务必不可少。** 后面 7.3-7.5 节讲清"必不可少"是哪些场景。

## 7.3 两大拓扑

### 7.3.1 Manager Pattern（中心化，agents-as-tools）

中心 LLM 充当 orchestrator，把每个子任务 wrapped as tool call 委派给 specialist agent，收回结果后再调下一个 specialist 或自己 synthesize。

```text
                        ┌──────────────┐
            ┌────────►  │   Manager    │  ◄────────┐
            │           │ (orchestrator)│           │
            │           └─┬──┬──┬──┬───┘           │
            │             │  │  │  │               │
        result        call│  │  │  │call          result
            │             ▼  ▼  ▼  ▼               │
            │    ┌──────────┐ ... ┌──────────┐    │
            └────┤Specialist 1│   │Specialist N├────┘
                 └──────────┘     └──────────┘
```

**Manager 写成代码：**

```python
def manager_loop(user_request):
    plan = llm(orchestrator_prompt + user_request, schema=Plan)
    artifacts = {}
    for step in plan.steps:
        specialist = SPECIALISTS[step.assignee]
        artifacts[step.id] = specialist.run(step.task, ctx=artifacts)
    return llm(synthesizer_prompt + format(artifacts))
```

或者更"agentic"的版本——把每个 specialist 包装为 tool，让 manager 自己决定调谁、调几次：

```python
tools = [
    {
        "name": "research_specialist",
        "description": "Use for deep web research on a specific question. "
                       "Returns a 1-2k token summary.",
        "input_schema": {"type": "object",
                         "properties": {"question": {"type": "string"}}},
    },
    {
        "name": "code_specialist",
        "description": "Use to write or debug code. Provide a clear spec.",
        "input_schema": {"type": "object",
                         "properties": {"spec": {"type": "string"}}},
    },
    # ...
]

# Manager 在自己的 ReAct loop 里把这些 tool 当普通 tool 调
```

后一种写法的好处是 manager 拥有动态分发权——它可以在拿到 research_specialist 结果后决定要不要再叫一次（同一个 specialist 可以被叫多次，参数不同）。

**Manager pattern 的优点：**

- **可观测性好**：所有 specialist 调用都从 manager 走，trace 完整。
- **State 集中**：manager 持有 truth，避免 specialist 之间不一致。
- **易调试**：失败时只需查 manager 的决策日志。

**Manager pattern 的缺点：**

- **Manager 是 bottleneck**：所有结果都过 manager context，可能撑爆。
- **顺序性**：天然偏向 sequential（除非 manager 一次性 plan 出并发 tool call）。
- **Manager 需要全局知识**：它要知道每个 specialist 能做什么——specialist 多了 prompt 会膨胀。

### 7.3.2 Decentralized Pattern（去中心化，handoffs）

Agents 互为 peer，通过 **handoff** 转移控制 + state。任何 agent 都可以 handoff 给任何其他 agent；典型入口是 triage agent。

```text
   ┌─────────┐  handoff   ┌─────────┐  handoff   ┌──────────┐
   │ Triage  │ ─────────► │ Billing │ ─────────► │  Refund  │
   └─────────┘            └─────────┘            │ Approver │
                                                 └──────────┘
```

OpenAI Agents SDK 把 handoff 实现为**一种特殊 tool call**：

```python
billing_agent = Agent(
    name="Billing",
    instructions="...",
    handoffs=[tech_support_agent, refund_agent],   # 可以转给谁
)

triage_agent = Agent(
    name="Triage",
    instructions="Classify intent. Use handoffs to delegate.",
    handoffs=[billing_agent, tech_support_agent, general_agent],
)

# LLM 自己决定 handoff——通过 emit 一个特殊 tool call
# `transfer_to_billing_agent()` 转移控制权 + 对话历史
```

**Handoff 的关键语义：**

- **一次性 transfer**：handoff 之后，发起方不再持有控制权（除非有 handoff-back 机制）。
- **State 转移**：对话历史、tool 结果跟着一起转过去——receiver 看得到完整上下文。
- **Receiver 自主**：receiver 可以选择直接回复用户，或再 handoff。

**Decentralized 的优点：**

- **没有 bottleneck**：负载分布在多个 agent。
- **天然并发**：可以同时有多个独立任务在不同 agent 间流转。
- **Agents 可以专精**：每个 agent 只知道"我能转给谁"，不需要全局知识。

**Decentralized 的缺点：**

- **可观测性差**：handoff 链长了之后难追踪。
- **循环风险**：A handoff 给 B，B handoff 回 A——需要显式 cycle detection。
- **State drift**：handoff 转移 state 时如果协议不严，receiver 看到的 state 和 sender 想象的不一致。
- **终止条件复杂**：谁负责回到用户？没有 manager 兜底。

**Manager vs Decentralized 怎么选：**

| 维度 | Manager | Decentralized |
|---|---|---|
| 可观测性 | ★★★★★ | ★★ |
| 调试难度 | 低 | 高 |
| 并发性 | 中（manager 是 bottleneck） | 高 |
| State 一致性 | 强（manager 持 truth） | 弱（每个 agent 局部 state） |
| 适合场景 | 任务可清晰分解、需要 audit | 客服分诊、动态路由 |
| 典型代表 | LangGraph orchestrator-worker, ADK Coordinator | OpenAI Agents SDK handoff, AutoGen GroupChat |

经验法则：**默认上 Manager，被并发或可观测瓶颈逼到墙根再切 Decentralized。**

## 7.4 三种典型架构（来自三个 paper）

C 类 papers 给了我们三个完整的 multi-agent 架构案例，分别代表三种不同的设计取向：

### 7.4.1 AutoGen（R7）：通用 conversational framework

Wu et al. 2023 [C/R7] 的 AutoGen 把 multi-agent 抽象为 **conversable agents** 之间的对话。每个 agent 有三种 backend 的混合（LLM、人、tool/code-executor），暴露统一的 `send / receive / generate_reply` 接口。

**控制流是 conversation-driven** 的——`initiate_chat` 启动之后，agents 互相 auto-reply 直到 termination 条件触发，无需外部 orchestrator。

最小例子（两 agent loop）：

```python
UserProxy ──init_chat("Plot META and TSLA YTD")──► Assistant
                                                       │
                  ◄──── code (matplotlib + yfinance) ──┘
UserProxy
  ├─ execute code in subprocess
  └─ ERROR: yfinance not installed ────────────────────►Assistant
                                                        │
                          ◄── "Run `pip install ...`" ──┘
... (loop until Assistant says "TERMINATE")
```

`"TERMINATE"` sentinel 是 AutoGen 的标志性设计——**用自然语言控制控制流**。

**AutoGen 关键 numbers [C/R7]：**

- **A1 MATH (GPT-4)**：AutoGen **69.48%** vs GPT-4 alone 55.18% vs ChatGPT+CodeInterpreter 48.33% vs LangChain ReAct **23.33%**。
- **A4 OptiGuide 多 agent coding**：多 agent (Writer + Safeguard) 比单 agent **+8% F1 (GPT-4)** 和 **+35% F1 (GPT-3.5)**。代码从 **430 → 100 行**，节省 ~3× 用户时间。
- **A3 ALFWorld**：加 Grounding agent → 成功率 **+15%**（54% → 69%）。

**适用场景：** 通用 framework，prototype 各种 multi-agent 拓扑（chess、debate、tutoring、coding）。

### 7.4.2 MetaGPT（R8）：SOP-encoded role pipeline

Hong et al. ICLR 2024 [C/R8] 的 MetaGPT 是**特化的 multi-agent**——把软件公司 SOP 编码为 prompt sequence，模拟 Product Manager / Architect / Project Manager / Engineer / QA Engineer。

**关键设计：agents 之间流通的是 structured artifacts（PRD、System Design、Task List、Code），不是 free-form dialogue。**

> "Agents in MetaGPT communicate through documents and diagrams (structured outputs) rather than dialogue. These documents contain all necessary information, preventing irrelevant or missing content." [C/R8]

这就避开了"Hi, how are you?"对话循环里的 cascading hallucination。

**架构：**

```text
User Requirements
       │
       ▼
┌──────────────┐   PRD (User Stories, Requirement Pool)
│ Product Mgr  │
└──────────────┘
       │
       ▼
┌─────────────┐   System Design (File List, Data Structures,
│  Architect  │   Interface Defs, Sequence Diagram)
└─────────────┘
       │
       ▼
┌──────────────┐  Task List (per-class / per-function assignments)
│ Project Mgr  │
└──────────────┘
       │
       ▼
┌──────────────┐
│   Engineer   │ ←── runtime feedback loop (executable feedback)
└──────────────┘
       │
       ▼
┌──────────────┐
│ QA Engineer  │
└──────────────┘
       │
       ▼
   Software
```

**Executable feedback** 是 MetaGPT 区别于 ChatDev 等竞品的关键：Engineer 运行代码，捕获错误，自调试最多 3 次，再 hand off。

**MetaGPT 关键 numbers [C/R8]：**

- **HumanEval Pass@1：85.9%**（GPT-4 baseline 67.0%，Codex+CodeT 65.8%）。
- **MBPP Pass@1：87.7%**（GPT-4 baseline ~67%）。
- **Executable feedback ablation：** 去掉 → HumanEval -4.2%, MBPP -5.4%；human revision 数从 2.25 降到 0.83。
- **SoftwareDev vs ChatDev**：MetaGPT 用 1.6× 的 token，产出 **3.2× 的代码行**，需要 **3× 少**的 human revision，**2× 的 productivity**（tokens/LOC）。

**适用场景：** 流程标准化、artifact 明确的领域（软件、报表、合规审计）。代价是 SOP 是硬编码的，换领域要重写。

### 7.4.3 Generative Agents（R9）：simulation, not goal-directed

Park et al. UIST 2023 [C/R9] 的 Generative Agents 用 25 个 LLM-driven 角色在 Sims 风格沙盒里模拟村庄生活。这是 multi-agent 的**第三条路**——不是 goal-directed 协作，而是开放式 simulation。

每个 agent 三个模块：**memory stream** + **reflection** + **planning**。
- Memory stream 是 append-only 自然语言观察。
- 检索分数 = `recency · 0.995^Δhours + importance/10 + cos(query_emb, mem_emb)`（三项 min-max 归一化后加权）。
- 当 sum of importance > 150 时触发 reflection，把原始观察压缩为高层洞察（"Klaus is dedicated to research"）。
- Planning 是 top-down 分解（日程 → 小时块 → 5-15 分钟块）。

**Emergent behavior** 是这篇论文的重点：

- **Information diffusion**：Sam 想竞选市长的消息从 4% 传到 32% 的村民（24h 内）。
- **Relationship formation**：未脚本的友谊形成。
- **Party coordination**：Isabella 一个种子意图 → 2 天后情人节派对自发上演，**5 个角色无任何外部 prompt 自发参加**。

**Believability ranking（TrueSkill，[C/R9]）：**
- 完整架构 μ=29.89
- 去掉 reflection μ=26.88
- 去掉 reflection + planning μ=25.64
- 人类对照组 μ=22.95
- 全部 ablation μ=21.21
- 完整 vs 全 ablation 的 Cohen's d = **8.16**（八个标准差）

**适用场景：** 模拟、游戏 NPC、社会行为研究、训练数据生成。**不**适合产品类需要可预测结果的场景。

### 7.4.4 三框架对比表

| 维度 | AutoGen | MetaGPT | Generative Agents |
|---|---|---|---|
| **什么是 agent** | ConversableAgent（LLM + human + tool 混合） | Role + profile + subscriptions | Avatar + memory stream + plan |
| **怎么通信** | send / receive + GroupChat broadcast | 共享 message pool + pub/sub on artifact types | 邻近区域内自然语言对话 |
| **流通内容** | Free-form messages（NL 或 code） | **Structured artifacts (PRD / design / code)** | Free-form NL utterances |
| **协调控制** | 对话驱动，无中心 | SOP pipeline, sequential | 各自独立 plan，emergent 协作 |
| **终止条件** | "TERMINATE" sentinel 或 max turns | 走完 SOP pipeline | **永不**（open simulation） |
| **HITL** | 一等公民（UserProxyAgent） | 可选但非中心 | 用户可以注入"inner voice" |
| **最佳场景** | 通用 framework | 领域 assembly line | 开放式社会模拟 |

[源：C cluster cross-synthesis]

**这张表是本章 take-home 的核心：** Multi-agent 没有"the right way"——AutoGen 是 framework，MetaGPT 是 vertical app，Generative Agents 是 simulation。读者要先问自己想做哪类，再选范式。

## 7.5 框架对比

| 框架 | 一等原语 | 怎么写 | 关键差异 |
|---|---|---|---|
| **LangGraph** | 4 named patterns：Subagents / Handoffs / Skills / Router | F2 显式 catalog 这四种 + Custom workflow | 最丰富的 multi-agent **taxonomy**，附 cost 对比表 |
| **AutoGen (v0.4+)** | Group Chat + selector | `GroupChatManager` 每轮选下一个 speaker | Multi-agent 从 pub-sub 中**自然涌现**——多 agent 订阅同一个 topic |
| **CrewAI** | Crew + process | `Crew(agents=..., tasks=..., process=sequential | hierarchical)` | 单一 collaboration unit（Crew），只有两种 process 模式 |
| **Google ADK** | Coordinator + sub_agents + composite | 把 `SequentialAgent` / `ParallelAgent` / `LoopAgent` / `LlmAgent` 自由组合 | 容器组合——典型样例是 "Coordinator 路由 → Parallel 分工 → Generator-and-Critic loop" |

[源：D Pattern 7]

### 7.5.1 各家细节

**LangGraph 的 4 patterns（F2 文档）：**

- **Subagents**：main agent 把 sub-agents 当作 tools 调用。Cost 约 4 model calls。
- **Handoffs**：tool call 更新 state 触发 routing 或重新配 agent。Cost 约 3 calls。
- **Skills**：on-demand 加载 prompt/knowledge。Cost 约 3 calls。
- **Router**：classify + dispatch（one-shot）。Cost 约 3 calls。

LangGraph 是唯一在文档里 quantify cost 的——这对设计期决策很有价值。

**AutoGen Group Chat：**

```python
group_chat = GroupChat(
    agents=[writer, illustrator, editor],
    messages=[],
    max_round=20,
)
manager = GroupChatManager(groupchat=group_chat, llm_config=llm_config)
# Manager 用 role-play prompt 决定下一个 speaker
```

AutoGen 论文报告 [C/R7]：role-play selector prompt **比 task-only prompt** 在 success rate 和 LLM call count 上都更好。

**CrewAI：**

```python
crew = Crew(
    agents=[researcher, writer, editor],
    tasks=[research_task, draft_task, edit_task],
    process=Process.sequential,
)
result = crew.kickoff()
```

CrewAI 的简洁是双刃剑——上手快但只有 sequential 和 hierarchical 两个 process（`consensual` 一直没实现）。无 loop 原语，没法做 Reflection。

**ADK 复合：**

```python
# Coordinator 路由到 technical/billing
coordinator = LlmAgent(
    instruction="Route urgent technical to TechBranch, billing to Billing.",
    sub_agents=[tech_branch, billing],
)
# technical 分支 = parallel search + loop refine
tech_branch = SequentialAgent(sub_agents=[
    ParallelAgent(sub_agents=[doc_search, history_search]),
    LoopAgent(
        sub_agents=[answer_generator, answer_critic],
        condition_key="feedback",
        exit_condition="PASS",
    ),
])
```

ADK 是把 multi-agent 当作"几种容器自由组合"——最 compositional，但需要规划好层级。

## 7.6 坑（按踩中频率和危害排序）

### 坑 1：过早上 multi-agent（最常见错误）

**症状：** 简单任务（"翻译 + 总结"）被拆成 5 个 agent，互相调来调去，比单 agent 慢 5×、贵 5×、错 5×。

**根因：** Hype 驱动。读了"multi-agent is the future"的博客就想试。

**对策：** 严格遵循 O1 [A/O1] 的 splitting signals。**默认 single agent，** 满足以下条件之一才考虑拆：

- Prompt 已经超过 200 行且找不到办法精简
- Tool 数量 > 15 且功能高度重叠导致选错率上升
- 有真实的并发可分解性（不是为了并发而并发）
- 不同子任务需要明显不同的模型 / prompt / tool 集

A1 [A/A1] 整本手册都没把 Multi-Agent 当 named pattern——这不是疏忽，是有意。读者应该尊重这个判断。

### 坑 2：Manager 用了和 worker 一样的弱模型 → 规划质量糟

**症状：** Manager 把任务拆错了或漏掉了关键子任务，导致下游全错。

**根因：** Manager 的 plan 质量决定整个系统天花板，用便宜模型省的钱不够补救成本。

**对策：**

- **Cost-tiered**：Manager 用 frontier model（Opus / GPT-4），worker 用便宜模型（Sonnet / Haiku / GPT-4o-mini）。
- **Plan validation**：Manager 出 plan 后跑一道 critic（同样用强模型）检查完整性、可行性、依赖正确性。
- **Synthesizer 也用强模型**：最后聚合那一步同样关键。

### 坑 3：Agents 互相回环（无限套娃）

**症状：** A 调 B 完成任务，B 觉得需要更多信息又调回 A，A 又调 B，无限循环。

**根因：** 没有 cycle detection 或 max-handoff cap。

**对策：**

1. **Handoff depth cap**：累计 N 次 handoff（N=5-10）强制 escalation 到 human 或返回 best-effort 结果。
2. **Visited set**：记录每个 agent 在当前 conversation 里被叫过几次，超过阈值警报。
3. **Termination contract**：每个 agent 在 system prompt 里明确写 "When you cannot make progress, return STATUS: ESCALATE with reason."

AutoGen 用 `TERMINATE` sentinel + max_turns 双保险。OpenAI Agents SDK 默认 max_turns = 10。都不能跳过。

### 坑 4：没有 message provenance

**症状：** 出错时根本找不到是哪个 agent 干的。Log 里只看到"task failed"。

**根因：** Multi-agent message 没带 source / agent_name / turn_id。

**对策：**

- **每条 message 强制带 provenance**：`{sender: "billing_agent", turn: 7, parent_msg_id: "...", payload: ...}`。
- **集中 trace**：用 LangSmith / Arize / Datadog 等收集所有 agent 调用 + 输入 + 输出。
- **Conversation replay**：能根据 conversation_id 完整回放整个 multi-agent flow。

可观测性投资在 single agent 时是 nice-to-have；在 multi-agent 时是**生死线**。

### 坑 5：多 agent 共享 mutable state → race condition

**症状：** Parallel agents 同时写同一个 state 字段，最后只剩最后一个 agent 的写入。

**根因：** ADK 的 `session.state` whiteboard 不防并发写。其他框架也类似。

**对策：**

- **不同 worker 写不同字段**（ADK 推荐做法：每个 agent 用唯一的 `output_key`）。
- **Append-only 集合**：用 `Annotated[list, operator.add]`（LangGraph）让 reducer 自动合并。
- **State versioning**：每次写入带版本号，冲突时 escalate。
- **没必要并发就别并发**：sequential 是多数 multi-agent 的安全 default。

### 坑 6：把 free-form dialogue 当 multi-agent 通信协议

**症状：** Agent A 给 Agent B 发 "Hey, can you help me with X? Also, what about Y?"——B 回 "Sure, here's some thoughts on X..."。然后下游解析失败，cascading hallucination。

**根因：** Dialogue protocol 不可解析。MetaGPT [C/R8] 的洞察：用 **structured artifacts** 替代 dialogue。

**对策：**

- 所有 agent-to-agent message 用 schema（pydantic 模型 / JSON schema / typed dataclass）。
- Receiver 把 input 当作 typed object 消费，不是"读对话"。
- 这也对应 5.4 节 Tool Use 的 ACI 哲学——结构化优于散文。

### 坑 7：Specialist 角色定义重叠

**症状：** "Research agent" 和 "Search agent" 边界不清，manager 不知道叫谁。

**根因：** Specialist 角色划分时没有 "Use when" 和 "Don't use when"。

**对策：**

- 每个 specialist 的 description 必须有正例 + 反例（参考 A5 Skills 写法）：

```text
description: |
  RESEARCH_AGENT: Use for multi-step research that requires reading 5+ sources
  and synthesizing. Returns a 1-2k token report.
  Don't use for single-query lookups (use SEARCH_AGENT for those).
```

- 设计完角色后让模型在 100 个真实 query 上盲测分诊准确率，<90% 就回去合并/拆分角色。

## 7.7 何时不该用

**绝大多数任务。** 这是本章最坚硬的判断。

具体反例：

- 任务可以用单 agent + 10 个以内 tool 完成 → 单 agent。
- 任务流程是 mostly sequential、没有真正的并发可分解性 → Prompt Chaining（Ch.1）。
- 任务需要 LLM 在每一步看到结果再决定下一步 → 单 agent ReAct loop（Ch.5）。
- 任务有标准化流程且步骤可枚举 → workflow（chain + route + parallel + reflect），不要上 agent。
- 团队还没有 multi-agent observability stack → 先建 observability，否则多 agent 上去你修不动 bug。

**何时必须上 multi-agent：**

- 任务有明显的**领域专精**需求且单 agent prompt 装不下（典型：法律 + 医疗 + 财务跨界 query）。
- 任务有真正的**并发独立性**且并发收益大（A2 的 sub-agent research 是经典例子）。
- 任务流程需要**模拟人类组织 SOP**且 artifact 明确（MetaGPT 例子）。
- 应用本质是 simulation（Generative Agents 例子）——不模拟就没有意义。

## 7.8 与其他模式的关系

- **Multi-Agent 由 Routing（Ch.2）入口、Planning（Ch.6）分解、Inter-Agent Communication / A2A（Ch.15）承载消息、Goal Setting（Ch.11） + Exception Handling（Ch.12）维护可靠性。** 完整的 multi-agent 系统是这五个模式的复合。
- **Manager pattern ≡ Orchestrator-Workers planning。** Manager 是动态规划的 LLM，specialists 是 workers——拓扑上完全同构。
- **Decentralized pattern ⊃ Routing（receivers 是 agent）。** O1 [A/O1] 明确说"handoff 是 receiver 为 agent 时的 routing"。
- **Sub-agent fan-out = Parallelization（Ch.3） + context-isolation。** A2 [A/A2] 把 multi-agent 重定义为 context engineering 技术，不是 decomposition 技术。
- **Multi-Agent ↔ Memory Management（Ch.8）：** Generative Agents 的 memory stream 是把每个 agent 的状态独立持久化的范式。
- **Multi-Agent ↔ Tool Use（Ch.5）：** Agent-as-tool（ADK 的 `AgentTool`、OpenAI 的 agent handoff）让"调 agent"和"调 tool"用统一协议。
- **Multi-Agent ↔ Evaluation（Ch.19）：** Multi-agent 的 eval 比 single agent 复杂一个数量级——要 eval 角色分诊准确率、handoff 链长度、token 总消耗、failure attribution。

## 7.9 小结

把整章压缩为五条判断：

1. **默认不要上 multi-agent。** A1 [A/A1] 干脆不列它，O1 [A/O1] 反复警告"maximize single agent first"。Multi-Agent 是 over-engineering 的最常见来源。
2. **如果一定要上，先选拓扑：** Manager（可观测、易调试，bottleneck 在 manager）vs Decentralized（高并发、灵活，但难追踪）。**默认 Manager。**
3. **三种典型架构对应三种心智模型：** AutoGen 是通用 framework，MetaGPT 是领域 assembly line（PRD-as-protocol 击穿对话式 cascading hallucination），Generative Agents 是 simulation（不是 goal-directed）。读者先想清楚自己做哪类。
4. **Sub-agent 的最佳动机不是"任务复杂"，而是 "context-isolation"** [A/A2]。每个 sub-agent 用 10k+ token 探索后返回 1-2k 摘要——主 agent 上下文保持干净是核心收益。
5. **可观测性是生死线。** Single agent 时 observability 是 nice-to-have；multi-agent 时没有 trace + provenance + replay 就是不可维护。先建好可观测性再上多 agent，不是反过来。

最后回到 OpenAI 的判断：

> "More agents can provide intuitive separation of concepts, but can introduce additional complexity and overhead, so often a single agent with tools is sufficient." [A/O1]

"often a single agent with tools is sufficient." ——这句话应该贴在每个 multi-agent 项目的看板上。
