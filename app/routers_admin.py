"""Super Admin: users, access requests, registry (areas, Khalifas), audit log, reports, dashboards."""
import statistics
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from .db import get_db
from .deps import ROLES, audit, require_user, roles
from .models import (AccessRequest, Area, AuditLog, Complaint, Content, Course, Institution, Khalifa, SessionToken, Student, User)
from .routers_auth import user_out
from .routers_complaints import OPEN, overdue
from .routers_org import code
from .security import hash_password, temp_password

router = APIRouter(prefix="/api/admin")
adm = roles("admin")


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    full_name: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40, pattern=r"^[0-9+() -]*$")
    role: Literal["admin", "madrasa", "teacher", "khalifa", "author", "media", "editor"]
    institution_id: int | None = None
    khalifa_id: int | None = None


def make_user(db, body, actor):
    if body.role in ("madrasa", "teacher") and not body.institution_id and body.role == "teacher":
        raise HTTPException(400, "Teachers need an institution scope")
    if body.role == "khalifa" and not body.khalifa_id:
        raise HTTPException(400, "Khalifa users need a Khalifa record")
    if db.scalar(select(User).where((User.username == body.username.lower()) | (User.email == body.email.lower()))):
        raise HTTPException(409, "Username or email already exists")
    pw = temp_password()
    u = User(username=body.username.lower(), email=body.email.lower(), full_name=body.full_name, phone=body.phone, role=body.role,
             institution_id=body.institution_id, khalifa_id=body.khalifa_id, password_hash=hash_password(pw), status="active")
    db.add(u)
    audit(db, actor, "user_create", body.username, body.role)
    return u, pw


@router.post("/users")
def create_user(body: UserIn, actor=Depends(adm), db=Depends(get_db)):
    u, pw = make_user(db, body, actor)
    db.commit()
    return {"user": user_out(u), "temporary_password": pw, "note": "Shown once. Ask the user to change it at first login."}


@router.get("/users")
def users(actor=Depends(adm), db=Depends(get_db)):
    return [user_out(u) | {"status": u.status} for u in db.scalars(select(User).order_by(User.id))]


class UserPatch(BaseModel):
    phone: str | None = Field(default=None, max_length=40, pattern=r"^[0-9+() -]*$")
    status: Literal["active", "suspended"] | None = None
    institution_id: int | None = None
    khalifa_id: int | None = None
    role: Literal["admin", "madrasa", "teacher", "khalifa", "author", "media", "editor"] | None = None


@router.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, actor=Depends(adm), db=Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Not found")
    if uid == actor.id and (body.status == "suspended" or (body.role and body.role != "admin")):
        raise HTTPException(400, "You cannot demote or suspend yourself")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(u, k, v)
    if body.status == "suspended" or body.role:  # end all sessions when access changes
        for s in db.scalars(select(SessionToken).where(SessionToken.user_id == uid)):
            db.delete(s)
    audit(db, actor, "user_update", str(uid), str(body.model_dump(exclude_unset=True)))
    db.commit()
    return user_out(u) | {"status": u.status}


@router.post("/users/{uid}/reset-password")
def reset_password(uid: int, actor=Depends(adm), db=Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Not found")
    pw = temp_password()
    u.password_hash, u.failed_logins, u.locked_until = hash_password(pw), 0, None
    for s in db.scalars(select(SessionToken).where(SessionToken.user_id == uid)):
        db.delete(s)
    audit(db, actor, "password_reset", str(uid))
    db.commit()
    return {"temporary_password": pw}


@router.get("/access-requests")
def access_requests(actor=Depends(adm), db=Depends(get_db)):
    return [{"id": r.id, "name": r.name, "email": r.email, "role": r.role_requested, "message": r.message, "status": r.status,
             "at": r.created_at.isoformat()} for r in db.scalars(select(AccessRequest).order_by(AccessRequest.id.desc()))]


class DecideIn(BaseModel):
    approve: bool
    username: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.-]{3,60}$")
    institution_id: int | None = None
    khalifa_id: int | None = None


@router.post("/access-requests/{rid}/decide")
def decide(rid: int, body: DecideIn, actor=Depends(adm), db=Depends(get_db)):
    r = db.get(AccessRequest, rid)
    if not r or r.status != "Pending":
        raise HTTPException(404, "Not found or already decided")
    if not body.approve:
        r.status = "Rejected"
        audit(db, actor, "access_rejected", str(rid))
        db.commit()
        return {"status": r.status}
    u, pw = make_user(db, UserIn(username=body.username or r.email.split("@")[0], email=r.email, full_name=r.name, role=r.role_requested,
                                 institution_id=body.institution_id, khalifa_id=body.khalifa_id), actor)
    r.status = "Approved"
    db.commit()
    return {"status": r.status, "user": user_out(u), "temporary_password": pw}


class AreaIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    district: str = Field(default="", max_length=120)


@router.post("/areas")
def add_area(body: AreaIn, actor=Depends(adm), db=Depends(get_db)):
    if db.scalar(select(Area).where(Area.name == body.name)):
        raise HTTPException(409, "Area exists")
    a = Area(**body.model_dump())
    db.add(a)
    audit(db, actor, "area_create", body.name)
    db.commit()
    return {"id": a.id}


class KhalifaIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    area_id: int
    village: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=120)
    contact_public: str = Field(default="", max_length=200)


@router.post("/khalifas")
def add_khalifa(body: KhalifaIn, actor=Depends(adm), db=Depends(get_db)):
    if not db.get(Area, body.area_id):
        raise HTTPException(400, "Unknown area")
    k = Khalifa(**body.model_dump(), code=code("KH"), status="Published")
    db.add(k)
    audit(db, actor, "khalifa_create", body.name)
    db.commit()
    return {"id": k.id, "code": k.code}


@router.patch("/khalifas/{kid}")
def patch_khalifa(kid: int, status: Literal["Published", "Archived"], actor=Depends(adm), db=Depends(get_db)):
    k = db.get(Khalifa, kid)
    if not k:
        raise HTTPException(404, "Not found")
    k.status = status
    audit(db, actor, "khalifa_status", str(kid), status)
    db.commit()
    return {"id": kid, "status": status}


@router.get("/audit")
def audit_log(limit: int = Query(100, le=500), actor=Depends(adm), db=Depends(get_db)):
    return [{"id": a.id, "actor_id": a.actor_id, "action": a.action, "target": a.target, "detail": a.detail, "at": a.created_at.isoformat()}
            for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))]


@router.get("/reports/complaints")
def report(actor=Depends(adm), db=Depends(get_db)):
    """Aggregates only: no names, contacts or descriptions."""
    cs = db.scalars(select(Complaint)).all()
    by = lambda f: {k: sum(1 for c in cs if f(c) == k) for k in {f(c) for c in cs}}
    kh = {k.id: k.name for k in db.scalars(select(Khalifa))}
    ar = {a.id: a.name for a in db.scalars(select(Area))}
    hrs = [(c.resolved_at - c.created_at).total_seconds() / 3600 for c in cs if c.resolved_at]
    return {"total": len(cs), "open": sum(c.status in OPEN for c in cs), "closed": sum(c.status in ("Resolved", "Closed") for c in cs),
            "overdue": sum(overdue(c) for c in cs), "by_status": by(lambda c: c.status),
            "by_khalifa": by(lambda c: kh.get(c.assigned_khalifa_id, "Central desk")),
            "by_area": by(lambda c: ar.get(c.area_id, "Unspecified")),
            "avg_resolution_hours": round(statistics.mean(hrs), 1) if hrs else None}


dash = APIRouter(prefix="/api")


@dash.get("/dashboard")
def dashboard(u: User = Depends(require_user), db=Depends(get_db)):
    cnt = lambda st: db.scalar(select(func.count()).select_from(st.subquery()))
    d = {"role": u.role}
    if u.role == "admin":
        d |= {"pending_reviews": cnt(select(Content.id).where(Content.status == "Submitted")) + cnt(select(Institution.id).where(
            (Institution.status == "Submitted") | (Institution.pending_review == True))) + cnt(select(Course.id).where(Course.status == "Submitted")),  # noqa: E712
              "new_complaints": cnt(select(Complaint.id).where(Complaint.status == "Received")),
              "open_complaints": cnt(select(Complaint.id).where(Complaint.status.in_(OPEN))),
              "institutions": cnt(select(Institution.id).where(Institution.status == "Published")),
              "students": cnt(select(Student.id).where(Student.active == True)), "users": cnt(select(User.id)),  # noqa: E712
              "published_content": cnt(select(Content.id).where(Content.status == "Published"))}
    elif u.role == "khalifa":
        d["assigned_complaints"] = cnt(select(Complaint.id).where(Complaint.assigned_khalifa_id == u.khalifa_id, Complaint.status.in_(OPEN)))
        d["unacknowledged"] = cnt(select(Complaint.id).where(Complaint.assigned_khalifa_id == u.khalifa_id, Complaint.status == "Assigned"))
    elif u.role in ("madrasa", "teacher"):
        d["students"] = cnt(select(Student.id).where(Student.institution_id == (u.institution_id or -1), Student.active == True))  # noqa: E712
    else:
        d["my_submissions"] = cnt(select(Content.id).where(Content.owner_id == u.id))
        d["needs_changes"] = cnt(select(Content.id).where(Content.owner_id == u.id, Content.status == "Changes Requested"))
    return d
