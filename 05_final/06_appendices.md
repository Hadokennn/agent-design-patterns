
> [← 返回总索引](README.md)

# 附录

---

# 附录 A：21 模式关系图与索引

本附录提供三种导航视图。第一种是**架构图**，把 21 个模式按五个 Part 的演进逻辑摆开，让你看清"为什么一个模式之后必然出现下一个"。第二种是**依赖矩阵**，逐对说明哪个模式启用了哪个、哪个替代了哪个。第三种是**用例反向索引**，从"我想做 X"直接跳到该读的章节列表。

---

## A.1 整体架构图

Anthropic 在 *Building Effective Agents* [A1] 区分了两类系统：**workflow** 把 LLM 串接进预设流程，**agent** 让 LLM 自己决定路径。这条界线决定了本书 21 个模式的演进结构。

```
                          [前提]
                  Anthropic Workflow vs Agent [A1]
                  "predefined paths" vs "dynamic decisions"
                                │
            ┌───────────────────┴────────────────────┐
            ▼                                        ▼
        Part I                                     Part II
      工作流模式                                 自主行动模式
  ┌───────────────────┐                    ┌──────────────────────┐
  │ 1 Prompt Chaining │── 分支变多 ───────►│ 6  Planning          │
  │ 2 Routing         │── receiver=LLM ───►│ 7  Multi-Agent       │
  │ 3 Parallelization │── 加入自评 ───────►│ 4  Reflection        │
  └───────────────────┘── 加 external IO ─►│ 5  Tool Use          │
            │                              └──────────────────────┘
            │                                        │
            └────────────────┬───────────────────────┘
                             ▼
                       Part III
                  状态与知识层 (State & Knowledge)
              ┌──────────────────────────────────┐
              │ 8  Memory Management             │
              │ 9  Learning and Adaptation       │
              │ 10 MCP — Model Context Protocol  │
              │ 11 Goal Setting & Monitoring     │
              │ 14 RAG (Knowledge Retrieval)     │
              └──────────────────────────────────┘
                             │ "记得过、学过、查得到"
                             ▼
                       Part IV
                  可靠性层 (Reliability)
              ┌──────────────────────────────────┐
              │ 12 Exception Handling            │
              │ 13 Human-in-the-Loop             │
              │ 18 Guardrails / Safety           │
              │ 19 Evaluation & Monitoring       │
              └──────────────────────────────────┘
                             │ "敢上线、出问题接得住"
                             ▼
                       Part V
                  高级与运营 (Advanced & Operational)
              ┌──────────────────────────────────┐
              │ 15 A2A — Inter-Agent Comm        │
              │ 16 Resource-Aware Optimization   │
              │ 17 Reasoning Techniques          │
              │ 20 Prioritization                │
              │ 21 Exploration and Discovery     │
              └──────────────────────────────────┘
```

读这张图的方式是从上往下：每往下一层，前一层默认成立。Part II 的 Planning 不解释 Routing 的语义，假设你看过 Part I；Part IV 的 Guardrails 默认 Critic Loop 你在 Part II Reflection 里学过。Part V 是这本手册里**最容易在没有 framework primitive 的情况下踩坑的一层**，五个模式中有四个在四大框架都没有 first-class 支持（详见附录 B）。

---

## A.2 Part 之间的演进逻辑

| 从 | 到 | 触发条件 | 关键迁移 |
|---|---|---|---|
| Part I | Part II | "我需要在运行时根据中间结果改路径" | 把 `add_edge` 换成 conditional edge + LLM router |
| Part II | Part III | "agent 第二次见同样的请求还要从头来" | 引入 memory store / RAG / 长时记忆 |
| Part III | Part IV | "demo 跑得通，但生产环境失败率不可接受" | 加 Evaluation 闭环 + Exception + HITL + Guardrails |
| Part IV | Part V | "已上线，开始关心成本、协作、长期行为" | 加 A2A 协议 / 资源优化 / 优先级 / 探索 |

每一层的核心问题不一样：

- **Part I 问的是结构**：把任务拆成几步，怎么连。
- **Part II 问的是控制权**：谁决定下一步去哪。
- **Part III 问的是上下文**：agent 看得见什么。
- **Part IV 问的是信任**：用户、监管、其他系统凭什么允许它运行。
- **Part V 问的是规模**：很多 agent 一起跑、跑很久、跑很贵。

---

## A.3 21 模式依赖矩阵

矩阵符号约定：

- **enables**：A 是 B 的前置或常见组合，B 通常默认 A 已存在
- **depends on**：B 必须先有 A 才有意义
- **replaces**：在某些 framework 里，B 是 A 的更通用版本
- **competes with**：两者解决同一类问题，用哪个看场景

| 模式 | enables | depends on | competes with | 说明 |
|---|---|---|---|---|
| 1 Prompt Chaining | 3, 6 | — | — | 最基础，任何多步骤都默认会用 |
| 2 Routing | 7, 20 | 1 | — | Routing 是 Multi-Agent collaboration 的退化形式 [F2] |
| 3 Parallelization | 6, 21 | 1 | — | Tree of Thoughts [R4]、Mixture of Agents [F3] 都建在它上面 |
| 4 Reflection | 18, 19, 17 | 5 | — | Self-Refine [R6]、Reflexion [R2] 都是它的具象化 |
| 5 Tool Use | 6, 10, 14 | — | — | ReAct [R1]、Toolformer [R5] 的核心；MCP 是它的协议化扩展 |
| 6 Planning | 7, 11, 17 | 1, 3, 5 | — | Plan-and-Solve [R3]、Tree of Thoughts [R4] 是两个方向 |
| 7 Multi-Agent | 15, 20 | 2, 6 | — | AutoGen [R7]、MetaGPT [R8]、Generative Agents [R9] 都属于此 |
| 8 Memory Management | 9, 11, 14 | — | — | 短时 memory 是 chaining 的延伸，长时 memory 是 RAG 的底座 [L1] |
| 9 Learning & Adaptation | 21 | 8 | — | Voyager [R10] 的 skill library = memory + learning 复合体 |
| 10 MCP | 5, 14 | 5 | — | "tool 的可发现协议"，把 tool use 从硬编码变成 ecosystem [A4] |
| 11 Goal Setting | 4, 19 | 6, 8 | — | 没有目标就没有 critic loop，没有 critic loop 就没有 self-correction |
| 12 Exception Handling | 13, 18 | — | — | 异常路径触发 HITL 和 Guardrail，三者一组上线 |
| 13 Human-in-the-Loop | — | 12 | 18 | 当 guardrail 拦不住时升级到人 |
| 14 RAG | 17 | 5, 8 | 9 | RAG = 用检索代替学习；两者解决同一类"知识更新"问题 |
| 15 A2A | — | 7 | 5 (AgentTool) | A2A 协议 vs. 把 agent 包装成 tool — 是两种风格 |
| 16 Resource-Aware Opt. | — | 6, 7 | — | LangGraph [F2] 的 cost table 是唯一 design-time quantification |
| 17 Reasoning | 4, 6 | 5 | — | ReAct [R1] 把 reasoning 和 tool use 编织在一起 |
| 18 Guardrails | — | 4, 12 | 13 | Guardrail 是 Reflection 的 strict 版本 + 拒绝路径 [A1][O1] |
| 19 Evaluation | 9, 11 | — | — | 没有 eval 就没有 learning loop；LangSmith [F1] 是参考实现 |
| 20 Prioritization | — | 2, 7 | — | Routing 的加权版本；四个框架都没 first-class primitive |
| 21 Exploration | 9 | 3, 6 | — | Mixture of Agents [F3]、Tree of Thoughts [R4] 是常见落地 |

