# Ch.9 Learning and Adaptation 学习与自适应

## 定义

Learning and Adaptation 指 agent 在部署后通过经验改进自身的机制。需要立刻区分三层 [L1, R10, A5]：

1. **Within-task adaptation**：当前任务内部的迭代修正。Reflection loop（Ch.4）就是这一层——agent 看 critic 反馈，下一轮 prompt 自动改写。
2. **Across-task in-context adaptation**：完成一个任务后，把"学到的东西"持久化下来，未来其他任务通过 retrieval 复用。Voyager 的 skill library [R10]、Anthropic Skills [A5] 是这一层的代表。模型权重不变，靠 context 注入实现专精化。
3. **Weight updates**：真的去训。Toolformer 的 self-supervised 工具数据生成 [L1, R5]、Chain of Hindsight (CoH) 的 ranked-outputs fine-tune [L1]、Algorithm Distillation (AD) 的 cross-episode RL trajectory distill [L1] 都属于这一层。

2023-2025 主流路线明显是**第二层**——*specialization-by-context, not by weights*。原因很直白：fine-tune 一次就要重跑 eval、防 catastrophic forgetting、付训练账单、走 model release 流程；而 in-context skill library 只要 vector DB 加 read/write 权限，今天部署明天就能复用。能力主要由基座模型给，agent 把这个能力组织成可检索的 procedural memory。

> Skills are temporally extended, interpretable, compositional. [R10]

这句话是 Voyager 论文对 skill 的定义，也是这一层 adaptation 想要的所有性质：跨时间步、人能读懂、可以拼装。

## 动机

为什么不直接 fine-tune？三个反对理由：

1. **成本与延迟。** 一次 fine-tune 几小时到几天，eval 套件再跑一遍，最快也要半天循环。而新增一条 skill 是一次 vector insert，秒级。
2. **Catastrophic forgetting。** 在新数据上 fine-tune，旧能力可能退化——这是经典问题，目前没干净的解法。in-context 增量没这个问题：你加一条 skill，其他 skill 一字不变。
3. **可解释性。** Fine-tune 后模型行为为什么变？打开权重看不出来。skill library 你随时可以 `cat` 出来读，看每一条到底教了什么、覆盖什么场景。

那为什么 in-context 也不够？因为 context window 有限——你不可能把"会做的全部事情"一次塞进窗口。所以 across-task in-context adaptation 的真正命题是：**把会做的事情用结构化方式存到窗口外，按需检索回来**。Voyager 用 vector DB 索引 JS 函数，Anthropic Skills 用文件系统 + progressive disclosure，本质都是回答同一个问题。

> Multi-episodic contexts of 2-4 episodes are necessary to learn a near-optimal in-context RL algorithm. The emergence of in-context RL requires long enough context. [L1]

这是 AD 论文的关键发现：足够长的多 episode context 就能让 in-context RL 浮现——又一个证据，说明"靠 context 而非靠权重"在 2023 之后越来越成立。

## 结构

### 三层 adaptation 全景

```
┌──────────────────────────────────────────────────────────────────┐
│ Layer 1: Within-task                                             │
│ - Reflection loop (Pattern 4)                                    │
│ - Self-critique → next-iter prompt                               │
│ - Lifetime: single task                                          │
└──────────────────────────────────────────────────────────────────┘
                              ▲
                              │
┌──────────────────────────────────────────────────────────────────┐
│ Layer 2: Across-task in-context  ← MAINSTREAM 2023-2025           │
│ - Voyager skill library: vectorDB[Skill(desc, code, embedding)]  │
│ - Anthropic Skills: filesystem + SKILL.md + progressive disclosure│
│ - Reflexion episodic memory: failed-trial lessons                │
│ - Lifetime: across tasks, single agent install                   │
└──────────────────────────────────────────────────────────────────┘
                              ▲
                              │
┌──────────────────────────────────────────────────────────────────┐
│ Layer 3: Weight updates                                          │
│ - Toolformer: self-supervised tool API insertion → fine-tune     │
│ - Chain of Hindsight: ranked outputs → fine-tune on top-ranked   │
│ - Algorithm Distillation: cross-episode trajectories → policy    │
│ - Lifetime: baked into model checkpoint                          │
└──────────────────────────────────────────────────────────────────┘
```

### Voyager 的 skill library：layer-2 的范本

R10 的架构有三个耦合组件 [R10]：

