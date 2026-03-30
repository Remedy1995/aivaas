# AIVaaS (AI Voice Agent as a Service)

A multi-tenant, microservices-based SaaS platform for businesses to deploy autonomous AI receptionists and outbound sales voice agents. The platform natively integrates real-time telephony, Speech-to-Text (STT), large language models (LLMs), and Text-to-Speech (TTS)—coupled with automated prospect scraping and lead generation CRM tracking.

---

## 🏗 System Architecture

AIVaaS is built around a scalable, event-driven pattern using 8 Python microservices and a React 19 SPA frontend. 

1. **Frontend (React/Vite/TailwindCSS)**: User dashboard for businesses to monitor calls, view captured leads, prospect using Google Maps, build agent personas, and manage billing.
2. **Gateway (Strawberry GraphQL + FastAPI)**: The centralized API ingress. Handles JWT authorization and federates internal HTTP REST requests to individual microservices.
3. **Voice Service**: The core communications bridge. Orchestrates live Twilio WebSocket Streams seamlessly to Deepgram (for Live STT), Anthropic's Claude 3 Haiku (for conversational thinking), and ElevenLabs (for low-latency TTS streaming back to the caller).
4. **Agent Service**: Controls the AI persona. Utilizes **Playwright** to headlessly navigate to a business's website and extract its text to autonomously construct true context for its system prompts.
5. **Lead Service**: Listens to AWS SQS queues for completed calls. When a call drops, it fires the final transcript into Anthropic Claude to deterministically extract Caller Names, Services Requested, and Urgencies, directly injecting them into the user's CRM dashboard.
6. **Scraper Service**: Outbound sales pipeline generator using the **Google Places API**. Users select a niche (e.g., "HVAC in Austin") and it discovers up to 20 viable local businesses and scores them for cold-calling potential.
7. **Billing Service**: (Placeholder) Stripe Integrations.
8. **Notification/Analytics Services**: Background processes handling TimescaleDB metrics and SMS/Email transaction alerts.

## 🛠 Tech Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy, AsyncPG, Pydantic, HTTPX, Websockets
- **Frontend**: React 19, Vite, TailwindCSS, React Query
- **Data Stores**: PostgreSQL (State), Redis (Agent memory cache), TimescaleDB (Analytics)
- **Messaging**: AWS SQS (or async equivalents)
- **AI / APIs**: Anthropic (Claude 3), Deepgram (Live Transcriptions), ElevenLabs (TTS), Google Maps (Places Search), Playwright (Web Scraping).

---

## 🚀 End-to-End Setup Guide

Follow these steps to run the entire backend + frontend infrastructure locally.

### 1. Prerequisites
- Docker and Docker Compose installed.
- **ngrok** installed (for Twilio webhook tunnel).
- API Keys for:
  - Deepgram
  - Anthropic 
  - ElevenLabs
  - Google Maps (Places API enabled)
  - Twilio

### 2. Configure Environment Variables
Copy the `.env.example` payload to a persistent `.env` file at the root.

```bash
cp .env.example .env
```
Open `.env` and configure your API keys.

### 3. Spin Up Docker Containers
The entire platform is orchestrated via Docker Compose. From the root directory:

```bash
docker compose up --build
```
*Depending on your hardware, building the `playwright` dependencies within the Agent Service image may take a few minutes initially.*

### 4. Create an Ngrok Tunnel
Because Twilio needs a public endpoint to send WebSocket audio streams, fire up `ngrok`:

```bash
ngrok http 80
```
*Note: Make sure it points to Port 80 where our Nginx reverse proxy routes traffic.*

### 5. Setup Twilio Webhooks
1. Purchase or configure an active number in the Twilio Console.
2. Under "Voice Configuration", change "A call comes in" to Webhook.
3. Enter your assigned ngrok URL, appended with the inbound endpoint and an organization identifier.
   - Example: `https://<YOUR-NGROK-ID>.ngrok.app/calls/inbound?org_id=demo-org`
4. Set HTTP method to `POST`.

### 6. Start Playing!
Access the local frontend:
- **Dashboard UI**: [http://localhost](http://localhost)
- **Central API**: [http://localhost/graphql](http://localhost/graphql)

---

## 🧪 Testing the AI Agents

1. **Build a Persona**: Make sure your test `org_id` (e.g., `demo-org`) has an Agent configured. Navigate to `http://localhost/agent` on the frontend. Input a Business Website (like your own portfolio). The Agent service will use Playwright to scrape the internet text and train itself!
2. **Call in**: Call your Twilio phone number. You will hear an instantaneous "Hello, how can I help you today?". Say you need an emergency plumber right away.
3. **Check the Leads CRM**: Once you hang up, the `call.completed` event gets pushed to SQS, and the Lead microservice will have Claude rip the caller's details from the transcript to create a "New Emergency Lead" in your local React Dashboard!