**矩阵阅读建议：** 如果你只想读最短链路，按 `1 → 5 → 4 → 6 → 7 → 8 → 19` 走 — 这是从 zero-state 到可上线 agent 的最小生成集。

---

## A.4 用例 → 模式快速索引

**"我想做 X" → 推荐章节顺序**：

| 用例 | 推荐章节 | 备注 |
|---|---|---|
| 把现有 prompt 改成多步流水线 | 1 → 11 → 19 | chaining 之后立刻立目标和评估 |
| 客服系统按意图分流 | 2 → 13 → 18 | 路由必带 HITL fallback 和 guardrail |
| 让 LLM 调用内部 API | 5 → 10 → 12 | tool use 之后立刻接 MCP 和异常处理 |
| 文档总结质量不稳定 | 4 → 11 → 19 | 加 critic loop + 明确目标 + eval |
| 长文档问答 / 内部知识问答 | 14 → 8 → 17 | RAG + memory + 推理技术 |
| 多个 agent 协作写报告 | 7 → 6 → 8 → 15 | 协作 → 规划 → 共享 memory → 通信协议 |
| Coding agent | 5 → 4 → 17 → 12 | tool + reflection + reasoning + 异常 |
| 工单系统：自动 + 人工兜底 | 2 → 12 → 13 → 18 | 路由后立刻接异常、HITL、护栏 |
| Browser / 浏览器 agent | 5 → 12 → 18 → 16 | tool + 异常 + 护栏 + 资源限制 |
| 数据分析 agent | 6 → 5 → 17 → 19 | 先规划再调工具，加推理和评估 |
| 让 agent 学会用新工具 | 9 → 10 → 21 | 学习 + MCP discovery + 探索 |
| Game / sim agent (Voyager 类) | 9 → 8 → 21 → 11 | skill library + memory + 探索 + 目标 |
| 控制 LLM 调用成本 | 16 → 2 → 6 | 资源优化 + 路由到便宜模型 + 减少规划深度 |
| 多 agent 系统消息爆炸 | 15 → 20 → 16 | A2A 协议 + 优先级 + 资源感知 |
| 输出格式必须严格 | 18 → 4 → 19 | 护栏 + 反思 + eval |
| Agent 上线后行为漂移 | 19 → 9 → 11 | 评估 → 学习闭环 → 重设目标 |
| 多 LLM 投票提升准确率 | 3 → 21 → 4 | parallel + 探索 + reflection 聚合 |
| Tree of Thoughts 风格搜索 | 6 → 3 → 17 → 21 | 规划 + 并行 + 推理 + 探索 |
| 让 agent 决定何时找人 | 13 → 18 → 12 | HITL + 护栏 + 异常 |
| 实时监控生产 agent | 19 → 12 → 16 | eval / trace + 异常 + 成本观测 |

**反向索引（症状 → 该读的章节）：**

| 症状 | 章节 |
|---|---|
| Token 用量爆炸 | 16, 8 (memory pruning), 6 (减少规划深度) |
| Agent 进入无限循环 | 4 (设 max_iterations), 11 (明确退出条件), 12 |
| 输出质量不稳定 | 4 (reflection), 19 (eval), 11 (goal) |
| 长对话后 agent "忘了" 早期内容 | 8 (memory), 14 (RAG 替代 memory) |
| 多 agent 互相等待死锁 | 15 (A2A 设计), 20 (优先级), 7 (collaboration mode) |
| 用户不敢用 / 监管不放行 | 18 (guardrails), 13 (HITL), 19 (auditing) |
| 工具调用太多串成长链路 | 6 (planning 拆解), 17 (reasoning 优化) |
| 同一 prompt 多次跑结果完全不同 | 3 (parallel 采样), 21 (exploration), 19 (eval 测稳定性) |

---

## A.5 模式 → 论文 / 框架对照

每个模式至少有一个论文实现和一个框架原语作为参考。详见各章正文与附录 B、附录 D。

| 模式 | 经典论文实现 | 框架最 idiomatic 实现 |
|---|---|---|
| 1 Chaining | — (Anthropic A1 命名) | LangGraph `add_edge` |
| 2 Routing | — | LangGraph `add_conditional_edges` |
| 3 Parallelization | Tree of Thoughts [R4] | LangGraph `Send` API |
| 4 Reflection | Reflexion [R2], Self-Refine [R6] | ADK `LoopAgent` |
| 5 Tool Use | ReAct [R1], Toolformer [R5] | LangGraph `bind_tools` + `ToolNode` |
| 6 Planning | Plan-and-Solve [R3] | LangGraph orchestrator-worker |
| 7 Multi-Agent | AutoGen [R7], MetaGPT [R8] | AutoGen pub-sub runtime |
| 8 Memory | Generative Agents [R9] | LangGraph state + checkpointer |
| 9 Learning | Voyager [R10] | 四框架都没 first-class — 外挂训练 |
| 10 MCP | — (Anthropic 协议) | ADK `MCPToolset` |
| 11 Goal Setting | — | CrewAI `Agent.goal` + `Task.expected_output` |
| 12 Exception | — | LangGraph `ToolNode` 内置错误处理 |
| 13 HITL | — | LangGraph `interrupt()` |
| 14 RAG | — (产业实践) | CrewAI knowledge sources |
| 15 A2A | — (Google 协议) | AutoGen 整个 runtime |
| 16 Resource | — | LangGraph cost table + 不同 manager_llm |
| 17 Reasoning | ReAct [R1], Tree of Thoughts [R4] | LangGraph `create_react_agent` |
| 18 Guardrails | — | CrewAI `Task.guardrail` |
| 19 Evaluation | — | LangSmith [F1] |
| 20 Prioritization | — | 四框架都没 first-class — 写进 router prompt |
| 21 Exploration | Tree of Thoughts [R4] | 四框架都没 first-class — 用 parallel 模拟 |

**冷知识：** 21 个模式里，有 6 个在四大框架都没有 first-class primitive：**Learning (9)、MCP-as-pattern (10)、RAG (14)、A2A-as-protocol (15)、Prioritization (20)、Exploration (21)**。这意味着这些章节你读完后**必须自己写 glue 代码**，不能指望 framework 帮你抽象（详见附录 B Cross-cutting 部分）。

---

