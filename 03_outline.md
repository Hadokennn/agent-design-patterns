# Outline — Agent 设计模式手册（中文系统指南）

> 工作文档。给 Phase 4 chapter drafter 用。
> 每章写明：目标 / 关键 sources / 必含金句与数字 / 必含示例 / 必含坑 / 与其他章的引用。

---

## 全书结构

```
0. 前言 (~3000字)
   0.1 这本手册是什么
   0.2 21 个模式的来源 / Gulli 框架 / 本手册的立场
   0.3 怎么读这本手册（三种路径）
   0.4 一张图：复杂度阶梯
   0.5 命名重映射表（跨厂商术语对照）

Part I  工作流模式 (3 章)            — 由代码驱动 LLM
Part II 自主行动模式 (4 章)          — 由 LLM 驱动控制流
Part III 状态与知识层 (5 章)
Part IV 可靠性层 (4 章)
Part V 高级与运营 (5 章)

A. 21 模式关系图
B. 四大框架对比速查表
C. 阅读路径推荐
D. 参考文献
```

---

## 0. 前言

**目标：** 给读者立住"读它干嘛"的回答；告诉他们这本手册的 spine（Gulli 21 章）和血肉（25 个独立 primary sources）来自哪里；摆明 workflow vs agent 这条主轴；提供命名映射避免术语混乱。

**关键 sources：** A digest 全文（cross-cutting insights section 重点）；ColtMercer README（pattern relationships 图）

**必含内容：**

- **来源与立场：** 21 模式名称来自 Antonio Gulli《Agentic Design Patterns》（Google Distinguished Engineer，2025-12 Springer 出版，royalties → Save the Children）。本手册的脉络借用其 21 章 spine，但内容**不引用书的原文**（版权所限），改由 5 篇跨厂商权威文（Anthropic / OpenAI / Lilian Weng / Andrew Ng / Schmid）、10 篇原始 paper、4 个框架文档共同构建。
- **Workflow vs Agent 分野（必须前置讲清）：** 引 A1 原话。Workflow = predefined code paths with LLM steps；Agent = LLM dynamically directs its own processes and tool usage. 21 个模式可以沿这条主轴排序，且 Part I/II 的划分正是这条线。
- **复杂度阶梯（A1 + O1 + P1 都收敛的观点）：** 单 LLM call → augmented LLM (tools+retrieval+memory) → workflow (chain/route/parallel/reflect) → single agent (tool loop) → multi-agent (manager/swarm). 所有 source 都说"不要跳级"。
- **命名重映射（critical for the reader）：**
  - Reflection (Ng/P1) = Evaluator-Optimizer (A1) = Self-Refine/Reflexion/CRITIC (academic)
  - Planning (Ng/P1) = Orchestrator-Workers (A1) when hierarchical = Task Decomposition / CoT / ToT (L1) when single-agent
  - Handoff (O1/P1) ⊂ Routing (A1) when receivers are agents
  - Tool Use = Function Calling (P1) = MRKL (L1, historical)
- **怎么读：** 三条路径 — (1) 从前言+Part I 顺序读建立完整心智模型；(2) 直接跳到用例索引按需查阅；(3) 想理解某个框架先读对应附录 B 表格再回章节。

**金句：**
> "Maintain simplicity. Prioritize transparency. Carefully craft your agent-computer interface (ACI)." — Anthropic [A1]

> "Many patterns can be implemented in a few lines of code... Frameworks often create extra layers of abstraction that can obscure the underlying prompts." [A1]

---

# Part I — 工作流模式（Workflow Patterns）

> 共同特征：控制流由**代码**决定，LLM 是被 orchestrate 的组件。可预测、可调试、便宜。

## Ch.1 Prompt Chaining 提示链

**目标：** 让读者理解为什么"一个大 prompt → 拆成多个小 prompt 串起来"几乎总是赢；学会用 gates 防止漂移；理解和后续 Reflection / Planning 的差异。

**关键 sources：** A_cross_vendor 的 Pattern 1；A1 原文（gates 概念图）；P1（结构化 I/O 契约）；ColtMercer 01

**必含金句：**
> "The main goal is to trade off latency for higher accuracy, by making each LLM call an easier task." [A1]

**必含结构：**

- 文本架构图（线性 N 个 LLM 节点，节点之间可插 gate）
- 输入/输出契约：每步用 JSON schema（P1 强调）

**必含示例（伪代码 Python，框架无关）：**
```python
def write_localized_article(topic, target_lang):
    outline = llm(f"Write an outline for: {topic}", schema=Outline)
    if not outline_valid(outline):           # gate
        outline = llm("Fix this outline...", schema=Outline)
    draft = llm(f"Write article from outline: {outline}", schema=Article)
    translated = llm(f"Translate to {target_lang}: {draft}")
    return translated
```

**框架对比表：** 直接用 D_frameworks Pattern 1 整段（LangGraph add_edge / AutoGen 发布订阅 / CrewAI Process.sequential / ADK SequentialAgent + output_key）。Key difference 一句话点出 4 种心智模型。

**坑：**
- 链太长 → 累积误差。每步 90% 准确 × 5 步 = 59%。
- 错把分叉逻辑塞进 chaining → 应该用 Routing
- 中间步骤不做 schema validation → 一步错全错
- 把 LLM 用作纯转换器（其实应该用确定性代码）

**何时不该用：** 任务真的就一步搞定 / 需要动态分支 / 步骤之间相互依赖（应该用 Planning）

**与其他模式关系：** 是 Planning 的退化情形（plan 是固定的）；是 Reflection 的 backbone（生成-评审-修正本身就是 chain）

---

## Ch.2 Routing 路由

**目标：** 理解 router + registry 的分离；理解 routing 不仅是 "dispatch"，也是 cost-tiering 工具；理解 Routing 和 Handoff 的关系。

**关键 sources：** A_cross_vendor Pattern 2；A1（cost-tiering 角度 — Haiku vs Sonnet）；O1（handoff = agent-receiver routing）；ColtMercer 02

**必含金句：**
> "Without this workflow, optimizing for one kind of input can hurt performance on other inputs." [A1]

**必含结构：** 
- 架构图：router + N 个下游 handler + fallback
- 三种 router 实现：LLM classifier / embedding NN / 规则

**必含示例：**
```python
ROUTES = {
    "billing": (billing_agent, cheap_model),
    "tech":    (tech_agent,    powerful_model),
    "general": (general_agent, cheap_model),
}
def route(user_msg):
    intent = llm(f"Classify intent (billing|tech|general): {user_msg}",
                 model=cheap_classifier)
    handler, model = ROUTES.get(intent.lower(), ROUTES["general"])  # fallback
    return handler(user_msg, model=model)
```

**框架对比：** D Pattern 2（LangGraph add_conditional_edges / AutoGen delegate_tools / CrewAI hierarchical manager / ADK Coordinator with sub_agents）

**坑：**
- 没有 fallback，置信度低时随机分到错地方
- Router 本身用了过强的模型（router 的设计目标就是便宜快）
- 把"分类"和"执行"耦合在一起做（违反 separation of concerns）
- 新增 specialist 需要改 router 代码（应该用 capability registry）

**何时不该用：** 所有路径处理方式相同（无意义）；下游 specialist < 2 个

**与其他模式关系：** Routing 是 Multi-Agent 的入口；Routing 处理简单分发，Planning 处理多步分解；Handoff = receiver 是 agent 的 Routing

---

## Ch.3 Parallelization 并行化

**目标：** 区分 Sectioning（分而治之）vs Voting（共识/多样性）；理解 sub-agent fan-out 作为 context-isolation 策略（不止是降延迟）。

**关键 sources：** A_cross_vendor Pattern 3；A1（sectioning + voting）；A2（sub-agent context-isolation，关键）；P1；ColtMercer 03

**必含金句：**
> "Each subagent might explore extensively, using tens of thousands of tokens or more, but returns only a condensed, distilled summary of its work (often 1,000-2,000 tokens)." [A2]
> "LLMs generally perform better when each consideration is handled by a separate LLM call." [A1]

**必含结构：**
- 两种范式图：Sectioning（不同任务并发）vs Voting（同任务并发取共识）
- Sub-agent 模式作为第三种（A2 的关键贡献）

**必含示例：**
```python
# Sectioning
async def review_code(diff):
    results = await asyncio.gather(
        llm(f"Review for security: {diff}"),
        llm(f"Review for style: {diff}"),
        llm(f"Review for performance: {diff}"),
    )
    return aggregate(results)

# Voting
async def safety_check(content, votes=5):
    judgments = await asyncio.gather(
        *[llm(f"Is this safe? {content}", model=cheap) for _ in range(votes)]
    )
    return majority(judgments)
```

**框架对比：** D Pattern 3（LangGraph Send API 动态 / AutoGen 隐式 pub-sub / CrewAI 没有 / ADK ParallelAgent 静态）

**坑：**
- 任务其实不独立（worker 之间需要协调）
- 没考虑 rate limit，并行 50 个直接 throttle
- Aggregator 设计糟糕，遇到冲突时不知道用哪个
- 没用 structured output → 聚合代码巨复杂
- 把 Parallelization 用成"反复采样取最好" — Self-Consistency，本质是 Voting 子集

