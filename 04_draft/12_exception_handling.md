# Ch.12 异常处理（Exception Handling and Recovery）

## 定义

异常处理指 agent 在执行过程中**检测失败、判别失败类型、并触发对应恢复路径**的整套机制。失败既包括传统软件意义上的 tool 报错、API 超时、网络抖动，也包括 LLM 特有的失败：output unparseable、tool 选错、参数幻觉、陷入 repetitive loop、原地打转毫无 progress。

判别失败类型后，agent 要走的恢复路径有四档：retry（重试）、fallback（降级或换条路）、rollback to checkpoint（回到上一个稳定状态重来）、escalate to human（升级人工）。哪一档都比"silent fail 然后继续编"强。

跨厂商共识：[P1] 把它说得最直白——"Agentic systems must incorporate robust error logging, exception handling, and retry mechanisms, allowing the system (or the underlying LLM) a chance to self-correct"。[A1] 把"recover from errors"列为 production agent 的核心能力之一。

四大支柱：**失败分类 + Idempotency + State Checkpoints + Escalation Path**。下文逐一展开。

## 动机

agent 失败比传统软件失败要难处理，原因有三：

**第一，失败被 LLM 放大成 compounding error。** 一次 tool call 失败，LLM 看不懂 stack trace，下一步可能换个错误参数再调，或者干脆编造一个 tool name，错误像滚雪球。[A3] 指出"prompt-engineer your error responses to clearly communicate specific and actionable improvements, rather than opaque error codes or tracebacks"——错误信息本身是 agent-computer interface（ACI）的一部分，给人看的 stack trace 给 LLM 看就是噪声。

**第二，失败模式比传统软件多一档：LLM-internal failure。** 传统软件 fail 一般是 IO/逻辑层面；agent 还会"看起来在执行实际上原地打转"。[L1] 在描述 Reflexion 时说："Hallucination is defined as encountering a sequence of consecutive identical actions that lead to the same observation in the environment." 这种 silent failure 没有 exception 抛出，只能靠 heuristic 检测。

**第三，失败的代价不对称。** [O1] 把"exceeding failure thresholds"明确列为触发 human handoff 的两大 trigger 之一。一个 refund 错发就是真金白银，一个 email 误发就是 reputational damage。fatal 类失败不能 retry，必须 escalate。

不做异常处理的 agent，在 demo 阶段能跑，进 production 一周就会出事。这不是预测，是 [P1]、[A1]、[O1] 三家文档不约而同的告诫。

## 结构

### 失败分类：transient/fatal × known/unknown 四象限

每一次失败先落到下表的某一格，再决定恢复策略：

| | Transient（暂时性） | Fatal（致命性） |
|---|---|---|
| **Known**（已知失败模式） | retry + exponential backoff | fallback（降级路径 / 换 tool / 用 cached 结果） |
| **Unknown**（未知失败模式） | observe + retry once（拿 trace 上报） | escalate to human（带完整 context） |

**Transient × Known 的典型例子：** HTTP 503、rate limit 429、socket timeout。这些是网络/服务端瞬时抖动，retry 一两次大概率自愈。但 retry 必须带 exponential backoff，否则你的 retry 流量就是 DDoS 自家服务的攻击源。

**Fatal × Known 的典型例子：** HTTP 4xx（参数非法、权限不足）、business rule violation（余额不足拒绝转账）、tool 输入 schema validation 失败。这类失败 retry 一万次结果都一样。要走 fallback：换个 tool、换个参数、或者 graceful degradation 告诉用户"这件事我办不到，但我可以做 X"。

**Transient × Unknown 的典型例子：** 一个 tool 偶发返回了一个奇怪的 payload，第二次又正常。observe + retry once 即可——retry 一次给系统一次机会自愈，同时把异常 trace 上报让人去查根因。

**Fatal × Unknown 是最危险的一格。** 这种失败你不知道为啥失败，重试也不知道会不会变好。**唯一安全的反应是 escalate，带上完整 trace，让人处理。** 千万不要让 agent 自己想办法继续。

### 失败模式检测：四种典型 signal

光有分类还不够，要能"检测到"失败：

