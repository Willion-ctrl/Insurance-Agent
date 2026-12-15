from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.modules.auth.dependencies import get_current_user_id
from . import service

router = APIRouter(prefix="/api/v1/demo-orders", tags=["教学演示订购"])
CurrentUser = Annotated[int, Depends(get_current_user_id)]


class QuoteRequest(BaseModel):
    product_id: int = Field(ge=1)


class ConfirmRequest(BaseModel):
    quote_id: UUID


@router.post("/quotes", status_code=201)
async def create_quote(body: QuoteRequest, user_id: CurrentUser):
    return await service.create_quote(user_id, body.product_id)


@router.get("/quotes/{quote_id}")
async def get_quote(quote_id: UUID, user_id: CurrentUser):
    return await service.get_quote(user_id, quote_id)


@router.post("", status_code=201)
async def confirm_order(body: ConfirmRequest, user_id: CurrentUser):
    return await service.confirm_order(user_id, body.quote_id)


@router.get("")
async def list_orders(user_id: CurrentUser, limit: int = Query(default=20, ge=1, le=100)):
    return await service.list_orders(user_id, limit)


@router.get("/{order_id}")
async def get_order(order_id: UUID, user_id: CurrentUser):
    return await service.get_order(user_id, order_id)


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: UUID, user_id: CurrentUser):
    return await service.cancel_order(user_id, order_id)
