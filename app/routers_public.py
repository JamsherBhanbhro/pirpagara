"""Public, unauthenticated read-only API. Only approved records are ever returned."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select

from .db import get_db
from .deps import paginate
from .models import Area, Content, Course, FileAsset, Institution, Khalifa, Student

router = APIRouter(prefix="/api/public")


def pub_content():
    return or_(Content.status == "Published", and_(Content.kind == "event", Content.status == "Cancelled"))


def student_count(db, inst_id):
    """None = unknown (no records yet), otherwise the active count (can be 0)."""
    total = db.scalar(select(func.count(Student.id)).where(Student.institution_id == inst_id))
    if not total:
        return None
    return db.scalar(select(func.count(Student.id)).where(Student.institution_id == inst_id, Student.active == True))  # noqa: E712


def content_out(c, db, detail=False):
    f = db.get(FileAsset, c.file_id) if c.file_id else None
    cv = db.get(FileAsset, c.cover_file_id) if c.cover_file_id else None
    d = {"id": c.id, "kind": c.kind, "title": c.title, "author": c.author, "description": c.description,
         "category": c.category, "language": c.language, "year": c.year, "status": c.status,
         "event_date": c.event_date.isoformat() if c.event_date else None, "venue": c.venue, "district": c.district,
         "organizer": c.organizer, "external_url": c.external_url,
         "file_id": f.id if f and f.approved and not f.private else None,
         "cover_file_id": cv.id if cv and cv.approved and not cv.private else None,
         "published_at": c.published_at.isoformat() if c.published_at else None,
         "updated_at": c.updated_at.isoformat() if c.updated_at else None}
    if detail:
        d["body"], d["source"] = c.body, c.source
        d["media_type"] = f.content_type if f else None
    return d


def inst_out(i, db, detail=False):
    k = db.get(Khalifa, i.khalifa_id) if i.khalifa_id else None
    d = {"id": i.id, "code": i.code, "name": i.name, "type": i.type, "village": i.village, "district": i.district,
         "province": i.province, "contact_public": i.contact_public, "student_count": student_count(db, i.id),
         "khalifa": k.name if k else None}
    if detail:
        d["description"], d["facilities"], d["address"] = i.description, i.facilities, i.address
        cs = db.scalars(select(Course).where(Course.institution_id == i.id, Course.status == "Published")).all()
        d["courses"] = [{"id": c.id, "title": c.title, "level": c.level} for c in cs]
    return d


def khalifa_out(k, db):
    a = db.get(Area, k.area_id)
    insts = db.scalars(select(Institution).where(Institution.khalifa_id == k.id, Institution.status == "Published")).all()
    return {"id": k.id, "code": k.code, "name": k.name, "area": a.name if a else "", "area_id": k.area_id,
            "district": k.district, "village": k.village, "contact_public": k.contact_public,
            "institutions": [{"id": i.id, "name": i.name, "type": i.type} for i in insts]}


def course_out(c, db):
    i = db.get(Institution, c.institution_id)
    return {"id": c.id, "code": c.code, "title": c.title, "description": c.description, "institution": i.name if i else "",
            "institution_id": c.institution_id, "instructor": c.instructor, "level": c.level, "language": c.language,
            "duration": c.duration, "timetable": c.timetable, "eligibility": c.eligibility, "capacity": c.capacity}


def like(col, q):
    return col.ilike("%" + q.replace("%", "").replace("_", "") + "%")


@router.get("/home")
def home(db=Depends(get_db)):
    insts = db.scalars(select(Institution.id).where(Institution.status == "Published")).all()
    counts = [student_count(db, i) for i in insts]
    known = [c for c in counts if c is not None]
    latest = lambda kind, n: [content_out(c, db) for c in db.scalars(select(Content).where(
        pub_content(), Content.kind == kind).order_by(Content.published_at.desc().nullslast(), Content.id.desc()).limit(n))]
    return {"stats": {"institutions": len(insts), "active_students": sum(known) if known else None,
                      "khalifas": db.scalar(select(func.count(Khalifa.id)).where(Khalifa.status == "Published")),
                      "published": db.scalar(select(func.count(Content.id)).where(Content.status == "Published"))},
            "books": latest("book", 3), "news": latest("news", 3), "events": latest("event", 3),
            "audio": latest("audio", 2), "video": latest("video", 2)}


@router.get("/content")
def list_content(kind: str | None = None, q: str | None = None, category: str | None = None, language: str | None = None,
                 page: int = Query(1, ge=1), size: int = Query(12, ge=1, le=50), db=Depends(get_db)):
    st = select(Content).where(pub_content())
    if kind:
        st = st.where(Content.kind == kind)
    if q:
        st = st.where(or_(*[like(c, q) for c in (Content.title, Content.author, Content.description, Content.category)]))
    if category:
        st = st.where(Content.category == category)
    if language:
        st = st.where(Content.language == language)
    st = st.order_by(Content.event_date.desc() if kind == "event" else Content.id.desc())
    rows, total = paginate(db, st, page, size)
    return {"items": [content_out(c, db) for c in rows], "total": total, "page": page, "size": size}


@router.get("/content/{cid}")
def get_content(cid: int, db=Depends(get_db)):
    c = db.get(Content, cid)
    if not c or c.status not in ("Published", "Cancelled") or (c.status == "Cancelled" and c.kind != "event"):
        raise HTTPException(404, "Not found")
    related = db.scalars(select(Content).where(Content.status == "Published", Content.kind == c.kind, Content.id != c.id,
                                               Content.category == c.category).limit(4)).all()
    return {**content_out(c, db, True), "related": [{"id": r.id, "title": r.title} for r in related]}


@router.get("/institutions")
def list_institutions(q: str | None = None, type: str | None = None, district: str | None = None,
                      page: int = Query(1, ge=1), size: int = Query(12, ge=1, le=50), db=Depends(get_db)):
    st = select(Institution).where(Institution.status == "Published")
    if q:
        st = st.where(or_(like(Institution.name, q), like(Institution.village, q)))
    if type:
        st = st.where(Institution.type == type)
    if district:
        st = st.where(like(Institution.district, district))
    rows, total = paginate(db, st.order_by(Institution.name), page, size)
    return {"items": [inst_out(i, db) for i in rows], "total": total, "page": page, "size": size}


@router.get("/institutions/{iid}")
def get_institution(iid: int, db=Depends(get_db)):
    i = db.get(Institution, iid)
    if not i or i.status != "Published":
        raise HTTPException(404, "Not found")
    return inst_out(i, db, True)


@router.get("/institution-code/{code}")
def verify_code(code: str, db=Depends(get_db)):
    i = db.scalar(select(Institution).where(Institution.code == code, Institution.status == "Published"))
    if not i:
        raise HTTPException(404, "No approved institution with this code")
    return {"name": i.name, "type": i.type, "district": i.district, "verified": True}


@router.get("/khalifas")
def list_khalifas(q: str | None = None, area_id: int | None = None, district: str | None = None,
                  page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50), db=Depends(get_db)):
    st = select(Khalifa).where(Khalifa.status == "Published")
    if q:
        st = st.where(like(Khalifa.name, q))
    if area_id:
        st = st.where(Khalifa.area_id == area_id)
    if district:
        st = st.where(like(Khalifa.district, district))
    rows, total = paginate(db, st.order_by(Khalifa.name), page, size)
    return {"items": [khalifa_out(k, db) for k in rows], "total": total, "page": page, "size": size}


@router.get("/areas")
def areas(db=Depends(get_db)):
    """Areas with their verified Khalifas, for the complaint form's filtered dropdown."""
    out = []
    for a in db.scalars(select(Area).order_by(Area.name)):
        ks = db.scalars(select(Khalifa).where(Khalifa.area_id == a.id, Khalifa.status == "Published")).all()
        out.append({"id": a.id, "name": a.name, "district": a.district, "khalifas": [{"id": k.id, "name": k.name} for k in ks]})
    return out


