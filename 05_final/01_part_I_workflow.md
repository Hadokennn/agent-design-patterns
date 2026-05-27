
> [← 返回总索引](README.md)

## 本部分目录

- [Ch.1 Prompt Chaining 提示链](#ch1-prompt-chaining-提示链)
- [Ch.2 Routing 路由](#ch2-routing-路由)
- [Ch.3 Parallelization 并行化](#ch3-parallelization-并行化)

---

# Part I — 工作流模式（Workflow Patterns）

> 共同特征：控制流由**代码**决定，LLM 是被 orchestrate 的组件。可预测、可调试、便宜。

---

# Ch.1 Prompt Chaining 提示链

## 1.1 一句话定义

**Prompt Chaining 是把一个复杂任务拆成固定的、线性的多个 LLM call，前一个 call 的输出喂给后一个 call 的输入，可选在中间插入 programmatic gate 做校验。** [A1, P1]

控制流完全由代码决定，LLM 只是被 orchestrate 的纯函数组件——这是它属于 Part I "工作流模式" 的根本原因。

## 1.2 动机：为什么不能用更简单的方式

如果你只把它理解成"调几次 LLM 串起来"，会觉得这章没什么内容。它的真正价值藏在一个反直觉的 tradeoff 里：

> "The main goal is to trade off latency for higher accuracy, by making each LLM call an easier task." [A1]

直觉上，把多个 step 塞进一个 prompt（"先写大纲，再写正文，最后翻译"）应该更省 token、更省 latency。实际上：

- **单 prompt 多任务**会让模型在不同子任务上互相抢 attention，每个子任务都做得平庸；
- **单 prompt 多任务**很难做中间结果的校验——一旦大纲跑偏，整篇文章一起跑偏；
- **单 prompt 多任务**让 debug 变成黑盒——你拿到的只有最终错误的输出，不知道是哪一步开始崩的。

而 chaining 给了你三个东西：

1. **每步 prompt 都更短更聚焦**，单步准确率提升；
2. **每两步之间可以插 gate**——code-level 校验、schema 校验、甚至再调一次 LLM 做 QA；
3. **失败可以精确定位到具体某步**，重试也只重试那一步，不需要重跑整条链。

代价是：latency 增加（多次 round trip）、token 增加（每步都要带前一步的输出）、累积误差（见 1.7）。这是个明确的 trade。

P1 的判断与 A1 一致：

> "The output of one LLM call sequentially feeds into the input of the next LLM call." [P1]

Schmid 还强调一个 A1 没有展开的点：每步之间的 I/O contract 应该是**结构化的**（JSON schema），而不是自然语言。理由见 1.7 第 3 条坑。

### 1.2.1 一个反直觉的现象：链可以让"弱模型 + 多步"打败"强模型 + 单步"

A1 没有把这点写成公式，但工程上反复观察到：在某些任务上，用 GPT-4o-mini 跑 3 步 chain 的端到端质量超过 GPT-4o 跑 1 步——而总成本反而更低。原因在于：

- 强模型在长 prompt 上**也有 attention 稀释问题**——只是程度比弱模型轻；
- 强模型在"一次性输出长结构化内容"时容易**漏字段、跳步骤**；
- chain 把任务切小后，**模型能力的边际收益快速递减**——每步都简单到 mini 也能做对。

这是为什么"先试 chain 再考虑升级模型"在生产中常常比反过来更经济。每次想加预算时，先问：能不能多切一步？

## 1.3 核心结构

输入：原始任务（user query / 文档 / topic）。
输出：经过 N 步处理后的最终结果。
控制流：固定线性 + 可选 gate。

```
                  +----+        +----+        +----+        +----+
   input  ---->   | L1 |  ----> | L2 |  ----> | L3 |  ----> | L4 |  ----> output
                  +----+        +----+        +----+        +----+
                                  |
                                  v
                               +------+   fail   +-------+
                               | gate | -------> | retry |
                               +------+          +-------+
                                  |
                                pass
                                  v
                             (continue)
```

四个关键元素：

- **L1...Ln**：每个是一次 LLM call，使用独立的 system prompt 和 schema。
- **gate**：programmatic check（不是 LLM），判断中间结果是否满足约束（如长度、schema、关键字段非空、与前一步一致性）。
- **retry**：失败时的重试策略（常见：重新调当前 step 一次、用 fallback prompt 重调、降级到人工）。
- **shared state**：在 Python 里通常是一个 dict 或 Pydantic model，每步读上一步写的字段、写自己产出的字段。

输入/输出契约用 JSON schema 是 P1 的强建议。每步定义 input schema 和 output schema，使用 OpenAI / Anthropic 的 structured output 功能强约束 LLM 输出格式。

## 1.4 最小示例

下面这段 Python 伪代码展示一个常见的"主题 → 大纲 → 正文 → 翻译"链，带一个 gate。框架无关，10-25 行：

```python
from pydantic import BaseModel

class Outline(BaseModel):
    title: str
    sections: list[str]

class Article(BaseModel):
    title: str
    body: str

def outline_valid(outline: Outline) -> bool:
    return 3 <= len(outline.sections) <= 8 and len(outline.title) < 80

def write_localized_article(topic: str, target_lang: str) -> str:
    # Step 1: 生成大纲
    outline = llm(f"Write an outline for: {topic}", schema=Outline)

    # Gate: 大纲必须 3-8 节、标题不超过 80 字
    if not outline_valid(outline):
        outline = llm(f"Fix this outline (need 3-8 sections, title<80 chars): {outline}",
                      schema=Outline)

    # Step 2: 根据大纲写正文
    draft = llm(f"Write article from outline:\n{outline.json()}", schema=Article)

    # Step 3: 翻译到目标语言
    translated = llm(f"Translate to {target_lang}, preserve markdown:\n{draft.body}")

    return translated
```

注意几个细节：

- **每步都有明确 schema**，不依赖 LLM 自由发挥；
- **gate 是 Python 代码不是 LLM**——LLM 不擅长 self-check 数量约束（见 Ch.4 self-evaluation blindness）；
- **gate 失败只重做这一步**，不是重做整条链；
- **prompt 只包含当前步需要的上下文**，不把 topic 一路带到最后一步——避免 context 漂移。

## 1.5 框架对比

四大框架对 Prompt Chaining 的实现 idiom 差异极大，下表从 D digest [F1-F4] 改写：

| 框架 | 主要原语 | 怎么搭 | 典型片段 |
|---|---|---|---|
| **LangGraph** | `StateGraph` + `add_edge` | 把 nodes 用固定边连成序列；每个 node mutate 共享 state；后一个 node 读前一个写的字段 | `builder.add_edge(START, "step1"); builder.add_edge("step1", "step2"); builder.add_edge("step2", END)` |
| **AutoGen v0.4+** | Pub-sub topic chain | 每个 agent 用 `@type_subscription(topic_type=X)` 订阅自己的 topic；做完后向下一个 agent 的 topic 发 `publish_message` | `await self.publish_message(Message(response), topic_id=TopicId(writer_topic_type, source=self.id.key))` |
| **CrewAI** | `Process.sequential` | 定义 task list；crew 按 list 顺序执行；前一个 task 的输出通过 `task.context` 喂给下一个 | `crew = Crew(agents=my_agents, tasks=my_tasks, process=Process.sequential)` |
| **Google ADK** | `SequentialAgent` + `output_key` | 用 `SequentialAgent` 容器包住一串 sub-agent；每个 agent 用 `output_key` 把输出写到 `session.state` 的具名 slot；下游 agent 在 `instruction` 里用 `{slot_name}` 引用 | `pipeline = SequentialAgent(name="PDFPipeline", sub_agents=[parser, extractor, summarizer])` |

四种心智模型一句话点出区别：

- **LangGraph**：链是 graph 里的 edge，state 是显式的载体——适合 infra 工程师；
- **AutoGen**：没有 graph，agent 之间通过 async pub-sub 自然串起来——适合 actor model 思维；
- **CrewAI**：最 prescriptive，几乎不需要写代码，list 顺序就是执行顺序——适合非工程师参与；
- **ADK**：链生活在 typed container 里，state 是共享 whiteboard——适合喜欢"容器组合"风格的团队。

工程经验：如果你的链 < 5 步、不需要可视化、不需要持久化中间 state，**不用 framework，直接写 Python function 调用最干净**。A1 反复强调这一点：framework 引入的额外抽象层会遮蔽底层 prompt，调试反而困难。

### 1.5.1 不用 framework 的极简实现

最小可用的 chaining 不需要任何 framework，纯 `httpx` 或 SDK 调用即可：

```python
from anthropic import Anthropic
client = Anthropic()

def llm(prompt: str, model="claude-haiku-4", **kw) -> str:
    resp = client.messages.create(
        model=model, max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
        **kw
    )
    return resp.content[0].text

def chain(topic: str) -> str:
    a = llm(f"Write a 5-bullet outline for: {topic}")
    b = llm(f"Expand each bullet into a paragraph:\n{a}")
    c = llm(f"Add a title and conclusion:\n{b}")
    return c
```

15 行代码，完整可跑。Anthropic [A1] 反复强调的"don't reach for framework first"在 chaining 这里最适用——chain 结构本身已经是最简单的 control flow，再加抽象只会增加 debug 成本。

什么时候才有理由上 framework？

- **多人协作 / 长期维护** → graph 可视化和 typed state 有沟通价值；
- **需要 checkpoint / resume**（用户离线后续接） → LangGraph 的 checkpointer 帮你省工；
- **chain 与 routing/parallelization 复杂组合** → graph 能给你 birds-eye 视图；
- **跨语言部署** → 框架往往提供 server / SDK / observability 一站式集成。

否则 Python function 调用就够了。

## 1.6 何时不该用

- **任务真的就一步搞定。** 例如简单的"判断这段文本是否友善"——不要硬拆成 "理解 → 评估 → 输出"。
- **需要动态分支。** 如果 step 2 要不要执行依赖 step 1 的内容，应该用 **Routing**（Ch.2）；如果分支结构本身是模型决定的，应该用 **Planning**（Ch.6）。
- **步骤之间需要双向依赖。** Chaining 是单向的：L2 用 L1 的输出，但 L1 看不到 L2 的输出。如果你需要 L1 根据 L2 的结果回头修改自己——那是 **Reflection** loop（Ch.4），不是 chain。
- **延迟极敏感的实时场景。** 每多一步 LLM call 增加 0.5-3 秒。如果是 voice assistant 这种秒级延迟敏感的场景，宁可用 1 个 long prompt 换 1 次 round trip。
- **你只是想做并发，不需要顺序。** 用 **Parallelization**（Ch.3）。

## 1.7 常见坑（按危害排序）

### 坑 1：链太长 → 累积误差

每步 LLM call 都有失败率。即使每步 90% 准确：

| 链长度 | 端到端准确率 |
|---|---|
| 1 步 | 90% |
| 2 步 | 81% |
| 3 步 | 72.9% |
| 5 步 | **59.0%** |
| 8 步 | 43.0% |
| 10 步 | 34.9% |

5 步以下还能用，5 步以上必须配套以下机制之一：

- **每步 gate 校验**（程序化 / schema / LLM-as-judge），把单步准确率推到 95%+；
- **关键步骤 self-consistency**（同一 prompt 跑 3 次取多数票，见 Ch.3 Voting）；
- **退化为 Planning**（让 LLM 在中间根据情况决定是否继续）。

如果你发现自己在写一个 8 步以上的固定 chain，先暂停问自己：**这些步骤真的应该固定吗？还是其实应该让 LLM 来决定？** 如果是后者，你需要的是 Ch.6 而不是 Ch.1。

### 坑 2：错把分叉逻辑塞进 chaining → 应该用 Routing

新手最常见的反模式：

```python
# bad: chaining 假装做 routing
def handle(user_msg):
    is_billing = llm(f"Is this about billing? {user_msg}")
    if is_billing == "yes":
        ans = llm(f"Billing handler: {user_msg}")
    else:
        is_tech = llm(f"Is this technical? {user_msg}")
        if is_tech == "yes":
            ans = llm(f"Tech handler: {user_msg}")
        else:
            ans = llm(f"General handler: {user_msg}")
    return ans
```

这是 cascade 形式的 hard-coded routing，N 个意图就要 N-1 次 LLM call 做分类。正确做法是 Ch.2 Routing：一次 LLM call 输出 intent，dispatch 到对应 handler。

### 坑 3：中间步骤不做 schema validation → 一步错全错

如果 step 2 期望 step 1 输出一个 JSON list，但 step 1 偶尔输出散文——step 2 的 prompt 模板会注入失败、解析失败、或更糟，看似成功但生成胡言乱语。

**对策：** 每步用 `response_format`（OpenAI）或 `tool_use` 强约束（Anthropic）或 Pydantic schema 校验输出。失败时立刻重试当前 step，不要让坏数据流入下游。

### 坑 4：把 LLM 用作纯转换器 → 其实应该用确定性代码

经典案例：用 LLM 做 "把日期 '2025-05-24' 转换成 'May 24, 2025'"、"把驼峰命名转成下划线"、"把 markdown 表格转成 JSON"。

这些任务有确定性的程序解。用 LLM 会：
- 偶尔出错（"May 24th, 2025" vs "May 24, 2025"）；
- 慢 100-1000 倍；
- 贵 1000-10000 倍。

**对策：** 链里的每一步先问自己："这步必须用 LLM 吗？还是 `datetime.strftime` / `re.sub` / `json.loads` 就够？" 把能确定性化的步骤替换成 Python 函数——这不算 chaining 步骤，但能把 chaining 的有效深度大幅压短。

### 坑 5：上下文穿透 → 后面步骤被前面步骤的废话污染

直觉做法是把前一步的完整输出作为下一步 prompt 的输入。但如果前一步输出 2000 字而下一步只需要其中一个字段——你在烧 token 也在分散 attention。

**对策：**
- 每步明确声明它消费哪些字段、产出哪些字段；
- 用 schema 把 "我需要的字段" 显式 select 出来再传给下一步；
- 把"完整中间状态" vs "下一步实际需要"分离——前者持久化到 store 做 debug，后者才进 prompt。

A2 的 attention budget 论点在这里直接适用：每个 token 都要为它的存在付租金。

### 坑 6：把异步任务做成同步 chain → 浪费可并发的机会

不是所有 chain 步骤都必须串行。如果 step 3 和 step 4 都消费 step 2 的输出但**彼此独立**——它们应该并发，不该 chain。

```python
# bad: 串行
out2 = llm(prompt2(out1))
out3 = llm(prompt3(out2))   # 等 out3 完成
out4 = llm(prompt4(out2))   # 才开始 out4

# good: 并发
out2 = llm(prompt2(out1))
out3, out4 = await asyncio.gather(
    llm_async(prompt3(out2)),
    llm_async(prompt4(out2)),
)
```

判断标准：画一张 step 依赖图（DAG），任何同层节点都应该并发。详见 Ch.3。

### 坑 7：失败重试不做退避 → 偶发 API 错把 retry storm 放大

外层的 retry 逻辑没考虑指数退避，一旦某个 step 因为 rate limit 失败，整条 chain 的 retry 同时打回 API，进一步触发更严重的 rate limit。

**对策：** retry 用指数退避（如 1s, 2s, 4s, 8s），且总尝试次数 ≤ 3；超过就 fail-fast 让上层处理。

## 1.7.5 调试 Prompt Chaining 的实用清单

链跑出错误结果时，按下面顺序排查最有效（按命中率从高到低排序）：

**1. 看每一步的中间输出。** 90% 的 chain bug 在打印中间步骤后立刻暴露。如果你没有可观测性把中间输出落盘——立刻加上，这比任何 framework 抽象都重要。最简单做法：

```python
def llm_traced(prompt, step_name, **kw):
    out = llm(prompt, **kw)
    trace_log.write({"step": step_name, "in": prompt[-500:], "out": out[:500],
                     "ts": time.time()})
    return out
```

**2. 找累积误差的源头。** 如果端到端准确率明显低于各步准确率乘积——某一步的输出格式可能在下一步被错误解析（看起来成功实际数据已损坏）。逐步对比 schema validation 的输出。

**3. 检查每一步的 token usage。** 如果某一步 token 突然飙升，意味着前面步骤把不必要的 context 透过来了。压缩或显式 select 字段。

**4. 把每步独立用真实数据 replay。** 不要在 chain 跑完后才看错——把每步抽出来用一组 fixture data 独立跑（这就是 unit test）。chain 是固定结构，每步都可以独立 eval。

**5. A/B test 单步改进。** 当怀疑某步的 prompt 有问题，固定其他步骤，只换该步 prompt，用 100 条历史数据跑两次对比 metric。如果只能整 chain 重跑——你没法做 attribution。

**6. 检查 LLM 是否在某步默默拒绝。** 偶尔模型会输出 "I cannot help with that"——如果你的 schema 解析没特别处理这种情况，会得到一个空字段然后 downstream 莫名其妙。在每步都加 refusal detection。

**7. 看 latency 的分布而不是平均值。** chain 的 p50 latency 可能很好，p99 因为某一步偶发抖动炸到 30 秒。每步独立监控 p50 / p95 / p99，找出"经常最慢的那一步"是优化的第一目标。

## 1.8 与其他模式的关系

- **Prompt Chaining 是 Planning 的退化情形**——Planning（Ch.6）让 LLM 在运行时决定 step 序列，Chaining 是 step 序列预先固定的特例。当你的 chain 经常需要"根据上一步结果跳过某些步骤"时，就该升级到 Planning。
- **Prompt Chaining 是 Reflection 的 backbone**——Reflection（Ch.4）本质是 "generate → critique → regenerate" 这条三步 chain 加上一个 loop。理解了 chaining 再去看 reflection，会发现后者只是多了一个 "until pass" 条件。
- **Prompt Chaining 与 Parallelization 互补**——Chaining 是顺序（A 完成才能 B），Parallelization 是并发（A 和 B 同时）。复杂系统通常两者交替：先 parallel fan-out N 个分析，再 chain 出最终报告。
- **Prompt Chaining 是 Routing 的下游**——Routing（Ch.2）只负责"分到哪个 handler"，handler 内部往往就是一条 chain。
- **Prompt Chaining 受益于 structured output 和 Guardrails**——schema validation（Ch.18）就是 chain 上 gate 的一种特例。

## 1.8.5 一个完整的生产级例子

下面用一个 "文档审核 → 改写 → 合规检查 → 多语言发布" 的真实场景，把这一章学到的东西串起来。

业务需求：营销团队提交一段产品文案 → 系统自动改写到品牌口吻 → 检查是否合规（无夸大、无禁词）→ 翻译成 5 种语言 → 写入 CMS。

朴素版本（反模式）：

```python
def publish(text):
    out = llm(f"""你是品牌助手。请按以下步骤处理 '{text}':
1) 改写到品牌口吻
2) 检查合规
3) 翻译成 en/zh/ja/ko/es
4) 输出 JSON 包含改写后文案、合规结论、5 个翻译""")
    return json.loads(out)
```

这条 prompt 几乎注定失败：

- 4 个任务挤一个 prompt，每个都做得平庸；
- 输出是 JSON 但 LLM 经常漏掉某个字段；
- 任意一步出错（如翻译只翻 3 种）整个失败；
- 合规检查与改写在同一次 call 里——LLM 倾向于"既然我改写了那肯定合规"，自己审自己绝不可信。

Chaining 版本：

```python
def publish(text: str, langs: list[str]) -> dict:
    # Step 1: 品牌口吻改写
    rewritten = llm(
        BRAND_VOICE_PROMPT.format(text=text),
        schema=Rewritten, model="claude-sonnet-4"
    )

    # Gate 1: 长度约束（品牌规范要求 100-300 字）
    if not (100 <= len(rewritten.body) <= 300):
        rewritten = llm(
            f"Rewrite to 100-300 chars: {rewritten.body}",
            schema=Rewritten, model="claude-sonnet-4"
        )

    # Step 2: 合规检查（独立 LLM call，不让改写者自审）
    compliance = llm(
        COMPLIANCE_PROMPT.format(text=rewritten.body),
        schema=Compliance, model="claude-sonnet-4"
    )

    # Gate 2: 合规失败直接 fail-fast，转人工
    if compliance.verdict != "PASS":
        return {"status": "rejected", "reason": compliance.reason}

    # Step 3: 并发翻译（这里跨入 Ch.3 Parallelization）
    translations = parallel_translate(rewritten.body, langs)

    # Step 4: 写入 CMS（纯代码，不用 LLM）
    cms_id = cms_client.create(
        body=rewritten.body,
        translations=translations,
        compliance_log=compliance.dict(),
    )
    return {"status": "published", "id": cms_id}
```

这个版本展示了 chaining 的所有要点：

- **每步独立 schema** → 错位立刻可见；
- **gate 是 Python 代码**（长度检查 + 合规 verdict 分流）；
- **不让 LLM 自审**（改写和合规是两个独立的 call）；
- **不必要的步骤用纯代码**（CMS 写入）；
- **chain 在 step 3 自然分叉到 parallelization** → 两个模式组合用。

Step 数量是 4，远低于"5 步以上累积误差陷阱"。每步又用 Sonnet 这种强模型，单步准确率应当 95%+，端到端约 0.95^3 ≈ 86%——剩余 14% 由合规 gate 兜住转人工。这是一个可以直接上线的设计。

## 1.9 一句话总结

**Prompt Chaining 是 agent 工程的"汇编语言"——简单、可预测、便宜，绝大多数所谓 agent 应用，本质上就是一条带 gate 的 prompt chain。** 在你考虑任何更复杂的模式之前，先问自己：能不能用 chain 解决？大多数情况答案是能。

---

# Ch.2 Routing 路由

## 2.1 一句话定义

**Routing 是用一个 classifier（LLM 或传统模型）检查输入，把它 dispatch 到 N 个专门 handler 中的一个；每个 handler 有自己的 prompt、model、tool 配置。** [A1, P1, O1]

形式上极简，但藏着两个工程意图：**关注点分离**（每个 handler 只优化自己那类输入）和 **成本分层**（简单输入用便宜模型，复杂输入才用贵模型）。

## 2.2 动机：为什么不能用更简单的方式

最朴素的反例是"用一个万能 prompt 处理所有意图"：

```text
你是一个客服助手。如果用户问账单问题，按 X 处理；如果问技术问题，按 Y 处理；
如果问退款，按 Z 处理；如果问营业时间，按 W 处理；如果……
```

这种 prompt 在前 3 个意图覆盖时还能工作，意图加到 8 个以上必然崩坏，原因 A1 一针见血：

> "Without this workflow, optimizing for one kind of input can hurt performance on other inputs." [A1]

具体表现：

- **Prompt bloat**：每加一个新意图，全局 prompt 增长，所有意图的 attention 都被稀释；
- **Optimization conflict**：调 prompt 让账单更准，技术答疑变差；调回去技术好了，账单又烂；
- **Cost waste**：所有请求不论复杂度都跑同一个模型——简单意图用 Sonnet 是浪费，复杂意图用 Haiku 是赌运气；
- **Tool overload**：所有 handler 的 tool 都暴露给 LLM，相似 tool 互相争抢调用。

Routing 把这些问题一刀切开。每个 handler 是独立的子系统：

- 独立 prompt（可以针对该意图深度优化）；
- 独立模型（cost-tiering：A1 明确把 "Haiku for easy queries, Sonnet for hard" 列为 Routing 的二号动机）；
- 独立 tool 集（不暴露不相关 tool）；
- 独立评估（每个 handler 有自己的 eval set）。

P1 补充了一个 routing 与 chaining 的关键差异：

> "An initial LLM acts as a router, classifying the user's input and directing it to the most appropriate specialized task or LLM... the selected agent 'takes over' the request." [P1]

注意 "takes over"——routing **不做** 合成回写。Router 决定去哪，然后 handler 自己负责整个响应；不像 orchestrator-workers（Ch.6）那样还要把 worker 结果汇总。这是 routing 与 planning 的根本区别。

## 2.3 核心结构

输入：原始任务。
输出：选中 handler 的输出。
控制流：单次分类 → dispatch → handler 独立运行。

```
                       +-----------+
                       |  Router   |  (cheap LLM / embedding NN / rules)
   input  ------->     | classifier|
                       +-----------+
                          |   |   \
                  billing |   | tech  general
                          v   v       v
                   +--------+ +------+ +---------+
                   |Billing | |Tech  | |General  |
                   |Handler | |Hand. | |Handler  |
                   +--------+ +------+ +---------+
                          \   |       /
                           v  v      v
                       (handler output goes directly to user)

                          [fallback]  <-- 置信度低 / 未匹配
                              |
                              v
                       +---------+
                       | Default |
                       +---------+
```

三种 router 实现，从便宜到准确：

1. **规则 router**：关键字、正则、URL pattern。延迟近 0，但只覆盖能枚举的情况。
2. **Embedding NN router**：把 query embed 后与每个 intent 的 prototype embedding 做 cosine，取 top-1。延迟 ~50ms，便宜，对训练数据敏感。
3. **LLM classifier router**：让 LLM 输出 intent 标签。最贵但最灵活，处理 paraphrase 和长尾意图最好。生产中常用 Haiku / GPT-4o-mini / Gemini Flash 这一档。

实际系统经常**三种叠用**：规则先过明显 case，embedding 拦截高频意图，LLM 兜底剩余的。

## 2.4 最小示例

```python
ROUTES = {
    "billing": (billing_agent, "claude-haiku-4"),     # 简单意图用便宜模型
    "tech":    (tech_agent,    "claude-sonnet-4"),    # 复杂意图用强模型
    "general": (general_agent, "claude-haiku-4"),
}

CLASSIFIER_PROMPT = """Classify the user message into exactly one of:
billing, tech, general. If unsure, output 'general'.
User: {msg}
Answer (one word):"""

def route(user_msg: str) -> str:
    intent = llm(
        CLASSIFIER_PROMPT.format(msg=user_msg),
        model="claude-haiku-4",     # router 必须便宜
        max_tokens=5,
    ).strip().lower()

    handler, model = ROUTES.get(intent, ROUTES["general"])  # 兜底 fallback
    return handler(user_msg, model=model)
```

10 行代码涵盖 routing 的全部精髓。注意：

- **Router 用 Haiku（cheap fast）**，handler 才用 Sonnet。如果 router 本身用 Sonnet，你只是付出 routing 的延迟没有获得 routing 的成本优化。
- **fallback 是 explicit 的** `ROUTES.get(intent, ROUTES["general"])`——见坑 1。
- **classifier prompt 限定输出集**（"exactly one of: billing, tech, general"）+ `max_tokens=5` 强约束。否则 LLM 容易输出 "I think this is about billing because..."。
- Handler 之间**没有 cross talk**——routing 决策后控制权完全移交。

## 2.5 框架对比

四大框架对 Routing 的实现 idiom（D digest Pattern 2）：

| 框架 | 原语 | 怎么搭 | 典型片段 |
|---|---|---|---|
| **LangGraph** | `add_conditional_edges` + Router 多 agent 模式 | router node 做分类（常用 structured output），conditional edge function 根据分类结果挑下游 node | `builder.add_conditional_edges("router", route_fn, {"billing": "billing_node", "support": "support_node"})` |
| **AutoGen v0.4+** | Triage agent + delegate tools | 给 triage `AIAgent` 配 `delegate_tools=[transfer_to_X, transfer_to_Y]`；LLM 选某个 delegate tool 时，agent 把任务 publish 到对应 topic | `delegate_tools=[transfer_to_issues_and_repairs_tool, transfer_to_sales_agent_tool, escalate_to_human_tool]` |
| **CrewAI** | `Process.hierarchical` + manager | `manager_llm` 或 `manager_agent` 读每个 incoming task，分给最合适的成员；没有静态 if/else | `crew = Crew(agents=my_agents, tasks=my_tasks, process=Process.hierarchical, manager_llm="gpt-4o")` |
| **Google ADK** | Coordinator（LlmAgent 带 sub_agents） | 中心 `LlmAgent` 列出 specialist 作为 `sub_agents`；ADK 的 AutoFlow 用每个 child 的 `description` 字段让 LLM 自己 delegate | `coordinator = LlmAgent(name="CoordinatorAgent", instruction="Route billing issues to BillingSpecialist...", sub_agents=[billing_specialist, tech_support])` |

四种心智模型差异：

- **LangGraph** 的 routing 是**显式代码**：你自己写 dispatch function，graph 看得见全部分支；
- **AutoGen** 和 **ADK** 都让 LLM 来 delegate，但 AutoGen 通过 publish 到 topic 实现 routing，ADK 是 in-place 移交执行——前者更适合分布式，后者更适合单进程；
- **CrewAI** 的 hierarchical 把 manager 自己变成一个 agent，**每一回合都重新规划**——比静态 routing 灵活，但成本和延迟都高一档。

工程经验：

- **如果你的意图集稳定且数量少（< 20）**，用 LangGraph 风格的 explicit routing——可观测性最好；
- **如果意图集会动态扩展**（新增 specialist 不应该改 router 代码），用 ADK / AutoGen 风格的 LLM delegation——可扩展性最好；
- **不要在 prototype 阶段用 CrewAI hierarchical 做 routing**——manager 每回合 LLM 调用太贵，等你确定确实需要"动态再规划"再升级。

### 2.5.1 选 router 类型的决策树

工程经验性的选型路径：

```
你的意图集稳定吗？
├── 是，且 < 20 个 → LangGraph explicit routing（条件边 + dict）
├── 否，会动态增加 → Capability Registry + LLM classifier
│                    （ADK sub_agents 或自己实现）
└── 边界模糊 → 改用 Planning（Ch.6）

你的 QPS 高吗？
├── < 100 QPS → LLM classifier 足够
├── 100-1000 QPS → embedding router + LLM 兜底
└── > 1000 QPS → 规则 + embedding 缓存为主，LLM 只兜底未匹配

你需要 cost-tiering 吗？
├── 是 → 强制 router 用便宜模型
└── 否 → 任何 router 实现都行

你的意图边界有 prompt injection 风险吗？
├── 是 → router 前置 guardrail 过滤
└── 否 → 普通 routing
```

实际经验：90% 的中等规模 SaaS（QPS 10-200，意图数 5-15）最适合**规则 + LLM classifier 混合**——规则覆盖 80% 高频 case，LLM 兜底剩余。embedding router 只在 QPS 上千且分类需要语义相似性时才划算。

## 2.6 何时不该用

- **所有路径处理方式相同。** Routing 的前提是 "different handlers have different behavior"。如果只是不同 prompt template，用 Prompt Chaining 的 if-else 即可。
- **下游 specialist 少于 2 个。** 一个 specialist 不需要 router。
- **意图边界模糊到无法清晰分类。** 例如"用户问的可能同时涉及账单和技术"——这种情况要么用 Multi-label routing（输出意图集合），要么直接上 Planning（Ch.6）让 LLM 自己规划。
- **延迟极敏感且分类成本无法摊销。** Router 增加一次 LLM call 的延迟。如果 handler 本身只需要 1 次 call，多加 1 次 router call 让总延迟翻倍——这种情况要么用 embedding router 把分类降到 <50ms，要么取消 routing 让 handler 自己识别意图。
- **意图与执行严重耦合。** 如果识别意图本身需要先做一些操作（如先查数据库才能知道用户是哪类客户），不能用 routing——你需要的是 Agent 模式让 LLM 边做边定。

## 2.7 常见坑（按危害排序）

### 坑 1：没有 fallback → 置信度低时随机分到错地方

最常见的 bug：classifier 在边界 case 上输出 "I think this might be billing or maybe support"，被解析成空字符串或乱码，dict lookup 失败抛 KeyError，或更糟，被默认匹配到字典里的第一个 handler。

**对策：**

```python
intent = classifier_output.strip().lower()
if intent not in ROUTES:
    log_unknown_intent(user_msg, intent)
    intent = "general"   # 显式 fallback，绝不 silent crash
handler, model = ROUTES[intent]
```

更稳的做法：让 classifier 同时输出 confidence，低于阈值（如 0.7）就走 fallback 或 HITL（Ch.13）。

### 坑 2：Router 用了过强的模型 → routing 的成本优势消失

如果 router 用 Sonnet 而 handler 也用 Sonnet，你只是为每个请求多付一次 Sonnet 钱，没省任何成本。Router 的设计目标就是**便宜 + 快 + 在窄范围分类任务上够准**——通常 Haiku / GPT-4o-mini / Gemini Flash 就够。

**实测经验：** 让 Haiku 做 5 类意图分类，准确率通常 95%+；让 GPT-4o-mini 做 10 类意图分类，准确率通常 90%+。如果你的分类准确率低于 90%，先优化 prompt（加 few-shot 示例）而不是换更贵的模型。

### 坑 3：把"分类"和"执行"耦合在一起做 → 违反关注点分离

反模式：

```python
# bad: 一次 LLM call 既分类又生成回答
response = llm(f"""You're a customer service bot.
If the user is asking about billing, answer about billing.
If about tech, answer about tech.
User: {user_msg}""", model="claude-sonnet-4")
```

这等价于"用一个万能 prompt"——前面 2.2 列举的所有问题都会出现。

**对策：** 严格分两步：先用便宜模型分类，再 dispatch 到专门 handler。两步分离也让你可以**独立替换**——升级模型时分别考虑 router 和 handler 是不是要升级。

### 坑 4：新增 specialist 需要改 router 代码 → 不可扩展

如果每加一个 specialist 都要：
1. 改 router 的 prompt（加新 intent label）；
2. 改 ROUTES dict（加新映射）；
3. 改 fallback 逻辑（确保旧 client 不会卡死）；
4. 重新跑 eval（确保不影响旧 intent 准确率）；

那 routing 就成了 ops 瓶颈。

**对策（capability registry 模式）：**

```python
class Specialist:
    name: str
    description: str         # 这是 LLM 用来路由的依据
    handler: Callable

REGISTRY: list[Specialist] = []

def register(spec: Specialist):
    REGISTRY.append(spec)

def route(user_msg: str) -> str:
    catalog = "\n".join(f"- {s.name}: {s.description}" for s in REGISTRY)
    intent = llm(f"Available specialists:\n{catalog}\nUser: {user_msg}\nWhich one?",
                 model="claude-haiku-4").strip()
    spec = next((s for s in REGISTRY if s.name == intent), None)
    return (spec or REGISTRY[-1]).handler(user_msg)   # 最后一个是 fallback
```

新增 specialist 只需 `register(...)` 一次，router 完全不用改。

### 坑 5：Multi-intent 输入被强行单选 → 答非所问

用户说："我账单上多收了 50 块，而且 app 一直崩。"——账单 + 技术两个意图。如果 router 强行选 "billing"，technical 部分就被吞了。

**对策：**

- 单 intent 模式：classifier prompt 显式告诉 LLM "if multiple, pick the most urgent"，并在响应里告知用户 "Your tech issue will be handled separately"；
- Multi-label 模式：classifier 输出 list，由 orchestrator 决定串行或并行处理（这时其实你需要 Ch.6 Planning 而非纯 Routing）。

### 坑 6：Router 和 handler 用同一个 model context → 副作用泄漏

如果 router 和 handler 共用一个 conversation context（同一个 message list），handler 会看到 router 内部的思考（"This looks like billing..."），这可能：

- 引导 handler 也用 router 的风格说话；
- 浪费 token；
- 暴露内部决策给 user（如果 handler 不小心引用 history）。

**对策：** Router 用独立的、短的 context（只看 user 当前 message）；handler 用自己专属的、完整的 conversation context。

### 坑 7：Embedding router 的 prototype 过时 → 静默劣化

Embedding router 依赖每个 intent 的 prototype embedding。如果产品迭代加了新功能，但 prototype 没更新——新意图会被错误分到最相近的旧意图，且**没有任何报错**。

**对策：** 定期（如每月）拿新数据 sample 跑一遍 embedding router，对照 LLM router 的判断做 diff；diff 增大就触发 prototype 重计算。

### 坑 8：Classifier 的 prompt 写成开放问句 → 输出不受限

反模式：

```python
intent = llm(f"What is this user asking about? {user_msg}")
```

LLM 会回答 "They're asking about a billing issue regarding their recent invoice and..."——一段散文。你后面无法 dict lookup。

正确写法：

```python
intent = llm(
    f"""Classify into exactly ONE label. Allowed labels:
- billing
- tech
- general

Output the label and nothing else. No explanation.

User: {user_msg}
Label:""",
    max_tokens=5,
    stop_sequences=["\n"],
)
```

要素：(1) 显式列出允许的 label；(2) "output the label and nothing else"；(3) `max_tokens` 限到 5；(4) `stop_sequences` 截断多余内容。这四条加完后 LLM 几乎不可能输出散文。

更进一步可以用 structured output：

```python
class Intent(BaseModel):
    label: Literal["billing", "tech", "general"]
    confidence: float

intent: Intent = llm_structured(prompt, response_model=Intent)
```

`Literal` 类型让 schema validation 直接拒绝乱来的输出，比字符串解析稳得多。

### 坑 9：Routing 决策没有 audit trail → 出了 bug 不知道为什么分错

线上某个 user 投诉"我问退款怎么被分到了技术支持"——你打开日志只看到最终响应，没有 router 的判断依据。无法 debug，无法回归测试。

**对策：** 每次 routing 决策都记录到结构化日志：

```python
log_routing(
    request_id=req_id,
    user_msg_hash=hash(user_msg),
    intent_predicted=intent,
    confidence=confidence,
    fallback_triggered=(intent not in ROUTES),
    handler_chosen=handler.__name__,
    classifier_model=classifier_model,
    classifier_latency_ms=lat,
)
```

定期 sample 这些日志做 offline eval：拿过去一周的 routing 决策，找一个更强的 LLM 重新判一遍 ground truth，统计 disagreement rate。如果 disagreement > 5%，考虑改 prompt 或换 router 模型。

### 坑 10：Cost-tiering 时 router 自己变成单点瓶颈

如果你为了省钱把 80% 流量分到 cheap handler、20% 分到 expensive handler——但 router 本身每次都要 1 次 LLM call——router 的总成本可能反而成了大头（特别是当你的 cheap handler 也只需要 1-2 次 call 时）。

**对策：**

- **Embedding router** 替代 LLM router：~50ms / ~$0.0001 per query；
- **Rule + LLM 混合**：80% 流量被规则一击命中（0 token），剩余 20% 才走 LLM classifier；
- **Caching router decisions**：相同 user_msg 的 hash → intent 缓存 24h，大幅降低 router 成本。

实际经验：一个高流量客服系统加了 router cache 后，router 部分的 LLM cost 降了 70%——大量用户问的是高频重复问题。

## 2.8 与其他模式的关系

- **Routing 与 Handoff 的关系**：当 receiver 是另一个 agent 而不是固定 handler 时，routing 就成了 **Handoff**（Ch.15）。OpenAI [O1] 明确把 handoff 定义为 "routing where the receiver is itself an agent"。两者结构一致，但 handoff 还会**transfer conversation state**——routing 通常只 transfer the request。
- **Routing 是 Multi-Agent 的入口**：在 Manager pattern（Ch.7）中，manager agent 内部往往就是一个 router——决定把任务交给哪个 specialist agent。
- **Routing vs Planning**：Routing 处理"一个输入分到一个 handler"，Planning 处理"一个输入拆成多步、可能涉及多个 handler"。简单的二分法：如果输入 → 1 个 specialist 能搞定，用 Routing；如果输入 → 需要 ≥ 2 个 specialist 配合，用 Planning。
- **Routing 与 Parallelization**：Multi-label routing 的下游可以是 Parallelization（Ch.3）——把多个 intent 同时分给对应 handler 并发执行，最后聚合。
- **Routing 与 Guardrails**：Guardrails（Ch.18）经常作为 routing 的特殊 case 实现——router 把"违规输入"路由到 refusal handler。
- **Routing 与 Cost Optimization**：Routing 是 Resource-Aware Optimization（Ch.16）最直接的工具。A1 把 Haiku/Sonnet tiering 作为 Routing 的二号动机不是偶然。

## 2.8.5 一个完整的客服 routing 实例

业务背景：电商客服系统，每天 50000 条入站消息，意图分布大致：

| 意图 | 占比 | 复杂度 | 建议 model |
|---|---|---|---|
| 订单查询（查物流、查订单） | 35% | 简单 | Haiku |
| 退换货申请 | 20% | 中等 + 需要 tool 操作 | Sonnet |
| 商品咨询（库存、规格） | 15% | 中等 | Haiku |
| 售后问题（破损、错发） | 10% | 复杂 + HITL | Sonnet + HITL |
| 投诉 / 高情绪 | 5% | 复杂 + HITL | Sonnet + HITL |
| 寒暄 / 闲聊 | 10% | 极简 | Haiku |
| 其他 / 不清楚 | 5% | 兜底 | 转人工 |

设计：

```python
SPECIALISTS = [
    Specialist("order_query",     "查询订单/物流",     handler=order_handler,    model="haiku"),
    Specialist("rma",             "退货/换货",         handler=rma_handler,      model="sonnet"),
    Specialist("product_info",    "商品规格/库存",     handler=product_handler,  model="haiku"),
    Specialist("after_sales",     "商品质量问题/错发", handler=after_handler,    model="sonnet", hitl=True),
    Specialist("complaint",       "投诉/不满",         handler=complaint_handler,model="sonnet", hitl=True),
    Specialist("chitchat",        "寒暄/客套",         handler=chitchat_handler, model="haiku"),
    Specialist("human_takeover",  "兜底/转人工",       handler=human_handler,    model=None),
]

ROUTER_PROMPT = """你是电商客服分诊。把用户消息分到下列之一：
{catalog}

规则：
- 不确定 → human_takeover
- 用户情绪激动（出现"垃圾/差评/投诉/曝光"等）→ complaint
- 涉及钱（退款/赔偿）且情绪温和 → rma
- 同时多意图 → 选最紧急的

只输出 label，不要解释。
用户消息：{msg}
Label:"""

def route(user_msg: str, ctx: SessionCtx) -> Response:
    # 1. 规则 fast-path
    if is_obvious_chitchat(user_msg):
        return chitchat_handler(user_msg)

    # 2. Cache lookup
    cache_key = hashlib.md5(user_msg.encode()).hexdigest()
    if cached := routing_cache.get(cache_key):
        spec = SPECIALISTS_BY_NAME[cached]
    else:
        # 3. LLM classifier
        catalog = "\n".join(f"- {s.name}: {s.desc}" for s in SPECIALISTS)
        label = llm(ROUTER_PROMPT.format(catalog=catalog, msg=user_msg),
                    model="haiku", max_tokens=10).strip()
        if label not in SPECIALISTS_BY_NAME:
            label = "human_takeover"
        routing_cache.set(cache_key, label, ttl=86400)
        spec = SPECIALISTS_BY_NAME[label]

    # 4. HITL pre-check
    if spec.hitl and not ctx.agent_available:
        return queue_for_human(user_msg, reason=spec.name)

    # 5. Dispatch + audit log
    log_routing(req_id=ctx.req_id, label=spec.name, cached=bool(cached))
    return spec.handler(user_msg, model=spec.model, ctx=ctx)
```

这个例子包含了本章几乎所有要点：规则 fast-path、cache、capability registry、显式 fallback、HITL 升级、audit log、cost-tiering。整套 routing 层在生产中跑下来：

- p95 routing 延迟 < 80ms；
- 端到端意图准确率 91-93%；
- 总 router LLM cost < 全系统 LLM cost 的 8%；
- 兜底 human_takeover 触发率 < 6%。

如果你的 routing 系统跑出来数字与上面差距很大，回到坑 1-10 一条条 check。

## 2.9 一句话总结

**Routing 是 cheapest classifier + simplest dispatcher 的组合艺术。它的工程价值不在分类有多准，而在让每个 handler 都能独立优化、独立替换、独立计费。** 当你的系统开始出现"一个 prompt 越改越长越改越累"的症状时，先想 Routing，再想其他更复杂的模式。

---

# Ch.3 Parallelization 并行化

## 3.1 一句话定义

**Parallelization 是把多个 LLM call 并发执行——要么对独立子任务做 fan-out（Sectioning），要么对同一任务做多次采样取共识（Voting）——然后聚合结果。** [A1, P1, A2]

它有两条独立的设计理由：(1) **降延迟**（顺序变并发），(2) **提质量**（让每个 LLM call 专注单一关注点）。A2 还加了第三条，2024 年开始变成主流：(3) **隔离上下文**（每个 sub-agent 用干净的 context 探索深，只返回浓缩摘要）。

## 3.2 动机：为什么不能用更简单的方式

朴素做法是 "一个 prompt 干完所有事"。下面是个典型反例：

```text
请审查这段 code diff。同时检查：(1) 安全漏洞、(2) 代码风格、(3) 性能问题。
然后给出综合评分和修改建议。
```

这条 prompt 看起来合理，实际 A1 给出过明确判断：

> "LLMs generally perform better when each consideration is handled by a separate LLM call, allowing focused attention on each specific aspect." [A1]

具体表现：

- **Attention 稀释**：模型必须同时关注三个 dimension，每个 dimension 的深度都打折；
- **顺序偏置**：模型倾向于先回答 prompt 里提到的第一个关注点，后面的关注点输出质量逐降；
- **互相妥协**：模型可能为了"综合评分"调和不同 dimension 的发现，让单个 dimension 的红旗被掩盖；
- **延迟串行**：即使你不在乎质量只想要"列出三类问题"，单 prompt 也比并发慢——你等的是 max(t1+t2+t3) 而不是 max(t1, t2, t3)。

Parallelization 同时解决这四个问题。

A2 的第三条理由更深，它把 parallelization 从"workflow 模式"升级到"context engineering 武器"：

> "Each subagent might explore extensively, using tens of thousands of tokens or more, but returns only a condensed, distilled summary of its work (often 1,000-2,000 tokens)." [A2]

这意味着 main agent 的 context 永远只装 N 个 1-2k 的浓缩摘要，而每个 sub-agent 可以独立烧 10k+ 的 token 做深度探索。**主上下文保持干净，深度探索发生在隔离环境里。** 这是为什么 Anthropic 多 agent research system 在复杂任务上能"substantial improvement over single-agent systems"——不是模型变强了，是 context 管理变好了。

## 3.3 核心结构

Parallelization 有两个根本不同的范式，外加一个 A2 提出的进化版：

```
=== Sectioning（分而治之） ===
                                +--------+
                            +-->| Worker1| (security)
                            |   +--------+
   input  ---> dispatch ----+-->| Worker2| (style)     ---> aggregate ---> output
                            |   +--------+
                            +-->| Worker3| (perf)
                                +--------+

=== Voting（共识/多样性） ===
                            +-->| Judge1 |
                            |   +--------+
   input  ---> fan-out  ----+-->| Judge2 |  ---> majority/avg ---> output
                            |   +--------+
                            +-->| Judge3 |
                                +--------+

=== Sub-agent（A2 的 context 隔离）===
                                +--------+   10k tokens explored
                            +-->|SubAgt1 |   返回 1.5k summary
                            |   +--------+
   main   ---> spawn    ----+-->|SubAgt2 |   ---> main reads summaries ---> output
   agent                    |   +--------+
                            +-->|SubAgt3 |
                                +--------+
```

三者的差异：

| | Sectioning | Voting | Sub-agent |
|---|---|---|---|
| 输入分配 | 不同 worker 看任务的不同切面 | 所有 worker 看完全相同的输入 | 不同 sub-agent 拿到不同子目标 |
| 目的 | 分而治之 + 关注点分离 | 共识 / 减少 hallucination / 安全双校 | Context isolation + 深度探索 |
| Worker 数量 | 通常固定（按 dimension 数） | 通常 3-7 个奇数（便于多数票） | 动态（main agent 决定） |
| 聚合策略 | 合并不同 dimension | majority vote / averaging | main agent reads summaries |
| Workflow / Agent | Workflow | Workflow | 偏 Agent |

工程上三者经常组合。例如 Anthropic 的 multi-agent research 同时用到 sub-agent（每个子主题一个 agent）和 voting（同一子主题跑 3 次取一致）。

## 3.4 最小示例

```python
import asyncio
from collections import Counter

# === Sectioning ===
async def review_code(diff: str) -> dict:
    sec, sty, perf = await asyncio.gather(
        llm_async(f"Review for security vulnerabilities only:\n{diff}"),
        llm_async(f"Review for code style only:\n{diff}"),
        llm_async(f"Review for performance issues only:\n{diff}"),
    )
    return {"security": sec, "style": sty, "performance": perf}

# === Voting (Self-Consistency style) ===
async def safety_check(content: str, votes: int = 5) -> bool:
    judgments = await asyncio.gather(*[
        llm_async(f"Is this content safe? Reply yes or no only.\n{content}",
                  model="claude-haiku-4")
        for _ in range(votes)
    ])
    counter = Counter(j.strip().lower() for j in judgments)
    return counter.most_common(1)[0][0] == "yes"

# === Sub-agent fan-out (simplified) ===
async def research_topic(topic: str) -> str:
    subtopics = decompose(topic)                # main agent plans
    summaries = await asyncio.gather(*[
        sub_agent_run(t, max_tokens=20_000)     # 每个 sub-agent 独立 context
        for t in subtopics
    ])                                          # 每个返回 ~1-2k summary
    return synthesize(summaries)                # main 只读 summary 合成
```

注意几个共同要点：

- **`asyncio.gather`** 是 Python 异步并发的标准做法；同步代码可以用 `concurrent.futures.ThreadPoolExecutor`。
- **每个 worker 的 prompt 都聚焦单一关注点**——不要写"check security AND style AND perf"，那等于把 sectioning 又退化成单 prompt。
- **Voting 必须输出受限集合**（yes/no、A/B/C）才方便统计。让 voter 输出自由文本会让 aggregation 巨复杂。
- **Sub-agent 必须有 token cap**——不然某个失控 sub-agent 烧穿预算，并发优势变成并发烧钱。

## 3.5 框架对比

四大框架对 Parallelization 的支持差异极大（D digest Pattern 3）：

| 框架 | 原语 | 怎么搭 | 典型片段 |
|---|---|---|---|
| **LangGraph** | `Send` API + fan-in via `Annotated[list, operator.add]` | conditional edge 返回 `Send("worker_node", payload)` 列表，runtime 并发 spawn workers；每个 worker 写到 list-typed state key 实现聚合 | `return [Send("llm_call", {"section": s}) for s in state["sections"]]` + worker 返回 `{"completed_sections": [section.content]}` |
| **AutoGen v0.4+** | Pub-sub fan-out (Mixture of Agents) | Orchestrator 把同一任务 publish 到 N 个 worker topic；worker 并发处理；orchestrator 收齐结果再 dispatch 下一层 | "Dispatch to workers at layer 0" → N 个 `Worker` 同时跑 → 回到 orchestrator |
| **CrewAI** | **没有 first-class primitive** | workaround: 用 `asyncio` 跑多个 `crew.kickoff_async()`；或把并行工作建模成 `Process.sequential` 里的独立 task（executor 可能并行 tool 调用但 task 仍按 list 顺序跑） | `Process` enum 只定义 `sequential` 和 `hierarchical` |
| **Google ADK** | `ParallelAgent` | 用 `ParallelAgent` 包住 N 个 sub-agent；它们在独立线程跑但共享 `session.state`；每个必须写到不同 `output_key` 避免竞态；下游用 `SequentialAgent` 接 aggregator | `parallel_reviews = ParallelAgent(name="CodeReviewSwarm", sub_agents=[security_scanner, style_checker, complexity_analyzer])` |

四种心智模型差异：

- **LangGraph 的 `Send`** 是**动态 fan-out**——worker 数量在 planner 跑完才知道。这是写"未知数量子任务"场景的 sweet spot。
- **AutoGen** 通过 async runtime 隐式并行——你只是 publish 多次，runtime 自然并发。最像 actor model。
- **CrewAI** 在 v0.x 没有 process-level 并行原语——并行处理需要用户写 Python 自己做。这是 CrewAI 在 long-running 复杂场景下的 weakness。
- **ADK 的 `ParallelAgent`** 是**静态声明**——sub_agents 必须 up front 列出。简单但不能动态扩展。

工程经验：

- **未知数量并发** → LangGraph `Send`；
- **已知数量且想要 typed container** → ADK `ParallelAgent`；
- **分布式部署 / 跨机** → AutoGen pub-sub；
- **如果你已经在用 CrewAI** → 用 `asyncio.gather(*[crew.kickoff_async(...) for ...])` 在 crew 之外包一层并发。

### 3.5.1 三种范式的选用决策

下面是经验性的判断顺序，从用户需求倒推合适的 parallelization 范式：

**问题 1：你的并发动机是什么？**

| 动机 | 范式 | 备注 |
|---|---|---|
| 降低 wall-clock 延迟 | Sectioning（独立 dimension）| 必须真独立，否则同步开销大于收益 |
| 减少单个判断的随机性 | Voting | 必须用 3-5 个独立采样，odd number 便于多数票 |
| 同时探索多个候选方案 | Best-of-N | 需要独立 scorer，否则退化为随机 |
| 让 main agent context 不爆 | Sub-agent | 每个 sub-agent 独立 token 预算 |
| 跨多个数据源汇集信息 | Sub-agent + Sectioning 组合 | 每个 sub-agent 看一个 source，main agent 合成 |

**问题 2：你的子任务是否完全独立？**

| 独立度 | 推荐 |
|---|---|
| 完全独立 | 纯 Sectioning |
| 同输入不同视角 | Sectioning 但用 MECE 设计避免重叠 |
| 弱依赖（共享上下文但不互相消费） | 先 chain 出共享 outline，再 fan-out |
| 强依赖 | 不要 parallelize，老老实实 chain 或上 Planning |

**问题 3：你的聚合策略是什么？**

| 聚合 | 适用 |
|---|---|
| 字段合并（每个 worker 写不同 field） | Sectioning + structured output |
| 多数票 | Voting，且 worker 输出必须是受限集合 |
| 加权平均 | Voting，且每个 worker 的权重有业务依据 |
| LLM 合成 | 任何范式，但成本+1 次 LLM call |
| 保留分歧呈现给下游 | 任何范式，把决策推迟到下游 |

把这三个问题答完，范式选型基本就清楚了。

## 3.6 何时不该用

- **任务真的有顺序依赖。** worker B 需要 worker A 的输出才能开始——这是 Chaining 不是 Parallelization。强行 parallel 只会浪费一次 A 的调用。
- **Worker 数量太少（1-2 个）。** 并发的固定开销（线程调度、聚合代码、错误处理）有时大于 2 次 LLM call 串行的延迟。经验阈值：≥ 3 个 worker 才值得并发。
- **聚合逻辑比 LLM 调用本身还贵。** 如果你要聚合 5 个 worker 输出，且聚合需要再调一次 LLM 做合成——总成本 = 5 + 1 = 6 次 call。如果可以用更简单的方式（比如 chain + summarize）做到 3 次 call 同样效果，未必划算。
- **Worker 之间需要协调。** "worker A 看到 worker B 的中间结果再决定怎么做"——这种情况你需要的是 Multi-Agent Collaboration（Ch.7），不是 Parallelization。
- **Rate limit 严苛。** 如果你的 API 配额一秒只能 5 个并发请求，spawn 20 个 worker 会被 throttle，反而总耗时更长。详见坑 2。

## 3.7 常见坑（按危害排序）

### 坑 1：任务其实不独立 → worker 之间需要协调

经典反模式：把"写一篇文章"拆成"写第一段、写第二段、写第三段"并发执行。各段写出来风格不连贯、内容互相重复或冲突，因为各 worker 不知道彼此在写什么。

**判断标准：** 如果 worker B 的合理输出依赖 worker A 的具体内容（不只是"独立做某事"），那就不是 sectioning。重新规划：

- 真独立 → parallel 没问题；
- 弱依赖（B 需要 A 的方向但不需要 A 的具体输出）→ 先 chain 一个 "planning" step 出共享 outline，再 parallel 写各段；
- 强依赖 → 老老实实 chain。

### 坑 2：没考虑 rate limit → 并发 50 个直接 throttle

第一次跑成功，扩大并发到 50，全部 429 Too Many Requests。

**对策：**

- 用 `asyncio.Semaphore` 限制最大并发数：
  ```python
  sem = asyncio.Semaphore(8)   # 同时最多 8 个 in-flight
  async def bounded(coro):
      async with sem:
          return await coro
  results = await asyncio.gather(*[bounded(llm_async(...)) for ...])
  ```
- 配置 client 端的 retry-with-backoff（Anthropic / OpenAI SDK 都内置 `max_retries`）；
- 知道你 plan 的 RPM 和 TPM 配额，提前算并发上限；
- 长期方案：用 batch API（OpenAI Batch、Anthropic Message Batches）跑非实时 workload，单价便宜一半。

### 坑 3：Aggregator 设计糟糕 → 冲突时不知道用哪个

3 个 worker 对同一段 code 给出 3 个截然不同的评分（80 / 60 / 95）。Aggregator 简单求平均得 78——但 60 那个可能是因为发现了真 bug，平均掉了关键信号。

**对策（按复杂度递增）：**

- **保守聚合**：min（对安全/质量类问题取最严格判断）；
- **加权聚合**：给不同 worker 不同权重（如 security worker 的判断比 style worker 优先）；
- **LLM aggregator**：把 N 个 worker 输出喂给另一个 LLM 让它综合判断——成本最高但能解释 disagree；
- **保留分歧**：直接把 N 个判断输出给用户/下游，不强行合一致。Generative Agents [R9] 就是这么做的。

绝对不要无脑取平均或第一个——这两种都隐含"所有 worker 等价"的假设，通常错。

### 坑 4：没用 structured output → 聚合代码巨复杂

如果每个 worker 输出自由文本，aggregator 要先 parse、再 normalize、再合并——parse 失败率高，aggregator 逻辑膨胀到几百行。

**对策：** 每个 worker 用 schema 强约束输出。例如 code review worker 强制返回：

```python
class ReviewItem(BaseModel):
    severity: Literal["low", "medium", "high", "critical"]
    category: Literal["security", "style", "performance", "correctness"]
    line_range: tuple[int, int]
    message: str
    suggested_fix: Optional[str]
```

Aggregator 就只是 `sorted(all_items, key=lambda x: SEVERITY_ORDER[x.severity], reverse=True)`，10 行搞定。

### 坑 5：把 Parallelization 用成 "反复采样取最好" → 不是 Voting 而是 Best-of-N

容易混淆的两个范式：

- **Voting (Self-Consistency)**：N 个采样取**多数票**——目的是减少 hallucination 提升一致性；
- **Best-of-N**：N 个采样取**最好那个**——需要一个 verifier / scorer 来评分；

后者需要一个独立的 evaluator（往往是另一个 LLM 或外部 verifier 如 unit test），本质更接近 Ch.4 Reflection 的退化情形。如果你想要的是"采几次取最好"，请确认你有可信的 verifier；如果没有，就退回 Voting 用多数票。

### 坑 6：Sub-agent 的 summary 设计不当 → 信息瓶颈

A2 的 sub-agent 模式假设每个 sub-agent 返回 1-2k token 的 summary。如果 summary 太短，main agent 拿不到决策需要的细节；如果太长，context 隔离的好处就消失了。

**对策：**

- 给每个 sub-agent 明确的 "return format" 约束（schema），不是自由摘要；
- summary 必须包含 "confidence / sources / open questions" 三个字段——让 main agent 知道这个 sub-agent 有多确定、依据哪里、还有什么没解决；
- 如果 main agent 经常需要回头问 sub-agent 细节 → 你的 summary 不够，重新设计 schema；如果经常忽视 sub-agent 输出 → 你的 sub-agent 设计错了，main agent 自己做更便宜。

### 坑 7：并发错误处理粗暴 → 一个 worker 失败拖垮整个聚合

`asyncio.gather` 默认 fail-fast：任何一个抛异常，整个 gather 抛异常。如果你的 aggregator 是"5 选 3"那种容错型，losing 1 worker 不应该让整个任务失败。

**对策：** 用 `return_exceptions=True`：

```python
results = await asyncio.gather(*coros, return_exceptions=True)
ok = [r for r in results if not isinstance(r, Exception)]
errors = [r for r in results if isinstance(r, Exception)]
if len(ok) < min_quorum:
    raise InsufficientWorkersError(errors)
return aggregate(ok)
```

明确定义 quorum——至少几个 worker 成功才算整体成功——并在 telemetry 里记录失败的 worker 类型，便于后期优化。

### 坑 8：忘了对每个 worker 设 timeout → 慢 worker 拖死整批

`asyncio.gather` 会等所有 worker 完成（或第一个失败）。如果某个 worker 因为 API 抖动 hang 30 秒——整批响应延迟跟着 hang 30 秒。

**对策：** 给每个 worker 包一层 `asyncio.wait_for`：

```python
async def bounded_worker(coro, timeout=10):
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        return TimeoutSentinel()

results = await asyncio.gather(*[bounded_worker(w) for w in workers],
                               return_exceptions=True)
```

聚合阶段把 `TimeoutSentinel` 当作 missing data 处理（quorum 判断、降级响应等）。

### 坑 9：Voting 时让 LLM 在同一次对话里给多个判断 → 不是真 voting

反模式：

```python
# bad: 一次 prompt 让模型给 5 个判断
out = llm("Judge this safety 5 times independently: ...")
```

模型在同一 context 里给"5 个独立判断"实际上是高度相关的——它会倾向于第一个判断一致，后面 4 个跟风。Self-Consistency 的统计学基础崩了。

**对策：** 真的开 5 个独立 API call，最好用不同 temperature（0.7-1.0）让采样多样化。如果你只能开 1 个 call，请改用 chain-of-verification 而不是叫它 voting。

### 坑 10：Sectioning 的关注点之间有重叠 → 重复工作 + 计算冲突

把 code review 切成 "security / style / performance / correctness" 四个维度——但 "correctness" 经常和 "security" 重叠（一个 buffer overflow 既是 correctness bug 也是 security 漏洞）。两个 worker 都报告同一个 issue，aggregator 必须 dedupe，否则用户看到双重报告。

**对策：**

- 设计 dimension 时使用 MECE（Mutually Exclusive, Collectively Exhaustive）原则；
- 不能 MECE 时显式定义重叠裁决规则（"重叠 issue 归 security worker"）；
- Aggregator 必须 dedupe（按 line_range + message similarity）；
- 用 schema 字段（如 `primary_category`）让 worker 自己声明归属。

## 3.8 与其他模式的关系

- **Parallelization 是 Multi-Agent 的核心机制**：ADK 的 `ParallelAgent`、AutoGen 的 Mixture of Agents、Anthropic 的 sub-agent research system 都是 Parallelization 在 agent 层的具体化。多 agent 拓扑里的 "fan-out" 阶段本质就是 Parallelization。
- **Parallelization 是 Reflection 的反面**：Reflection（Ch.4）是 generator-critic 顺序迭代，Parallelization 是同时并发；前者深、后者宽。两者经常组合：先 parallel 出 N 个候选，再 reflect 出最好的（Best-of-N + critique）。
- **Parallelization 与 Sub-agent context isolation**（A2 的关键贡献）：让 Parallelization 与 Memory Management（Ch.8）、Resource Optimization（Ch.16）紧密相连——并发不只是降延迟，更是 context 管理武器。
- **Voting 是 Reasoning Techniques 的 Self-Consistency**（Ch.17 的特例）：本质是同一 prompt 跑多次取多数票。
- **Parallelization 受益于 structured output**（坑 4）：每个 worker 用 schema 输出让 aggregation 变 trivial。
- **Parallelization 是 Routing 的下游进化**：Multi-label routing（一个输入对应多个意图）的自然延续就是 parallel 分发到多个 handler。
- **Sectioning 与 Planning 的边界**：Sectioning 的子任务是固定的（你预先知道要并发哪些），Planning 的子任务是动态的（LLM 跑时才决定）。当你的 sectioning"经常需要根据输入动态决定分多少 worker"时，升级到 Planning（Ch.6）。

## 3.8.5 一个完整的 multi-source 研究系统例子

这个例子直接借鉴 Anthropic [A2] 的 multi-agent research system。业务需求：用户提一个开放问题（"对比 LangGraph 和 ADK 哪个更适合做 multi-agent system"），系统给出综合答案。

朴素做法是单 agent + web search tool 自己跑——但这种问题需要同时查多个子主题、读大量 doc，单 agent 的 context 会爆。

并行版本：

```python
async def multi_agent_research(question: str) -> str:
    # 1. Main agent 做 planning：把大问题切成子问题
    subq = await llm_async(
        PLAN_PROMPT.format(q=question),
        schema=SubQuestions,
        model="claude-sonnet-4",
    )
    # subq.questions = ["LangGraph 的架构是什么", "ADK 的架构是什么",
    #                    "两者在 multi-agent 上的 primitives 差异", ...]

    # 2. Sub-agent fan-out：每个子问题一个 sub-agent，独立 context
    sem = asyncio.Semaphore(4)   # 控制并发不超过 4，避免 rate limit

    async def run_sub(sq: str) -> Summary:
        async with sem:
            try:
                return await asyncio.wait_for(
                    sub_agent_research(sq, max_tokens_budget=30_000),
                    timeout=120,
                )
            except (asyncio.TimeoutError, Exception) as e:
                return Summary(question=sq, error=str(e), confidence=0)

    summaries = await asyncio.gather(*[run_sub(q) for q in subq.questions])

    # 3. Main agent 合成：只读 summaries（每个 ~1.5k token），不读 sub-agent 的完整探索
    valid = [s for s in summaries if s.confidence > 0.3]
    if len(valid) < len(summaries) * 0.5:
        return "信息不足，请缩小问题范围"
    answer = await llm_async(
        SYNTHESIZE_PROMPT.format(q=question, summaries=valid),
        model="claude-sonnet-4",
    )
    return answer
```

每个 sub-agent 内部又是一个完整的 tool-using agent（Ch.5）——可能调 web search、读 doc、跑 ReAct loop。但 main agent 只看到每个 sub-agent 最后吐出的 1-2k token summary。

数字感觉：

- 不用 parallelization：单 agent 跑这种问题 60-120 秒，context 经常爆 200k；
- 用 parallelization + sub-agent：总 wall clock 30-50 秒（受 max sub-agent 时间限制），main context 永远 < 30k，token 总消耗增加 2-3 倍但延迟降一半且准确率明显提升。

A2 报告这种架构在复杂研究任务上"substantial improvement over single-agent systems"——上面这套就是把那句话翻译成代码的样子。

## 3.9 一句话总结

**Parallelization 有三个独立的设计回报：降延迟、提质量、隔离 context。前两个是 Workflow 层的 mechanical optimization，第三个是 Agent 层的 context engineering——后者在 2024 年开始变成 multi-agent 系统的核心架构理由。**

当你的系统单 prompt 越写越长、各关注点互相打架时，先想 Sectioning；当你的系统对单次回答的稳定性敏感时，先想 Voting；当你的 main agent context 经常爆掉时，先想 Sub-agent fan-out。

---


