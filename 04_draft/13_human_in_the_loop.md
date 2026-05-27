# Ch.13 人工介入（Human-in-the-Loop）

## 定义

Human-in-the-Loop（HITL）指**在 agent 自主执行过程中，按预设 trigger 把控制权暂时移交给人，人做出决策后再交还**的机制。它既不是"凡事问人"（那叫人工流水线），也不是"出错才问人"（那叫报警系统）。HITL 是一组**有边界、有 trigger、有 SLA、有反馈闭环**的人机协作设计。

[O1] 给出最简洁的定义："Human intervention is a critical safeguard enabling you to improve an agent's real-world performance without compromising user experience." 关键词是 *without compromising user experience*——HITL 必须在保护用户体验的前提下做安全兜底，不是把延迟和成本都甩给用户承担。

[A1] 的角度类似但更短："Agents can then pause for human feedback at checkpoints or when encountering blockers." 同样强调"在指定 checkpoint pause"，不是连续打扰。

## 动机

HITL 在四个场景里是不可替代的：

**第一，agent 对自己拿不准。** confidence < 阈值、连续失败、卡在 repetitive loop（参见 Ch.12）——这时强行让 agent 继续大概率出错，让人决策成本更低。

**第二，动作不可逆 / 高金额 / 高敏感。** [O1] 列出的例子是 canceling orders、authorizing large refunds、making payments。这些动作错了无法回滚，agent 的可靠性再高也不等于绝对正确，人工 review 是合理的保险费。

**第三，监管或合规要求。** 医疗、金融、法律领域的最终决策法律上就必须由 licensed human 做出，agent 只能 assist，不能 finalize。

**第四，部署早期需要拿数据。** [O1] 这句话尤其重要："Especially important early in deployment, helping identify failures, uncover edge cases, and establish a robust evaluation cycle." 部署早期把 HITL 的阈值放宽——人多看几眼，把人的决策当 ground truth，反哺 eval set 和 prompt 迭代。这是从 demo 走到 production 的必经路径。

不做 HITL 的代价：要么用户被错误动作伤害，要么团队为了"绝对不出错"把 agent 锁死在低权限只读路径上，最终变成一个昂贵的搜索引擎。两种结果都不是 production-ready。

## 结构

### 两大 trigger（O1 框架）

[O1] 把 HITL 的触发条件压缩成两类，覆盖 90% 场景：

**Trigger 1：超过 failure threshold。**

> "Set limits on agent retries or actions. If the agent exceeds these limits (e.g., fails to understand customer intent after multiple attempts), escalate to human intervention." [O1]

可量化的失败阈值包括：

- retry 次数超过 N（参见 Ch.12 的 `max_retries`）
- repetitive loop detector 触发（参见 Ch.12 的 Reflexion 启发式）
- confidence score 低于阈值（LLM 输出 logprob、自己估的 confidence、或 LLM-as-judge 评分）
- max_steps 用完仍未达 exit condition

**Trigger 2：高危 action。**

> "Actions that are sensitive, irreversible, or have high stakes should trigger human oversight until confidence in the agent's reliability grows. Examples include canceling user orders, authorizing large refunds, or making payments." [O1]

判断标准（顺序就是优先级）：

1. **不可逆性。** 删数据、发邮件、扣款、注销账户——做了无法 undo。
2. **金额 / 影响范围。** 退 5 块钱可以自动，退 5000 必须审。range gated。
3. **法律 / 合规敏感。** 涉及 PII 修改、跨境数据、未成年人内容、医疗建议。
4. **公开可见性。** 发往公开渠道的内容（社交媒体、新闻稿、公开 commit）。

这两类 trigger 是**独立的**：低 confidence 但低风险（agent 帮你搜索一下、帮你 draft 一段文字）就让它继续；高风险但 high confidence 仍然要 HITL（agent 100% 确信要退 1 万块也得有人按 approve）。

### Tool risk ratings：把 trigger 编进 tool metadata

[O1] 推荐的实操做法：**给每个 tool 打 risk rating（low/medium/high），把 HITL 触发逻辑做成 tool 层面的 metadata**，而不是散落在 agent 的 if-else 里。

> "Assess the risk of each tool available to your agent by assigning a rating—low, medium, or high—based on factors like read-only vs. write access, reversibility, required account permissions, and financial impact." [O1]

打分维度（O1 原文）：
- read-only vs write access
- reversibility（可逆性）
- required account permissions（需要的权限层级）
- financial impact（金额影响）

