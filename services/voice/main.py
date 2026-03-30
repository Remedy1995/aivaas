import os
import json
import logging
import uuid
from contextlib import asynccontextmanager
import datetime
from fastapi import FastAPI, Request, BackgroundTasks, WebSocket, WebSocketDisconnect, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.future import select
from .models import Base, Call, CallStatus
from .pipeline import VoiceSession
from shared.events.schemas import CallCompletedPayload, EventEnvelope
from shared.events.sqs import publish_event
import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

DB_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@voice-db:5432/postgres")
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

app = FastAPI(title="AIVaaS Voice Service", lifespan=lifespan)

@app.post("/calls/inbound")
async def inbound_call(request: Request, org_id: str):
    form = await request.form()
    call_sid = form.get("CallSid", str(uuid.uuid4()))
    caller_number = form.get("From", "+15550000000")
    
    twiml_host = os.getenv("TWIML_HOST", request.client.host)
    ws_url = f"wss://{twiml_host.replace('https://','').replace('http://','')}/calls/stream/{org_id}/{call_sid}"
    
    # Create DB record
    async with AsyncSessionLocal() as db:
        new_call = Call(
            org_id=org_id,
            twilio_call_sid=call_sid,
            caller_number=caller_number,
            status=CallStatus.in_progress
        )
        db.add(new_call)
        await db.commit()
    
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}" />
    </Connect>
</Response>"""
    return HTMLResponse(content=twiml, media_type="application/xml")

class DemoCallInput(BaseModel):
    org_id: str
    phone_number: str

@app.post("/calls/demo")
async def demo_call(input: DemoCallInput):
    twil_sid = os.getenv("TWILIO_ACCOUNT_SID")
    if not twil_sid:
        logger.info(f"Dev mode demo call simulation for {input.phone_number} org {input.org_id}")
        fake_sid = str(uuid.uuid4())
        envelope = EventEnvelope(
            event_type="call.completed",
            event_id=fake_sid,
            org_id=input.org_id,
            timestamp=datetime.datetime.now(datetime.timezone.utc),
            payload=CallCompletedPayload(
                call_id=fake_sid,
                caller_number=input.phone_number,
                duration_seconds=30,
                transcript=[{"role": "user", "text": "I need a plumber", "timestamp": ""}, {"role": "assistant", "text": "Noted.", "timestamp": ""}]
            ).model_dump(mode='json')
        )
        publish_event(os.getenv("SQS_CALL_COMPLETED_URL"), envelope)
        return {"call_sid": fake_sid}
    return {"status": "Not completely implemented for prod Twilio Outbound"}

@app.websocket("/calls/stream/{org_id}/{call_sid}")
async def call_stream(websocket: WebSocket, org_id: str, call_sid: str):
    await websocket.accept()
    
    agent_config = {}
    try:
        agent_url = os.getenv("AGENT_SERVICE_URL", "http://agent:8002")
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{agent_url}/agents/{org_id}")
            if resp.status_code == 200:
                agent_config = resp.json()
    except Exception as e:
        logger.error(f"Could not load agent config: {e}")

    stream_sid_container = {"sid": None}
    
    async def send_audio(audio_bytes: bytes):
        if stream_sid_container["sid"]:
            import base64
            msg = {
                "event": "media",
                "streamSid": stream_sid_container["sid"],
                "media": {"payload": base64.b64encode(audio_bytes).decode('utf-8')}
            }
            await websocket.send_text(json.dumps(msg))

    session = VoiceSession(org_id, call_sid, agent_config, send_audio)
    await session.start()
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            if msg['event'] == 'start':
                logger.info("Twilio Stream Started")
                stream_sid_container["sid"] = msg['start']['streamSid']
            elif msg['event'] == 'media':
                import base64
                audio_bytes = base64.b64decode(msg['media']['payload'])
                await session.process_audio(audio_bytes)
            elif msg['event'] == 'stop':
                await session.close()
                break
    except WebSocketDisconnect:
        await session.close()
        
    # Write to DB on end
    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(Call).where(Call.twilio_call_sid == call_sid))
            call = result.scalars().first()
            if call:
                call.status = CallStatus.completed
                call.duration_seconds = 30 # Mock
                call.transcript = session.transcript
                call.lead_data = session.lead_data
                await db.commit()
                # Publish event
                payload = CallCompletedPayload(
                    call_id=str(call.id),
                    caller_number=call.caller_number,
                    duration_seconds=30,
                    transcript=session.transcript,
                    recording_url=None
                )
                publish_event(os.getenv("SQS_CALL_COMPLETED_URL"), EventEnvelope(
                    event_type="call.completed",
                    event_id=str(uuid.uuid4()),
                    org_id=org_id,
                    timestamp=datetime.datetime.now(datetime.timezone.utc),
                    payload=payload.model_dump(mode='json')
                ))
    except Exception as e:
        logger.error(f"Error saving call end: {e}")

@app.get("/calls")
async def list_calls(org_id: str, limit: int = 20, offset: int = 0, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Call).where(Call.org_id == org_id).offset(offset).limit(limit))
    return result.scalars().all()

@app.get("/calls/{call_id}")
async def get_call(call_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Call).where(Call.id == call_id))
    entry = result.scalars().first()
    if not entry:
        return JSONResponse({"status": "not found"}, status_code=404)
    return entry

@app.get("/health")
async def health():
    return {"status": "ok", "service": "voice"}