# 附录 B：四大框架对比速查表

本附录给你三件东西：

1. **四个框架的哲学陈述**（每个 200 字），让你知道它们 "怎么看世界"
2. **21 行 × 4 框架的精简对比表**，cell 里只有 primitive 名称和一句话用法
3. **决策表和热力图**，告诉你"我想要 X 就选 Y"

完整版（带 idiomatic snippet 和详细差异分析）在 `02_digest/D_frameworks.md`。

---

## B.1 四大框架哲学陈述

### LangGraph

**哲学：graph-as-code；state 是设计单位。** 任何 workflow 都是一张 `StateGraph`，由带类型的 node 和 edge 组成，所有节点共享一个 `State` TypedDict。原语极少 — `add_node`、`add_edge`、`add_conditional_edges` 加一个用于动态 fan-out 的 `Send` API — 但足以显式表达 Anthropic agentic patterns 的全部内容（chaining、routing、parallelization、orchestrator-worker、evaluator-optimizer、ReAct）。框架明确区分 **workflow**（预设路径）和 **agent**（LLM 决定路径），并给出四种命名的 multi-agent 模式（Subagents、Handoffs、Skills、Router），附带量化的 model-call / token cost 对比表。Persistence、streaming、`interrupt()` 形式的 HITL、LangSmith eval 集成都内置。它的赌注是：**把图画明白，cost / observability / 正确性就可以被推理。**

### AutoGen (v0.4+)

**哲学：agent 是 actor，消息是介质。** v0.4+ 重写后建在事件驱动 pub-sub runtime 上：agent 订阅 typed topic，通过 typed message 交换信息，在 `@message_handler` 协程里异步运行。没有中央 graph，没有共享 state — 协作来自"谁订阅了哪个 topic"。多 agent 模式（Sequential / Group Chat / Reflection / Handoffs / Mixture of Agents）只是订阅关系的配方，不是 framework primitive。三个架构红利：原生支持 distributed agent runtime、允许自带 agent 实现、async API 天然契合 UI 和外部系统。Human 被建模为 peer agent（`HumanAgent` 订阅自己的 topic）。Tool call 和 handoff 统一 — handoff 就是 `delegate_tools` 发消息给另一个 topic。它的赌注是：**typed message 上的 actor model 是生产级 agent 系统的正确底层。**

### CrewAI

**哲学：role + task + process 三件套预先约束。** CrewAI 最有主张：每个系统都是一个 `Crew`，里面有若干 `Agent` 执行 `Task`，运行在某个 `Process` 下（目前 `sequential` 或 `hierarchical`；`consensual` 已规划但未实现）。Agent 有显式的 `role` / `goal` / `backstory`；Task 有 `description` / `expected_output`，可选 `context` 串联或 `human_input` 闸门。Sequential 模式按列表顺序跑，前一个 task 的 output 注入下一个的 context；Hierarchical 模式要求一个 `manager_llm` 或 `manager_agent`，每一轮都规划、分派、验证。框架用灵活性换清晰度 — 你写不出复杂 graph 或自定义 loop，但能用极少代码搭起可工作的 crew。Memory、knowledge source、RAG tool、guardrail 都是 crew / agent / task 的一等字段。它的赌注是：**大多数真实团队最适合建模为一小组按 task list 执行的角色化 agent。**

### Google ADK

**哲学：container 类型（Sequential / Parallel / Loop）+ LlmAgent 叶子。** ADK 用四个 orchestration 原语组合系统：`LlmAgent`（推理叶子）、`SequentialAgent`（线性流水线）、`ParallelAgent`（并发 fan-out）、`LoopAgent`（带 `exit_condition` 和 `max_iterations` 的迭代精炼），再加 `AgentTool` 把任何 sub-agent 包成可调用的 tool。State 是共享的 `session.state` 白板，按 string key 访问；每个 `LlmAgent` 把输出写到 `output_key`，下游 agent 用 `{key}` 在 instruction 里插值引用。Multi-agent 协调有两条路径：`sub_agents`（基于子节点 `description` 的 LLM-driven AutoFlow 转移）和 `AgentTool`（显式作为 tool 调用）。Google blog 列出的 8 个 pattern（Sequential、Coordinator、Parallel、Hierarchical、Generator-and-Critic、Iterative Refinement、HITL、Composite）都可以还原为这些 container 的组合。它的赌注是：**一组带类型的 orchestration container 自由组合，胜过裸 graph 或全规定式 crew。**

---

## B.2 21 行 × 4 框架精简对比表

每个 cell 只保留 **primitive 名称 + 一句话**。完整代码示例和差异分析在 `02_digest/D_frameworks.md`。

