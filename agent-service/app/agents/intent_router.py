import re
from typing import Literal

from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage, HumanMessage

from app.core.config import settings
from app.core.logging import get_logger
from .schemas import RouteResult
logger = get_logger(__name__)


SYSTEM_PROMPT = """
你是保险商城智能客服的意图识别节点，请判断用户消息应该交给哪个工作流。

intent只能从以下选项中选择：
- recommendation_plan：保险产品咨询、产品条款、保险推荐、方案管理和投保咨询
- claim：报案、理赔责任、理赔材料、理赔流程和理赔进度
- claim也负责用户已购保单、保单状态和承保信息查询
- human_handoff：投诉、高风险问题或用户明确要求人工服务
- chitchat：与保险业务无关的普通聊天
- fallback：无法判断用户意图
- service_help：询问系统能做什么、有哪些服务、如何使用
- purchase：明确订购产品、演示报价、订单查询、取消订单，以及询问自己曾订购或买过什么保险
结合最近用户和助手消息判断补充信息，编号、年龄、时间等简短回答应延续对应的业务。
产品购买、方案推荐和产品比较归recommendation_plan，用户已购保单与售后归claim。
""".strip()

class IntentRouter:

    def __init__(self):
        # 初始化模型
        model = init_chat_model(
            settings.llm.chat_model,
            api_key=settings.llm.api_key,
            extra_body = {"thinking": {"type": "disabled"}}
        )
        # 给模型绑定结构化输出，让模型按照要求输出路由结果
        self.route_model = model.with_structured_output(RouteResult).with_config({
            "tags": ["nostream"]
        })

    async def route(
        self,
        query: str, # 用户本轮的提问
        context: str    # 历史对话的上下文（上一轮的工作流名字、上一轮AI回复的消息）
    ) -> RouteResult | str:
        social_intent = match_social_intent(query)
        if social_intent:
            return response_by_social_intent(social_intent)
        business_intent = match_business_intent(query)
        if business_intent:
            return RouteResult(intent=business_intent, reason="明确业务关键词")
        try:
            result: RouteResult = await self.route_model.ainvoke([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=f"用户问题:{query}\n 历史上下文：{context}\n")
            ])
        except Exception:
            logger.exception("意图识别模型调用失败")
            raise

        logger.info(f"意图识别完成，intent:{result.intent}, reason:{result.reason}")
        return result


# 基于规则的识别是否为寒暄

# 寒暄类型枚举
SocialIntent = Literal["greeting", "thanks", "goodbye"]
# 寒暄的匹配规则
SOCIAL_PATTERNS = {
    "greeting": (
        r"(你|您)?好(呀|啊|哦)?",
        r"嗨",
        r"哈喽",
        r"hello",
        r"hi",
        r"在吗",
    ),
    "thanks": (
        r"谢谢(你|您)?",
        r"多谢(你|您)?",
        r"感谢(你|您)?",
        r"辛苦了",
    ),
    "goodbye": (
        r"再见",
        r"拜拜",
        r"先这样",
        r"没事了",
    ),
}
# 寒暄的固定回复
SOCIAL_RESPONSES = {
    "greeting": "您好，我是您的保险顾问，可以帮您咨询产品、推荐方案或办理理赔。",
    "thanks": "不客气，后续有保险问题可以随时问我。",
    "goodbye": "好的，后续需要帮助时随时联系我。",
}

def normalize_message(message: str) -> str:
    """格式化消息，去掉无效字符"""

    return re.sub(r"[\s，。！？、,.!?~～]", "", message).lower()


def match_social_intent(message: str) -> SocialIntent | None:
    """基于规则匹配的路由"""

    normalized = normalize_message(message)
    for intent, patterns in SOCIAL_PATTERNS.items():
        if any(re.fullmatch(pattern, normalized) for pattern in patterns):
            return intent
    return None

def response_by_social_intent(intent: SocialIntent):
    """根据规则识别出的意图返回固定回复"""

    return SOCIAL_RESPONSES.get(intent)


def match_business_intent(message: str):
    """明确业务优先匹配，短补充消息交给模型结合上下文判断。"""
    normalized = normalize_message(message)
    if any(word in normalized for word in ("转人工", "人工客服", "真人客服", "投诉")):
        return "human_handoff"
    if any(word in normalized for word in (
        "订购", "订单", "买过", "买了什么", "买了哪些", "购买记录", "我要购买", "投保这款",
    )):
        return "purchase"
    if any(word in normalized for word in (
        "理赔", "报案", "赔付", "拒赔", "保单", "出险",
    )):
        return "claim"
    if any(word in normalized for word in (
        "买保险", "推荐保险", "保险推荐", "保险方案", "你们有什么保险",
    )):
        return "recommendation_plan"
    if any(word in normalized for word in ("你能做什么", "有哪些服务", "使用帮助")):
        return "service_help"
    return None



# 创建好对象，方便对方使用
router = IntentRouter()
