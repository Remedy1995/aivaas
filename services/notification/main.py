import os
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from shared.events.schemas import EventEnvelope
from shared.events.sqs import poll_queue

logger = logging.getLogger(__name__)

async def process_lead_captured(envelope: EventEnvelope):
    logger.info(f"Processing lead_captured: {envelope.event_id}")
    payload = envelope.payload
    msg = f"New lead: {payload.get('caller_name')} needs {payload.get('service_requested')}. Callback: {payload.get('callback_phone')}. Urgency: {payload.get('urgency')}."
    logger.info(f"MOCK SMS SENT: {msg}")

async def process_call_completed(envelope: EventEnvelope):
    logger.info(f"Processing call_completed for notification: {envelope.event_id}")
    logger.info(f"MOCK EMAIL SENT summary for call.")

def start_sqs_polling_leads():
    poll_queue("SQS_LEAD_CAPTURED_URL", lambda env: asyncio.run(process_lead_captured(env)))

def start_sqs_polling_calls():
    poll_queue("SQS_CALL_COMPLETED_URL", lambda env: asyncio.run(process_call_completed(env)))

@asynccontextmanager
async def lifespan(app: FastAPI):
    import threading
    threading.Thread(target=start_sqs_polling_leads, daemon=True).start()
    threading.Thread(target=start_sqs_polling_calls, daemon=True).start()
    yield

app = FastAPI(title="AIVaaS Notification Service", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"status": "ok", "service": "notification"}