| # | 模式 | LangGraph | AutoGen v0.4+ | CrewAI | Google ADK |
|---|---|---|---|---|---|
| 1 | Prompt Chaining | `StateGraph` + `add_edge` — 显式 graph 串节点 | Pub-sub topic chain — 每个 agent 发到下一个的 topic | `Process.sequential` — task list 顺序即执行序 | `SequentialAgent` + `output_key` — 子 agent 写到 state slot |
| 2 | Routing | `add_conditional_edges` + 写 router 函数 | Triage agent + `delegate_tools` — LLM 选 tool 触发 handoff | `Process.hierarchical` + `manager_llm` — manager 分派 | Coordinator (`LlmAgent` + `sub_agents`) — AutoFlow 按 description 转移 |
| 3 | Parallelization | `Send` API + `Annotated[list, operator.add]` 聚合 — 运行时动态 fan-out | Pub-sub fan-out (Mixture of Agents) — 发同一消息到 N topic | **○ workaround** — 用 `kickoff_async` 或多 task 并行 | `ParallelAgent` — 静态声明 N sub-agents 共享 state |
| 4 | Reflection | Evaluator-optimizer + conditional edge loop — 自己接线 | Coder / Reviewer 通过 `approved=bool` 消息循环 | **○ workaround** — generator task + reviewer task，rejection 自己重跑 | `LoopAgent` + `exit_condition="PASS"` — 一等 loop container |
| 5 | Tool Use | `bind_tools` + `ToolNode` — 内置错误处理 + parallel call | `FunctionTool` + `tools=[...]` — 调用返回 `FunctionExecutionResult` | `Agent(tools=[...])` 或 `Task(tools=[...])` — 默认归属 | `tools=[...]` on `LlmAgent` — 含 `AgentTool` 包 sub-agent |
| 6 | Planning | Orchestrator-worker — planner 返回列表，`Send` fan out | Orchestrator 按 layer dispatch — pub-sub 内逐层聚合 | Hierarchical manager — manager 每轮重新规划 | `AgentTool` 嵌套 — 顶层 agent 调用子 agent 完成子任务 |
| 7 | Multi-Agent | 4 命名模式：Subagents / Handoffs / Skills / Router | Group Chat + selector — manager 选下一发言者 | Crew + process — 一种协作单元，两种 process | Coordinator + `sub_agents` 与 Sequential / Parallel / Loop 组合 |
| 8 | Memory | 短时 state + checkpointer / Store 长时 | Agent 自管 `context: List[LLMMessage]` — 跟随消息走 | Crew 内置短/长/实体/上下文 memory（`memory=True`） | `session.state` 白板 — string key 访问，无类型 |
| 9 | Learning | **— none** — 外挂训练 / 重放 | **— none** — 外部 fine-tune pipeline | **— none** — 复用 memory 跨 run | **— none** — Vertex AI 外部 eval |
| 10 | MCP | MCP tool adapter（LangChain 生态） | `autogen_ext.tools.mcp` 包装 | 社区 MCP tool 作为 BaseTool | `MCPToolset` 接入 `LlmAgent.tools` |
| 11 | Goal Setting | **○ workaround** — goal 进 State TypedDict | **○ workaround** — goal 进首条 published Message | `Agent.goal` + `Task.expected_output` — **唯一一等字段** | `instruction` 字段 — 多步用 `SequentialAgent` 拆 |
| 12 | Exception Handling | `ToolNode` 内置错误处理 + edge 路由到 recovery | `cancellation_token` + `FunctionExecutionResult(is_error=True)` | **○ workaround** — `Task.guardrail` + 重试 | `escalate=True` in `EventActions` — 提前退出 LoopAgent |
| 13 | Human-in-the-Loop | `interrupt()` — 任意 node 暂停，checkpointer 持久化 | `HumanAgent` 作为 peer agent 订阅自己的 topic | `Task(human_input=True)` — 最简单 API | `ApprovalTool` — 让 LLM 决定何时找人 |
| 14 | RAG | retriever tool 或专用 retrieval node | RetrieverAgent 或 vector tool — autogen-ext 生态 | knowledge sources + RAG tool 库（PDFSearchTool 等）— 最丰富 | `VertexAiSearchTool` + 自定义 retrieval tool |
| 15 | A2A | Handoff = state 更新 + conditional edge | **整个 runtime 即 A2A** — 唯一原生 pub-sub | task context 传递；hierarchical 下 manager 中介 | `AgentTool` 调用 或 `sub_agents` 转移 |
| 16 | Resource-Aware Opt. | Performance comparison table（design-time 唯一定量）+ streaming | **○ workaround** — 选轻模型如 `gpt-4o-mini` | `manager_llm` 与 agent LLM 分开 — 重要的角色用强模型 | `LoopAgent(max_iterations=3)` + 每 agent 自选 model |
| 17 | Reasoning | `create_react_agent` + structured output | Agent scratchpad — 推理写进 message 字段（`code_writing_scratchpad`） | 隐式 — 由 `role` / `backstory` 决定推理风格 | LoopAgent Generator → Critic → Refiner — 推理变架构 |
| 18 | Guardrails | Critic node + conditional edge to END | Reviewer agent — `approval='REVISE'` vs `'APPROVE'` | `Task.guardrail` 回调 — **唯一专门字段** | `LoopAgent(exit_condition="PASS")` — 不达标不出循环 |
| 19 | Evaluation | LangSmith tracing + dataset eval — **最成熟** | 结构化日志 `INFO:autogen_core:` — 最原始的 trace 流 | `Task.callback` + crew 输出 + 云端 telemetry | Vertex AI eval + ADK trace events |
| 20 | Prioritization | **○ workaround** — router 函数里写优先级 | **○ workaround** — orchestrator 或 group chat manager 决定 | task list 顺序即优先级；hierarchical 下 manager 排 | **○ workaround** — Coordinator instruction 里写优先规则 |
| 21 | Exploration | **○ workaround** — parallelization 多采样后聚合 | Mixture of Agents — 多 layer worker pool 产生多样性 | **○ workaround** — 多个不同 backstory 的 agent | **○ workaround** — `ParallelAgent` 配差异化 instruction |

**符号说明：**

- 无标记 = 一等 primitive，直接调用
- **○ workaround** = 无一等 primitive，需要用其他原语拼
- **— none** = 框架不提供，需外挂

---

## B.3 Pattern × 框架支持热力图

✓ deep（一等 + 文档充分）／✓ basic（一等但只覆盖基础场景）／○ workaround（需拼装）／— none（无支持）

| # | 模式 | LangGraph | AutoGen | CrewAI | ADK |
|---|---|---|---|---|---|
| 1 | Prompt Chaining | ✓ deep | ✓ deep | ✓ deep | ✓ deep |
| 2 | Routing | ✓ deep | ✓ deep | ✓ basic | ✓ deep |
| 3 | Parallelization | ✓ deep | ✓ basic | ○ | ✓ deep |
| 4 | Reflection | ✓ deep | ✓ deep | ○ | ✓ deep |
| 5 | Tool Use | ✓ deep | ✓ deep | ✓ deep | ✓ deep |
| 6 | Planning | ✓ deep | ✓ basic | ✓ deep | ✓ basic |
| 7 | Multi-Agent | ✓ deep | ✓ deep | ✓ deep | ✓ deep |
| 8 | Memory | ✓ deep | ✓ basic | ✓ deep | ✓ basic |
| **9** | **Learning** | **—** | **—** | **—** | **—** |
| **10** | **MCP** | ✓ basic | ✓ basic | ✓ basic | ✓ deep |
| 11 | Goal Setting | ○ | ○ | ✓ deep | ○ |
| 12 | Exception Handling | ✓ deep | ✓ basic | ○ | ✓ basic |
| 13 | Human-in-the-Loop | ✓ deep | ✓ deep | ✓ basic | ✓ basic |
| **14** | **RAG** | ○ | ○ | ✓ basic | ✓ basic |
| **15** | **A2A** | ○ | ✓ deep | ○ | ✓ basic |
| 16 | Resource-Aware | ✓ basic | ○ | ✓ basic | ✓ basic |
| 17 | Reasoning | ✓ deep | ✓ basic | ○ | ✓ deep |
| 18 | Guardrails | ○ | ○ | ✓ deep | ✓ deep |
| 19 | Evaluation | ✓ deep | ✓ basic | ✓ basic | ✓ basic |
| **20** | **Prioritization** | ○ | ○ | ✓ basic | ○ |
| **21** | **Exploration** | ○ | ○ | ○ | ○ |

**深色高亮（6 行）**：Learning、MCP-as-pattern、RAG、A2A、Prioritization、Exploration 在所有框架都没有完整的一等支持。这意味着：

- **Learning (9)**：四框架全部 **— none**。生产化路径都是 trace 收集 → 离线 fine-tune / prompt-tune → 重新部署。
- **MCP (10)**：四框架都支持，但都是把 MCP 当作 tool-loading 机制，**不是结构性 pattern**。
- **RAG (14)**：没有一个框架把 RAG 当 first-class pattern；所有都把它降级为 tool 或 knowledge source。
- **A2A (15)**：只有 AutoGen 把 A2A 当作核心通信模型；其他都用"agent as tool"或"task context"绕过。**Google A2A 公开协议四个框架都未原生实现。**
- **Prioritization (20)**：四框架都靠把优先级写进 router prompt 或 task 顺序。
- **Exploration (21)**：四框架都靠重用 parallel + reflection 模拟。**Mixture of Agents (AutoGen)** 和 **Tree of Thoughts (LangGraph user code)** 是最常见落地。

