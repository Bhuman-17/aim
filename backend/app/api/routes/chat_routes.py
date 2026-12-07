"""
chat_routes.py — HTTP for the planning chat: send a message, answer questions, approve a plan.

Called by: main.py (mounted under /api/v1)
Calls:     services/chat_service.py, api/deps.py
Tested in: tests/unit/services/test_chat_service.py

GET /chat/{thread_id} returns the conversation so far (after a page refresh).
The two POST endpoints answer with a server-sent event stream (text/event-stream); see chat_service.py
for the event names. The stream opens its own database session, because it keeps running after
this function has returned the response.
"""

from functools import partial

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import get_claims, get_user_context, open_user_context
from app.core.security import AuthClaims
from app.core.user_context import UserContext
from app.schemas.chat_schemas import ChatHistoryOut, ChatMessageIn, ResumeIn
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


@router.get("/{thread_id}", response_model=ChatHistoryOut)
def history(thread_id: str, ctx: UserContext = Depends(get_user_context)) -> ChatHistoryOut:
    return chat_service.get_history(ctx, thread_id)
