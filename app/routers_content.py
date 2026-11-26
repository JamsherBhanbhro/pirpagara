"""Uploads, content submissions (books, audio, video, articles, news, events) and the central review workflow."""
import hashlib
import os
import re
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from .config import settings
from .db import get_db
from .deps import audit, notify, optional_user, paginate, require_user, roles
from .models import Content, Course, FileAsset, Institution, ReviewAction, User, now
from .storage import get_storage

router = APIRouter(prefix="/api")

# ---------------------------------------------------------------- files
PURPOSES = {  # purpose: (extensions, allowed sniffed types, roles, private)
    "book": ({".pdf"}, {"application/pdf"}, ("author", "admin"), False),
    "audio": ({".mp3", ".m4a", ".ogg", ".wav"}, {"audio/mpeg", "audio/mp4", "audio/ogg", "audio/wav"}, ("media", "admin"), False),
    "video": ({".mp4", ".webm"}, {"video/mp4", "video/webm"}, ("media", "admin"), False),
    "cover": ({".jpg", ".jpeg", ".png", ".webp"}, {"image/jpeg", "image/png", "image/webp"},
              ("author", "media", "editor", "admin", "khalifa"), False),
    "id_document": ({".pdf", ".jpg", ".jpeg", ".png"}, {"application/pdf", "image/jpeg", "image/png"}, ("admin", "madrasa"), True),
}


def sniff(head: bytes, ext: str):
    """Identify the real file type from its first bytes; never trust the client's name or MIME type."""
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "audio/mpeg"
    if head.startswith(b"OggS"):
        return "audio/ogg"
    if head[4:8] == b"ftyp":
        return "audio/mp4" if ext == ".m4a" else "video/mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None


@router.post("/files")
def upload(purpose: str = Form(...), file: UploadFile = File(...), u: User = Depends(require_user), db=Depends(get_db)):
    if purpose not in PURPOSES:
        raise HTTPException(400, "Unknown purpose")
    exts, types, allowed_roles, private = PURPOSES[purpose]
    if u.role not in allowed_roles:
        raise HTTPException(403, "Your role cannot upload this kind of file")
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in exts:
        raise HTTPException(400, "File extension not allowed for this upload")
    f = file.file
    f.seek(0, 2)
    size = f.tell()
    f.seek(0)
    if size == 0 or size > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "File is empty or larger than %d MB" % settings.max_upload_mb)
    ctype = sniff(f.read(32), ext)
    if ctype not in types:  # suspicious content is rejected and never stored
        raise HTTPException(400, "File content does not match an allowed type; upload rejected")
    f.seek(0)
    h = hashlib.sha256()
    for chunk in iter(lambda: f.read(1024 * 1024), b""):
        h.update(chunk)
    key = uuid.uuid4().hex  # safe, unguessable storage key; the client's file name is never used on disk
    get_storage().put(key, f)
    a = FileAsset(storage_key=key, original_name=re.sub(r"[^\w. -]", "_", file.filename or "file")[:200], content_type=ctype,
                  size=size, sha256=h.hexdigest(), purpose=purpose, uploader_id=u.id, private=private, approved=False)
    db.add(a)
    audit(db, u, "file_upload", purpose, "%d bytes sha256=%s" % (size, a.sha256))
    db.commit()
    return {"id": a.id, "name": a.original_name, "size": size, "sha256": a.sha256, "content_type": ctype}


@router.get("/files/{fid}/download")
def download(fid: int, inline: bool = False, u=Depends(optional_user), db=Depends(get_db)):
    a = db.get(FileAsset, fid)
    allowed = bool(a) and ((a.approved and not a.private) or (u is not None and (u.role == "admin" or u.id == a.uploader_id)))
    if not allowed:
        raise HTTPException(404, "Not found")  # same answer for missing and forbidden
    st = get_storage()
    link = st.url(a.storage_key, a.original_name, a.content_type, inline)
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=0" if a.private else "public, max-age=300"}
    if link:
        return RedirectResponse(link, status_code=302, headers=headers)
    return FileResponse(st.local_path(a.storage_key), media_type=a.content_type, filename=a.original_name,
                        content_disposition_type="inline" if inline else "attachment", headers=headers)


# ---------------------------------------------------------------- content
KIND_ROLES = {"book": ("author", "admin"), "article": ("author", "editor", "admin"), "audio": ("media", "admin"),
              "video": ("media", "admin"), "news": ("editor", "admin"), "event": ("khalifa", "admin")}