**含义：** 如果你的需求落在这 6 个模式上，**不要选框架**，要先想清楚 architecture，框架只是提供并发 / state / messaging 的底座。

---

## B.4 "你想要 X → 选 Y" 决策表

| 你想要 | 选 | 关键理由 |
|---|---|---|
| 显式图、state 可视、design-time cost 数据 | LangGraph | F2 是唯一带量化 model-call / token cost 表的框架文档 |
| 分布式 actor、async pub-sub、可扩到多机 | AutoGen v0.4+ | runtime 即 A2A，原生 distributed agent runtime |
| 最快搭起 role-task 团队、最少代码 | CrewAI | `role` / `goal` / `expected_output` 一等字段，5 行代码起跑 |
| 容器化 orchestration + Google Cloud / Vertex 集成 | Google ADK | `Sequential` / `Parallel` / `Loop` 组合 + Vertex AI eval 一站 |
| 严格的 critic loop / iterative refinement | Google ADK | 唯一的一等 `LoopAgent` + `exit_condition` |
| 强 HITL + checkpointed resume | LangGraph | `interrupt()` + checkpointer 可任意 node 暂停恢复 |
| 把 human 当 peer agent | AutoGen | `HumanAgent` 是订阅自己 topic 的一等 agent |
| RAG-heavy 应用 | CrewAI | knowledge sources + 内置 RAG tool 库最完整 |
| 复杂自定义 graph / 自己想画依赖图 | LangGraph | 唯一暴露 graph-as-code 心智模型 |
| 需要 evaluation / tracing 一站式 | LangGraph (LangSmith) | 文档与 dataset / eval 集成最成熟 |

---

## B.5 Cross-cutting observations

来自 `02_digest/D_frameworks.md`：

1. **三种心智模型互斥**：LangGraph = node 改 state 的 graph；AutoGen = 发 typed message 的 actor；CrewAI = role 执行 task 的 crew；ADK = 装 LlmAgent 叶子的 container。每翻译一个 pattern，告诉读者他当前在哪种模型里。
2. **Loop primitive 是最干净的分水岭**：只有 ADK 有专用 `LoopAgent`。LangGraph 用 conditional edge 拼，AutoGen 用 agent 重新发消息拼，CrewAI 没有 loop primitive。Pattern 4 / 12 / 17 / 18 全部受益于 `LoopAgent`-style 结构 — 这是 ADK 在 iterative refinement 场景的独家优势。
3. **Handoff 语义不互通**：LangGraph handoff = state 更新触发 conditional edge；AutoGen handoff = `delegate_tool` 发到另一个 topic；CrewAI handoff = manager 重新分派；ADK handoff = `sub_agents` AutoFlow 转移 或 `AgentTool` 调用。**它们 cost / observability / resumability 完全不同**，本书每次用 "handoff" 这个词时必须说明在哪个框架语境下。
4. **Pattern 覆盖不对称**：四框架都有 first-class 的 Prompt Chaining / Routing / Tool Use / Reflection / Multi-Agent。**没有任何一个**有 first-class 的 Learning / MCP-as-pattern / Prioritization / Exploration。生产中遇到这四个模式 = 自己写代码。
5. **Cost 表只有 LangGraph 有**：F2 的 "Subagents 4 calls / Handoffs 3 calls / Skills 3 calls / Router 3 calls" 量化表，是四框架中唯一可以在 design time 拿来做决策的 cost 数据。建议本书读者在不知道选哪个 multi-agent 模式时直接抄这张表。

---

# 附录 C：阅读路径推荐

这本手册有 21 章，没人会从头读到尾。下面是 5 条经过验证的阅读路径，按目标场景组织。每条路径列出**章节顺序、一句话理由、估计阅读时间**（按一章约 30 分钟、附录约 10 分钟估算）。最后一节是 "我遇到了 X" → 直接跳到 Y 章的快速索引。

---

## C.1 路径一：新手 — 第一次构建 agent

**目标**：理解 agent 是什么、能跑通一个最小 demo、知道下一步该补什么。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | 0 前言 | 知道 workflow 和 agent 的边界 [A1]，避免一上来就过度工程化 |
| 2 | Ch.1 Prompt Chaining | 90% 真实需求是多步 prompt，不是真 agent |
| 3 | Ch.2 Routing | 当 chain 出现"if 条件"时，你需要的是 router 而不是 chain |
| 4 | Ch.5 Tool Use | 让 LLM 跨出文本边界 — 第一个真正的 agentic 能力 |
| 5 | Ch.4 Reflection | 单步质量差就加 critic loop，最便宜的质量提升 |
| 6 | Ch.8 Memory Management（前半部分：short-term） | 多轮对话基础，别一上来就上长时 memory |
| 7 | Ch.19 Evaluation and Monitoring | **必装**：没有 eval 就不知道是否变好 |
| 附录 | A / B | 装备一张 framework 选型表给自己 |

**估计阅读时间**：约 4.5 小时。  
**输出预期**：能写出一个带 reflection + tool use 的最小 demo，配 1-2 个 eval case。

---

## C.2 路径二：production-ready — demo 已通，要上线

**目标**：把 demo 变成可以放心给真实用户用的系统。重点是**接得住异常、有人兜底、护栏不越界**。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.12 Exception Handling | 上线第一周遇到的所有问题都从这里来 |
| 2 | Ch.13 Human-in-the-Loop | 拦不住的事让人来 — 比想象的更频繁 |
| 3 | Ch.18 Guardrails / Safety | 给 LLM 上输出 schema 和 reject 路径 [A1][O1] |
| 4 | Ch.19 Evaluation and Monitoring（重点：生产 telemetry） | 离线 eval ≠ 上线监控，必须有 trace 流 |
| 5 | Ch.16 Resource-Aware Optimization | 成本会比想象的高 3-10 倍，提前装好开关 |
| 6 | Ch.11 Goal Setting and Monitoring | 明确退出条件，避免 agent 跑飞 |
| 附录 | B（决策表）| 复核当前框架是否还合适 |

**估计阅读时间**：约 4 小时。  
**输出预期**：上线 checklist 上的每一项都有章节对应。

---

## C.3 路径三：multi-agent — 多 agent 协作

