import os
import httpx
import strawberry
import jwt
import logging
from typing import List, Optional, Any
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from strawberry.fastapi import GraphQLRouter
from strawberry.types import Info

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

VOICE_URL = os.getenv("VOICE_SERVICE_URL", "http://voice:8001")
AGENT_URL = os.getenv("AGENT_SERVICE_URL", "http://agent:8002")
LEAD_URL = os.getenv("LEAD_SERVICE_URL", "http://lead:8003")
BILLING_URL = os.getenv("BILLING_SERVICE_URL", "http://billing:8004")
SCRAPER_URL = os.getenv("SCRAPER_SERVICE_URL", "http://scraper:8005")
ANALYTICS_URL = os.getenv("ANALYTICS_SERVICE_URL", "http://analytics:8007")

auth_exempt = ["/health", "/webhooks/stripe", "/auth/login"]

async def get_org_id(request: Request) -> str:
    path = request.url.path
    for e in auth_exempt:
        if path.startswith(e): return "mock"
    
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        if not os.getenv("JWT_SECRET"): return "demo-org" # dev mode
        raise HTTPException(status_code=401, detail="Missing auth")
    
    token = auth_header.replace("Bearer ", "")
    if not os.getenv("JWT_SECRET"): return "demo-org"
    
    try:
        payload = jwt.decode(token, os.getenv("JWT_SECRET"), algorithms=["HS256"])
        return payload.get("org_id", "demo-org")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")

@strawberry.type
class CallInfo:
    id: str
    twilio_call_sid: Optional[str] = None
    caller_number: str
    duration_seconds: Optional[int] = None
    status: str

@strawberry.type
class LeadInfo:
    id: str
    caller_name: str
    phone: Optional[str] = None
    service_requested: str
    urgency: str
    status: str

@strawberry.type
class AgentInfo:
    id: str
    persona_name: str
    business_name: str
    twilio_number: Optional[str] = None
    elevenlabs_voice_id: str
    website_url: Optional[str] = None

@strawberry.type
class AnalyticsSummary:
    total_calls: int
    total_leads: int
    conversion_rate: float
    calls_this_month: int

@strawberry.type
class ProspectInfo:
    id: str
    name: str
    niche: str
    city: str
    missed_call_score: float
    outreach_status: str

@strawberry.type
class SubscriptionInfo:
    plan: str
    status: str

async def async_httpx_get(url, params=None):
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, params=params)
        if resp.status_code == 200: return resp.json()
        return []

async def async_httpx_post(url, json=None):
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=json)
        if resp.status_code == 200: return resp.json()
        return {}

async def async_httpx_put(url, json=None):
    async with httpx.AsyncClient() as client:
        resp = await client.put(url, json=json)
        if resp.status_code == 200: return resp.json()
        return {}

@strawberry.type
class Query:
    @strawberry.field
    async def calls(self, info: Info, limit: int = 20, offset: int = 0) -> List[CallInfo]:
        org_id = info.context["org_id"]
        data = await async_httpx_get(f"{VOICE_URL}/calls", {"org_id": org_id, "limit": limit, "offset": offset})
        return [CallInfo(**c) for c in data] if isinstance(data, list) else []

    @strawberry.field
    async def leads(self, info: Info, status: Optional[str] = None) -> List[LeadInfo]:
        org_id = info.context["org_id"]
        data = await async_httpx_get(f"{LEAD_URL}/leads", {"org_id": org_id, "status": status})
        return [LeadInfo(**l) for l in data] if isinstance(data, list) else []

    @strawberry.field
    async def agent(self, info: Info) -> Optional[AgentInfo]:
        org_id = info.context["org_id"]
        data = await async_httpx_get(f"{AGENT_URL}/agents/{org_id}")
        if data and "id" in data: return AgentInfo(**data)
        return None

    @strawberry.field
    async def prospects(self, info: Info, niche: Optional[str] = None, city: Optional[str] = None) -> List[ProspectInfo]:
        org_id = info.context["org_id"]
        data = await async_httpx_get(f"{SCRAPER_URL}/prospects", {"org_id": org_id, "niche": niche, "city": city})
        return [ProspectInfo(**p) for p in data] if isinstance(data, list) else []

    @strawberry.field
    async def analytics(self, info: Info) -> AnalyticsSummary:
        org_id = info.context["org_id"]
        data = await async_httpx_get(f"{ANALYTICS_URL}/summary", {"org_id": org_id})
        return AnalyticsSummary(**data) if data and "total_calls" in data else AnalyticsSummary(0,0,0.0,0)

    @strawberry.field
    async def subscription(self, info: Info) -> SubscriptionInfo:
        org_id = info.context["org_id"]
        data = await async_httpx_get(f"{BILLING_URL}/subscription/{org_id}")
        return SubscriptionInfo(plan=data.get("plan", "starter"), status=data.get("status", "trialing"))

