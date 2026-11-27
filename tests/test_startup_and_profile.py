import tempfile

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.cli import ensure_admin, purge_demo
from app.db import Base
from app.models import Khalifa, User
from app.seed import seed_demo
from tests.conftest import Client


def fresh_db():
    eng = create_engine("sqlite:///%s/x.db" % tempfile.mkdtemp())
    Base.metadata.create_all(eng)
    return sessionmaker(eng, expire_on_commit=False)()


def test_purge_demo_removes_everything_once_then_does_nothing():
    db = fresh_db()
    seed_demo(db)
    assert db.scalar(select(func.count(Khalifa.id))) == 2
    assert purge_demo(db) is True
    assert db.scalar(select(func.count(Khalifa.id))) == 0 and db.scalar(select(func.count(User.id))) == 0
    assert ensure_admin(db, "owner", "owner@example.org", "Strong-Pass-123") == "created"
    assert purge_demo(db) is False  # no demo accounts left: real data is never touched
    assert db.scalar(select(func.count(User.id))) == 1


def test_ensure_admin_rules():
    db = fresh_db()
    assert ensure_admin(db, "", "", "").startswith("skipped")
    assert "skipped" in ensure_admin(db, "owner", "owner@example.org", "weak")
    assert ensure_admin(db, "owner", "owner@example.org", "Strong-Pass-123") == "created"
    assert ensure_admin(db, "other", "other@example.org", "Strong-Pass-123") == "exists"
    seeded = fresh_db()
    seed_demo(seeded)  # demo admins do not count as a real admin
    assert ensure_admin(seeded, "owner", "owner@example.org", "Strong-Pass-123") == "created"


def test_khalifa_added_by_admin_appears_in_public_dropdown_and_phone_numbers(world):
    admin, pub = Client("admin"), Client()
    area = admin.post("/api/admin/areas", json={"name": "New Area", "district": "New District"}).json()["id"]
    assert "New Khalifa" not in pub.get("/api/public/areas").text
    k = admin.post("/api/admin/khalifas", json={"name": "New Khalifa", "area_id": area, "contact_public": "+92 300 1234567"}).json()
    areas = {a["name"]: a for a in pub.get("/api/public/areas").json()}
    assert [x["name"] for x in areas["New Area"]["khalifas"]] == ["New Khalifa"]  # appears automatically
    assert "+92 300 1234567" in pub.get("/api/public/khalifas", params={"q": "New Khalifa"}).text
    r = admin.post("/api/admin/users", json={"username": "phoneuser", "email": "ph@example.org", "role": "khalifa", "khalifa_id": k["id"], "phone": "+92 321 7654321"})
    assert r.status_code == 200 and r.json()["user"]["phone"] == "+92 321 7654321"
    assert admin.post("/api/admin/users", json={"username": "badphone", "email": "bp@example.org", "role": "author", "phone": "<script>"}).status_code == 422
    u = Client()
    u.login("phoneuser", r.json()["temporary_password"])
    assert u.patch("/api/auth/me", json={"phone": "0300-1112223"}).json()["phone"] == "0300-1112223"
    assert [x for x in admin.get("/api/admin/users").json() if x["username"] == "phoneuser"][0]["phone"] == "0300-1112223"
