"""
object_storage.py — Keeps uploaded PDFs privately in Cloudflare R2 (S3-compatible), optional.

Called by: services/document_service.py (upload, signed link, delete), services/me_service.py
           (delete my account)
Calls:     boto3 (only when all four R2_* settings are set and R2_ENABLED is not false)
Tested in: tests/unit/integrations/test_object_storage.py (moto; never a real bucket)

Rules:
  * Not configured: `get_object_storage()` returns None and uploads work exactly as before (the
    file itself is not kept, only its text chunks).
  * The bucket is private. The only way to read a file is a signed link from `signed_url`, valid
    for SIGNED_URL_SECONDS, made after the service has checked the document is the user's own.
  * Keys: users/<user id>/documents/<document id>.pdf, so "delete my account" can remove every
    file of one user by prefix.
  * Every R2 failure is raised as StorageError (with the S3 error code only, never credentials or
    URLs) so callers can carry on without the file.
"""

from __future__ import annotations

import uuid
from functools import lru_cache
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings

SIGNED_URL_SECONDS = 300
DELETE_BATCH = 1000  # S3 DeleteObjects takes at most 1000 keys


CLIENT_CONFIG = Config(
    signature_version="s3v4",  # signed links: X-Amz-* query, valid for ExpiresIn seconds
    connect_timeout=5,
    read_timeout=20,
    retries={"max_attempts": 2, "mode": "standard"},
    # Send checksums only when an operation needs them (R2 doesn't take every newer one).
    request_checksum_calculation="when_required",
    response_checksum_validation="when_required",
)


class StorageError(Exception):
    """R2 could not do what was asked. The message holds only the error's kind."""


class ObjectStorage(Protocol):
    def put_pdf(self, key: str, data: bytes) -> None: ...
    def signed_url(self, key: str, filename: str, expires_in: int = SIGNED_URL_SECONDS) -> str: ...
    def delete(self, key: str) -> None: ...
    def delete_prefix(self, prefix: str) -> int: ...


def document_key(user_id: uuid.UUID, document_id: uuid.UUID) -> str:
    return f"users/{user_id}/documents/{document_id}.pdf"


def user_prefix(user_id: uuid.UUID) -> str:
    return f"users/{user_id}/"


def _reason(error: Exception) -> str:
    if isinstance(error, ClientError):
        return str(error.response.get("Error", {}).get("Code", "ClientError"))
    return type(error).__name__


class R2Storage:
    def __init__(self, client: Any, bucket: str) -> None:
        self._s3 = client
        self._bucket = bucket

    def put_pdf(self, key: str, data: bytes) -> None:
        try:
            self._s3.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType="application/pdf")
        except (BotoCoreError, ClientError) as error:
            raise StorageError(_reason(error)) from error

    def signed_url(self, key: str, filename: str, expires_in: int = SIGNED_URL_SECONDS) -> str:
        safe = "".join(c for c in filename if c.isalnum() or c in " ._-()")[:120] or "notes.pdf"
        try:
            return str(
                self._s3.generate_presigned_url(
                    "get_object",
                    Params={
                        "Bucket": self._bucket,
                        "Key": key,
                        "ResponseContentType": "application/pdf",
                        "ResponseContentDisposition": f'inline; filename="{safe}"',
                    },
                    ExpiresIn=expires_in,
                )
            )
        except (BotoCoreError, ClientError) as error:
            raise StorageError(_reason(error)) from error

    def delete(self, key: str) -> None:
        try:
            self._s3.delete_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError) as error:
            raise StorageError(_reason(error)) from error

    def delete_prefix(self, prefix: str) -> int:
        """Delete every object under `prefix`; returns how many were deleted."""
        if not prefix.startswith("users/") or not prefix.endswith("/") or prefix == "users/":
            raise ValueError("delete_prefix only deletes one user's folder")
        deleted = 0
        try:
            pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
            for page in pages:
                keys = [{"Key": item["Key"]} for item in page.get("Contents", [])]
                for start in range(0, len(keys), DELETE_BATCH):
                    batch = keys[start : start + DELETE_BATCH]
                    self._s3.delete_objects(Bucket=self._bucket, Delete={"Objects": batch, "Quiet": True})
                    deleted += len(batch)
        except (BotoCoreError, ClientError) as error:
            raise StorageError(_reason(error)) from error
        return deleted


def build_object_storage(settings: Any) -> ObjectStorage | None:
    if not settings.r2_ready:
        return None
    client = boto3.client(
        "s3",
        endpoint_url=settings.r2_endpoint_url,
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key,
        region_name="auto",  # required by the SDK, not used by R2
        config=CLIENT_CONFIG,
    )
    return R2Storage(client, settings.r2_bucket_name)


@lru_cache
def get_object_storage() -> ObjectStorage | None:
    """The process's one storage client, or None when R2 is not configured."""
    return build_object_storage(get_settings())
