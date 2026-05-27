# Ch.11 Goal Setting and Monitoring 目标设定与监控

## 定义

Goal Setting and Monitoring 把"goal"从隐藏在 prompt 里的隐式概念，提升为机器可读、可验证、可监控的 first-class 对象。它包含三件事：

1. **Goal 表示**：把要做的事情写成结构化 spec（不只是自然语言）
2. **Progress monitoring**：执行过程中持续比对状态 vs 目标
3. **Exit / replan triggers**：什么时候判定完成、失败、escalate、replan

agent loop 的本质是 *while-not-done*，所以每个 agent 都有 goal——区别只是这个 goal 是 prompt 里一句模糊的"help the user"，还是一个带 success criteria、max steps、escalation rule 的 GoalSpec。前者你永远不知道何时该停，后者每一步都能回答"我离 done 还有多远"。

OpenAI O1 给出的 exit condition 类型谱系是这一章的工程支点 [O1]：

> Common exit conditions include tool calls, a certain structured output, errors, or reaching a maximum number of turns. [O1]

四种：final-output tool 被调用 / 一定 turn 内 no tool call（agent 自认完成）/ 不可恢复 error / max turns。每一种都是 *while* 循环退出条件——goal monitoring 的具体实现就是把这些 condition 编程进 loop。

## 动机

为什么不能让 prompt 隐式承载 goal？三类失败模式：

**1. Goal 漂移。** prompt 写"help the user research X"，agent 第 5 步开始 research Y——LLM 自由解释什么算"help"，没人能事后说它错了。

**2. 永不退出。** 没 max_steps，没 success criteria，agent 反复打磨"为了更好"。L1 引用 AutoGPT 的 system prompt 这条非常关键 [L1]：

> Every command has a cost, so be smart and efficient. Aim to complete tasks in the least number of steps. [L1, AutoGPT prompt]

每个 command 都有成本——token 成本、latency 成本、错误传播成本。没有显式 goal 监控，agent 没有"完成度"概念，也就没有"够了"的判据。

**3. 静默偏离环境真实状态。** agent 自报"完成了"实际没完成。A1 强调的反制是 ground truth：

> During execution, it's crucial for the agents to gain 'ground truth' from the environment at each step. [A1]

每一步都要从环境取真实信号（tool 返回、API 响应、文件 diff），不能让 agent 自我陈述代替观察。

## 结构

### Goal 表示三层

按结构化程度从弱到强：

**Layer 1: NL goal in prompt（最常见、最弱）**

```
"You are a research assistant. Help the user write a report on X."
```

完成判据 = LLM 自己觉得。能用，但不可监控。

**Layer 2: Structured goal spec**

```python
@dataclass
class GoalSpec:
    objective: str
    success_criteria: list[Callable[[State], bool]]   # 函数返回 bool
    max_steps: int
    priority: int
    time_budget_s: float
    escalate_on: list[str]   # e.g., ["error_threshold", "low_confidence", "high_stakes_action"]
```

success_criteria 是可执行函数，不是文字描述——这是关键。"report 完成"不能是"LLM 觉得 report 完了"，而是"`exists('report.md') and word_count('report.md') >= 800 and contains_section('report.md', 'Conclusion')`"。

**Layer 3: Verifiable specification（PRD-as-goal）**

MetaGPT (R8) 在多 agent 协作里把这层做到极致：goal 不是一句话，而是一份完整的 PRD（Product Requirements Document），里面有 user stories、success metrics、acceptance criteria、test plan [R8]。后续每个 agent（architect / engineer / tester）都拿着这份 PRD 工作，最终 deliverable 必须满足 PRD 里写明的可测条款。这是把 software engineering SOP 直接搬进 agent 协作的产物。

verifiable spec 的强度排序：可执行测试 > checklist > 自然语言 success criteria > "你看着办"。

### Monitoring loop

