"""
The private PDF store (integrations/object_storage.py) against moto's in-memory S3: no real R2.
"""

import uuid
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
from moto import mock_aws

from app.integrations.object_storage import (
    CLIENT_CONFIG,
    R2Storage,
    StorageError,
    document_key,
    user_prefix,
)

BUCKET = "aim-uploads"


@pytest.fixture()
def s3():
    with mock_aws():
        client = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test",  # noqa: S106 (moto's fake credentials)
            config=CLIENT_CONFIG,  # the same signing and checksum settings as the real R2 client
        )
        client.create_bucket(Bucket=BUCKET)
        yield client


def test_keys_are_per_user_and_per_document():
    user, doc = uuid.uuid4(), uuid.uuid4()
    assert document_key(user, doc) == f"users/{user}/documents/{doc}.pdf"
    assert document_key(user, doc).startswith(user_prefix(user))


def test_put_sign_and_delete(s3):
    store = R2Storage(s3, BUCKET)
    key = document_key(uuid.uuid4(), uuid.uuid4())
    store.put_pdf(key, b"%PDF-1.4 fake")
    head = s3.head_object(Bucket=BUCKET, Key=key)
    assert head["ContentType"] == "application/pdf"

    url = store.signed_url(key, 'Bio "notes"\r\n.pdf', 300)
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert key in parts.path
    assert query["X-Amz-Expires"] == ["300"]
    assert query["response-content-type"] == ["application/pdf"]
    disposition = query["response-content-disposition"][0]
    assert disposition.startswith("inline;") and "\r" not in disposition and '"Bio notes.pdf"' in disposition

    store.delete(key)
    assert s3.list_objects_v2(Bucket=BUCKET).get("KeyCount") == 0


def test_delete_prefix_removes_only_that_users_files(s3):
    store = R2Storage(s3, BUCKET)
    alice, bob = uuid.uuid4(), uuid.uuid4()
    for _ in range(3):
        store.put_pdf(document_key(alice, uuid.uuid4()), b"%PDF a")
    bobs = document_key(bob, uuid.uuid4())
    store.put_pdf(bobs, b"%PDF b")
    assert store.delete_prefix(user_prefix(alice)) == 3
    left = [o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET)["Contents"]]
    assert left == [bobs]


@pytest.mark.parametrize("prefix", ["", "users/", "users/x", "other/x/"])
def test_delete_prefix_refuses_anything_but_one_users_folder(s3, prefix):
    with pytest.raises(ValueError):
        R2Storage(s3, BUCKET).delete_prefix(prefix)


def test_failures_become_storage_errors_without_secrets(s3):
    store = R2Storage(s3, "no-such-bucket")
    with pytest.raises(StorageError) as caught:
        store.put_pdf("users/x/documents/y.pdf", b"%PDF")
    assert str(caught.value) == "NoSuchBucket"
