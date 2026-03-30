import os
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
import datetime
from fastapi import FastAPI, Depends
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.future import select
from .models import Base, ProspectBusiness, OutreachStatusEnum
from shared.events.schemas import EventEnvelope
from shared.events.sqs import poll_queue

logger = logging.getLogger(__name__)

DB_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@lead-db:5432/postgres")
engine = create_async_engine(DB_URL)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

async def process_scrape_requested(envelope: EventEnvelope):
    payload = envelope.payload
    niche = payload.get('niche', 'plumber')
    city = payload.get('city', 'Austin TX')
    org_id = envelope.org_id
    max_results = payload.get('max_results', 60)
    
    logger.info(f"Processing real scrape for {niche} in {city}")
    
    api_key = os.getenv("GOOGLE_MAPS_API_KEY")
    
    places = []
    if not api_key:
        logger.warning("No GOOGLE_MAPS_API_KEY found, falling back to mock data.")
        # Fallback Mock data generation
        for i in range(8):
            places.append({
                "place_id": str(uuid.uuid4()),
                "name": f"Mock {niche} {i}",
                "phone": "555-0000",
                "website": None,
                "niche": niche,
                "city": city,
                "missed_call_score": 0.85
            })
    else:
        import httpx
        url = "https://places.googleapis.com/v1/places:searchText"
        headers = {
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "places.id,places.displayName,places.internationalPhoneNumber,places.websiteUri,places.formattedAddress",
            "Content-Type": "application/json"
        }
        body = {
            "textQuery": f"{niche} in {city}",
            "languageCode": "en",
            "maxResultCount": min(20, max_results) # API max is 20 per page for searchText
        }
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, headers=headers, json=body)
                response.raise_for_status()
                data = response.json()
                
                for place in data.get("places", []):
                    places.append({
                        "place_id": place.get("id"),
                        "name": place.get("displayName", {}).get("text", "Unknown"),
                        "phone": place.get("internationalPhoneNumber"),
                        "website": place.get("websiteUri"),
                        "niche": niche,
                        "city": city,
                        "missed_call_score": 0.5 # Default score, could be calculated later
                    })
        except Exception as e:
            logger.error(f"Failed real Google Places scrape: {e}")
            return # Abort if real scrape fails

    async with AsyncSessionLocal() as db:
        for p in places:
            prospect = ProspectBusiness(
                place_id=p["place_id"],
                name=p["name"],
                phone=p["phone"],
                website=p["website"],
                niche=p["niche"],
                city=p["city"],
                missed_call_score=p["missed_call_score"],
                org_id=org_id
            )
            db.add(prospect)
        try:
            await db.commit()
        except Exception as e:
            logger.error(f"Failed saving prospects to DB: {e}")

def start_sqs_polling():
    poll_queue("SQS_SCRAPE_REQUESTED_URL", lambda env: asyncio.run(process_scrape_requested(env)))

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    import threading
    threading.Thread(target=start_sqs_polling, daemon=True).start()
    yield

app = FastAPI(title="AIVaaS Scraper Service", lifespan=lifespan)

class ScrapeInput(BaseModel):
    niche: str
    city: str
    org_id: str
    max_results: Optional[int] = 60

@app.post("/scrape")
async def request_scrape(input: ScrapeInput):
    from shared.events.schemas import ScrapeRequestedPayload
    from shared.events.sqs import publish_event
    job_id = str(uuid.uuid4())
    payload = ScrapeRequestedPayload(
        job_id=job_id,
        niche=input.niche,
        city=input.city,
        max_results=input.max_results or 60
    )
    env = EventEnvelope(
        event_type="scrape.requested",
        event_id=job_id,
        org_id=input.org_id,
        timestamp=datetime.datetime.now(datetime.timezone.utc),
        payload=payload.model_dump(mode='json')
    )
    publish_event(os.getenv("SQS_SCRAPE_REQUESTED_URL"), env)
    return {"status": "enqueued", "job_id": job_id}

@app.get("/prospects")
async def list_prospects(org_id: str, niche: Optional[str] = None, city: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    query = select(ProspectBusiness).where(ProspectBusiness.org_id == org_id)
    if niche: query = query.where(ProspectBusiness.niche == niche)
    if city: query = query.where(ProspectBusiness.city == city)
    query = query.order_by(ProspectBusiness.missed_call_score.desc())
    result = await db.execute(query)
    return result.scalars().all()

class OutreachInput(BaseModel):
    status: str

@app.put("/prospects/{id}/outreach")
async def update_outreach(id: str, input: OutreachInput, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProspectBusiness).where(ProspectBusiness.id == id))
    prospect = result.scalars().first()
    if prospect:
        prospect.outreach_status = input.status
        await db.commit()
    return {"status": "updated"}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "scraper"}
