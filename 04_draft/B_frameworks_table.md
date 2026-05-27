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
