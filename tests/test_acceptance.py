"""Acceptance tests mirroring section 10 of the build specification."""
import pytest

from app.config import settings
from app.security import limiter
from tests.conftest import MP3, MP4, PDF, PNG, PW, Client


def pub_ids(c, path, **params):
    return [i["id"] for i in c.get(path, params=params).json()["items"]]


# ---------------------------------------------------------------- public navigation
def test_public_endpoints_open_without_login(world):
    c = Client()
    for p in ("/api/health", "/api/public/home", "/api/public/content", "/api/public/institutions", "/api/public/khalifas",
              "/api/public/areas", "/api/public/courses", "/api/public/search?q=alpha"):
        assert c.get(p).status_code == 200, p
    assert c.get("/api/public/search?q=alpha").json()["total"] >= 1
    assert c.get("/api/staff/complaints").status_code == 401  # private API needs login
    assert c.get("/api/students").status_code == 401


# ---------------------------------------------------------------- accounts
def test_login_csrf_lockout_and_access_requests(world):
    admin = Client("admin")
    r = admin.c.post("/api/admin/users", json={"username": "lockme", "email": "l@example.org", "role": "author"})
    assert r.status_code == 403  # no CSRF header
    r = admin.post("/api/admin/users", json={"username": "lockme", "email": "l@example.org", "role": "author"})
    assert r.status_code == 200 and r.json()["temporary_password"]
    c = Client()
    for _ in range(5):
        c.login("lockme", "wrong", expect=401)
    c.login("lockme", r.json()["temporary_password"], expect=423)  # locked even with the right password
    # registration only requests access
    assert c.c.post("/api/access-requests", json={"name": "New Person", "email": "np@example.org", "role_requested": "teacher"}).status_code == 200
    c.login("np@example.org", PW, expect=401)
    reqs = admin.get("/api/admin/access-requests").json()
    rid = [x for x in reqs if x["email"] == "np@example.org"][0]["id"]
    d = admin.post("/api/admin/access-requests/%d/decide" % rid, json={"approve": True, "username": "npuser", "institution_id": world["i1"]}).json()
    n = Client()
    n.login("npuser", d["temporary_password"])
    assert n.get("/api/auth/me").json()["user"]["role"] == "teacher"
    n.post("/api/auth/logout")
    assert n.get("/api/auth/me").json()["user"] is None


def test_password_change_suspend_and_admin_only(world):
    admin = Client("admin")
    u = admin.post("/api/admin/users", json={"username": "tmpuser", "email": "tmp@example.org", "role": "editor"}).json()
    c = Client()
    c.login("tmpuser", u["temporary_password"])
    assert c.post("/api/auth/change-password", json={"current_password": u["temporary_password"], "new_password": "weak"}).status_code == 400
    assert c.post("/api/auth/change-password", json={"current_password": u["temporary_password"], "new_password": "Stronger-Pass-77"}).status_code == 200
    assert c.get("/api/admin/users").status_code == 403
    admin.patch("/api/admin/users/%d" % u["user"]["id"], json={"status": "suspended"})
    assert c.get("/api/auth/me").json()["user"] is None  # session revoked
    Client().login("tmpuser", "Stronger-Pass-77", expect=401)


# ---------------------------------------------------------------- scope
def test_forbidden_cross_institution_access(world):
    t1, t2 = Client("teacher1"), Client("teacher2")
    s = t1.post("/api/students", json={"name": "Scope Student", "institution_id": world["i1"], "level": "L1"})
    assert s.status_code == 200
    sid = s.json()["id"]
    assert t1.post("/api/students", json={"name": "Intruder", "institution_id": world["i2"]}).status_code == 403
    assert t2.patch("/api/students/%d" % sid, json={"name": "Hacked"}).status_code == 403
    assert "Scope Student" not in t2.get("/api/students").text
    assert Client("khalifa1").get("/api/students").status_code == 403
    assert t2.post("/api/admin/review", json={"type": "content", "id": 1, "action": "approve"}).status_code == 403