**何时不该用：** 任务真的有顺序依赖；只有 1-2 个 worker（开销大于收益）；聚合逻辑比 LLM 调用本身还贵

**与其他模式关系：** Parallelization 是 Multi-Agent 的核心机制（ParallelAgent）；是 Reflection 的反面（Reflection 是顺序迭代）；A2 的 sub-agent 角度让它与 Memory Management、Resource Optimization 紧密相连

---

# Part II — 自主行动模式（Agentic Patterns）

> 共同特征：LLM 自己决定下一步做什么（包括是否继续）。强大但有 compounding error 风险，必须配套 Guardrails + Evaluation。

## Ch.4 Reflection 反思

**目标：** 把"Reflection / Evaluator-Optimizer / Self-Refine / Reflexion"统一成一个模式，讲清各自的差异；强调"feedback 必须 specific & actionable"是 load-bearing component；标出 self-evaluation blindness 这个根本风险。

**关键 sources：** 
- A_cross_vendor Pattern 4（统一命名）
- B_papers Pattern R2 Reflexion（episodic memory）, R6 Self-Refine（single-LLM 三角色）
- N1 Andrew Ng（4 patterns 系列，最早把这个概念推开的科普）
- ColtMercer 04

**必含金句：**
> "What if you automate the step of delivering critical feedback, so the model automatically criticizes its own output and improves its response?" [N1]
> "Self-Refine: feedback must be specific and actionable — generic feedback loses most of the gain." [R6]

**必含数字：**
- Self-Refine GPT-4 Dialogue Response: 25.4% → 74.6% preference (+49.2pp)
- Reflexion HumanEval pass@1: 91.0% vs 80.1% baseline
- Self-Refine 在数学推理上几乎无效（+0.2pp）— 模型识别不出自己算错了（94% feedbacks 是 "everything looks good"）

**必含结构：**
- 三种实现：
  1. 单 LLM 三角色（Self-Refine）
  2. Generator + Critic 两 agent（A1 evaluator-optimizer）
  3. Actor + Evaluator + Self-Reflection LM with episodic memory（Reflexion）
- 退出条件：max iterations / PASS signal / 改进幅度 < threshold

**必含示例（Self-Refine 风格）：**
```python
def self_refine(task, max_iter=4):
    draft = llm(generator_prompt + task)
    history = [(draft, None)]
    for _ in range(max_iter):
        feedback = llm(critic_prompt + task + draft)
        if "APPROVED" in feedback: break
        draft = llm(refine_prompt + task + format(history) + feedback)
        history.append((draft, feedback))
    return draft
```

**框架对比：** D Pattern 4（LangGraph evaluator-optimizer 边 / AutoGen pub-sub Coder-Reviewer / CrewAI 无 loop 原语 / ADK LoopAgent 是唯一一等公民）

**坑（这章最重要）：**
- **Self-evaluation blindness：** 模型识别不出自己错的领域（数学、代码 edge case）→ reflection 是 no-op。**对策：** 用外部 verifier（unit test、计算器、search 验证）。
- **Generic feedback：** "this could be better" → 改进消失。Critic 必须给具体 + 可执行的修改。
- **Cost explosion：** 每轮历史追加，token 线性增长
- **Repetitive loops：** generator 改不动，反复输出相同/相似内容
- **被烂 critic 带偏：** critic 自己有错，refine 越改越远

**何时不该用：** 任务有明确客观正确答案且可以用代码验证（直接用 verifier loop，不需要 LLM critic）；任务延迟敏感（每轮 1-2x cost）

**与其他模式关系：** Reflection 是 Reasoning Techniques 的特例；是 Memory Management 的应用（Reflexion 把反思存进 episodic memory）；可以是 Guardrails 的实现机制（reviewer agent 同时担任 guardrail）

---

## Ch.5 Tool Use 工具调用

**目标：** 这是全书最重要的章节之一。讲清 Tool Use 不只是"绑函数"，而是 **ACI (Agent-Computer Interface) 设计哲学**。强调"build fewer, consolidated tools"、token-efficient response、namespacing、semantic IDs。引入 code-execution-as-tool 范式（A4 MCP）。

**关键 sources：**
- A_cross_vendor Pattern 5（最深的一个章节）
- A3 Anthropic Writing Tools（这是 5000 字 ACI manifesto）
- B_papers R1 ReAct（agent loop foundation）, R5 Toolformer（self-supervised tool use）
- C_papers A4 MCP（code execution）, A5 Skills
- ColtMercer 05

**必含金句：**
> "Tools are a new kind of software which reflects a contract between deterministic systems and non-deterministic agents." [A3]
> "If a human engineer can't definitively say which tool should be used in a given situation, an AI agent can't be expected to do better." [A3]
> "Put yourself in the model's shoes. Is it obvious how to use this tool, based on the description and parameters?" [A1]

**必含数字：**
- A4 example: Google Drive → Salesforce 工作流 **150k tokens → 2k tokens (98.7% 削减)** when 切换到 code execution
- A3: Slack tool concise vs detailed response_format → 3x token saving
- R5 Toolformer 6.7B 在数学/QA 超过 GPT-3 175B（in-context tool use 的威力）

**必含结构：**
- 三类 tools (O1)：Data tools / Action tools / Orchestration tools (agents-as-tools)
- ACI 设计 5 原则（A3）：
  1. **Build for affordances, not 1-to-1 API wrapping** — `get_customer_context` 优于 `get_customer_by_id + list_transactions + list_notes`
  2. **Token-efficient response** — pagination / filtering / truncation / response_format enum
  3. **Namespacing** — `slack__send_message` 优于 `send_message`
  4. **Semantic identifiers over UUIDs** — 返回名字而非 ID 降幻觉
  5. **Helpful error messages** — actionable，不要 stack trace

**必含示例（ReAct loop 风格 + Anthropic tool spec）：**
```python
TOOLS = [
    {
      "name": "search_orders",
      "description": "Find orders by customer name. Returns up to 10 most recent.",
      "input_schema": {"type": "object",
                       "properties": {"customer_name": {"type":"string"}}}
    },
    # ...
]

def agent_loop(task):
    context = [{"role":"user","content":task}]
    while True:
        resp = llm(context, tools=TOOLS)
        if resp.stop_reason == "end_turn":
            return resp.content
        for tool_call in resp.tool_calls:
            result = execute(tool_call.name, tool_call.input)
            context.append({"role":"tool", "tool_use_id":tool_call.id,
                            "content": format_for_agent(result)})  # ACI care
```

**code-execution-as-tool 范式（必须讲）：**
- 传统：LLM ↔ 每个 tool result 完整进上下文
- A4 范式：LLM 写 TypeScript 代码 → sandbox 执行 → 只 log 最终结果回上下文
- 五大收益：progressive disclosure / context-efficient results / control flow in sandbox / privacy / state + skills

**框架对比：** D Pattern 5（LangGraph bind_tools + ToolNode / AutoGen FunctionTool / CrewAI Agent(tools=...) / ADK AgentTool 把整个 agent 当 tool）

**坑：**
- 给 agent 100+ tools，描述都很相似 → 选错率飙升
- Tool 描述写给开发者看，不是写给 model 看
- 返回 raw binary / 长 transcript / 一堆 UUID → 上下文爆炸 + 幻觉
- 没 namespace，多个 MCP server 同名 tool 冲突
- side-effecting tool 没 sandbox 没 confirm

**何时不该用：** 任务可以用纯 prompt 完成（不需要外部数据/动作）；tool 调用的代价比直接让 LLM 算还贵

**与其他模式关系：** Tool Use 是 Agent 的基石；与 MCP（标准化协议层）、Skills（lazy-loaded 能力包）、Guardrails（高危 tool 强制 HITL）紧密耦合

---

## Ch.6 Planning 规划

**目标：** 区分三种 planning：(1) zero-shot trigger (Plan-and-Solve)、(2) 树搜索 (ToT)、(3) Orchestrator-Workers 动态分解。讲清"plan as data"vs"plan as prose"。强调 LLM planning 的脆弱性。

**关键 sources：**
- A_cross_vendor Pattern 6
- B_papers R3 Plan-and-Solve, R4 Tree of Thoughts
- L1 Lilian Weng（CoT, ToT, LLM+P 学术谱系）
- A1（Orchestrator-Workers）
- ColtMercer 06

**必含金句：**
> "Whereas it's topographically similar, the key difference from parallelization is its flexibility — subtasks aren't pre-defined, but determined by the orchestrator." [A1]
> "Planning over a lengthy history and effectively exploring the solution space remain challenging." [L1]

**必含数字：**
- Plan-and-Solve PS+ on GSM8K: 59.3% vs Zero-shot-CoT 56.4%（小但显著）
- Tree of Thoughts on Game of 24: **74%** vs CoT 4%（18×）
- R4 ablation: pruning 关掉 → 性能跌；backtracking 关掉（b=1）→ 60% → 20%（说明 lookahead 是关键）

