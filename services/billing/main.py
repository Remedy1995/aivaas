import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.future import select
from .models import Base, Organization, PlanEnum, StatusEnum

logger = logging.getLogger(__name__)

DB_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@billing-db:5432/postgres")
engine = create_async_engine(DB_URL)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield

app = FastAPI(title="AIVaaS Billing Service", lifespan=lifespan)

class CheckoutInput(BaseModel):
    org_id: str
    plan: str
    org_name: Optional[str] = None

@app.post("/checkout")
async def create_checkout(input: CheckoutInput):
    if not os.getenv("STRIPE_SECRET_KEY"):
        return {"url": "http://localhost?mock=true"}
    return {"url": "http://localhost?mock=true"}

class PortalInput(BaseModel):
    org_id: str

@app.post("/portal")
async def create_portal(input: PortalInput):
    return {"url": "http://localhost?mock=true"}

@app.get("/subscription/{org_id}")
async def get_subscription(org_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Organization).where(Organization.org_id == org_id))
    org = result.scalars().first()
    if not org:
        # Mock default
        return {"plan": "starter", "status": "trialing", "period_end": None}
    return org

@app.post("/webhooks/stripe")
async def stripe_webhook(request: Request):
    logger.info("Received Stripe Webhook")
    return {"status": "success"}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "billing"}