1. **Automatic curriculum**：GPT-4 看着 agent 的 state（inventory、biome、time、health、hunger、prior tasks done/failed），自动提出"下一个不要太难也不要太简单"的任务。bottom-up novelty search。
2. **Skill library**：vector DB，key 是 skill description 的 embedding，value 是可执行 JS function。新任务来了，先 retrieve top-k 相关 skill 当 in-context example 喂给 codegen。
3. **Iterative prompting**：codegen 写 JS → Mineflayer 执行 → 收集 env feedback、execution error、self-verification critique → 喂回 codegen 重写。最多 4 轮，成功就把新 skill 入库，失败就丢回 curriculum 的 failed_tasks 列表。

关键细节：skill 之间会**组合**。`craftIronPickaxe` 调 `mineIronOre`，`mineIronOre` 调 `craftStonePickaxe`——新 skill 是用旧 skill 写的，能力以代码组合的方式复利增长，几乎不会 forget。

### Anthropic Skills：layer-2 的工程化标准

A5 把 Voyager 的核心想法搬到了通用 agent 上 [A5]。一个 Skill 就是一个目录：

```
my-skill/
├── SKILL.md                        # required: YAML frontmatter + body
├── reference.md                    # optional, lazy-loaded
├── forms.md                        # optional, lazy-loaded
└── scripts/
    └── extract_form_fields.py      # optional, executed not read
```

`SKILL.md` 的 frontmatter 是 routing signal：

```markdown
---
name: pdf
description: Use when the user needs to manipulate PDFs — extract form fields,
  fill out forms, edit text, merge or split documents. Not for read-only PDF
  question-answering, which Claude can already do.
---

# PDF skill

Core workflow:
1. To inspect a PDF's structure, run `python scripts/extract_form_fields.py <path>`.
2. To fill a form, see forms.md.
3. For other PDF manipulations, see reference.md.
```

**Progressive disclosure 三层**——这是 A5 的核心设计 [A5]：

```
LEVEL 1 (always in system prompt, ~100 tokens per skill):
  metadata only — { name, description }
       │  model decides "this skill applies"
       ▼
LEVEL 2 (Bash: `cat my-skill/SKILL.md`):
  full SKILL.md body — core instructions, table of contents
       │  model encounters "see forms.md"
       ▼
LEVEL 3 (Bash: `cat my-skill/forms.md`):
  domain-specific deep dive, loaded only for this scenario
       │  bundled scripts run as tools, output piped through
       ▼
LEVEL 4 (executable code):
  python script processes 200-page PDF without loading content into context
```

> Agents with a filesystem and code execution tools don't need to read the entirety of a skill into their context window when working on a particular task. This means that the amount of context that can be bundled into a skill is effectively unbounded. [A5]

这是关键洞察：因为 agent 有 filesystem + code execution，skill 的体积**不受 context window 限制**——一个 skill 可以挂几百个 reference 文档、几十个 Python 脚本，agent 只在确实需要时才读。

A5 同时强调 Skills 是 MCP 的**互补**而非替代 [A5]：MCP 暴露 tools（capabilities），Skills 教 workflows（how to use those tools）。两者配合，再叠上 A4 的 code execution（Ch.10），就是 Anthropic 2025 stack 的核心三角。

## 示例

### Voyager 风格 skill library 的最小实现

```python
from dataclasses import dataclass
from typing import Callable

@dataclass
class Skill:
    description: str           # "Craft a stone pickaxe given 3 cobble..."
    code: str                  # Executable JS function
    embedding: list[float]     # = embed(description)

class SkillLibrary:
    def __init__(self, embed: Callable[[str], list[float]]):
        self.skills: list[Skill] = []
        self.embed = embed

    def add(self, description: str, code: str):
        self.skills.append(Skill(description, code, self.embed(description)))

    def search(self, query: str, k: int = 5) -> list[Skill]:
        q = self.embed(query)
        return sorted(self.skills, key=lambda s: -cosine(q, s.embedding))[:k]

def attempt_task(
    task: str,
    state: dict,
    library: SkillLibrary,
    llm,
    sandbox,
    self_verify,
    max_attempts: int = 4,
):
    # 1. GPT-3.5 自问自答出 "approach hint"，concat 上 state 作为检索 query
    hint = llm(f"How would you approach: {task}\nGiven state: {state}")
    retrieved = library.search(hint + format(state), k=5)

    code, env_fb, exec_err, critique = None, None, None, None
    for attempt in range(max_attempts):
        code = llm(
            CODE_GEN_PROMPT,
            task=task,
            state=state,
            retrieved_skills=retrieved,   # in-context skill examples
            prev_code=code,
            env_fb=env_fb,
            exec_err=exec_err,
            critique=critique,
        )
        env_fb, exec_err = sandbox.run(code)
        success, critique = self_verify(task, new_state=sandbox.read_state())
        if success:
            desc = llm(f"Describe this skill in one sentence: {code}")
            library.add(desc, code)
            return code
    return None    # caller logs to failed_tasks; curriculum picks next task
```