**必含结构：**
- **三种 planning 范式：**
  1. Zero-shot prompt trigger（PS+）— 最便宜，效果有限
  2. 显式 tree search（ToT）— 最贵但最强（combinatorial 问题）
  3. Orchestrator-Workers（A1）— 动态分解+委派
- **Plan 的两种表示：**
  - As prose（Plan-and-Solve）— 简单但 downstream 难用
  - As data structure（JSON list of subtasks）— 推荐生产用法

**必含示例（Orchestrator-Workers）：**
```python
def orchestrator(task):
    plan = llm(planner_prompt + task, schema=Plan)
    # plan = [{step_id, instruction, dependencies, expected_output}, ...]
    results = {}
    for step in topological_sort(plan):
        worker_inputs = {dep: results[dep] for dep in step.dependencies}
        results[step.id] = worker(step, worker_inputs)   # 可并行
    return synthesize(results)
```

**框架对比：** D Pattern 6（LangGraph orchestrator-worker + Send / AutoGen orchestrator agent / CrewAI hierarchical / ADK AgentTool 嵌套）

**坑：**
- Plan 一旦失败不会重新规划（"silent continuation"）→ 必须设计 replanning trigger
- Plan 太抽象（"first do research"）→ worker 不知道做啥
- Subtasks 互相依赖但 plan 没标 → 顺序混乱
- LLM 把 plan 和 execution 揉一起输出（Plan-and-Solve 的常见问题）
- 长链规划脆弱性（L1 标注的开放问题）

**何时不该用：** 任务是单步的；分解出的 subtasks 比直接做还复杂；执行结果不可预测以至于 plan 几乎注定要 replan（直接 ReAct loop 更合适）

**与其他模式关系：** Planning 输出后由 Prompt Chaining 或 Parallelization 执行；Planning 失败时由 Exception Handling 触发 replan；ToT 同时属于 Reasoning Techniques

---

## Ch.7 Multi-Agent Collaboration 多 Agent 协作

**目标：** 阐述两大拓扑（Manager / Decentralized 即 Swarm）和三种典型架构（AutoGen ConversableAgent / MetaGPT SOP / Generative Agents 模拟）。**强调：不要过早上 multi-agent。**

**关键 sources：**
- A_cross_vendor Pattern 7
- C_papers R7 AutoGen, R8 MetaGPT, R9 Generative Agents（这三个直接给出三种典型架构）
- O1 Practical Guide（manager vs decentralized 划分最清晰）
- P1（handoff field）
- A2（sub-agents as context-isolation）
- ColtMercer 07

**必含金句：**
> "Maximize a single agent's capabilities first... Don't jump to multi-agent prematurely." [O1]
> "The detailed search context remains isolated within sub-agents, while the lead agent focuses on synthesizing and analyzing the results." [A2]

**必含数字：**
- AutoGen on MATH (GPT-4): **69.48%** vs GPT-4 alone 55.18% vs LangChain ReAct 23.33%
- MetaGPT on HumanEval Pass@1: **85.9%** vs GPT-4 baseline 67.0%
- Generative Agents: 25 agents in Smallville, 单一种子 → 5 个角色自发参加情人节派对（emergence）

**必含结构：**
- **两大拓扑：**
  - **Manager pattern**（agents-as-tools）— 中心 orchestrator，可观测性好
  - **Decentralized pattern**（handoffs）— peer-to-peer transfer of control
- **三种典型架构（来自三个 paper）：**
  | 维度 | AutoGen | MetaGPT | Generative Agents |
  |---|---|---|---|
  | What is an agent? | ConversableAgent (LLM+human+tool 混合) | Role + profile + subscriptions | Avatar + memory stream + plan |
  | 通信方式 | send/receive + GroupChat | 共享 message pool + pub/sub on artifact types | 自然语言对话 |
  | 流动内容 | Free-form messages (NL or code) | **Structured artifacts (PRD/design/code)** | Free-form NL utterances |
  | 协调控制 | 对话驱动，无中心 | SOP pipeline, sequential | 各自规划，emergent 协作 |
  | 终止条件 | "TERMINATE" sentinel / max turns | SOP 走完 | Never (open simulation) |

- **何时上 multi-agent（O1 给的 signals）：**
  - 单 agent prompt 已经几百行/塞了多个互斥分支
  - tools > 15 且功能重叠让选错率升高
  - sub-task 有强独立性，能并行做
  - 需要不同模型/不同 prompt

**必含示例（Manager 风格）：**
```python
def manager_loop(user_request):
    plan = llm(orchestrator_prompt + user_request, schema=Plan)
    artifacts = {}
    for step in plan.steps:
        specialist = SPECIALISTS[step.assignee]
        artifacts[step.id] = specialist.run(step.task, ctx=artifacts)
    return llm(synthesizer_prompt + format(artifacts))
```

**框架对比：** D Pattern 7（LangGraph 4 named patterns / AutoGen Group Chat / CrewAI Crew + process / ADK Coordinator + sub_agents）+ 附 C_papers 三框架对比表

**坑：**
- 过早上 multi-agent（最常见错误）→ 复杂度 ↑, debugging ↓, cost ↑
- Manager 用了和 worker 一样的弱模型 → 规划质量糟
- Agents 互相回环（A 让 B 干，B 又问 A，无限套娃）→ 没有终止条件
- 没有 message provenance → 出错时根本找不到是哪个 agent 干的
- 多 agent 共享 mutable state → race condition

**何时不该用：** **绝大多数任务**。单 agent + 好的 tools 已经够用 95% 场景。

**与其他模式关系：** Multi-Agent 由 Routing 入口、Planning 分解、Inter-Agent Communication (A2A) 承载消息、Goal Setting + Exception Handling 维护可靠性

---

# Part III — 状态与知识层（State & Knowledge）

## Ch.8 Memory Management 记忆管理

**目标：** 把记忆分成 short-term context window 管理 vs long-term external store。讲清 A2 的"context as finite resource"thesis 和 R9 的 retrieval scoring 公式。强调 compaction / structured notes / sub-agents 三大生产策略。

**关键 sources：**
- A_cross_vendor Pattern 8
- A2 Anthropic Context Engineering（核心）
- L1 Lilian Weng（人脑类比 + ANN 算法）
- C_papers R9 Generative Agents（retrieval 公式 + reflection trigger）
- ColtMercer 08

**必含金句：**
> "Context, therefore, must be treated as a finite resource with diminishing marginal returns." [A2]
> "Like humans, who have limited working memory capacity, LLMs have an 'attention budget' that they draw on when parsing large volumes of context." [A2]
> "The art of compaction lies in the selection of what to keep versus what to discard." [A2]

**必含数字 / 公式：**
- R9 retrieval score:
  ```
  score(m, q) = α_rec · 0.995^Δhours
              + α_imp · importance/10   (importance 来自 LLM 评分 1-10)
              + α_rel · cos(embed(m), embed(q))
  ```
- R9 reflection trigger: sum of importance scores > 150
- A2 三大生产策略：compaction（在窗口接近上限时摘要重启）/ structured note-taking（NOTES.md 持久化）/ sub-agent isolation（A2 + Pattern 3）

**必含结构：**
- **Short-term: in-context window**
  - 三种压缩：compaction / structured notes / tool result clearing
- **Long-term: external store**
  - Vector DB + MIPS（ANN: HNSW/FAISS/ScaNN）
  - Episodic vs semantic vs procedural memory（R2 Reflexion 的 episodic verbal memory）
- **Retrieval：recency + importance + relevance**（R9 公式）

**必含示例：**
```python
@dataclass
class MemoryRecord:
    text: str
    created_at: datetime
    last_accessed_at: datetime
    importance: int           # 1-10 from LLM call
    embedding: list[float]
    kind: Literal["observation", "reflection", "plan"]

def retrieve(query, memory_stream, k=10, now=datetime.now()):
    q_emb = embed(query)
    scored = []
    for m in memory_stream:
        recency = 0.995 ** hours_since(m.last_accessed_at, now)
        importance = m.importance / 10.0
        relevance = cosine(q_emb, m.embedding)
        # min-max normalize across candidates, then sum
        scored.append((recency + importance + relevance, m))
    chosen = sorted(scored, reverse=True)[:k]
    for s, m in chosen: m.last_accessed_at = now
    return [m for _, m in chosen]
```

**框架对比：** D Pattern 8（LangGraph State + checkpointer / AutoGen explicit context in messages / CrewAI 多层 memory / ADK session.state whiteboard）

**坑：**
- 上下文塞太满 → context rot（A2 的核心警告，n² attention pairs 信号衰减）
- Compaction 太激进，丢了关键决策上下文（A2: "subtle but critical context whose importance only becomes apparent later"）
- 用一个 vector store 装一切，没区分 conversation history / domain knowledge / user preferences
- Importance score 全 5 分（没分辨力）→ 退化为纯 recency
- 没有 forgetting 策略 → 长期记忆无限膨胀

**何时不该用：** 单次任务无后续（不需要 long-term）；记忆内容是结构化数据（用数据库直接查更可靠）

