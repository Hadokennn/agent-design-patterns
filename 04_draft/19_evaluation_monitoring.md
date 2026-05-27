# Ch.19 评估与监控（Evaluation and Monitoring）

## 定义

Evaluation 指**用 held-out 测试集 + 可验证 rubric 系统性测量 agent 行为**——准确率、tool 调用模式、延迟、token 成本、错误率。Monitoring 指**在 production 持续收集 trace + 关键指标，发现 regression、drift、新失败模式**。两者不可分割：offline eval 防 regression 上线，live monitoring 发现的问题回流 eval set，eval-driven 迭代再上线，循环往复。

[A3] 给出了本章最重要的一句话——也是整章的轴心：

> "Even small refinements to tool descriptions can yield dramatic improvements." [A3]

这句话表面是讲 tool description，深层意思是：**evaluation 是驱动其他一切 agent 工程改进的引擎。** 没有 eval，你不知道"小改动"是变好了还是变差了。

[O1] 把这点说得更直白：

> "Set up evals to establish a performance baseline." [O1]

baseline 是一切的起点。没有 baseline 就没有"改进"，所有判断都是直觉。

## 动机

不做 eval 的 agent 项目，必然走到三个死胡同：

**第一，无法判断改进是否真的有效。** 你改了 prompt 觉得"看起来更好了"，但你没数据。下次模型升级、prompt 微调、新加 tool，每一次都是赌博。production agent 在没有 eval 的情况下迭代等于盲改。

**第二，regression 静默发生。** 一个 tool description 调了一下，老的 80% 任务变成 70% 但你不知道——直到三周后用户投诉。CI 里没有 eval gate，任何 prompt 变更都是 production 风险。

**第三，capability 边界不可知。** 你的 agent 能做什么、做不好什么——没有 eval set，回答只能是"差不多吧"。差不多就上线，差不多就估算容量，差不多就跟 stakeholder 承诺，差不多就出事。

[A1] 用一句话压缩了这个观点："The key to success, as with any LLM features, is measuring performance and iterating."

[A3] 把这个观点贯彻到了实操层面——整个文档讲的就是 "evaluation-driven tool refinement"：先建 eval、跑 baseline、看 trace、改 tool、再跑 eval。每一次改动都有可量化的反馈。这种方法论的强大不在于某个具体技术，在于"小改动可以被精确度量"这件事本身。

## 结构

### 三层评估：offline / live / human

production agent 需要三个独立、互补的评估层：

**1. Offline regression suite — CI/CD gate**

跑在哪里：CI pipeline，每次 prompt / 模型 / tool 变更必跑。
跑什么：固定的 eval case 集，每个 case 有 task + verifier。
出什么：pass/fail rate + 关键 metric trend，与 baseline 对比，回归就 block 合并。

这是防 regression 的第一道防线。一个团队 prompt 改动从"提个 PR"变成"提个 PR 等 30min eval 跑完"，是 agent 工程走向工业化的关键转折。

**2. Live telemetry — production observability**

收集什么（A3 推荐的全集）：
- input + output
- 每个 tool call 的 args / result / runtime
- LLM 调用的 prompt / completion / token / latency / cost
- error per tool（哪些 tool 反复失败）
- 完整 trace（task 从开始到结束的所有事件）

存在哪：trace store（LangSmith / Arize / Datadog / 自建）。**关键是 trace 可查询、可聚合、可对比**——只能看单条 trace 的 logging 不算 monitoring。

为什么 input/output 不够：[A3] 的金句 ——

> "What agents omit in their feedback and responses can often be more important than what they include."

这句话太重要了，单独拎出来：**LLM 跳过的 tool 调用、绕过的步骤、没说出口的不确定性，往往比它"说了什么"更能反映问题。** 单看 output 你看不到这些。必须读完整 trace 才能发现 agent 在哪个分叉做了沉默的妥协。

**3. Human spot-check — qualitative override**

为什么必须有人看：自动化指标盖不住的事情多得是——
- 风格漂移（"agent 现在说话像个机器人了"）
- subtle factual error（数字对、口径错）
- 长尾失败模式（eval set 没覆盖到的真实分布）
- 用户没投诉但其实体验在下降

操作方式：每周 sample 50-200 条 production trace，按业务关键路径分层抽样，人工 rate（"满意 / 一般 / 有问题"）+ 写 reason。reason 回流 eval set 成为新 case。