@router.get("/courses")
def list_courses(q: str | None = None, page: int = Query(1, ge=1), size: int = Query(12, ge=1, le=50), db=Depends(get_db)):
    st = select(Course).join(Institution, Institution.id == Course.institution_id).where(
        Course.status == "Published", Institution.status == "Published")
    if q:
        st = st.where(or_(like(Course.title, q), like(Course.description, q)))
    rows, total = paginate(db, st.order_by(Course.title), page, size)
    return {"items": [course_out(c, db) for c in rows], "total": total, "page": page, "size": size}


@router.get("/courses/{cid}")
def get_course(cid: int, db=Depends(get_db)):
    c = db.get(Course, cid)
    i = db.get(Institution, c.institution_id) if c else None
    if not c or c.status != "Published" or not i or i.status != "Published":
        raise HTTPException(404, "Not found")
    return course_out(c, db)


@router.get("/search")
def search(q: str = Query(min_length=2, max_length=100), type: str | None = None, page: int = Query(1, ge=1),
           size: int = Query(10, ge=1, le=50), db=Depends(get_db)):
    res = []
    if type in (None, "content", "book", "audio", "video", "article", "news", "event"):
        st = select(Content).where(pub_content(), or_(*[like(c, q) for c in (Content.title, Content.author, Content.description)]))
        if type and type != "content":
            st = st.where(Content.kind == type)
        res += [{"type": c.kind, "id": c.id, "title": c.title, "snippet": c.description[:140]} for c in db.scalars(st.limit(100))]
    if type in (None, "institution"):
        res += [{"type": "institution", "id": i.id, "title": i.name, "snippet": i.type + ", " + i.district}
                for i in db.scalars(select(Institution).where(Institution.status == "Published", like(Institution.name, q)).limit(50))]
    if type in (None, "khalifa"):
        res += [{"type": "khalifa", "id": k.id, "title": k.name, "snippet": k.district}
                for k in db.scalars(select(Khalifa).where(Khalifa.status == "Published", like(Khalifa.name, q)).limit(50))]
    if type in (None, "course"):
        res += [{"type": "course", "id": c.id, "title": c.title, "snippet": c.description[:140]}
                for c in db.scalars(select(Course).join(Institution, Institution.id == Course.institution_id).where(
                    Course.status == "Published", Institution.status == "Published", like(Course.title, q)).limit(50))]
    return {"items": res[(page - 1) * size: page * size], "total": len(res), "page": page, "size": size}
