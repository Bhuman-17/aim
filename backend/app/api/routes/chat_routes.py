"""
chat_routes.py — HTTP for the planning chat: send a message, answer questions, approve a plan.

Called by: main.py (mounted under /api/v1)
Calls:     services/chat_service.py, api/deps.py
Tested in: tests/unit/services/test_chat_service.py

GET /chat/{thread_id} returns the conversation so far (after a page refresh), with its transcript.
Past chats (migration 0016): GET /chats?q= lists and searches them, PATCH /chats/{thread_id} renames,
DELETE /chats/{thread_id} deletes one (title, transcript and checkpoints).
The two POST endpoints answer with a server-sent event stream (text/event-stream); see chat_service.py
for the event names. The stream opens its own database session, because it keeps running after
this function has returned the response.
"""

from functools import partial

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse

from app.api.deps import get_claims, get_user_context, open_user_context
from app.core.security import AuthClaims
from app.core.user_context import UserContext
from app.schemas.chat_schemas import ChatHistoryOut, ChatMessageIn, ChatRenameIn, ChatSummaryOut, ResumeIn
from app.services import chat_history_service, chat_service

router = APIRouter(prefix="/chat", tags=["chat"])
chats_router = APIRouter(prefix="/chats", tags=["chat"])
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


@chats_router.get("", response_model=list[ChatSummaryOut])
def list_chats(
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=200),
    ctx: UserContext = Depends(get_user_context),
) -> list[ChatSummaryOut]:
    return chat_history_service.list_chats(ctx, q, limit)


@chats_router.patch("/{thread_id}", response_model=ChatSummaryOut)
def rename_chat(
    thread_id: str, body: ChatRenameIn, ctx: UserContext = Depends(get_user_context)
) -> ChatSummaryOut:
    return chat_history_service.rename(ctx, thread_id, body.title)


@chats_router.delete("/{thread_id}", status_code=204)
def delete_chat(thread_id: str, ctx: UserContext = Depends(get_user_context)) -> Response:
    chat_service.delete_chat(ctx, thread_id)
    return Response(status_code=204)
