"""Institutions, students, courses and the private ID registry (all scoped on the server)."""
import csv
import io
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from .db import get_db
from .deps import audit, in_scope, require_user, roles
from .models import Course, FileAsset, IdentityRecord, Institution, Student, User
from .routers_content import EDITABLE

router = APIRouter(prefix="/api")


def code(prefix):
    return prefix + "-" + secrets.token_hex(3).upper()


# ---------------------------------------------------------------- institutions
class InstIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    type: Literal["Madrasa", "Mosque"]
    address: str = Field(default="", max_length=300)
    village: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=120)
    province: str = Field(default="Sindh", max_length=120)
    description: str = Field(default="", max_length=5000)
    facilities: str = Field(default="", max_length=2000)
    contact_public: str = Field(default="", max_length=200)
    registration_date: str = Field(default="", max_length=20)
    khalifa_id: int | None = None


def idict(i):
    d = {c.name: getattr(i, c.name) for c in i.__table__.columns if c.name not in ("created_at", "updated_at", "pending_changes")}
    d["pending_changes"] = i.pending_changes
    return d


@router.post("/institutions")
def create_institution(body: InstIn, u: User = Depends(roles("madrasa", "admin")), db=Depends(get_db)):
    i = Institution(**body.model_dump(), code=code("INS"), owner_id=u.id, status="Draft")
    db.add(i)
    audit(db, u, "institution_create", body.name)
    db.commit()
    return idict(i)


@router.get("/institutions")
def my_institutions(u: User = Depends(roles("admin", "madrasa", "teacher", "khalifa")), db=Depends(get_db)):
    st = select(Institution)
    if u.role == "khalifa":
        st = st.where(Institution.khalifa_id == u.khalifa_id)
    elif u.role != "admin":
        st = st.where(or_(Institution.id == u.institution_id, Institution.owner_id == u.id))
    return [idict(i) for i in db.scalars(st.order_by(Institution.name))]


@router.patch("/institutions/{iid}")
def edit_institution(iid: int, body: InstIn, u: User = Depends(roles("admin", "madrasa")), db=Depends(get_db)):
    i = db.get(Institution, iid)
    if not i or not (u.role == "admin" or i.owner_id == u.id or in_scope(u, i.id)):
        raise HTTPException(403, "Not allowed for this institution")
    data = body.model_dump()
    if u.role == "admin" or i.status in EDITABLE:
        for k, v in data.items():
            setattr(i, k, v)
    elif i.status == "Published":  # keep the last approved public version until the edit is approved
        i.pending_changes, i.pending_review = data, True
    else:
        raise HTTPException(409, "Cannot edit while awaiting review")
    audit(db, u, "institution_edit", str(iid))
    db.commit()
    return idict(i)


# ---------------------------------------------------------------- students (private)
class StudentIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    institution_id: int
    level: str = Field(default="", max_length=60)
    enrolled_on: str = Field(default="", max_length=20)
    guardian_contact: str = Field(default="", max_length=200)
    teacher_id: int | None = None


def sdict(s, full=True):
    d = {"id": s.id, "code": s.code, "name": s.name, "institution_id": s.institution_id, "level": s.level,
         "enrolled_on": s.enrolled_on, "active": s.active, "teacher_id": s.teacher_id}
    if full:
        d["guardian_contact"] = s.guardian_contact
    return d


def student_for(db, u, sid):
    s = db.get(Student, sid)
    if not s:
        raise HTTPException(404, "Not found")
    if not in_scope(u, s.institution_id):
        raise HTTPException(403, "This student belongs to another institution")
    return s


@router.post("/students")
def add_student(body: StudentIn, u: User = Depends(roles("teacher", "madrasa", "admin")), db=Depends(get_db)):
    inst = db.get(Institution, body.institution_id)
    if not inst or inst.status != "Published":
        raise HTTPException(400, "Institution is not approved")
    if not in_scope(u, body.institution_id):
        raise HTTPException(403, "You can only add students to your own institution")
    s = Student(**{**body.model_dump(), "teacher_id": u.id if u.role == "teacher" else body.teacher_id}, code=code("ST"))
    db.add(s)
    audit(db, u, "student_add", "institution:%s" % body.institution_id)
    db.commit()
    return sdict(s)


@router.get("/students")
def list_students(q: str | None = None, institution_id: int | None = None, active: bool | None = None,
                  u: User = Depends(roles("teacher", "madrasa", "admin")), db=Depends(get_db)):
    st = select(Student)
    if u.role != "admin":
        st = st.where(Student.institution_id == (u.institution_id or -1))
    elif institution_id:
        st = st.where(Student.institution_id == institution_id)
    if q:
        st = st.where(or_(Student.name.ilike("%" + q + "%"), Student.code.ilike("%" + q + "%")))
    if active is not None:
        st = st.where(Student.active == active)
    return [sdict(s) for s in db.scalars(st.order_by(Student.name).limit(500))]


@router.patch("/students/{sid}")
def edit_student(sid: int, body: dict, u: User = Depends(roles("teacher", "madrasa", "admin")), db=Depends(get_db)):
    s = student_for(db, u, sid)
    for k in ("name", "level", "enrolled_on", "guardian_contact", "active"):
        if k in body:
            v = body[k]
            if (k == "active") != isinstance(v, bool) or (k != "active" and (not isinstance(v, str) or len(v) > 200)):
                raise HTTPException(400, "Invalid value for " + k)
            setattr(s, k, v)
    audit(db, u, "student_edit", str(sid))
    db.commit()
    return sdict(s)