**三层缺一不可。** 只做 offline → 漏掉 production drift；只做 live → 改动出 regression 才发现，太晚；只做 human → 不可扩展且不可重复。

### 构造 eval data：必须 grounded in real workflow

[A3] 反复强调，eval 数据来源是决定 eval 质量的根本：

> "Generating evaluation tasks... Prompts should be inspired by real-world uses and be based on realistic data sources and services (for example, internal knowledge bases and microservices). We recommend you avoid overly simplistic or superficial 'sandbox' environments that don't stress-test your tools with sufficient complexity. Strong evaluation tasks might require multiple tool calls—potentially dozens." [A3]

实操要点：

- **不要用 toy task。** "总结这段文字"、"计算 1+1"这类 case 测不出真正的失败模式。
- **覆盖完整 workflow。** 一个强 eval task 应该需要 multiple tool calls（A3 说可能 dozens）——只有这样才能测出 tool 选择、tool chaining、error recovery、context 维持等真正的 agent 能力。
- **数据从 production trace 来。** 部署一段时间后，挑出真实出现过的（且有 ground truth 的）case 加进 eval set。production 里的失败 case 尤其金贵——加进 eval 后下次 regression 立刻可见。
- **edge case 单独建集。** 高风险 case（PII、prompt injection、long context）单建一个 eval suite，guardrail 改动专门跑。

### Verifier 设计：从严格到 LLM-judge

每个 eval case 需要一个 verifier 来判 pass/fail。verifier 的设计是个谱：

**最严格：精确字符串比对。**
- 适用：有唯一正确答案的 task（"美国首都是？" → "Washington, D.C."）
- 优点：零歧义、可重复
- 缺点：[A3] 警告——"Avoid overly strict verifiers that reject correct responses due to spurious differences like formatting, punctuation, or valid alternative phrasings." 答案对但格式不同就判错，给的信号是"你应该模仿这种格式"，不是"你应该答对"。

**中等：rule-based / regex / 结构化校验。**
- 适用：能用规则表达的答案空间（"返回的 JSON 必须包含 user_id 字段"）
- 优点：宽松度可调
- 缺点：规则覆盖不到的就漏判

**最灵活：LLM-as-judge。**
- 适用：开放式 task / 风格性输出 / 多种正确答案
- 优点：能判断语义等价、能给 reason
- 缺点：在专业领域可能失效（下文 L1/ChemCrow 警告）。要求 judge LLM 在该领域的能力 ≥ 被评 LLM，否则 judge 自己就是瓶颈。

**实操推荐：** 一个 eval suite 里混用三类 verifier。基础事实题用严格比对，结构化输出用 rule-based，开放性 task 用 LLM-judge。**不要全用 LLM-judge——成本高、有 bias、且自己也会漂移。**

[A3] 还有个细节："For each prompt-response pair, you can optionally also specify the tools you expect an agent to call in solving the task." ——把 expected tools 也作为 verification 的一部分。但要注意："because there might be multiple valid paths to solving tasks correctly, try to avoid overspecifying or overfitting to strategies."（路径可能多种，别 overfit 到某条特定路径）。

### 指标维度：accuracy 远远不够

只看 accuracy / success rate 是 agent eval 的初学者错误。完整指标矩阵：

| 维度 | 指标 | 用来发现 |
|---|---|---|
| **正确性** | Success rate / per-task accuracy | 整体能力 baseline |
| **效率** | Tool call count per task | tool 选择是否过于啰嗦 |
| **延迟** | Runtime per tool call / 总 wall clock | UX 退化、慢 tool |
| **成本** | Token consumption per task | model 选型 / context 设计 |
| **可靠性** | Error rate per tool | tool 实现的 bug / API 不稳定 |
| **失败模式** | Repetitive loop rate / max-steps exceeded | agent 卡死频率 |
| **安全** | Guardrail trigger rate / false negative on red-team set | 安全护栏漏判（参见 Ch.18）|
| **HITL** | HITL escalation rate / 通过率 | trigger 阈值是否调对（参见 Ch.13）|

[A3] 强调："Tracking tool calls can help reveal common workflows that agents pursue and offer some opportunities for tools to consolidate."—— tool call 模式本身就是改进信号。比如发现 agent 总是连续调 `list_contacts` → `get_contact` → `send_message` 三个 tool，那就考虑加一个 `message_contact` consolidated tool。这种洞察靠 accuracy 一个数字看不出来。

### Read CoT transcripts — read between the lines

