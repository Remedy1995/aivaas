import enum
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, DateTime, Enum, text, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase

class Base(AsyncAttrs, DeclarativeBase):
    pass

class UrgencyEnum(str, enum.Enum):
    emergency = "emergency"
    same_day = "same_day"
    flexible = "flexible"

class LeadStatusEnum(str, enum.Enum):
    new = "new"
    contacted = "contacted"
    converted = "converted"
    lost = "lost"

class Lead(Base):
    __tablename__ = 'leads'

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text('gen_random_uuid()'))
    org_id = Column(String, nullable=False, index=True)
    call_id = Column(String, nullable=True) # referenced to voice_db
    caller_name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    service_requested = Column(String, nullable=False)
    urgency = Column(Enum(UrgencyEnum, native_enum=False), nullable=False)
    notes = Column(Text, nullable=True)
    status = Column(Enum(LeadStatusEnum, native_enum=False), nullable=False, default=LeadStatusEnum.new)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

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
