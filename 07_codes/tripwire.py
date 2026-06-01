import anyio
from dataclasses import dataclass

class TripwireException(Exception):
    """guardrail 触发的中断信号"""
    def __init__(self, guardrail_name: str, reason: str):
        self.guardrail_name = guardrail_name
        self.reason = reason

# 各类 guardrail 的统一接口
class Guardrail:
    name: str
    async def check(self, payload) -> bool:
        """return True if pass, False if violation"""
        raise NotImplementedError

class SafetyClassifier(Guardrail):
    name = "safety"
    def __init__(self, threshold=0.95):
        self.threshold = threshold
    async def check(self, payload):
        score = await classify_safe(payload)  # 调 fine-tuned model
        return score >= self.threshold

class PIIFilter(Guardrail):
    name = "pii"
    async def check(self, payload):
        return not contains_pii(payload)  # regex + NER

class ModerationCheck(Guardrail):
    name = "moderation"
    async def check(self, payload):
        return not await moderation_api(payload)

class OutputValidator(Guardrail):
    name = "schema"
    def __init__(self, schema):
        self.schema = schema
    async def check(self, payload):
        return validate(payload, self.schema)


GUARDRAILS = [
    SafetyClassifier(threshold=0.95),
    PIIFilter(),
    ModerationCheck(),
    OutputValidator(schema=ResponseSchema),
]


async def guardrailed_call(user_input: str, agent) -> str:
    """optimistic execution + tripwire 主流程"""
    result_container = {"value": None}
    
    async def primary():
        # primary agent 跑主任务
        result_container["value"] = await agent.run(user_input)
    
    async def gate(g: Guardrail):
        # guardrail 并发检查
        passed = await g.check(user_input)
        if not passed:
            raise TripwireException(g.name, f"{g.name} guardrail tripped")
    
    try:
        async with anyio.create_task_group() as tg:
            tg.start_soon(primary)
            for g in GUARDRAILS:
                tg.start_soon(gate, g)
        return result_container["value"]
    
    except TripwireException as e:
        # guardrail 触发 → cancel primary、返回 fallback
        log_violation(user_input, e.guardrail_name, e.reason)
        return fallback_response(reason=e.guardrail_name)


# Output 层 guardrail：在 result 出门前再过一道
async def guardrailed_response(user_input, agent):
    result = await guardrailed_call(user_input, agent)
    
    # output-side guardrails（PII、品牌一致性、schema）
    for g in OUTPUT_GUARDRAILS:
        if not await g.check(result):
            log_violation(result, g.name, "output blocked")
            return fallback_response(reason=f"output_{g.name}")
    
    return result