# ---------------------------------------------------------------- institutions
def test_new_madrasa_registration_approval_and_pending_edit(world):
    m, admin, admin2 = Client("newmadrasa"), Client("admin"), Client("admin2")
    r = m.post("/api/institutions", json={"name": "Gamma Madrasa", "type": "Madrasa", "district": "District A"})
    iid = r.json()["id"]
    assert m.post("/api/submit/institution/%d" % iid).status_code == 200
    assert iid not in pub_ids(Client(), "/api/public/institutions")  # not public yet
    assert m.post("/api/admin/review", json={"type": "institution", "id": iid, "action": "approve"}).status_code == 403
    assert admin.post("/api/admin/review", json={"type": "institution", "id": iid, "action": "reject"}).status_code == 400  # reason needed
    assert admin2.post("/api/admin/review", json={"type": "institution", "id": iid, "action": "approve"}).status_code == 200
    assert iid in pub_ids(Client(), "/api/public/institutions")
    m2 = Client("newmadrasa")
    assert m2.get("/api/auth/me").json()["user"]["institution_id"] == iid  # scope assigned on approval
    # significant edit: last approved public version stays until approved
    assert m2.patch("/api/institutions/%d" % iid, json={"name": "Gamma Renamed", "type": "Madrasa", "district": "District A"}).status_code == 200
    assert Client().get("/api/public/institutions/%d" % iid).json()["name"] == "Gamma Madrasa"
    admin.post("/api/admin/review", json={"type": "institution", "id": iid, "action": "approve"})
    assert Client().get("/api/public/institutions/%d" % iid).json()["name"] == "Gamma Renamed"
    assert m2.post("/api/students", json={"name": "Gamma Student", "institution_id": iid}).status_code == 200


def test_admin_cannot_self_approve(world):
    admin, admin2 = Client("admin"), Client("admin2")
    iid = admin.post("/api/institutions", json={"name": "Self Approve Inst", "type": "Mosque"}).json()["id"]
    admin.post("/api/submit/institution/%d" % iid)
    assert admin.post("/api/admin/review", json={"type": "institution", "id": iid, "action": "approve"}).status_code == 403
    assert admin2.post("/api/admin/review", json={"type": "institution", "id": iid, "action": "approve"}).status_code == 200


# ---------------------------------------------------------------- students and aggregates
def test_teacher_adds_student_and_public_aggregate_updates(world):
    pub = Client()
    t2 = Client("teacher2")
    assert pub.get("/api/public/institutions/%d" % world["i2"]).json()["student_count"] is None  # unknown, not zero
    s = t2.post("/api/students", json={"name": "Private Pupil Name", "institution_id": world["i2"], "guardian_contact": "0300-0000000"}).json()
    assert pub.get("/api/public/institutions/%d" % world["i2"]).json()["student_count"] == 1
    assert t2.get("/api/students", params={"q": s["code"]}).json()[0]["name"] == "Private Pupil Name"
    t2.patch("/api/students/%d" % s["id"], json={"active": False})
    assert pub.get("/api/public/institutions/%d" % world["i2"]).json()["student_count"] == 0  # known zero
    blob = pub.get("/api/public/institutions/%d" % world["i2"]).text + pub.get("/api/public/home").text
    assert "Private Pupil Name" not in blob and "0300" not in blob
    assert t2.get("/api/students-export").status_code == 403  # teachers cannot export
    assert Client("madrasa1").get("/api/students-export").status_code == 200


# ---------------------------------------------------------------- ID registry
def test_id_upload_and_search_restricted(world):
    m, t1, pub = Client("madrasa1"), Client("teacher1"), Client()
    assert t1.upload("id_document", "id.pdf", PDF).status_code == 403
    f = m.upload("id_document", "id.pdf", PDF).json()
    r = m.post("/api/ids", json={"id_type": "Student", "holder_name": "Id Holder", "sensitive_number": "4210112345671",
                                 "institution_id": world["i1"], "file_id": f["id"]})
    assert r.status_code == 200 and r.json()["number_masked"].endswith("5671") and "4210112345" not in r.text
    assert m.post("/api/ids", json={"id_type": "Staff", "holder_name": "Other", "institution_id": world["i2"]}).status_code == 403
    assert t1.get("/api/ids").status_code == 403 and pub.get("/api/ids").status_code == 401
    assert m.get("/api/ids", params={"q": "Id Holder"}).json()[0]["holder_name"] == "Id Holder"
    assert Client("admin").get("/api/ids").status_code == 200
    assert pub.get("/api/files/%d/download" % f["id"]).status_code == 404  # private documents need authentication
    assert Client("author1").get("/api/files/%d/download" % f["id"]).status_code == 404
    assert m.get("/api/files/%d/download" % f["id"]).status_code == 200