代码生成 prompt 的关键指令（R10 论文里强调过两次）：

> Your function will be reused for building more complex functions. Therefore, you should make it generic and reusable. [R10]

这条指令把 skill 推向"原语"而不是"一次性脚本"——这是组合性的 prompt 级 enabler。

### Skill 检索的两阶段查询

R10 的检索 query 是个有意思的设计——不是直接用 task 文本检索，而是两阶段 [R10]：

```python
def voyager_retrieve(task, state, library, llm):
    # Stage 1: GPT-3.5 produces a "general approach suggestion"
    hint = llm(f"""You will be given a task. Describe in 1-2 sentences a
                   general approach to solve it. Do not write code.
                   Task: {task}""")
    # Stage 2: concat hint + state, embed, search
    query = hint + "\n" + format_state(state)
    return library.search(query, k=5)
```

直接用 raw task 检索的命中率低——task "Craft a stone pickaxe" 跟 skill description "Mine stone with a wooden pickaxe" 余弦相似度不高，但 hint "first mine stone, then craft pickaxe at workbench" 跟二者都更近。这种 hypothetical document expansion 的思路在通用 RAG 里也好用（HyDE）。

### Skill library 的 ablation 数据

R10 的关键数字一定要给出来 [R10]：

| 指标 | Voyager vs 基线 |
|---|---|
| 160 iter 内独特物品数 | **63** vs 基线，**3.3×** |
| 木镐解锁迭代数 | **6 ± 2** vs AutoGPT 92，**15.3×** 加速 |
| 石镐解锁 | **11 ± 2** vs 94，**8.5×** |
| 铁镐解锁 | **21 ± 7** vs 135，**6.4×** |
| 钻石镐 | **102 (1/3)** — 唯一达成的方法 |
| 地图遍历距离 | **2.3×** baselines |

ablation 同样关键 [R10]：去掉 automatic curriculum → 物品数 **−93%**；去掉 skill library → 后期 plateau，能力不再复利；去掉 self-verification → **−73%**（这是最关键的反馈通道）；用 GPT-3.5 替 GPT-4 → 物品数 **5.7×** 减少。

这告诉你两件事：第一，skill library 本身就贡献了显著的样本效率提升；第二，整个 layer-2 路线对底座模型的代码能力非常敏感——基座弱，这套不 work。

## 框架对比

D Pattern 9 的结论很简短：**四个框架都没有 first-class learning primitive** [D Pattern 9]。

| Framework | 现状 | 替代做法 |
|---|---|---|
| **LangGraph** | 无 | feedback 存 long-term store，离线 fine-tune / prompt-tune，redeploy |
| **AutoGen** | 无 | 持久化 conversation trace，外部走 fine-tune pipeline |
| **CrewAI** | 无 | 把 telemetry 交给外部训练，记忆跨 run 复用 |
| **Google ADK** | 无 | 抓 session trace，用 Vertex AI eval 做离线提升 |

四家最接近"运行时学习"的能力，都只是 within-task 的 iterative refinement loop（LangGraph evaluator-optimizer / AutoGen reflection / ADK `LoopAgent`）——它们学的是"这一次任务怎么改写"，不是"以后遇到同类任务怎么直接做"。

**Anthropic Skills 是目前最接近 first-class adaptation primitive 的成品标准。** 2025-12-18 起 Skills 成为开放标准（agentskills.io），Claude.ai / Claude Code / Claude Agent SDK / Developer Platform 全线支持 [A5]。其他框架想吃这套范式，要么自己实现一遍 Voyager-style 检索循环，要么等 Skills 标准被各家适配。

> Anthropic plans to let agents create, edit, and evaluate Skills on their own — closing the loop with R10 Voyager's self-generated skill library. [A5]

这是路线图：当 agent 能自己写 skill，layer-2 就和 Voyager 完全闭合。

## 坑

**默认 fine-tune 而不是先试 in-context。** 成本+遗忘风险+合规审批。生产里先把任务跑到 layer-2（in-context skill library + RAG）能解决多少；解决不了的部分再考虑 fine-tune。SOP 反过来基本都翻车。

