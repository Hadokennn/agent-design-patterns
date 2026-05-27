# Ch.21 探索与发现

## 21.1 定义

Exploration and Discovery 是一组**让 agent 主动发现环境中未知结构**的机制 — 多分支推理、文件系统导航、开放式技能积累。它与 Pattern 17 Reasoning 共享 ToT 这条边，与 Pattern 8 Memory 共享 progressive disclosure 这条边，与 Pattern 9 Learning 共享 lifelong skill 这条边。但 Exploration 本身有独立的关注点：**explore-exploit tradeoff** 与 **risky exploration 的 sandboxing**。

Anthropic A2 [A2] 给的核心 framing：

> "Agents can assemble understanding layer by layer, maintaining only what's necessary in working memory and leveraging note-taking strategies for additional persistence." [A2]

NVIDIA Voyager 论文 [R10] 给的另一面，是 lifelong open-ended exploration：

> "My ultimate goal is to discover as many diverse things as possible... The next task should not be too hard since I may not have the necessary resources or have learned enough skills to complete it yet." [R10, curriculum prompt]

把这两条放一起，Exploration 的设计目标就清楚了：(1) 在有限资源内发现尽可能多的新结构；(2) 把发现的内容沉淀成可复用的资产；(3) 避免无止境探索。

## 21.2 动机

为什么 agent 需要主动 explore？三类场景：

**1. 任务空间不闭合**：codebase migration agent 事先不知道有哪些文件、哪些依赖、哪些 deprecated API。必须边做边发现。

**2. 环境状态不可预知**：Voyager 在 Minecraft 里探索新生物群系，每次游戏开局世界都不同。预先编码所有路径不可行。

**3. 需要持续发现新技能**：lifelong learning agent 的目的就是不断扩展能力 — 探索是核心机制而非边缘行为。

不需要 exploration 的反例：

- 任务空间明确闭合（FAQ 答疑 — 答案就在 KB 里）
- 高风险生产关键路径（一次失败成本不可接受）
- 性能优化期（已经知道流程，只是要跑快）

## 21.3 结构：三层 exploration

```
┌──────────────────────────────────────────────────────────┐
│  Layer 1: Reasoning-time exploration                     │
│  ─────────────────────────────────                       │
│  ToT 树搜索 / Self-Consistency 多采样                    │
│  范围：单次 inference 内                                  │
│  代价：100× LLM call                                     │
│  example: ToT b=5 在 Game of 24 上 74% vs CoT 4% [R4]   │
├──────────────────────────────────────────────────────────┤
│  Layer 2: Filesystem / environment exploration           │
│  ────────────────────────────────────                    │
│  ls / grep / cat 探索结构，文件名/路径/时间戳本身是元数据   │
│  范围：单次 session 内                                    │
│  代价：少量 tool round-trip                              │
│  example: A2 progressive disclosure [A2]                 │
├──────────────────────────────────────────────────────────┤
│  Layer 3: Lifelong skill exploration                     │
│  ────────────────────────────                            │
│  Auto-curriculum 提"略难但可达"任务 → 解出后 promote 为   │
│  skill → 复合使用                                         │
│  范围：跨 session、跨 environment                         │
│  代价：长时间 cumulative cost                            │
│  example: R10 Voyager 63 items in 160 iter, 3.3× 基线   │
└──────────────────────────────────────────────────────────┘
```

### 21.3.1 Layer 1 — Reasoning-time exploration

在单次 inference 内探索多条思路。

- **ToT** [R4]：tree search over thoughts，每步 expand k 个候选 + evaluator 打分 + 保留 top-b。详见 Ch.17。
- **Self-Consistency**：同一 prompt 采样 N 次，取 majority vote — 探索的是"模型分布"。
- **Multiple worker pools (Mixture of Agents)** [F3]：多个 worker 同时跑同一个 task，aggregator 综合。

特征：所有 exploration 都发生在一次用户请求内，结果作为最终答案返回。成本是 LLM call 量爆炸。

### 21.3.2 Layer 2 — Filesystem / environment exploration

A2 [A2] 的 progressive disclosure 思想：

> "Letting agents navigate and retrieve data autonomously also enables progressive disclosure — in other words, allows agents to incrementally discover relevant context through exploration. Each interaction yields context that informs the next decision: file sizes suggest complexity; naming conventions hint at purpose; timestamps can be a proxy for relevance." [A2]

Claude Code 是 layer 2 的典型实现：

- 用户问 "这个 bug 在哪"，Claude 不是把整个 codebase 塞进 context。
- 它先 `ls` 看目录结构 → `grep` 关键字段 → `cat` 几个关键文件 → 形成假设 → 继续 grep 验证。
- 每一步只把"相关 5%"加载进 context，attention budget 始终轻盈。