**与其他模式关系：** 是 RAG 的近亲（同样是 retrieval-augmented context）；Reflection 输出可以写入 long-term memory（Reflexion 模式）；Resource-Aware Optimization 的核心是 context curation；Prioritization 决定保留哪些记忆

---

## Ch.9 Learning and Adaptation 学习与自适应

**目标：** 区分 (1) in-context lifelong learning（V与R10 Voyager skill library）vs (2) RL/fine-tune 类（R5 Toolformer / L1 Chain of Hindsight / AD）vs (3) prompt-level adaptation（A5 Skills）。指出 2023-2025 主流是"specialization-by-context，not by weights"。

**关键 sources：**
- A_cross_vendor Pattern 9（薄，主要来自 L1）
- L1 Lilian Weng（CoH, AD 学术谱系）
- C_papers R10 Voyager（in-context skill library）, R5 Toolformer（self-supervised tool acquisition）, A5 Agent Skills（filesystem-as-skill）
- ColtMercer 09

**必含金句：**
> "Skills are temporally extended, interpretable, compositional." [R10]
> "Multi-episodic contexts of 2-4 episodes are necessary to learn a near-optimal in-context RL algorithm." [L1]

**必含数字：**
- Voyager: 63 unique items in 160 iterations, **3.3×** baselines
- Voyager tech tree speedup: 木镐 **15.3×**, 石镐 **8.5×**, 铁镐 **6.4×** vs AutoGPT
- Toolformer: 6.7B finetuned model 超过 GPT-3 175B 在 LAMA QA

**必含结构：**
- **三层 adaptation：**
  1. **Within-task**（Reflection loop，Pattern 4 covered）
  2. **Across-task in-context**（Voyager skill library: 写好的代码以 description embedding 索引存起来供未来 task 检索复用）
  3. **Weight updates**（Toolformer self-supervised data generation；CoH / AD prompt-as-RL signal）
- **Skills 文件系统抽象（A5）：**
  - SKILL.md frontmatter（name / description）
  - Progressive disclosure 三层（metadata / SKILL.md body / referenced files）
  - 配合 code execution（A4）变成 portable capability

**必含示例（Voyager 风格 skill library）：**
```python
class Skill:
    description: str           # "Craft a stone pickaxe given 3 cobble..."
    code: str                  # Executable JS function
    embedding: list[float]     # = embed(description)

skill_lib: VectorDB[Skill]

def attempt_task(task, state):
    # Retrieve top-5 relevant skills
    hint = llm(f"How would you approach: {task}")
    retrieved = skill_lib.search(embed(hint + format(state)), k=5)
    
    for attempt in range(4):
        code = llm(code_gen_prompt, retrieved=retrieved, task=task, state=state)
        env_fb, exec_err = run_in_sandbox(code)
        success, critique = self_verify(task, new_state=state())
        if success:
            desc = llm(f"Describe this skill: {code}")
            skill_lib.add(Skill(desc, code, embed(desc)))
            return code
    return None  # add to failed_tasks for curriculum
```

**框架对比：** D Pattern 9 — 四框架**都没有 first-class primitive**。Anthropic Skills 是最接近的成品标准。

**坑：**
- 把 "fine-tune" 当默认（成本+遗忘风险）→ 先试 in-context
- Skill 描述写得不准 → 检索失败，库再大也用不上
- Skill library 无版本，旧 skill 引用了已变 API
- Catastrophic forgetting 没监控 → 全部更新后老任务退化

**何时不该用：** 任务分布稳定 + 基座模型够强（不需要 adaptation）；高合规领域（每次 adaptation 都要走审批，得不偿失）

**与其他模式关系：** Voyager 的 self-verification 本质是 Reflection；skill library 是 Memory Management 的特例（procedural memory）；Skills + MCP + Code Execution 是 Anthropic 2025 的核心 stack

---

## Ch.10 Model Context Protocol (MCP) 模型上下文协议

**目标：** 讲清 MCP 是什么（client-server protocol）、为什么需要（vendor-agnostic tool ecosystem）、以及 Anthropic 2025-11 的 code-execution-with-MCP 范式转移（98.7% token reduction）。同时坦白：MCP 是 Anthropic 主导的协议，跨厂商采纳还在进行中。

**关键 sources：**
- A_cross_vendor Pattern 10（标注"only Anthropic sources cover MCP"）
- A3 Anthropic Writing Tools（深度讨论 MCP server 设计）
- C_papers A4 Code Execution with MCP（关键范式转移）, A5 Agent Skills（dovetail）
- ColtMercer 10

**必含金句：**
> "The Model Context Protocol can empower LLM agents with potentially hundreds of tools — but how do we make those tools maximally effective?" [A3]
> "150,000 tokens → 2,000 tokens — Code execution mode dramatically improves agent efficiency." [A4]

**必含数字：**
- A4 Google Drive → Salesforce 工作流: **150k → 2k tokens (98.7% 削减)**
- Cloudflare 独立报告同方向数据（取名 "Code Mode"）

**必含结构：**
- **MCP 三种 server resource：**
  - **Resources**（readable data）
  - **Tools**（callable actions）
  - **Prompts**（interactive templates）
- **传统 tool-calling vs Code execution with MCP（对比图）：**
  ```
  传统：[N tool defs in context] + 每个 result 完整回 LLM
  Code mode：MCP servers 暴露为 ./servers/{name}/{tool}.ts → LLM 写代码 import + 处理 + 只 log 结果
  ```
- **Code mode 五大收益（必讲）：**
  1. Progressive disclosure of tools（ls + cat 按需读 schema）
  2. Context-efficient results（filter/transform in sandbox）
  3. Powerful control flow（loops/conditionals 不走 LLM 轮次）
  4. Privacy（敏感数据可在 sandbox 内 tokenize 不进 model context）
  5. State persistence + Skills（intermediate 写文件，promote 到 ./skills/）

**必含示例（Code mode 一段 TS）：**
```typescript
// LLM 写出：
import * as gdrive from './servers/google-drive';
import * as sf from './servers/salesforce';

const doc = await gdrive.getDocument({ documentId: 'abc123' });
const summary = doc.content.slice(0, 5000);   // sandbox 内处理
await sf.updateRecord({
  objectType: 'SalesMeeting',
  recordId: '00Q5f...',
  data: { Notes: summary }
});
// 50k token 的 transcript 从未进入 model context
```

**框架对比：** D Pattern 10 — 四框架都不把 MCP 当 pattern 级原语，全是"MCP server 包装成本框架的 tool 抽象"。

**坑：**
- 把 MCP 当万能胶 → 包装了一堆糟糕 API 本身（A3: garbage in, garbage out）
- 没设计 namespace，两个 server 同名 tool 互相覆盖
- 没分等级 disclosure，agent 一启动就把 100 个 tool schema 塞 context
- Code execution mode 没 sandbox → 安全洞
- 把所有 tools 都暴露给 agent（实际 agent 只需要一小部分）

**何时不该用：** 单 agent 单产品场景（自家 SDK 就够，不需要协议层）；高度受控环境不允许 sandbox 代码执行

**与其他模式关系：** MCP 是 Tool Use 的标准化层；A2A 是 agent-to-agent 协议（MCP 是 agent-to-tool 协议）；Code mode 让 MCP 与 Skills (Pattern 9) + Memory (Pattern 8) 形成 stack

---

## Ch.11 Goal Setting and Monitoring 目标设定与监控

**目标：** 把"goal"从隐式的 prompt 提示提升为显式的、机器可读的、可监控的 first-class concept。讲清 exit condition、progress monitoring、replanning trigger。

**关键 sources：**
- A_cross_vendor Pattern 11
- O1（exit conditions 最系统）
- L1（AutoGPT prompt 把 goals 1-5 写明 + "every command has a cost"）
- A1（"gain ground truth from environment at each step"）
- C_papers R8 MetaGPT（结构化 PRD 作为 goal 表达）
- ColtMercer 11

**必含金句：**
> "Common exit conditions include tool calls, a certain structured output, errors, or reaching a maximum number of turns." [O1]
> "During execution, it's crucial for the agents to gain 'ground truth' from the environment at each step." [A1]
> "Every command has a cost, so be smart and efficient. Aim to complete tasks in the least number of steps." [L1, AutoGPT prompt]

**必含结构：**
- **Goal 表示三层：**
  1. NL goal in prompt（最弱，最常见）
  2. Structured goal spec（success criteria, time bound, priority, escalation condition）
  3. Verifiable specification（R8 MetaGPT 的 PRD 模板）
- **Monitoring loop：** progress check at intervals → detect drift / stall → replan / reduce scope / escalate
- **Exit conditions 类型（O1）：**
  - Final-output tool 被调用
  - 一定 turn 内无 tool call（agent 觉得做完了）
  - Error 不可恢复
  - Max turns reached

**必含示例：**
```python
class GoalSpec:
    objective: str
    success_criteria: list[Callable]  # 函数返回 bool
    max_steps: int
    priority: int
    escalate_on: list[str]   # ["error_threshold", "low_confidence", "high_stakes_action"]

def goal_driven_agent(goal: GoalSpec):
    for step in range(goal.max_steps):
        action = decide_next_action(state, goal)
        observation = execute(action)
        update_state(observation)
        
        # monitor
        if all(c(state) for c in goal.success_criteria):
            return state  # success
        if should_escalate(state, goal):
            return escalate_to_human(state, goal)
    return replan(goal, state)  # max steps reached without success
```

