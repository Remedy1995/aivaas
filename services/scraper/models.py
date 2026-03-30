import enum
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, DateTime, Enum, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase

class Base(AsyncAttrs, DeclarativeBase):
    pass

class OutreachStatusEnum(str, enum.Enum):
    new = "new"
    contacted = "contacted"
    demo_done = "demo_done"
    client = "client"
    rejected = "rejected"

class ProspectBusiness(Base):
    __tablename__ = 'prospect_businesses'

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text('gen_random_uuid()'))
    place_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    website = Column(String, nullable=True)
    niche = Column(String, nullable=False)
    city = Column(String, nullable=False)
    missed_call_score = Column(Float, nullable=False)
    outreach_status = Column(Enum(OutreachStatusEnum, native_enum=False), nullable=False, default=OutreachStatusEnum.new)
    org_id = Column(String, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