A5 Agent Skills [A5] 的三级懒加载是同一思想的扩展 — skill 的元数据预加载，详细内容按需 cat。

特征：环境（filesystem、API、数据库）就是 exploration 空间，metadata（文件名、路径、size、timestamp）就是导航信号。

### 21.3.3 Layer 3 — Lifelong skill exploration

R10 Voyager [R10] 是这一层的代表作。三个核心组件：

```
┌─────────────────────────────────────────────────────────────┐
│            AUTOMATIC CURRICULUM (GPT-4)                     │
│  inputs: state, inventory, biome, time, prior tasks         │
│  output: next task ("Craft 1 stone pickaxe")                │
└──────────────────┬──────────────────────────────────────────┘
                   │ task
                   ▼
┌──────────────────────────────────────────────────────────┐
│  ITERATIVE PROMPTING (GPT-4 + critic GPT-4)              │
│  generate code → execute in sandbox → env fb + err →     │
│  self-verification → success | critique → refine prompt  │
└─────────────┬────────────────────────────────────────────┘
              │ on success
              ▼
┌──────────────────────────────────────────────────────────┐
│  SKILL LIBRARY (vector DB)                               │
│  add: key = embed(description), value = JS function      │
│  retrieve: top-5 nearest skills inlined into next prompt │
└──────────────────────────────────────────────────────────┘
```

特征：跨 session 的能力积累，每个 skill 是 portable 的代码资产。

## 21.4 Voyager 的核心数据

把 [R10] 关键数字摆出来，量化"lifelong exploration"的实际效果：

- **63 unique items in 160 iterations，3.3× 基线**（vs AutoGPT / ReAct / Reflexion）[R10 Figure 7]。
- **Tech tree 解锁速度（vs AutoGPT）**：
  | Tool | AutoGPT | Voyager | 加速 |
  |---|---|---|---|
  | Wooden | 92 iter (3/3) | **6 ± 2 iter (3/3)** | 15.3× |
  | Stone | 94 iter (3/3) | **11 ± 2 iter (3/3)** | 8.5× |
  | Iron | 135 iter (3/3) | **21 ± 7 iter (3/3)** | 6.4× |
  | Diamond | N/A (0/3) | **102 iter (1/3)** | 唯一达成 |

- **Zero-shot 泛化到新世界**：4 个 novel task（Diamond Pickaxe、Golden Sword、Lava Bucket、Compass）— **Voyager 4/4，AutoGPT 0/4** [R10 Table 2]。
- **可迁移性**：**Voyager 的 skill library 灌给 AutoGPT 也能让 AutoGPT 解锁更多任务** — 证明这个 library 是 plug-and-play 资产，不是 Voyager 私有的 [R10 Section 3.3]。
- **Ablations**：
  - 去掉 automatic curriculum → item count **-93%**
  - 去掉 skill library → 后期完全无新进展（无 compounding）
  - 去掉 self-verification → item count **-73%**（最关键的反馈类型）
  - GPT-3.5 替换 GPT-4 → **5.7× 少 items**（强模型不可替代）

最后一条 ablation 也是 Voyager 的诚实坦白：lifelong exploration **强依赖强基础模型**。

最值钱的发现是**可迁移性**这一条。它的含义是：skill library 不是 model-specific 的隐藏知识，而是 codified 的、可被任何 agent 复用的代码资产。换言之，**exploration 的产物可以脱离生成它的 agent 单独传播**。这是 A5 Agent Skills 与 Voyager skill library 的共同终点。

## 21.5 Explore-exploit tradeoff

无止境 explore = 永远不收敛。永远 exploit = 永远不进步。Agent 系统必须显式处理这个 tradeoff。

**Information-gain heuristic** 决定何时 explore：

- 当前 task 的 expected reward < threshold → 优先 explore 新 skill 而非 exploit 老 skill
- 老 skill 失败率上升 → 触发新 skill 探索

**Sandbox risky exploration**：

- A4 [A4] 的 code execution with MCP 强调 sandbox 隔离 — exploration 阶段产生的 code 跑在 isolated environment 里，失败不污染生产。
- Voyager 在 Minecraft 沙盒里跑 — 失败就 reset，没有真实代价。
- 真实 production agent 跑 db migration 时，必须先在 dry-run / staging 跑过 exploration 阶段。

**Log trajectories for offline learning**：

- 探索的轨迹本身是宝贵的训练 / debug 数据。
- 即使本次任务失败，trajectory 也能告诉你"哪里探索得不够""哪里浪费了 token"。
- Voyager 的 skill library 本质就是 successful trajectory 的精炼版。

## 21.6 示例：auto curriculum + explore_then_exploit_loop