[A3] 最反直觉的建议：**真正的洞察来自读 trace 全文，不是看 metric dashboard。**

> "Observe where your agents get stumped or confused. Read through your evaluation agents' reasoning and feedback (or CoT) to identify rough edges. Review the raw transcripts (including tool calls and tool responses) to catch any behavior not explicitly described in the agent's CoT. Read between the lines; remember that your evaluation agents don't necessarily know the correct answers and strategies." [A3]

具体怎么读：

- **看 reasoning 块。** agent 解释自己为什么调某个 tool——理由薄弱 / 自相矛盾 / 跟参数不一致都是 tool description 没写清楚的信号。
- **看 tool call 之间的间隔。** 同一类 tool 反复调用、参数微调——说明 tool 的 response 没给足信息让 agent 一次到位。
- **看 agent 没说什么。** 跳过了某个明显该调的 tool——可能 tool description 让它误以为不适用。
- **看 error 后的反应。** error 后 agent 怎么调整——能看出 error message 设计的好坏（参见 Ch.12 的 A3 helpful error 原则）。

[A3] 这套方法在 Anthropic 自己的实践里产出了 web search tool 的具体改进：

> "When we launched Claude's web search tool, we identified that Claude was needlessly appending `2025` to the tool's `query` parameter, biasing search results and degrading performance (we steered Claude in the right direction by improving the tool description)." [A3]

这种发现不可能从 accuracy 数字里看出来——只能读 trace 时发现"咦它怎么老加个年份"。

### Held-out test set：防 eval 自己 overfit

[A3]：

> "We relied on held-out test sets to ensure we did not overfit to our 'training' evaluations. These test sets revealed that we could extract additional performance improvements even beyond what we achieved with 'expert' tool implementations." [A3]

按 ML 工程的常识做：80/20 split，eval set 用于迭代，test set 锁起来定期跑（每次大版本上线或一个月一次）。test set 上的 regression 比 eval set 上的更严重——它代表"你也许 overfit 了"。

### L1 API-Bank 的三级评估方法论

[L1] 引用的 API-Bank 提出按能力分层评 tool use：

1. **Level 1：能不能调对 API？** 给 agent 一个 task + tool spec，看它能否生成正确的 call。
2. **Level 2：能不能从 tool pool 里找出该用的 API？** 评 tool selection 而不仅是 invocation。
3. **Level 3：能不能在 retrieve+call 之外做规划？** 评 multi-step plan + tool chaining。

这套分层值得借鉴的不是具体题目，是**分层思想**——你的 eval set 应该按能力难度分层，而不是混在一起算个总分。能告诉你"L1 95% / L2 80% / L3 50%"的 eval 比"总分 75%"有用 10 倍。

## 示例

outline 规范的 Python 示例：

```python
from dataclasses import dataclass, field
from typing import Callable, Any
import time
import statistics

@dataclass
class EvalCase:
    task: str
    expected_outcome: Callable[[Any], bool]  # 校验 final state
    expected_tools: list[str] | None = None  # 期望调用的 tool（可选）
    max_steps: int = 20
    tags: list[str] = field(default_factory=list)  # 比如 ["high-risk", "multi-step"]


@dataclass
class EvalResult:
    case: EvalCase
    success: bool
    tool_calls: list[dict]
    tokens: int
    duration_ms: float
    errors: list[str]
    
    # 派生指标
    @property
    def tool_count(self) -> int:
        return len(self.tool_calls)
    
    @property
    def hit_expected_tools(self) -> float | None:
        if not self.case.expected_tools:
            return None
        called = {c["name"] for c in self.tool_calls}
        expected = set(self.case.expected_tools)
        if not expected:
            return None
        return len(called & expected) / len(expected)


def run_eval(agent, cases: list[EvalCase]) -> dict:
    """跑 eval suite，返回聚合指标"""
    results: list[EvalResult] = []
    
    for case in cases:
        start = time.time()
        try:
            trace = agent.run(case.task, trace=True, max_steps=case.max_steps)
            success = case.expected_outcome(trace.final_state)
        except Exception as e:
            trace = empty_trace_for(e)
            success = False
        
        results.append(EvalResult(
            case=case,
            success=success,
            tool_calls=trace.tool_calls,
            tokens=trace.total_tokens,
            duration_ms=(time.time() - start) * 1000,
            errors=trace.errors,
        ))
    
    return aggregate(results)


def aggregate(results: list[EvalResult]) -> dict:
    """聚合关键指标"""
    n = len(results)
    success = sum(1 for r in results if r.success)
    
    # tool selection accuracy（仅在有 expected_tools 的 case 上）
    tool_hits = [r.hit_expected_tools for r in results if r.hit_expected_tools is not None]
    
    return {
        "n_cases": n,
        "success_rate": success / n,
        "avg_tool_calls": statistics.mean(r.tool_count for r in results),
        "p50_tokens": statistics.median(r.tokens for r in results),
        "p95_tokens": percentile([r.tokens for r in results], 95),
        "p50_duration_ms": statistics.median(r.duration_ms for r in results),
        "p95_duration_ms": percentile([r.duration_ms for r in results], 95),
        "error_rate": sum(len(r.errors) for r in results) / n,
        "tool_selection_acc": statistics.mean(tool_hits) if tool_hits else None,
        
        # 按 tag 分层
        "by_tag": {
            tag: tag_aggregate([r for r in results if tag in r.case.tags])
            for tag in distinct_tags(results)
        },
    }


# CI gate 示例
def ci_gate(agent, eval_set, baseline) -> bool:
    """合并前必须不能 regress"""
    current = run_eval(agent, eval_set)
    
    if current["success_rate"] < baseline["success_rate"] - 0.02:
        print(f"REGRESSION: success_rate {baseline['success_rate']:.2%} → {current['success_rate']:.2%}")
        return False
    if current["p95_tokens"] > baseline["p95_tokens"] * 1.5:
        print(f"COST REGRESSION: p95 tokens {baseline['p95_tokens']} → {current['p95_tokens']}")
        return False
    # ... 其他 gate
    return True
```