class ContentIn(BaseModel):
    kind: Literal["book", "audio", "video", "article", "news", "event"]
    title: str = Field(min_length=2, max_length=250)
    author: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=5000)
    body: str = Field(default="", max_length=100000)
    category: str = Field(default="", max_length=100)
    language: str = Field(default="", max_length=40)
    year: int | None = Field(default=None, ge=1000, le=2100)
    event_date: datetime | None = None
    venue: str = Field(default="", max_length=200)
    district: str = Field(default="", max_length=120)
    organizer: str = Field(default="", max_length=200)
    source: str = Field(default="", max_length=300)
    rights: str = Field(default="", max_length=300)
    external_url: str = Field(default="", max_length=500, pattern=r"^(https://.*)?$")
    file_id: int | None = None
    cover_file_id: int | None = None


EDITABLE = ("Draft", "Changes Requested", "Rejected")


def own_file(db, u, fid, purposes):
    if fid is None:
        return
    a = db.get(FileAsset, fid)
    if not a or a.purpose not in purposes or (a.uploader_id != u.id and u.role != "admin"):
        raise HTTPException(400, "Invalid file reference")


def check_files(db, u, body):
    own_file(db, u, body.file_id, {"book": ("book",), "audio": ("audio",), "video": ("video",)}.get(body.kind, ()))
    own_file(db, u, body.cover_file_id, ("cover",))


def cdict(c):
    return {k: getattr(c, k) for k in ("id", "kind", "title", "author", "description", "body", "category", "language", "year",
                                         "venue", "district", "organizer", "source", "rights", "external_url", "file_id",
                                         "cover_file_id", "status", "review_note")} | {
        "event_date": c.event_date.isoformat() if c.event_date else None, "updated_at": c.updated_at.isoformat() if c.updated_at else None}


@router.post("/content")
def create_content(body: ContentIn, u: User = Depends(require_user), db=Depends(get_db)):
    if u.role not in KIND_ROLES[body.kind]:
        raise HTTPException(403, "Your role cannot create this kind of content")
    check_files(db, u, body)
    c = Content(**body.model_dump(), owner_id=u.id, status="Draft", khalifa_id=u.khalifa_id if u.role == "khalifa" else None)
    db.add(c)
    audit(db, u, "content_create", body.kind)
    db.commit()
    return cdict(c)


@router.put("/content/{cid}")
def update_content(cid: int, body: ContentIn, u: User = Depends(require_user), db=Depends(get_db)):
    c = db.get(Content, cid)
    if not c or (c.owner_id != u.id and u.role != "admin"):
        raise HTTPException(404, "Not found")
    if c.status not in EDITABLE:
        raise HTTPException(409, "Only drafts or items needing changes can be edited")
    if body.kind != c.kind:
        raise HTTPException(400, "Kind cannot change")
    check_files(db, u, body)
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.commit()
    return cdict(c)


@router.get("/content/mine/list")
def mine(u: User = Depends(require_user), db=Depends(get_db)):
    rows = db.scalars(select(Content).where(Content.owner_id == u.id).order_by(Content.id.desc())).all()
    return [cdict(c) for c in rows]


def complete(c):
    miss = []
    if c.kind in ("book", "audio") and not c.file_id:
        miss.append("file")
    if c.kind == "video" and not (c.file_id or c.external_url):
        miss.append("file or external link")
    if c.kind in ("book", "audio", "video") and not c.rights:
        miss.append("rights/permission")
    if c.kind in ("article", "news") and not (c.body and c.author):
        miss.append("author and body")
    if c.kind == "event" and not (c.event_date and c.venue):
        miss.append("date and venue")
    return miss


T = {"content": (Content, "title"), "institution": (Institution, "name"), "course": (Course, "title")}


def target(db, ttype, tid):
    if ttype not in T:
        raise HTTPException(400, "Unknown target type")
    o = db.get(T[ttype][0], tid)
    if not o:
        raise HTTPException(404, "Not found")
    return o


@router.post("/submit/{ttype}/{tid}")
def submit_for_review(ttype: str, tid: int, u: User = Depends(require_user), db=Depends(get_db)):
    o = target(db, ttype, tid)
    if o.owner_id != u.id and u.role != "admin":
        raise HTTPException(404, "Not found")
    if o.status not in EDITABLE:
        raise HTTPException(409, "Already submitted or published")
    if ttype == "content" and complete(o):
        raise HTTPException(400, "Missing: " + ", ".join(complete(o)))
    o.status, o.review_note = "Submitted", ""
    db.add(ReviewAction(target_type=ttype, target_id=tid, actor_id=u.id, action="submit"))
    for a in db.scalars(select(User).where(User.role == "admin", User.status == "active")):
        notify(db, a.id, "New %s awaiting review: %s" % (ttype, getattr(o, T[ttype][1])), "#/dash/queue")
    audit(db, u, "submit", "%s:%s" % (ttype, tid))
    db.commit()
    return {"status": o.status}


