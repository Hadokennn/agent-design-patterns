
> [← 返回总索引](README.md)

## 本部分目录

- [Ch.4 Reflection 反思](#ch4-reflection-反思)
- [Ch.5 Tool Use 工具调用](#ch5-tool-use-工具调用)
- [Ch.6 Planning 规划](#ch6-planning-规划)
- [Ch.7 Multi-Agent Collaboration 多 Agent 协作](#ch7-multi-agent-collaboration-多-agent-协作)

---

# Part II — 自主行动模式（Agentic Patterns）

> 共同特征：LLM 自己决定下一步做什么（包括是否继续）。强大但有 compounding error 风险，必须配套 Guardrails + Evaluation。

---

# Ch.4 Reflection 反思

> "What if you automate the step of delivering critical feedback, so the model automatically criticizes its own output and improves its response? This is the crux of Reflection." — Andrew Ng [N1]

## 4.1 定义

**Reflection** 让 agent（或一对 agent）批评自己的输出并迭代改进。这是 2024 年 Andrew Ng 提出"4 大 agentic design patterns"中最早被产品化的一个 [N1]，也是历史上被多次重命名的同一个模式：

| 名字 | 出处 | 强调点 |
|---|---|---|
| Reflection | Andrew Ng [N1] / Schmid [P1] | 普及术语 |
| Evaluator-Optimizer | Anthropic [A1] | 工作流视角，两个 LLM 角色 |
| Self-Refine | Madaan et al. NeurIPS 2023 [R6] | 单 LLM 三角色 |
| Reflexion | Shinn et al. 2023 [R2] | 加 episodic memory 的"verbal RL" |
| CRITIC | Gou et al. 2024 | 加外部 verifier 的版本 |

本章把它们统一在 Reflection 这把伞下，但**显式区分三种典型实现**——它们的成本、强度、失败模式都不同。

**核心结构**永远是同一个 loop：

```text
generate → critique → (PASS?)
              │
              └─ no → refine → critique → ...
```

退出条件是 `PASS` 信号、达到 max iterations、或改进幅度低于阈值。

## 4.2 动机：人类写作的迭代过程

A1 的描述是：

> "This is analogous to the iterative writing process a human writer might go through when producing a polished document." [A1]

没有人一次写出最终版。第一稿大概率有错字、有结构问题、有论证 gap。人类的工作流是 draft → 自己读一遍 → 改 → 给同事看 → 再改。Reflection 是把这条 loop 编码进 agent。

Ng 的原话更直接：

> "I've been delighted by how much it improved my applications' results." [N1]

注意他用了 "delighted"。Reflection 是"低门槛、高收益"模式的代表——加 30 行代码，准确率经常能跳 10-50pp。下面三个数字是本章的核心证据：

- **Self-Refine [R6] 在 GPT-4 Dialogue Response 上：25.4% → 74.6%（+49.2pp）** 偏好度。
- **Reflexion [R2] 在 HumanEval pass@1：91.0%**，对比 GPT-4 baseline 80.1%，对比之前 SOTA（Codex+CodeT GPT-3.5）65.8%。+11pp。
- **Self-Refine 在数学推理上：+0.2pp**——几乎无效。这条反例和上面两条一样重要。

最后这一条是本章最需要警示的事情。Reflection 不是万能。当模型**识别不出自己错的地方**时，整个 loop 退化为 no-op 或更糟。Madaan et al. 报告：ChatGPT 在 GSM8K 上 94% 的 self-feedback 是 "everything looks good" [R6]。这就是 **self-evaluation blindness**，4.6 节会展开。

## 4.3 三种实现

Reflection 的三种典型实现按"角色分离度"递增排列。

### 4.3.1 实现 A：单 LLM 三角色（Self-Refine）

Madaan et al. NeurIPS 2023 [R6] 的 Self-Refine 是最朴素的版本：同一个 frozen LLM 通过三个 few-shot prompt 扮演三个角色——

- **Generator** `p_gen`：给定任务 x，产出初稿 y₀。
- **Feedback provider** `p_fb`：批评 y_t，产出 specific + actionable 的 critique fb_t。
- **Refiner** `p_refine`：消费完整历史 `x ∥ y₀ ∥ fb₀ ∥ ... ∥ y_t ∥ fb_t`，写出 y_{t+1}。

```python
def self_refine(x, max_iter=4):
    y = llm(p_gen + x)                            # 初稿
    history = [(y, None)]
    for t in range(max_iter):
        fb = llm(p_fb + x + y)                    # 评审
        if "APPROVED" in fb or stop_signal(fb):
            break
        prefix = "".join(f"{yi}\n{fbi}\n" for yi, fbi in history)
        y = llm(p_refine + x + prefix + fb)       # 修订
        history.append((y, fb))
    return y
```

无需训练、无需多模型、无需 RL，只需要三个 prompt 模板。

**关键设计：feedback prompt 必须给出 specific + actionable 的 critique。** 这是 Self-Refine 的 load-bearing component。Madaan et al. 的 ablation：

- 用 generic feedback（"this could be better"）→ 大部分增益消失。
- 完全去掉 feedback，只重新采样 → 增益归零（Sentiment Reversal 任务 43.2 → 31.2 → 0）。

具体的 feedback prompt 例子（code optimization 任务）：

```text
# p_fb 的 few-shot block
Input code:
def sum(n):
    res = 0
    for i in range(n+1):
        res += i
    return res
Feedback:
This code is slow as it uses a for loop which is brute force. A better
approach is to use the formula sum = n*(n+1)/2 which runs in O(1).
```

注意 feedback 不是 "this is slow"，而是 "use the formula `n*(n+1)/2`"——具体到能让 refiner 直接照做。

**Self-Refine 的硬数据 [R6]（GPT-4，平均 7 个任务）：**

- Dialogue Response: 25.4 → 74.6（+49.2pp）
- Sentiment Reversal: 3.8 → 36.2（+32.4pp）
- Code Optimization: 27.3 → 36.0（+8.7pp）
- Constrained Generation（30 concept keywords）: 15 → 45（+30pp）
- **Math GSM8K: 92.9 → 93.1（+0.2pp）** ← 这是本章的警示数字

迭代次数 vs 增益：单调上升但 diminishing returns。Constrained Generation 任务 y₀=29.0 → y₁=40.3（+11.3）→ y₂=46.1（+5.8）→ y₃=49.7（+3.6）。第一轮提升最大，往后 marginal。

### 4.3.2 实现 B：Generator + Critic 两 agent（Evaluator-Optimizer）

A1 的 *Evaluator-Optimizer* workflow [A1] 把生成者和评审者**拆成两个 LLM**——通常用不同 prompt，可以选不同模型（critic 可以贵一些、generator 可以便宜一些，或反过来）。

```python
def evaluator_optimizer(task, max_iter=4):
    draft = generator_llm(generator_prompt + task)
    for _ in range(max_iter):
        verdict = critic_llm(critic_prompt + task + draft)
        if verdict.approved:
            return draft
        draft = generator_llm(
            generator_prompt + task +
            f"\nPrevious draft:\n{draft}\n" +
            f"\nFeedback:\n{verdict.feedback}\n" +
            "Rewrite the draft addressing the feedback."
        )
    return draft  # 兜底返回最后一稿
```

A1 给出适用的两个前提条件：

1. **Human feedback demonstrably improves the response.**（人类反馈能改进 → 否则 critic 也帮不上）
2. **The LLM can produce feedback of that quality.**（模型能给出那个质量的反馈 → 否则 critic 是噪音）

这两个前提缺一不可。第 4.6 节的 self-evaluation blindness 就是 #2 被破坏的情形。

**Generator vs Critic 拆开的好处：**

- Critic prompt 可以专注 "找问题"，generator prompt 专注 "造内容"——单个 prompt 不必既会写又会改。
- 可以用更便宜的 critic（多数 review 不需要 frontier model）或更贵的 critic（让 reasoning model 当裁判）。
- 可观测性更好：两个 LLM call 分别打 trace，能精确知道是 generator 弱还是 critic 弱。

### 4.3.3 实现 C：Actor + Evaluator + Self-Reflection LM with episodic memory（Reflexion）

Shinn et al. 2023 [R2] 的 Reflexion 把 Reflection 从单轮 task 升级为**多 trial 的 "verbal reinforcement learning"**：不更新权重，而是更新一个文本形式的 episodic memory。

三个 LM 协作：

- **Actor**（如 ReAct 或 CoT agent）：执行任务，产出 trajectory τ_t。
- **Evaluator**：给 trajectory 打分 r_t。QA 用 exact match，决策任务用 heuristic 或 LLM judge，代码用 self-generated unit tests。
- **Self-Reflection LM**：把 `{τ_t, r_t}` 转成第一人称 critique sr_t——"我这次做错了什么、下次该怎么做"。

```python
def reflexion(task, actor, max_trials=10, Omega=3):
    memory = []   # 长期：文字反思，滑动窗口 capped at Omega
    for trial in range(max_trials):
        trajectory = actor.run(task, memory=memory)         # ReAct / CoT
        reward = evaluator.score(trajectory)                # binary / scalar
        if reward == PASS:
            return trajectory
        reflection = self_reflection_lm(task, trajectory, reward)
        memory.append(reflection)
        if len(memory) > Omega:
            memory.pop(0)                                   # 丢最旧
        environment.reset()                                 # 新 trial
    return None  # 放弃
```

具体的 reflection 例子（ALFWorld 任务，引自 [R2]）：

> "In this environment, my plan was to find a mug then find and use a desklamp. However, the task says to examine the mug with the desklamp. I should have looked for the desklamp first, then looked for the mug. In the next trial, I will go to desk 1, find the lamp, then look for the mug."

这条 reflection 会被 prepend 到下一次 trial 的 prompt 里，actor 据此调整策略。

**Reflexion 的硬数据：**

- **HumanEval Python pass@1: 91.0%**（Reflexion + GPT-4）vs 80.1% GPT-4 baseline vs 65.8% 此前 SOTA。+11pp。
- **ALFWorld**: 130/134 任务在 12 trials 内解决；ReAct baseline 在 trial 6 后 plateau 在 ~75%。
- **HotpotQA**: +20pp absolute over CoT/ReAct baselines（这两者多次 retry 也没改进）。
- **Leetcode Hard**: 15.0% vs 7.5% GPT-4 baseline。

**Ablation 是关键证据：**去掉 verbal self-reflection 但保留 retry → 性能跌回 baseline（60% vs 68%）。**真正起作用的是反思本身，不是单纯的重试。**

## 4.4 何时 PASS / 何时停

退出条件设计是 Reflection 工程化的关键。三种通行方案：

1. **Hard signal**：Critic 输出包含特定 sentinel（`APPROVED`、`PASS`、`<done>`）。简单但要求 critic 严格遵守格式。
2. **Score threshold**：Critic 输出 1-10 评分，>= 8 即可。容忍格式变化但需要 critic 校准。
3. **Δ-based stopping**：连续两轮改进幅度 < ε → 停。最稳健但需要可比较的 metric。

无论哪种方案都必须配 `max_iter` 兜底。Self-Refine 论文 [R6] 用的是 max_iter = 4，因为绝大多数 task 第 3-4 轮已经收敛，再迭代是浪费。

## 4.5 框架对比

| 框架 | 一等原语 | 怎么写 | 关键差异 |
|---|---|---|---|
| **LangGraph** | Evaluator-Optimizer（conditional edge loop） | Generator 节点 + Critic 节点，conditional edge：`approved` → END，`revise` → loop 回 Generator | 用图边构造循环，没有专门的 loop 容器，由你自己接环 |
| **AutoGen (v0.4+)** | Reflection（pub-sub Coder/Reviewer） | `CoderAgent` 发布 `CodeReviewTask` → `ReviewerAgent` 发布 `CodeReviewResult(approved=bool)` → false 则 coder 重生成 | 循环从 pub-sub 协议中"涌现"，agents 互相 republish 直到 reviewer 返回 APPROVE |
| **CrewAI** | **没有 first-class primitive** | 用 `Process.sequential` 链一个 generator task + 一个 reviewer task；reviewer 拒绝时由 app code 手动重跑 crew | 框架级别**没有 loop 原语**，必须在外层 Python 里手动 retry |
| **Google ADK** | `LoopAgent` with exit_condition | Generator 和 Critic 是 `LoopAgent` 的 sub_agents；当 critic 写 `PASS` 到 `condition_key` 时退出 | **唯一把 Reflection 抽象为一等容器的框架** |

[源：D Pattern 4]

四家对比的核心 takeaway：

- LangGraph 把 reflection 表达为**图里的一个回边**——灵活，但你要自己想清楚什么时候断环。
- AutoGen 把 reflection 表达为**pub-sub 消息回流**——分布式友好，但调试 cascading message 很痛。
- CrewAI **没有**——这是 CrewAI 的一个明显短板。如果你的核心模式是 reflection，别用 CrewAI。
- ADK 是**最直接的**——`LoopAgent(sub_agents=[gen, critic], condition_key="feedback", exit_condition="PASS", max_iterations=4)` 一行表达整个模式。

### 4.5.1 框架示例：ADK 写法

```python
from google.adk import LlmAgent, LoopAgent

generator = LlmAgent(
    name="Generator",
    instruction="Write a draft response to the user's question. Output ONLY the draft.",
    output_key="draft",
)

critic = LlmAgent(
    name="Critic",
    instruction=(
        "Review the draft in {draft}. If the draft is high quality and "
        "addresses the user's question, output exactly 'PASS' to feedback. "
        "Otherwise, output specific actionable feedback to improve the draft."
    ),
    output_key="feedback",
)

refinement_loop = LoopAgent(
    name="ReflectionLoop",
    sub_agents=[generator, critic],
    condition_key="feedback",
    exit_condition="PASS",
    max_iterations=4,
)
```

ADK 把"循环 + 退出条件 + 最大迭代"打包成一个容器。其他框架要达到同样表达力需要 20-50 行胶水代码。

## 4.6 坑（本章最重要的部分）

### 坑 1：Self-evaluation blindness（最致命）

**症状：** Self-Refine 在 GSM8K 上 +0.2pp [R6]。94% 的 ChatGPT self-feedback 是 "everything looks good"——但答案明明是错的。

**根因：** 当模型**没有能力识别错误**时（典型如 math reasoning、复杂代码的 edge case），critic 等于一个永远说 OK 的橡皮图章。Reflection loop 退化成"生成一稿 → 自己说没问题 → 返回错答案"。

Madaan et al. 对失败案例的归因：
- 33% 是 wrong error localization（找错了位置）
- 61% 是 inappropriate suggested fix（建议改的方向不对）
- 只有 6% 是 refiner 没正确执行 [R6]

**61% 的失败发生在 feedback 阶段，不是 refine 阶段。** Feedback 是瓶颈。

**对策：**

1. **用外部 verifier 替代 LLM critic.** 数学用 calculator + sympy；代码用 unit test + linter；事实用 search + 引用比对。这些是 *deterministic* 的，不会自欺。
2. **强化 critic prompt：** 显式列出 N 个常见错误模式，让 critic 逐项检查。
3. **Multi-critic ensemble：** 几个不同 prompt 的 critic 投票（参考 Pattern 3 Voting）。任何一个说有问题就 reject。
4. **判断模型是否有能力 critic 这件事：** 把 critic prompt 单独跑 N 个**已知错**和**已知对**的样本，看 precision / recall。如果 precision < 0.7 或 recall < 0.7，这个 critic 不能用。

A1 [A1] 把这条预条件写得很明确：

> "Two preconditions for fit: human feedback demonstrably improves the response, AND the LLM can produce feedback of that quality."

第二条不满足时，Reflection **必然失败**。这不是"调调 prompt 就能修"——这是 capability gap。

### 坑 2：Generic feedback

**症状：** Critic 输出 "this could be improved"、"good but could be better"、"the structure is okay"。Refine 后没变化。

**根因：** Critic prompt 没有强制要求 specific + actionable。

**对策：** Critic prompt 显式要求结构化输出：

```text
Review the draft. Output JSON with:
- "issues": list of {"location": "...", "problem": "...", "fix": "..."}
  Each issue must specify exactly which sentence/line/section is problematic
  AND a concrete change to make. Do not output vague comments like "could be
  improved" — that is not actionable.
- "verdict": "PASS" if no issues found, otherwise "REVISE".
```

Self-Refine 论文的 prompt 把 feedback 直接示范成 "use the formula `n*(n+1)/2`"——具体到能照做。

### 坑 3：Cost explosion

**症状：** 单 turn 1k token 的任务，3 轮 reflection 后烧到 8-10k token。

**根因：** Self-Refine 的 prefix 是 `x ∥ y₀ ∥ fb₀ ∥ ... ∥ y_t ∥ fb_t`——历史拼接，上下文线性增长。

**对策：**

1. **滑动窗口：** Reflexion 只保留最近 Omega=1-3 条反思，老的丢弃。
2. **只保留 critique，不保留所有 draft：** 只把最新 draft + 累积 critique 拼进去。
3. **Critic 输出限定长度：** `"Output at most 3 issues."`
4. **设置 max_iter = 3-4，** 不要无限循环。

Anthropic A1 [A1] 的判断：

> "Be sure the benefits outweigh these costs."

一般经验：第 1 轮 → 增益最大；第 2 轮 → 半数 task 还有显著增益；第 3-4 轮 → diminishing returns；> 4 轮 → 几乎不再改进，纯烧 token。

### 坑 4：Repetitive loops（生成器改不动）

**症状：** Generator 输出 v1，critic 说有问题，generator 输出 v2 跟 v1 几乎一样，critic 再说有问题，无限循环。

**根因：** Generator 没拿到足够强的修订信号——可能是 critic feedback 不具体（坑 2），也可能是 generator 真的不知道怎么改（capability gap）。

**对策：**

1. **Δ 检测：** 计算前后两稿的 edit distance / 语义相似度，太接近就直接 break + 报警。
2. **强制变化：** 在第二轮 generator prompt 里加 `"Your previous draft was rejected. You MUST make at least three substantive changes."`
3. **Critic feedback 升级：** 不只指出问题，直接给替代方案。
4. **HITL escalation：** 第 3 轮还没 PASS → 跳出 loop，交给人。

### 坑 5：被烂 critic 带偏

**症状：** Critic 自己有错（比如错把对的当错），refine 越改越糟。

**根因：** Critic 的输出没经过 sanity check，generator 全盘吸收。

**对策：**

1. **Critic 自查：** 加一道 "Are you confident in this feedback? Why?" 的 self-justification。低置信度的 feedback 不采纳。
2. **Generator 反推权：** 在 refine prompt 里加 `"If you disagree with the feedback, explain why and ignore it."` Madaan et al. 的实验显示，强模型（GPT-4）在 generator 角色下会主动 push back 错的 critique。
3. **Critic 用更强模型：** 通常 critic 比 generator 更难。把 critic 升到更高规格模型（如 generator 用 Sonnet，critic 用 Opus）。

### 坑 6：把 Reflection 用在不该用的地方

**症状：** 单轮翻译任务套 Reflection loop，4 轮后翻译质量一样。

**对策：** 见 4.7 何时不该用。

## 4.7 何时不该用

- **任务有客观正确答案且可以用代码验证。** 直接 verifier loop（test-driven generation）——确定性、无 self-blindness、可解释。Reflexion 在代码任务里之所以效果好，恰恰是因为它用了 unit test 作为 evaluator，不是 LLM critic。
- **任务延迟敏感。** Reflection 每轮 = 一次或两次额外 LLM call，3-4 轮 = 3-8× 延迟。客服首响、实时翻译等场景不行。
- **任务模型已经能稳定做好。** 模型基础能力够强时，Reflection 边际收益小。GPT-4 写"Hello World"不需要 critic。
- **Critic capability gap 存在。** 详见 4.6 坑 1。模型识别不出错的领域，Reflection 是 self-deception。
- **Generator-critic 同一个 capability 短板。** 如果你用同一个模型扮演两个角色，且这个模型在该任务上系统性地犯某类错——它当 critic 时也识别不出（这是 Self-Refine 在数学上失败的本质）。换成更强模型 / 不同模型 / 外部 verifier。

## 4.8 与其他模式的关系

- **Reflection ⊃ Reasoning Techniques（Ch.17）：** Self-evaluation 本质是 reasoning over reasoning。Tree of Thoughts [R4] 的 state evaluator 就是 reflection 的特例。
- **Reflection → Memory Management（Ch.8）：** Reflexion 的 episodic memory 是 reflection 的产物被存储为 long-term memory 的典型例子。
- **Reflection → Learning（Ch.9）：** Reflexion 被定位为 "verbal reinforcement learning"——反思就是 learning signal（无梯度版）。
- **Reflection → Guardrails（Ch.18）：** Critic agent 可以兼任 safety reviewer——同一个 loop，多个判据。
- **Reflection ↔ Tool Use（Ch.5）：** 当 critic 调用外部 verifier（unit test、calculator、search）时，Reflection + Tool Use 合体——这是 CRITIC 范式，也是修复 self-evaluation blindness 的标准答案。
- **Reflection vs Planning（Ch.6）：** Reflection 是事后修订；Planning 是事前分解。两者经常组合：先 plan → 执行 → reflect on results → replan。

## 4.9 小结

Reflection 是 agent 设计里最容易上手、最容易出效果、也最容易翻车的模式。三个要点压缩为一段：

1. **它低门槛、高收益。** 加 30 行代码（generator + critic + loop），在合适任务上经常能跳 20-50pp。这是 Andrew Ng 把它列为"4 patterns 之一"的原因。
2. **它的失败模式集中在 critic。** Self-evaluation blindness 是根本性的——模型识别不出自己错的领域，Reflection 退化为橡皮图章。Self-Refine 数学任务 +0.2pp 是最强的反例 [R6]。
3. **修复 critic 的最可靠手段是外部 verifier。** 数学用 calculator、代码用 unit test、事实用 search——deterministic verifier 不会自欺。Reflexion 在代码上拿到 91.0% pass@1 [R2] 就是因为它用了 unit test 作为 ground truth signal。

最后一句话送给生产环境的工程师：

> "Specific and actionable feedback is the load-bearing component." — Self-Refine [R6]

Critic prompt 写得糙，Reflection 等于不开。把 critic prompt 当作和 generator prompt 一样重要的对象去 eval、去迭代——这是把 Reflection 做对的全部秘密。

---

# Ch.5 Tool Use 工具调用

> "Tools are a new kind of software which reflects a contract between deterministic systems and non-deterministic agents." — Anthropic [A3]

## 5.1 定义

**Tool Use** 是指 LLM 通过结构化输出（典型形式是 JSON 函数调用）调用外部函数、API、代码执行环境或子 agent，从而**感知**或**改变**训练数据之外的世界。一次完整的工具调用包含四件事：

1. 模型决定**调用哪个工具**（tool selection）
2. 模型决定**调用参数**（argument synthesis）
3. 运行时**执行**该工具（execution）
4. 把**结果反馈**回模型上下文（observation injection）

如果 4 之后还能回到 1，就构成了"agent loop"——R1 ReAct 论文给出了这个 loop 的正式形式 [R1]。所有现代 agent 栈（Claude tool use、OpenAI function calling、LangGraph ReAct、AutoGen）都是对这个 loop 的不同包装。

工具调用是 Andrew Ng 在 2024 年提出的"4 大 agentic design patterns"之一 [N1]，也是 OpenAI Practical Guide 列出的"data / action / orchestration"三种工具类型的基石 [O1]。但本章的真正立场来自 Anthropic Engineering 2025 年的文章 *Writing Effective Tools for AI Agents* [A3]——**工具是一种新型软件**，它的设计哲学不能照搬给人用的 API，也不能照搬给软件用的 SDK。这个论断是本章的脊梁。

**几个常见的别名（必须先消除歧义）：**

- **Function Calling**（OpenAI 系）≡ Tool Use 的协议级别名 [P1]
- **MRKL**（Modular Reasoning, Knowledge and Language，Karpas et al. 2022）— Tool Use 的早期框架化，强调 LLM 作为"router to expert modules" [L1]
- **Tool-augmented LLM**（Anthropic 系）— 与"agent"对齐时的一个基础组件名字 [A1]
- **ACI**（Agent-Computer Interface）— 不是 Tool Use 的别名，而是它的**设计哲学**[A1, A3]

## 5.2 动机：为什么 Tool Use 不可绕开

一个孤立的 LLM 可以写诗、做翻译、解释概念，但它做不到三件事：

1. **拿到训练截止之后的数据**（实时股价、今天的会议纪要、用户的当前购物车）
2. **执行确定性计算**（精确算术、SAT solver、SQL aggregation）
3. **改变世界**（发邮件、下订单、提交 PR）

这三件事正是 production agent 99% 的实际需求。Tool Use 是 LLM 跨过这条边界的唯一通路。

Lilian Weng 在 *LLM Powered Autonomous Agents* 中把 Tool Use 列为 agent 的三大支柱之一（Planning, Memory, Tool Use），并引用了 Karpas et al. 的关键判断：

> "When [...] external symbolic tools can work reliably, knowing when to use and how to use the tools are crucial." [L1]

注意"knowing **when** to use"——这比"how to use"更难。一个有 100 个工具的 agent，最大的失败模式不是参数填错，而是**该用 calculator 时去硬算，该用 search 时去编造**。后面 5.6 节会回到这个失败模式。

Toolformer [R5] 提供了"why this matters"的硬数据：把 6.7B 的 GPT-J 用 self-supervised 方式教会调用 5 个简单工具（QA / Wikipedia / calculator / calendar / translator），在 LAMA QA 上从 17.8 跳到 33.8，**超过了 25× 体量的 GPT-3 175B（26.8）**。数学任务（ASDiv/SVAMP/MAWPS）平均从 8 跳到 38，calculator 在数学样本里被调用率高达 97.9%。一个小模型 + 工具 > 大模型 raw——这是 Tool Use 的"复利"效应。

## 5.3 结构：从 ReAct loop 到 ACI

### 5.3.1 ReAct 是所有 Tool-using Agent 的祖宗

Yao et al. 2022 [R1] 提出的 ReAct（Reasoning + Acting）把 LLM 的 action space 扩展为 `A ∪ L`：A 是工具集，L 是自由文本（"Thought"）。每一轮 LLM 输出要么是 Thought（不影响环境，只追加到上下文），要么是 Action（被执行并返回 Observation）。三者交替出现在同一个自回归 trajectory 里：

```text
Thought 1: I need to find the elevation range of the area where the eastern
sector of Colorado orogeny extends into.
Action 1: Search[Colorado orogeny]
Observation 1: The Colorado orogeny was an episode of mountain building...
Thought 2: It does not mention the eastern sector. So I need to look up
eastern sector.
Action 2: Lookup[eastern sector]
Observation 2: (Result 1/1) The eastern sector extends into the High Plains
and is called the Central Plains orogeny.
Thought 3: ...
Action 3: Search[High Plains (United States)]
Observation 3: ...elevation from around 1,800 to 7,000 ft (550 to 2,130 m).
Action 4: Finish[1,800 to 7,000 ft]
```

ReAct 在 ALFWorld 上把成功率从 Act-only 的 45% 拉到 71%，在 WebShop 上从 IL+RL 的 28.7% 拉到 40.0% [R1]。更关键的是定性结果：CoT 的 56% 失败来自幻觉（编造事实），ReAct 把幻觉降到 0%——因为每个 Action 都被环境 ground 了。代价是出现了 47% "reasoning errors"（往往是 repetitive loops，下文 5.6 会讲）。

ReAct 的伪代码非常短，本章读者必须把它印在脑子里：

```python
def react_loop(task, tools, max_turns=20):
    context = task_prompt + few_shot_examples + f"Question: {task}\n"
    for i in range(1, max_turns + 1):
        completion = llm(context, stop=["\nObservation"])
        # 解析模型输出
        thought, action_name, action_args = parse(completion)
        if action_name == "Finish":
            return action_args
        # 执行工具
        try:
            obs = tools[action_name].run(**action_args)
        except Exception as e:
            obs = f"Error: {format_for_agent(e)}"  # ACI care
        context += completion + f"\nObservation {i}: {obs}\n"
    return "ABORT: max_turns reached"
```

注意三个细节：

- `stop=["\nObservation"]` ——必须在模型尝试自己编造 Observation 之前截断，否则模型会幻觉环境的回复（这是 ReAct 复现时最常踩的坑）。
- `format_for_agent(e)` ——错误信息不是给开发者看的，是给模型看的（5.4.5 详述）。
- `max_turns` ——保险丝。生产 agent 没有这个会跑死循环。

### 5.3.2 现代 tool schema：Anthropic / OpenAI 格式

ReAct 论文用的是纯文本解析。生产环境则全部走结构化 schema。Anthropic 的 tool spec 是当今最干净的格式之一：

```python
TOOLS = [
    {
        "name": "search_orders",
        "description": (
            "Find a customer's recent orders by their full name. Returns up "
            "to 10 most recent orders, sorted by date descending. Returns an "
            "empty list if the customer has no orders. Use this tool when the "
            "user asks about their order history, order status, or wants to "
            "reference a specific past purchase."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_name": {
                    "type": "string",
                    "description": (
                        "Full customer name as it appears on the account, "
                        "case-insensitive. Example: 'Alice Chen'."
                    ),
                },
                "limit": {
                    "type": "integer",
                    "default": 10,
                    "maximum": 50,
                    "description": "How many orders to return. Default 10.",
                },
            },
            "required": ["customer_name"],
        },
    },
    # ...
]

def agent_loop(task, tools=TOOLS, max_turns=20):
    messages = [{"role": "user", "content": task}]
    for _ in range(max_turns):
        resp = client.messages.create(
            model="claude-sonnet-4",
            max_tokens=4096,
            tools=tools,
            messages=messages,
        )
        messages.append({"role": "assistant", "content": resp.content})

        if resp.stop_reason == "end_turn":
            return resp.content

        # 收集所有 tool_use blocks，并行执行
        tool_results = []
        for block in resp.content:
            if block.type == "tool_use":
                result = execute(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": format_for_agent(result),
                })
        messages.append({"role": "user", "content": tool_results})
    return "ABORT: max_turns reached"
```

读这段代码时请注意：模型可以在**一个 turn 里返回多个 tool_use blocks**（parallel tool use），运行时需要全部执行后一次性塞回去。如果你的 agent loop 没处理这一点，Claude 4 / GPT-4 的并行能力会被你白白浪费掉。

## 5.4 ACI 设计五原则（本章的核心）

Anthropic 的 *Writing effective tools for AI agents* [A3] 是迄今为止最系统的 ACI manifesto。文章的总论点是：

> "More tools don't always lead to better outcomes. If a human engineer can't definitively say which tool should be used in a given situation, an AI agent can't be expected to do better." [A3]

我们把它精炼为五条原则，每条都附"反例 / 正例"。

### 原则 1：Build for affordances, not 1-to-1 API wrapping

**坏例子（来自 A3）：**
当客户支持 agent 需要回答"Alice Chen 的上次订单出什么问题了"时，naive MCP wrapper 会强迫 agent 串联三个 tool：

```text
get_customer_by_id(name="Alice Chen")  →  customer_id
list_transactions(customer_id)         →  recent orders
list_notes(customer_id)                →  support history
```

这是把人类工程师 REST API 设计直接搬给 agent。三次 tool call、三次 LLM 决策、三次往返延迟、三次结果膨胀上下文。

**好例子：**

```python
{
    "name": "get_customer_context",
    "description": (
        "Get a customer's profile, last 10 orders, and last 20 support "
        "notes in one call. Use this as the first tool whenever the user "
        "is asking about a specific customer."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"customer_name": {"type": "string"}},
        "required": ["customer_name"],
    },
}
```

一个 consolidated tool 直接对齐 agent 的**实际工作流**（"先查上下文再回答"），而不是 backend API 的**资源切分**。Anthropic 在 SWE-bench 上的内部报告说："we spent more time on tool design than on prompt design"，这是为什么 [A3]。

**判断原则：** 如果一个 task 总是触发同一组 tool calls 的固定组合，就把这个组合升级成一个 tool。

### 原则 2：Token-efficient response

每个 tool result 都要进上下文，每次后续 LLM call 都要把它再读一遍。Anthropic 给出了具体手段：

- **Pagination**：明确支持 `offset / limit`，缺省返回前 N 条。
- **Range selection**：让 agent 指定行号范围而不是整文件返回（典型如 file reader）。
- **Filtering**：在 tool 内部完成过滤，agent 只拿过滤后的结果。
- **Truncation defaults**：Claude Code 把所有 tool response 上限设为 **25k tokens**，超出截断并提示 [A3]。
- **`response_format` enum**：让 agent 自己选 `concise` 还是 `detailed`。A3 的 Slack tool 例子显示，concise 模式可以省 **3×** token。

```python
{
    "name": "list_slack_messages",
    "input_schema": {
        "type": "object",
        "properties": {
            "channel": {"type": "string"},
            "limit": {"type": "integer", "default": 20, "maximum": 100},
            "response_format": {
                "type": "string",
                "enum": ["concise", "detailed"],
                "default": "concise",
                "description": (
                    "concise = sender + text only. detailed = full message "
                    "object with reactions, threads, edits. Default concise "
                    "to save tokens; switch to detailed only when needed."
                ),
            },
        },
        "required": ["channel"],
    },
}
```

A2 把这件事拔高到了"context as finite resource with diminishing marginal returns"的高度 [A2]——n² attention pairs 让上下文长度的 recall 不是线性下降而是 super-linear 下降。每一个 token 都要为自己被保留下来辩护。

### 原则 3：Namespacing

当 agent 同时挂了 5 个 MCP server，每个 server 都有 `send_message`、`list_files`、`get_status` 这种通用名字时，工具选择准确率会断崖式下降。解法是强制 namespace：

```text
slack__send_message    # 而不是 send_message
gmail__send_message
notion__send_message
```

A3 实测："namespacing materially affects tool selection accuracy" [A3]。Anthropic 在 MCP 客户端里把这层做成了自动前缀。如果你自己 hosting 多个 server，必须自己做一层 namespace adapter。

### 原则 4：Semantic identifiers over UUIDs

返回值里的标识符要给**人能读懂的名字**而不是 opaque UUID：

```text
// 差
{"order_id": "ord_01H8XYZ2KQRWVN9F4ABCDEFGHJ"}

// 好
{"order_id": "ord_2024_alice_chen_001",
 "summary": "Alice Chen's order from 2024-03-15, 3 items, $147.20"}
```

A3 报告："returning semantic identifiers significantly reduces hallucination" [A3]——因为 agent 在 follow-up 调用里需要复述这个 ID 时，semantic 形式可以被它的 reasoning 直接 ground，opaque UUID 则必须靠精确拷贝，错一个字符就 404。

如果 backend schema 不允许改 ID 格式，那就在 response 里同时返回 `id` 和 `human_label`，并在 description 里告诉 agent："always reference items by `human_label` in your reasoning; pass `id` to other tools."

### 原则 5：Helpful error messages

> "Prompt-engineer your error responses to clearly communicate specific and actionable improvements, rather than opaque error codes or tracebacks." [A3]

错误信息是 ACI 的一部分。一个差的错误响应（直接吐 Python traceback）会让 agent 反复重试同一个错。一个好的错误响应告诉 agent 哪里错了、怎么改：

```text
// 差
Error: ValueError at line 42 in tool_handler.py:
  Traceback (most recent call last):
    File "tool_handler.py", line 42, in run
      return self.execute(args["customer_name"])
  KeyError: 'customer_name'

// 好
{
  "error": "missing_required_field",
  "message": (
    "The `customer_name` field is required. You passed: "
    "{'name': 'Alice Chen'}. Try again with: "
    "{'customer_name': 'Alice Chen'}."
  )
}
```

后者直接告诉 agent 它把 `customer_name` 拼成了 `name`，并给出修正示例。Reflexion [R2] 论文也观察到：当错误信息明确时，agent 在下一次 trial 就能恢复；当错误信息模糊时，agent 会反复犯同样的错。

## 5.5 范式转移：Code Execution with MCP

> "150,000 tokens → 2,000 tokens — Code execution mode dramatically improves agent efficiency." [A4]

2025-11 Anthropic 发布的 *Code execution with MCP* 是 Tool Use 范式的一次重要转移。它解决的问题是：当一个 agent 挂了几百上千个 MCP tools 时，传统 tool-calling 模式会爆炸：

1. **Context bloat**：所有 tool definitions（每个动辄几百 token）开机就塞进 context。
2. **Result bloat**：每次 tool call 的完整结果都流过 LLM context。
3. **Round-trip bloat**：每个简单的 control flow（如"循环检查 5 次"）都要走 5 个 LLM turn。

A4 给出的例子是典型的"Google Drive → Salesforce"工作流：把 Google Doc 的会议纪要拷到 Salesforce 的 Meeting 记录里。传统模式：

```text
TOOL CALL: gdrive.getDocument(documentId="abc123")
  → returns "Discussed Q4 goals...[full 50k-token transcript]"
       (loaded into model context)
TOOL CALL: salesforce.updateRecord(
  objectType="SalesMeeting",
  recordId="00Q5f...",
  data={"Notes": "Discussed Q4 goals...[full transcript written out]"}
)
       (model has to retype the transcript into context)
```

50k token 的 transcript 进了 context 一次（gdrive 返回），又被复述了一次（写入 salesforce 的参数），加上其他 tool defs，整个工作流烧 **150,000 tokens**。

Code execution 模式则把 MCP servers 暴露为**文件系统里的 TypeScript 模块**：

```text
./servers/
├── google-drive/
│   ├── getDocument.ts
│   └── index.ts
└── salesforce/
    ├── updateRecord.ts
    └── index.ts
```

每个 `.ts` 文件长这样：

```typescript
// ./servers/google-drive/getDocument.ts
import { callMCPTool } from "../../../client.js";
interface GetDocumentInput  { documentId: string; }
interface GetDocumentResponse { content: string; }
export async function getDocument(
  input: GetDocumentInput,
): Promise<GetDocumentResponse> {
  return callMCPTool<GetDocumentResponse>("google_drive__get_document", input);
}
```

LLM 不再 tool-call，而是**写代码**：

```typescript
import * as gdrive from "./servers/google-drive";
import * as salesforce from "./servers/salesforce";

const transcript = (await gdrive.getDocument({ documentId: "abc123" })).content;
await salesforce.updateRecord({
  objectType: "SalesMeeting",
  recordId: "00Q5f000001abcXYZ",
  data: { Notes: transcript },
});
```

50k 的 transcript **从未进入 model context**——它在 sandbox 里从 gdrive 直接流到 salesforce。整个工作流降到 **2,000 tokens（98.7% 削减）** [A4]。Cloudflare 独立报告了同方向的数据，并把这种模式命名为 "Code Mode"。

### 5.5.1 Code Execution 的五大收益

A4 系统枚举了五条：

**(1) Progressive disclosure of tools.** Tools live as files; the model `ls` them and reads only what's needed. 可以选配一个 `search_tools(detail_level=name|name+desc|full)` 让 agent 决定按什么粒度拉 schema。100 个 tool 的 schema 不再开机就塞进上下文。

**(2) Context-efficient tool results.** Filter / transform in the sandbox before returning anything to the model:

```typescript
const allRows = await gdrive.getSheet({ sheetId: "abc123" });
const pendingOrders = allRows.filter((row) => row["Status"] === "pending");
console.log(`Found ${pendingOrders.length} pending orders`);
console.log(pendingOrders.slice(0, 5));  // 5 rows to model, not 10,000
```

模型只看到 `console.log` 输出。

**(3) More powerful control flow.** Loops / conditionals / retries 全部在 sandbox 内完成，不走 LLM round-trip：

```typescript
let found = false;
while (!found) {
  const msgs = await slack.getChannelHistory({ channel: "C123456" });
  found = msgs.some((m) => m.text.includes("deployment complete"));
  if (!found) await new Promise((r) => setTimeout(r, 5000));
}
```

也省了 "time to first token" 的延迟——`if` 判断在 sandbox 里直接做。

**(4) Privacy-preserving operations.** Intermediate results stay in the sandbox by default. 敏感字段可以在 MCP client 边界被 tokenize（如 `{email: "[EMAIL_1]", phone: "[PHONE_1]"}`），传到对端再 untokenize——PII 从 Sheets 流到 Salesforce 而**从未进过 model context**。这一点对合规场景（医疗、金融、政企）的意义巨大。

**(5) State persistence and skills.** Agent 可以写中间文件（`./workspace/leads.csv`）下次恢复，也可以把一段反复用的代码 promote 成 `./skills/save-sheet-as-csv.ts`，加上 `SKILL.md` 就变成下一节要讲的 Agent Skill。

### 5.5.2 Code Mode 的代价

A4 自己也坦白了 trade-off：

- 需要**安全 sandbox**——资源限制、网络隔离、调用监控。直接 tool calling 不需要这层基础设施。
- 模型生成的代码是非确定性的，sandbox 内的 bug 可能静默吞掉错误。
- 文章原话："the benefits vs costs trade-off is real and context-dependent — Anthropic does not claim code-mode is universally better."

实际工程判断：

- Tools 数量 < 20 且每次都用得上 → **直接 tool calling 更简单**。
- Tools 数量 > 100 或涉及大数据 transformation / privacy → **Code mode 不可替代**。
- 中间情形 → 看 result size。如果每个 tool result < 1k token，tool calling 没问题；如果会拿到长 transcript / large CSV / binary blob，转 code mode。

## 5.6 Agent Skills：把 Tool Use 推向 lifelong learning

Anthropic 2025-12 把 Skills 升级为开源标准（agentskills.io）[A5]。一个 **Skill** 是一个目录：

```text
my-skill/
├── SKILL.md                    # required, YAML frontmatter + body
├── reference.md                # optional, lazy-loaded
├── forms.md                    # optional, lazy-loaded
└── scripts/
    └── extract_form_fields.py  # optional, executed not read
```

`SKILL.md` 最简形式：

```markdown
---
name: pdf
description: |
  Use when the user needs to manipulate PDFs — extract form fields,
  fill out forms, edit text, merge or split documents. Not for
  read-only PDF question-answering, which Claude can already do.
---

# PDF skill

Core workflow:
1. To inspect a PDF's structure, run `python scripts/extract_form_fields.py <path>`.
2. To fill a form, see forms.md.
3. For other PDF manipulations, see reference.md.
```

**三层 progressive disclosure：**

- **Level 1**：只有 `name + description`（每个 skill ~100 tokens）开机进 system prompt。
- **Level 2**：当模型判断 skill 相关时，`cat SKILL.md` 拉取 body。
- **Level 3**：SKILL.md 提到 "see forms.md" 时再 `cat forms.md`。
- **Level 4**：bundled scripts 当 tool 运行，输出 piped 进上下文，脚本内容**从不**进 context。

A5 原文："the amount of context that can be bundled into a skill is effectively unbounded." 这是 lifelong learning 的新答案：**capability lives on the filesystem, not in the weights, not in the system prompt.**

Skills 与 Code Mode（A4）天然耦合——脚本就是 sandbox 里跑的代码，工作目录就是 state persistence。两者合在一起，构成 Anthropic 2025 的 agent stack：MCP（tool 协议）+ Code Execution（执行底座）+ Skills（能力包装）+ filesystem（state）。

## 5.7 框架对比

| 框架 | 一等原语 | 怎么写 | 关键差异 |
|---|---|---|---|
| **LangGraph** | `bind_tools` + `ToolNode` | `@tool` 装饰函数 → `llm.bind_tools([...])` → 在 graph 里加 `ToolNode([...])` 节点 | 有专门的 `ToolNode`，自动处理并行调用、错误、state 注入 |
| **AutoGen (v0.4+)** | `FunctionTool` | `tools=[FunctionTool(fn)]`，agent 内部 `await self._tools[name].run_json(args, ctx.cancellation_token)` | 区分常规 tool 和 `delegate_tools`（后者触发 handoff） |
| **CrewAI** | `Agent(tools=[...])` | tools 挂在 agent 或 task 上 | 最少 ceremony，但缺乏并行 tool call 控制 |
| **Google ADK** | `tools=[...]` on `LlmAgent` + `AgentTool` | 普通 tool 直接给函数；`AgentTool(child_agent)` 把整个子 agent 当 tool | **独有：把 agent 包装成 tool**，让父 agent 通过单次 tool call 触发整个子工作流 |

[源：D Pattern 5]

四家在 tool spec 层面收敛——都是 `function name + JSON schema + description`，本质上是 OpenAI / Anthropic 的 function calling 协议的不同绑定。差异在于：

- **执行控制粒度**：LangGraph 的 `ToolNode` 是显式的图节点，可以在节点前后插自定义逻辑；其他三家都是 agent 内部黑盒。
- **handoff 集成**：AutoGen 的 `delegate_tools` 把"调 tool"和"调另一个 agent"统一成同一种语法。
- **agent-as-tool**：ADK 的 `AgentTool` 是把多 agent 编排折叠为单个 tool call 的唯一一等原语，对 hierarchical 设计很顺手。

### 5.7.1 何时手写、何时上框架

A1 的判断 [A1]：

> "Many patterns can be implemented in a few lines of code. Frameworks often create extra layers of abstraction that can obscure the underlying prompts and responses."

对 Tool Use 这个具体 pattern，作者建议：

- **学习 / 原型阶段**：手写 ReAct loop（5.3.1 的 30 行代码就够），看清每次 LLM 输入输出。
- **生产 single-agent**：用 SDK 原生 client（Anthropic Messages API / OpenAI Chat Completions）的 `tools=` 参数 + 自己管 message history。
- **生产 multi-agent / 复杂 routing**：选一个框架。LangGraph 适合显式状态机；AutoGen 适合 actor 模型 + 分布式；CrewAI 适合"团队 + 任务列表"心智；ADK 适合 typed container 组合。

## 5.8 坑（按踩中频率排序）

### 坑 1：给 agent 100+ tools 且描述都很相似 → 选错率飙升

**症状：** Agent 该用 `search_orders` 时调了 `list_orders`，该用 `update_user_profile` 时调了 `create_user`。

**根因：** Embedding 空间里这些工具名 + 描述距离太近，LLM 在 next-token 选择时区分不开。

**对策（综合 A3 + 实战）：**

- 砍掉冗余 tool：如果两个 tool 80% 场景可互换，合并成一个 + enum 参数。
- 在描述里加 **"Use when..." 和 "Don't use when..."**（这是 A5 Skills 推荐 description 写法的来源）。
- 上 Code Mode：让 agent `ls` 然后按需 `cat` schema，而不是开机灌全部 100 个。
- 离线 eval：用 A3 的 prompt-response pair 做 tool-selection accuracy benchmark，每次改 description 都跑一遍。

### 坑 2：Tool 描述写给开发者看，不是写给模型看

**症状：** 描述里全是 "Returns a JSON object conforming to OrderResponse schema with fields id, status, items, totalAmount where items is a list of LineItem with sku, quantity, unitPrice..."

**根因：** Schema 已经在 `input_schema` / `output_schema` 里了，description 应该讲**意图和场景**。

**正确的描述结构：**

```text
[一句话用途]
[Use when ... 触发场景]
[Don't use when ... 反例]
[关键参数语义]
[返回值的语义解读，不是 schema 复述]
[ failure mode 提示]
```

### 坑 3：返回 raw binary / 长 transcript / 一堆 UUID → 上下文爆炸 + 幻觉

详见原则 2（token efficiency）和原则 4（semantic IDs）。修复方案就是 5.5 的 Code Mode，或者在 tool 内部加 `response_format` enum + `summary` 字段。

### 坑 4：没 namespace，多个 MCP server 同名 tool 冲突

详见原则 3。MCP client 没自动加前缀就自己加。

### 坑 5：Side-effecting tool 没 sandbox / confirm

**症状：** Agent 因为推理失误调了 `delete_user`、`send_email_to_all_customers`、`drop_table`。

**对策：**

- **Risk rating（O1 [O1] 提的）：** 给每个 tool 打 low / medium / high，high 走 human-in-the-loop。详见 Ch.13。
- **MCP annotations（A3 + Pattern 10 [A3]）：** 在 tool spec 里标 `destructive: true` 或 `open_world: true`，让运行时拦截。
- **Idempotency key**：所有 side-effecting tool 接受 `idempotency_key`，重复 retry 不会重复执行。

### 坑 6：Repetitive loops（ReAct 的经典失败）

**症状：** Agent 反复输出同样的 `Thought → Action` 对，never recovers [R1]。Reflexion [R2] 把这个失败模式正式定义为 "consecutive identical actions that lead to the same observation"。

**对策：**

- **Detector：** 检测最近 N 个 action 的 hash 是否重复，重复就强制 inject 一条 system message：`"You've been repeating the same action. Try a different approach."`
- **温度提升：** 单纯 greedy decoding 容易卡住，可以在 detected loop 时把 temperature 从 0 拉到 0.7。
- **Reflexion 风格 reset：** Trial 内卡住就抛弃当前 trajectory，把"我刚才卡住了，下次别走同一条路"写入 episodic memory，开新 trial。

### 坑 7：ReAct 的 stop sequence 没设对

**症状：** 模型自己幻觉出 Observation，跳过真正的 tool 调用。

**对策：** 必须设 `stop=["\nObservation"]` 或同类 sentinel。结构化 tool spec（Anthropic / OpenAI 格式）原生支持，因为 tool_use block 是协议级 stop signal，但用纯文本 ReAct 时要手动配。

### 坑 8：Tool error 反馈被运行时吞掉

**症状：** Tool 抛异常时返回了 "Internal Error" 给模型，模型根本不知道改什么。

**对策：** 详见原则 5。所有 tool 抛错都 catch + format 成"specific + actionable"的 error message 再回模型。

## 5.9 何时不该用

- **任务可以用纯 prompt 完成。** 比如 "翻译这段中文"、"总结这篇文章" —— 别给它挂 tools。Tools 永远是 latency + cost + 错误源。
- **Tool 调用的代价比直接让 LLM 算还贵。** 比如算 "12 × 34"，calculator tool round-trip 比 LLM 直接算更慢、且不一定更准（GPT-4 算这个 100% 对）。当然 "12345.67 × 89012.34" 就该上 calculator。判断阈值：模型在 eval 上能稳定算对 → 不用 tool；偶尔出错 → 用 tool。
- **任务本身就是 deterministic pipeline。** 比如 ETL、定时报表——直接写代码，agent 是 over-engineering。
- **离线 batch processing，无需对话。** Tool Use 的价值在交互式动态决策。批处理直接写 Python。

## 5.10 与其他模式的关系

- **Tool Use ⊂ Agent loop（Ch.5 + Ch.4 + Ch.6 + Ch.11）：** ReAct loop = Tool Use + Reasoning Techniques + Goal Setting 的最小组合。
- **Tool Use → MCP（Ch.10）：** MCP 是 Tool Use 的协议标准化，让 tools 跨厂商可移植。
- **Tool Use → Skills（Ch.9）：** Skills = "tool with full instruction bundle"，是 Tool Use 在 lifelong learning 方向的延伸。
- **Tool Use → Multi-Agent（Ch.7）：** Agent-as-Tool（ADK 的 `AgentTool`、OpenAI 的 handoff）把"调子 agent"用 tool 协议统一起来。
- **Tool Use ↔ Guardrails（Ch.18）：** 高危 tool 必须配 risk rating + HITL escalation。
- **Tool Use ↔ Evaluation（Ch.19）：** A3 的核心建议是"评估驱动 tool 设计"——离线 eval 跑 tool selection accuracy、tool call count、error rate，这些数字直接指导你改 tool 描述、改 schema、改 namespace。

## 5.11 小结：Tool Use 的进化方向

把整章压缩为一条 timeline：

1. **2022 ReAct [R1]：** Tool Use 找到了 agent loop 这个最小架构。
2. **2022-2023 Toolformer [R5]：** 证明 Tool Use 可以 self-supervised 训进权重。
3. **2023 ChatGPT plugins / OpenAI function calling：** Tool Use 协议化，进入产品。
4. **2024 MCP [A3, A4]：** Tool 跨厂商化，client-server 标准协议。
5. **2025-11 Code Execution with MCP [A4]：** 范式从"sequential tool calls"转向"agent writes code"，token 效率 98.7% 提升。
6. **2025-12 Agent Skills [A5]：** Filesystem-as-capability，lifelong learning 不再需要 fine-tune。

接下来五年的核心赌注是：**capability lives on the filesystem (Skills), composed via code (Code Mode), exposed via protocol (MCP), grounded by ACI design (A3).** 整本手册的 Tool Use 章节如果只能留一段，就是这一段。

> "Put yourself in the model's shoes. Is it obvious how to use this tool, based on the description and parameters? Or would it require careful thought?" — Anthropic [A1]

这一句话是 Tool Use 章节的 north star。每次写新 tool 时把它默念一遍，比读完整本 A3 还有用。

---

# Ch.6 Planning 规划

> "Whereas it's topographically similar, the key difference from parallelization is its flexibility — subtasks aren't pre-defined, but determined by the orchestrator." — Anthropic [A1]

## 6.1 定义

**Planning** 是 agent 在执行前把一个复杂目标分解为一组（动态生成的）子任务，然后逐个或并发执行。和 Prompt Chaining（Ch.1）的区别在于：**Chaining 的步骤是开发者预先写死的；Planning 的步骤是 LLM 在运行时生成的。**

Planning 在文献里至少有三个变体，本章必须显式区分：

1. **Zero-shot trigger（Plan-and-Solve）**：用一句话 prompt 触发模型生成线性 plan，紧跟着执行。
2. **Tree search（Tree of Thoughts）**：显式 BFS / DFS 搜索 thought 树，每个节点被 LLM 评分，pruning + backtracking。
3. **Orchestrator-Workers**：中心 LLM 动态分解，把每个子任务委派给 worker（可并发），最后 synthesize。

三种变体的成本、表达力、适用场景都不同。本章在 6.3 节展开。

**别名映射（来自跨厂商对齐）：**

- **Task Decomposition**（Lilian Weng [L1]）= Planning 的学术叫法
- **Orchestrator-Workers**（Anthropic [A1]）= Planning 的 hierarchical 实现
- **Hierarchical Process**（CrewAI）= Planning 的 manager-driven 实现
- **CoT / ToT**（[R4] 等）= Planning 在单 agent 推理层面的特例

## 6.2 动机：为什么 Planning 不是 Chaining

如果任务是"翻译 → 摘要 → 配图"，开发者**事先知道步骤**——直接 chain（Ch.1）。如果任务是"帮我写一份关于 AI agent 的研究报告"，开发者**不知道**该分成几节、每节查什么资料——必须让 LLM 自己分解。这就是 Planning 出场的地方。

Lilian Weng 在 *LLM Powered Autonomous Agents* [L1] 把 Planning 列为 agent 三大支柱之一（与 Memory、Tool Use 并列），并细分了三种分解方法：

1. **Simple prompting**：`"Steps for X.\n1."` 然后让 LLM 续写。
2. **Task-specific instructions**：给特定领域的 plan schema（例如代码任务给 PRD 模板）。
3. **Human input**：人给出 plan 骨架，LLM 填充。

她也直言了一个未解的开放问题：

> "Planning over a lengthy history and effectively exploring the solution space remain challenging." [L1]

> "LLMs struggle to adjust plans when faced with unexpected errors, making them less robust compared to humans who learn from trial and error." [L1]

LLM planning 是**脆弱的**——这是本章贯穿始终的警告。第 6.6 节会详述。

## 6.3 三种 Planning 范式

### 6.3.1 范式 1：Zero-shot trigger（Plan-and-Solve / PS+）

Wang et al. ACL 2023 [R3] 提出的 Plan-and-Solve 是**最便宜**的 planning——只是一个 prompt trigger。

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

**Plan-and-Solve 的硬数据（text-davinci-003，零示例）[R3]：**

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

Yao et al. NeurIPS 2023 [R4] 的 Tree of Thoughts 是**最贵**也**最强**的 planning——把 CoT 从一条线性链泛化成显式树搜索。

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

**ToT 的硬数据 [R4]：**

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

A1 的 *Orchestrator-Workers* workflow [A1] 是**生产级 planning** 的主流范式：中心 LLM 动态分解任务，把每个子任务委派给 worker（可以是另一个 LLM call、tool call、子 agent），最后 synthesize 结果。

A1 强调它和 Parallelization（Ch.3 sectioning）的区别：

> "The key difference from parallelization is its flexibility — subtasks aren't pre-defined, but determined by the orchestrator." [A1]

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

- **Anthropic multi-agent research system** [A2]：lead agent 分解 query → spawn sub-agents 并发探索 → 每个 sub-agent 用 10k+ token 探索后返回 1-2k token 摘要 → lead agent synthesize。这是 sub-agent 作为 context-isolation 策略的范例。
- **MetaGPT** [R8]：把 SOP 编码为固定 plan（PRD → Design → Tasks → Code → Tests），每个角色都是 worker。HumanEval pass@1 85.9% vs GPT-4 baseline 67%。
- **AutoGen Mixture of Agents** [F3]：orchestrator 分层 dispatch，"layer 0 workers → orchestrator collect → layer 1 workers → ..."。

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

L1 [L1] 把这条标记为 LLM agent 的开放难题：模型不会从错误中学习调整 plan。生产系统必须显式补这个缺。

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

这个 gate 是 A1 "find the simplest solution possible" 原则 [A1] 的直接落实。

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
- **Replanning is not optional.** LLM plan 是脆弱的（L1 [L1] 标注的开放问题）。设计阶段必须给 replan 留接口，不是事后补丁。
- **Don't plan what you can't decompose.** 任务复杂度阈值低于 2 时直接 execute，跳过 plan——A1 "find the simplest solution possible" 是金科玉律。

最后回到 Anthropic 的判断：

> "If a human engineer can't definitively say which subtasks to use in a given situation, an AI agent can't be expected to do better." [A3 改编]

如果你自己都不知道一个任务该怎么分，让 LLM 帮你分大概率也不对。Planning 不是魔法——它是把人类已经懂的分解过程交给模型做高带宽版本。

---

# Ch.7 Multi-Agent Collaboration 多 Agent 协作

> "More agents can provide intuitive separation of concepts, but can introduce additional complexity and overhead, so often a single agent with tools is sufficient." — OpenAI [O1]

> "Maximize a single agent's capabilities first." — OpenAI [O1]

## 7.1 定义

**Multi-Agent Collaboration** 是指多个具备不同角色、不同 prompt、不同 tool 集（甚至不同模型）的 agent 协作完成一个共享目标。协调机制分两大拓扑：

1. **Manager pattern**（中心化）：一个 orchestrator 把任务委派给 specialist agents，回收结果，最后 synthesize。Specialists 互相不直接通信。
2. **Decentralized pattern**（去中心化 / swarm）：agents 互为 peer，通过 handoff（一次性转移控制 + state）或 pub-sub 互相调用。无中心 orchestrator。

这两种拓扑在 7.3 节展开。

**别名映射：**

- **Multi-agent / Multi-AI**（学术界、CrewAI）
- **Agent Teams**（Anthropic 部分文档）
- **Sub-agents**（Anthropic [A2]，特指 manager pattern 里的 worker）
- **Handoffs**（OpenAI [O1]、Schmid [P1]，特指 decentralized pattern 里的转移）
- **Agents-as-tools**（OpenAI 把 manager pattern 的 specialists 当 tool 调用的语法）
- **Swarm**（早期 OpenAI Swarm 项目，与 decentralized pattern 同义）

## 7.2 动机：但首先，**不要过早上多 agent**

本章在所有"动机"章节里最反直觉。读者期望听到"多 agent 比单 agent 强"——这是错的。

**O1 [O1] 的明确警告：**

> "Maximize a single agent's capabilities first."

> "Don't jump to multi-agent prematurely."

A1 [A1] 干脆**没有把 Multi-Agent 列为独立的命名 pattern**——sub-agents 只在 coding 和 research 例子里出现。这是非常不寻常的：21 个模式的骨架里少了一个最被吹捧的。Anthropic 的判断显然是"它不够基础，且容易被误用"。

A2 [A2] 倒是支持 sub-agent，但角度不同——把 sub-agent 当作**context-isolation 策略**，不是 decomposition 策略：

> "The detailed search context remains isolated within sub-agents, while the lead agent focuses on synthesizing and analyzing the results." [A2]

> "Each subagent might explore extensively, using tens of thousands of tokens or more, but returns only a condensed, distilled summary of its work (often 1,000-2,000 tokens)." [A2]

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

Wu et al. 2023 [R7] 的 AutoGen 把 multi-agent 抽象为 **conversable agents** 之间的对话。每个 agent 有三种 backend 的混合（LLM、人、tool/code-executor），暴露统一的 `send / receive / generate_reply` 接口。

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

**AutoGen 关键 numbers [R7]：**

- **A1 MATH (GPT-4)**：AutoGen **69.48%** vs GPT-4 alone 55.18% vs ChatGPT+CodeInterpreter 48.33% vs LangChain ReAct **23.33%**。
- **A4 OptiGuide 多 agent coding**：多 agent (Writer + Safeguard) 比单 agent **+8% F1 (GPT-4)** 和 **+35% F1 (GPT-3.5)**。代码从 **430 → 100 行**，节省 ~3× 用户时间。
- **A3 ALFWorld**：加 Grounding agent → 成功率 **+15%**（54% → 69%）。

**适用场景：** 通用 framework，prototype 各种 multi-agent 拓扑（chess、debate、tutoring、coding）。

### 7.4.2 MetaGPT（R8）：SOP-encoded role pipeline

Hong et al. ICLR 2024 [R8] 的 MetaGPT 是**特化的 multi-agent**——把软件公司 SOP 编码为 prompt sequence，模拟 Product Manager / Architect / Project Manager / Engineer / QA Engineer。

**关键设计：agents 之间流通的是 structured artifacts（PRD、System Design、Task List、Code），不是 free-form dialogue。**

> "Agents in MetaGPT communicate through documents and diagrams (structured outputs) rather than dialogue. These documents contain all necessary information, preventing irrelevant or missing content." [R8]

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

**MetaGPT 关键 numbers [R8]：**

- **HumanEval Pass@1：85.9%**（GPT-4 baseline 67.0%，Codex+CodeT 65.8%）。
- **MBPP Pass@1：87.7%**（GPT-4 baseline ~67%）。
- **Executable feedback ablation：** 去掉 → HumanEval -4.2%, MBPP -5.4%；human revision 数从 2.25 降到 0.83。
- **SoftwareDev vs ChatDev**：MetaGPT 用 1.6× 的 token，产出 **3.2× 的代码行**，需要 **3× 少**的 human revision，**2× 的 productivity**（tokens/LOC）。

**适用场景：** 流程标准化、artifact 明确的领域（软件、报表、合规审计）。代价是 SOP 是硬编码的，换领域要重写。

### 7.4.3 Generative Agents（R9）：simulation, not goal-directed

Park et al. UIST 2023 [R9] 的 Generative Agents 用 25 个 LLM-driven 角色在 Sims 风格沙盒里模拟村庄生活。这是 multi-agent 的**第三条路**——不是 goal-directed 协作，而是开放式 simulation。

每个 agent 三个模块：**memory stream** + **reflection** + **planning**。
- Memory stream 是 append-only 自然语言观察。
- 检索分数 = `recency · 0.995^Δhours + importance/10 + cos(query_emb, mem_emb)`（三项 min-max 归一化后加权）。
- 当 sum of importance > 150 时触发 reflection，把原始观察压缩为高层洞察（"Klaus is dedicated to research"）。
- Planning 是 top-down 分解（日程 → 小时块 → 5-15 分钟块）。

**Emergent behavior** 是这篇论文的重点：

- **Information diffusion**：Sam 想竞选市长的消息从 4% 传到 32% 的村民（24h 内）。
- **Relationship formation**：未脚本的友谊形成。
- **Party coordination**：Isabella 一个种子意图 → 2 天后情人节派对自发上演，**5 个角色无任何外部 prompt 自发参加**。

**Believability ranking（TrueSkill，[R9]）：**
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

AutoGen 论文报告 [R7]：role-play selector prompt **比 task-only prompt** 在 success rate 和 LLM call count 上都更好。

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

**对策：** 严格遵循 O1 [O1] 的 splitting signals。**默认 single agent，** 满足以下条件之一才考虑拆：

- Prompt 已经超过 200 行且找不到办法精简
- Tool 数量 > 15 且功能高度重叠导致选错率上升
- 有真实的并发可分解性（不是为了并发而并发）
- 不同子任务需要明显不同的模型 / prompt / tool 集

A1 [A1] 整本手册都没把 Multi-Agent 当 named pattern——这不是疏忽，是有意。读者应该尊重这个判断。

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

**根因：** Dialogue protocol 不可解析。MetaGPT [R8] 的洞察：用 **structured artifacts** 替代 dialogue。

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
- **Decentralized pattern ⊃ Routing（receivers 是 agent）。** O1 [O1] 明确说"handoff 是 receiver 为 agent 时的 routing"。
- **Sub-agent fan-out = Parallelization（Ch.3） + context-isolation。** A2 [A2] 把 multi-agent 重定义为 context engineering 技术，不是 decomposition 技术。
- **Multi-Agent ↔ Memory Management（Ch.8）：** Generative Agents 的 memory stream 是把每个 agent 的状态独立持久化的范式。
- **Multi-Agent ↔ Tool Use（Ch.5）：** Agent-as-tool（ADK 的 `AgentTool`、OpenAI 的 agent handoff）让"调 agent"和"调 tool"用统一协议。
- **Multi-Agent ↔ Evaluation（Ch.19）：** Multi-agent 的 eval 比 single agent 复杂一个数量级——要 eval 角色分诊准确率、handoff 链长度、token 总消耗、failure attribution。

## 7.9 小结

把整章压缩为五条判断：

1. **默认不要上 multi-agent。** A1 [A1] 干脆不列它，O1 [O1] 反复警告"maximize single agent first"。Multi-Agent 是 over-engineering 的最常见来源。
2. **如果一定要上，先选拓扑：** Manager（可观测、易调试，bottleneck 在 manager）vs Decentralized（高并发、灵活，但难追踪）。**默认 Manager。**
3. **三种典型架构对应三种心智模型：** AutoGen 是通用 framework，MetaGPT 是领域 assembly line（PRD-as-protocol 击穿对话式 cascading hallucination），Generative Agents 是 simulation（不是 goal-directed）。读者先想清楚自己做哪类。
4. **Sub-agent 的最佳动机不是"任务复杂"，而是 "context-isolation"** [A2]。每个 sub-agent 用 10k+ token 探索后返回 1-2k 摘要——主 agent 上下文保持干净是核心收益。
5. **可观测性是生死线。** Single agent 时 observability 是 nice-to-have；multi-agent 时没有 trace + provenance + replay 就是不可维护。先建好可观测性再上多 agent，不是反过来。

最后回到 OpenAI 的判断：

> "More agents can provide intuitive separation of concepts, but can introduce additional complexity and overhead, so often a single agent with tools is sufficient." [O1]

"often a single agent with tools is sufficient." ——这句话应该贴在每个 multi-agent 项目的看板上。

---


