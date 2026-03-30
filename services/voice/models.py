import enum
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, Enum, text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase

class Base(AsyncAttrs, DeclarativeBase):
    pass

class CallStatus(str, enum.Enum):
    in_progress = "in_progress"
    completed = "completed"
    failed = "failed"

class Call(Base):
    __tablename__ = 'calls'
    
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text('gen_random_uuid()'))
    org_id = Column(String, nullable=False, index=True)
    twilio_call_sid = Column(String, unique=True)
    caller_number = Column(String, nullable=False)
    duration_seconds = Column(Integer, nullable=True)
    transcript = Column(JSONB, nullable=True)
    recording_url = Column(String, nullable=True)
    lead_data = Column(JSONB, nullable=True)
    status = Column(Enum(CallStatus, native_enum=False), nullable=False, default=CallStatus.in_progress)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
