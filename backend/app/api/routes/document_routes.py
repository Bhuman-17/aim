"""
document_routes.py — HTTP for the user's notes (PDF uploads). No business logic here.

Called by: main.py (mounted under /api/v1)
Calls:     services/document_service.py, api/deps.py
Tested in: tests/integration/test_documents.py

  POST    /api/v1/documents            multipart: file (PDF) [+ goal_id]; read, chunked, embedded; with a
                                       goal_id, a file clearly about something else is kept in the Library
                                       and the answer's `relevance` says so
  GET     /api/v1/documents            your notes, newest first
  PATCH   /api/v1/documents/{id}       {goal_id}: attach your own file to a plan ("Use it anyway")
  GET     /api/v1/documents/{id}/file  a 5-minute signed link to your OWN kept PDF (R2); 404 otherwise
  DELETE  /api/v1/documents/{id}       deletes the document, its chunks and its kept PDF

The upload opens its own short database transactions (see document_service.upload), so no
transaction is held while the PDF is embedded.
"""

import uuid
from functools import partial

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status

from app.api.deps import get_claims, get_user_context, open_user_context
from app.core.security import AuthClaims
from app.core.user_context import UserContext
from app.schemas.document_schemas import AttachDocumentIn, DocumentFileOut, DocumentOut
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    goal_id: uuid.UUID | None = Form(default=None),
    claims: AuthClaims = Depends(get_claims),
) -> DocumentOut:
    data = file.file.read(document_service.MAX_UPLOAD_BYTES + 1)
    return document_service.upload(partial(open_user_context, claims), file.filename or "", data, goal_id)


@router.get("", response_model=list[DocumentOut])
def list_documents(ctx: UserContext = Depends(get_user_context)) -> list[DocumentOut]:
    return document_service.list_documents(ctx)


@router.patch("/{document_id}", response_model=DocumentOut)
def attach_document(
    document_id: uuid.UUID, body: AttachDocumentIn, ctx: UserContext = Depends(get_user_context)
) -> DocumentOut:
    return document_service.attach_to_goal(ctx, document_id, body.goal_id)


@router.get("/{document_id}/file", response_model=DocumentFileOut)
def document_file(document_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> DocumentFileOut:
    return document_service.file_url(ctx, document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: uuid.UUID, ctx: UserContext = Depends(get_user_context)) -> Response:
    document_service.delete_document(ctx, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
