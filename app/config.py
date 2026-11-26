import os


def _b(name, default):
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes")


def _db(url):
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


class Settings:
    def __init__(self):
        e = os.getenv
        self.database_url = _db(e("DATABASE_URL", "sqlite:///./pirpagara.db"))
        self.session_hours = int(e("SESSION_HOURS", "8"))
        self.cookie_secure = _b("COOKIE_SECURE", False)  # set true behind HTTPS
        self.storage_backend = e("STORAGE_BACKEND", "local")  # local | s3 (R2, B2, AWS)
        self.local_storage_dir = e("LOCAL_STORAGE_DIR", "./storage")
        self.s3_bucket, self.s3_endpoint = e("S3_BUCKET", ""), e("S3_ENDPOINT_URL", "")
        self.s3_key, self.s3_secret = e("S3_ACCESS_KEY_ID", ""), e("S3_SECRET_ACCESS_KEY", "")
        self.s3_region = e("S3_REGION", "auto")
        self.max_upload_mb = int(e("MAX_UPLOAD_MB", "200"))
        self.allow_self_approve = _b("ALLOW_SELF_APPROVE", False)
        self.auto_create_tables = _b("AUTO_CREATE_TABLES", True)  # production: use alembic instead
        self.rate_login = int(e("RATE_LOGIN_PER_MIN", "10"))
        self.rate_complaint = int(e("RATE_COMPLAINT_PER_HOUR", "10"))
        self.rate_track = int(e("RATE_TRACK_PER_MIN", "30"))
        self.sla_ack_hours = int(e("SLA_ACK_HOURS", "48"))
        self.sla_resolve_days = int(e("SLA_RESOLVE_DAYS", "14"))
        self.lock_attempts, self.lock_minutes = 5, 15


settings = Settings()
