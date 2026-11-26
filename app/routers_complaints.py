"""Complaints: public submission and tracking (reference + secret), and scoped staff handling."""
import hmac
import secrets
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from .config import settings
from .db import get_db
from .deps import audit, notify, require_user, roles
from .models import (Area, Complaint, ComplaintAssignment, ComplaintMessage, ComplaintStatusHistory, Khalifa, User, now)
from .security import client_ip, limiter, sha256_hex

router = APIRouter(prefix="/api")
OPEN = ("Received", "Assigned", "Acknowledged", "In Progress", "Awaiting Information", "Resolution Proposed", "Escalated", "Reopened")
CATEGORIES = ("Service", "Conduct", "Facilities", "Other")

# status -> {next status: roles allowed}. "Resolved" needs admin review, and only after a resolution was proposed.
FLOW = {
    "Received": {"Acknowledged": ("admin",), "In Progress": ("admin",), "Escalated": ("admin",), "Rejected": ("admin",)},
    "Assigned": {"Acknowledged": ("khalifa", "admin"), "Escalated": ("admin",), "Rejected": ("admin",)},
    "Acknowledged": {"In Progress": ("khalifa", "admin"), "Awaiting Information": ("khalifa", "admin"),
                     "Resolution Proposed": ("khalifa", "admin"), "Escalated": ("admin",), "Rejected": ("admin",)},
    "In Progress": {"Awaiting Information": ("khalifa", "admin"), "Resolution Proposed": ("khalifa", "admin"), "Escalated": ("admin",)},
    "Awaiting Information": {"In Progress": ("khalifa", "admin"), "Resolution Proposed": ("khalifa", "admin"), "Escalated": ("admin",)},
    "Resolution Proposed": {"Resolved": ("admin",), "In Progress": ("admin",), "Escalated": ("admin",)},
    "Resolved": {"Closed": ("admin",), "Reopened": ("admin",)},
    "Closed": {"Reopened": ("admin",)},
    "Escalated": {"In Progress": ("admin",), "Rejected": ("admin",)},
    "Reopened": {"Acknowledged": ("khalifa", "admin"), "In Progress": ("khalifa", "admin"), "Escalated": ("admin",)},
    "Rejected": {"Reopened": ("admin",)},
}


def hist(db, c, status, actor, note=""):
    db.add(ComplaintStatusHistory(complaint_id=c.id, status=status, actor_id=getattr(actor, "id", None), note=note))


# ---------------------------------------------------------------- public
class ComplaintIn(BaseModel):
    area_id: int | None = None
    khalifa_id: int | None = None
    concerns_khalifa: bool = False
    institution_id: int | None = None
    subject: str = Field(min_length=3, max_length=200)
    category: Literal["Service", "Conduct", "Facilities", "Other"]
    description: str = Field(min_length=10, max_length=5000)
    contact: str = Field(default="", max_length=200)
    consent: bool


@router.post("/complaints")
def submit(body: ComplaintIn, request: Request, db=Depends(get_db)):
    limiter.check("complaint:" + client_ip(request), settings.rate_complaint, 3600)
    if not body.consent:
        raise HTTPException(400, "Consent to the privacy notice is required")
    k = None
    if body.khalifa_id is not None:
        k = db.get(Khalifa, body.khalifa_id)
        if not k or k.status != "Published" or (body.area_id and k.area_id != body.area_id):
            raise HTTPException(400, "Choose a verified Khalifa from the selected area")
    if body.area_id and not db.get(Area, body.area_id):
        raise HTTPException(400, "Unknown area")
    # Complaints about a Khalifa never reach that Khalifa: they go to the central desk for independent review.
    assigned = k.id if (k and not body.concerns_khalifa) else None
    secret = secrets.token_urlsafe(9)
    c = Complaint(ref="PP-" + secrets.token_hex(5).upper(), secret_hash=sha256_hex(secret), area_id=body.area_id,
                  selected_khalifa_id=k.id if k else None, assigned_khalifa_id=assigned, concerns_khalifa=body.concerns_khalifa,
                  institution_id=body.institution_id, subject=body.subject, category=body.category, description=body.description,
                  contact=body.contact, status="Assigned" if assigned else "Received", assigned_at=now() if assigned else None)
    db.add(c)
    db.flush()
    hist(db, c, "Received", None)
    if assigned:
        hist(db, c, "Assigned", None, "Auto-assigned to the selected Khalifa")
    db.add(ComplaintAssignment(complaint_id=c.id, khalifa_id=assigned, by_user_id=None, note="Initial routing"))
    for a in db.scalars(select(User).where(User.role == "admin", User.status == "active")):
        notify(db, a.id, "New complaint received", "#/dash/complaints")
    if assigned:
        for ku in db.scalars(select(User).where(User.khalifa_id == assigned, User.status == "active")):
            notify(db, ku.id, "A complaint was assigned to you", "#/dash/complaints")
    audit(db, None, "complaint_received", c.ref)
    db.commit()
    return {"reference": c.ref, "secret": secret, "submitted_at": c.created_at.isoformat(),
            "note": "Keep both the reference and the secret code. The secret cannot be recovered."}


