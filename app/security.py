import base64
import collections
import hashlib
import hmac
import os
import secrets
import time

from fastapi import HTTPException, Request

_N, _R, _P = 2 ** 14, 8, 1


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt$%d$%d$%d$%s$%s" % (_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(h).decode())


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False


DUMMY_HASH = hash_password("not-a-real-password")  # equalises timing for unknown users


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def temp_password() -> str:
    return secrets.token_urlsafe(9)


def check_password_strength(pw: str):
    if len(pw) < 10 or pw.lower() == pw or not any(c.isdigit() for c in pw):
        raise HTTPException(400, "Password must be 10+ characters with upper-case letters and digits")


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


class RateLimiter:
    """In-memory sliding window. Use Redis (or a gateway) when running more than one instance."""

    def __init__(self):
        self.hits = collections.defaultdict(collections.deque)

    def check(self, key: str, limit: int, window: int):
        t, q = time.monotonic(), self.hits[key]
        while q and q[0] < t - window:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, "Too many requests. Please wait and try again.")
        q.append(t)

    def reset(self):
        self.hits.clear()


limiter = RateLimiter()
