"""The S3 path (Cloudflare R2 / Backblaze B2 / AWS) exercised against an in-process mock S3."""
import io
import uuid

import boto3
from moto import mock_aws

from app.config import settings
from app import storage


@mock_aws
def test_s3_put_and_presigned_download(monkeypatch):
    monkeypatch.setattr(settings, "s3_bucket", "media-test")
    monkeypatch.setattr(settings, "s3_endpoint", "")
    monkeypatch.setattr(settings, "s3_region", "us-east-1")
    monkeypatch.setattr(settings, "s3_key", "test")
    monkeypatch.setattr(settings, "s3_secret", "test")
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="media-test")
    st = storage.S3Storage()
    key = uuid.uuid4().hex
    st.put(key, io.BytesIO(b"%PDF-1.4 hello"))
    url = st.url(key, "my book.pdf", "application/pdf", inline=True, ttl=120)
    assert "X-Amz-Signature" in url and "X-Amz-Expires=120" in url  # SigV4, short-lived
    obj = boto3.client("s3", region_name="us-east-1").get_object(Bucket="media-test", Key=key)
    assert obj["Body"].read() == b"%PDF-1.4 hello"