class TrackIn(BaseModel):
    reference: str = Field(max_length=40)
    secret: str = Field(max_length=60)


def find(db, ref, secret):
    c = db.scalar(select(Complaint).where(Complaint.ref == ref.strip().upper()))
    if not c or not hmac.compare_digest(c.secret_hash, sha256_hex(secret.strip())):
        raise HTTPException(404, "No complaint matches this reference and code")
    return c


@router.post("/complaints/track")
def track(body: TrackIn, request: Request, db=Depends(get_db)):
    limiter.check("track:" + client_ip(request), settings.rate_track, 60)
    c = find(db, body.reference, body.secret)
    msgs = db.scalars(select(ComplaintMessage).where(ComplaintMessage.complaint_id == c.id, ComplaintMessage.is_public == True)  # noqa: E712
                      .order_by(ComplaintMessage.id)).all()
    return {"reference": c.ref, "status": c.status, "submitted_at": c.created_at.isoformat(), "updated_at": c.updated_at.isoformat(),
            "handled_by": "Assigned Khalifa" if c.assigned_khalifa_id else "Central desk",
            "messages": [{"from": m.author_type, "body": m.body, "at": m.created_at.isoformat()} for m in msgs]}


class ReplyIn(TrackIn):
    body: str = Field(min_length=1, max_length=3000)


@router.post("/complaints/track/reply")
def complainant_reply(body: ReplyIn, request: Request, db=Depends(get_db)):
    limiter.check("track:" + client_ip(request), settings.rate_track, 60)
    c = find(db, body.reference, body.secret)
    db.add(ComplaintMessage(complaint_id=c.id, author_type="complainant", is_public=True, body=body.body))
    if c.status == "Awaiting Information":
        c.status = "In Progress"
        hist(db, c, "In Progress", None, "Complainant replied")
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- staff
def visible(u):
    st = select(Complaint)
    return st if u.role == "admin" else st.where(Complaint.assigned_khalifa_id == (u.khalifa_id or -1))


def get_case(db, u, cid):
    c = db.scalar(visible(u).where(Complaint.id == cid))
    if not c:
        raise HTTPException(404, "Not found")  # unrelated users cannot even confirm a case exists
    return c


def overdue(c):
    if c.status in ("Received", "Assigned") and now() - (c.assigned_at or c.created_at) > timedelta(hours=settings.sla_ack_hours):
        return True
    return c.status in OPEN and now() - c.created_at > timedelta(days=settings.sla_resolve_days)


def case_out(db, c, detail=False, u=None):
    k = db.get(Khalifa, c.assigned_khalifa_id) if c.assigned_khalifa_id else None
    sel = db.get(Khalifa, c.selected_khalifa_id) if c.selected_khalifa_id else None
    ar = db.get(Area, c.area_id) if c.area_id else None
    d = {"id": c.id, "ref": c.ref, "subject": c.subject, "category": c.category, "status": c.status, "area": ar.name if ar else "",
         "selected_khalifa": sel.name if sel else None, "assigned_khalifa": k.name if k else "Central desk",
         "assigned_khalifa_id": c.assigned_khalifa_id, "concerns_khalifa": c.concerns_khalifa, "overdue": overdue(c),
         "received": c.created_at.isoformat(), "assigned": c.assigned_at.isoformat() if c.assigned_at else None,
         "acknowledged": c.acknowledged_at.isoformat() if c.acknowledged_at else None,
         "resolved": c.resolved_at.isoformat() if c.resolved_at else None,
         "age_hours": round((now() - c.created_at).total_seconds() / 3600, 1)}
    if detail:
        d["description"], d["contact"] = c.description, c.contact
        d["next"] = [n for n, r in FLOW.get(c.status, {}).items() if u is not None and u.role in r]
        d["messages"] = [{"id": m.id, "from": m.author_type, "public": m.is_public, "body": m.body, "at": m.created_at.isoformat()}
                         for m in db.scalars(select(ComplaintMessage).where(ComplaintMessage.complaint_id == c.id).order_by(ComplaintMessage.id))]
        d["history"] = [{"status": h.status, "note": h.note, "actor_id": h.actor_id, "at": h.created_at.isoformat()}
                        for h in db.scalars(select(ComplaintStatusHistory).where(ComplaintStatusHistory.complaint_id == c.id).order_by(ComplaintStatusHistory.id))]
        d["assignments"] = [{"khalifa_id": a.khalifa_id, "by": a.by_user_id, "note": a.note, "at": a.created_at.isoformat()}
                            for a in db.scalars(select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id).order_by(ComplaintAssignment.id))]
    return d


