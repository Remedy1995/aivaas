from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase

class Base(AsyncAttrs, DeclarativeBase):
    pass

class CallMetric(Base):
    __tablename__ = 'call_metrics'

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text('gen_random_uuid()'))
    org_id = Column(String, nullable=False, index=True)
    event_type = Column(String, nullable=False) # call.completed | lead.captured | subscription.updated | scrape.completed
    call_id = Column(String, nullable=True)
    lead_id = Column(String, nullable=True)
    duration = Column(Integer, nullable=False, default=0)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True, default=lambda: datetime.now(timezone.utc))
