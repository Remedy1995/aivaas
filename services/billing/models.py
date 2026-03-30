import enum
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Enum, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase

class Base(AsyncAttrs, DeclarativeBase):
    pass

class PlanEnum(str, enum.Enum):
    starter = "starter"
    growth = "growth"
    agency = "agency"

class StatusEnum(str, enum.Enum):
    trialing = "trialing"
    active = "active"
    past_due = "past_due"
    canceled = "canceled"

class Organization(Base):
    __tablename__ = 'organizations'

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text('gen_random_uuid()'))
    org_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    stripe_customer_id = Column(String, nullable=True)
    subscription_id = Column(String, nullable=True)
    plan = Column(Enum(PlanEnum, native_enum=False), nullable=False)
    status = Column(Enum(StatusEnum, native_enum=False), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