**目标**：把单 agent 拆成多 agent，知道何时该拆、怎么拆、怎么通信。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.7 Multi-Agent Collaboration | 先看清四种 collaboration 拓扑（network / supervisor / hierarchical / handoff）[F2] |
| 2 | Ch.6 Planning | 没有 planner 的 multi-agent 等于消息群聊 |
| 3 | Ch.15 Inter-Agent Communication (A2A) | 决定用 AgentTool / Handoff / Pub-sub 哪种通信风格 |
| 4 | Ch.8 Memory Management（重点：shared state / whiteboard） | 多 agent 怎么共享上下文是最大坑 |
| 5 | Ch.20 Prioritization | 多 agent 抢资源 / 抢发言权时需要它 |
| 6 | Ch.16 Resource-Aware Optimization | multi-agent 的 token 用量是单 agent 的 N 倍 — 选不同 model 给不同 role |
| 附录 | A（多 agent 章节关系）+ B（AutoGen vs ADK） | 决定走 pub-sub 还是 container 风格 |

**估计阅读时间**：约 4 小时。  
**输出预期**：能画出 multi-agent 系统的拓扑图 + 通信协议表。

---

## C.4 路径四：lifelong learning — 让 agent 越用越好

**目标**：agent 不止做完任务，还能积累 skill、记住经验、跨 session 复用。Voyager [R10] 和 Generative Agents [R9] 是这条路径的标杆。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.8 Memory Management（重点：long-term + episodic） | 没有长时 memory 谈不上 learning |
| 2 | Ch.9 Learning and Adaptation | 四框架都没 first-class — 学完知道架构怎么自己搭 |
| 3 | Ch.10 MCP | 让 agent 能动态发现工具 — skill library 的基础设施 [A4] |
| 4 | Ch.21 Exploration and Discovery | learning 离不开主动探索新行为 |
| 5 | Ch.11 Goal Setting and Monitoring | 没有目标，"学到了" 也无法判断 |
| 6 | Ch.19 Evaluation and Monitoring | learning loop 的闭环靠 eval 关闭 |
| 附录 | A（依赖矩阵看 9 → 21 → 8 链）| 长链路里别漏环节 |

**估计阅读时间**：约 4 小时。  
**输出预期**：能描述 agent 跨 session 学习的 pipeline（trace → eval → memory update → policy update）。

---

## C.5 路径五：优化已上线的 agent

**目标**：agent 已经在生产跑，要降本、提质、加新能力。**评估先行**：没有数据就别动。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.19 Evaluation and Monitoring | **第一步永远是 measure** — 没有 baseline 改了也不知道是好是坏 |
| 2 | Ch.16 Resource-Aware Optimization | LangGraph 的 cost table [F2] 是设计期最有用的工具 |
| 3 | Ch.20 Prioritization | 拒绝低价值请求，让算力流向高价值 |
| 4 | Ch.8 Memory Management（重点：context pruning） | 90% 的 token 浪费在带太多无用上下文 [A2] |
| 5 | Ch.17 Reasoning Techniques | 把 5 步推理压到 2 步 — 通常 cost 砍半且质量不降 |
| 6 | Ch.4 Reflection | 加 critic loop 提质，但有 model-call cost — 用之前先看 Ch.16 |
| 附录 | B 热力图 | 看是不是该换框架（一般不该，但要确认） |

**估计阅读时间**：约 4 小时。  
**输出预期**：一份带 baseline 数据和改动 ROI 的优化清单。

---

## C.6 症状索引 — "我遇到了 X" 直接跳 Y

不知道按路径读？按下面表查就行。

| 症状 | 直接读 | 配套 |
|---|---|---|
| Token 成本爆炸 | Ch.16 | Ch.8 (context pruning), Ch.6 (减少规划深度) |
| Agent 跑进死循环 | Ch.4（设 `max_iterations`）| Ch.11 (退出条件), Ch.12 |
| 输出质量不稳定 | Ch.4 Reflection | Ch.19 (先 eval), Ch.11 (明确 goal) |
| 长对话忘了早期内容 | Ch.8 Memory | Ch.14 RAG (替代方案), [A2] context engineering |
| 多 agent 互相等待死锁 | Ch.15 A2A | Ch.20 (优先级), Ch.7 (collaboration 拓扑) |
| 用户 / 监管不放行 | Ch.18 Guardrails | Ch.13 HITL, Ch.19 (审计 trace) |
| 工具调用链太长 | Ch.6 Planning | Ch.17 Reasoning (压缩思考步数) |
| 同 prompt 多次结果完全不同 | Ch.3 Parallelization (多采样)| Ch.21 Exploration, Ch.19 (测稳定性) |
| Agent 上线后行为漂移 | Ch.19 Evaluation | Ch.9 Learning (建闭环), Ch.11 (重设 goal) |
| 想接 MCP server | Ch.10 MCP | Ch.5 Tool Use (前置概念), [A4] |
| Coding agent 改坏代码 | Ch.18 Guardrails (强制 schema) | Ch.4 Reflection (review loop), Ch.13 HITL |
| RAG 召回不准 | Ch.14 RAG | Ch.17 (query rewriting), Ch.4 (rerank loop) |
| 想让 agent 学新技能 | Ch.9 Learning | Ch.10 MCP, Ch.21 Exploration, [R10] Voyager |
| Browser / 浏览器 agent 卡死 | Ch.12 Exception | Ch.13 HITL fallback, Ch.16 (超时预算) |
| 多 LLM 投票提升准确率 | Ch.3 Parallelization | Ch.21 Exploration, Ch.4 (聚合判断) |
| 输出格式必须严格 | Ch.18 Guardrails (schema) | Ch.4 Reflection, Ch.19 (case eval) |
| 想做 Tree of Thoughts 风格搜索 | Ch.6 Planning | Ch.3 Parallel, Ch.17 Reasoning, Ch.21 Exploration [R4] |
| 不知道选哪个框架 | 附录 B.4 决策表 | 附录 B.3 热力图 |
| 改完代码不知是否变好 | Ch.19 Evaluation | LangSmith [F1] 或 Vertex AI eval [G1] |
| Agent 行为难以解释 / 审计 | Ch.19 (trace) | Ch.18 (审计 hook), AutoGen 结构化日志 [F3] |

---

# 附录 D：参考文献清单

25 个 primary source，按类型分组。每条给出：**ID / 作者 / 标题 / 年份 / URL / 本手册引用章节 / 一句话评价**。

末尾的 *Further reading* 列出 5 个没用上但值得深入的资源。

---

## D.1 章节骨架 — 白皮书 (1)

### W1 — Gulli, Antonio. *Agentic Design Patterns: A Hands-On Guide* (Springer, 2025-12)

- **Google Doc 预览**（4 页 TOC）：`01_raw/whitebook/W1_agentic_design_patterns_gulli.md`
- **ColtMercer 社区衍生版 21-pattern summaries**：`01_raw/whitebook/W1_coltmercer_summaries.md`
- **被本手册引用**：附录 A (整体 21 章 taxonomy), 全书的章节划分
- **评价**：本手册的脊柱是 Gulli 这本书的 21 章 taxonomy。原书完整版是 Springer 商业版，公开预览只有 4 页 marketing shell，所以章节正文走我们自己的 25 个 source。**推荐读者购买原书**作为本手册的对照参考。

---

## D.2 Tier 1 — Cross-vendor canonical (5)