**框架对比：** D Pattern 11 — CrewAI 是唯一有显式 `goal` / `expected_output` 字段的；其他三家把 goal 塞 instruction，自己判断完成。ADK 的 LoopAgent + exit_condition 是最接近 built-in goal-satisfaction 的。

**坑：**
- Goal 太 vague（"help the user"）→ 永远不知道完成没
- 没 max_steps cap → agent 跑死循环
- Success criteria 用了 LLM judge → judge 自己说谎（self-evaluation blindness 重现）
- 多个 goal 冲突，没有优先级解决机制（Pattern 20 救场）
- "Done" 信号设计糟糕（agent 说完成实际没做完）

**何时不该用：** 单轮简单任务（goal 就是 prompt 本身）；离线任务无 progress 概念

**与其他模式关系：** Planning 把 goal 分解；Exception Handling 处理 goal 进展失败；HITL 是 escalation 路径；Evaluation 是离线 goal 验证；Prioritization 是多 goal 冲突解决

---

## Ch.14 Knowledge Retrieval (RAG) 知识检索

**目标：** RAG 从 pre-computed embedding retrieval → agentic/just-in-time retrieval 的轨迹。讲清 chunking / metadata / re-ranking 这些经典工程要素，但**重点是 A2 提出的"agent navigates filesystem with grep/glob"范式转变**。

**关键 sources：**
- A_cross_vendor Pattern 14
- A2 Anthropic Context Engineering（just-in-time retrieval thesis）
- L1（MIPS + ANN 算法谱系）
- O1（data tools 视角）
- ColtMercer 14

**必含金句：**
> "Rather than pre-processing all relevant data up front, agents built with the 'just in time' approach maintain lightweight identifiers (file paths, stored queries, web links) and use these references to dynamically load data into context at runtime using tools." [A2]
> "This approach mirrors human cognition: we generally don't memorize entire corpuses, but rather introduce external organization and indexing systems like file systems, inboxes, and bookmarks." [A2]

**必含结构：**
- **Classical RAG（pre-computed embedding）：**
  - Chunking → embed → vector DB → top-k → re-rank → inject → generate
- **Agentic RAG（just-in-time）：**
  - Agent 用 glob/grep/head/tail 探索文件系统
  - 拿到 path 后按需读片段
  - 文件名、路径、时间戳本身就是 metadata 信号
- **Hybrid（A2 推荐）：** pre-load high-priority context (e.g., CLAUDE.md) + agent 自由探索其余

**必含示例：**
```python
# Classical RAG
def classical_rag(query, k=5):
    q_emb = embed(query)
    candidates = vector_db.search(q_emb, top_k=20)
    reranked = rerank(query, candidates)[:k]
    context = "\n".join(c.text for c in reranked)
    return llm(f"Context:\n{context}\n\nQ: {query}")

# Agentic RAG
def agentic_rag(query):
    # agent 自行选择 grep / glob / read / search
    return agent_loop(
        task=query,
        tools=[grep, glob, read_file, web_search]
    )
```

**框架对比：** D Pattern 14 — 全部都把 RAG 当作 tool/knowledge_source 挂在 agent 上，没有 pattern 级别原语。CrewAI 内置 RAG tool 库最丰富。

**坑：**
- Chunking 跨语义边界（句子被切断）→ retrieval 命中率低
- 没 re-ranking → top-k 是高相似度但低相关的噪音
- 没 source citation → 幻觉混进答案没人察觉
- 用一个 embedding 模型搜全公司数据，跨域效果差
- Just-in-time 模式没限速 → agent 自由探索可能跑到敏感目录

**何时不该用：** 知识完全在 model parameters 里（如基础数学）；retrieval 比直接回答还贵（边际收益不明）

**与其他模式关系：** RAG 与 Memory Management 同源（都是 retrieval-augmented context）；Tool Use 是 agentic RAG 的实现机制；Guardrails 必须配合（防止 agent 探到敏感数据）

---

# Part IV — 可靠性层（Reliability）

## Ch.12 Exception Handling 异常处理

**目标：** 让生产 agent 不挂。讲清 transient vs fatal classification、retry + backoff、idempotency、state checkpoints、escalation path。强调 **error message design 是 ACI 的一部分（A3）**。

**关键 sources：**
- A_cross_vendor Pattern 12
- A3 Anthropic Writing Tools（helpful error responses）
- B_papers R2 Reflexion（infinite loop detection heuristic）
- P1 Schmid
- O1（failure threshold → human handoff）
- ColtMercer 12

**必含金句：**
> "Prompt-engineer your error responses to clearly communicate specific and actionable improvements, rather than opaque error codes or tracebacks." [A3]
> "Hallucination is defined as encountering a sequence of consecutive identical actions that lead to the same observation in the environment." [L1/Reflexion]

**必含结构：**
- **Error 分类（4 象限）：**
  | | Transient | Fatal |
  |---|---|---|
  | Known | retry + backoff | fallback |
  | Unknown | observe + retry once | escalate |
- **失败模式检测：**
  - Tool call 报错（API 5xx, timeout）
  - LLM 输出 unparseable
  - Repetitive loop（Reflexion 的启发式：consecutive identical actions）
  - Inefficient planning（太多 step 无 progress）
- **Recovery 策略：** retry → fallback → rollback to checkpoint → human escalation

**必含示例：**
```python
class AgentError(Exception): pass
class TransientError(AgentError): pass
class FatalError(AgentError): pass

def with_recovery(action, max_retries=3, checkpoint=None):
    for attempt in range(max_retries):
        try:
            return action()
        except TransientError as e:
            wait(2 ** attempt)  # exponential backoff
            continue
        except FatalError as e:
            if checkpoint: rollback(checkpoint)
            return escalate_to_human(e)
    return escalate_to_human(MaxRetriesExceeded())

def detect_repetitive_loop(history, window=3):
    if len(history) < window * 2: return False
    recent = history[-window*2:]
    return recent[:window] == recent[window:]  # 完全重复
```

**框架对比：** D Pattern 12（LangGraph ToolNode 内建 / AutoGen cancellation_token + try/except / CrewAI Task.guardrail / ADK escalate=True signal）

**坑：**
- 没区分 transient/fatal → 全部疯狂 retry（包括 4xx 类）
- Retry 不带 backoff → 把 rate limit 打爆
- 没 idempotency 设计 → retry 多次执行同一动作
- Loop detector 没设 → agent 卡死
- Error message 是 stack trace → LLM 看不懂，越改越错

**何时不该用：** 真的不能失败的关键路径（应该用 deterministic pipeline，不要让 agent 触碰）；纯探索性任务（可以接受失败）

**与其他模式关系：** Exception Handling 触发 Planning 的 replan；fatal error 经过 HITL escalation；Evaluation 离线发现 failure mode 喂回 prompt 修复；Reflexion 的 episodic memory 把过往失败教训传递给未来 trial

---

## Ch.13 Human-in-the-Loop 人工介入

**目标：** HITL 不是"凡事问人"，而是**在指定 trigger 上才让人介入**。讲清 trigger 类型（confidence threshold / 高危 action / regulatory）+ 低 friction 的审批 UI 设计 + 反馈回训练循环。

**关键 sources：**
- A_cross_vendor Pattern 13
- O1（最系统：risk ratings + tool safeguards + 两类 trigger）
- A1（checkpoint + blocker 暂停）
- ColtMercer 13

**必含金句：**
> "Human intervention is a critical safeguard enabling you to improve an agent's real-world performance without compromising user experience." [O1]
> "Especially important early in deployment, helping identify failures, uncover edge cases, and establish a robust evaluation cycle." [O1]

**必含结构：**
- **两大 trigger（O1）：**
  1. 超过 failure threshold（无法完成 / repetitive loop / 置信度低）
  2. 高危 action（不可逆、敏感、高金额：refund、payment、delete data、send email）
- **Tool safeguards：** 每个 tool 标 risk rating (low/medium/high) → high 强制 HITL
- **审批 UI 4 原则：** pre-filled context / one-click approve-reject / batch similar reviews / SLA on response
- **Feedback loop：** 人工决策 → 加 log → 喂回 training data 或 prompt examples

**必含示例：**
```python
RISK = {"send_email": "high", "search_db": "low", "issue_refund": "high"}

def with_hitl(tool_call):
    if RISK.get(tool_call.name, "low") == "high":
        decision = request_human_approval(
            action=tool_call,
            context=current_state(),
            timeout="5min"
        )
        if decision.approved:
            log_for_training(tool_call, "approved_by_human")
            return execute(tool_call)
        else:
            log_for_training(tool_call, "rejected", reason=decision.reason)
            return AgentError(f"Human declined: {decision.reason}")
    return execute(tool_call)
```

