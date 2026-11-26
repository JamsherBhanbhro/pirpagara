"""Operations: python -m app.cli create-admin | seed-demo | purge-sessions"""
import argparse
import getpass
import sys

from sqlalchemy import delete, select

from .config import settings
from .db import Base, SessionLocal, engine
from .models import SessionToken, User, now
from .security import check_password_strength, hash_password


def main():
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-admin", help="Create the first Super Admin (reads the password from ADMIN_PASSWORD or a prompt)")
    c.add_argument("--username", required=True)
    c.add_argument("--email", required=True)
    sub.add_parser("seed-demo", help="Load FICTIONAL demo data (development only)")
    sub.add_parser("purge-sessions", help="Delete expired sessions")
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
        elif a.cmd == "purge-sessions":
            n = db.execute(delete(SessionToken).where(SessionToken.expires_at < now())).rowcount
            db.commit()
            print("Deleted", n, "expired sessions")


if __name__ == "__main__":
    main()
