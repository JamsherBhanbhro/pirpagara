import hmac

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select

from .db import get_db
from .models import AuditLog, Notification, SessionToken, User, now
from .security import sha256_hex

COOKIE = "pp_session"
SAFE = ("GET", "HEAD", "OPTIONS")
ROLES = ("admin", "madrasa", "teacher", "khalifa", "author", "media", "editor")


def _load(request: Request, db):
    tok = request.cookies.get(COOKIE)
    if not tok:
        return None
    s = db.scalar(select(SessionToken).where(SessionToken.token_hash == sha256_hex(tok)))
    if not s or s.expires_at < now():
        return None
    u = db.get(User, s.user_id)
    if not u or u.status != "active":
        return None
    request.state.session = s
    return u


def optional_user(request: Request, db=Depends(get_db)):
    return _load(request, db)


def require_user(request: Request, db=Depends(get_db)):
    u = _load(request, db)
    if not u:
        raise HTTPException(401, "Please log in")
    if request.method not in SAFE:  # CSRF: cookie sessions need the matching header on every change
        if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), request.state.session.csrf):
            raise HTTPException(403, "CSRF token missing or invalid")
    return u


def roles(*allowed):
    def dep(u: User = Depends(require_user)):
        if u.role not in allowed:
            raise HTTPException(403, "Your role is not allowed to do this")
        return u
    return dep


def in_scope(u: User, institution_id) -> bool:
    """Server-side record scope: admins see everything; madrasa admins and teachers only their institution."""
    if u.role == "admin":
        return True
    return u.role in ("madrasa", "teacher") and u.institution_id is not None and u.institution_id == institution_id


def audit(db, actor, action, target="", detail=""):
    db.add(AuditLog(actor_id=getattr(actor, "id", None), action=action, target=target, detail=detail[:2000]))


def notify(db, user_id, text, link=""):
    db.add(Notification(user_id=user_id, text=text[:300], link=link))


def paginate(db, stmt, page, size):
    from sqlalchemy import func
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    return db.scalars(stmt.limit(size).offset((page - 1) * size)).all(), total