**框架对比：** D Pattern 13（LangGraph interrupt() with checkpointer / AutoGen HumanAgent 作为对等 actor / CrewAI human_input=True / ADK ApprovalTool）

**坑：**
- 凡事问人 → 体验崩了，人也累
- Trigger 设错（confidence 阈值太松/太紧）
- 没 SLA → 待审任务无限堆积
- 人工决策不存 log → 反馈循环断了
- 没 batch UI → 人工要逐个点

**何时不该用：** 全自主任务（用户已经签字接受全自动）；纯探索/沙盒环境

**与其他模式关系：** HITL 是 Exception Handling 的最终 escalation；Guardrails 的高风险输出强制走 HITL；Goal Setting 的 escalation_on 条件触发 HITL；Learning 的反馈来自 HITL 决策

---

## Ch.18 Guardrails 安全护栏

**目标：** 安全是 **layered defense**，不是单点 classifier。讲清 O1 的 7 类 guardrails + optimistic execution + tripwire 模式。

**关键 sources：**
- A_cross_vendor Pattern 18
- O1（taxonomy 最完整）
- A1（parallelization guardrail use case）
- L1（ChemCrow dual-use 案例）
- ColtMercer 18

**必含金句：**
> "Think of guardrails as a layered defense mechanism. While a single one is unlikely to provide sufficient protection, using multiple, specialized guardrails together creates more resilient agents." [O1]

**必含数字：**
- L1 ChemCrow risk study: **4/11 chemical-weapon synthesis requests 被通过** → 强证据要 guardrails

**必含结构：**
- **7 类 guardrails（O1 taxonomy）：**
  1. Relevance classifier — 拒绝 off-topic
  2. Safety classifier — 检测 jailbreak / prompt injection
  3. PII filter — 个人信息检测
  4. Moderation — 暴力/色情/仇恨
  5. Tool safeguards — 风险评级 + HITL
  6. Rules-based — regex / blocklist / 长度限制
  7. Output validation — schema / 一致性检查
- **Optimistic execution：** primary agent 跑，guardrail 并发跑，violation 触发 tripwire 异常打断

**必含示例：**
```python
GUARDRAILS = [
    SafetyClassifier(threshold=0.95),
    PIIFilter(),
    OutputValidator(schema=ResponseSchema),
]

async def guardrailed_call(user_input):
    async with anyio.create_task_group() as tg:
        # primary
        async def primary():
            nonlocal result
            result = await agent.run(user_input)
        # guardrails (并发)
        async def gate(g):
            if not await g.check(user_input):
                raise TripwireException(g.name)
        
        tg.start_soon(primary)
        for g in GUARDRAILS: tg.start_soon(gate, g)
    return result
```

**框架对比：** D Pattern 18 — LangGraph/AutoGen/ADK 复用 Reflection（reviewer 兼 guardrail）；CrewAI 唯一有 dedicated Task.guardrail 字段。

**坑：**
- 单 classifier 包打天下（"我们用 OpenAI Moderation 就够了"）→ 漏洞百出
- Guardrail 串行调用 → 延迟翻倍（应该 optimistic execution 并发）
- 阈值不调，凭直觉 → false positive 高用户体验差
- 不监控 false negative（漏放的危险输出）
- 把"防 prompt injection"当只是 input 层的事（output 也可能泄密）

**何时不该用：** 完全沙盒/受信任内部环境（基础 PII/审计仍要做）

**与其他模式关系：** Guardrails 是 HITL 的前置（先 guardrail，触发再升级人）；Reflection 的 critic 可以兼任 guardrail；Evaluation 离线测 guardrails 漏判率

---

## Ch.19 Evaluation and Monitoring 评估与监控

**目标：** Eval 是 agent 工程最重要的 practice。讲清 offline regression suite + live telemetry + human spot-check 三件套。强调 A3 的"eval drives all other improvement"和 read CoT transcripts。

**关键 sources：**
- A_cross_vendor Pattern 19
- A3 Anthropic Writing Tools（eval-driven tool refinement，最深）
- O1（establish baseline first）
- A1（measure performance and iterate）
- L1（API-Bank benchmark 3 levels）
- ColtMercer 19

**必含金句：**
> "Even small refinements to tool descriptions can yield dramatic improvements." [A3]
> "What agents omit in their feedback and responses can often be more important than what they include." [A3]
> "Set up evals to establish a performance baseline." [O1]

**必含结构：**
- **三层评估：**
  1. **Offline regression suite** — 跑在 CI/CD 前，模型/prompt change 必跑
  2. **Live telemetry** — input / tool calls / output / latency / token cost / errors
  3. **Human spot-check** — 自动化指标盖不住的 qualitative 漏洞
- **构造 eval data：** real workflow（不是 toy sandbox）；强 task 需要多次 tool call
- **Verifier 设计：** simple string compare → LLM-judge；避免过严
- **指标维度：**
  - Accuracy / success rate
  - Tool call count per task
  - Runtime per tool call
  - Token consumption
  - Error rate per tool
- **L1 API-Bank 3 级：** call API → retrieve API → plan beyond retrieve+call

**必含示例：**
```python
@dataclass
class EvalCase:
    task: str
    expected_outcome: Callable  # 检查 final state
    max_steps: int = 20
    
def run_eval(agent, cases):
    results = []
    for case in cases:
        trace = agent.run(case.task, trace=True)
        results.append({
            "task": case.task,
            "success": case.expected_outcome(trace.final_state),
            "tool_calls": len(trace.tool_calls),
            "tokens": trace.total_tokens,
            "duration": trace.duration_ms,
            "errors": trace.errors,
        })
    return aggregate(results)
```

**框架对比：** D Pattern 19 — LangGraph + LangSmith 最成熟；AutoGen 出 raw structured logs；CrewAI 靠 callback；ADK 靠 Vertex AI Eval。

**坑：**
- 没 eval 就上线（最常见自残）
- Eval 用 toy data 不反映真实分布
- Verifier 过严，拒绝 differently-phrased 但正确的答案
- 只看 accuracy 不看 cost / latency
- Eval 自己 overfit → 必须留 held-out test set
- LLM judge 在专业领域失效（L1 ChemCrow）

**何时不该用：** 一次性原型探索（但 production 必须有）

**与其他模式关系：** Eval 反馈给所有其他 pattern 的设计迭代；Reflection 的 critic 可以借鉴 LLM-judge eval 经验；Learning 的 training data 来自 production eval traces

---

# Part V — 高级与运营（Advanced & Operational）

## Ch.15 Inter-Agent Communication (A2A) Agent 间通信

**目标：** A2A = agent-to-agent 协议（区别于 MCP 是 agent-to-tool）。讲清三种实现层级：(1) 框架原生消息（AutoGen pub-sub）/ (2) 框架内 handoff（LangGraph state transfer / ADK AgentTool）/ (3) 跨框架开放协议（Google A2A proposal）。明确指出 Google A2A 协议尚未在 4 大框架原生实现。

**关键 sources：**
- A_cross_vendor Pattern 15
- C_papers R7 AutoGen（pub-sub 通信模型）, R9 Generative Agents（NL message diffusion）, A2（sub-agent 返回 1-2k 压缩 summary）
- O1（handoff 的形式定义）
- ColtMercer 15

**必含金句：**
> "Handoffs are a one way transfer that allow an agent to delegate to another agent. In the Agents SDK, a handoff is a type of tool, or function." [O1]
> "Each subagent might explore extensively, using tens of thousands of tokens, but returns only a condensed, distilled summary (often 1,000-2,000 tokens)." [A2]

**必含结构：**
- **三种通信模型：**
  1. **Direct call / Tool invocation**（ADK AgentTool, LangGraph subagent）— synchronous, return value
  2. **Handoff / Transfer**（OpenAI Agents SDK, LangGraph handoffs, ADK sub_agents AutoFlow）— transfer of control + state
  3. **Pub-sub messaging**（AutoGen v0.4+）— async, multiple subscribers, fully distributed
- **跨框架协议（Google A2A）：** 还在 draft；提出 Agent Cards（capability metadata）+ message schemas + auth + provenance；尚未被 4 大框架原生采纳
- **消息内容设计：** 压缩 vs full transcript（A2 的 1-2k summary 原则）

**必含示例：**
```python
# 1. Direct call (ADK AgentTool 风格)
research_agent = LlmAgent(...)
report_agent = LlmAgent(tools=[AgentTool(research_agent)])

# 2. Handoff (OpenAI SDK 风格)
def handoff_to_billing(reason: str):
    return {"transfer_to": "billing_agent", "context": reason}

# 3. Pub-sub (AutoGen v0.4 风格)
@type_subscription(topic_type="code_review")
class ReviewerAgent(RoutedAgent):
    async def on_message(self, message: CodeReviewTask, ctx):
        result = self.review(message.code)
        await self.publish_message(CodeReviewResult(approved=result.passed),
                                   topic_id=TopicId("code_writer"))
```

**框架对比：** D Pattern 15 — AutoGen 是唯一把 pub-sub 当 a2a 原生模型的；其他三家用 handoff / AgentTool / task chain；没有框架原生实现 Google A2A 公开协议。

