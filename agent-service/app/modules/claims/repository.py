from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from .models import Claim, Policy


class ClaimRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def policies(self, user_id: int, policy_number: str | None, limit: int):
        query = (
            select(
                Policy.id, Policy.policy_number, Policy.product_id,
                Product.name.label("product_name"), Product.insurer,
                Policy.status, Policy.effective_at, Policy.expires_at,
            )
            .outerjoin(Product, Product.id == Policy.product_id)
            .where(Policy.user_id == user_id)
        )
        if policy_number:
            query = query.where(Policy.policy_number == policy_number)
        result = await self.session.execute(
            query.order_by(Policy.effective_at.desc(), Policy.id).limit(limit + 1)
        )
        return result.mappings().all()

    async def claims(
        self, user_id: int, claim_number: str | None,
        policy_number: str | None, limit: int,
    ):
        query = (
            select(
                Claim.id, Claim.claim_number, Claim.policy_id, Claim.product_id,
                Product.name.label("product_name"), Policy.policy_number,
                Claim.claim_type, Claim.amount, Claim.description, Claim.status,
                Claim.submitted_at, Claim.updated_at,
            )
            .outerjoin(Policy, and_(
                Policy.id == Claim.policy_id, Policy.user_id == user_id,
            ))
            .outerjoin(Product, Product.id == Claim.product_id)
            .where(Claim.user_id == user_id)
        )
        if claim_number:
            query = query.where(Claim.claim_number == claim_number)
        if policy_number:
            query = query.where(Policy.policy_number == policy_number)
        result = await self.session.execute(
            query.order_by(Claim.updated_at.desc(), Claim.id).limit(limit + 1)
        )
        return result.mappings().all()
