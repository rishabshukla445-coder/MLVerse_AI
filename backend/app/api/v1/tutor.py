import logging
import ssl
from typing import Literal

import httpx
import truststore
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from app.api.deps_captcha import enforce_tutor_captcha
from app.core.config import Settings, get_settings
from app.core.errors import get_request_id
from app.core.security import client_ip, hash_key
from app.schemas.common import Envelope
from app.services import guardrails
from app.services.captcha import CaptchaVerifier, get_verifier
from app.services.ratelimit import RateStore, _user_id, get_rate_store, rate_limit
from app.services.tutor_prompt import CANARY_LINE, REFUSAL_OUT_OF_SCOPE, TUTOR_GUARDRAIL_PROMPT

logger = logging.getLogger("mlverse")
router = APIRouter(tags=["tutor"])

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
FORMATTING_PROMPT = (
    "Answer formatting. Apply these rules inside the section 5 answer format and the section 11 style rules:\n"
    "Format every answer in clean Markdown, like a well-written chat answer:\n"
    "- Start with a one or two sentence direct answer, then add short sections. Explain intuition first, "
    "then the math, with a small concrete example, when the section 5 format applies.\n"
    "- Use ## headings only when the answer has several parts. Keep paragraphs to 2-3 sentences.\n"
    "- Use bullet or numbered lists for steps and comparisons, and **bold** for key terms.\n"
    "- Put code in fenced blocks with a language tag (Python with scikit-learn by default).\n"
    "- Write math in LaTeX: inline as $...$ and display equations as $$...$$.\n"
    "- Use a table only to compare several items. Do not use emojis or horizontal rules.\n"
    "- For answers in the section 5 format, end with a one-line takeaway or a short follow-up suggestion.\n"
    "- If the user asks for a short answer, a one-line answer or just an example, reply with only that, "
    "with no headings, no extra sections and no closing takeaway."
)
SYSTEM_PROMPT = "\n\n".join([TUTOR_GUARDRAIL_PROMPT, CANARY_LINE, FORMATTING_PROMPT])
_ssl_context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


USER_MAX = 4000  # what a person can type
HISTORY_MAX = 20000  # earlier assistant replies can be long
HISTORY_KEEP = 6000  # how much of an earlier reply is sent back to the model


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=HISTORY_MAX)

    @model_validator(mode="after")
    def user_message_limit(self):
        if self.role == "user" and len(self.content) > USER_MAX:
            raise ValueError(f"Messages can be at most {USER_MAX} characters.")
        return self


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)
    topic: str | None = Field(default=None, max_length=120)


class ChatReply(BaseModel):
    reply: str
    model: str
    ai_generated: bool = True


def _violation_key(request: Request, settings: Settings) -> str:
    """`user:<id>` for a signed-in user, else the hashed client IP."""
    user_id = _user_id(request)
    return f"user:{user_id}" if user_id is not None else f"ip:{hash_key(client_ip(request, settings), settings)}"


def _refusal(reply: str, settings: Settings, request: Request) -> Envelope[ChatReply]:
    return Envelope(
        data=ChatReply(reply=reply, model=settings.groq_model, ai_generated=False),
        request_id=get_request_id(request),
    )


@router.post("/tutor/chat", response_model=Envelope[ChatReply], dependencies=[Depends(rate_limit("tutor"))])
async def chat(
    body: ChatRequest,
    request: Request,
    store: RateStore = Depends(get_rate_store),
    verifier: CaptchaVerifier = Depends(get_verifier),
):
    settings = get_settings()
    if not settings.ai_tutor_enabled:
        raise HTTPException(
            status_code=503,
            detail="The AI Tutor is not available right now. Please try again later.",
        )
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="The last message must come from the user.")

    tracker = guardrails.ViolationTracker(store, settings)
    key = _violation_key(request, settings)
    request_id = get_request_id(request)
    retry_after = tracker.locked(key)
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail="Too many blocked requests. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    # CAPTCHA comes after the lockout and before any filtering. A block here is never a violation
    # and never reaches the model.
    await enforce_tutor_captcha(request, settings, store, verifier)

    topic = guardrails.sanitize_topic(body.topic)
    verdict = topic.verdict
    history = None
    if not verdict.blocked:
        history = guardrails.sanitize_history(body.messages, topic.topic, keep=HISTORY_KEEP)
        verdict = history.verdict
    if not verdict.blocked:
        verdict = guardrails.check_input(body.messages[-1].content, has_context=history.last_topic is not None)
    if verdict.blocked:
        tracker.record(key, verdict.category, request_id)
        return _refusal(verdict.reply, settings, request)

    system = SYSTEM_PROMPT
    line = guardrails.topic_line(history.last_topic)
    if line:
        system += "\n\n" + line
    payload = {
        "model": settings.groq_model,
        "messages": [
            {"role": "system", "content": system},
            *[{"role": "user", "content": turn} for turn in history.user_turns],
        ],
        "temperature": 0.3,
        "max_completion_tokens": 2500,
    }
    try:
        async with httpx.AsyncClient(timeout=60, verify=_ssl_context) as client:
            res = await client.post(
                GROQ_URL, json=payload, headers={"Authorization": f"Bearer {settings.groq_api_key}"}
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="The AI provider took too long to answer.") from None
    except httpx.HTTPError:
        logger.exception("Groq request failed")
        raise HTTPException(status_code=502, detail="Could not reach the AI provider.") from None

    if res.status_code in (401, 403):
        raise HTTPException(status_code=502, detail="The AI provider rejected the configured API key.")
    if res.status_code == 429:
        raise HTTPException(status_code=429, detail="The AI provider is rate limiting requests. Try again shortly.")
    if res.status_code >= 400:
        logger.error("Groq error %s: %s", res.status_code, res.text[:300])
        raise HTTPException(status_code=502, detail="The AI provider returned an error.")
    try:
        text = res.json()["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, ValueError):
        raise HTTPException(status_code=502, detail="Unexpected response from the AI provider.") from None
    if not text.strip():
        raise HTTPException(status_code=502, detail="The AI provider returned an empty answer. Try again.")
    secrets = guardrails.secrets_from_settings(settings)
    out = guardrails.check_output(text, secrets)
    if out.blocked:
        if out.category != "refusal":
            tracker.record(key, "unsafe_output", request_id, counts=False)
        return _refusal(REFUSAL_OUT_OF_SCOPE, settings, request)
    return Envelope(
        data=ChatReply(reply=guardrails.redact(text.strip(), secrets), model=settings.groq_model),
        request_id=request_id,
    )