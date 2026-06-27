"""
Security utilities — password hashing with bcrypt, JWT token creation/verification.
"""
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import jwt, JWTError

from app.core.config import settings


# ── Password hashing ────────────────────────────
def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt. The result is irreversible."""
    # bcrypt limits input to 72 bytes
    password_bytes = password.encode("utf-8")[:72]
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check whether a plaintext password matches the stored hash."""
    password_bytes = plain_password.encode("utf-8")[:72]
    hash_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(password_bytes, hash_bytes)


# ── JWT tokens ──────────────────────────────────
def create_access_token(user_id: int) -> str:
    """Generate a JWT with user_id in the 'sub' claim. Expires per config (default 24h)."""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": str(user_id),
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> int | None:
    """Decode a JWT and return the user_id. Returns None if invalid or expired."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            return None
        return int(user_id)
    except JWTError:
        return None