**low：** read-only / 查询类 / 无副作用 → 直接执行
**medium：** 有副作用但可逆 / 低金额 / 内部影响 → 走 guardrail 校验，可以执行
**high：** 不可逆 / 高金额 / 外部影响 → **强制 HITL**，agent 不能自行执行

这种设计的好处是：增加新 tool 时只需要打 rating，不需要重写 agent 的判断逻辑。risk rating 也方便审计——你可以拉一个 "high 风险 tool 调用日志" 给合规看。

### 审批 UI 4 原则

HITL 失败的最常见原因不是 trigger 错，而是**审批 UI 太难用**。人一旦觉得审批是负担，就会习惯性点 approve，HITL 就只剩一层假安全。

设计审批 UI 必须满足：

**1. Pre-fill context — 一屏给齐人需要的信息。**
- agent 想做什么（action + 参数）
- 为什么想做（reasoning 链 / 触发的上下游 task）
- 风险等级 + 触发的 trigger（"high risk: send_email to external address"）
- 类似历史 case（这是第 N 次该用户的 refund 请求 / 该 agent 第 N 次卡在同类问题）

如果人需要切到 5 个 tab 才能理解 agent 在干什么，UI 就失败了。

**2. One-click approve / reject + 必填 reason on reject。**
- approve 一键完成
- reject 必须填理由（这是反馈循环的核心数据源，下文展开）
- middle path：可以 "edit before approve"（人改一下参数再放行）

**3. Batch similar reviews。**
- 同类待审任务能批量处理（10 个同质 refund 一次性 approve）
- 自动聚类：同 user / 同 tool / 同 reason
- 避免人重复看同一类 case

**4. SLA on response。**
- 每个待审任务有明确响应时限（5 分钟 / 1 小时 / 24 小时）
- 超时怎么办要预先定义：默认 reject？升级给经理？走 fallback？
- 没有 SLA 的 HITL 队列会无限堆积，最后变成"全部 approve"的橡皮图章

如果没法满足这 4 条，HITL 在 production 上是支撑不住的。

### Feedback loop：人工决策回流 training data

[O1] 的原话："Especially important early in deployment, helping identify failures, uncover edge cases, and establish a robust evaluation cycle." HITL 决策本身就是最高质量的标注数据。

回流路径：

1. **每个 HITL 决策（approve / reject / edit）+ 理由 → log table。**
2. **reject 数据 → 加入 eval set（这是 agent 不该做的事的负例）。**
3. **approve 数据 → 验证 agent 判断对了（正例）。**
4. **edit 数据最金贵** → "agent 想做 X，人改成 X'"，是直接的 preference signal。可以喂 fine-tuning、prompt few-shot、或 reflection 用的 episodic memory。
5. **HITL 通过率 trending up** → 可以考虑把对应 trigger 的阈值放宽 / 把对应 tool 从 high 降到 medium。

没有这个 feedback loop，HITL 就是个永远不会改进的安全栅栏，agent 永远在原地。

## 示例

outline 规范的 Python 示例，覆盖 RISK 字典 + with_hitl() 主流程：

