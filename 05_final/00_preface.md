
> [← 返回总索引](README.md)

## 本部分目录

- [前言：这本手册是什么，以及怎么读它](#前言：这本手册是什么，以及怎么读它)

---

# Agent 设计模式手册

**21 个核心模式的中文系统指南**

> 本手册的章节结构借用 Antonio Gulli《Agentic Design Patterns》的目录，但内容不引用书的原文。
> 实质内容来自 25 份独立的一手资料：5 篇跨厂商权威文（Anthropic / OpenAI / Lilian Weng / Andrew Ng / Schmid）、10 篇原始论文（ReAct / Reflexion / Plan-and-Solve / ToT / Toolformer / Self-Refine / AutoGen / MetaGPT / Generative Agents / Voyager）、4 份框架文档（LangGraph / AutoGen v0.4+ / CrewAI / Google ADK）、1 篇 Google 官方博客。

整理日期：2026-05-24

---

## 目录

- [前言：这本手册是什么，以及怎么读它](#前言：这本手册是什么，以及怎么读它)

**Part I — 工作流模式（Workflow Patterns）**

- [Ch.1 Prompt Chaining 提示链](#ch1-prompt-chaining-提示链)
- [Ch.2 Routing 路由](#ch2-routing-路由)
- [Ch.3 Parallelization 并行化](#ch3-parallelization-并行化)

**Part II — 自主行动模式（Agentic Patterns）**

- [Ch.4 Reflection 反思](#ch4-reflection-反思)
- [Ch.5 Tool Use 工具调用](#ch5-tool-use-工具调用)
- [Ch.6 Planning 规划](#ch6-planning-规划)
- [Ch.7 Multi-Agent Collaboration 多 Agent 协作](#ch7-multi-agent-collaboration-多-agent-协作)

**Part III — 状态与知识层（State & Knowledge）**

- [Ch.8 Memory Management 记忆管理](#ch8-memory-management-记忆管理)
- [Ch.9 Learning and Adaptation 学习与自适应](#ch9-learning-and-adaptation-学习与自适应)
- [Ch.10 Model Context Protocol (MCP) 模型上下文协议](#ch10-model-context-protocol-mcp-模型上下文协议)
- [Ch.11 Goal Setting and Monitoring 目标设定与监控](#ch11-goal-setting-and-monitoring-目标设定与监控)
- [Ch.14 Knowledge Retrieval (RAG) 知识检索](#ch14-knowledge-retrieval-rag-知识检索)

**Part IV — 可靠性层（Reliability）**

- [Ch.12 异常处理（Exception Handling and Recovery）](#ch12-异常处理exception-handling-and-recovery)
- [Ch.13 人工介入（Human-in-the-Loop）](#ch13-人工介入human-in-the-loop)
- [Ch.18 安全护栏（Guardrails）](#ch18-安全护栏guardrails)
- [Ch.19 评估与监控（Evaluation and Monitoring）](#ch19-评估与监控evaluation-and-monitoring)

**Part V — 高级与运营（Advanced & Operational）**

- [Ch.15 Agent 间通信（A2A）](#ch15-agent-间通信a2a)
- [Ch.16 资源感知优化](#ch16-资源感知优化)
- [Ch.17 推理技术](#ch17-推理技术)
- [Ch.20 优先级](#ch20-优先级)
- [Ch.21 探索与发现](#ch21-探索与发现)

**附录**

- [附录 A：21 模式关系图与索引](#附录-a：21-模式关系图与索引)
- [附录 B：四大框架对比速查表](#附录-b：四大框架对比速查表)
- [附录 C：阅读路径推荐](#附录-c：阅读路径推荐)
- [附录 D：参考文献清单](#附录-d：参考文献清单)

---



# 前言：这本手册是什么，以及怎么读它

## 0.1 为什么会有这本手册

2024 年到 2025 年之间，"agent" 这个词从科研黑话变成了所有 SaaS 路演的标配。每家厂商都在出 framework，每位 thought leader 都在列 pattern，但术语彼此打架，定义彼此漂移：Anthropic 说 "evaluator-optimizer"，OpenAI 说 "handoff"，Andrew Ng 说 "reflection"，学术圈说 "Self-Refine / Reflexion / CRITIC"——四个名字指着同一件事，背后却各自带着不同的隐含语义。

对一个工程师而言，最大的痛苦不是不知道某个 pattern 怎么实现，而是不知道**自己看的两篇文章到底是不是在说同一个东西**。本手册的存在就是为了消除这种术语熵：用 21 个固定 slot 收纳已经在生产中验证过的模式，逐个标明它的别名、它最早的 paper、它在四大主流 framework 里的 primitive，以及它最容易踩坑的地方。

读完之后你应该能做到三件事：

1. 看到一篇新 agent 文章时，能在 30 秒内把它的术语映射到这 21 个 slot 之一；
2. 设计一个新系统时，能从 "augmented LLM → workflow → single agent → multi-agent" 这条复杂度阶梯上找到刚好够用的那一层，不多不少；
3. 调试一个失效的 agent 时，能根据症状反查回某个具体 pattern 的"常见坑"清单。

## 0.2 21 模式的来源与本手册的立场

21 个模式的命名沿用 Antonio Gulli 的 *Agentic Design Patterns*（Google Distinguished Engineer，Springer 2025-12 出版，版税捐赠 Save the Children）。这是目前唯一一份对 agent design pattern 做系统命名的工程读物。本手册借用其 21 章结构作为目录，但**不引用书的原文内容**——版权所限，且原书面向更广的 enterprise 读者，深度与代码密度都不够工程化。

实质内容来自另外 25 份独立的一手资料：

- **5 篇跨厂商权威文**：Anthropic 三篇（Building Effective Agents、Effective Context Engineering、Writing Effective Tools）、OpenAI 的 Practical Guide to Building Agents、Lilian Weng 的 LLM Powered Autonomous Agents、Andrew Ng 的 Reflection 科普、Philipp Schmid 的 Zero to One: Learning Agentic Patterns；
- **10 篇原始 paper**：ReAct、Reflexion、Plan-and-Solve、Tree of Thoughts、Toolformer、Self-Refine、AutoGen、MetaGPT、Generative Agents 等；
- **4 个 framework 文档**：LangGraph、AutoGen v0.4+、CrewAI、Google ADK；
- **额外深度补充**：Anthropic 的 MCP Code Execution 文 [A4]、Skills 文 [A5]、Sub-agent context-isolation 文 [A2]。

所有引用都用方括号短代号标注，例如 [A1] 指 Anthropic Building Effective Agents、[R6] 指 Self-Refine paper。每个数字（accuracy、token 数、pp 差）都带 source 标记，便于你回到原文核对。

本手册的立场只有三条：

- **能用一个 LLM call 解决就别上 agent**——这是 Anthropic [A1]、OpenAI [O1]、Schmid [P1] 罕见一致的判断；
- **能用 workflow 解决就别上 dynamic agent**——control flow 写在代码里永远比写在 prompt 里可调试；
- **能用更少 tool 就别加更多 tool**——A3 的核心论点是 tool 数量与 agent 表现是 U 形曲线，超过某个临界点会快速劣化。

如果你读完这本书只记住三句话，请记住这三句。其余 21 章只是把它们展开成具体的实现细节。

## 0.3 Workflow vs Agent：本书的核心分类

这是整个领域最基本的两类区分，任何讨论之前都得先把它讲清。Anthropic [A1] 给出的定义最干净：

> **Workflow** = systems where LLMs and tools are orchestrated through **predefined code paths**.
> **Agent** = systems where LLMs **dynamically direct their own processes and tool usage**, maintaining control over how they accomplish tasks.

翻译成中文工程术语：

| | Workflow | Agent |
|---|---|---|
| 控制流由谁决定 | 代码（硬编码 if/else、graph edge、task list） | LLM（每一步问模型 "下一步做什么"） |
| 可预测性 | 高，行为可静态分析 | 低，每次运行的轨迹可能不同 |
| 调试成本 | 低，标准的应用调试 | 高，需要 trace 每一步 prompt/tool 输出 |
| 单次成本 | 可预算 | 不可预算（loop 次数由模型决定） |
| 适合场景 | 步骤已知、分支可枚举 | 步骤未知、需要根据环境反馈调整 |

21 个模式可以沿这条主线分层排序：

- **Part I 工作流模式**（Ch.1–3）：Prompt Chaining、Routing、Parallelization。控制流完全在代码里，LLM 只是被 orchestrate 的纯函数组件。这部分占了所有"看起来像 agent 的应用"中的 80%——而且大多数情况下它们就够了。
- **Part II 自主行动模式**（Ch.4–7）：Reflection、Tool Use、Planning、Multi-Agent Collaboration。LLM 开始自己决定下一步：是否继续 iterate、调哪个 tool、把任务拆成几步、调用哪个其他 agent。这里的强大与脆弱是同一枚硬币的两面。
- **Part III–V**（Ch.8–21）：状态与知识层、可靠性层、高级与运营。这些是横切关注点（cross-cutting concerns），既服务 workflow 也服务 agent，但在 agent 场景里更不可或缺。

A2 给出的 mental check：**如果你能画出一张 nodes-and-edges 的图，每个 node 都是固定的 LLM call，每条 edge 都是确定的转移——那你做的是 workflow，不是 agent。Agent 的 graph 是运行时长出来的。**

## 0.4 一张图：复杂度阶梯

A1、O1、P1 罕见一致地收敛到同一条阶梯（这是本手册最值得记住的一张图）：

```
Level 1: Single LLM call with prompting
         |
         v
Level 2: Augmented LLM   (tools + retrieval + memory)
         |
         v
Level 3: Workflow        (Prompt Chaining / Routing / Parallelization / Reflection)
         |               -- control flow lives in code
         v
Level 4: Single Agent    (tool-use loop with model-driven control)
         |               -- control flow lives in the LLM
         v
Level 5: Multi-Agent     (Manager pattern or Decentralized swarm)
         |
         v
[ rarely justified — extreme observability cost ]
```

三条工程纪律：

1. **不要跳级。** Level 1 没穷尽时不要上 Level 2；Level 3 没穷尽时不要上 Level 4。
2. **每升一级，cost / latency / 不可预测性都翻倍以上**，而准确率提升通常是亚线性的。
3. **Multi-agent 是逃生口不是入口。** O1 原话："Maximize a single agent's capabilities first... Don't jump to multi-agent prematurely." 实际经验是，当 prompt 长到 3000 字、tool 数 >15 且有明显语义重叠、或控制流出现深度嵌套 if/else 时，才考虑拆 agent。

A1 的另一句金句也属于这一节：

> "Maintain simplicity. Prioritize transparency. Carefully craft your agent-computer interface (ACI)." [A1]

这三条不是建议，是设计哲学。每次写完一个新功能，回头审视它们三个有没有被违反——大多数 agent bug 都源于其中之一被悄悄破坏了。

## 0.5 命名重映射表

这是本手册最 load-bearing 的一节。下表给出跨厂商的术语对照，每次你在某篇文章里看到左列任何一个名字时，可以立刻查到它实质是哪个 pattern。

| 你看到的术语 | 实质是 | 出处 | 本手册章节 |
|---|---|---|---|
| Reflection | Generate-critique-regenerate 循环 | Andrew Ng [N1]、Schmid [P1] | Ch.4 |
| Evaluator-Optimizer | 同上 | Anthropic [A1] | Ch.4 |
| Self-Refine | 单 LLM 三角色（generator / feedback / refine）实现的 reflection | Self-Refine paper [R6] | Ch.4 |
| Reflexion | Reflection + episodic memory + 失败检测启发式 | Reflexion paper [R2] | Ch.4 |
| CRITIC | 用外部 tool 验证 LLM 输出后再反思 | 学术 | Ch.4 |
| Planning | 分解任务为多步 | Andrew Ng [N1]、Schmid [P1] | Ch.6 |
| Orchestrator-Workers | 分层 planning：中心 LLM 动态分解 + 委派 | Anthropic [A1] | Ch.6 |
| Task Decomposition | Planning 的学术叫法 | Lilian Weng [L1] | Ch.6 |
| Plan-and-Solve | Zero-shot trigger 的 planning | PS paper [R3] | Ch.6 |
| Tree of Thoughts | Planning 的树搜索变体 | ToT paper [R4] | Ch.6 / Ch.17 |
| Chain of Thought | 单 LLM 的 step-by-step 推理 | CoT paper、Weng [L1] | Ch.17 |
| Handoff | Receiver 是 agent 的 routing；transfer of control + state | OpenAI [O1]、Schmid [P1] | Ch.2 / Ch.7 / Ch.15 |
| Tool Use | LLM 调外部函数 | 全员通用 | Ch.5 |
| Function Calling | OpenAI 对 tool use 的实现叫法 | Schmid [P1]、OpenAI 文档 | Ch.5 |
| MRKL | 早期对 tool use 的命名（router + expert modules） | 历史，Weng [L1] | Ch.5 |
| Sub-agent | 主 agent 委派给隔离 context 的子 agent，做 context isolation | Anthropic [A2] | Ch.3 / Ch.7 |
| Manager pattern | Agents-as-tools 的多 agent 拓扑 | OpenAI [O1] | Ch.7 |
| Decentralized / Swarm | Agents-as-peers，通过 handoff 切换 | OpenAI [O1]、Schmid [P1] | Ch.7 |
| Mixture of Agents | AutoGen 对并行多 agent 的命名 | AutoGen F3 | Ch.3 / Ch.6 |
| ReAct | Thought-Action-Observation tool loop | ReAct paper [R1] | Ch.5 / Ch.17 |
| Augmented LLM | LLM + tools + retrieval + memory 的组合体 | Anthropic [A1] | Level 2，全书前置 |

每章会在开头复述本表的相关行，所以你不必现在背下来，只需要知道**这个映射表存在**，等遇到术语冲突时翻回来查。

## 0.6 怎么读这本手册：三种路径

**路径 A — 系统学习者（推荐第一次读）**

按目录顺序读 前言 → Part I → Part II → Part III → Part IV → Part V。每章读完做以下三件事：(1) 默写本章的"一句话定义"；(2) 在本章末尾的"何时不该用"和"常见坑"里挑一条贴到你的项目 readme 里；(3) 把本章对应的 framework 代码片段在本地跑一遍——不要只读不写。预计 12-15 小时读完，但建立的心智模型可以服役 2-3 年。

**路径 B — 用例驱动者（你已经有一个具体任务要做）**

跳到附录 C 的"用例索引"，按你的任务类型反查需要的 pattern 组合。例如：

- "我要做一个长文档摘要系统" → Ch.3 Parallelization（map 阶段） + Ch.1 Prompt Chaining（reduce 阶段）；
- "我要做一个客服路由系统" → Ch.2 Routing + Ch.13 HITL（高风险 action） + Ch.18 Guardrails；
- "我要做一个 coding agent" → Ch.5 Tool Use + Ch.4 Reflection（test → fix 循环） + Ch.8 Memory + Ch.12 Exception Handling。

读对应章节，写 prototype，遇到瓶颈再回主索引扩展。

**路径 C — Framework 选型者（你在为团队挑 framework）**

先读附录 B"四大框架对比速查表"，然后回到 D digest 章末尾的"4 个 framework profile"段落。挑选时记住两条经验：

- LangGraph 适合**已经习惯把系统画成图**的团队（infra 工程师友好）；
- AutoGen 适合**喜欢 actor model / 异步 message passing** 的团队（分布式部署友好）；
- CrewAI 适合**团队成员不全是工程师**、希望用 role + task 这种偏自然语言的方式描述系统的场景；
- ADK 适合**完全在 GCP 上**、希望少写 glue code 的团队。

不存在"最好的 framework"——只存在与你团队 mental model 最贴合的 framework。A1 的暗示比这更激进：**很多 pattern 用 50 行 Python 就能写完，framework 反而会把底层 prompt 隐藏起来妨碍你 debug。** 在 prototype 阶段建议先不用 framework，等结构稳定再迁移。

## 0.6.5 给不同读者的具体建议

**给 backend 工程师：** 你已经熟悉 RPC、queue、state machine——agent 系统对你而言只是把"确定性 RPC 接收方"换成了"非确定性 LLM 接收方"。你最容易低估的是非确定性带来的可观测性挑战：日志要做到能完整 replay 一次 agent 决策、能 diff 两次 prompt 的差异、能聚合 token 消耗到具体 user/session/feature 维度。先重点读 Ch.5（Tool Use 的 ACI 设计）、Ch.12（异常处理）、Ch.19（评估监控）。

**给 ML 工程师：** 你已经熟悉 evals、ablation、prompt engineering——agent 系统对你而言把"single-call eval"扩展到了"trajectory eval"。你最容易低估的是工程纪律的重要性：80% 的 agent 失败不是模型不够强，是 tool 设计糟糕、context 管理糟糕、错误处理糟糕。先重点读 Ch.4（Reflection 的退化失败模式）、Ch.8（Memory 的 compaction 策略）、Ch.16（Resource 优化）。

**给 PM / 产品经理：** 你需要的是"什么时候用 agent，什么时候不用"的判断框架。前言的复杂度阶梯就是给你的——记住每升一级 cost 翻倍、可预测性减半。如果你的需求 90% 是固定流程 + 10% 边角，强烈建议 workflow + 人工兜底，不要被销售忽悠上 fully autonomous agent。

**给学生 / 研究者：** B 类章节的 paper 引用是你的入口。可以倒着读：先看附录 D 的 paper 列表挑感兴趣的，看完原文回来看对应章节的工程转译，对比"研究者的语言"vs"工程师的语言"差距。

## 0.7 关于引用和数字

本手册的每个 specific claim 都标了 source。规则：

- `[A1]`、`[O1]` 等：cross-vendor 文档；详见附录 D；
- `[R1]`、`[R2]` 等：原始 paper；
- `[F1]`、`[F4]` 等：framework 文档；
- 数字一律带 source（如 "Self-Refine GPT-4 dialogue task: 25.4% → 74.6% preference (+49.2pp) [R6]"）；
- 直接引文用 `> "..."` 加 source 标注。

如果某处没有 source 标注，那是手册作者自己的工程判断，请自行打折。

## 0.8 不在本手册的内容

为避免页数失控，以下话题被刻意排除：

- **Prompt engineering 基础**（CoT 的提示模板、few-shot 写法）——见 Lilian Weng 的 Prompt Engineering 文；
- **特定模型的 capability 差异**（GPT-5 vs Claude 4.5 vs Gemini 2.5 谁更强）——这些数字过期太快；
- **Production deployment**（auth、quota、cold start）——属于 MLOps 范畴；
- **特定垂直领域**（coding agent、legal agent、medical agent 的 domain prompt）——只在举例时附带提及。

本手册关心的是"骨架"层的设计模式，不是"皮肤"层的实现细节。

---

读到这里你已经知道这本手册是什么、为什么这么写、怎么读。接下来从 Part I 第一章开始——也是整个体系里最简单、最常被忽视、却最能解决实际问题的那个模式：**Prompt Chaining**。


---