1. **Tool call 报错。** 最容易处理的一档，IO 层抛 exception，wrap 成 `TransientError`/`FatalError`。
2. **LLM output unparseable。** 期望 structured output（JSON / function call），实际拿到 free-form 文本。这类失败先尝试 reparse（剥 markdown 代码块、修复 trailing comma），再尝试一次 retry with stricter prompt，仍失败就 fatal。
3. **Repetitive loop。** [L1/Reflexion] 的核心 heuristic：**consecutive identical actions that lead to the same observation**。连续 N 步动作和观测都一样，agent 卡死了。
4. **Inefficient planning（progress stall）。** 步数 > 阈值但没有可观测的状态变化。比 repetitive loop 更宽松一档——动作可能不同，但目标毫无推进。

[L1] 强调 Reflexion 的贡献在于这两个 heuristic 是用代码可检测的：consecutive identical actions 用 hash 就能比；inefficient planning 需要定义"什么算 progress"（比如 task graph 上的 node 状态变化）。

### Recovery 策略：四层渐进

恢复策略按代价从低到高排：

1. **Retry with backoff** — 应对 Transient × Known。`wait(2 ** attempt)` + jitter 防 thundering herd。
2. **Fallback** — 应对 Fatal × Known。预先定义"如果 tool X 失败，用 tool Y / cached 结果 / 简化回答"。
3. **Rollback to checkpoint** — 进入一个未知状态时回退到最近的 known-good state。要求 agent 在关键步骤（commit transaction 前、外部副作用前）建 checkpoint。
4. **Escalate to human** — 触发 HITL（Ch.13），把完整 trace + 当前 state + 失败原因打包给人。这是最后一道防线，不是最常用的——但必须有。

### Error message design：A3 的"helpful error" 原则

[A3] 单独把"helpful error responses"列出来：错误信息是给 LLM 读的，要按 LLM 能消化的方式写。

差的错误信息（典型 stack trace）：
```text
TypeError: list indices must be integers or slices, not str
  File "tools.py", line 47, in get_user
    return users[user_id]
```

LLM 看到这个 traceback，下一步可能换个错误参数再调一次，因为它根本不知道**自己应该做什么**。

好的错误信息（A3 风格）：
```text
get_user expects user_id to be an integer (e.g. 12345), 
but received string "jane". 
If you have a username, call search_user(name="jane") first 
to resolve it to a user_id, then retry get_user(user_id=...).
```

差别不在英语好不好，差别在**告诉 LLM 下一步具体怎么做**。这是 ACI 原则在错误处理层的应用——你的错误信息也是一个 prompt，写好它能省一轮 retry。

### Idempotency：retry 安全的前提

retry 之所以能用，是因为同一动作执行两次效果等同于执行一次。如果一个 tool 不是 idempotent 的（比如 `send_email` / `charge_card`），retry 就会引发二次扣款、重复发邮件。

**实操做法：**

- 写 tool 时强制要求 caller 传 `idempotency_key`（UUID），server 端用这个 key 去重。
- 不能在 server 端去重的，把 retry 决策推到调用方明确确认。
- 用"先 reserve 后 commit"的两阶段模式（数据库 transaction、消息队列的 exactly-once 语义）。

没有 idempotency 设计就上 retry，是 production agent 最容易翻车的地方。

## 示例

下面是 outline 规范的 Python 示例，覆盖 with_recovery() 主流程 + detect_repetitive_loop() 启发式：