@strawberry.input
class AgentInput:
    persona_name: str
    elevenlabs_voice_id: str
    website_url: Optional[str] = None
    twilio_number: Optional[str] = None

@strawberry.input
class LeadStatusInput:
    status: str

@strawberry.type
class GeneralResponse:
    status: str
    url: Optional[str] = None
    job_id: Optional[str] = None

@strawberry.type
class Mutation:
    @strawberry.mutation
    async def createAgent(self, info: Info, input: AgentInput) -> AgentInfo:
        org_id = info.context["org_id"]
        data = {"org_id": org_id, **input.__dict__}
        result = await async_httpx_post(f"{AGENT_URL}/agents", json=data)
        if "id" in result: return AgentInfo(**result)
        raise Exception("Failed to create agent")

    @strawberry.mutation
    async def updateAgent(self, info: Info, input: AgentInput) -> GeneralResponse:
        org_id = info.context["org_id"]
        data = {"org_id": org_id, **input.__dict__}
        result = await async_httpx_put(f"{AGENT_URL}/agents/{org_id}", json=data)
        return GeneralResponse(status=result.get("status", "failed"))

    @strawberry.mutation
    async def trainAgent(self, info: Info) -> GeneralResponse:
        org_id = info.context["org_id"]
        result = await async_httpx_post(f"{AGENT_URL}/agents/{org_id}/train")
        return GeneralResponse(status=result.get("status", "failed"))

    @strawberry.mutation
    async def updateLeadStatus(self, info: Info, id: str, input: LeadStatusInput) -> GeneralResponse:
        result = await async_httpx_put(f"{LEAD_URL}/leads/{id}", json=input.__dict__)
        return GeneralResponse(status=result.get("status", "failed"))

    @strawberry.mutation
    async def requestScrape(self, info: Info, niche: str, city: str, maxResults: Optional[int] = 60) -> GeneralResponse:
        org_id = info.context["org_id"]
        result = await async_httpx_post(f"{SCRAPER_URL}/scrape", json={"niche": niche, "city": city, "org_id": org_id, "max_results": maxResults})
        return GeneralResponse(status=result.get("status", "failed"), job_id=result.get("job_id"))

    @strawberry.mutation
    async def createCheckout(self, info: Info, plan: str) -> GeneralResponse:
        org_id = info.context["org_id"]
        result = await async_httpx_post(f"{BILLING_URL}/checkout", json={"org_id": org_id, "plan": plan})
        return GeneralResponse(status="success", url=result.get("url"))

    @strawberry.mutation
    async def demoCall(self, info: Info, phoneNumber: str) -> GeneralResponse:
        org_id = info.context["org_id"]
        result = await async_httpx_post(f"{VOICE_URL}/calls/demo", json={"org_id": org_id, "phone_number": phoneNumber})
        return GeneralResponse(status="success")

schema = strawberry.Schema(query=Query, mutation=Mutation)

async def context_getter(request: Request):
    org_id = await get_org_id(request)
    return {"org_id": org_id}

graphql_app = GraphQLRouter(schema, context_getter=context_getter)

app = FastAPI(title="AIVaaS Gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(graphql_app, prefix="/graphql")

@app.post("/auth/login")
async def login():
    # Dev mode mock JWT
    return {"token": "mock-token", "org_id": "demo-org"}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "gateway"}