**Skill description 写得不准。** A5 反复强调：

> The name and description are the entire routing signal. Monitor real trajectories; watch for over- or under-triggering. [A5]

库再大，检索不到等于没有。一个常见反模式："PDF skill"—— description 只写功能（"manipulate PDFs"），没写**不该用**的场景（"not for question-answering"）。结果 read-only Q&A 也被路由到 PDF skill，多绕一圈失败。fix：description 必须含 *Use when* + *Don't use when* 两段，写法和 agent skill 自己一样。

**Skill library 无版本。** 旧 skill 引用了已变 API，半年后跑挂。fix：skill 加 frontmatter 里加 `version`、`api_dependencies` 字段；老的标 deprecated 不删，留 sunset 期。

**Catastrophic forgetting 没监控（layer 3）。** 真去 fine-tune 了，新数据上效果好，老任务上偷偷退化。fix：每次 fine-tune 后跑全 regression suite，不只是新场景。

**Self-verification 比 task 本身还难。** Voyager 的 ablation：去掉 self-verification 直接 −73% [R10]。但反过来——如果 verification 本身需要 LLM judge，judge 又是同一个模型，会出现 self-evaluation blindness（同一个模型既出题又判题，错也判对）。fix：verification 尽量走 environment ground-truth（执行返回的 state diff），LLM judge 只做最后兜底。

**Skill 写得太具体，不能组合。** Voyager 的设计要求每个 skill 是"原语"——`craftStonePickaxe(bot)` 而不是 `craftStonePickaxeFromWoodInForestBiome(bot)`。后者只能用一次。fix：codegen prompt 必须要求 generic + reusable。

**忘了 progressive disclosure，把 skill 一次性全装载。** A5 的核心价值就是"按需读"。如果你把 100 个 SKILL.md 都 cat 进 system prompt，那 Skills 跟一个大 instruction 没区别——既贵又触发 context rot。fix：严格守住 level-1（只装 metadata）。

## 何时不该用

- **任务分布稳定 + 基座模型够强。** 客服 agent 处理 5 类工单，基座模型 zero-shot 就够——加 skill library 是 over-engineering，徒增检索失败模式。
- **高合规领域，每次 adaptation 都要走审批。** 医疗、金融，新加一条 skill 等于改产品行为，要走合规、要做 eval、要发版——这种场景下 in-context 的"快速迭代"优势消失，不如老老实实 fine-tune + 完整 release cycle。
- **任务空间太窄，没有"未来类似任务"可言。** 一次性数据迁移脚本，写完就丢——没必要把它做成 skill。
- **基座模型代码能力差。** R10 的数据：GPT-3.5 替 GPT-4 后能力差 5.7×。layer-2 路线对基座 codegen 敏感；如果你只能用一个二三流模型，这套机制 ROI 很低，不如直接堆 prompt example。

## 与其他模式关系

- **Reflection (Ch.4)** 是 Voyager self-verification 的本质——self-critique 是 within-task adaptation 的标准实现。layer-1 与 layer-2 在 Voyager 里通过 critic LLM 串起来。
- **Memory Management (Ch.8)** 的 procedural memory 子类就是 skill library。Skills 是 memory 的一种特殊存储——存可执行代码而非文本观察。
- **Tool Use (Ch.5)** 是 Skills 的 enabler——没有 Bash + filesystem + code execution，skill 没法被 progressive disclosure，也没法运行 bundled script。
- **MCP (Ch.10)** 与 Skills 互补：MCP 提供 *what tools exist*，Skills 提供 *how to use them for a specific workflow* [A5]。
- **Code Execution (Ch.10 的 A4 子主题)** 让 skill 里的 Python 脚本能跑——A4 + A5 是 Anthropic 2025 stack 的核心耦合。
- **Planning (Ch.6)** 在 Voyager 里以 *automatic curriculum* 形式出现——bottom-up 提出下一个任务，是 plan 的一种自动化变体。
- **Multi-Agent (Ch.7)** 与 Skills 是正交关系：一个 multi-agent 系统里，每个 agent 可以装不同的 skill set 实现 specialization。

总结一句：2025 年 *learning* 在 agent 工程里的主流意义不是"训权重"，而是"按结构化方式持久化经验，按需检索复用"。Voyager 给了科研范式，Anthropic Skills 给了工程标准，剩下的是你的产品如何把"做成功一次的事"沉淀成"以后能复用的 skill"。