### A1 — Schluntz, Erik & Zhang, Barry. *Building Effective Agents* (Anthropic, 2024-12-19)

- URL：https://www.anthropic.com/research/building-effective-agents
- **被本手册引用**：前言, Ch.1–7, 附录 A
- **评价**：本手册关于 "workflow vs agent" 的根本区分来自这篇。5 个 pattern primitive (chaining / routing / parallelization / orchestrator-workers / evaluator-optimizer) 是 Part I + Part II 的骨架。**强制必读**。

### A2 — Anthropic. *Effective Context Engineering for AI Agents* (2025-09-29)

- URL：https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- **被本手册引用**：Ch.8 Memory Management
- **评价**：定义了"context engineering" 与 prompt engineering 的边界。memory pruning / 长时窗口经济学的当代标准。

### A3 — Anthropic. *Writing Effective Tools for AI Agents* (2025-09)

- URL：https://www.anthropic.com/engineering/writing-tools-for-agents
- **被本手册引用**：Ch.5 Tool Use
- **评价**：工程角度告诉你 tool 描述、错误信息、命名规则怎么写。比纯学术 ReAct paper 更有 practitioner 价值。

### A4 — Anthropic. *Code Execution with MCP* (2025-11-04)

- URL：https://www.anthropic.com/engineering/code-execution-with-mcp
- **被本手册引用**：Ch.10 MCP
- **评价**：把 MCP 从"协议规范"推进到"code-first orchestration"。读懂这篇才知道 MCP 不只是"另一个 tool 协议"。

### A5 — Anthropic. *Equipping Agents with Skills* (2025-10)

- URL：https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills
- **被本手册引用**：Ch.9 Learning, Ch.16 Resource-Aware Optimization
- **评价**：从 Anthropic 自家产品视角讲 skill abstraction — 与 Voyager [R10] 的学术 skill library 形成对照。

### O1 — OpenAI. *A Practical Guide to Building Agents* (PDF, 2025-03)

- URL：https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf
- **被本手册引用**：Ch.2 Routing, Ch.7 Multi-Agent, Ch.18 Guardrails
- **评价**：OpenAI 官方的 single-agent loop / manager pattern / decentralized handoffs / guardrails 框架。与 A1 互补 — A1 偏 pattern primitive，O1 偏架构 archetype。

### L1 — Weng, Lilian. *LLM Powered Autonomous Agents* (2023-06-23)

- URL：https://lilianweng.github.io/posts/2023-06-23-agent/
- **被本手册引用**：Ch.6 Planning, Ch.4 Reflection, Ch.8 Memory, Ch.5 Tool Use, 附录 A
- **评价**：领域 canonical 综述。"Planning + Reflection + Memory + Tool Use" 四件套的命名定型基本来自这篇。**首读推荐**。

### N1 — Ng, Andrew. *Agentic Design Patterns Part 1* (DeepLearning.AI, 2024-03-27)

- URL：https://www.deeplearning.ai/the-batch/issue-242/
- **被本手册引用**：前言, Ch.4, Ch.5, Ch.6, Ch.7
- **评价**：4-pattern 框架（Reflection / Tool Use / Planning / Multi-Agent）的最知名陈述。短小精悍，适合给非工程师同事入门。

### P1 — Schmid, Philipp. *Zero to One: Learning Agentic Patterns* (2025-05-05)

- URL：https://www.philschmid.de/agentic-pattern
- **被本手册引用**：Ch.1–Ch.7
- **评价**：用 Gemini 代码示例把 A1 + N1 的概念实现一遍。**适合需要可运行代码的读者**作为入门参考。

---

## D.3 Tier 1 — Primary papers (8)

### R1 — Yao, Shunyu et al. *ReAct: Synergizing Reasoning and Acting in Language Models* (2022)

- URL：https://arxiv.org/abs/2210.03629
- **被本手册引用**：Ch.5 Tool Use, Ch.17 Reasoning Techniques
- **评价**：Tool use + reasoning 编织的原型论文。所有 framework 的 `create_react_agent` / agent loop 直接源于此。

### R2 — Shinn, Noah et al. *Reflexion: Language Agents with Verbal Reinforcement Learning* (2023)

- URL：https://arxiv.org/abs/2303.11366
- **被本手册引用**：Ch.4 Reflection, Ch.9 Learning
- **评价**：把 reflection 写进 episodic memory 形成 "verbal RL"。Self-Refine [R6] 的 in-context 版本。

### R3 — Wang, Lei et al. *Plan-and-Solve Prompting* (2023)

- URL：https://arxiv.org/abs/2305.04091
- **被本手册引用**：Ch.6 Planning
- **评价**："先规划再执行" 在 zero-shot 设置下的代表论文。比 CoT 更接近 agent 的运行结构。

### R4 — Yao, Shunyu et al. *Tree of Thoughts: Deliberate Problem Solving with Large Language Models* (2023)

- URL：https://arxiv.org/abs/2305.10601
- **被本手册引用**：Ch.3 Parallelization, Ch.6 Planning, Ch.17 Reasoning, Ch.21 Exploration
- **评价**：树搜索 over thoughts。本手册 4 个章节都引用 — 因为它跨 parallel / planning / reasoning / exploration 四个 pattern 维度。

### R5 — Schick, Timo et al. *Toolformer: Language Models Can Teach Themselves to Use Tools* (2023)

- URL：https://arxiv.org/abs/2302.04761
- **被本手册引用**：Ch.5 Tool Use, Ch.9 Learning
- **评价**：self-supervised tool 学习的开山论文。今天的 fine-tune-for-tool-use pipeline 多是它的延伸。

### R6 — Madaan, Aman et al. *Self-Refine: Iterative Refinement with Self-Feedback* (2023)

- URL：https://arxiv.org/abs/2303.17651
- **被本手册引用**：Ch.4 Reflection
- **评价**：generate → critique → refine 的最简洁陈述。ADK `LoopAgent` 的 Generator-and-Critic 直接是它的 architecture 化。

### R7 — Wu, Qingyun et al. *AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation* (2023)

- URL：https://arxiv.org/abs/2308.08155
- **被本手册引用**：Ch.7 Multi-Agent, Ch.15 A2A
- **评价**：AutoGen framework 的原始论文。读完才理解 AutoGen v0.4+ 为什么坚持 pub-sub actor 模型。

### R8 — Hong, Sirui et al. *MetaGPT: Meta Programming for a Multi-Agent Collaborative Framework* (2023)

- URL：https://arxiv.org/abs/2308.00352
- **被本手册引用**：Ch.7 Multi-Agent, Ch.6 Planning
- **评价**：SOP-encoded 角色装配流水线。CrewAI 的 role + process 设计哲学在精神上接近 MetaGPT。

---

## D.4 Tier 2 — Memory & Learning papers (2)

### R9 — Park, Joon Sung et al. *Generative Agents: Interactive Simulacra of Human Behavior* (2023)