**坑：**
- 用 free-form NL 在 agent 间通信 → 解析失败、漂移、丢信息
- 每次 handoff 把整段 conversation 全传 → context 爆炸
- 没 provenance → 出错时不知道哪个 agent 干的
- Handoff 回环（A → B → A → B）无终止
- 不同 agent 的 message 格式不统一 → glue code 越积越多

**何时不该用：** 单 agent 够用（绝大多数）；任务无并发或委派需求

**与其他模式关系：** A2A 承载 Multi-Agent (Pattern 7) 的具体通信；与 MCP (Pattern 10) 互为补充（一个 agent↔agent 一个 agent↔tool）；和 Memory Management 交互（每次 handoff 都涉及 state transfer）

---

## Ch.16 Resource-Aware Optimization 资源感知优化

**目标：** Resource = 上下文 tokens + 延迟 + 美元成本 + attention budget。讲清 A2 的 "context as finite resource" thesis、tiered model routing、tool response 经济学。

**关键 sources：**
- A_cross_vendor Pattern 16
- A2 Anthropic Context Engineering（核心，attention budget framing）
- A3（token-efficient tool responses）
- C_papers A5 Skills（progressive disclosure = resource-aware）
- A1, O1, P1（tiered model routing）
- ColtMercer 16

**必含金句：**
> "Context must be treated as a finite resource with diminishing marginal returns." [A2]
> "LLMs have an 'attention budget' that they draw on when parsing large volumes of context." [A2]
> "Find the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome." [A2]

**必含数字：**
- A3 Slack tool concise vs detailed: **3x token saving**
- Claude Code tool response cap: **25k tokens**
- A4 code execution: **98.7% reduction**

**必含结构：**
- **资源四维度：**
  1. Token (context window)
  2. Latency (time-to-first-token, total)
  3. Dollar cost (input + output tokens × model price)
  4. Attention budget (recall degrades with context size — context rot)
- **优化手段：**
  - Tiered model routing（Haiku for easy, Sonnet for hard）
  - Tool response truncation / pagination / filtering
  - response_format enum (concise vs detailed)
  - Compaction / structured notes / sub-agent isolation (cross-ref Pattern 8)
  - Caching repeated calls
  - Code execution for control flow (A4)
- **A1 实用建议：** "Build with strongest model first, swap smaller in where accuracy allows"

**必含示例：**
```python
class TokenAwareTool:
    def __init__(self, max_response_tokens=5000):
        self.max = max_response_tokens
    
    def run(self, args, response_format="concise"):
        full = expensive_call(args)
        if response_format == "concise":
            return summarize(full, max_tokens=self.max // 4)
        elif response_format == "detailed":
            return truncate(full, max_tokens=self.max)
        elif response_format == "ids_only":
            return [item.id for item in full]

def cost_aware_router(task, cheap_threshold=0.7):
    classifier_score = lightweight_classifier(task)
    model = "haiku" if classifier_score > cheap_threshold else "sonnet"
    return llm(task, model=model)
```

**框架对比：** D Pattern 16 — LangGraph F2 是唯一量化 pattern-level cost 的（subagents 4 calls / handoffs 3 calls 等表格）；CrewAI 允许 manager 用强模型 + worker 用弱模型；ADK 用 LoopAgent max_iterations 限刷新；AutoGen 靠 user 自选 model client。

**坑：**
- 全部用最强模型（成本爆）
- Tool 默认返回全部内容（"我让 user 自己选 page"）→ 第一次调用就爆 context
- 没监控 token 消费分布 → 不知道哪里在烧钱
- Compaction 太晚（已经触发模型 quality 下降）
- 缓存策略不对（缓存命中率低）

**何时不该用：** 演示原型阶段（先 work再优化）；任务对成本不敏感（如 1k$/task 但单笔产值高）

**与其他模式关系：** Memory Management 是 Resource Optimization 的子集（context curation）；Tool Use 的 response 设计影响 token 经济学；Prioritization 决定有限资源给谁；Routing 用 tiered model 实现 cost optimization

---

## Ch.17 Reasoning Techniques 推理技术

**目标：** 把 CoT / ToT / Self-Consistency / ReAct 统一起来讲。讲清 reasoning 不是单点 prompt 技巧，而是 explicit intermediate step 让 model 思维过程显式化以便 evaluate + verify。

**关键 sources：**
- A_cross_vendor Pattern 17
- L1（CoT / ToT / Self-Consistency / ReAct 学术谱系最完整）
- B_papers R1 ReAct（Thought-Action 交错）, R4 ToT, R3 Plan-and-Solve, R6 Self-Refine
- A3（CoT 在 evaluation agent 里）
- ColtMercer 17

**必含金句：**
> "CoT transforms big tasks into multiple manageable tasks and shed lights into an interpretation of the model's thinking process." [L1]
> "Instructing agents to output [reasoning + feedback blocks] before tool calls may increase LLMs' effective intelligence by triggering chain-of-thought behaviors." [A3]

**必含数字：**
- ToT Game of 24: **74% vs 4% CoT (18×)**
- Plan-and-Solve GSM8K: 59.3% vs Zero-shot-CoT 56.4%
- ReAct + CoT-SC on HotpotQA: 35.1 EM（个体最优）

**必含结构：**
- **谱系图：**
  ```
  Direct answer → Chain of Thought → Self-Consistency (vote over CoT samples)
                                   ↓
  CoT → ReAct (interleave with actions)
      → Tree of Thoughts (tree search over thoughts)
      → Plan-and-Solve (zero-shot planning trigger)
      → Self-Refine (post-hoc revision)
      → ToT + Self-Consistency
  ```
- **何时选哪种：**
  - 任务可分解 + 有 clear evaluator → ToT
  - 任务需要外部信息 → ReAct
  - 任务是 open-ended generation → Self-Refine
  - 简单算术 → CoT 足矣
  - 高 ambiguity → Self-Consistency voting

**必含示例（ToT BFS 风格）：**
```python
def tot_bfs(task, T=3, b=5, k=3):
    states = [task]
    for _ in range(T):
        # Expand
        candidates = [
            s + [thought]
            for s in states
            for thought in propose(s, k)
        ]
        # Evaluate
        scored = [(evaluate(c), c) for c in candidates]
        # Prune
        states = [c for _, c in sorted(scored, reverse=True)[:b]]
    return max(states, key=evaluate)
```

**框架对比：** D Pattern 17 — LangGraph create_react_agent 是 prebuilt ReAct；AutoGen 把 reasoning 放 message scratchpad；CrewAI 靠 prompt（role + backstory）；ADK 把 reasoning 变成 multi-agent 架构（Generator/Critic/Refiner）。

**坑：**
- CoT 让模型自己 reason 了，但你**信了**它的 reasoning（可能完全编的）
- ToT 在小问题上滥用 → 100× cost 换不到收益
- Self-Refine 在数学上 +0.2pp（self-eval blindness）
- ReAct 长 trajectory 超出 context window
- 选了高级 reasoning 但没装 verifier → 答错了也不知道

**何时不该用：** 简单分类 / 一次性查询（直接答即可）；token 预算极紧（reasoning 是 token 黑洞）

**与其他模式关系：** Reasoning 是 Reflection 的基础（critic 也要 reason）；与 Planning 高度重叠（plan-then-execute 就是 reasoning 范式）；ToT 同时是 Exploration & Discovery 的实现；与 Evaluation 互相依赖（reasoning quality 需要 verifier）

---

## Ch.20 Prioritization 优先级

**目标：** 这是 4 框架都没有 first-class primitive 的"软"模式。讲清两个层级：(1) **inter-task** 多请求/多 goal 之间排序；(2) **intra-context** 哪些 token 留下、哪些丢。后者是 A2 的核心 thesis 的另一面。

**关键 sources：**
- A_cross_vendor Pattern 20
- A2 Anthropic Context Engineering（intra-context prioritization）
- L1 Lilian Weng（R9 generative agents 的 importance score + recency decay）
- ColtMercer 20

**必含金句：**
> "Find the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome." [A2]
> "Aim to complete tasks in the least number of steps." [L1, AutoGPT prompt]

**必含结构：**
- **Inter-task prioritization：**
  - Priority metadata: urgency / value / risk / deadline / token budget
  - Scheduler: FIFO / SJF / weighted round-robin / preemptive
  - Starvation prevention: aging
- **Intra-context prioritization：**
  - Memory retrieval scoring（R9 公式：recency + importance + relevance）
  - Compaction rubric（A2: keep architectural decisions, unresolved bugs；drop redundant tool outputs）
  - Tool result clearing（lightest-touch compaction）

**必含示例：**
```python
@dataclass
class Task:
    id: str
    urgency: int       # 1-10
    value: int         # 1-10
    deadline: datetime
    estimated_tokens: int
    
def prioritize_queue(tasks, current_budget):
    # Multi-objective: maximize value - cost, weighted by urgency
    def score(t):
        time_pressure = 1 / max(1, (t.deadline - now()).hours)
        budget_fit = 1 if t.estimated_tokens < current_budget else 0
        return budget_fit * (t.urgency * t.value * time_pressure)
    return sorted(tasks, key=score, reverse=True)

def compaction_priority(memory_records, query):
    """Higher = keep. Lower = candidate for compaction."""
    for r in memory_records:
        r.priority = (
            0.4 * recency_score(r) +
            0.3 * relevance_score(r, query) +
            0.3 * (r.importance / 10)
        )
    return sorted(memory_records, key=lambda r: -r.priority)
```

