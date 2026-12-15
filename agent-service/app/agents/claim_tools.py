from typing import Annotated

from fastapi.encoders import jsonable_encoder
from langchain.tools import ToolRuntime, tool
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.claims.repository import ClaimRepository
from .schemas import AgentContext

logger = get_logger(__name__)
POLICY_STATUS = {
    "pending": "待生效", "active": "有效", "expired": "已到期", "terminated": "已终止",
}
CLAIM_STATUS = {
    "submitted": "已提交", "reviewing": "审核中", "approved": "已审核通过",
    "rejected": "已拒赔", "paid": "已赔付",
}


def require_user(runtime: ToolRuntime[AgentContext]) -> int:
    context = runtime.context
    if not isinstance(context, AgentContext) or context.user_id <= 0:
        raise ValueError("查询个人记录需要有效的请求用户身份")
    return context.user_id


def encode_records(rows, limit: int, statuses: dict[str, str]) -> dict:
    records = []
    for row in rows[:limit]:
        record = dict(row)
        record["status_label"] = statuses.get(record["status"], record["status"])
        records.append(record)
    return jsonable_encoder({"records": records, "has_more": len(rows) > limit})


@tool
async def query_my_policies(
    runtime: ToolRuntime[AgentContext],
    policy_number: Annotated[str | None, Field(max_length=60)] = None,
    limit: Annotated[int, Field(ge=1, le=20)] = 10,
) -> dict:
    """查询当前用户保单及承保产品。保单号用于精确筛选，未提供时列出最近保单。"""
    user_id = require_user(runtime)
    try:
        async with AsyncSessionFactory() as session:
            rows = await ClaimRepository(session).policies(user_id, policy_number, limit)
    except SQLAlchemyError as error:
        logger.error("保单查询失败", error_type=type(error).__name__)
        return {"error": "query_failed", "message": "保单查询暂时不可用，请稍后重试。"}
    return encode_records(rows, limit, POLICY_STATUS)


@tool
async def query_my_claims(
    runtime: ToolRuntime[AgentContext],
    claim_number: Annotated[str | None, Field(max_length=60)] = None,
    policy_number: Annotated[str | None, Field(max_length=60)] = None,
    limit: Annotated[int, Field(ge=1, le=20)] = 10,
) -> dict:
    """查询当前用户理赔案件及最新状态。可按案件号或保单号精确筛选。金额为数据库记录金额。"""
    user_id = require_user(runtime)
    try:
        async with AsyncSessionFactory() as session:
            rows = await ClaimRepository(session).claims(
                user_id, claim_number, policy_number, limit,
            )
    except SQLAlchemyError as error:
        logger.error("理赔查询失败", error_type=type(error).__name__)
        return {"error": "query_failed", "message": "理赔进度查询暂时不可用，请稍后重试。"}
    return encode_records(rows, limit, CLAIM_STATUS)