```python
from dataclasses import dataclass
from typing import Optional
import json

@dataclass
class Skill:
    description: str          # "Craft a stone pickaxe given 3 cobble..."
    code: str                 # 可执行代码
    embedding: list[float]    # = embed(description)

@dataclass
class Task:
    description: str          # "Craft 1 stone pickaxe"
    difficulty: str           # "easy" / "medium" / "hard"


def auto_curriculum(
    state: dict,
    completed_tasks: list[str],
    failed_tasks: list[str],
) -> Task:
    """Propose next task: slightly harder than current, not impossibly hard."""
    prompt = f"""
You are proposing the next task for an exploring agent.

Goal: discover as many diverse capabilities as possible.

Constraint: the next task should be slightly harder than what the agent
has just done, but not so hard that the agent doesn't have the necessary
resources or skills to complete it yet.

Current state: {json.dumps(state)}
Recently completed: {completed_tasks[-10:]}
Recently failed: {failed_tasks[-10:]}

Propose ONE next task. Respond as JSON:
{{"description": "...", "difficulty": "easy|medium|hard"}}
"""
    return Task(**llm.generate_json(prompt, schema=Task))


def explore_then_exploit_loop(
    env,
    max_iterations: int = 200,
    attempts_per_task: int = 4,
):
    """Voyager-style lifelong exploration."""
    skill_lib: VectorDB[Skill] = VectorDB()
    completed, failed = [], []

    for it in range(max_iterations):
        state = env.observe()
        task = auto_curriculum(state, completed, failed)

        # 探索阶段：尝试解决新任务，复用既有 skill
        retrieved = skill_lib.search(embed(task.description), k=5)

        success = False
        for attempt in range(attempts_per_task):
            code = llm.generate_code(
                task=task,
                state=state,
                retrieved_skills=retrieved,
                prev_attempt=(code if attempt > 0 else None),
                env_feedback=(last_fb if attempt > 0 else None),
                critique=(last_critique if attempt > 0 else None),
            )

            # 关键：在 sandbox 里跑，失败不影响真实 env
            last_fb, last_err = run_in_sandbox(code, env)
            success, last_critique = self_verify(task, env.observe())

            if success:
                # Exploit：把成功的代码沉淀为可复用 skill
                desc = llm.describe(code)
                skill_lib.add(Skill(desc, code, embed(desc)))
                completed.append(task.description)
                log_trajectory(task, code, status="success", attempts=attempt + 1)
                break
        else:
            failed.append(task.description)
            log_trajectory(task, code, status="failed", attempts=attempts_per_task)

        # 预算检查：定期评估是否该停止 explore
        if cumulative_cost() > BUDGET_LIMIT:
            print(f"Budget hit at iteration {it}")
            break

    return skill_lib
```

设计要点：

1. **curriculum 必须给 "slightly harder" 约束** — Voyager 原文反复强调，不约束会陷入"重复已知"或"挑战不可能"两个极端。
2. **retrieved skill 上限 k=5** — 太多会让 prompt 爆，太少 lose composition。
3. **attempts_per_task = 4** 是 Voyager 论文用的值，再多收益边际递减。
4. **sandbox 不是装饰** — Voyager 在 Mineflayer 里跑，失败可以 reset；真实 production 必须有等价隔离。
5. **log_trajectory 落盘** — 即使任务失败，trajectory 也能用于事后分析与 retraining。

## 21.7 框架对比

| 框架 | Exploration 原语 | 最接近的现成 pattern |
|---|---|---|
| LangGraph | 无 | parallelization 跑多 variant + aggregator |
| AutoGen | 无 | Mixture of Agents（多 layer worker pool 产出多样性） |
| CrewAI | 无 | 定义多个 role 不同的 agent 并 aggregate |
| Google ADK | 无 | `ParallelAgent` with diverse sub-agents instructions |

[D Pattern 21] 的关键观察：

- **4 家都没有 first-class primitive**。Exploration 是 4 个框架共同的留白。
- **AutoGen Mixture of Agents** 是最显式的 exploration 架构 — 多 worker pool 分层产出多样化输出，aggregator 综合。这种结构天然适合"多 variant 探索"。
- **ADK ParallelAgent** 用 diverse sibling 实现并行 exploration — 例如同时跑 security_scanner、style_checker、complexity_analyzer，并行产生 diverse 视角。
- **LangGraph 的 parallelization** + 自定义 aggregator 也能搭出 exploration，但要自己写循环与 evaluator。
- **CrewAI** 最 painful — 它的 sequential / hierarchical 模式本质都是确定性 flow，与 open-ended exploration 哲学冲突。

要做 layer 3 lifelong exploration（Voyager 式），4 个框架都要自己实现 curriculum loop + skill library + retrieval — 没有一家提供。

## 21.8 坑