**框架对比：** D Pattern 20 — 全部都没 first-class primitive。CrewAI sequential 模式下 task list 顺序 = priority。Coordinator/Dispatcher 模式（LangGraph 路由 / AutoGen 选 speaker）藏 priority 在 prompt 里。

**坑：**
- Priority 全 5 分（没分辨力）
- 没 aging → 低优任务永远饿死
- Multi-objective 用单 scalar 加权 → 调权重靠玄学
- 优先级和成本耦合 → 高优低价值任务挤掉低优高价值
- Intra-context priority 没监控 → 不知道丢错了重要信息

**何时不该用：** 单请求单 goal（无优先级问题）；离线 batch 任务全跑完即可

**与其他模式关系：** Prioritization 服务于 Resource-Aware Optimization；intra-context 那部分本质是 Memory Management 的扩展；inter-task 部分常 piggyback 在 Routing / Orchestrator 上

---

## Ch.21 Exploration and Discovery 探索与发现

**目标：** 区分 (1) Reasoning-time exploration（ToT 树搜索）/ (2) Filesystem exploration（A2 progressive disclosure）/ (3) Lifelong skill exploration（R10 Voyager curriculum）。强调 explore-exploit tradeoff 与 sandboxing risky exploration。

**关键 sources：**
- A_cross_vendor Pattern 21
- A2（progressive disclosure thesis）
- L1（ToT, generative agents emergence）
- B_papers R4 ToT
- C_papers R10 Voyager（curriculum + skill exploration）
- ColtMercer 21

**必含金句：**
> "Agents can assemble understanding layer by layer, maintaining only what's necessary in working memory and leveraging note-taking strategies for additional persistence." [A2]
> "My ultimate goal is to discover as many diverse things as possible... The next task should not be too hard since I may not have the necessary resources or have learned enough skills to complete it yet." [R10, curriculum prompt]

**必含数字：**
- Voyager: **63 unique items in 160 iterations, 3.3× baselines**
- Voyager zero-shot generalization to fresh world: solves 4/4 novel tasks; AutoGPT solves 0/4
- Plugging Voyager's skill library into AutoGPT also boosts AutoGPT → **portable, plug-and-play asset**

**必含结构：**
- **三层 exploration：**
  1. **Reasoning-time：** ToT 多分支 / Self-Consistency 多采样
  2. **Filesystem / environment：** A2 progressive disclosure — agent 用 ls/grep/cat 探索结构，文件名/路径/时间戳本身是元数据信号
  3. **Lifelong skill：** R10 Voyager 自动 curriculum 提"略难但可达"任务 → 解出后 promote 成 skill → 复合
- **Explore-exploit tradeoff：**
  - Information-gain heuristic 决定何时 explore
  - Sandbox risky exploration（沙盒/dry-run）
  - Log trajectories for offline learning

**必含示例（curriculum 风格）：**
```python
def auto_curriculum(state, completed_tasks, failed_tasks):
    return llm(f"""
Goal: discover as many diverse capabilities as possible.
Constraint: next task should be slightly harder than current,
not impossibly hard given current state.

Current state: {format(state)}
Completed: {completed_tasks[-10:]}
Failed: {failed_tasks[-10:]}

Propose next task:""", schema=Task)

def explore_then_exploit_loop(env):
    skill_lib = VectorDB[Skill]()
    completed, failed = [], []
    while True:
        state = env.observe()
        task = auto_curriculum(state, completed, failed)
        for attempt in range(4):
            retrieved = skill_lib.search(embed(task), k=5)
            code = llm(code_prompt, task=task, retrieved=retrieved)
            success = run_in_sandbox(code, env)
            if success:
                skill_lib.add(distill_skill(code, task))
                completed.append(task)
                break
        else:
            failed.append(task)
```

**框架对比：** D Pattern 21 — 全部都没 first-class primitive。最接近的是 AutoGen Mixture of Agents（多 layer worker pools 产出多样性）和 ADK ParallelAgent（diverse sub-agents）。

**坑：**
- 无止境探索没预算 → 烧钱
- 没 sandbox 就让 exploration 触碰生产环境
- "Explore everything" 等价于 "exploit nothing"，永远不收敛
- 没 log trajectories → 探索完了学不到东西
- Skill library 增长无管理（duplicate / outdated）

**何时不该用：** 任务空间明确闭合（不需要探索）；不能承担实验失败成本（生产关键路径）

**与其他模式关系：** ToT 同属 Reasoning Techniques；A2 progressive disclosure 是 Memory + RAG 的实现路径；Voyager skill exploration 是 Learning 的实例；exploration trajectories 是 Evaluation / Learning data 的源头

---

# 附录

## A. 21 模式关系图

```
                          [前提]
                  Anthropic Workflow vs Agent
                            │
        ┌───────────────────┼───────────────────────┐
        ▼                                           ▼
    工作流模式                                    自主行动模式
  ┌─────────────┐                            ┌─────────────────┐
  │ 1 Chaining  │──────►分支变多 ──────────► │ 6 Planning      │
  │ 2 Routing   │──────►receivers 是 agent ──│ 7 Multi-Agent   │
  │ 3 Parallel  │                            │ 4 Reflection    │
  └─────────────┘                            │ 5 Tool Use      │
        │                                    └─────────────────┘
        │                                            │
        └───────────────┬────────────────────────────┘
                        ▼
              ┌─────────────────────┐
              │  状态与知识层        │
              │ 8 Memory │ 9 Learn  │
              │ 10 MCP   │ 11 Goal  │
              │   14 RAG            │
              └─────────────────────┘
                        │
                        ▼
              ┌─────────────────────┐
              │  可靠性层            │
              │ 12 Exception        │
              │ 13 HITL             │
              │ 18 Guardrails       │
              │ 19 Evaluation       │
              └─────────────────────┘
                        │
                        ▼
              ┌─────────────────────┐
              │  高级 / 运营          │
              │ 15 A2A              │
              │ 16 Resource         │
              │ 17 Reasoning        │
              │ 20 Prioritization   │
              │ 21 Exploration      │
              └─────────────────────┘
```

## B. 四大框架对比速查表

复用 D_frameworks 文件中的 4 个 framework profiles + 21 行 pattern 对比表（精简版），加一张快速选型表：

| 你想要 | 选 |
|---|---|
| 显式图、状态可视、性能数据 | LangGraph |
| 分布式 actor、async pub-sub | AutoGen v0.4+ |
| 最快搭起 role-task 团队 | CrewAI |
| 容器化 orchestration + Google Cloud | Google ADK |

## C. 阅读路径推荐

- **新手（第一次构建 agent）：** 0 → 1, 2, 5（Tool Use）→ 4（Reflection）→ 8（Memory 基础）→ 19（Evaluation 必装）
- **要做 production-ready：** 12 → 13 → 18 → 19 → 16 (Resource) → 11 (Goal Setting)
- **要做 multi-agent：** 7 → 6 (Planning) → 15 (A2A) → 8 (Memory in multi-agent)
- **要做 lifelong learning agent：** 9 → 10 (MCP for tool ecosystem) → 21 (Exploration) → 8 (skill as memory)
- **优化已上线的 agent：** 19 (evaluate first) → 16 (resource) → 20 (prioritization) → 8 (memory)

## D. 参考文献

- 5 cross-vendor 文献（A1-A5, O1, L1, N1, P1）
- 10 academic papers（R1-R10）
- 4 framework docs（F1-F4）
- 1 Google blog (G1)
- 1 community scaffold (W1 ColtMercer)
- Gulli book reference + 购书链接 + Save the Children 捐款说明

---

## 写章工作分配（for Phase 4）

| Cluster | 章节 | 主要 source files | 估计字数 |
|---|---|---|---|
| Drafter 1 | Ch.0 前言 + Ch.1, 2, 3 (Part I) | A digest, ColtMercer | 8000 |
| Drafter 2 | Ch.4, 5, 6, 7 (Part II) | A, B, C digests | 12000 |
| Drafter 3 | Ch.8, 9, 10, 14 (state/knowledge) | A, C digests | 10000 |
| Drafter 4 | Ch.11, 12, 13, 18, 19 (reliability) | A, O1, B digests | 10000 |
| Drafter 5 | Ch.15, 16, 17, 20, 21 (advanced) | A, B, C digests | 10000 |
| Drafter 6 | 附录 A, B, C, D | All digests | 3000 |

**总计：** 约 53,000 字（中文）。

每个 drafter 严格按本 outline 的章节大纲填充，必须包含 outline 列出的：
- 金句（带 source 标注 [A1] etc.）
- 数字（带 paper / source）
- 文本架构图
- Python 伪代码示例
- 框架对比表
- 坑（至少 5 条）
- 何时不该用
- 与其他模式关系
