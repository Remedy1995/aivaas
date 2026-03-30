import logging
import asyncio
import os
import json
import websockets
from typing import Optional, Dict, Callable
from anthropic import AsyncAnthropic
import httpx
import base64

logger = logging.getLogger(__name__)

class VoiceSession:
    def __init__(self, org_id: str, call_sid: str, agent_config: dict, send_audio_cb: Callable):
        self.org_id = org_id
        self.call_sid = call_sid
        self.agent_config = agent_config
        self.send_audio_cb = send_audio_cb
        self.transcript = []
        self.is_active = True
        self.lead_data: Optional[Dict] = None
        self.dg_socket = None
        self.anthropic_client = AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY")) if os.getenv("ANTHROPIC_API_KEY") else None

    async def _deepgram_receiver(self):
        try:
            async for message in self.dg_socket:
                data = json.loads(message)
                if data.get("type") == "Results":
                    is_final = data.get("is_final", False)
                    alts = data["channel"]["alternatives"]
                    if not alts: continue
                    transcript_text = alts[0]["transcript"]
                    if transcript_text and is_final:
                        logger.info(f"User heard: {transcript_text}")
                        self.transcript.append({"role": "user", "text": transcript_text, "timestamp": ""})
                        asyncio.create_task(self.process_transcript(transcript_text))
        except Exception as e:
            logger.error(f"Deepgram receiver error: {e}")

    async def start(self):
        logger.info(f"Starting voice session {self.call_sid} for org {self.org_id}")
        # Initialize Deepgram
        dg_api_key = os.getenv("DEEPGRAM_API_KEY")
        if dg_api_key:
            url = "wss://api.deepgram.com/v1/listen?encoding=mulaw&sample_rate=8000&channels=1&model=nova-2&smart_format=true&interim_results=false"
            try:
                self.dg_socket = await websockets.connect(
                    url, 
                    extra_headers={"Authorization": f"Token {dg_api_key}"}
                )
                asyncio.create_task(self._deepgram_receiver())
            except Exception as e:
                logger.error(f"Deepgram connection failed: {e}")

        # Send greeting
        greeting = "Hello, how can I help you today?"
        self.transcript.append({"role": "assistant", "text": greeting, "timestamp": ""})
        asyncio.create_task(self._tts_and_send(greeting))
        
    async def process_audio(self, audio_data: bytes):
        if self.dg_socket and self.dg_socket.open:
            await self.dg_socket.send(audio_data)
        
    async def process_transcript(self, text: str):
        if not self.anthropic_client:
            await self._tts_and_send("I'm sorry, my brain is not configured yet.")
            return

        try:
            # Build conversation history
            messages = []
            for t in self.transcript:
                role = "assistant" if t["role"] == "assistant" else "user"
                # Strip out any empty text just in case to not offend Anthropic API
                if t["text"].strip() != "":
                    messages.append({"role": role, "content": t["text"]})
            
            # System prompt with context
            persona = self.agent_config.get("persona_name", "a helpful reception assistant")
            context = self.agent_config.get("business_context", "")
            system_prompt = f"You are {persona}. Context about the business: {context}\nKeep responses VERY brief and conversational, suitable for phone. No markdown, only spoken text."

            response = await self.anthropic_client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=250,
                system=system_prompt,
                messages=messages
            )
            
            reply_text = response.content[0].text
            self.transcript.append({"role": "assistant", "text": reply_text, "timestamp": ""})
            await self._tts_and_send(reply_text)
            
        except Exception as e:
            logger.error(f"LLM processing error: {e}")
            
    async def _tts_and_send(self, text: str):
        elevenlabs_key = os.getenv("ELEVENLABS_API_KEY")
        if not elevenlabs_key:
            logger.warning("No ElevenLabs key, skipping TTS")
            return
            
        voice_id = self.agent_config.get("elevenlabs_voice_id", "21m00Tcm4TlvDq8ikWAM") # default fallback
        if not voice_id: 
            voice_id = "21m00Tcm4TlvDq8ikWAM"
            
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream?output_format=ulaw_8000"
        headers = {
            "xi-api-key": elevenlabs_key,
            "Content-Type": "application/json"
        }
        body = {
            "text": text,
            "model_id": "eleven_turbo_v2"
        }
        
        try:
            # Stream the HTTP response and send it in chunks
            async with httpx.AsyncClient() as client:
                async with client.stream("POST", url, headers=headers, json=body) as response:
                    response.raise_for_status()
                    async for chunk in response.aiter_bytes(4000): # small chunks fit better
                        if chunk:
                            await self.send_audio_cb(chunk)
        except Exception as e:
            logger.error(f"TTS error: {e}")

    async def close(self):
        self.is_active = False
        if self.dg_socket and self.dg_socket.open:
            try:
                await self.dg_socket.send(json.dumps({"type": "CloseStream"}))
                await asyncio.sleep(0.5)
                await self.dg_socket.close()
            except: pass
        logger.info(f"Session {self.call_sid} closed.")
