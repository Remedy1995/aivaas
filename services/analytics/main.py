import os
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from .models import Base, CallMetric
from shared.events.schemas import EventEnvelope
from shared.events.sqs import poll_queue

logger = logging.getLogger(__name__)

DB_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@analytics-db:5432/postgres")
engine = create_async_engine(DB_URL)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

async def process_any_event(envelope: EventEnvelope):
    logger.info(f"Analytics captured event: {envelope.event_type} - {envelope.event_id}")
    
    async with AsyncSessionLocal() as db:
        metric = CallMetric(
            org_id=envelope.org_id,
            event_type=envelope.event_type,
            call_id=envelope.payload.get("call_id"),
            lead_id=envelope.payload.get("lead_id"),
            duration=envelope.payload.get("duration_seconds", 0)
        )
        db.add(metric)
        await db.commit()

def start_sqs_polling():
    poll_queue("SQS_ALL_EVENTS_URL", lambda env: asyncio.run(process_any_event(env)))

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    import threading
    threading.Thread(target=start_sqs_polling, daemon=True).start()
    yield

app = FastAPI(title="AIVaaS Analytics Service", lifespan=lifespan)

@app.get("/summary")
async def summary(org_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(func.count()).where(CallMetric.org_id == org_id).where(CallMetric.event_type == 'call.completed'))
    total_calls = result.scalar() or 0
    
    result = await db.execute(select(func.count()).where(CallMetric.org_id == org_id).where(CallMetric.event_type == 'lead.captured'))
    total_leads = result.scalar() or 0
    
    conversion_rate = total_leads / total_calls if total_calls > 0 else 0
    
    return {
        "total_calls": total_calls,
        "total_leads": total_leads,
        "conversion_rate": round(conversion_rate, 2),
        "calls_this_month": total_calls # simplify
    }

@app.get("/timeseries")
async def timeseries(org_id: str, days: int = 30, db: AsyncSession = Depends(get_db)):
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc)
    start_date = now - datetime.timedelta(days=days)
    
    data = []
    # Mock data return
    for i in range(days):
        date_str = (start_date + datetime.timedelta(days=i)).strftime("%Y-%m-%d")
        data.append({"date": date_str, "calls": 0, "leads": 0})
    return data

@app.get("/health")
async def health():
    return {"status": "ok", "service": "analytics"}
