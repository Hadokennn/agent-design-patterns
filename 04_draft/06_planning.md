# Ch.6 Planning 规划

> "Whereas it's topographically similar, the key difference from parallelization is its flexibility — subtasks aren't pre-defined, but determined by the orchestrator." — Anthropic [A/A1]

## 6.1 定义

**Planning** 是 agent 在执行前把一个复杂目标分解为一组（动态生成的）子任务，然后逐个或并发执行。和 Prompt Chaining（Ch.1）的区别在于：**Chaining 的步骤是开发者预先写死的；Planning 的步骤是 LLM 在运行时生成的。**

Planning 在文献里至少有三个变体，本章必须显式区分：

1. **Zero-shot trigger（Plan-and-Solve）**：用一句话 prompt 触发模型生成线性 plan，紧跟着执行。
2. **Tree search（Tree of Thoughts）**：显式 BFS / DFS 搜索 thought 树，每个节点被 LLM 评分，pruning + backtracking。
3. **Orchestrator-Workers**：中心 LLM 动态分解，把每个子任务委派给 worker（可并发），最后 synthesize。

三种变体的成本、表达力、适用场景都不同。本章在 6.3 节展开。

**别名映射（来自跨厂商对齐）：**

- **Task Decomposition**（Lilian Weng [A/L1]）= Planning 的学术叫法
- **Orchestrator-Workers**（Anthropic [A/A1]）= Planning 的 hierarchical 实现
- **Hierarchical Process**（CrewAI）= Planning 的 manager-driven 实现
- **CoT / ToT**（[B/R4] 等）= Planning 在单 agent 推理层面的特例

## 6.2 动机：为什么 Planning 不是 Chaining

如果任务是"翻译 → 摘要 → 配图"，开发者**事先知道步骤**——直接 chain（Ch.1）。如果任务是"帮我写一份关于 AI agent 的研究报告"，开发者**不知道**该分成几节、每节查什么资料——必须让 LLM 自己分解。这就是 Planning 出场的地方。

Lilian Weng 在 *LLM Powered Autonomous Agents* [A/L1] 把 Planning 列为 agent 三大支柱之一（与 Memory、Tool Use 并列），并细分了三种分解方法：

1. **Simple prompting**：`"Steps for X.\n1."` 然后让 LLM 续写。
2. **Task-specific instructions**：给特定领域的 plan schema（例如代码任务给 PRD 模板）。
3. **Human input**：人给出 plan 骨架，LLM 填充。

她也直言了一个未解的开放问题：

> "Planning over a lengthy history and effectively exploring the solution space remain challenging." [A/L1]

> "LLMs struggle to adjust plans when faced with unexpected errors, making them less robust compared to humans who learn from trial and error." [A/L1]

LLM planning 是**脆弱的**——这是本章贯穿始终的警告。第 6.6 节会详述。

## 6.3 三种 Planning 范式

### 6.3.1 范式 1：Zero-shot trigger（Plan-and-Solve / PS+）

Wang et al. ACL 2023 [B/R3] 提出的 Plan-and-Solve 是**最便宜**的 planning——只是一个 prompt trigger。

替换 Zero-shot-CoT 的 `"Let's think step by step"` 为两段式：

```text
Let's first understand the problem and devise a plan to solve the problem.
Then, let's carry out the plan and solve the problem step by step.
```

升级版 PS+ 加上变量提取和计算注意提示：

```text
Q: {question}
A: Let's first understand the problem, extract relevant variables and their
corresponding numerals, and make a plan. Then, let's carry out the plan,
calculate intermediate variables (pay attention to correct numerical
calculation and commonsense), solve the problem step by step, and show
the answer.
```

伪代码：

```python
def plan_and_solve(question):
    # Step 1: reasoning generation
    reasoning = llm(f"Q: {question}\nA: {PS_PLUS_TRIGGER}", temperature=0)
    # Step 2: answer extraction
    answer = llm(f"Q: {question}\n{reasoning}\n"
                 f"Therefore, the answer (arabic numerals) is", temperature=0)
    return answer
```

