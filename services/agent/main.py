import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.future import select
from .models import VoiceAgent, Base
from redis import Redis
import httpx
from playwright.async_api import async_playwright

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@agent-db:5432/postgres")
engine = create_async_engine(DB_URL)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

def get_redis():
    return Redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379"), decode_responses=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield

app = FastAPI(title="AIVaaS Agent Service", lifespan=lifespan)

async def scrape_website(url: str | None) -> str:
    if not url:
        return "No website provided."
    if not url.startswith("http"):
        url = "https://" + url
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, timeout=15000)
            text = await page.evaluate("document.body.innerText")
            await browser.close()
            return text[:2500]
    except Exception as e:
        logger.error(f"Failed to scrape {url}: {e}")
        return f"Could not scrape info from website: {url}"


class AgentInput(BaseModel):
    org_id: str
    persona_name: str
    website_url: str | None = None
    twilio_number: str | None = None
    elevenlabs_voice_id: str

@app.post("/agents")
async def create_agent(input: AgentInput, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(VoiceAgent).where(VoiceAgent.org_id == input.org_id))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Agent already exists for this org_id")

    # Real scraping for context
    business_context = await scrape_website(input.website_url)

    new_agent = VoiceAgent(
        org_id=input.org_id,
        persona_name=input.persona_name,
        business_name="Mock Business",
        business_context=business_context,
        twilio_number=input.twilio_number,
        elevenlabs_voice_id=input.elevenlabs_voice_id,
        website_url=input.website_url
    )
    db.add(new_agent)
    await db.commit()
    await db.refresh(new_agent)
    return new_agent

@app.get("/agents/{org_id}")
async def get_agent(org_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(VoiceAgent).where(VoiceAgent.org_id == org_id))
    agent = result.scalars().first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent

@app.put("/agents/{org_id}")
async def update_agent(org_id: str, input: AgentInput, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(VoiceAgent).where(VoiceAgent.org_id == org_id))
    agent = result.scalars().first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    agent.persona_name = input.persona_name
    agent.twilio_number = input.twilio_number
    agent.elevenlabs_voice_id = input.elevenlabs_voice_id
    agent.website_url = input.website_url
    await db.commit()
    
    try:
        r = get_redis()
        r.delete(f"agent_config:{org_id}")
    except Exception as e:
        logger.warning(f"Redis delete failed: {e}")

    return {"status": "updated"}

@app.post("/agents/{org_id}/train")
async def train_agent(org_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(VoiceAgent).where(VoiceAgent.org_id == org_id))
    agent = result.scalars().first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    agent.business_context = await scrape_website(agent.website_url)
    await db.commit()
    
    try:
        r = get_redis()
        r.delete(f"agent_config:{org_id}")
    except Exception as e:
        logger.warning(f"Redis delete failed: {e}")

    return {"status": "trained"}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "agent"}
