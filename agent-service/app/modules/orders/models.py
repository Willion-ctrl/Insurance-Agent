from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, JSON, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin

json_type = JSON().with_variant(JSONB(), "postgresql")


class PremiumQuote(Base, CreateAtMixin):
    __tablename__ = "premium_quotes"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    product_id: Mapped[int] = mapped_column(BigInteger)
    request_params: Mapped[dict] = mapped_column(json_type)
    result: Mapped[dict] = mapped_column(json_type)
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    pricing_mode: Mapped[str] = mapped_column(String(30))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Order(Base, CreateAtMixin, UpdateAtMixin):
    __tablename__ = "orders"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    thread_id: Mapped[UUID | None]
    order_number: Mapped[str] = mapped_column(String(40), unique=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True)
    items: Mapped[list] = mapped_column(json_type)
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    recommendation_snapshot: Mapped[dict] = mapped_column(json_type)
    status: Mapped[str] = mapped_column(String(30))
