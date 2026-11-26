import os
import tempfile

TMP = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=os.environ.get("TEST_DATABASE_URL") or "sqlite:///%s/test.db" % TMP, LOCAL_STORAGE_DIR=TMP + "/files",
                  AUTO_CREATE_TABLES=os.environ.get("TEST_AUTO_CREATE", "true"),
                  RATE_LOGIN_PER_MIN="10000", RATE_COMPLAINT_PER_HOUR="10000", RATE_TRACK_PER_MIN="10000")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Area, Institution, Khalifa, User  # noqa: E402
from app.security import hash_password  # noqa: E402

PW = "Test-Pass-12345"  # test-only credential
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
MP3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 200
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50


class Client:
    def __init__(self, username=None):
        self.c, self.csrf = TestClient(app), None
        if username:
            self.login(username)

    def login(self, username, password=PW, expect=200):
        r = self.c.post("/api/auth/login", json={"username": username, "password": password})
        assert r.status_code == expect, r.text
        if expect == 200:
            self.csrf = r.json()["csrf"]
        return r

    def _h(self):
        return {"X-CSRF-Token": self.csrf} if self.csrf else {}

    def get(self, url, **k):
        return self.c.get(url, **k)

    def post(self, url, **k):
        return self.c.post(url, headers=self._h(), **k)

    def put(self, url, **k):
        return self.c.put(url, headers=self._h(), **k)

    def patch(self, url, **k):
        return self.c.patch(url, headers=self._h(), **k)

    def upload(self, purpose, name, data):
        return self.post("/api/files", data={"purpose": purpose}, files={"file": (name, data, "application/octet-stream")})


@pytest.fixture(scope="session")
def world():
    db = SessionLocal()
    a, b = Area(name="Area A", district="District A"), Area(name="Area B", district="District B")
    db.add_all([a, b])
    db.flush()
    k1 = Khalifa(code="KH-1", name="Khalifa One", area_id=a.id, district="District A")
    k2 = Khalifa(code="KH-2", name="Khalifa Two", area_id=b.id, district="District B")
    db.add_all([k1, k2])
    db.flush()
    admin = User(username="admin", email="a@t.invalid", role="admin", password_hash=hash_password(PW))
    db.add_all([admin, User(username="admin2", email="a2@t.invalid", role="admin", password_hash=hash_password(PW))])
    db.flush()
    i1 = Institution(code="INS-1", name="Alpha Madrasa", type="Madrasa", district="District A", status="Published", owner_id=admin.id, khalifa_id=k1.id)
    i2 = Institution(code="INS-2", name="Beta Madrasa", type="Madrasa", district="District B", status="Published", owner_id=admin.id, khalifa_id=k2.id)
    db.add_all([i1, i2])
    db.flush()

    def u(name, role, **kw):
        db.add(User(username=name, email=name + "@t.invalid", role=role, password_hash=hash_password(PW), **kw))
    u("madrasa1", "madrasa", institution_id=i1.id)
    u("teacher1", "teacher", institution_id=i1.id)
    u("teacher2", "teacher", institution_id=i2.id)
    u("khalifa1", "khalifa", khalifa_id=k1.id)
    u("khalifa2", "khalifa", khalifa_id=k2.id)
    u("author1", "author")
    u("media1", "media")
    u("editor1", "editor")
    u("newmadrasa", "madrasa")
    db.commit()
    ids = dict(area_a=a.id, area_b=b.id, k1=k1.id, k2=k2.id, i1=i1.id, i2=i2.id)
    db.close()
    return ids
