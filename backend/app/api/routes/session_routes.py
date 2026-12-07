"""
session_routes.py — HTTP for planned work sessions: drag/resize, and done / partial / missed.

Called by: the frontend (src/api/pilotApi.ts -> sessionsApi)
Calls:     services/replan_service.py
Tested in: tests/integration/test_replan_flow.py

  PATCH /api/v1/sessions/{id}        move or resize (the session is pinned where the user put it)
  POST  /api/v1/sessions/{id}/mark   done | partial | missed; missed work gets a re-plan proposal
"""

import uuid

from fastapi import APIRouter, Depends

from app.api.deps import get_user_context
from app.core.user_context import UserContext
from app.schemas.replan_schemas import SessionMark, SessionMove, SessionUpdatedOut
from app.services import replan_service

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.patch("/{session_id}", response_model=SessionUpdatedOut)
def move_session(
    session_id: uuid.UUID, move: SessionMove, ctx: UserContext = Depends(get_user_context)
) -> SessionUpdatedOut:
    return replan_service.move_session(ctx, session_id, move)


@router.post("/{session_id}/mark", response_model=SessionUpdatedOut)
def mark_session(
    session_id: uuid.UUID, mark: SessionMark, ctx: UserContext = Depends(get_user_context)
) -> SessionUpdatedOut:
    return replan_service.mark_session(ctx, session_id, mark)
