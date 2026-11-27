from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_, select

from .config import settings
from .db import get_db
from .deps import COOKIE, ROLES, audit, optional_user, require_user
from .models import AccessRequest, Notification, SessionToken, User, now
from .security import (DUMMY_HASH, check_password_strength, client_ip, hash_password, limiter, new_token,
                       sha256_hex, verify_password)

router = APIRouter(prefix="/api")


def user_out(u):
    return {"id": u.id, "username": u.username, "email": u.email, "full_name": u.full_name, "phone": u.phone, "role": u.role,
            "institution_id": u.institution_id, "khalifa_id": u.khalifa_id}


class LoginIn(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=200)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db=Depends(get_db)):
    limiter.check("login:" + client_ip(request), settings.rate_login, 60)
    ident = body.username.strip().lower()
    u = db.scalar(select(User).where(or_(User.username == ident, User.email == ident)))
    if u and u.locked_until and u.locked_until > now():
        raise HTTPException(423, "Account temporarily locked after repeated failures. Try again later.")
    ok = verify_password(body.password, u.password_hash if u else DUMMY_HASH) and u is not None and u.status == "active"
    if not ok:
        if u:
            u.failed_logins += 1
            if u.failed_logins >= settings.lock_attempts:
                u.locked_until = now() + timedelta(minutes=settings.lock_minutes)
                u.failed_logins = 0
            audit(db, u, "login_failed", "user:%s" % u.id)
            db.commit()
        raise HTTPException(401, "Invalid username or password, or account not active")
    u.failed_logins, u.locked_until = 0, None
    tok, csrf = new_token(), new_token()
    db.add(SessionToken(user_id=u.id, token_hash=sha256_hex(tok), csrf=csrf,
                        expires_at=now() + timedelta(hours=settings.session_hours)))
    audit(db, u, "login", "user:%s" % u.id)
    db.commit()
    response.set_cookie(COOKIE, tok, httponly=True, secure=settings.cookie_secure, samesite="lax",
                        max_age=settings.session_hours * 3600, path="/")
    return {"user": user_out(u), "csrf": csrf}


@router.post("/auth/logout")
def logout(request: Request, response: Response, u=Depends(require_user), db=Depends(get_db)):
    db.delete(request.state.session)
    audit(db, u, "logout")
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request, u=Depends(optional_user)):
    return {"user": user_out(u), "csrf": request.state.session.csrf} if u else {"user": None}


class ProfileIn(BaseModel):
    phone: str = Field(default="", max_length=40, pattern=r"^[0-9+() -]*$")
    full_name: str | None = Field(default=None, max_length=200)


@router.patch("/auth/me")
def update_profile(body: ProfileIn, u=Depends(require_user), db=Depends(get_db)):
    u.phone = body.phone.strip()
    if body.full_name is not None:
        u.full_name = body.full_name.strip()
    audit(db, u, "profile_updated")
    db.commit()
    return user_out(u)


class PwIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=200)


@router.post("/auth/change-password")
def change_password(body: PwIn, request: Request, u=Depends(require_user), db=Depends(get_db)):
    if not verify_password(body.current_password, u.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    check_password_strength(body.new_password)
    u.password_hash = hash_password(body.new_password)
    for s in db.scalars(select(SessionToken).where(SessionToken.user_id == u.id)).all():
        if s.id != request.state.session.id:
            db.delete(s)
    audit(db, u, "password_changed")
    db.commit()
    return {"ok": True}


class AccessIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    role_requested: str = Field(max_length=30)
    message: str = Field(default="", max_length=1000)


@router.post("/access-requests")
def access_request(body: AccessIn, request: Request, db=Depends(get_db)):
    """Public registration only REQUESTS access. It never grants a role."""
    limiter.check("access:" + client_ip(request), 5, 3600)
    if body.role_requested not in ROLES:
        raise HTTPException(400, "Unknown role")
    db.add(AccessRequest(name=body.name, email=body.email.lower(), role_requested=body.role_requested, message=body.message))
    db.commit()
    return {"ok": True, "message": "Request received. A Super Admin must approve it."}


@router.get("/me/notifications")
def notifications(u=Depends(require_user), db=Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == u.id).order_by(Notification.id.desc()).limit(50)).all()
    return [{"id": n.id, "text": n.text, "link": n.link, "read": n.is_read, "at": n.created_at.isoformat()} for n in rows]


@router.post("/me/notifications/read")
def notifications_read(u=Depends(require_user), db=Depends(get_db)):
    for n in db.scalars(select(Notification).where(Notification.user_id == u.id, Notification.is_read == False)).all():  # noqa: E712
        n.is_read = True
    db.commit()
    return {"ok": True}
