"""File storage. 'local' for development, 's3' for Cloudflare R2 / Backblaze B2 / AWS S3 (any S3-compatible API)."""
import os
import re
import shutil

from .config import settings


class LocalStorage:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    def _path(self, key):
        if not re.fullmatch(r"[a-f0-9]{32}", key):
            raise ValueError("bad key")
        return os.path.join(self.root, key)

    def put(self, key, fileobj):
        fileobj.seek(0)
        with open(self._path(key), "wb") as out:
            shutil.copyfileobj(fileobj, out, 1024 * 1024)

    def local_path(self, key):
        return self._path(key)

    def url(self, key, name, content_type, inline, ttl=300):
        return None  # served by the app


class S3Storage:
    def __init__(self):
        import boto3
        from botocore.config import Config
        self.bucket = settings.s3_bucket
        # SigV4 is required by Cloudflare R2 and current for S3/B2 presigned links
        cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})
        self.c = boto3.client("s3", endpoint_url=settings.s3_endpoint or None, region_name=settings.s3_region, config=cfg,
                              aws_access_key_id=settings.s3_key, aws_secret_access_key=settings.s3_secret)

    def put(self, key, fileobj):
        fileobj.seek(0)
        self.c.upload_fileobj(fileobj, self.bucket, key)

    def local_path(self, key):
        return None

    def url(self, key, name, content_type, inline, ttl=300):
        disp = ("inline" if inline else "attachment") + '; filename="%s"' % re.sub(r'[^A-Za-z0-9._-]', "_", name)
        return self.c.generate_presigned_url("get_object", ExpiresIn=ttl, Params={
            "Bucket": self.bucket, "Key": key, "ResponseContentType": content_type, "ResponseContentDisposition": disp})


_store = None


def get_storage():
    global _store
    if _store is None:
        _store = S3Storage() if settings.storage_backend == "s3" else LocalStorage(settings.local_storage_dir)
    return _store