**Plan-and-Solve 的硬数据（text-davinci-003，零示例）[B/R3]：**

- 算术任务平均：PS+ 76.7% vs Zero-shot-CoT 70.4% vs Manual-CoT (8-shot) 77.6%。**零示例做到 1pp 内追平 few-shot CoT。**
- GSM8K：PS+ 59.3% vs Zero-shot-CoT 56.4%。
- SVAMP：75.7% vs 69.9%（+5.8pp）。
- Last Letter Concat：75.2% vs 64.8%（+10.4pp）。

错误分布的改变：calculation errors 7% → 5%，missing-step 12% → 7%。但 **semantic misunderstanding 27% → 27%**——这是 model capability 问题，prompt 救不了。

**PS+ 的限度：**

- 在 GSM8K 上只 +2.9pp，越是难任务增益越小。
- 没有结构化 plan，输出是 free-form 文本——下游无法机械复用。
- 不是真正的 "planner + executor 分离"，是单次推理里"先想后做"的提示词。

**何时用 PS+：** 短任务、不需要结构化 plan、想用零示例提升 zero-shot 推理质量。

### 6.3.2 范式 2：Tree search（Tree of Thoughts）

Yao et al. NeurIPS 2023 [B/R4] 的 Tree of Thoughts 是**最贵**也**最强**的 planning——把 CoT 从一条线性链泛化成显式树搜索。

四个设计维度：

1. **Thought decomposition**：每个节点的粒度（一行公式、一句计划、一个 word）。
2. **Thought generator** `G(p_θ, s, k)`：要么从 CoT prompt i.i.d. 采样 k 个 thought（thought space rich 时用），要么用 "propose prompt" 顺序生成（thought space 受限时用）。
3. **State evaluator** `V(p_θ, S)`：要么独立估值（`sure/likely/impossible` 三档 + 少量 lookahead），要么对状态投票排序。
4. **Search algorithm**：BFS（beam width b，用于 Game of 24、Creative Writing）或 DFS（带 value threshold pruning + backtracking，用于 Crossword）。

```python
def tot_bfs(x, llm, T, b, k):
    S = {x}                                     # 状态集合
    for t in range(T):
        # 1. 每个状态扩展 k 个候选 thought
        S_prime = {(s + [z]) for s in S for z in generator(llm, s, k)}
        # 2. 评估每个候选
        V = {s: evaluator(llm, s) for s in S_prime}
        # 3. 保留 top-b
        S = top_b_by_value(S_prime, V, b)
    best = max(S, key=lambda s: V[s])
    return generator(llm, best, 1)              # 最终输出
```

具体的 propose prompt + value prompt（Game of 24）：

```text
# propose prompt（生成下一步候选）
Input: 2 8 8 14
Possible next steps:
2 + 8 = 10 (left: 8 10 14)
8 / 2 = 4 (left: 4 8 14)
14 + 2 = 16 (left: 8 8 16)
...

# value prompt（评估剩余数能否拼到 24）
Evaluate if given numbers can reach 24 (sure/likely/impossible)
10 14: 10 + 14 = 24. sure
4 4 10: 4 + 4 + 10 = 18; 4 * 10 - 4 = 36; impossible
...
4 9 10 13: (待评估的候选)
```

每个候选采样 3 票投票。Game of 24 用 3 步 thought + b=5。

**ToT 的硬数据 [B/R4]：**

- **Game of 24：ToT (b=5) 74%** vs CoT 4% vs IO 7.3% vs CoT-SC (k=100) 9% vs IO+Refine 27%。**18× 提升。** 即使 b=1 也已经到 45%。
- **Creative Writing**：ToT coherency 7.56 vs CoT 6.93 vs IO 6.19；人类偏好 ToT/CoT = 41/21。
- **5×5 Crossword**：ToT word-level 60% / game-level 20% vs CoT 15.6% / 1%。

**Ablation 是关键证据：**

- 把 backtracking 关掉（b=1 greedy）：60% → 20%。**lookahead + backtracking 是核心。**
- 60% 的 CoT 失败发生在 first step。ToT 之所以赢，是因为它允许"前面错了回头改"——CoT 没这个机制。