```python
from dataclasses import dataclass
from typing import Any
import time

# Tool risk rating（O1 风格）
RISK = {
    # low: read-only / 无副作用
    "search_db": "low",
    "search_knowledge_base": "low",
    "get_user_profile": "low",
    
    # medium: 有副作用但可逆 / 低金额
    "create_draft": "medium",
    "schedule_meeting": "medium",
    
    # high: 不可逆 / 高金额 / 外部影响
    "send_email": "high",
    "issue_refund": "high",
    "cancel_order": "high",
    "delete_user_data": "high",
    "make_payment": "high",
}

@dataclass
class ToolCall:
    name: str
    args: dict

@dataclass
class HumanDecision:
    approved: bool
    reason: str | None = None
    edited_args: dict | None = None  # 人改过的参数

def request_human_approval(
    action: ToolCall,
    context: dict,
    timeout: str = "5min",
) -> HumanDecision:
    """把审批请求 enqueue 到 review queue，等人响应或超时
    
    实际实现里 context 应包含：
    - agent reasoning / 当前 task
    - 触发的 risk trigger
    - 类似历史 case
    - 影响范围预估
    """
    review_id = enqueue_review({
        "action": action,
        "context": context,
        "risk": RISK.get(action.name, "low"),
        "submitted_at": time.time(),
        "sla": timeout,
    })
    return await_decision(review_id, timeout=timeout)  # 实际可能是 webhook / poll


def log_for_training(action: ToolCall, decision: str, **kw):
    """所有 HITL 决策回流到 training data store"""
    eval_store.append({
        "action": action,
        "decision": decision,
        "timestamp": time.time(),
        **kw,
    })


def with_hitl(tool_call: ToolCall, current_state: dict) -> Any:
    """tool 调用统一外壳：high risk 走 HITL，否则直接执行"""
    risk = RISK.get(tool_call.name, "low")
    
    if risk == "high":
        decision = request_human_approval(
            action=tool_call,
            context=current_state,
            timeout="5min",
        )
        
        if decision.approved:
            # 用人改过的参数（如果有），否则用原参数
            args = decision.edited_args or tool_call.args
            log_for_training(
                tool_call,
                "approved_by_human",
                edited=bool(decision.edited_args),
            )
            return execute(ToolCall(tool_call.name, args))
        else:
            log_for_training(
                tool_call,
                "rejected_by_human",
                reason=decision.reason,
            )
            # 返回 AgentError 给 LLM 看，让它走 fallback / 改方案
            return AgentError(f"Human declined: {decision.reason}")
    
    # low / medium 直接执行（medium 可以加 guardrail 校验，这里略）
    return execute(tool_call)


# Trigger 1（failure threshold）也可以挂在外层 agent loop
def agent_loop_with_hitl(task, tools, max_retries=3):
    failure_count = 0
    repetitive_loop_count = 0
    
    while not task.done:
        try:
            next_call = llm.decide_next_action(task)
            result = with_hitl(next_call, current_state())
            failure_count = 0  # reset on success
        except Exception as e:
            failure_count += 1
            if failure_count >= max_retries:
                # Trigger 1: failure threshold
                escalate_to_human(
                    reason=f"failed {failure_count} times: {e}",
                    full_trace=task.history,
                )
                return
```

注意几个设计点：

- `request_human_approval` 是异步的：agent 把请求 enqueue，**不能阻塞整个 agent runtime**——一个 agent 等审批，别的 agent 还得继续干活。
- `edited_args` 字段允许 "edit before approve"——这是 production 里很高频的 case，agent 想 refund $100，人改成 $50 后 approve。
- `log_for_training` 把 decision、reason、是否 edit 全记下来。这是后面调阈值、迭代 prompt、做 fine-tune 的输入。
- failure threshold 是 agent loop 外层挂的，不是 tool 层挂的——两个 trigger 在代码里是两个层次的事情，混在一起就乱了。

## 框架对比

[D] Pattern 13 给出 4 个框架对 HITL 的支持，差异极大：

| 框架 | 原语 | 风格 |
|---|---|---|
| LangGraph | `interrupt()` + checkpointer 持久化 | 最通用：任意节点可 pause，state 持久化，从任意位置 resume |
| AutoGen | `HumanAgent` 作为对等 actor | 最对称：人就是另一个 agent，在 pub-sub topology 里和 AI agent 平起平坐 |
| CrewAI | `human_input=True`（Task 属性） | 最简单：task 上加一个 bool，框架自动 prompt user |
| Google ADK | `ApprovalTool` / `ApprovalToolAgent` | tool-driven：LLM 决定何时 call ApprovalTool，干净的关注点分离 |

**怎么选：**

- **LangGraph `interrupt()`** 是最完整的方案：可以 pause 任意节点、checkpointer 把 state 序列化、人响应后从同一位置 resume。适合 long-running、可能持续几天的工作流（比如审批要等 SLA 24h）。代价是要管 checkpointer 的存储。
- **AutoGen `HumanAgent`** 概念最优雅：人是一个 subscribe 自己 topic 的 agent，从 console / chat UI 读输入、publish 回去。这种"人是对等 actor"的模型在 multi-agent 场景里很自然，但纯人机协作场景比框架自带的 interrupt 重。
- **CrewAI `human_input=True`** 是最简陋的——一个布尔值，框架自动在 task 完成后 prompt CLI。production UI 你得自己接，但快速 prototype 时一行代码搞定。
- **ADK `ApprovalTool`** 把 HITL 转成 tool 调用问题：LLM 自己判断"这事得人 approve"，主动 call `ApprovalTool`。优点是 agent 配置很干净，缺点是依赖 LLM 准确判断风险——容易漏判 high-risk action（这就是为什么 risk rating 不应该交给 LLM 自己判，应该 hard-code 在 tool metadata 里）。

