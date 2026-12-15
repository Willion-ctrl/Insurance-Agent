from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.infra.database import AsyncSessionFactory, engine
from app.modules.product.models import Product
from .models import Order, PremiumQuote

DEMO_NOTICE = "教学演示订购，未支付、未承保，不产生正式保单。金额为产品起步价，仅用于演示。"


async def init_orders() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync: Order.metadata.create_all(
                sync, tables=[PremiumQuote.__table__, Order.__table__], checkfirst=True,
            )
        )


def quote_response(quote: PremiumQuote) -> dict:
    return {
        "id": str(quote.id), **quote.result,
        "expires_at": quote.expires_at.isoformat(),
        "confirmation_url": f"/apply?quote_id={quote.id}",
    }


def order_response(order: Order) -> dict:
    return {
        "id": str(order.id), "order_number": order.order_number,
        "items": order.items, "total_premium": str(order.total_premium),
        "status": order.status,
        "status_label": "已取消" if order.status == "cancelled" else "已记录演示订购",
        "demo": True, "paid": False, "insured": False, "notice": DEMO_NOTICE,
        "created_at": order.created_at.isoformat(), "updated_at": order.updated_at.isoformat(),
    }


async def create_quote(user_id: int, product_id: int) -> dict:
    async with AsyncSessionFactory() as session, session.begin():
        product = await session.scalar(select(Product).where(
            Product.id == product_id, Product.status == "active",
        ))
        if product is None:
            raise HTTPException(404, "产品不存在或已下架")
        if product.min_premium is None or product.min_premium < 0:
            raise HTTPException(409, "产品暂无可用的演示参考价格")
        quote = PremiumQuote(
            id=uuid4(), user_id=user_id, product_id=product.id,
            request_params={"demo": True},
            result={
                "product_id": product.id, "product_name": product.name,
                "insurer": product.insurer, "total_premium": str(product.min_premium),
                "demo": True, "notice": DEMO_NOTICE,
            },
            total_premium=product.min_premium, pricing_mode="demo_formula",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        session.add(quote)
        await session.flush()
        return quote_response(quote)


async def get_quote(user_id: int, quote_id: UUID) -> dict:
    async with AsyncSessionFactory() as session:
        quote = await session.scalar(select(PremiumQuote).where(
            PremiumQuote.id == quote_id, PremiumQuote.user_id == user_id,
            PremiumQuote.request_params["demo"].as_boolean().is_(True),
        ))
        if quote is None:
            raise HTTPException(404, "演示报价不存在")
        return quote_response(quote)


async def confirm_order(user_id: int, quote_id: UUID) -> dict:
    async with AsyncSessionFactory() as session, session.begin():
        # 报价行锁与订单唯一键共同保证并发确认和请求重试的一致性。
        quote = await session.scalar(select(PremiumQuote).where(
            PremiumQuote.id == quote_id, PremiumQuote.user_id == user_id,
            PremiumQuote.request_params["demo"].as_boolean().is_(True),
        ).with_for_update())
        if quote is None:
            raise HTTPException(404, "演示报价不存在")
        key = f"demo:{user_id}:{quote_id}"
        existing = await session.scalar(select(Order).where(Order.idempotency_key == key))
        if existing is not None:
            return order_response(existing)
        expires_at = quote.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            raise HTTPException(409, "演示报价已过期，请重新获取")
        product = await session.scalar(select(Product).where(
            Product.id == quote.product_id, Product.status == "active",
        ))
        if product is None:
            raise HTTPException(409, "产品已下架，请重新选择")
        order = Order(
            id=uuid4(), user_id=user_id, thread_id=None,
            order_number="DEMO" + uuid4().hex,
            idempotency_key=key, items=[quote.result],
            total_premium=quote.total_premium,
            recommendation_snapshot={"demo": True, "quote_id": str(quote.id)},
            status="pending_payment",
        )
        session.add(order)
        await session.flush()
        return order_response(order)


async def list_orders(user_id: int, limit: int = 20) -> dict:
    async with AsyncSessionFactory() as session:
        rows = await session.scalars(select(Order).where(
            Order.user_id == user_id,
            Order.recommendation_snapshot["demo"].as_boolean().is_(True),
        ).order_by(Order.created_at.desc(), Order.id).limit(limit + 1))
        orders = rows.all()
        return {
            "orders": [order_response(order) for order in orders[:limit]],
            "has_more": len(orders) > limit,
        }


async def get_order(user_id: int, order_id: UUID) -> dict:
    async with AsyncSessionFactory() as session:
        order = await session.scalar(select(Order).where(
            Order.id == order_id, Order.user_id == user_id,
            Order.recommendation_snapshot["demo"].as_boolean().is_(True),
        ))
        if order is None:
            raise HTTPException(404, "演示订单不存在")
        return order_response(order)


async def cancel_order(user_id: int, order_id: UUID) -> dict:
    async with AsyncSessionFactory() as session, session.begin():
        order = await session.scalar(select(Order).where(
            Order.id == order_id, Order.user_id == user_id,
            Order.recommendation_snapshot["demo"].as_boolean().is_(True),
        ).with_for_update())
        if order is None:
            raise HTTPException(404, "演示订单不存在")
        if order.status not in ("pending_payment", "cancelled"):
            raise HTTPException(409, "当前订单状态无法取消")
        order.status = "cancelled"
        await session.flush()
        await session.refresh(order)
        return order_response(order)
