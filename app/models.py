"""Database schema. Times are naive UTC. Content kinds share one table (book, audio, video, article, news, event)."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def S(n, **k):
    return mapped_column(String(n), **k)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = S(60, unique=True, index=True)
    email: Mapped[str] = S(200, unique=True, index=True)
    full_name: Mapped[str] = S(200, default="")
    phone: Mapped[str] = S(40, default="")
    password_hash: Mapped[str] = S(300)
    role: Mapped[str] = S(20, index=True)  # admin madrasa teacher khalifa author media editor
    status: Mapped[str] = S(20, default="active")  # active pending suspended
    institution_id: Mapped[int | None] = mapped_column(ForeignKey("institutions.id"), nullable=True)
    khalifa_id: Mapped[int | None] = mapped_column(ForeignKey("khalifas.id"), nullable=True)
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class SessionToken(Base):
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = S(64, unique=True)
    csrf: Mapped[str] = S(64)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AccessRequest(Base):
    __tablename__ = "access_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = S(200)
    email: Mapped[str] = S(200)
    role_requested: Mapped[str] = S(30)
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = S(20, default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Area(Base):
    __tablename__ = "areas"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = S(120, unique=True)
    district: Mapped[str] = S(120, default="")


class Khalifa(Base):
    __tablename__ = "khalifas"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = S(30, unique=True)
    name: Mapped[str] = S(200, index=True)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    village: Mapped[str] = S(120, default="")
    district: Mapped[str] = S(120, default="")
    province: Mapped[str] = S(120, default="Sindh")
    contact_public: Mapped[str] = S(200, default="")
    status: Mapped[str] = S(20, default="Published")  # Published | Archived
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Institution(Base):
    __tablename__ = "institutions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = S(30, unique=True)
    name: Mapped[str] = S(200, index=True)
    type: Mapped[str] = S(20)  # Madrasa | Mosque
    address: Mapped[str] = S(300, default="")
    village: Mapped[str] = S(120, default="")
    district: Mapped[str] = S(120, default="", index=True)
    province: Mapped[str] = S(120, default="Sindh")
    description: Mapped[str] = mapped_column(Text, default="")
    facilities: Mapped[str] = mapped_column(Text, default="")
    contact_public: Mapped[str] = S(200, default="")
    registration_date: Mapped[str] = S(20, default="")
    khalifa_id: Mapped[int | None] = mapped_column(ForeignKey("khalifas.id"), nullable=True)
    status: Mapped[str] = S(30, default="Draft", index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", use_alter=True, name="fk_institutions_owner"), nullable=True)
    pending_changes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    pending_review: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class Student(Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = S(30, unique=True)
    name: Mapped[str] = S(200, index=True)
    institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id"), index=True)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    level: Mapped[str] = S(60, default="")
    enrolled_on: Mapped[str] = S(20, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    guardian_contact: Mapped[str] = S(200, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = S(30, unique=True)
    title: Mapped[str] = S(200, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id"), index=True)
    instructor: Mapped[str] = S(200, default="")
    level: Mapped[str] = S(60, default="")
    language: Mapped[str] = S(60, default="")
    duration: Mapped[str] = S(60, default="")
    timetable: Mapped[str] = S(200, default="")
    eligibility: Mapped[str] = S(300, default="")
    capacity: Mapped[int | None] = mapped_column(nullable=True)
    status: Mapped[str] = S(30, default="Draft", index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class FileAsset(Base):
    __tablename__ = "files"
    id: Mapped[int] = mapped_column(primary_key=True)
    storage_key: Mapped[str] = S(120, unique=True)
    original_name: Mapped[str] = S(255)
    content_type: Mapped[str] = S(100)
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = S(64)
    purpose: Mapped[str] = S(20)
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    private: Mapped[bool] = mapped_column(Boolean, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Content(Base):
    __tablename__ = "content"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = S(20, index=True)  # book audio video article news event
    title: Mapped[str] = S(250, index=True)
    author: Mapped[str] = S(200, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = S(100, default="", index=True)
    language: Mapped[str] = S(40, default="")
    year: Mapped[int | None] = mapped_column(nullable=True)
    event_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    venue: Mapped[str] = S(200, default="")
    district: Mapped[str] = S(120, default="")
    organizer: Mapped[str] = S(200, default="")
    khalifa_id: Mapped[int | None] = mapped_column(ForeignKey("khalifas.id"), nullable=True)
    source: Mapped[str] = S(300, default="")
    rights: Mapped[str] = S(300, default="")
    external_url: Mapped[str] = S(500, default="")
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"), nullable=True)
    cover_file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"), nullable=True)
    status: Mapped[str] = S(30, default="Draft", index=True)  # Draft Submitted Changes Requested Rejected Published Archived Cancelled
    review_note: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class IdentityRecord(Base):
    __tablename__ = "identity_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = S(30, unique=True)
    id_type: Mapped[str] = S(20)  # Student Teacher Khalifa Institution Staff
    holder_name: Mapped[str] = S(200, index=True)
    sensitive_number: Mapped[str] = S(100, default="")
    institution_id: Mapped[int | None] = mapped_column(ForeignKey("institutions.id"), nullable=True)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), nullable=True)
    issued_on: Mapped[str] = S(20, default="")
    expires_on: Mapped[str] = S(20, default="")
    status: Mapped[str] = S(20, default="Active")
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"), nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ReviewAction(Base):
    __tablename__ = "review_actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    target_type: Mapped[str] = S(20, index=True)
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = S(20)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Complaint(Base):
    __tablename__ = "complaints"
    id: Mapped[int] = mapped_column(primary_key=True)  # internal only, never exposed
    ref: Mapped[str] = S(30, unique=True, index=True)
    secret_hash: Mapped[str] = S(64)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), nullable=True, index=True)
    selected_khalifa_id: Mapped[int | None] = mapped_column(ForeignKey("khalifas.id"), nullable=True)
    assigned_khalifa_id: Mapped[int | None] = mapped_column(ForeignKey("khalifas.id"), nullable=True, index=True)
    concerns_khalifa: Mapped[bool] = mapped_column(Boolean, default=False)
    institution_id: Mapped[int | None] = mapped_column(ForeignKey("institutions.id"), nullable=True)
    subject: Mapped[str] = S(200)
    category: Mapped[str] = S(60)
    description: Mapped[str] = mapped_column(Text)
    contact: Mapped[str] = S(200, default="")
    status: Mapped[str] = S(30, default="Received", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class ComplaintAssignment(Base):
    __tablename__ = "complaint_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    khalifa_id: Mapped[int | None] = mapped_column(ForeignKey("khalifas.id"), nullable=True)
    by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ComplaintMessage(Base):
    __tablename__ = "complaint_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    author_type: Mapped[str] = S(12)  # staff | complainant
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ComplaintStatusHistory(Base):
    __tablename__ = "complaint_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = S(30)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = S(300)
    link: Mapped[str] = S(200, default="")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = S(60, index=True)
    target: Mapped[str] = S(100, default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
