from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, DateTime, text, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase

class Base(AsyncAttrs, DeclarativeBase):
    pass

class VoiceAgent(Base):
    __tablename__ = 'voice_agents'

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text('gen_random_uuid()'))
    org_id = Column(String, unique=True, nullable=False)
    persona_name = Column(String, nullable=False)
    business_name = Column(String, nullable=False)
    business_context = Column(Text, nullable=True)
    twilio_number = Column(String, nullable=True)
    elevenlabs_voice_id = Column(String, nullable=False)
    website_url = Column(String, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
