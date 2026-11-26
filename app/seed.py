"""Fictional demonstration data. Every record is clearly marked DEMO. Never run against a real production database."""
from datetime import timedelta

from sqlalchemy import select

from .models import Area, Content, Course, Institution, Khalifa, Student, User, now
from .security import hash_password, temp_password


def seed_demo(db):
    if db.scalar(select(User)):
        raise SystemExit("Database already has users; refusing to seed.")
    creds = {}

    def user(username, role, **kw):
        pw = temp_password()
        u = User(username=username, email=username + "@demo.invalid", full_name="DEMO " + username, role=role,
                 password_hash=hash_password(pw), **kw)
        db.add(u)
        creds[username] = (role, pw)
        return u

    a, b = Area(name="DEMO Area A", district="DEMO District A"), Area(name="DEMO Area B", district="DEMO District B")
    db.add_all([a, b])
    db.flush()
    k1 = Khalifa(code="KH-DEMO1", name="DEMO Khalifa One", area_id=a.id, district=a.district)
    k2 = Khalifa(code="KH-DEMO2", name="DEMO Khalifa Two", area_id=b.id, district=b.district)
    db.add_all([k1, k2])
    db.flush()
    admin1, admin2 = user("admin", "admin"), user("reviewer", "admin")
    db.flush()
    i1 = Institution(code="INS-DEMO1", name="DEMO Madrasa Alpha", type="Madrasa", district=a.district, khalifa_id=k1.id,
                     description="Fictional demonstration institution.", status="Published", owner_id=admin1.id)
    i2 = Institution(code="INS-DEMO2", name="DEMO Mosque Beta", type="Mosque", district=b.district, khalifa_id=k2.id,
                     description="Fictional demonstration institution.", status="Published", owner_id=admin1.id)
    db.add_all([i1, i2])
    db.flush()
    user("madrasa1", "madrasa", institution_id=i1.id)
    t1 = user("teacher1", "teacher", institution_id=i1.id)
    user("khalifa1", "khalifa", khalifa_id=k1.id)
    user("author1", "author")
    user("media1", "media")
    user("editor1", "editor")
    db.flush()
    db.add(Student(code="ST-DEMO1", name="DEMO Student One", institution_id=i1.id, teacher_id=t1.id, level="Level 1"))
    db.add(Course(code="CRS-DEMO1", title="DEMO Course: Recitation Basics", institution_id=i1.id, level="Beginner",
                  description="Fictional course.", status="Published", owner_id=admin1.id))
    t = now()
    for kind, title in (("book", "DEMO Book"), ("article", "DEMO Article"), ("news", "DEMO News"), ("audio", "DEMO Audio"), ("video", "DEMO Video")):
        db.add(Content(kind=kind, title=title, author="DEMO Author", description="Fictional demonstration record.", body="Fictional.",
                       status="Published", owner_id=admin1.id, published_at=t, rights="DEMO", language="English", category="Demo",
                       external_url="https://example.invalid/demo" if kind == "video" else ""))
    db.add(Content(kind="event", title="DEMO Public Gathering", description="Fictional event.", venue="DEMO Hall", district=a.district,
                   event_date=t + timedelta(days=30), status="Published", owner_id=admin1.id, published_at=t, language="English"))
    db.commit()
    return creds