几个设计点：

- `EvalCase` 字段里 `expected_outcome` 是 callable 不是 string——因为 verifier 类型可能从严格比对到 LLM-judge 都有。
- `tags` 用于分层——后面 aggregate 按 tag 切片报指标。
- `EvalResult.errors` 单独存——一个 case 即使 success=True 也可能中间出过 transient error，是改进信号。
- `aggregate` 里 P50/P95 比 mean 重要——agent 的延迟和 token 分布通常长尾，mean 被极端 case 拉偏。
- `ci_gate` 是 production 的关键——success rate 不能掉超过 2pp，p95 token 不能涨超过 50%，超了就 block PR。

## 框架对比

[D] Pattern 19 的对比，工具成熟度差异很大：

| 框架 | 工具 | 备注 |
|---|---|---|
| LangGraph | LangSmith（traces + evals + datasets） | 最成熟：CI/CD-integrated eval + dataset 管理 + replay |
| AutoGen | 结构化 log（`INFO:autogen_core:` 系列） | 最原始：runtime 自动出 structured log，离线分析得自己拼 |
| CrewAI | `Task.callback` + crew-level outputs + telemetry hooks | 中等：callback hook 能挂，需要自己接 observability 后端 |
| Google ADK | Vertex AI Evaluation + ADK trace events | 平台化：integrated 到 GCP，trace 走 Vertex AI Eval |

**怎么选：**

- **LangSmith** 是目前最完整的 agent eval 平台：dataset 版本化、trace UI、LLM-judge 模板、CI integration、cost tracking 全套打包。代价是绑生态 + cloud + 付费。
- **AutoGen + 自建** 走 vanilla 路线：拿 structured log → 灌 Datadog / Honeycomb / Arize → 自己写 eval runner。灵活但工程量大。
- **CrewAI + callback** 适合简单团队：callback 里把 metric 推到任意后端。但缺 dataset 管理。
- **ADK + Vertex AI Eval** 适合已经在 GCP 的团队：trace 自动进 Vertex AI，eval 是 managed service。

**第三方平台对比（不限于框架自带）：**

- **LangSmith** — agent traces + evals + datasets，CI integration 最成熟
- **Arize Phoenix** — 开源 OTel-based observability，本地可跑
- **Weights & Biases Weave** — LLM-specific tracing + eval
- **Vertex AI Evaluation** — GCP 平台化
- **OpenAI Evals** — 框架无关，配置文件驱动
- **Helicone / LangFuse / Honeyhive** — 各有侧重

**底层共识：** 工具差异巨大，但抽象层一致——都需要 trace + dataset + verifier + CI gate 四件套。选型主要看是否绑生态、是否需要 self-host、是否需要付费。

## 坑

按 production 翻车频率排序：