# ---------------------------------------------------------------- library
def test_upload_validation(world):
    a = Client("author1")
    assert a.upload("book", "evil.pdf", b"MZ\x90\x00 this is an executable").status_code == 400  # content mismatch
    assert a.upload("book", "book.exe", PDF).status_code == 400  # extension
    assert a.upload("book", "empty.pdf", b"").status_code == 413
    assert a.upload("audio", "a.mp3", MP3).status_code == 403  # wrong role for purpose
    assert Client().post("/api/files", data={"purpose": "book"}, files={"file": ("a.pdf", PDF)}).status_code == 401


def test_author_uploads_book_approval_enables_public_download(world):
    a, admin, pub = Client("author1"), Client("admin"), Client()
    f = a.upload("book", "book.pdf", PDF).json()
    cv = a.upload("cover", "cover.png", PNG).json()
    c = a.post("/api/content", json={"kind": "book", "title": "Test Book", "author": "A. Author", "language": "English",
                                      "category": "History", "file_id": f["id"], "cover_file_id": cv["id"], "rights": "Author owns rights"}).json()
    assert a.post("/api/content", json={"kind": "news", "title": "Not allowed"}).status_code == 403
    assert a.post("/api/submit/content/%d" % c["id"]).status_code == 200
    assert pub.get("/api/public/content/%d" % c["id"]).status_code == 404
    assert pub.get("/api/files/%d/download" % f["id"]).status_code == 404
    assert a.post("/api/admin/review", json={"type": "content", "id": c["id"], "action": "approve"}).status_code == 403
    assert admin.post("/api/admin/review", json={"type": "content", "id": c["id"], "action": "approve"}).status_code == 200
    d = pub.get("/api/public/content/%d" % c["id"]).json()
    assert d["file_id"] == f["id"] and d["cover_file_id"] == cv["id"]
    r = pub.get("/api/files/%d/download" % f["id"], params={"inline": 1})
    assert r.status_code == 200 and r.content == PDF and r.headers["content-type"].startswith("application/pdf")
    assert "Test Book" in pub.get("/api/public/content", params={"q": "test book", "kind": "book"}).text
    admin.post("/api/admin/review", json={"type": "content", "id": c["id"], "action": "unpublish"})
    assert pub.get("/api/files/%d/download" % f["id"]).status_code == 404


def test_submit_requires_rights_and_review_feedback_loop(world):
    a, admin = Client("author1"), Client("admin")
    f = a.upload("book", "b.pdf", PDF).json()
    c = a.post("/api/content", json={"kind": "book", "title": "No Rights Book", "author": "X", "file_id": f["id"]}).json()
    assert a.post("/api/submit/content/%d" % c["id"]).status_code == 400
    a.put("/api/content/%d" % c["id"], json={"kind": "book", "title": "No Rights Book", "author": "X", "file_id": f["id"], "rights": "Permission letter"})
    a.post("/api/submit/content/%d" % c["id"])
    assert admin.post("/api/admin/review", json={"type": "content", "id": c["id"], "action": "changes"}).status_code == 400
    admin.post("/api/admin/review", json={"type": "content", "id": c["id"], "action": "changes", "reason": "Add the publication year"})
    mine = [x for x in a.get("/api/content/mine/list").json() if x["id"] == c["id"]][0]
    assert mine["status"] == "Changes Requested" and "publication year" in mine["review_note"]
    assert a.post("/api/submit/content/%d" % c["id"]).status_code == 200  # resubmit


def test_audio_video_upload_approval_and_playback(world):
    m, admin, pub = Client("media1"), Client("admin"), Client()
    au, vi = m.upload("audio", "kalam.mp3", MP3).json(), m.upload("video", "talk.mp4", MP4).json()
    a = m.post("/api/content", json={"kind": "audio", "title": "Test Kalam", "author": "Performer", "file_id": au["id"], "rights": "Licensed"}).json()
    v = m.post("/api/content", json={"kind": "video", "title": "Test Interview", "file_id": vi["id"], "rights": "Consent recorded"}).json()
    e = m.post("/api/content", json={"kind": "video", "title": "Linked Video", "external_url": "https://example.org/v", "rights": "Permission"}).json()
    assert m.post("/api/content", json={"kind": "video", "title": "Bad", "external_url": "javascript:alert(1)"}).status_code == 422
    for x in (a, v, e):
        assert m.post("/api/submit/content/%d" % x["id"]).status_code == 200
        assert pub.get("/api/public/content/%d" % x["id"]).status_code == 404
        admin.post("/api/admin/review", json={"type": "content", "id": x["id"], "action": "approve"})
    r = pub.get("/api/files/%d/download" % au["id"], params={"inline": 1})
    assert r.status_code == 200 and r.headers["content-type"].startswith("audio/mpeg")
    r = pub.get("/api/files/%d/download" % vi["id"], headers={"Range": "bytes=0-9"})
    assert r.status_code == 206 and len(r.content) == 10  # seekable playback
    assert pub.get("/api/public/content/%d" % e["id"]).json()["external_url"] == "https://example.org/v"
    assert {"Test Kalam"} <= {i["title"] for i in pub.get("/api/public/content", params={"kind": "audio"}).json()["items"]}


