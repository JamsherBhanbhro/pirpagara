"""Operations: python -m app.cli create-admin | seed-demo | purge-sessions | startup"""
import argparse
import getpass
import sys

from sqlalchemy import delete, select

from .config import settings
from .db import Base, SessionLocal, engine
from .models import SessionToken, User, now
from .security import check_password_strength, hash_password


DEMO_EMAIL = "%@demo.invalid"  # the API rejects .invalid addresses, so only seed-demo can create these


def purge_demo(db):
    """Deletes EVERYTHING, but only while demo accounts still exist, so leaving PURGE_DEMO=true on is harmless afterwards."""
    from sqlalchemy import update
    from .models import Institution
    if not db.scalar(select(User).where(User.email.like(DEMO_EMAIL))):
        return False
    db.execute(update(Institution).values(owner_id=None))
    db.execute(update(User).values(institution_id=None, khalifa_id=None))
    for t in reversed(Base.metadata.sorted_tables):
        db.execute(t.delete())
    db.commit()
    return True


def ensure_admin(db, username, email, password):
    """Creates the first Super Admin from environment values if no real admin exists yet. Safe to run on every start."""
    if db.scalar(select(User).where(User.role == "admin", User.status == "active", ~User.email.like(DEMO_EMAIL))):
        return "exists"
    if not (username and email and password):
        return "skipped: set ADMIN_USERNAME, ADMIN_EMAIL and ADMIN_PASSWORD"
    try:
        check_password_strength(password)
    except Exception as e:  # HTTPException
        return "skipped: " + str(getattr(e, "detail", e))
    if db.scalar(select(User).where((User.username == username.lower()) | (User.email == email.lower()))):
        return "skipped: username or email already used"
    db.add(User(username=username.lower(), email=email.lower(), full_name="Super Admin", role="admin", password_hash=hash_password(password)))
    db.commit()
    return "created"


def main():
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin", help="Create the first Super Admin (reads the password from ADMIN_PASSWORD or a prompt)")
    c.add_argument("--username", required=True)
    c.add_argument("--email", required=True)
    sub.add_parser("seed-demo", help="Load FICTIONAL demo data (development only)")
    sub.add_parser("purge-sessions", help="Delete expired sessions")
    sub.add_parser("startup", help="Run on every start: optional PURGE_DEMO=true, then create the admin from ADMIN_* variables")
    a = p.parse_args()
    if settings.auto_create_tables:
        Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if a.cmd == "create-admin":
            import os
            pw = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Password: ")
            check_password_strength(pw)
            if db.scalar(select(User).where(User.username == a.username.lower())):
                sys.exit("User already exists")
            db.add(User(username=a.username.lower(), email=a.email.lower(), full_name="Super Admin", role="admin", password_hash=hash_password(pw)))
            db.commit()
            print("Super Admin created:", a.username)
        elif a.cmd == "seed-demo":
            from .seed import seed_demo
            for name, (role, pw) in seed_demo(db).items():
                print("%-10s %-8s %s" % (name, role, pw))
            print("\nDEMO accounts created. These passwords are shown once.")
        elif a.cmd == "startup":
            import os
            if os.getenv("PURGE_DEMO", "").lower() in ("1", "true", "yes"):
                print("Demo data removed." if purge_demo(db) else "No demo data found; nothing removed.")
            print("Admin:", ensure_admin(db, os.getenv("ADMIN_USERNAME", ""), os.getenv("ADMIN_EMAIL", ""), os.getenv("ADMIN_PASSWORD", "")))
        elif a.cmd == "purge-sessions":
            n = db.execute(delete(SessionToken).where(SessionToken.expires_at < now())).rowcount
            db.commit()
            print("Deleted", n, "expired sessions")


if __name__ == "__main__":
    main()