```
┌─────────────────────────────────────────────────────────────┐
│                       AGENT LOOP                            │
│                                                             │
│   ┌────────┐    ┌────────┐    ┌────────────┐    ┌──────┐    │
│   │ decide │──► │ execute│──► │ observe    │──► │update│    │
│   │ action │    │ action │    │ environment│    │state │    │
│   └────────┘    └────────┘    └─────┬──────┘    └──┬───┘    │
│        ▲                            │              │        │
│        │                            ▼              ▼        │
│        │                     ┌─────────────────────────┐    │
│        │                     │      MONITORING         │    │
│        │                     │  - check success_       │    │
│        │                     │    criteria(state)      │    │
│        │                     │  - check drift / stall  │    │
│        │                     │  - check escalation     │    │
│        │                     │  - check max_steps      │    │
│        │                     │  - check time_budget    │    │
│        │                     └────────┬────────────────┘    │
│        │                              │                     │
│        │      ┌──────────────┬────────┴───────┬─────────┐   │
│        │      ▼              ▼                ▼         ▼   │
│        │   continue      escalate         replan      exit  │
│        └──────┘          (Ch.13)          (Ch.6)             │
└─────────────────────────────────────────────────────────────┘
```

每个 tick 都问四个问题：success criteria 满足了吗？需要 escalate 吗？步骤够了应该 replan 吗？预算用完了吗？

### Exit conditions 谱系

O1 列出的四种 [O1]，每种对应不同的 loop 结束语义：

| Exit type | 触发条件 | 典型用途 |
|---|---|---|
| **Final-output tool** | agent 调用 `submit_answer()` / `done()` / `finalize_report()` | 任务明确有"交付"动作 |
| **No tool call** | 一定轮次内 agent 不再调 tool | 开放式任务，agent 自己觉得做完 |
| **Error** | 不可恢复 error / 超出 retry budget | 失败 fallback |
| **Max turns** | step ≥ max_steps | 兜底硬 cap |

四种应当**同时存在**（OR 组合），不是 either-or。生产里少了任何一种都有翻车样本——只有 final-output tool 没 max_turns，模型抽风时永远不调 final-output → 永不退出；只有 max_turns 没 success criteria，到了 max_turns 但模型其实已经做完两步，浪费 N-2 步算力。

## 示例

### 一个 GoalSpec + monitoring 的最小实现

```python
from dataclasses import dataclass, field
from typing import Callable, Literal
import time

@dataclass
class GoalSpec:
    objective: str
    success_criteria: list[Callable[[dict], bool]]
    max_steps: int = 20
    priority: int = 0
    time_budget_s: float = 600.0
    escalate_on: list[str] = field(default_factory=lambda: ["high_stakes_action"])

Outcome = Literal["success", "escalated", "max_steps", "timeout", "fatal_error"]

def goal_driven_agent(goal: GoalSpec, initial_state: dict,
                      decide, execute) -> tuple[Outcome, dict]:
    state = dict(initial_state)
    state["_step"] = 0
    state["_start_ts"] = time.time()

    for step in range(goal.max_steps):
        state["_step"] = step

        # 1. progress check FIRST (避免无谓再调一次)
        if all(c(state) for c in goal.success_criteria):
            return "success", state

        # 2. budget check
        if time.time() - state["_start_ts"] > goal.time_budget_s:
            return "timeout", state

        # 3. decide next action
        try:
            action = decide(state, goal)
        except Exception as e:
            state["_last_error"] = str(e)
            return "fatal_error", state

        # 4. escalation gate BEFORE execute (高风险动作先 HITL)
        if should_escalate(action, state, goal):
            return "escalated", state

        # 5. execute + observe + update
        observation = execute(action)
        state.update(observation)

    return "max_steps", state    # max steps reached without success


def should_escalate(action, state, goal: GoalSpec) -> bool:
    if "high_stakes_action" in goal.escalate_on:
        if action.get("destructive") or action.get("amount", 0) > 1000:
            return True
    if "low_confidence" in goal.escalate_on:
        if action.get("confidence", 1.0) < 0.5:
            return True
    if "error_threshold" in goal.escalate_on:
        if state.get("_consecutive_errors", 0) >= 3:
            return True
    return False
```

注意几个生产级细节：
- **success check 在 decide 之前**：避免上一轮其实已经完成了，再多调一次 LLM。
- **escalate 在 execute 之前**：高风险动作（删数据、转账）先停下问人，不是做完了再来反悔。
- **outcome 是结构化枚举**：调用方按 outcome 决定 replan / retry / 报警 / 升级。

### success_criteria 写成可执行函数