**底层共识：** 4 个框架都不约而同把 HITL 列为一等公民，但选型时关注 3 点：
1. 是否支持持久化（适应 long SLA）
2. 是否支持 batch（多个 review 聚合处理）
3. UI 是不是要自己写（多数都要）

## 坑

按 production 翻车频率排序：

1. **凡事问人 / Trigger 阈值太松。** confidence 阈值设 0.99，结果 80% 操作都要人 review，团队两周后就崩了。HITL 是兜底，不是常态。**正确做法是放宽阈值，让 trigger 命中率控制在 5-15%，剩下靠 guardrails + eval 兜。**

2. **Trigger 阈值太紧。** confidence 0.5 才报警，结果 agent 一堆 wrong-but-confident 输出蒙混过关。**配阈值要看 confidence calibration——LLM 的 confidence 通常都偏高，要校准过再用。**

3. **没 SLA。** 待审任务无限堆积，3 天后队列里 200 个等审，全 timeout 走默认行为（通常是 reject 或 fallback），最终用户根本不知道发生了啥。**SLA + timeout 默认行为必须预先设计。**

4. **人工决策不存 log。** approve / reject 看完就关掉浏览器，下次同样的 case 再来一遍。这是 HITL 反馈闭环最常断的环。**每一个 decision 都要 log，包括 reason。**

5. **没 batch UI。** 10 个同质 refund 要点 10 次 approve，人体验差到第三次就开始秒按。**自动聚类 + batch approve 是生产 HITL 的标配。**

6. **审批界面信息不全。** 只显示 "approve refund $100?"，人不知道用户是谁、为啥退、agent 怎么推理出来的——只能盲签。**pre-fill 必须做满，能少切 tab 就少切。**

7. **把 trigger 判断交给 LLM 自己。** "你判断这件事要不要人 approve" → LLM 在 high-stakes case 上会因为想"帮助用户"而漏判。**risk rating 必须是 hard-coded metadata，不能让 LLM 自己决定。**

8. **HITL 和 agent runtime 共享线程。** 一个等审任务阻塞掉整个 agent。**审批必须 async，最好是基于 event / webhook 的解耦设计。**

9. **HITL trigger 没记录在 eval set 里。** 同一类问题反复触发 HITL，没人关注。**HITL 触发率本身就是一个 eval 指标，要 trending。**

## 何时不该用

**完全自主任务，且用户明确接受全自动。** 例：用户开启"自动整理我的收件箱"，已经签字接受全自动行为，每次都问反而打扰。这种 case 用日志 + 事后 review 替代 HITL。

**纯探索 / 沙盒环境。** 学术研究、AB test 沙盒、内部 prototype——副作用都在沙盒内，加 HITL 是浪费。

**非常高频、低单次价值的操作。** 比如每秒钟分类 100 条 log——每个加 HITL 就破坏了价值，应该用 eval + monitoring 替代。

**当 HITL 通过率长期 > 99%。** 说明这个 trigger 没意义了，浪费人力。把这条规则降级、或换更精准的 trigger。

判断标准：**HITL 的存在是为了在"agent 自主出错的风险"和"人工流程的成本"之间找平衡**。两边失衡时，HITL 就该调整甚至撤掉。

## 与其他模式关系

- **Exception Handling（Ch.12）：** HITL 是异常处理的最终 escalation path。Trigger 1（failure threshold）本质上是 Ch.12 的异常处理结果触发了 HITL。两章一定要配合读。
- **Guardrails（Ch.18）：** Guardrails 是 HITL 的前置过滤——能用 classifier / rules 处理掉的就别问人。HITL 接住的是 guardrails 兜不住的灰色地带 + 业务高风险。tool safeguards（risk ratings）是两章的共享机制。
- **Goal Setting & Monitoring（Ch.11）：** Goal 里定义的 `escalation_on` 条件直接挂 HITL。监控发现 agent 偏离 goal，触发 HITL 重新对齐。
- **Learning & Adaptation（Ch.9）：** HITL 决策回流 training data，是最便宜的 preference signal 来源。CoH / DPO 这类需要 preference pair 的方法都能用 HITL log 喂。
- **Evaluation（Ch.19）：** HITL 数据进 eval set，让 offline eval 反映真实风险分布；HITL 触发率本身是一个核心 monitoring metric。
- **Multi-Agent（Ch.7）：** AutoGen 的 HumanAgent 模型让 HITL 自然融入 multi-agent 通信——人就是另一个 agent，handoff 同样的接口。

---
