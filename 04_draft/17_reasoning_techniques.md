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