```python
import time
from dataclasses import dataclass
from typing import Callable, Any

class AgentError(Exception): pass
class TransientError(AgentError): pass
class FatalError(AgentError): pass
class MaxRetriesExceeded(FatalError): pass

@dataclass
class Checkpoint:
    state: dict
    step: int

def with_recovery(
    action: Callable[[], Any],
    max_retries: int = 3,
    checkpoint: Checkpoint | None = None,
) -> Any:
    """统一异常处理外壳：retry → rollback → escalate"""
    for attempt in range(max_retries):
        try:
            return action()
        except TransientError as e:
            wait = (2 ** attempt) + jitter()  # exponential backoff + jitter
            log.warning(f"transient error attempt={attempt} err={e} wait={wait}s")
            time.sleep(wait)
            continue
        except FatalError as e:
            log.error(f"fatal error err={e}")
            if checkpoint:
                rollback(checkpoint)
            return escalate_to_human(e, checkpoint=checkpoint)
    return escalate_to_human(MaxRetriesExceeded(), checkpoint=checkpoint)


def detect_repetitive_loop(history: list[dict], window: int = 3) -> bool:
    """Reflexion-style 检测：window 大小内动作完全重复
    
    history 元素形如 {"action": "...", "observation": "..."}
    """
    if len(history) < window * 2:
        return False
    recent = history[-window * 2:]
    first_half = recent[:window]
    second_half = recent[window:]
    return first_half == second_half  # 完全重复 = 卡死


def detect_progress_stall(
    history: list[dict],
    progress_fn: Callable[[dict], int],
    window: int = 5,
) -> bool:
    """progress_fn 返回一个单调指标（比如 task graph 上完成的 node 数）
    window 步内指标无增长 → 视为 stall
    """
    if len(history) < window:
        return False
    recent_progress = [progress_fn(h) for h in history[-window:]]
    return max(recent_progress) - min(recent_progress) == 0


# agent loop 中集成
def agent_loop(task, tools, max_steps=20):
    history = []
    checkpoint = Checkpoint(state=initial_state(), step=0)
    
    for step in range(max_steps):
        # heuristic 检测
        if detect_repetitive_loop(history):
            raise FatalError("repetitive loop detected; agent stuck")
        if detect_progress_stall(history, progress_fn=count_completed_nodes):
            raise FatalError("no progress for 5 steps; replanning required")
        
        # 单步执行包在 with_recovery 里
        next_action = with_recovery(
            lambda: llm.decide_next_action(task, history),
            max_retries=2,
        )
        
        result = with_recovery(
            lambda: tools[next_action.tool].invoke(next_action.args),
            max_retries=3,
            checkpoint=checkpoint,
        )
        
        history.append({"action": next_action, "observation": result})
        
        # 关键节点（commit、external side effect 前）建 checkpoint
        if next_action.is_commit_boundary():
            checkpoint = Checkpoint(state=current_state(), step=step)
```

几个细节：

- `with_recovery` 是统一外壳，agent loop 里所有可能失败的调用都包一层。**不要在 agent loop 里写散落的 try/except**——分类规则必须集中，否则错误处理策略会漂移。
- `detect_repetitive_loop` 用整段 history 完全相等做判定，是最保守的一档。实际生产可以放宽到"动作相同、observation 类似"，用 embedding cosine 或 fingerprint hash 比较。
- `checkpoint` 不是每步都建，只在"commit boundary"建——既要省存储，也要保证回退到一个语义稳定的位置。
- `escalate_to_human` 必须带 checkpoint，让接手的人能看到上下文，否则 escalation 就成"我也不知道发生了啥，你看着办"。

## 框架对比

[D] 给出 4 个框架的内建支持差别显著（Pattern 12）：

| 框架 | 内建原语 | 风格 |
|---|---|---|
| LangGraph | `ToolNode` built-in error handling + 条件边路由 | 最显式：tool 错误自动 wrap，conditional edge 路由到 error-recovery 节点 |
| AutoGen | `cancellation_token` + `FunctionExecutionResult(is_error=True)` | 错误作为消息类型，runtime 继续 forward 给其他 handler |
| CrewAI | 无 first-class 原语 | 走 `Task.guardrail` 或 hierarchical manager 的 re-delegate |
| Google ADK | `escalate=True` signal | 配合 LoopAgent 可中断循环；fatal 走 HITL |

**翻译指南：**

- LangGraph 是最适合"严格异常处理流程"的：`ToolNode` 默认 wrap tool 错误成可路由的状态，配合 `add_conditional_edges` 你能画出"if tool_error then go to recovery_node"的图，可视化也好做。
- AutoGen 风格更"unix"：错误是另一种 message，runtime 不会因为某个 handler 抛错就停整个 system；你要自己在 reviewer agent 里判断"is_error 出现 N 次了，要不要 escalate"。
- CrewAI 没有 dedicated 异常处理原语，强行做就靠 `Task.guardrail`（output 校验）+ 重新 delegate；适合简单 task 链，复杂 recovery 流就费劲。
- ADK 的 `escalate=True` 是个清爽的信号——agent 自己判断"超出能力"，主动 raise 这个 signal，runtime 把控制权交给上层（通常是 HITL）。