- URL：https://arxiv.org/abs/2304.03442
- **被本手册引用**：Ch.8 Memory, Ch.9 Learning, Ch.11 Goal Setting
- **评价**：memory stream + reflection + planning 三件套在 simulacra 中的完整闭环。memory pattern 教学最常被引用的论文。

### R10 — Wang, Guanzhi et al. *Voyager: An Open-Ended Embodied Agent with Large Language Models* (2023)

- URL：https://arxiv.org/abs/2305.16291
- **被本手册引用**：Ch.9 Learning, Ch.21 Exploration, Ch.8 Memory (skill as memory)
- **评价**：lifelong learning + skill library 的标杆。任何想做 "agent 越用越好" 的人都要读。

---

## D.5 Tier 2 — Frameworks (4)

### F1 — LangGraph. *Agentic Concepts* (官方文档)

- URL：https://langchain-ai.github.io/langgraph/concepts/agentic_concepts/
- **被本手册引用**：Ch.1, Ch.2, Ch.3, Ch.4, Ch.5, Ch.6, Ch.13, Ch.19, 附录 B
- **评价**：LangGraph workflow vs agent 区分、router / tool-calling / ReAct / planning / reflection 概念的官方陈述。

### F2 — LangGraph. *Multi-agent Systems* (官方文档)

- URL：https://langchain-ai.github.io/langgraph/concepts/multi_agent/
- **被本手册引用**：Ch.7, Ch.15, Ch.16 (cost table), 附录 B
- **评价**：四种命名 multi-agent 模式 (Subagents / Handoffs / Skills / Router) 与**唯一的量化 cost 对比表**的出处。

### F3 — AutoGen. *Multi-Agent Design Patterns Intro* (官方文档)

- URL：https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/intro.html
- **被本手册引用**：Ch.1, Ch.4, Ch.7, Ch.15, Ch.21, 附录 B
- **评价**：8 个 core pattern (sequential / group chat / handoffs / MoA / reflection / code exec 等) 的官方 catalog，含 pub-sub 代码示例。

### F4 — CrewAI. *Processes* (官方文档)

- URL：https://docs.crewai.com/en/concepts/processes
- **被本手册引用**：Ch.1, Ch.2, Ch.6, Ch.7, 附录 B
- **评价**：sequential vs hierarchical process 的官方说明。`consensual` process 已规划未实现 — 本附录提醒读者别等。

---

## D.6 Tier 2 — Google ecosystem (1)

### G1 — Google Developers. *Guide to Multi-Agent Patterns in ADK* (2025)

- URL：https://developers.googleblog.com/developers-guide-to-multi-agent-patterns-in-adk/
- **被本手册引用**：Ch.1, Ch.2, Ch.3, Ch.4, Ch.7, Ch.13, 附录 B
- **评价**：Google ADK 的 8 个 multi-agent 模式 (Sequential / Coordinator / Parallel / Hierarchical / Generator-and-Critic / Iterative Refinement / HITL / Composite) 的权威陈述。**Container-type 心智模型的源头**。

---

## D.7 引用统计 — 总览

| 类型 | 数量 | 出处 |
|---|---|---|
| 章节骨架 | 1 | W1 (Gulli + ColtMercer) |
| Cross-vendor canonical | 5 | A1, O1, L1, N1, P1 + A2-A5 共 9 篇 Anthropic 系 |
| Primary papers | 8 | R1-R8 |
| Memory / Learning papers | 2 | R9, R10 |
| Framework docs | 4 | F1-F4 |
| Google blog | 1 | G1 |
| **合计** | **25** | |

---

## D.8 Further reading（没用上，但相关）

下面 5 个资源**没有进入本手册的 25 个 primary source**（理由：内容重复、产品页非 pattern 内容、或属于工具而非 pattern 文档），但对深入研究的读者非常有用。

### FR1 — Gulli, Antonio. *Agentic Design Patterns: A Hands-On Guide* (Springer, 2025-12 print edition)

- **购书链接**（待 Springer 上线）：搜索 ISBN 或 "Gulli Agentic Design Patterns"
- **Save the Children 捐款说明**：Gulli 公开承诺将本书全部版税捐赠给 Save the Children；购书即支持儿童救助。
- **推荐理由**：本手册的 21-章 taxonomy 来源。读完本手册想看原作者的完整叙事，去买这本。

### FR2 — Anthropic. *Claude Agent SDK* (2025)

- URL：https://docs.anthropic.com/claude/docs/claude-agent-sdk（路径待确认）
- **推荐理由**：Anthropic 官方 agent SDK。把 A1-A5 的所有 engineering 实践代码化的最直接产品。如果用 Claude 系列，跳过 LangGraph 直接用它。

### FR3 — OpenAI. *Agents SDK* (2025)

- URL：https://github.com/openai/openai-agents-python
- **推荐理由**：OpenAI 官方 agent SDK。Python 优先、与 GPT-5 / Responses API 深度集成。如果生态在 OpenAI，跳过 AutoGen 直接用它。

### FR4 — LangChain Academy. *Introduction to LangGraph* (免费课程)

- URL：https://academy.langchain.com/courses/intro-to-langgraph
- **推荐理由**：LangGraph 团队官方的免费课程，视频 + 代码 + 作业完整。本手册 Ch.1–7 的 LangGraph 例子全部可以在课里找到可运行版本。

### FR5 — Anthropic. *Model Context Protocol Specification* (官方协议规范)

- URL：https://modelcontextprotocol.io
- **推荐理由**：Ch.10 MCP 的协议规范本体。手册讲 pattern，规范讲 wire format — 想自己写 MCP server 的人必读。

### FR6 — DeepLearning.AI. *Multi AI Agent Systems with crewAI* (短课)

- URL：https://www.deeplearning.ai/short-courses/multi-ai-agent-systems-with-crewai/
- **推荐理由**：CrewAI 官方与 DeepLearning.AI 合作的短课。配合 F4 文档使用，CrewAI 入门最快路径。

---

## 引用格式约定

正文中引用：

- **[A1]** = source ID 引用
- **[A1, p. 12]** = 带页码的引用（仅 PDF source 适用，如 O1）
- **[A1; A2]** = 多 source 并列引用
- 整章主要依赖某 source 时，在章节小节标题旁标注 `(主要 source: A1)`

---


## 后记

本手册由 Claude Code 在 2026-05-24 一次会话中产出，遵循 /learn 六阶段流程（Discover → Fetch → Digest → Outline → Fill in → Refine）。共调用 25 个 primary sources，约 1.4MB 原始材料。

21 模式分类与命名来自 Antonio Gulli《Agentic Design Patterns: A Hands-On Guide to Building Intelligent Systems》— 该书 2025 年 12 月由 Springer 出版，作者将印刷版稿酬全数捐赠 Save the Children。本手册仅借用其 21 章作为目录结构，所有内容来自其他公开的一手资料，不含书的原文。如需深入阅读 Gulli 书本身，建议通过正版渠道（Springer / Amazon / Apple Books）购买。