```python
def make_report_writing_goal(topic: str, out_path: str) -> GoalSpec:
    return GoalSpec(
        objective=f"Write a publishable report on {topic}",
        success_criteria=[
            lambda s: os.path.exists(out_path),
            lambda s: word_count(out_path) >= 800,
            lambda s: has_section(out_path, "Conclusion"),
            lambda s: count_citations(out_path) >= 3,
            lambda s: not has_lorem_ipsum(out_path),
        ],
        max_steps=30,
        time_budget_s=900,
        escalate_on=["error_threshold"],
    )
```

每个 lambda 都是机器可验证的判据。LLM 不参与"是否完成"的最终判断——只参与"下一步做什么"。这是 *separation of concerns*：generation 用 LLM，verification 用代码。

如果某个 criterion 实在没法用代码判断（"文章逻辑通顺"），退而求其次用一个 LLM judge，但**必须用与生成 agent 不同的模型 / 不同的 prompt**，避免 self-evaluation blindness（同一个模型既出题又判题，往往倾向"判通过"）。

### MetaGPT 风格的 PRD-as-goal

```python
# 简化版 PRD goal 结构，参考 R8 MetaGPT
@dataclass
class PRDGoal:
    project_name: str
    user_stories: list[str]                     # "As a user, I want to..."
    success_metrics: list[tuple[str, str]]      # (metric_name, target)
    acceptance_tests: list[Callable[[Repo], bool]]
    out_of_scope: list[str]                     # 显式排除的需求
    deadline_iso: str
```

R8 的关键洞察：goal 越正式（PRD 级），下游 agent 越能并行无歧义工作 [R8]。NL goal 让每个 agent 各自解释一遍，发散风险高；PRD 让歧义在 spec 阶段就消解。

代价是上游 spec 编写成本——所以 PRD-as-goal 只适合多 agent、跨 session、跨人协作的场景。单 agent 一次性任务用 PRD 是 over-engineering。

## 框架对比

D Pattern 11 [D Pattern 11]：

| Framework | Goal 表达 | Completion 检查 |
|---|---|---|
| **LangGraph** | 无 first-class，goal 进 `State` TypedDict 某字段 | 用户写 reducer 节点验证 |
| **AutoGen** | 无 first-class，goal 是首条 published Message 内容 | orchestrator 自己判断 |
| **CrewAI** | **`Agent.goal` + `Task.description` + `Task.expected_output`** | hierarchical mode 的 manager 验证 |
| **Google ADK** | 无 first-class，goal 进 `LlmAgent.instruction` | `LoopAgent.exit_condition` 是最接近 built-in 的 |

**CrewAI 是唯一在 agent / task 类型上有显式 goal 字段的框架** [D Pattern 11]：

```python
Agent(role="Senior Researcher", goal="Find and summarize X")
Task(description="...", expected_output="A 200-word summary with at least 3 citations.")
```

`expected_output` 是 completion criteria 的 NL 表达。hierarchical mode 下 manager agent 会拿 `expected_output` 去核对子任务交付。这比把 goal 埋在 instruction 字符串里清晰一个数量级，但仍然是 NL judge——真正的 verifiable spec 还得自己往 task 上挂 guardrail callable。

**ADK 的 `LoopAgent.exit_condition` 是最接近 built-in goal-satisfaction loop 的** [D Pattern 11]：

```python
loop = LoopAgent(
    name="RefinementLoop",
    sub_agents=[generator, critic, refiner],
    max_iterations=3,
    exit_condition="PASS",   # critic 输出 "PASS" 时退出
)
```

`exit_condition` 字符串匹配 critic 的输出，命中就退出。简单，但表达力有限——无法表达"满足 3 个条件中的 2 个就 OK"这种复合判据。

LangGraph 和 AutoGen 完全把 goal monitoring 交给用户——自己在 reducer / orchestrator 里写。灵活但每次都要重发明。

## 坑

**Goal 太 vague（"help the user"）→ 永远不知道完成没。** Layer-1 goal 的典型病。fix：哪怕只写一句 NL goal，也强制带 *exit condition example*——"完成的标志是：用户回复 'thanks, that's all' 或 agent submit 了 final_answer"。