**1. 无止境探索没预算 → 烧钱。** Voyager 一次 160 iteration run 用 GPT-4 大概是 $50-100 量级。production 跑这种 loop 没有预算闸会一夜烧光预算。规则：每 N iteration 强制 check budget，超阈值就停。

**2. 没 sandbox 就让 exploration 触碰生产环境。** Voyager 跑 Minecraft 当然不怕，但你跑生产数据库 migration agent 时如果"探索"模式直接修改 prod table，第一次失败就是 RCA 事故。规则：exploration 阶段一律 dry-run / staging / sandbox，确认无副作用后再 promote 到 production。

**3. "Explore everything" 等价于 "exploit nothing"，永远不收敛。** Voyager 之所以有效，是因为 explore 后立刻 promote 成 skill，然后在新 task 里 exploit。纯 explore 没有 skill consolidation，等于在原地打转。

**4. 没 log trajectories → 探索完了学不到东西。** 探索的 ROI 大部分在 trajectory 数据里 — 即使本次 task 失败，trajectory 告诉你"哪条路走不通"也是收益。不 log = 探索成本沉没。

**5. Skill library 增长无管理。** 跑 1000 iteration 后 library 里有 800 个 skill，其中 30% 是 duplicate、20% 是 outdated（API 升级后失效）、10% 是 noise。检索时召回一堆垃圾。规则：定期 dedup + 失败率高的 skill 标记 deprecated。

**6. Auto-curriculum 没"略难"约束 → 永远提简单任务。** LLM 默认有"安全偏好" — 会反复提"chop 1 wood" 这种已经会的任务。Voyager 的 prompt 显式要求 "slightly harder than what has been done"。这一句不能省。

**7. Self-verification 当 ground truth。** Voyager ablation 里 self-verification 是最关键的反馈类型，但论文也承认 self-verifier 有时 miss（如 spider string 信号）。规则：能用 env-level ground truth（unit test、env state diff）就不要全靠 self-verify。

**8. Layer 1 exploration（ToT）和 Layer 3（skill library）混淆。** 两者完全不同 — ToT 在单 inference 内 explore，下次 inference 又从零开始；skill library 是跨 inference 的资产积累。架构上要清楚分开。

## 21.9 何时不该用

- **任务空间明确闭合**：FAQ 答疑、固定流程 workflow 不需要 exploration。
- **不能承担实验失败成本**：生产关键路径，每次失败有真金白银损失，不要让 agent 探索。
- **没有 sandbox 隔离能力**：在真实环境上跑 exploration 是高风险。
- **基础模型不够强**：Voyager ablation 显示 GPT-3.5 vs GPT-4 是 5.7× 差距 — 弱模型的 exploration 大概率出垃圾 skill。
- **预算极紧**：layer 1 ToT 一次 100× LLM call、layer 3 Voyager 一次 run 几十美元 — 没有预算就不要启动。
- **deterministic 需求**：合规、审计场景必须 reproducible，exploration 的本质是 stochastic，与 reproducibility 冲突。

## 21.10 与其他模式的关系

- **Pattern 17 Reasoning Techniques**：ToT 同属 reasoning 与 exploration — layer 1 的实现。
- **Pattern 8 Memory Management + Pattern 14 RAG**：A2 progressive disclosure 是 Memory 的实现路径，也是 layer 2 的形态。Skill library 的 vector retrieval 是 RAG 的特例。
- **Pattern 9 Learning and Adaptation**：Voyager 是 Learning 的最经典实例 — lifelong exploration 产生 skill 就是 learning。
- **Pattern 5 Tool Use**：Voyager skill 本质是动态生成的 tool。A5 Agent Skills 把这个思想标准化。
- **Pattern 19 Evaluation**：exploration trajectories 是 evaluation 数据的源头 — 没有 trajectory log，就没有数据训 verifier。
- **Pattern 16 Resource-Aware Optimization**：exploration 是 token 黑洞，必须进资源核算。Voyager 一次 run $50-100 是入门门槛。
- **Pattern 18 Guardrails**：exploration 接触 risky action 时必须配 guardrails — sandbox + dry-run + action approval。
- **Pattern 21 ↔ Pattern 10 MCP**：A4 code execution with MCP 既是 resource optimization 也是 exploration enabler — sandbox 让 agent 敢于尝试。

Exploration 是 advanced agent 的最高级形态。它在 4 大框架都是留白，意味着今天落地全靠应用层自己拼。最好的入门路径是：先看懂 Voyager 这一篇 [R10]，理解三个组件（curriculum / skill library / iterative prompting）的内在逻辑，再决定要不要在自己的系统里复刻。多数应用其实只需要 layer 2（progressive disclosure），不需要 layer 3（lifelong skill）— 不要被 Voyager 的酷炫吸引而 over-engineer。