**底层共识：** 不管哪个框架，agent loop 必须有一个外层的 "supervisor"（无论叫 cancellation_token 还是 escalate signal）能感知到失败、做出全局决策。框架只是提供了不同语法糖。

## 坑

按 production 翻车频率排序：

1. **没分类就猛 retry。** 看到 exception 就 retry——把 4xx 当 5xx 处理，结果对 server 持续打 invalid request；把 fatal error 当 transient，结果用户的钱被扣了 5 次。**写 retry 之前先 classify。**

2. **Retry 不带 backoff / 不带 jitter。** 一万个 agent 实例同时 retry，rate limiter 直接打爆。基础公式：`sleep(min(cap, base * 2**attempt + random()))`。

3. **没 idempotency 设计直接 retry 副作用 tool。** `send_email` retry 一次发两封；`charge_card` retry 扣双倍。要么 tool 自己实现 idempotency_key，要么这类 tool 默认 `max_retries=1` + 失败直接 escalate。

4. **Loop detector 没设。** agent 卡死在同一个 tool call 上，token 烧光、用户等到天荒地老才超时。**至少要有 max_steps + repetitive loop 双重保险。**

5. **Error message 是 raw stack trace。** [A3] 反复强调：你给 LLM 看 traceback，下一步它大概率乱编。错误信息要写成"actionable next step"，告诉 LLM **下一步具体应该怎么做**。

6. **Escalate 不带 context。** 升级给人，人看到的是 `Error: AgentError`——根本没法处理。escalation payload 必须包括：当前 task、history、failed action、失败原因、partial state。

7. **Checkpoint 太密 / 太疏。** 每步都 checkpoint，存储和性能炸；只在结束才 checkpoint，回退等于重来。Checkpoint 的语义边界是"外部副作用前 + 关键 milestone"。

8. **Recovery 之后不记录 failure trace。** failure 是改进 prompt / tool description 的金矿。[A3] 整套方法论里 evaluation 数据多半来自 production failure。

## 何时不该用

**"真的不能失败"的关键路径不要让 agent 触碰。** 例：账务的最终扣款、医疗诊断的最终下单、法律文书的最终签发。这些应该走 deterministic pipeline，agent 最多做 draft / pre-check，最终 commit 由确定性系统执行 + 人工审核。**异常处理是"让失败可恢复"，不是"让失败不发生"。**

**纯探索性沙盒任务可以放松。** 学术 demo、研究 prototype、内部探索工具——失败成本接近 0，加重 exception 框架反而拖累迭代。max_steps 限制 + 失败时 print trace 就够了。

**单次原型 / 一次性脚本不需要。** 你写个 jupyter notebook 调通一次就丢掉的代码，加 with_recovery 包装是过度工程。

判断标准：**如果一次失败的代价 > 实现异常处理的代价**，就要做。production 几乎永远满足这个条件。

## 与其他模式关系

- **Planning（Ch.6）：** fatal error 触发 replan。一个高质量 planner 能接受"上一步失败了，剩下的步骤要重新规划"。[L1] 把"LLMs struggle to adjust plans when faced with unexpected errors"列为开放挑战——异常处理只能做到检测失败和走 fallback，让 plan 真正适应失败是 planner 的工作。
- **HITL（Ch.13）：** escalation path 的终点就是 HITL。异常处理负责"什么时候 escalate"，HITL 负责"escalate 之后怎么人机协作"。
- **Reflection（Ch.4）：** Reflexion 的核心其实是 reflection + exception handling 的组合——detect failure + 写到 episodic memory + 下次 trial 看历史避免再犯。
- **Evaluation（Ch.19）：** 离线 eval 是发现 failure mode 的主要手段。production trace 里反复出现的同一类 error，回流到 eval set，再驱动 prompt / tool description 的修正。这是 [A3] 强调的 evaluation-driven loop。
- **Tool Use（Ch.5）：** tool 的 error response 设计（A3 风格）是异常处理体验的一半。tool 写得糟，再好的 retry 框架也救不回来。
- **Memory（Ch.8）：** failure trace 应当进入 episodic memory，让 agent 后续遇到类似情境时"想起来上次怎么挂的"，避开同一个坑。

---