**没 max_steps cap → agent 跑死循环。** Reflexion 的失败检测器之一就是"hallucination = consecutive identical actions"[L1]——agent 反复做同一件事，环境也反复回同一个 observation。一定要硬 cap，并且把 max_steps 命中当成 *learning signal*（这次任务设计可能有问题），不是单纯"agent 蠢"。

**Success criteria 用 LLM judge → judge 自己说谎。** 同模型 self-evaluation blindness 已经被 Reflexion / Reflection 章节反复警告。fix：(a) 用不同模型当 judge；(b) 优先用代码判据；(c) 必须 LLM judge 时，让 judge 同时输出"通过理由"和"未通过理由"，pass 时检查"未通过理由"是否非空。

**多个 goal 冲突，没有优先级解决机制。** 用户同时给"快速完成" + "高质量"——这两个常常打架。fix：goal 上挂 priority 字段，冲突时按 priority 取舍；多 goal 场景请配合 Pattern 20 Prioritization。

**Done 信号设计糟糕。** agent 自报 done 但实际只完成了 60%。A1 的 ground truth 原则就是为这条服务 [A1]：每步取环境真实信号比对 success_criteria，不要听 agent 自己怎么说。

**Escalation 阈值定太松。** 每次都问人，HITL 体验崩盘。定太严，高风险动作偷偷执行了，事后补救。fix：(a) 在测试环境用真实流量校准；(b) 给 escalation 一个明确的 risk tier（low / medium / high），不同 tier 走不同 reviewer / SLA。

**Goal 变了不通知 agent。** 长任务跑了一半，PM 改需求。agent 还在按旧 goal 推进。fix：goal 也应该可热更新，agent loop 每 N 轮 reload 一次 GoalSpec。这要 agent 框架支持，绝大多数还不行——这是个未解决的工程问题。

**Time budget 监控只在结尾。** agent 跑到 max_steps 才发现已经超时 5 分钟。fix：time check 必须在每一轮开头，跟 step counter 平级。

## 何时不该用

- **单轮简单任务。** "把这句话翻译成英文"——goal 就是 prompt 本身，没有"进展"概念，GoalSpec 是噪音。
- **离线批处理任务。** 跑完一批数据，无 progress 概念，结果好坏离线评估。这种用 evaluation pipeline (Ch.19) 不用 monitoring loop。
- **纯响应式 chat。** 用户消息 → 模型回 → 完事。没有持续 goal 状态需要监控。
- **goal 本身就在变。** 探索性研究 agent（Ch.21 Exploration），目标就是"看到有意思的就追"，强行写 success_criteria 反而限死发挥。这种用 budget cap（max_steps + time_budget）取代 success criteria。

## 与其他模式关系

- **Planning (Ch.6)** 把 goal 分解成子 task。Planning 是产生 *如何实现* 的方案，Goal Setting 是定义 *什么算实现*。两者天然耦合：plan 的每个 step 都应该映射到 goal 的一部分 success_criteria。
- **Exception Handling (Ch.12)** 处理 goal 进展失败：error 阈值 / consecutive failure / stalled progress 都是 exit condition 的触发器。
- **Human-in-the-Loop (Ch.13)** 是 escalation 路径。GoalSpec 的 `escalate_on` 决定何时 HITL；HITL 决定如何 HITL。
- **Evaluation and Monitoring (Ch.19)** 是离线 goal 验证；本章的 monitoring 是在线（runtime）。eval pipeline 让你回答"我的 GoalSpec 设计本身是否合理"，monitoring 让你回答"这一次执行是否走在 goal 上"。
- **Prioritization (Ch.20)** 是多 goal 冲突解决机制。一个 agent 同时背 5 个 goal，priority 字段 + dispatcher 决定先做哪个。
- **Reflection (Ch.4)** 在 self-critique 时天然检查 goal：critic 的判据通常就是 success_criteria 的子集。
- **Memory (Ch.8)** 持久化 goal 状态：长任务跨 session continue 时，goal + 当前 progress 必须 serialize 进 long-term memory。

把 goal 显式化，是把 agent 从"全能助手"变成"可监控、可问责工程组件"的关键一步。这一步做不到，所有上层 reliability pattern（Exception / HITL / Guardrails / Eval）都站不稳——因为你不知道 *什么算正常*，也就没法定义 *什么算异常*。