# ---------------------------------------------------------------- review (admin only)
def queue_rows(db, ttype=None, q=None):
    rows = []
    for t, (M, tf) in T.items():
        if ttype and ttype != t:
            continue
        st = select(M).where(M.status == "Submitted")
        if t == "institution":
            st = select(M).where(or_(M.status == "Submitted", M.pending_review == True))  # noqa: E712
        for o in db.scalars(st):
            title = getattr(o, tf)
            if q and q.lower() not in title.lower():
                continue
            owner = db.get(User, o.owner_id) if o.owner_id else None
            rows.append({"type": t, "id": o.id, "title": title, "kind": getattr(o, "kind", None) or getattr(o, "type", ""),
                         "submitter": owner.full_name or owner.username if owner else "", "status": "Change pending" if t == "institution" and o.pending_review else o.status,
                         "age_hours": round((now() - (getattr(o, "updated_at", None) or o.created_at)).total_seconds() / 3600, 1)})
    return sorted(rows, key=lambda r: -r["age_hours"])


@router.get("/admin/queue")
def queue(type: str | None = None, q: str | None = None, u=Depends(roles("admin")), db=Depends(get_db)):
    return queue_rows(db, type, q)


@router.get("/admin/queue/{ttype}/{tid}")
def queue_detail(ttype: str, tid: int, u=Depends(roles("admin")), db=Depends(get_db)):
    o = target(db, ttype, tid)
    hist = db.scalars(select(ReviewAction).where(ReviewAction.target_type == ttype, ReviewAction.target_id == tid).order_by(ReviewAction.id)).all()
    d = {c.name: getattr(o, c.name) for c in o.__table__.columns if c.name not in ("pending_changes",)}
    d = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in d.items()}
    return {"record": d, "pending_changes": getattr(o, "pending_changes", None),
            "history": [{"action": h.action, "reason": h.reason, "actor_id": h.actor_id, "at": h.created_at.isoformat()} for h in hist]}


class ReviewIn(BaseModel):
    type: Literal["content", "institution", "course"]
    id: int
    action: Literal["approve", "reject", "changes", "unpublish", "archive", "cancel"]
    reason: str = Field(default="", max_length=2000)


def set_files_approved(db, c, flag):
    for fid in (c.file_id, c.cover_file_id):
        if fid and (a := db.get(FileAsset, fid)):
            a.approved = flag


@router.post("/admin/review")
def review(body: ReviewIn, u: User = Depends(roles("admin")), db=Depends(get_db)):
    o = target(db, body.type, body.id)
    act, reason = body.action, body.reason.strip()
    pending = body.type == "institution" and o.status == "Published" and o.pending_review
    if act in ("reject", "changes") and not reason:
        raise HTTPException(400, "A reason is required")
    if act == "approve":
        if o.status != "Submitted" and not pending:
            raise HTTPException(409, "Only submitted items can be approved")
        if o.owner_id == u.id and not settings.allow_self_approve:
            raise HTTPException(403, "You cannot approve your own submission; another reviewer must")
        if pending:
            for k, v in (o.pending_changes or {}).items():
                setattr(o, k, v)
            o.pending_changes, o.pending_review = None, False
        else:
            o.status = "Published"
            if body.type == "content":
                o.published_at = now()
                set_files_approved(db, o, True)
            if body.type == "institution" and o.owner_id:
                owner = db.get(User, o.owner_id)
                if owner and owner.role == "madrasa" and owner.institution_id is None:
                    owner.institution_id = o.id
        o.review_note = ""
    elif act in ("reject", "changes"):
        if o.status != "Submitted" and not pending:
            raise HTTPException(409, "Only submitted items can be reviewed")
        if pending:
            o.pending_changes, o.pending_review = None, False
        else:
            o.status = "Rejected" if act == "reject" else "Changes Requested"
        o.review_note = reason
    elif act == "unpublish":
        if o.status != "Published":
            raise HTTPException(409, "Not published")
        o.status = "Archived"
        if body.type == "content":
            set_files_approved(db, o, False)
    elif act == "archive":
        o.status = "Archived"
        if body.type == "content":
            set_files_approved(db, o, False)
    elif act == "cancel":
        if body.type != "content" or o.kind != "event" or o.status != "Published":
            raise HTTPException(409, "Only published events can be cancelled")
        o.status, o.review_note = "Cancelled", reason
    db.add(ReviewAction(target_type=body.type, target_id=body.id, actor_id=u.id, action=act, reason=reason))
    if o.owner_id:
        notify(db, o.owner_id, "Your %s \"%s\": %s%s" % (body.type, getattr(o, T[body.type][1]), act, (" - " + reason) if reason else ""))
    audit(db, u, "review_" + act, "%s:%s" % (body.type, body.id), reason)
    db.commit()
    return {"status": o.status}