class TransferIn(BaseModel):
    institution_id: int


@router.post("/students/{sid}/transfer")
def transfer(sid: int, body: TransferIn, u: User = Depends(roles("admin")), db=Depends(get_db)):
    s = student_for(db, u, sid)
    inst = db.get(Institution, body.institution_id)
    if not inst or inst.status != "Published":
        raise HTTPException(400, "Target institution is not approved")
    s.institution_id, s.teacher_id = inst.id, None
    audit(db, u, "student_transfer", str(sid), "to institution %s" % inst.id)
    db.commit()
    return sdict(s)


@router.get("/students-export")
def export_students(u: User = Depends(roles("madrasa", "admin")), db=Depends(get_db)):
    st = select(Student) if u.role == "admin" else select(Student).where(Student.institution_id == (u.institution_id or -1))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["code", "name", "institution_id", "level", "enrolled_on", "active"] + (["guardian_contact"] if u.role == "admin" else []))
    for s in db.scalars(st):
        w.writerow([_safe(x) for x in [s.code, s.name, s.institution_id, s.level, s.enrolled_on, s.active] + ([s.guardian_contact] if u.role == "admin" else [])])
    audit(db, u, "student_export")
    db.commit()
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=students.csv"})


def _safe(v):  # neutralise spreadsheet formula injection
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


# ---------------------------------------------------------------- courses
class CourseIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    institution_id: int
    description: str = Field(default="", max_length=5000)
    instructor: str = Field(default="", max_length=200)
    level: str = Field(default="", max_length=60)
    language: str = Field(default="", max_length=60)
    duration: str = Field(default="", max_length=60)
    timetable: str = Field(default="", max_length=200)
    eligibility: str = Field(default="", max_length=300)
    capacity: int | None = Field(default=None, ge=0, le=100000)


@router.post("/courses")
def create_course(body: CourseIn, u: User = Depends(roles("madrasa", "teacher", "admin")), db=Depends(get_db)):
    if not in_scope(u, body.institution_id):
        raise HTTPException(403, "Not your institution")
    c = Course(**body.model_dump(), code=code("CRS"), owner_id=u.id)
    db.add(c)
    audit(db, u, "course_create", c.title)
    db.commit()
    return {"id": c.id, "code": c.code, "status": c.status}


@router.get("/courses")
def my_courses(u: User = Depends(roles("madrasa", "teacher", "admin")), db=Depends(get_db)):
    st = select(Course) if u.role == "admin" else select(Course).where(Course.institution_id == (u.institution_id or -1))
    return [{"id": c.id, "code": c.code, "title": c.title, "status": c.status, "review_note": c.review_note} for c in db.scalars(st)]


# ---------------------------------------------------------------- ID registry (never public)
class IdIn(BaseModel):
    id_type: Literal["Student", "Teacher", "Khalifa", "Institution", "Staff"]
    holder_name: str = Field(min_length=2, max_length=200)
    sensitive_number: str = Field(default="", max_length=100)
    institution_id: int | None = None
    area_id: int | None = None
    issued_on: str = Field(default="", max_length=20)
    expires_on: str = Field(default="", max_length=20)
    file_id: int | None = None


def mask(n):
    return ("*" * max(len(n) - 4, 0) + n[-4:]) if n else ""


def id_out(r):
    return {"ref": r.ref, "id_type": r.id_type, "holder_name": r.holder_name, "number_masked": mask(r.sensitive_number),
            "institution_id": r.institution_id, "area_id": r.area_id, "issued_on": r.issued_on, "expires_on": r.expires_on,
            "status": r.status, "file_id": r.file_id}


@router.post("/ids")
def create_id(body: IdIn, u: User = Depends(roles("admin", "madrasa")), db=Depends(get_db)):
    if u.role != "admin" and not (body.institution_id and in_scope(u, body.institution_id)):
        raise HTTPException(403, "Outside your institution scope")
    if body.file_id:
        f = db.get(FileAsset, body.file_id)
        if not f or f.purpose != "id_document" or (f.uploader_id != u.id and u.role != "admin"):
            raise HTTPException(400, "Invalid document")
    r = IdentityRecord(**body.model_dump(), ref=code("ID"), created_by=u.id)
    db.add(r)
    audit(db, u, "id_create", r.ref)
    db.commit()
    return id_out(r)


@router.get("/ids")
def search_ids(q: str | None = None, u: User = Depends(roles("admin", "madrasa")), db=Depends(get_db)):
    st = select(IdentityRecord)
    if u.role != "admin":
        st = st.where(IdentityRecord.institution_id == (u.institution_id or -1))
    if q:
        st = st.where(or_(IdentityRecord.holder_name.ilike("%" + q + "%"), IdentityRecord.ref.ilike("%" + q + "%")))
    audit(db, u, "id_search", q or "")
    db.commit()
    return [id_out(r) for r in db.scalars(st.order_by(IdentityRecord.id.desc()).limit(100))]