**ToT 的代价：**

- 一次 Game of 24 task 访问几十到 ~100 个节点——比 CoT 多两个数量级 API 调用。
- State evaluator 本身是 LLM call 也会错（Crossword ablation：oracle best-state 选中 7/20，heuristic 选中 4/20——pruning 偶尔杀了对的解）。
- 需要手工设计 thought 粒度——不是 zero-effort。
- 只对"可分解 + 可评估"的任务有效。模糊开放题（写营销文案）增益小。

**何时用 ToT：** 组合搜索类问题（数学、谜题、规划、有受限解空间的代码）。其他场景 ROI 很低。

### 6.3.3 范式 3：Orchestrator-Workers

A1 的 *Orchestrator-Workers* workflow [A/A1] 是**生产级 planning** 的主流范式：中心 LLM 动态分解任务，把每个子任务委派给 worker（可以是另一个 LLM call、tool call、子 agent），最后 synthesize 结果。

A1 强调它和 Parallelization（Ch.3 sectioning）的区别：

> "The key difference from parallelization is its flexibility — subtasks aren't pre-defined, but determined by the orchestrator." [A/A1]

伪代码：

```python
@dataclass
class PlanStep:
    step_id: str
    instruction: str
    dependencies: list[str]        # 上游 step_id
    expected_output: str

def orchestrator(task):
    plan_json = llm(
        planner_prompt + task,
        schema=list[PlanStep],
    )
    plan: list[PlanStep] = plan_json

    results: dict[str, Any] = {}
    for step in topological_sort(plan):       # 按依赖排序
        worker_inputs = {
            dep: results[dep] for dep in step.dependencies
        }
        results[step.step_id] = worker(step, worker_inputs)
        # 可以把无依赖的 batch 用 asyncio.gather 并发

    return synthesize(synthesizer_prompt, task, results)
```

**这就是 plan-as-data：** plan 是结构化对象（list of step），可以被 topological sort、并发 dispatch、按需 replan，对应的 worker 输出也是结构化字段。**vs plan-as-prose**（Plan-and-Solve 把 plan 和 execution 混在一段散文里）——后者只能 sequential 走一遍，无法机械复用。生产环境几乎总是 plan-as-data。

**Orchestrator-Workers 的典型 stack：**

```text
Orchestrator (frontier model, 一次性高质量分解)
    ├── Worker 1: code synthesis (cheap model + code tool)
    ├── Worker 2: web search (cheap model + search tool)
    ├── Worker 3: data analysis (cheap model + sql tool)
    └── Worker N: ...
Synthesizer (frontier model, 一次性高质量合成)
```

中央 orchestrator 用强模型（plan 错了全错），worker 可以用便宜模型（每个 worker 任务窄、容易做对）。这是典型的 cost-tiered 设计——和 Routing（Ch.2）的 Haiku/Sonnet tiering 是同一个思想。

**Orchestrator-Workers 的实战案例：**

- **Anthropic multi-agent research system** [A/A2]：lead agent 分解 query → spawn sub-agents 并发探索 → 每个 sub-agent 用 10k+ token 探索后返回 1-2k token 摘要 → lead agent synthesize。这是 sub-agent 作为 context-isolation 策略的范例。
- **MetaGPT** [C/R8]：把 SOP 编码为固定 plan（PRD → Design → Tasks → Code → Tests），每个角色都是 worker。HumanEval pass@1 85.9% vs GPT-4 baseline 67%。
- **AutoGen Mixture of Agents** [D/F3]：orchestrator 分层 dispatch，"layer 0 workers → orchestrator collect → layer 1 workers → ..."。

## 6.4 Plan 表示：Data vs Prose

这一节单独拎出来强调，因为它是生产 vs demo 的分水岭。

**Plan as Prose：**

```text
First, I will search for recent papers on agent design patterns.
Then, I will extract the key concepts from each paper.
Then, I will organize them by category.
Finally, I will write a summary.
```

