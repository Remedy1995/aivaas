import os
import csv
import io
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
import datetime
from fastapi import FastAPI, BackgroundTasks, Depends
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.future import select
from .models import Base, Lead, LeadStatusEnum, UrgencyEnum
from shared.events.schemas import EventEnvelope, LeadCapturedPayload
from shared.events.sqs import poll_queue, publish_event
from pydantic import BaseModel

logger = logging.getLogger(__name__)

DB_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@lead-db:5432/postgres")
engine = create_async_engine(DB_URL)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

async def process_call_completed(envelope: EventEnvelope):
    logger.info(f"Processing call completed for lead extraction: {envelope.event_id}")
    payload = envelope.payload
    
    extracted_name = payload.get("caller_number", "Unknown")
    urgency_val = UrgencyEnum.flexible
    service_req = "Unknown Service"
    
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        logger.warning("No ANTHROPIC_API_KEY found, falling back to mock extraction.")
        service_req = "Mock Service"
    else:
        transcript = payload.get("transcript", [])
        transcript_text = "\n".join([f"{msg.get('role', 'unknown')}: {msg.get('text', '')}" for msg in transcript])
        
        system_prompt = """
        You are a data extraction assistant. Extract the following information from the call transcript:
        - caller_name: The name of the caller (if unknown, use 'Unknown')
        - service_requested: A brief description of the service they requested
        - urgency: Must be exactly one of: 'flexible', 'soon', 'emergency'
        
        Respond with ONLY valid JSON and no markdown formatting or other text. Example:
        {"caller_name": "John", "service_requested": "Fix leaky pipe", "urgency": "soon"}
        """
        
        try:
            from anthropic import AsyncAnthropic
            import json
            client = AsyncAnthropic(api_key=api_key)
            prompt = f"Transcript:\n{transcript_text}"
            
            response = await client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=300,
                system=system_prompt,
                messages=[{"role": "user", "content": prompt}]
            )
            
            response_text = response.content[0].text
            extracted_data = json.loads(response_text)
            
            extracted_name = extracted_data.get("caller_name", extracted_name)
            service_req = extracted_data.get("service_requested", service_req)
            
            urgency_str = extracted_data.get("urgency", "flexible").lower()
            if urgency_str in ["flexible", "soon", "emergency"]:
                urgency_val = UrgencyEnum(urgency_str)
                
        except Exception as e:
            logger.error(f"Failed real LLM extraction: {e}")

    async with AsyncSessionLocal() as db:
        new_lead = Lead(
            org_id=envelope.org_id,
            call_id=payload.get("call_id"),
            caller_name=extracted_name,
            phone=payload.get("caller_number"),
            service_requested=service_req,
            urgency=urgency_val,
            status=LeadStatusEnum.new
        )
        db.add(new_lead)
        await db.commit()
        await db.refresh(new_lead)
        
        # Publish lead.captured
        lead_payload = LeadCapturedPayload(
            lead_id=str(new_lead.id),
            caller_name=new_lead.caller_name,
            callback_phone=new_lead.phone or "",
            service_requested=new_lead.service_requested,
            urgency=new_lead.urgency.value
        )
        publish_event(os.getenv("SQS_LEAD_CAPTURED_URL"), EventEnvelope(
            event_type="lead.captured",
            event_id=str(uuid.uuid4()),
            org_id=envelope.org_id,
            timestamp=datetime.datetime.now(datetime.timezone.utc),
            payload=lead_payload.model_dump(mode='json')
        ))

def start_sqs_polling():
    poll_queue("SQS_CALL_COMPLETED_URL", lambda env: asyncio.run(process_call_completed(env)))

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    import threading
    t = threading.Thread(target=start_sqs_polling, daemon=True)
    t.start()
    yield

app = FastAPI(title="AIVaaS Lead Service", lifespan=lifespan)

class StatusUpdate(BaseModel):
    status: str

@app.get("/leads")
async def list_leads(org_id: str, status: str = None, db: AsyncSession = Depends(get_db)):
    query = select(Lead).where(Lead.org_id == org_id)
    if status:
        query = query.where(Lead.status == status)
    result = await db.execute(query)
    return result.scalars().all()

@app.put("/leads/{id}")
async def update_lead(id: str, input: StatusUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Lead).where(Lead.id == id))
    lead = result.scalars().first()
    if lead:
        lead.status = input.status
        await db.commit()
    return {"status": "updated"}

@app.get("/leads/export")
async def export_leads(org_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Lead).where(Lead.org_id == org_id))
    leads = result.scalars().all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "caller_name", "phone", "service_requested", "urgency", "status", "created_at"])
    for l in leads:
        writer.writerow([l.id, l.caller_name, l.phone, l.service_requested, l.urgency.value, l.status.value, l.created_at])
    
    return Response(content=output.getvalue(), media_type="text/csv")

@app.get("/health")
async def health():
    return {"status": "ok", "service": "lead"}