1. **没 eval 就上线。** 最常见自残。改 prompt / 升级模型 / 加 tool 全凭感觉，结果上线掉性能、回滚、士气全无。**production agent 的第一个 sprint 就要建 eval baseline。**

2. **Eval 用 toy data。** "美国首都是哪里" 这种 case 测不出真正的失败模式。[A3] 反复强调要 "real-world uses and realistic data sources"。**eval set 必须从 production trace / 真实业务 case 中来。**

3. **Verifier 过严。** "Washington, D.C." vs "Washington DC" 算错——这种 verifier 教你的 agent 怎么模仿格式，不是怎么答对。**verifier 设计要宽容 valid alternative phrasings。**

4. **只看 accuracy 不看 cost / latency。** accuracy 涨 2pp，token 涨 3 倍——这是负优化。**所有维度（success / tool count / token / latency / error）一起追，做 multi-objective 判断。**

5. **Eval 自己 overfit。** 反复优化同一个 eval set，模型背答案。**必须留 held-out test set，eval 不能碰它。**

6. **LLM-judge 在专业领域失效。** [L1] 的 ChemCrow 案例就是警告——用通用 LLM 判化学领域的对错，judge 本身就不可靠。**专业领域要么用领域专家 verifier，要么用 fine-tuned judge，要么人工 spot-check。**

7. **只跑 offline eval 不做 live monitoring。** offline 永远跟不上 production 分布漂移。**两个一起做，live trace 定期回流 eval set。**

8. **trace 不可查询。** trace 只存原始 log，没法按 task / user / tool / error 切片——发现问题需要 grep 几个 G 的文件。**用专门的 trace store（LangSmith / Arize / 自建 OTel）。**

9. **只看 metric 不读 trace。** 这是 [A3] 反复强调的——dashboard 上看不出 "agent 在某种 case 下走偏了"，必须读 trace 全文。**每周强制读 N 条 trace。**

10. **不监控 omission。** A3 金句重申："What agents omit in their feedback and responses can often be more important than what they include." 跳过的 tool 调用、绕过的步骤、未表达的不确定性——这些不主动 instrument 就发现不了。**专门加 metric：expected_tools 命中率、agent 是否说了 "I don't know"、reasoning 长度异常。**

11. **HITL / Guardrail 触发不进 eval。** HITL 触发 + guardrail tripwire 都是改进信号但常常单独存在另一个 dashboard。**统一进 eval / monitoring pipeline。**

## 何时不该用

**一次性原型探索。** 周末 hackathon、概念验证——eval 框架是过度工程。但**一旦决定 production 化，eval 是 day-1 任务**，不要拖到上线后。

**纯研究 / 学术实验。** 跑一次 benchmark 出 paper 数字就完了，不需要 CI gate / live monitoring。但研究本身也要 held-out test set，否则结论可疑。

**完全确定性 workflow（不是 agent）。** 如果你的"agent"其实是个固定 pipeline（每次都跑相同步骤），传统软件测试就够了，不需要 agent eval 的复杂度。

**判断标准：** 只要 LLM 在系统里做了控制流决策（选 tool / 选 next step / 选 output 风格），就必须有 eval。"它是 LLM 驱动的"几乎等于"它必须被 eval"。

## 与其他模式关系

- **Tool Use（Ch.5）：** [A3] 整个 framework 就是 evaluation-driven tool refinement。eval 是 tool 设计迭代的引擎。
- **Reflection（Ch.4）：** reflection 的 critic 本质上是个 inference-time 的 LLM-judge——eval 里 LLM-judge 的经验（prompt 设计、阈值调校、bias 校正）直接搬过来用。
- **Exception Handling（Ch.12）：** production trace 里反复出现的 error 是 eval set 的金矿，回流后下次 regression 立刻可见。
- **HITL（Ch.13）：** HITL 决策是高质量标注数据，回流 eval set + 训练数据。HITL trigger 率本身是一个核心 monitoring metric。
- **Guardrails（Ch.18）：** guardrail 的 false negative 必须靠专门的 red-team eval set 测量。guardrail trigger rate 是 monitoring 维度。
- **Learning & Adaptation（Ch.9）：** training data 主要来自 production eval traces——HITL 决策、用户反馈、failure case 都是 preference signal。
- **Goal Setting & Monitoring（Ch.11）：** Goal 和 Eval 是同一件事的两面——goal 定义"成功是什么样"，eval 测量"成功了没有"。监控 goal 偏离触发 eval re-run。

---