读起来流畅，**机器无法消费**。下游代码无法：
- 知道有几步
- 知道步骤之间的依赖
- 知道每步的预期输出
- 知道某一步失败了重新执行哪一步

**Plan as Data：**

```python
[
    PlanStep(
        step_id="s1",
        instruction="Search arxiv for papers about agent design patterns from 2023-2025.",
        dependencies=[],
        expected_output="A list of paper metadata (title, authors, abstract, url).",
    ),
    PlanStep(
        step_id="s2",
        instruction="For each paper in s1.output, extract 3-5 key concepts.",
        dependencies=["s1"],
        expected_output="A dict mapping paper_id -> list of concepts.",
    ),
    PlanStep(
        step_id="s3",
        instruction="Group concepts from s2.output by category.",
        dependencies=["s2"],
        expected_output="A dict of category -> list of (concept, source_paper).",
    ),
    PlanStep(
        step_id="s4",
        instruction="Write a 1500-word summary using s3.output as structure.",
        dependencies=["s3"],
        expected_output="A markdown document.",
    ),
]
```

这个版本让你能：
- 拓扑排序，自动找无依赖步骤并发跑
- 每步独立 retry / replan / human-review
- Logging 每步的 input/output trace
- 失败时精确定位是哪一步

**规则：** 任何要进生产的 planning 系统，**plan 必须是结构化数据**。

## 6.5 框架对比

| 框架 | 一等原语 | 怎么写 | 关键差异 |
|---|---|---|---|
| **LangGraph** | Orchestrator-worker | Orchestrator 节点跑 planner LLM 返回 `Section` 列表；conditional edge 用 `Send` 给每个 section 起 worker；synthesizer 节点聚合 | **Plan 是 state 里的 list**；worker 数量动态（`Send` API 在运行时 fan-out） |
| **AutoGen (v0.4+)** | Orchestrator agent | 自定义 `Orchestrator` 分解任务，按层 publish 到 worker topics，最后 final aggregation（Mixture of Agents 模式） | 分层 dispatch，pub-sub 自然异步 |
| **CrewAI** | `Process.hierarchical` + manager | `manager_llm`（或 `manager_agent`）每轮 plan + delegate + validate | **Manager 每轮都 re-plan**，不是 phase-separated |
| **Google ADK** | Hierarchical via `AgentTool` | 顶层 `LlmAgent` 通过调用 `AgentTool(sub_agent)` 来 plan；sub_agent 自己可以有 sub_agents（俄罗斯套娃） | 嵌套层级，每层独立 plan |

[源：D Pattern 6]

四种对比的 takeaway：

- **LangGraph**：plan 即 data 的最佳示范——`Send` API 让 worker 数量在运行时决定，最灵活。
- **AutoGen**：orchestrator 通过 pub-sub 协调，更适合分布式。
- **CrewAI**：manager **每轮都重新规划**——重但灵活，适合需要持续 replanning 的场景。
- **ADK**：递归嵌套，适合天然层级化的任务（"研究总结" → "研究" + "总结" → "研究" = "搜文献" + "读文献"）。

### 6.5.1 LangGraph 范例

```python
from langgraph.graph import StateGraph, START, END
from langgraph.constants import Send
from typing import Annotated, TypedDict
import operator

class State(TypedDict):
    topic: str
    sections: list[Section]
    completed_sections: Annotated[list[str], operator.add]  # 并发写入
    final_report: str

def planner(state):
    sections = planner_llm.invoke([
        {"role": "system", "content": "Decompose the topic into 3-5 sections."},
        {"role": "user", "content": state["topic"]},
    ])
    return {"sections": sections}

def assign_workers(state):
    return [Send("write_section", {"section": s}) for s in state["sections"]]

def write_section(state):
    return {"completed_sections": [writer_llm.invoke(state["section"])]}

def synthesizer(state):
    return {"final_report": synth_llm.invoke(state["completed_sections"])}

builder = StateGraph(State)
builder.add_node("planner", planner)
builder.add_node("write_section", write_section)
builder.add_node("synthesizer", synthesizer)
builder.add_edge(START, "planner")
builder.add_conditional_edges("planner", assign_workers, ["write_section"])
builder.add_edge("write_section", "synthesizer")
builder.add_edge("synthesizer", END)
```

