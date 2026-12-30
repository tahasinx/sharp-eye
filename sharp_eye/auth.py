import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from threading import Lock

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import ApiKey, Login, User
from .errors import RuleError

COOKIE = "sharp_eye"
LASTS = timedelta(days=14)


def hash_password(password: str) -> str:
    if not 10 <= len(password) <= 200:
        raise RuleError("user.password", 10)
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_stretch(password, salt).hex()}"


def _stretch(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


NOBODY = f"{'00' * 16}:{'00' * 32}"


def matches(password: str, stored: str) -> bool:
    salt, expected = stored.split(":")
    return hmac.compare_digest(_stretch(password[:200], bytes.fromhex(salt)), bytes.fromhex(expected))


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def sign_in(db: Session, email: str, password: str) -> tuple[User, str]:
    user = db.scalar(select(User).where(User.email == email.strip().lower(), User.active))
    # An unknown address takes as long as a wrong password, so the time does not give accounts away.
    if not matches(password, user.password if user else NOBODY) or user is None:
        raise RuleError("login.wrong")
    return user, open_login(db, user)


def open_login(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    for old in db.scalars(select(Login).where(Login.ends_at < now)):
        db.delete(old)
    db.add(Login(token=digest(token), user_id=user.id, ends_at=now + LASTS))
    return token


def who(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    return db.scalar(select(User).join(Login).where(Login.token == digest(token), Login.ends_at > datetime.now(UTC), User.active))


def sign_out(db: Session, *, token: str | None = None, user: User | None = None) -> None:
    rule = Login.user_id == user.id if user else Login.token == digest(token or "")
    for login in db.scalars(select(Login).where(rule)):
        db.delete(login)


def make_key(db: Session, name: str) -> tuple[ApiKey, str]:
    secret = f"se_{secrets.token_urlsafe(32)}"
    key = ApiKey(name=name, start=secret[:9], hash=digest(secret), made_at=datetime.now(UTC))
    db.add(key)
    db.flush()
    return key, secret


def key_owner(db: Session, header: str | None) -> ApiKey:
    secret = (header or "").removeprefix("Bearer ").strip()
    key = db.scalar(select(ApiKey).where(ApiKey.hash == digest(secret), ~ApiKey.revoked)) if secret.startswith("se_") else None
    if key is None:
        raise RuleError("key.wrong", status=401)
    now = datetime.now(UTC)
    if key.used_at is None or now - key.used_at > timedelta(minutes=1):
        key.used_at = now
    return key


class Limit:
    """At most so many tries a minute from one address."""

    def __init__(self, most: int) -> None:
        self._most, self._tries, self._lock = most, defaultdict[str, deque[float]](deque), Lock()

    def check(self, who: str) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._tries) > 10_000:
                self._tries.clear()
            tries = self._tries[who]
            while tries and now - tries[0] > 60:
                tries.popleft()
            if len(tries) >= self._most:
                raise RuleError("tooManyTries", status=429)
            tries.append(now)