def test_schedule_approval_and_cancellation(world):
    k, admin, pub = Client("khalifa1"), Client("admin"), Client()
    ev = k.post("/api/content", json={"kind": "event", "title": "Test Public Gathering", "event_date": "2030-05-01T10:00:00", "venue": "Town Hall", "district": "District A"}).json()
    assert k.post("/api/submit/content/%d" % ev["id"]).status_code == 200
    assert ev["id"] not in pub_ids(pub, "/api/public/content", kind="event")
    assert k.post("/api/admin/review", json={"type": "content", "id": ev["id"], "action": "approve"}).status_code == 403
    admin.post("/api/admin/review", json={"type": "content", "id": ev["id"], "action": "approve"})
    assert ev["id"] in pub_ids(pub, "/api/public/content", kind="event")
    admin.post("/api/admin/review", json={"type": "content", "id": ev["id"], "action": "cancel", "reason": "Postponed"})
    d = pub.get("/api/public/content/%d" % ev["id"]).json()
    assert d["status"] == "Cancelled" and d["updated_at"]
    admin.post("/api/admin/review", json={"type": "content", "id": ev["id"], "action": "archive"})
    assert pub.get("/api/public/content/%d" % ev["id"]).status_code == 404


def test_news_and_article_publishing(world):
    e, admin, pub = Client("editor1"), Client("admin"), Client()
    n = e.post("/api/content", json={"kind": "news", "title": "Test News", "author": "Desk", "body": "Verified text.", "source": "Official notice"}).json()
    ar = e.post("/api/content", json={"kind": "article", "title": "Test Article", "author": "Writer", "body": "Body.", "category": "Education"}).json()
    assert e.post("/api/content", json={"kind": "book", "title": "Nope"}).status_code == 403
    for x in (n, ar):
        e.post("/api/submit/content/%d" % x["id"])
        admin.post("/api/admin/review", json={"type": "content", "id": x["id"], "action": "approve"})
    assert pub.get("/api/public/content/%d" % n["id"]).json()["body"] == "Verified text."
    assert pub.get("/api/public/content/%d" % ar["id"]).status_code == 200
    q = admin.get("/api/admin/queue").json()
    assert all(i["id"] not in (n["id"], ar["id"]) or i["type"] != "content" for i in q)


# ---------------------------------------------------------------- complaints
def submit(world, **kw):
    body = {"area_id": world["area_a"], "khalifa_id": world["k1"], "subject": "Delay in service", "category": "Service",
            "description": "A fictional complaint used in testing.", "contact": "0300-1111111", "consent": True} | kw
    return Client().c.post("/api/complaints", json=body)


