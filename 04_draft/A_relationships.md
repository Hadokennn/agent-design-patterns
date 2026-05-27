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