@router.get("/staff/complaints")
def list_cases(status: str | None = None, area_id: int | None = None, category: str | None = None,
               khalifa_id: int | None = None, only_overdue: bool = False, only_open: bool = False,
               u: User = Depends(roles("admin", "khalifa")), db=Depends(get_db)):
    st = visible(u)
    if status:
        st = st.where(Complaint.status == status)
    if area_id:
        st = st.where(Complaint.area_id == area_id)
    if category:
        st = st.where(Complaint.category == category)
    if khalifa_id and u.role == "admin":
        st = st.where(Complaint.assigned_khalifa_id == khalifa_id)
    if only_open:
        st = st.where(Complaint.status.in_(OPEN))
    rows = [case_out(db, c) for c in db.scalars(st.order_by(Complaint.id.desc()).limit(500))]
    return [r for r in rows if r["overdue"]] if only_overdue else rows


@router.get("/staff/complaints/{cid}")
def case_detail(cid: int, u: User = Depends(roles("admin", "khalifa")), db=Depends(get_db)):
    return case_out(db, get_case(db, u, cid), True, u)


class StatusIn(BaseModel):
    status: str
    note: str = Field(default="", max_length=2000)


@router.post("/staff/complaints/{cid}/status")
def set_status(cid: int, body: StatusIn, u: User = Depends(roles("admin", "khalifa")), db=Depends(get_db)):
    c = get_case(db, u, cid)
    allowed = FLOW.get(c.status, {}).get(body.status)
    if allowed is None:
        raise HTTPException(409, "Cannot move from %s to %s" % (c.status, body.status))
    if u.role not in allowed:
        raise HTTPException(403, "Your role cannot make this change")
    if body.status in ("Rejected", "Escalated") and not body.note.strip():
        raise HTTPException(400, "A reason is required")
    c.status = body.status
    if body.status == "Acknowledged":
        c.acknowledged_at = now()
    if body.status in ("Resolved",):
        c.resolved_at = now()
    if body.status == "Reopened":
        c.resolved_at = None
    hist(db, c, body.status, u, body.note)
    if body.note.strip() and body.status in ("Rejected", "Resolved", "Reopened", "Escalated"):
        db.add(ComplaintMessage(complaint_id=c.id, author_type="staff", author_id=u.id, is_public=False, body="[%s] %s" % (body.status, body.note)))
    if u.role == "khalifa":
        for a in db.scalars(select(User).where(User.role == "admin", User.status == "active")):
            notify(db, a.id, "Complaint %s is now %s" % (c.ref, c.status), "#/dash/complaints")
    audit(db, u, "complaint_status", c.ref, body.status)
    db.commit()
    return case_out(db, c)


class AssignIn(BaseModel):
    khalifa_id: int | None = None  # None = central desk / independent reviewer
    note: str = Field(default="", max_length=1000)


@router.post("/staff/complaints/{cid}/assign")
def assign(cid: int, body: AssignIn, u: User = Depends(roles("admin")), db=Depends(get_db)):
    c = get_case(db, u, cid)
    if body.khalifa_id is not None:
        k = db.get(Khalifa, body.khalifa_id)
        if not k or k.status != "Published":
            raise HTTPException(400, "Unknown Khalifa")
        if c.concerns_khalifa and c.selected_khalifa_id == k.id:
            raise HTTPException(400, "A complaint about this Khalifa cannot be assigned to them")
    c.assigned_khalifa_id, c.assigned_at = body.khalifa_id, now()
    c.acknowledged_at = None
    c.status = "Assigned" if body.khalifa_id else "Received"
    db.add(ComplaintAssignment(complaint_id=c.id, khalifa_id=body.khalifa_id, by_user_id=u.id, note=body.note))
    hist(db, c, c.status, u, "Reassigned" + (": " + body.note if body.note else ""))
    if body.khalifa_id:
        for ku in db.scalars(select(User).where(User.khalifa_id == body.khalifa_id, User.status == "active")):
            notify(db, ku.id, "A complaint was assigned to you", "#/dash/complaints")
    audit(db, u, "complaint_assign", c.ref, str(body.khalifa_id))
    db.commit()
    return case_out(db, c)


class MsgIn(BaseModel):
    body: str = Field(min_length=1, max_length=3000)
    public: bool = False


@router.post("/staff/complaints/{cid}/message")
def add_message(cid: int, body: MsgIn, u: User = Depends(roles("admin", "khalifa")), db=Depends(get_db)):
    c = get_case(db, u, cid)  # a message never changes the status: sending is not "solving"
    db.add(ComplaintMessage(complaint_id=c.id, author_type="staff", author_id=u.id, is_public=body.public, body=body.body))
    audit(db, u, "complaint_message", c.ref, "public" if body.public else "internal")
    db.commit()
    return {"ok": True}