def test_complaint_full_lifecycle(world):
    pub, admin, k1, k2 = Client(), Client("admin"), Client("khalifa1"), Client("khalifa2")
    r = submit(world)
    assert r.status_code == 200
    ref, secret = r.json()["reference"], r.json()["secret"]
    assert ref.startswith("PP-") and len(secret) >= 10
    case = [c for c in admin.get("/api/staff/complaints").json() if c["ref"] == ref][0]
    cid = case["id"]
    assert case["assigned_khalifa"] == "Khalifa One" and case["status"] == "Assigned"
    # unrelated users cannot see or touch the case
    assert ref not in k2.get("/api/staff/complaints").text
    assert k2.get("/api/staff/complaints/%d" % cid).status_code == 404
    assert k2.post("/api/staff/complaints/%d/status" % cid, json={"status": "Acknowledged"}).status_code == 404
    assert pub.get("/api/staff/complaints/%d" % cid).status_code == 401
    assert Client("teacher1").get("/api/staff/complaints").status_code == 403
    # khalifa acknowledges and responds
    assert k1.post("/api/staff/complaints/%d/status" % cid, json={"status": "Resolved"}).status_code == 409  # cannot skip review
    assert k1.post("/api/staff/complaints/%d/status" % cid, json={"status": "Acknowledged"}).json()["acknowledged"]
    k1.post("/api/staff/complaints/%d/message" % cid, json={"body": "We are looking into this.", "public": True})
    k1.post("/api/staff/complaints/%d/message" % cid, json={"body": "INTERNAL NOTE do not show", "public": False})
    assert admin.get("/api/staff/complaints/%d" % cid).json()["status"] == "Acknowledged"  # a message never marks it solved
    k1.post("/api/staff/complaints/%d/status" % cid, json={"status": "In Progress"})
    assert k1.post("/api/staff/complaints/%d/status" % cid, json={"status": "Resolution Proposed", "note": "Fixed"}).status_code == 200
    assert k1.post("/api/staff/complaints/%d/status" % cid, json={"status": "Resolved"}).status_code == 403  # only admin verifies
    t = pub.c.post("/api/complaints/track", json={"reference": ref, "secret": secret}).json()
    assert t["status"] == "Resolution Proposed" and len(t["messages"]) == 1 and "INTERNAL" not in str(t)
    assert admin.post("/api/staff/complaints/%d/status" % cid, json={"status": "Resolved"}).status_code == 200
    t = pub.c.post("/api/complaints/track", json={"reference": ref, "secret": secret}).json()
    assert t["status"] == "Resolved" and t["handled_by"] == "Assigned Khalifa"
    assert "0300" not in str(t) and "Delay" not in str(t)  # no private details in the public view
    assert pub.c.post("/api/complaints/track", json={"reference": ref, "secret": "wrong-secret"}).status_code == 404
    # reopen, reassign, escalate
    assert admin.post("/api/staff/complaints/%d/status" % cid, json={"status": "Reopened", "note": "Not fixed"}).status_code == 200
    assert admin.post("/api/staff/complaints/%d/assign" % cid, json={"khalifa_id": world["k2"], "note": "Area change"}).status_code == 200
    assert ref in k2.get("/api/staff/complaints").text and ref not in k1.get("/api/staff/complaints").text
    assert admin.post("/api/staff/complaints/%d/status" % cid, json={"status": "Escalated"}).status_code == 400  # reason needed
    assert admin.post("/api/staff/complaints/%d/status" % cid, json={"status": "Escalated", "note": "Needs independent review"}).status_code == 200
    d = admin.get("/api/staff/complaints/%d" % cid).json()
    assert len(d["assignments"]) == 2 and [h["status"] for h in d["history"]][-1] == "Escalated"


def test_complaint_about_khalifa_goes_to_central_desk(world):
    admin, k1 = Client("admin"), Client("khalifa1")
    r = submit(world, concerns_khalifa=True, subject="Conduct of Khalifa", category="Conduct")
    ref = r.json()["reference"]
    case = [c for c in admin.get("/api/staff/complaints").json() if c["ref"] == ref][0]
    assert case["assigned_khalifa"] == "Central desk" and case["selected_khalifa"] == "Khalifa One"
    assert ref not in k1.get("/api/staff/complaints").text  # the accused Khalifa never sees it
    assert admin.post("/api/staff/complaints/%d/assign" % case["id"], json={"khalifa_id": world["k1"]}).status_code == 400


def test_complaint_validation_and_rate_limit(world):
    assert submit(world, consent=False).status_code == 400
    assert submit(world, khalifa_id=world["k2"]).status_code == 400  # Khalifa not in the selected area
    assert submit(world, khalifa_id=None, area_id=None).status_code == 200  # central desk
    assert submit(world, subject="x").status_code == 422
    old = settings.rate_complaint
    settings.rate_complaint = 2
    limiter.reset()
    try:
        codes = [submit(world).status_code for _ in range(3)]
    finally:
        settings.rate_complaint = old
        limiter.reset()
    assert codes == [200, 200, 429]
    refs = {submit(world).json()["reference"] for _ in range(5)}
    assert len(refs) == 5 and not any(r[3:].isdigit() for r in refs)  # unpredictable, not sequential


def test_complaint_reports_are_aggregate_only(world):
    rep = Client("admin").get("/api/admin/reports/complaints")
    assert rep.status_code == 200 and rep.json()["total"] >= 3
    assert "0300" not in rep.text and "Delay" not in rep.text and "by_khalifa" in rep.text
    assert Client("khalifa1").get("/api/admin/reports/complaints").status_code == 403
    assert Client("admin").get("/api/dashboard").json()["open_complaints"] >= 1
    assert Client("admin").get("/api/admin/audit").status_code == 200
