from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel

class EventEnvelope(BaseModel):
    event_type: str
    event_id: str
    org_id: str
    timestamp: datetime
    payload: Dict[str, Any]

class CallCompletedPayload(BaseModel):
    call_id: str
    caller_number: str
    duration_seconds: int
    transcript: List[Dict[str, str]]
    recording_url: Optional[str] = None

class LeadCapturedPayload(BaseModel):
    lead_id: str
    caller_name: str
    callback_phone: str
    service_requested: str
    urgency: Literal["emergency", "same_day", "flexible"]

class ScrapeRequestedPayload(BaseModel):
    job_id: str
    niche: str
    city: str
    max_results: int = 60

class SubscriptionUpdatedPayload(BaseModel):
    subscription_id: str
    status: Literal["trialing", "active", "past_due", "canceled"]
    plan: Literal["starter", "growth", "agency"]
