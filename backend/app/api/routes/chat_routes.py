"""
chat_routes.py — HTTP for the planning chat: send a message, answer questions, approve a plan.

Called by: main.py (mounted under /api/v1)
Calls:     services/chat_service.py, api/deps.py
Tested in: tests/unit/services/test_chat_service.py

Both endpoints answer with a server-sent event stream (text/event-stream); see chat_service.py
for the event names. The stream opens its own database session, because it keeps running after
this function has returned the response.
"""

from functools import partial

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import get_claims, open_user_context
from app.core.security import AuthClaims
from app.schemas.chat_schemas import ChatMessageIn, ResumeIn
from app.services import chat_service

router = APIRouter(prefix="/chat", tags=["chat"])
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


@router.post("")
def send_message(body: ChatMessageIn, claims: AuthClaims = Depends(get_claims)) -> StreamingResponse:
    events = chat_service.stream_message(partial(open_user_context, claims), body)
    return StreamingResponse(events, media_type="text/event-stream", headers=SSE_HEADERS)


@router.post("/{thread_id}/resume")
def resume(thread_id: str, body: ResumeIn, claims: AuthClaims = Depends(get_claims)) -> StreamingResponse:
    events = chat_service.stream_resume(partial(open_user_context, claims), thread_id, body)
    return StreamingResponse(events, media_type="text/event-stream", headers=SSE_HEADERS)