`Send` 是这段代码的灵魂——它让 worker 数量在 planner 返回 sections 之后才决定。

## 6.6 坑（按踩中频率和危害排序）

### 坑 1：Plan 一旦失败不会重新规划（silent continuation）

**症状：** Step 2 报错了，agent 继续往 step 3 跑（因为它把 step 2 的 error message 当成正常 output）。

**根因：** 没设计 replanning trigger。

**对策：**

1. **每步显式标 `status: success | failed`，** 失败时 short-circuit 触发 replan 而不是继续。
2. **Replanner agent：** 一个专门的 LLM 看到 failure 后决定：是重试这一步？跳过？整个 plan 推倒重来？
3. **Failure budget：** 累计 N 次失败强制 HITL escalation。

L1 [A/L1] 把这条标记为 LLM agent 的开放难题：模型不会从错误中学习调整 plan。生产系统必须显式补这个缺。

### 坑 2：Plan 太抽象（worker 不知道做啥）

**症状：** Plan 输出 "first do research"，worker 不知道研究什么。

**对策：**

1. **Planner prompt 强制结构化输出：** 每步必须有 `instruction`（具体到 worker 可直接执行）、`expected_output`（worker 自验证）、`dependencies`（依赖谁的输出）。
2. **Validate plan before execution：** 跑一个 critic 检查 plan 完整性。例如 "Is every step instruction specific enough that a junior engineer could execute it without further questions?"
3. **Plan schema 测试：** 离线生成 100 个 plan，看 worker 执行成功率。低于 80% 就回去改 planner prompt。

### 坑 3：Subtasks 互相依赖但 plan 没标 → 顺序混乱

**症状：** Step 3 用了 step 2 的输出，但 plan 里 step 3 标在 step 1 之后、step 2 之前，结果 worker 拿不到 step 2 的输出。

**对策：**

1. **强制 dependencies 字段** + topological sort 执行。
2. **Cycle detection**：plan 里有循环依赖直接 reject。
3. **Schema validation**：用 pydantic / JSON Schema 在 planner 输出阶段就拦截不合法 plan。

### 坑 4：LLM 把 plan 和 execution 揉在一起输出

**症状：** Plan-and-Solve 的经典问题——模型输出 `"Step 1: search for X. The search returned A, B, C. Step 2: ..."`——plan 和 execution 交织在一段散文里。下游无法机械复用。

**对策：** 强制结构化输出（plan-as-data）。把 plan 阶段和 execute 阶段拆成两个 LLM call。

### 坑 5：长链规划脆弱性（L1 标注的开放问题）

**症状：** Plan 有 8 步，第 5 步出意外，模型不知道前面 4 步的 work 还要不要保留。

**对策：**

1. **Checkpoint：** 每步成功后把中间结果持久化（写文件、写 DB）。Replan 时可以从最近 checkpoint 起。
2. **Plan diff：** Replan 时把"原 plan vs 新 plan"显式做 diff，明确哪些步骤复用、哪些重做。
3. **Short plans：** 每个 plan 不超过 5-7 步。长任务用层级嵌套（plan of plans）而不是平铺。

### 坑 6：ToT 的 token 爆炸

**症状：** 跑一道 Game of 24 烧 50× 的 token。

**对策：**

- **限定 b（beam width）和 T（depth）：** 大多数任务 b=3, T=3 已经足够。
- **Pruning 阈值要狠：** value < 0.3 直接砍掉。
- **复合 stop signal：** 如果 b=1 在某条 path 上已经 `sure → sure → sure`，提前 commit。
- **判断是否值得 ToT：** 离线对比 CoT vs ToT 在你任务上的 absolute lift。<5pp 的 lift 不值得 50× cost。

### 坑 7：把"做 plan"的成本算到任务成本里

**症状：** 简单任务（"翻译这段话"）用 orchestrator-workers 反而比直接调 LLM 贵 10×。

**对策：** **任务复杂度阈值判断。** 简单任务不要 plan：

