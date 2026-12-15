from typing import Annotated

from fastapi import HTTPException
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.tools import ToolRuntime, tool
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.logging import get_logger
from app.modules.orders import service
from .claim_tools import require_user
from .schemas import AgentContext
from .tools import query_candidate_products

logger = get_logger(__name__)


@tool
async def prepare_demo_purchase(
    product_id: Annotated[int, Field(ge=1)],
    runtime: ToolRuntime[AgentContext],
) -> dict:
    """为用户选择的产品生成演示报价与确认页面链接。用户需在页面明确确认后才会创建订单。"""
    user_id = require_user(runtime)
    try:
        return await service.create_quote(user_id, product_id)
    except HTTPException as error:
        return {"error": "quote_unavailable", "message": error.detail}
    except SQLAlchemyError:
        logger.error("演示报价查询失败")
        return {"error": "query_failed", "message": "演示报价暂时不可用，请稍后重试"}


@tool
async def query_my_demo_orders(
    runtime: ToolRuntime[AgentContext],
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
) -> dict:
    """查询当前用户已确认的演示订购及取消记录，支持跨会话记忆。查询我买过或订购过哪些保险时使用。"""
    user_id = require_user(runtime)
    try:
        return await service.list_orders(user_id, limit)
    except SQLAlchemyError:
        logger.error("演示订单查询失败")
        return {"error": "query_failed", "message": "订购记录暂时无法查询，请稍后重试"}


def build_purchase_workflow():
    model = init_chat_model(
        settings.llm.chat_model, api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )
    return create_agent(
        model=model, context_schema=AgentContext, checkpointer=True,
        tools=[query_candidate_products, prepare_demo_purchase, query_my_demo_orders],
        system_prompt="""
你负责安心保教学演示订购。用户选择产品后生成演示报价，提供工具返回的确认链接。
未选产品时先查询候选产品并请用户选择。禁止代替用户选择或确认订单。
展示产品名称、保险公司、演示参考金额、报价有效期，明确金额使用产品起步价，未按个人情况核保精算。
必须说明演示订购未支付、未承保，不产生正式保单，不索取银行卡、身份证或支付信息。
用 Markdown 链接展示 confirmation_url，标签为“查看演示报价并确认订购”。
用户在确认页面点击确认后才保存订单，生成报价不能描述为订购成功。
用户问“我买过什么”“记住我订购的保险”等，必须调用 query_my_demo_orders，使用数据库记录回答。
已取消订单单独说明，遇到 has_more 提示仅展示最近记录，并提供 /orders 订单列表链接。
用户要取消订单时查询记录，并提供 /orders 链接让用户在页面确认取消。
工具失败如实说明暂时无法查询，禁止把查询错误说成无记录。不得编造产品、价格或订单。
""".strip(),
    )
