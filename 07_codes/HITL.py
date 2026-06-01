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