```python
def maybe_plan(task):
    complexity = llm(
        f"Rate task complexity 1-5: '{task}'. "
        f"Output only the integer. "
        f"1 = single API call, 5 = needs 5+ subtasks.",
        model=cheap,
    )
    if int(complexity) <= 2:
        return direct_execute(task)
    return orchestrator(task)
```

这个 gate 是 A1 "find the simplest solution possible" 原则 [A/A1] 的直接落实。

## 6.7 何时不该用

- **任务是单步的。** 翻译、摘要、分类——直接 LLM call。Plan 增加延迟和 cost，没有收益。
- **分解出来的 subtasks 比直接做还复杂。** 典型反例：用 LLM plan "怎么算 2 + 2"——花 5 倍 token 算出和不 plan 一样的答案。
- **执行结果不可预测以至于 plan 几乎注定要 replan。** 例如交互式对话、动态环境探索——直接用 ReAct loop（Ch.5），让 model 在每一步看到结果后再决定下一步。Plan 在动态环境里是 stale 的，replan 成本可能比一开始就 ReAct 还高。
- **任务有明确的固定步骤。** 直接用 Prompt Chaining（Ch.1）—— 不需要 LLM 重新决定步骤。
- **延迟敏感场景。** Plan 阶段是额外一次 LLM call（通常用 frontier model），加几秒延迟。客服首响、实时翻译不能接受。

## 6.8 与其他模式的关系

- **Planning 输出由 Prompt Chaining（Ch.1）或 Parallelization（Ch.3）执行。** Plan 是"step list"，执行就是把 list 按依赖跑——这就是 chaining / parallelization。
- **Planning 失败时由 Exception Handling（Ch.12）触发 replan。** 详见 6.6 坑 1。
- **Planning ⊃ Reasoning Techniques（Ch.17）：** ToT 既是 Planning 也是 Reasoning。CoT 是 plan-as-prose 的退化情形。
- **Planning 与 Multi-Agent（Ch.7）紧密耦合：** Manager pattern 的 manager 本质就是 orchestrator；hierarchical 多 agent 系统就是嵌套 plan。
- **Planning 与 Goal Setting（Ch.11）：** Plan 是为 goal 服务的，goal 决定 plan 是否完成。
- **Planning vs Reflection（Ch.4）：** Reflection 是事后修订，Planning 是事前分解。两者经常组合：plan → execute → reflect on each step output → replan if needed。
- **Sub-agent fan-out（A2）：** 是 Orchestrator-Workers 的 context-isolation 变体——每个 worker 拥有干净 context，回报压缩摘要。详见 Ch.7 的 multi-agent 章。

## 6.9 小结

Planning 的三个范式按 ROI 排序：

1. **Orchestrator-Workers** 适合 95% 的生产场景——结构化 plan + 可并发 worker + cost-tiered（强 planner + 弱 worker + 强 synthesizer）。
2. **Plan-and-Solve** 是单 LLM call 的轻量增强——零示例下能拿到接近 few-shot CoT 的效果，但下游难以复用。
3. **Tree of Thoughts** 是高 ROI 的 niche 方案——只在组合搜索问题（Game of 24 类）上值得 50× cost。

三条贯穿全章的判断准则：

- **Plan as data, not prose.** Plan 必须是结构化对象，下游才能机械消费。Plan-and-Solve 的散文式 plan 适合做 demo，不适合做生产。
- **Replanning is not optional.** LLM plan 是脆弱的（L1 [A/L1] 标注的开放问题）。设计阶段必须给 replan 留接口，不是事后补丁。
- **Don't plan what you can't decompose.** 任务复杂度阈值低于 2 时直接 execute，跳过 plan——A1 "find the simplest solution possible" 是金科玉律。

最后回到 Anthropic 的判断：

> "If a human engineer can't definitively say which subtasks to use in a given situation, an AI agent can't be expected to do better." [A/A3 改编]

如果你自己都不知道一个任务该怎么分，让 LLM 帮你分大概率也不对。Planning 不是魔法——它是把人类已经懂的分解过程交给模型做高带宽版本。
